"""Validate a released v0.4.0 catalog restored into a separate resident-enabled install."""
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from installed_worker_test import PREDICATE, path, service, warmed

GRAPH = "urn:links"
OTHER = "urn:works-with"
NAMED = "/v1/shortest-path?" + urlencode({
    "source": "urn:alice", "target": "urn:carol", "graph": GRAPH,
    "predicate": (PREDICATE, OTHER),
}, doseq=True)


def run(cli, *args, data=None):
    return subprocess.run([cli, *args], input=data, text=True, check=True,
                          capture_output=True, timeout=30).stdout


def entries(cli, catalog):
    return set(run(cli, "dataset-export", catalog, "nquads").splitlines())


def fingerprints(catalog):
    return {str(p.relative_to(catalog)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in catalog.rglob("*") if p.is_file()}


def content(payload):
    # Restore may use a different catalog/version identity. Compare all path
    # fields except its opaque token when crossing catalogs.
    return {k: v for k, v in payload.items() if k != "version"}


def rehearse(old, python, new, worker, root, *, old_version="0.4.0", new_python=None):
    original, backup, restored = (root / x for x in ("original", "backup", "restored"))
    subprocess.run([python, "-I", "-c",
                    "import sys; import triplebit_http; assert triplebit_http.__version__ == sys.argv[1]",
                    old_version], check=True, timeout=10)
    run(old, "dataset-create", original)
    run(old, "dataset-update", original, "-", data="""
        INSERT DATA {
          <urn:alice> <urn:knows> <urn:bob> .
          GRAPH <urn:links> { <urn:alice> <urn:knows> <urn:bob> . }
        }""")
    run(old, "dataset-update", original, "-", data="""
        INSERT DATA {
          <urn:bob> <urn:knows> <urn:carol> .
          GRAPH <urn:links> { <urn:bob> <urn:works-with> <urn:carol> . }
        }""")
    assert len(list(original.glob("delta-*.txn"))) >= 2
    assert "verified" in run(old, "dataset-verify", original)
    old_entries = entries(old, original)
    assert len(old_entries) == 4
    with service(old, original, python=python) as url:
        old_path = path(url)
        assert old_path[0] == "disk" and len(old_path[1]["edges"]) == 2
    run(old, "dataset-backup", original, backup)
    old_hashes, backup_hashes = fingerprints(original), fingerprints(backup)

    assert "verified" in run(new, "dataset-backup-verify", backup)
    run(new, "dataset-restore", backup, restored)
    assert "verified" in run(new, "dataset-verify", restored)
    assert run(new, "dataset-list", restored) == "DEFAULT\n<urn:links>\n"
    assert entries(new, restored) == old_entries
    with service(new, restored, python=new_python) as url:
        route, restored_default = path(url)
        assert route == "disk" and content(restored_default) == content(old_path[1])
        route, expected = path(url, NAMED)
        assert route == "disk" and len(expected["edges"]) == 2
    with service(new, restored, worker, python=new_python,
                 graph=GRAPH, predicates=(PREDICATE, OTHER)) as url:
        warmed(url, expected, NAMED)
        assert path(url) == ("disk", restored_default)
        run(new, "dataset-update", restored, "-", data="""
            INSERT DATA { GRAPH <urn:links> { <urn:alice> <urn:works-with> <urn:carol> . } }
        """)
        _, newer = path(url, NAMED)
        assert newer["version"] != expected["version"] and len(newer["edges"]) == 1
        warmed(url, newer, NAMED)

    # Disabling is a same-catalog restart, so this is not a loss-of-writes rollback.
    with service(new, restored, python=new_python) as url:
        assert path(url, NAMED) == ("disk", newer)
    assert entries(new, restored) == old_entries | {
        "<urn:alice> <urn:works-with> <urn:carol> <urn:links> ."}
    assert "verified" in run(new, "dataset-verify", restored)

    # Returning to the old installation means reopening its pre-cutover
    # original directory. Post-cutover writes belong to the other directory.
    with service(old, original, python=python) as url:
        assert path(url) == old_path
    assert entries(old, original) == old_entries
    assert fingerprints(original) == old_hashes
    assert fingerprints(backup) == backup_hashes


if __name__ == "__main__":
    old, python, new, worker = (Path(x).absolute() for x in sys.argv[1:])
    with TemporaryDirectory(prefix="triplebit-resident-upgrade-") as work:
        rehearse(old, python, new, worker, Path(work))
    print("PASS: v0.4.0 backup/restore, named memory/disk parity, WAL refresh, disk restart and preserved rollback target")
