"""Rehearse managed backup/restore with two independently packaged revisions."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import venv


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(dist, expected, target):
    checks = dict((name, checksum) for checksum, name in
                  (row.split() for row in (dist / "SHA256SUMS").read_text().splitlines()))
    archive, = dist.glob("TripleBit-*-linux-*.tar.gz")
    wheel, = dist.glob("triplebit_http-*-py3-none-any.whl")
    assert {archive.name, wheel.name} == set(checks), "unexpected release asset inventory"
    assert all(digest((dist / name).read_bytes()) == sha for name, sha in checks.items()), "asset checksum mismatch"
    with tarfile.open(archive, "r:gz") as bundle:
        manifest = json.load(bundle.extractfile("manifest.json"))
        assert manifest["source"] == expected and manifest["api_major"] == 1, manifest
        assert bundle.extractfile(wheel.name).read() == wheel.read_bytes(), "internal/external wheel mismatch"
        executable = bundle.extractfile("bin/triplebit").read()
    version = manifest["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", version), manifest
    assert archive.name == f"TripleBit-{version}-{manifest['target']}.tar.gz", archive.name
    assert wheel.name == f"triplebit_http-{version}-py3-none-any.whl", wheel.name
    target.write_bytes(executable)
    target.chmod(0o700)
    return {
        "source": manifest["source"], "version": manifest["version"], "target": manifest["target"],
        "archive_sha256": checks[archive.name], "wheel_sha256": checks[wheel.name],
        "binary_sha256": digest(executable),
    }


def cli(binary, *args, data=None):
    result = subprocess.run([binary, *args], input=data, capture_output=True, timeout=30)
    assert result.returncode == 0, (args, result.returncode, result.stderr.decode("utf-8", "replace"))
    return result.stdout


def tree(root):
    return {
        str(p.relative_to(root)): (
            stat.S_IMODE(p.stat().st_mode), digest(p.read_bytes()) if p.is_file() else None,
        )
        for p in (root, *root.rglob("*"))
    }


def quads(binary, root):
    raw = cli(binary, "dataset-export", root, "nquads")
    return b"\n".join(sorted(raw.splitlines())) + b"\n"


def verify_installed_wheel(dist, version, env_dir):
    wheel = (dist / f"triplebit_http-{version}-py3-none-any.whl").resolve()
    venv.EnvBuilder(with_pip=True).create(env_dir)
    python = env_dir / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run([python, "-m", "pip", "install",
                    "--no-index", "--no-deps", wheel], cwd=env_dir, check=True, stdout=subprocess.PIPE)
    probe = """import importlib.metadata as metadata
import sys
import triplebit_http
assert metadata.version("triplebit-http") == triplebit_http.__version__ == sys.argv[1]
assert callable(triplebit_http.Client.query)
"""
    subprocess.run([python, "-I", "-c", probe, version], cwd=env_dir, check=True)


def rehearsal(old_dist, new_dist, old_source, new_source, work, expected_shared_native=None):
    old, new = work / "old-bin", work / "new-bin"
    baseline = package(old_dist, old_source, old)
    candidate = package(new_dist, new_source, new)
    assert baseline["source"] != candidate["source"], "expected distinct source revisions"
    assert baseline["version"] != candidate["version"], "expected distinct release versions"
    assert baseline["target"] == candidate["target"], "expected matching targets"
    assert baseline["archive_sha256"] != candidate["archive_sha256"], "expected distinct CLI archives"
    assert baseline["wheel_sha256"] != candidate["wheel_sha256"], "expected distinct SDK wheels"
    shared_native = baseline["binary_sha256"] == candidate["binary_sha256"]
    if shared_native:
        # A release can carry over a native build unchanged, but only when the
        # caller pins those exact bytes. Full backup/restore still runs below.
        assert expected_shared_native == baseline["binary_sha256"], "unapproved same native CLI"
    live, backup, restored = work / "original", work / "original-backup", work / "restored"
    # v0.1.0 can write/back up managed datasets but did not ship a create CLI.
    # Bootstrap only the empty catalog. All test contents, WAL and the
    # portable backup below must be produced by the older executable.
    cli(new, "dataset-create", live)
    cli(old, "dataset-update", live, "-", data=b"""CREATE GRAPH <urn:empty>;
        INSERT DATA {
            <urn:order> <urn:part> _:shared .
            <urn:old> <urn:phase> "keep-on-rollback" .
            GRAPH <urn:links> { _:shared <urn:label> "bonjour"@fr }
        }""")
    cli(old, "dataset-update", live, "-", data=b"""INSERT DATA {
        GRAPH <urn:links> { <urn:typed> <urn:quantity> 5 }
    }""")
    assert len(list(live.glob("delta-*.txn"))) >= 2, "fixture must include old committed WAL"
    cli(old, "dataset-backup", live, backup)
    original_tree, backup_tree = tree(live), tree(backup)
    assert b"verified" in cli(new, "dataset-backup-verify", backup)
    cli(new, "dataset-restore", backup, restored)
    assert b"verified" in cli(new, "dataset-verify", restored)
    names = b"DEFAULT\n<urn:empty>\n<urn:links>\n"
    assert cli(new, "dataset-list", live) == cli(new, "dataset-list", restored) == names
    before = quads(new, restored)
    original = quads(new, live)
    assert original == before
    assert len(before.splitlines()) == 4, before
    shared, = re.findall(rb"<urn:order> <urn:part> (_:[^ ]+) \.", before)
    assert shared + b' <urn:label> "bonjour"@fr <urn:links> .' in before
    assert b'<urn:typed> <urn:quantity> "5"^^<http://www.w3.org/2001/XMLSchema#integer> <urn:links> .' in before
    assert b'<urn:old> <urn:phase> "keep-on-rollback" .' in before
    ask = b'ASK { <urn:order> <urn:part> ?joint GRAPH <urn:links> { ?joint <urn:label> "bonjour"@fr } }'
    assert json.loads(cli(new, "dataset-query", restored, "-", "--format", "json", data=ask))["boolean"] is True

    # New writes target only the migrated directory. A later process verifies
    # durable state across checkpoint; the old release can still back up its
    # unchanged original directory (the pre-cutover rollback target).
    cli(new, "dataset-update", restored, "-", data=b"""DELETE DATA {
        <urn:old> <urn:phase> "keep-on-rollback"
    }; INSERT DATA { <urn:new> <urn:phase> "after-cutover" }""")
    cli(new, "dataset-checkpoint", restored)
    assert b"verified" in cli(new, "dataset-verify", restored)
    after = quads(new, restored)
    expected = before.replace(b'<urn:old> <urn:phase> "keep-on-rollback" .\n', b'')
    expected = b"\n".join(sorted(expected.splitlines() + [b'<urn:new> <urn:phase> "after-cutover" .'])) + b"\n"
    assert after == expected
    rollback = work / "rollback-backup"
    cli(old, "dataset-backup", live, rollback)
    assert b"verified" in cli(new, "dataset-backup-verify", rollback)
    rollback_check = work / "rollback-check"
    cli(new, "dataset-restore", rollback, rollback_check)
    assert quads(new, rollback_check) == before
    assert quads(new, live) == before and tree(live) == original_tree and tree(backup) == backup_tree

    def fixture_digest(raw):
        # The one fixture blank has already been joined and compared across
        # directories. Its generated lexical label differs between rehearsals.
        stable = sorted(raw.replace(shared, b"_:fixtureShared").splitlines())
        return digest(b"\n".join(stable) + b"\n")

    verify_installed_wheel(old_dist, baseline["version"], work / "baseline-wheel")
    verify_installed_wheel(new_dist, candidate["version"], work / "candidate-wheel")

    return {
        "native_cli_identical": shared_native, "separately_installed_wheels_verified": True,
        "baseline": baseline, "candidate": candidate, "graph_names": names.decode().splitlines(),
        "original_fixture_quads_sha256": fixture_digest(original),
        "restored_fixture_quads_sha256": fixture_digest(before),
        "rollback_fixture_quads_sha256": fixture_digest(quads(new, rollback_check)),
        "post_cutover_fixture_quads_sha256": fixture_digest(after), "original_directory_unchanged": True,
        "backup_unchanged": True, "shared_blank_node_verified": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_dist", type=Path)
    parser.add_argument("candidate_dist", type=Path)
    parser.add_argument("--baseline-source", required=True)
    parser.add_argument("--candidate-source", required=True)
    parser.add_argument("--expected-shared-native-sha256",
                        help="allow unchanged native CLI only for this SHA-256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.baseline_source == args.candidate_source:
        parser.error("the two source revisions must differ")
    if args.expected_shared_native_sha256 and not re.fullmatch(r"[0-9a-f]{64}", args.expected_shared_native_sha256):
        parser.error("expected shared native SHA-256 must be 64 lowercase hex digits")
    with TemporaryDirectory() as tmp:
        result = rehearsal(args.baseline_dist, args.candidate_dist, args.baseline_source,
                           args.candidate_source, Path(tmp), args.expected_shared_native_sha256)
    report = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)
