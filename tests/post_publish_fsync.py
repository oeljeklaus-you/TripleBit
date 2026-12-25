"""Real syscall fault injection: post-rename EIO is not proof of rollback.

Only synthetic data in TemporaryDirectory, one process-local fsync failure.
This exercises the visible state and recovery, not a simulated power loss.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from static_verify import manifest

DIAGNOSTIC = b"injected EIO at post-publication directory fsync\n"


def run(binary, command, root, *args, body=None, env=None):
    return subprocess.run([str(binary), command, str(root), *map(str, args)],
                          input=body, env=env, cwd=root.parent, capture_output=True, timeout=20)


def ok(binary, command, root, *args, body=None):
    result = run(binary, command, root, *args, body=body)
    assert result.returncode == 0, result
    return result.stdout


def document(binary, command, root, *args):
    return json.loads(ok(binary, command, root, *args))


def fault_env(library, directory, marker, old_inode=None):
    if old_inode is None:
        old_inode = marker.lstat().st_ino if marker.exists() else 0
    environment = os.environ.copy()
    preload = environment.get("LD_PRELOAD")
    environment.update(
        LD_PRELOAD=str(library) + (":" + preload if preload else ""),
        TRIPLEBIT_TEST_FSYNC_DIRECTORY=str(directory),
        TRIPLEBIT_TEST_FSYNC_MARKER=str(marker),
        TRIPLEBIT_TEST_FSYNC_OLD_INODE=str(old_inode),
    )
    return environment


def failure(binary, library, command, root, directory, marker, *args,
            body=None, diagnostic, old_inode=None, framed=False):
    result = run(binary, command, root, *args, body=body,
                 env=fault_env(library, directory, marker, old_inode))
    assert result.stderr.count(DIAGNOSTIC) == 1, result
    if framed:
        assert result.returncode == 0 and result.stdout.startswith(b"ERR "), result
        assert diagnostic in result.stdout, result
    else:
        assert result.returncode == 1 and not result.stdout, result
        assert diagnostic in result.stderr, result
    return result


def version(binary, root):
    return document(binary, "dataset-verify", root, "--with-version")["version"]


def triples(binary, root):
    return sorted(ok(binary, "dataset-export", root, "nquads").splitlines())


def receipt(binary, root, key):
    return document(binary, "dataset-write-receipt", root, key)


def stage(binary, root):
    ok(binary, "dataset-create", root)
    before = version(binary, root)
    policy = document(binary, "dataset-write-receipt-policy", root, "--require-fenced", "--expect-version", before)
    assert policy["require_fenced_receipts"]
    return policy["receipt_usage"]["version"]


def frame(key, text, expected):
    digest = hashlib.sha256(text).hexdigest()
    payload = (key + digest + expected + "\n").encode() + text
    return b"T " + str(len(payload)).encode() + b"\n" + payload


WORKER = ("--bounded-data-writes", "--coordinate-writes", "--write-receipts", "--memory-mib", "64",
          "--timeout-ms", "5000")


def write(binary, root, key, text, expected):
    result = ok(binary, "dataset-protocol-worker", root, *WORKER,
                body=frame(key, text, expected))
    assert result.startswith(b"OK - "), result
    return receipt(binary, root, key)


def check_recorded(binary, library, root):
    start = stage(binary, root)
    first, second, stale = ("1" * 32, "2" * 32, "3" * 32)
    seed = b'INSERT DATA { <urn:seed> <urn:p> <urn:o> }'
    added = b'INSERT DATA { <urn:after> <urn:p> <urn:o> }'
    original = write(binary, root, first, seed, start)
    previous = version(binary, root)
    old_inode = (root / "HEAD").stat().st_ino
    # The second receipt uses paged active storage and the prestaged HEAD
    # path. Fault precisely the sync of the renamed authoritative HEAD.
    failure(binary, library, "dataset-protocol-worker", root, root, root / "HEAD",
            *WORKER, body=frame(second, added, previous), framed=True,
            diagnostic=b"sync published dataset head")
    committed = version(binary, root)
    assert committed != previous
    saved = receipt(binary, root, second)
    assert saved == dict(status="committed", request_id=second, previous_version=previous,
                         committed_version=committed, inserted=1, deleted=0)
    assert receipt(binary, root, first) == original
    expected = sorted([b"<urn:seed> <urn:p> <urn:o> .", b"<urn:after> <urn:p> <urn:o> ."])
    assert triples(binary, root) == expected
    preserved = manifest(root)
    assert write(binary, root, second, added, previous) == saved
    assert manifest(root) == preserved
    mismatch = run(binary, "dataset-protocol-worker", root, *WORKER, body=frame(second, seed, previous))
    assert mismatch.returncode == 0 and mismatch.stdout.startswith(b"ERR "), mismatch
    assert b"already bound to a different digest" in mismatch.stdout
    old = run(binary, "dataset-protocol-worker", root, *WORKER, body=frame(stale, added, previous))
    assert old.returncode == 0 and b"recorded write catalog version is stale" in old.stdout, old
    assert receipt(binary, root, stale)["status"] == "not_observed" and manifest(root) == preserved

    # A subsequent vacuum must first make the newly visible HEAD durable.
    # If that sync also fails, it must not unlink ANY obsolete component.
    failure(binary, library, "dataset-vacuum", root, root, root / "HEAD",
            diagnostic=b"sync dataset before vacuum", old_inode=old_inode)
    assert manifest(root) == preserved and version(binary, root) == committed
    ok(binary, "dataset-vacuum", root)
    assert version(binary, root) == committed and triples(binary, root) == expected
    assert receipt(binary, root, first) == original and receipt(binary, root, second) == saved
    print("Recorded DATA post-HEAD EIO: exact receipt replay, stale/mismatch refusal, failed vacuum no unlink, recovery passed")
    return original, saved, expected


def check_compaction(binary, library, root, wal_only):
    start = stage(binary, root)
    first, second = "a" * 32, "b" * 32
    seed = write(binary, root, first, b"INSERT DATA { <urn:seed> <urn:p> <urn:o> }", start)
    tail = write(binary, root, second, b"INSERT DATA { <urn:tail> <urn:p> <urn:o> }", seed["committed_version"])
    previous = version(binary, root)
    expected = triples(binary, root)
    old_inode = (root / "HEAD").stat().st_ino
    args = ("--wal-only", "--min-wal-segments", "2", "--memory-mib", "64", "--with-receipt") if wal_only else ()
    failure(binary, library, "dataset-checkpoint", root, root, root / "HEAD",
            *args, diagnostic=b"sync published dataset head")
    committed = version(binary, root)
    assert committed != previous and triples(binary, root) == expected
    info = document(binary, "dataset-info", root, "--with-version")
    assert info["graphs"] == [{"graph": None, "triples": 2, "wal_segments": int(wal_only)}]
    assert receipt(binary, root, first) == seed and receipt(binary, root, second) == tail
    preserved = manifest(root)
    failure(binary, library, "dataset-vacuum", root, root, root / "HEAD",
            diagnostic=b"sync dataset before vacuum", old_inode=old_inode)
    assert manifest(root) == preserved
    ok(binary, "dataset-vacuum", root)
    assert version(binary, root) == committed and triples(binary, root) == expected
    assert receipt(binary, root, first) == seed and receipt(binary, root, second) == tail
    print(("WAL-only compaction" if wal_only else "Full checkpoint") +
          " post-HEAD EIO: exact RDF and receipts, failed vacuum no unlink, recovery passed")


def check_cold_receipts(binary, library, scratch):
    root = scratch / "cold"
    start = stage(binary, root)
    key1, key2 = "c" * 32, "d" * 32
    body1 = b"INSERT DATA { <urn:first> <urn:p> <urn:o> }"
    body2 = b"INSERT DATA { <urn:second> <urn:p> <urn:o> }"
    first = write(binary, root, key1, body1, start)

    def prepare(label):
        archive, candidate = scratch / (label + "-archive"), scratch / (label + "-candidate")
        checked = version(binary, root)
        archive_id = document(binary, "dataset-backup", root, archive, "--with-archive-id")["archive_id"]
        args = (archive, candidate, "--expect-version", checked, "--expect-archive-id", archive_id)
        staged = document(binary, "dataset-write-receipt-segment-stage", root, *args)
        return checked, staged["segment_id"], (*args, "--expect-segment-id", staged["segment_id"])

    previous, segment, args = prepare("rotation-one")
    failure(binary, library, "dataset-write-receipt-rotate", root, root, root / "HEAD",
            *args, diagnostic=b"sync published dataset head")
    rotated = document(binary, "dataset-write-receipt-segment-status", root)
    assert rotated["receipt_usage"]["version"] != previous and rotated["receipt_usage"]["used"] == 0
    assert rotated["segment_ids"] == [segment] and rotated["cold_usage"]["archived_receipts"] == 1
    assert receipt(binary, root, key1) == first and triples(binary, root) == [b"<urn:first> <urn:p> <urn:o> ."]
    before = manifest(root)
    assert write(binary, root, key1, body1, start) == first and manifest(root) == before
    stale = run(binary, "dataset-write-receipt-rotate", root, *args)
    assert stale.returncode == 4 and not stale.stdout, stale
    assert manifest(root) == before

    second = write(binary, root, key2, body2, version(binary, root))
    _, segment2, args2 = prepare("rotation-two")
    document(binary, "dataset-write-receipt-rotate", root, *args2)
    status = document(binary, "dataset-write-receipt-segment-status", root)
    previous = status["receipt_usage"]["version"]
    assert status["segment_ids"] == [segment, segment2] and status["cold_usage"]["archived_receipts"] == 2
    old_inode = (root / "HEAD").stat().st_ino
    failure(binary, library, "dataset-write-receipt-segments-compact", root, root, root / "HEAD",
            "--expect-version", previous, diagnostic=b"sync published dataset head")
    compacted = document(binary, "dataset-write-receipt-segment-status", root)
    committed = compacted["receipt_usage"]["version"]
    assert committed != previous and compacted["receipt_usage"]["used"] == 0
    assert len(compacted["segment_ids"]) == 1 and compacted["cold_usage"]["archived_receipts"] == 2
    assert receipt(binary, root, key1) == first and receipt(binary, root, key2) == second
    expected = sorted([b"<urn:first> <urn:p> <urn:o> .", b"<urn:second> <urn:p> <urn:o> ."])
    assert triples(binary, root) == expected
    preserved = manifest(root)
    assert write(binary, root, key1, body1, start) == first
    assert write(binary, root, key2, body2, second["previous_version"]) == second
    assert manifest(root) == preserved
    failure(binary, library, "dataset-vacuum", root, root, root / "HEAD",
            "--reclaim-cold", "--expect-version", committed,
            diagnostic=b"sync dataset before vacuum", old_inode=old_inode)
    assert manifest(root) == preserved
    ok(binary, "dataset-vacuum", root, "--reclaim-cold", "--expect-version", committed)
    assert triples(binary, root) == expected and receipt(binary, root, key1) == first
    assert receipt(binary, root, key2) == second and document(binary, "dataset-write-receipt-segment-status", root) == compacted
    print("Cold receipt rotation and compaction post-HEAD EIO: exact retained receipts, replay, stale refusal and failed cold vacuum no unlink")


def check_new_directories(binary, library, scratch, source, receipts, expected):
    # A post-rename parent EIO must leave the completed dataset in place;
    # no caller may infer rollback or delete the already visible target.
    created = scratch / "created"
    failure(binary, library, "dataset-create", created, scratch, created,
            diagnostic=b"sync published dataset parent")
    captured = version(binary, created)
    assert triples(binary, created) == []
    assert (created / "READERS").is_file() and (created / "WRITERS").is_file()
    untouched = manifest(created)
    result = run(binary, "dataset-create", created)
    assert result.returncode == 1 and b"File exists" in result.stderr, result
    assert manifest(created) == untouched and version(binary, created) == captured

    archive = scratch / "archive"
    before = manifest(source)
    failure(binary, library, "dataset-backup", source, scratch, archive, archive, "--with-archive-id",
            diagnostic=b"sync published dataset destination")
    assert manifest(source) == before
    archived = document(binary, "dataset-backup-verify", archive, "--with-archive-id")
    archive_id = archived["archive_id"]
    assert archived["graphs"] == 1
    assert sorted(ok(binary, "dataset-backup-export", archive, "--graph", "DEFAULT",
                     "--expect-archive-id", archive_id).splitlines()) == expected
    for entry in receipts:
        result = document(binary, "dataset-backup-write-receipt", archive, entry["request_id"],
                          "--expect-archive-id", archive_id)
        assert result["receipt"] == entry
    stable = manifest(archive)
    result = run(binary, "dataset-backup", source, archive)
    assert result.returncode == 1 and b"already exists" in result.stderr
    assert manifest(archive) == stable

    restored = scratch / "restored"
    failure(binary, library, "dataset-restore", archive, scratch, restored, restored, "--expect-archive-id", archive_id,
            "--with-receipt", diagnostic=b"sync published dataset destination")
    assert manifest(archive) == stable
    target_version = version(binary, restored)
    assert target_version != archive_id and target_version != version(binary, source)
    assert triples(binary, restored) == expected and all(receipt(binary, restored, entry["request_id"]) == entry
                                                        for entry in receipts)
    preserved = manifest(restored)
    result = run(binary, "dataset-restore", archive, restored)
    assert result.returncode == 1 and b"already exists" in result.stderr
    assert manifest(restored) == preserved and version(binary, restored) == target_version
    print("Create, backup and restore post-directory-rename EIO: complete targets, no overwrite on retry, exact source/archive/receipt preservation")


if __name__ == "__main__":
    binary, library = map(lambda arg: Path(arg).resolve(), sys.argv[1:3])
    with tempfile.TemporaryDirectory(prefix="tb-post-publish-fsync-") as tmp:
        scratch = Path(tmp)
        source = scratch / "recorded"
        first, second, data = check_recorded(binary, library, source)
        check_compaction(binary, library, scratch / "full", False)
        check_compaction(binary, library, scratch / "wal", True)
        check_new_directories(binary, library, scratch, source, (first, second), data)
        check_cold_receipts(binary, library, scratch)
        print("Post-publication EIO: 12 deliberately failed directory fsyncs, exact visible state/retry; no power-loss claim")
