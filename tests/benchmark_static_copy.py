"""Linux resource qualification of fixed-cap backup/restore on a supplied synthetic seed.

The source is cloned to a new scratch directory. Run with the same seed and
RLIMIT_AS on each binary; uncapped reference archive generation, when
necessary, is fixture setup only. Child ru_maxrss is a Linux high-water
measurement and can include inherited pre-exec pages, not a service RSS cap.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("binary", type=Path)
parser.add_argument("source", type=Path, help="existing synthetic managed dataset; never modified")
parser.add_argument("scratch", type=Path, help="new directory for private clone and outputs")
parser.add_argument("--cap-mib", type=int, default=128)
parser.add_argument("--seed-small-wal", action="store_true",
                    help="fixture setup only: add two real bounded edit commits to a private one-graph checkpoint seed")
args = parser.parse_args()
binary = args.binary.resolve()
original = args.source.resolve()
scratch = args.scratch.resolve()
cap = args.cap_mib
if not sys.platform.startswith("linux") or cap < 32:
    parser.error("requires Linux and a cap of at least 32 MiB")
if not original.is_dir() or scratch == original or original in scratch.parents or scratch in original.parents:
    parser.error("source and new scratch must be separate directories")
scratch.mkdir()  # never reuse an old failed result
source = scratch / "source"
shutil.copytree(original, source)


def manifest(root):
    result = {}
    for p in sorted(root.iterdir()):
        if p.is_file():
            digest = hashlib.sha256()
            with p.open("rb") as file:
                for block in iter(lambda: file.read(1024 * 1024), b""):
                    digest.update(block)
            result[p.name] = digest.hexdigest()
    return result


def limit():
    amount = cap * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (amount, amount))


def run(label, *args, limited=True):
    t0 = time.monotonic()
    # Linux wait4 reports child high-water RSS, which may include inherited
    # pre-exec parent memory. This is not a true whole-service RSS bound.
    with (scratch / "last-stdout.txt").open("w+b") as out, (scratch / "last-stderr.txt").open("w+b") as err:
        child = subprocess.Popen([str(binary), *map(str, args)], cwd=scratch, stdout=out, stderr=err,
                                 preexec_fn=limit if limited else None)
        while True:
            pid, status, usage = os.wait4(child.pid, os.WNOHANG)
            if pid:
                break
            if time.monotonic() - t0 > 240:
                child.kill()
                os.wait4(child.pid, 0)
                child.returncode = -9
                raise TimeoutError(label)
            time.sleep(.02)
        child.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        p = subprocess.CompletedProcess(child.args, child.returncode, out.read().decode(), err.read().decode())
    result = dict(label=label, cap_mib=cap if limited else None,
                  exit=p.returncode, stdout=p.stdout, stderr=p.stderr, child_ru_maxrss_kib=usage.ru_maxrss,
                  elapsed_s=round(time.monotonic() - t0, 3))
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return p


def unchanged(root, expected):
    assert manifest(root) == expected, f"source changed: {root}"


def clean_failure(target):
    assert not target.exists(), f"partial destination: {target}"
    assert not list(scratch.glob(".triplebit-copy-*")), "failed copy left process-owned private stage"


if args.seed_small_wal:
    # Fixture setup only. Require a nonempty, WAL-free default graph,
    # preserve the supplied seed, and demonstrate two actual committed
    # segments with a real deletion, a new predicate, and a duplicate no-op.
    info = run("private WAL fixture inventory SETUP ONLY", "dataset-info", source,
               "--graph-memory-mib", min(32, cap // 2))
    assert info.returncode == 0
    state = json.loads(info.stdout)
    graph, = state["graphs"]
    assert graph["graph"] is None and graph["wal_segments"] == 0 and graph["triples"] > 0
    initial = graph["triples"]
    v = state["version"]
    exported = scratch / "setup.nq"
    out = run("private WAL fixture export SETUP ONLY", "dataset-export", source, "nquads",
              "--expect-version", v, "--graph-memory-mib", min(32, cap // 2),
              "--sequential-graphs", "--output", exported)
    assert out.returncode == 0
    with exported.open("rb") as f:
        old = next((row for row in f if row.startswith(b"<") and
                    row.split(b" ", 2)[-1].startswith((b"<", b'"'))), None)
    assert old is not None and old.rstrip().endswith(b" ."), "fixture requires a ground IRI-subject row"
    exported.unlink()
    delete, insert = scratch / "setup-delete.nt", scratch / "setup-insert.nt"
    a = b'<urn:tb-bounded-wal-added-a> <urn:tb-bounded-wal-new-p> "fresh a" .\n'
    b = b'<urn:tb-bounded-wal-added-b> <urn:tb-bounded-wal-new-p> "fresh b" .\n'
    c = b'<urn:tb-bounded-wal-added-c> <urn:tb-bounded-wal-new-p2> "fresh c" .\n'
    # Use a local graph-edits file rather than buffering data on stdout.
    script = scratch / "setup.edits"
    script.write_text(f"BEGIN GRAPH EDITS\nDELETE DEFAULT {delete.name}\nINSERT DEFAULT {insert.name}\nCOMMIT\n")
    for label, deleted, inserted, counts in (
            ("first", old, a + b, (2, 1)),
            ("second", b, a + c, (1, 1))):
        delete.write_bytes(deleted)
        insert.write_bytes(inserted)
        changed = run("private WAL fixture " + label + " edit SETUP ONLY", "dataset-transaction",
                      source, script, "--graph-memory-mib", min(32, cap // 2),
                      "--expect-version", v, "--with-receipt")
        assert changed.returncode == 0, changed
        receipt = json.loads(changed.stdout)
        assert (receipt["inserted"], receipt["deleted"]) == counts, receipt
        v = receipt["committed_version"]
    info = run("private active WAL fixture inventory SETUP ONLY", "dataset-info", source,
               "--graph-memory-mib", min(32, cap // 2), "--expect-version", v)
    assert info.returncode == 0
    assert json.loads(info.stdout)["graphs"] == [{"graph": None, "triples": initial + 1, "wal_segments": 2}]

before = manifest(source)
verification = run("source verify fixed cap", "dataset-verify", source, "--with-version",
                   "--address-space-mib", cap)
assert verification.returncode == 0, verification
version = json.loads(verification.stdout)["version"]
scoped = run("source count fixed cap", "dataset-verify", source, "--graph", "DEFAULT",
             "--expect-version", version, "--with-triple-count", "--address-space-mib", cap)
assert scoped.returncode == 0, scoped
count = json.loads(scoped.stdout)["triples"]
unchanged(source, before)

archive = scratch / "archive-capped"
backup = run("backup fixed cap", "dataset-backup", source, archive,
             "--expect-version", version, "--with-archive-id")
unchanged(source, before)
if backup.returncode != 0:
    clean_failure(archive)
    archive = scratch / "archive-control"
    # Necessary only to obtain a reference input archive for the independent
    # capped restore test. This is deliberately not a capped backup result.
    setup = run("reference archive SETUP ONLY (uncapped)", "dataset-backup",
                source, archive, "--expect-version", version, "--with-archive-id",
                limited=False)
    assert setup.returncode == 0, setup
    archive_id = json.loads(setup.stdout)["archive_id"]
else:
    archive_id = json.loads(backup.stdout)["archive_id"]
unchanged(source, before)
archive_before = manifest(archive)
check = run("archive verify fixed cap", "dataset-backup-verify", archive,
            "--expect-archive-id", archive_id, "--with-graph-counts", "--address-space-mib", cap)
assert check.returncode == 0, check
print("verified archive inventory:", check.stdout.strip(), flush=True)
unchanged(archive, archive_before)

restored = scratch / "restored-capped"
restore = run("restore fixed cap", "dataset-restore", archive, restored,
              "--expect-archive-id", archive_id, "--with-receipt")
unchanged(source, before)
unchanged(archive, archive_before)
if restore.returncode != 0:
    clean_failure(restored)
else:
    check_target = run("restored verify fixed cap", "dataset-verify", restored,
                       "--with-version", "--address-space-mib", cap)
    assert check_target.returncode == 0
    restored_version = json.loads(check_target.stdout)["version"]
    assert restored_version not in (archive_id, version)
    target_count = run("restored count fixed cap", "dataset-verify", restored,
                       "--graph", "DEFAULT", "--expect-version", restored_version,
                       "--with-triple-count", "--address-space-mib", cap)
    assert target_count.returncode == 0 and json.loads(target_count.stdout)["triples"] == count
    # Exact logical comparison, streamed under the same cap; external sort
    # holds no full in-memory RDF. No comparison if copy did not succeed.
    digests = []
    for label, path, pinned_version in (("source", source, version),
                                        ("restored", restored, restored_version)):
        exported = scratch / (label + ".nq")
        ordered = scratch / (label + ".sorted.nq")
        export = run(label + " export fixed cap", "dataset-export", path, "nquads",
                     "--graph-memory-mib", min(64, cap // 2), "--expect-version", pinned_version,
                     "--sequential-graphs", "--output", exported)
        assert export.returncode == 0, export
        subprocess.run(["sort", "-S", "16M", "-T", str(scratch), "-o", str(ordered), str(exported)],
                       cwd=scratch, env={**os.environ, "LC_ALL": "C"}, preexec_fn=limit,
                       timeout=240, check=True)
        digest = hashlib.sha256()
        with ordered.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        digests.append(digest.hexdigest())
    assert digests[0] == digests[1], digests
    print("exact sorted N-Quads SHA256:", digests[0], flush=True)
unchanged(source, before)
unchanged(archive, archive_before)
print(json.dumps(dict(cap_mib=cap, verified_default_triples=count, backup_exit=backup.returncode,
                      restore_exit=restore.returncode, source_unchanged=True,
                      archive_unchanged=True, no_partial_destinations=True)), flush=True)
