"""Verify graph-dependent physical blank encodings in WAL, snapshot and portable backup."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import zlib

from static_verify import call, manifest


def varint(raw, offset):
    value, shift = 0, 0
    while True:
        byte = raw[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
        shift += 7


def field(raw, offset):
    size, offset = varint(raw, offset)
    return raw[offset:offset + size], offset + size


def graph_namespaces(raw):
    assert raw[:8] in (b"TBDSET03", b"TBDBAK02")
    assert struct.unpack("<I", raw[-4:])[0] == zlib.crc32(raw[:-4])
    _, pos = field(raw, 9)
    count, pos = varint(raw, pos)
    result = {}
    for _ in range(count):
        name, pos = field(raw, pos)
        _, pos = field(raw, pos)  # component filename
        origin, pos = field(raw, pos + 24)  # snapshot identity
        escape_offset = pos
        escape, pos = field(raw, pos)
        result[name] = (origin, escape, escape_offset, pos)
        segments, pos = varint(raw, pos)
        for _ in range(segments):
            _, pos = field(raw, pos)
    assert pos == len(raw) - 4
    return result


def with_escape(raw, marker):
    _, current, start, end = graph_namespaces(raw)[b""]
    assert current == b"" and len(marker) < 128
    body = raw[:start] + bytes([len(marker)]) + marker + raw[end:-4]
    return body + struct.pack("<I", zlib.crc32(body))


def raw_insert(binary, root, source, triples):
    source.write_text(triples, encoding="utf-8")
    call(binary, root, "dataset-transaction", "-", data=f"BEGIN GRAPH EDITS\nINSERT DEFAULT {source}\nCOMMIT\n")


def refuse(binary, root, command, *args):
    result = call(binary, root, command, *args, check=False)
    assert result.returncode == 1 and not result.stdout, (command, args, result)
    assert "invalid encoded dataset blank node" in result.stderr, result


def check_live(binary, root, scratch, markers, expected_triples):
    catalog = root / "HEAD"
    original = catalog.read_bytes()
    hashes = manifest(root)
    version = field(original, 9)[0].decode()
    report = json.loads(call(binary, root, "dataset-verify", "--graph", "DEFAULT",
                             "--expect-version", version, "--with-triple-count").stdout)
    assert report["triples"] == expected_triples
    checks = 0
    for marker in markers:
        catalog.write_bytes(with_escape(original, marker))
        damaged = manifest(root)
        target = scratch / "must-not-publish"
        try:
            refuse(binary, root, "dataset-verify", "--with-version")
            refuse(binary, root, "dataset-verify", "--graph", "DEFAULT", "--expect-version", version, "--with-triple-count")
            refuse(binary, root, "dataset-backup", target, "--with-archive-id")
            refuse(binary, root, "dataset-vacuum", "--dry-run")
            refuse(binary, root, "dataset-vacuum")
            assert manifest(root) == damaged and not target.exists()
            checks += 5
        finally:
            catalog.write_bytes(original)
        assert manifest(root) == hashes
    return checks


def check_backup(binary, root, scratch, markers, archive_id, expected_triples):
    catalog = root / "BACKUP"
    original = catalog.read_bytes()
    hashes = manifest(root)
    report = json.loads(call(binary, root, "dataset-backup-verify", "--graph", "DEFAULT",
                             "--expect-archive-id", archive_id, "--with-triple-count").stdout)
    assert report["triples"] == expected_triples
    checks = 0
    for marker in markers:
        catalog.write_bytes(with_escape(original, marker))
        damaged = manifest(root)
        target = scratch / "must-not-publish"
        try:
            refuse(binary, root, "dataset-backup-verify", "--expect-archive-id", archive_id)
            refuse(binary, root, "dataset-backup-verify", "--graph", "DEFAULT",
                   "--expect-archive-id", archive_id, "--with-triple-count")
            refuse(binary, root, "dataset-restore", target, "--expect-archive-id", archive_id)
            assert manifest(root) == damaged and not target.exists()
            checks += 3
        finally:
            catalog.write_bytes(original)
        assert manifest(root) == hashes
    return checks


def corrupted(binary, scratch):
    root = scratch / "live"
    call(binary, root, "dataset-create")
    origin = graph_namespaces((root / "HEAD").read_bytes())[b""][0].decode()
    # Each marker independently makes an otherwise legitimate raw blank
    # impossible to decode: bad tag, invalid local escape, empty global,
    # and a global spelling aliasing another local physical blank identity.
    markers = (b"tb1-2_", b"tb3-4_", b"tb5-6_", b"tb7-8_")
    triples = (
        '_:tb1-2_x <urn:p> <urn:o> .\n'
        '_:tb3-4_lwrong <urn:p> <urn:o> .\n'
        '_:tb5-6_g <urn:p> <urn:o> .\n'
        f'_:tb7-8_g{origin}local <urn:p> <urn:o> .\n'
        '_:local <urn:p> <urn:o> .\n'
    )
    raw_insert(binary, root, scratch / "raw.nt", triples)
    expected = sorted(call(binary, root, "dataset-export", "nquads").stdout.splitlines())
    assert len(expected) == 5
    checks = check_live(binary, root, scratch, markers, 5)  # WAL
    call(binary, root, "dataset-checkpoint")
    checks += check_live(binary, root, scratch, markers, 5)  # static snapshot
    archive = scratch / "archive"
    archive_id = json.loads(call(binary, root, "dataset-backup", archive, "--with-archive-id").stdout)["archive_id"]
    checks += check_backup(binary, archive, scratch, markers, archive_id, 5)
    restored = scratch / "restored"
    call(binary, archive, "dataset-restore", restored, "--expect-archive-id", archive_id)
    assert sorted(call(binary, restored, "dataset-export", "nquads").stdout.splitlines()) == expected

    # This term exceeds the static verifier's 1 MiB lexical limit, forcing
    # its eager compatibility path. Both copy operations must reject there
    # too, not just the bounded v5 proof.
    big = scratch / "eager"
    call(binary, big, "dataset-create")
    raw_insert(binary, big, scratch / "eager.nt",
               '<urn:large> <urn:p> "' + "a" * (1024 * 1024 + 1) + '" .\n'
               '_:tb1-2_x <urn:p> <urn:o> .\n')
    call(binary, big, "dataset-checkpoint")
    raw = max(big.glob("graph-*.tb"), key=lambda path: path.stat().st_size).read_bytes()
    assert 0 < raw.index(b"a" * 256) < raw.index(b"tb1-2_x"), "fixture must reach eager fallback before the invalid blank"
    checks += check_live(binary, big, scratch, (markers[0],), 2)
    eager_archive = scratch / "eager-archive"
    eager_id = json.loads(call(binary, big, "dataset-backup", eager_archive, "--with-archive-id").stdout)["archive_id"]
    checks += check_backup(binary, eager_archive, scratch, (markers[0],), eager_id, 2)
    print(f"blank namespace: {checks} CRC-resigned verify/copy/vacuum refusals, valid restore exact")


def positive(binary, scratch, creator):
    root = scratch / "positive"
    call(creator, root, "dataset-create")
    call(creator, root, "dataset-update", "-", data=(
        "INSERT DATA { _:shared <urn:left> <urn:o> . GRAPH <urn:g> { _:shared <urn:right> <urn:o> } }"))
    origin, marker, *_ = graph_namespaces((root / "HEAD").read_bytes())[b""]
    # Existing global blank uses the g escape (shared across graph scopes).
    # A raw local label looking like the escape is legal, and the actual
    # graph-edits writer must encode it as l. A string literal isn't a blank.
    assert marker and origin
    label = marker.decode() + "x"
    raw_insert(creator, root, scratch / "positive.nt",
               f'_:local <urn:p> <urn:o> .\n_:{label} <urn:p> "_:{label}" .\n')
    original = sorted(call(binary, root, "dataset-export", "nquads").stdout.splitlines())
    assert len(original) == 4
    left = next(row for row in original if " <urn:left> " in row).split()[0]
    right = next(row for row in original if " <urn:right> " in row).split()[0]
    assert left == right and left.startswith("_:")
    assert f'_:{origin.decode()}{label} <urn:p> "_:{label}" .' in original
    version = field((root / "HEAD").read_bytes(), 9)[0].decode()
    assert json.loads(call(binary, root, "dataset-verify", "--graph", "DEFAULT",
                           "--expect-version", version, "--with-triple-count").stdout)["triples"] == 3
    # Before the original writer folds its WAL, exercise the new verified
    # active-WAL copy against both current and actual older creator files.
    live_before = manifest(root)
    live_archive = scratch / "positive-live-archive"
    live_id = json.loads(call(binary, root, "dataset-backup", live_archive,
                              "--expect-version", version, "--with-archive-id").stdout)["archive_id"]
    live_restored = scratch / "positive-live-restored"
    live_archive_before = manifest(live_archive)
    call(binary, live_archive, "dataset-restore", live_restored, "--expect-archive-id", live_id)
    assert manifest(root) == live_before and manifest(live_archive) == live_archive_before
    assert sorted(call(binary, live_restored, "dataset-export", "nquads").stdout.splitlines()) == original
    call(creator, root, "dataset-checkpoint")
    call(binary, root, "dataset-verify", "--with-version")
    assert sorted(call(binary, root, "dataset-export", "nquads").stdout.splitlines()) == original
    archive = scratch / "positive-archive"
    archive_id = json.loads(call(creator, root, "dataset-backup", archive, "--with-archive-id").stdout)["archive_id"]
    call(binary, archive, "dataset-backup-verify", "--expect-archive-id", archive_id)
    target = scratch / "positive-restored"
    call(binary, archive, "dataset-restore", target, "--expect-archive-id", archive_id)
    call(binary, target, "dataset-verify", "--with-version")
    assert sorted(call(binary, target, "dataset-export", "nquads").stdout.splitlines()) == original
    print(f"blank namespace: valid local l, shared global g and literal preserved (creator={creator.name})")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="tb-blank-namespace-") as tmp:
        scratch = Path(tmp)
        corrupted(binary, scratch)
        positive(binary, scratch, binary)
    if len(sys.argv) > 2:
        with tempfile.TemporaryDirectory(prefix="tb-blank-legacy-") as tmp:
            positive(binary, Path(tmp), Path(sys.argv[2]).resolve())
