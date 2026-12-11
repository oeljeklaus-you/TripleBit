"""Validate the matching CLI, wheel and opt-in resident helper from the local release builds."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlencode
import venv

from cross_version_managed_upgrade import package


SOURCES = Path(__file__).resolve().parents[1]
EXPERIMENT = SOURCES / "experiments/memory"
sys.path.insert(0, str(EXPERIMENT))
from installed_worker_test import PREDICATE, command, path, service, warmed
from resident_upgrade_test import entries, rehearse


WORKER = "libexec/triplebit/memory_worker"
V060 = "51d78ad256cfb623b86aaa50e00b25ea67db7b38"
GRAPH, OTHER = "urn:links", "urn:works-with"
NAMED = "/v1/shortest-path?" + urlencode({
    "source": "urn:alice", "target": "urn:carol", "graph": GRAPH,
    "predicate": (PREDICATE, OTHER),
}, doseq=True)


def checksum(file):
    return f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n"


def unpack(archive, directory):
    with tarfile.open(archive, "r:gz") as file:
        members = file.getmembers()
        assert all(member.isfile() and not member.name.startswith("/") and
                   ".." not in Path(member.name).parts for member in members)
        names = {member.name for member in members}
        assert len(names) == len(members)
        file.extractall(directory, filter="data")
    return names


def exercise_named(cli, worker, python, catalog):
    command(cli, "dataset-create", catalog)
    command(cli, "dataset-update", catalog, """
        INSERT DATA {
           <urn:alice> <urn:knows> <urn:carol> .
           GRAPH <urn:links> {
               <urn:alice> <urn:knows> <urn:bob> .
               <urn:bob> <urn:works-with> <urn:carol> .
           }
        }""")
    before = entries(cli, catalog)
    with service(cli, catalog, python=python) as url:
        route, expected = path(url, NAMED)
        default = path(url)
        assert route == "disk" and len(expected["edges"]) == 2
        assert default[0] == "disk" and len(default[1]["edges"]) == 1
    with service(cli, catalog, worker, python=python, graph=GRAPH, predicates=(PREDICATE, OTHER)) as url:
        warmed(url, expected, NAMED)
        assert path(url) == default
        command(cli, "dataset-update", catalog, """
            INSERT DATA { GRAPH <urn:links> { <urn:alice> <urn:works-with> <urn:carol> . } }
        """)
        _, new = path(url, NAMED)
        assert new["version"] != expected["version"] and len(new["edges"]) == 1
        warmed(url, new, NAMED)
    with service(cli, catalog, python=python) as url:
        assert path(url, NAMED) == ("disk", new)
    assert entries(cli, catalog) == before | {"<urn:alice> <urn:works-with> <urn:carol> <urn:links> ."}
    command(cli, "dataset-verify", catalog)


def require_separate_outputs(temp):
    folder = temp / "must not create"
    for ordinary, preview in ((folder, folder), (folder, folder / "preview"),
                              (folder / "ordinary", folder)):
        command_line = [sys.executable, SOURCES / "tools/release.py", "--output", ordinary,
                        "--resident-preview-output", preview]
        result = subprocess.run(command_line, capture_output=True, text=True, timeout=10)
        assert result.returncode == 2 and "must be separate" in result.stderr
        assert not folder.exists()


def install_wheel(wheel, env):
    venv.EnvBuilder(with_pip=True).create(env)
    python = env / "bin/python"
    subprocess.run([python, "-I", "-m", "pip", "--disable-pip-version-check", "install",
                    "--no-index", "--no-deps", wheel], check=True, timeout=60)
    return python


def verify(standard, preview, revision, temp, baseline=None):
    require_separate_outputs(temp)
    ordinary, = standard.glob("TripleBit-*.tar.gz")
    optional, = preview.glob("TripleBit-*-resident-preview.tar.gz")
    wheel, = standard.glob("triplebit_http-*.whl")
    assert optional.name == ordinary.name.removesuffix(".tar.gz") + "-resident-preview.tar.gz"
    sums = (standard / "SHA256SUMS").read_text().splitlines(keepends=True)
    assert checksum(ordinary) in sums and checksum(wheel) in sums and checksum(optional) not in sums
    assert (preview / "SHA256SUMS").read_text() == checksum(optional)

    base, resident = temp / "default install", temp / "relocated resident install"
    base_paths = unpack(ordinary, base)
    preview_paths = unpack(optional, resident)
    assert WORKER not in base_paths and preview_paths == base_paths | {WORKER}
    assert "bin/memory_worker" not in preview_paths
    old_manifest = json.loads((base / "manifest.json").read_text())
    new_manifest = json.loads((resident / "manifest.json").read_text())
    worker = resident / WORKER
    assert worker.stat().st_mode & 0o111
    assert new_manifest.pop("resident_preview") == {
        "path": WORKER, "sha256": hashlib.sha256(worker.read_bytes()).hexdigest(), "enabled_by_default": False,
    }
    assert new_manifest == old_manifest and old_manifest["source"] == revision
    assert all((base / file).read_bytes() == (resident / file).read_bytes()
               for file in base_paths - {"manifest.json"})
    bundled_wheel = resident / wheel.name
    assert bundled_wheel.read_bytes() == wheel.read_bytes()

    python = install_wheel(bundled_wheel, temp / "installed wheel")
    subprocess.run([python, "-I", EXPERIMENT / "installed_worker_test.py", base, resident],
                   check=True, timeout=90, cwd=temp)
    exercise_named(resident / "bin/triplebit", worker, python, temp / "named graphs")
    print("Installed resident preview serves named paths, refreshes after WAL, and restarts on disk")

    if baseline is not None:
        old = temp / "official v0.6.0 CLI"
        metadata = package(baseline, V060, old)
        assert revision != V060 and metadata["version"] == "0.6.0"
        assert metadata["target"] == old_manifest["target"]
        old_python = install_wheel(baseline / "triplebit_http-0.6.0-py3-none-any.whl", temp / "official wheel")
        upgrade = temp / "upgrade from release"
        upgrade.mkdir()
        # A release workflow may rehearse the new Git revision before bumping
        # VERSION. Both CLI and wheel must still be from their own packages.
        rehearse(old, old_python, resident / "bin/triplebit", worker, upgrade,
                 old_version="0.6.0", new_python=python)
        print("Published v0.6.0 backup restored into the installed resident preview; old catalog unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("standard", type=Path)
    parser.add_argument("preview", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--baseline-v060", type=Path, help="rehearse from the verified official Linux v0.6.0 pair")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="triplebit-release-resident-") as work:
        verify(args.standard, args.preview, args.revision, Path(work), args.baseline_v060)
