"""Verified WAL-free v5 copies preserve physical graph content and re-identify it."""
import json
from pathlib import Path
import os
import resource
import signal
import struct
import subprocess
import sys
import tempfile
import zlib

from blank_namespace_verify import field, graph_namespaces, raw_insert, varint
from post_publish_fsync import frame, ok, receipt, triples, version, write, WORKER
from static_verify import manifest, sign_record, table


def graph_catalog(root, archive=False):
    raw = (root / ("BACKUP" if archive else "HEAD")).read_bytes()
    assert raw[:6] in (b"TBDSET", b"TBDBAK")
    assert struct.unpack("<I", raw[-4:])[0] == zlib.crc32(raw[:-4])
    token, pos = field(raw, 9)
    count, pos = varint(raw, pos)
    graphs = {}
    for _ in range(count):
        name, pos = field(raw, pos)
        base, pos = field(raw, pos)
        identity = struct.unpack_from("<QQQ", raw, pos)
        pos += 24
        origin, pos = field(raw, pos)
        escape, pos = field(raw, pos)
        segments, pos = varint(raw, pos)
        for _ in range(segments):
            _, pos = field(raw, pos)
        graphs[name] = (root / base.decode(), identity, origin, escape, segments)
    return token.decode(), graphs


def snapshot_content(path, identity):
    raw = path.read_bytes()
    assert raw[:10] == b"TRIPLEBIT\x05"
    assert struct.unpack_from("<QQQ", raw, 10) == identity
    assert struct.unpack_from("<I", raw, 34)[0] == zlib.crc32(raw[10:34])
    footer = len(raw) - 124
    base_end = struct.unpack_from("<Q", raw, footer)[0]
    assert struct.unpack_from("<I", raw, base_end - 4)[0] == zlib.crc32(raw[:base_end - 4])
    # Only the fixed-width identity record and enclosing sequential CRC
    # can differ; graph payload, dictionary IDs, offsets and index/footer
    # records must be exactly the same bytes.
    return raw[:10], raw[38:base_end - 4], raw[base_end:]


def exact_physical(source, archive, restored):
    versions = []
    catalogs = []
    for root, is_archive in ((source, False), (archive, True), (restored, False)):
        token, graphs = graph_catalog(root, is_archive)
        versions.append(token)
        catalogs.append(graphs)
    assert len(set(versions)) == 3
    assert set(catalogs[0]) == set(catalogs[1]) == set(catalogs[2]) == {b"", b"<urn:other>", b"<urn:empty>"}
    for name in catalogs[0]:
        rows = [catalog[name] for catalog in catalogs]
        assert len({row[1] for row in rows}) == 3
        assert not rows[0][1][2] & (1 << 63) and rows[1][1][2] & (1 << 63) and not rows[2][1][2] & (1 << 63)
        assert rows[0][2:] == rows[1][2:] == rows[2][2:] and rows[0][-1] == 0
        actual = [snapshot_content(row[0], row[1]) for row in rows]
        assert actual[0] == actual[1] == actual[2], name
    print("Exact v5 payload/index bytes, new identity record and sequential CRC, preserved blank scopes on all three graphs")


def failure(binary, command, root, target, *args, code=1, file_limit=False):
    def limit():
        # The test uses a 48 KiB literal and small index tables: bounded
        # verification fits this limit, then copying the snapshot file
        # exceeds it. Ignoring SIGXFSZ makes the kernel return EFBIG.
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (16384, 16384))
    result = subprocess.run([str(binary), command, str(root), str(target), *map(str, args)],
                            cwd=root.parent, capture_output=True, timeout=20,
                            preexec_fn=limit if file_limit else None)
    assert result.returncode == code and not result.stdout, result
    if file_limit:
        assert b"File too large" in result.stderr, result
    assert not target.exists(), result
    assert not list(root.parent.glob(".triplebit-copy-*")), "failed copy left private stage"
    return result.stderr


def damage_index(path):
    raw = bytearray(path.read_bytes())
    pos, count, stride = table(raw, 0)
    assert count > 0
    # Semantic mismatch with valid record CRC, not just a broken checksum.
    length = struct.unpack_from("<Q", raw, pos + 3 * 8)[0]
    struct.pack_into("<Q", raw, pos + 3 * 8, length + 1)
    sign_record(raw, pos, stride)
    return bytes(raw)


def corruption(binary, root, other, archive=False):
    _, graphs = graph_catalog(root, archive)
    component = graphs[b""][0]
    original = component.read_bytes()
    baseline = manifest(root)
    target = root.parent / "must-not-publish"
    for bad in (damage_index(component), original[:40] + bytes([original[40] ^ 1]) + original[41:]):
        component.write_bytes(bad)
        damaged = manifest(root)
        try:
            error = failure(binary, "dataset-restore" if archive else "dataset-backup",
                            root, target)
            assert b"invalid TripleBit snapshot" in error or b"checksum" in error, error
            assert manifest(root) == damaged and manifest(other[0]) == other[1]
        finally:
            component.write_bytes(original)
        assert manifest(root) == baseline


def exercise(binary, scratch):
    source = scratch / "source"
    ok(binary, "dataset-create", source)
    ok(binary, "dataset-update", source, "-", body=(
        b"CREATE GRAPH <urn:empty>; INSERT DATA { _:shared <urn:left> <urn:o> . "
        b"GRAPH <urn:other> { _:shared <urn:right> <urn:o> } }"))
    origin, marker, *_ = graph_namespaces((source / "HEAD").read_bytes())[b""]
    assert origin and marker
    label = marker.decode() + "x"
    raw_insert(binary, source, scratch / "raw.nt",
               f'_:{label} <urn:p> "_:{label}" .\n<urn:large> <urn:p> "' + "a" * (48 * 1024) + '" .\n')
    before = version(binary, source)
    policy = json.loads(ok(binary, "dataset-write-receipt-policy", source,
                           "--require-fenced", "--expect-version", before))
    start = policy["receipt_usage"]["version"]
    key1, key2 = "a" * 32, "b" * 32
    body1 = b"INSERT DATA { GRAPH <urn:other> { <urn:one> <urn:p> <urn:o> } }"
    body2 = b"INSERT DATA { GRAPH <urn:other> { <urn:two> <urn:p> <urn:o> } }"
    first = write(binary, source, key1, body1, start)

    # Archive one receipt from a WAL-backed copy before the later
    # clean-graph copy, proving both cold and active sets.
    wal_archive = scratch / "wal-archive"
    wal_candidate = scratch / "wal-candidate"
    checked = version(binary, source)
    wal_expected = triples(binary, source)
    wal_id = json.loads(ok(binary, "dataset-backup", source, wal_archive, "--with-archive-id"))["archive_id"]
    wal_restored = scratch / "wal-restored"
    ok(binary, "dataset-restore", wal_archive, wal_restored, "--expect-archive-id", wal_id)
    assert triples(binary, wal_restored) == wal_expected and receipt(binary, wal_restored, key1) == first
    args = (wal_archive, wal_candidate, "--expect-version", checked, "--expect-archive-id", wal_id)
    segment = json.loads(ok(binary, "dataset-write-receipt-segment-stage", source, *args))["segment_id"]
    ok(binary, "dataset-write-receipt-rotate", source, *args, "--expect-segment-id", segment)
    second = write(binary, source, key2, body2, version(binary, source))
    # The bounded active-WAL copy must retain both receipt stores and
    # global/local physical blank identity without rescanning live HEAD.
    active_expected = triples(binary, source)
    active_before = manifest(source)
    active_archive = scratch / "active-receipts-archive"
    active_id = json.loads(ok(binary, "dataset-backup", source, active_archive, "--with-archive-id"))["archive_id"]
    active_restored = scratch / "active-receipts-restored"
    active_manifest = manifest(active_archive)
    ok(binary, "dataset-restore", active_archive, active_restored, "--expect-archive-id", active_id)
    assert manifest(source) == active_before and manifest(active_archive) == active_manifest
    assert triples(binary, active_restored) == active_expected
    sv, sg = graph_catalog(source)
    av, ag = graph_catalog(active_archive, archive=True)
    rv, rg = graph_catalog(active_restored)
    assert len({sv, av, rv}) == 3 and set(sg) == set(ag) == set(rg)
    assert any(row[-1] > 0 for row in sg.values())
    for name in sg:
        assert len({sg[name][1], ag[name][1], rg[name][1]}) == 3
        assert sg[name][2:4] == ag[name][2:4] == rg[name][2:4]
        assert ag[name][-1] == rg[name][-1] == 0
    assert receipt(binary, active_restored, key1) == first and receipt(binary, active_restored, key2) == second
    active_status = json.loads(ok(binary, "dataset-write-receipt-segment-status", active_restored))
    assert active_status["segment_ids"] == [segment] and active_status["cold_usage"]["archived_receipts"] == 1
    active_stable = manifest(active_restored)
    assert write(binary, active_restored, key1, body1, first["previous_version"]) == first
    assert write(binary, active_restored, key2, body2, second["previous_version"]) == second
    assert manifest(active_restored) == active_stable
    if sys.platform.startswith("linux"):
        failure(binary, "dataset-backup", source, scratch / "must-not-publish", file_limit=True)
        assert manifest(source) == active_before
    ok(binary, "dataset-checkpoint", source)
    expected = triples(binary, source)
    assert len(expected) == 6
    assert any(line.startswith(f"_:{origin.decode()}{label} ".encode()) for line in expected)
    left = next(line.split()[0] for line in expected if b" <urn:left> " in line)
    right = next(line.split()[0] for line in expected if b" <urn:right> " in line)
    assert left == right
    source_version = version(binary, source)
    source_manifest = manifest(source)
    archive = scratch / "archive"
    archive_id = json.loads(ok(binary, "dataset-backup", source, archive, "--expect-version", source_version,
                               "--with-archive-id"))["archive_id"]
    assert manifest(source) == source_manifest
    archive_manifest = manifest(archive)
    assert json.loads(ok(binary, "dataset-backup-verify", archive, "--expect-archive-id", archive_id))["status"] == "verified"
    restored = scratch / "restored"
    ok(binary, "dataset-restore", archive, restored, "--expect-archive-id", archive_id)
    assert manifest(archive) == archive_manifest and triples(binary, restored) == expected
    assert receipt(binary, restored, key1) == first and receipt(binary, restored, key2) == second
    status = json.loads(ok(binary, "dataset-write-receipt-segment-status", restored))
    assert status["segment_ids"] == [segment] and status["cold_usage"]["archived_receipts"] == 1
    stable = manifest(restored)
    assert write(binary, restored, key1, body1, first["previous_version"]) == first
    assert write(binary, restored, key2, body2, second["previous_version"]) == second
    assert manifest(restored) == stable  # exact original receipts, no write
    exact_physical(source, archive, restored)

    # Stale input identities must fail before any final directory publication.
    target = scratch / "must-not-publish"
    failure(binary, "dataset-backup", source, target, "--expect-version", start, code=4)
    failure(binary, "dataset-restore", archive, target, "--expect-archive-id", wal_id, code=4)
    corruption(binary, source, (archive, archive_manifest))
    corruption(binary, archive, (source, source_manifest), archive=True)
    # This is a real kernel file-size error, not a mocked copy result.
    if sys.platform.startswith("linux"):
        failure(binary, "dataset-backup", source, target, file_limit=True)
        failure(binary, "dataset-restore", archive, target, file_limit=True)
    assert manifest(source) == source_manifest and manifest(archive) == archive_manifest
    print("Verified WAL copy, exact active/cold replay, stale pins, CRC-resigned index and payload damage refused; failed bounded-file copy leaves no destination")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="tb-static-copy-") as tmp:
        exercise(binary, Path(tmp))
