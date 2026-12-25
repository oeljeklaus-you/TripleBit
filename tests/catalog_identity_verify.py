"""Reject malformed persisted catalog IDs, even with a recomputed valid CRC."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import zlib

from static_verify import call, manifest


def catalog_with_id(raw, token):
    # Current writer-generated HEAD/BACKUP formats have magic, flags, a
    # canonical varint token length and the ID before the graph inventory.
    assert raw[:8] in (b"TBDSET03", b"TBDBAK02"), raw[:8]
    size = raw[9]
    assert 3 <= size <= 41 and len(token) < 128
    payload = raw[:9] + bytes([len(token)]) + token + raw[10+size:-4]
    return payload + struct.pack("<I", zlib.crc32(payload))


def refused(binary, root, command, *args, data=None):
    result = call(binary, root, command, *args, data=data, check=False)
    assert result.returncode == 1 and not result.stdout, (command, args, result)
    assert "invalid dataset catalog identity" in result.stderr, result


def run(binary, fixture):
    live, archive = fixture / "live", fixture / "archive"
    call(binary, live, "dataset-create")
    default = '<urn:a> <urn:p> "default" .'
    named = '<urn:b> <urn:p> "named" .'
    call(binary, live, "dataset-update", "-", data=(
        f"CREATE GRAPH <urn:other>; INSERT DATA {{ {default} GRAPH <urn:other> {{ {named} }} }}"))
    call(binary, live, "dataset-checkpoint", "--memory-mib", "64")
    original_version = json.loads(call(binary, live, "dataset-info", "--with-version").stdout)["version"]
    archive_id = json.loads(call(binary, live, "dataset-backup", archive, "--with-archive-id").stdout)["archive_id"]
    for path, doc in ((live / "HEAD", original_version), (archive / "BACKUP", archive_id)):
        raw = path.read_bytes()
        assert raw[10:10+raw[9]].decode() == doc
        assert struct.unpack("<I", raw[-4:])[0] == zlib.crc32(raw[:-4])
        original = manifest(path.parent)
        variants = (b"not-a-catalog", b"123456", b"1-2-3", b"1-+2", b"1-2\x00", b"0-0",
                    b"01-2", b"1-02", b"18446744073709551616-1", b"1-18446744073709551616",
                    b"1" * 42 + b"-1")
        for token in variants:
            path.write_bytes(catalog_with_id(raw, token))
            damaged = manifest(path.parent)
            try:
                if path.name == "HEAD":
                    refused(binary, live, "dataset-verify", "--with-version")
                    refused(binary, live, "dataset-verify", "--graph", "DEFAULT", "--expect-version", doc, "--with-triple-count")
                    refused(binary, live, "dataset-list", "--json")
                    refused(binary, live, "dataset-update", "-", data='INSERT DATA { <urn:x> <urn:p> "should-not-publish" }')
                    target = fixture / "refused-backup"
                    refused(binary, live, "dataset-backup", target, "--with-archive-id")
                else:
                    refused(binary, archive, "dataset-backup-verify", "--with-archive-id")
                    refused(binary, archive, "dataset-backup-verify", "--graph", "DEFAULT", "--expect-archive-id", doc, "--with-triple-count")
                    refused(binary, archive, "dataset-backup-list")
                    target = fixture / "refused-restore"
                    refused(binary, archive, "dataset-restore", target, "--with-receipt")
                assert not target.exists(), target
                assert manifest(path.parent) == damaged, (path, token)
            finally:
                path.write_bytes(raw)
        assert manifest(path.parent) == original
        # Numeric boundary coverage: zero is legal in one half, and each
        # half admits the full uint64 range. A syntactically valid replacement
        # is not evidence of authenticity; the CRC is not cryptographic.
        for token in (b"0-18446744073709551615", b"18446744073709551615-0"):
            path.write_bytes(catalog_with_id(raw, token))
            try:
                args = ("dataset-verify", "--with-version") if path.name == "HEAD" else ("dataset-backup-verify", "--with-archive-id")
                result = json.loads(call(binary, path.parent, *args).stdout)
                assert result["version" if path.name == "HEAD" else "archive_id"] == token.decode()
            finally:
                path.write_bytes(raw)
        assert manifest(path.parent) == original
    # Ordinary valid stale IDs retain exit code 4 rather than being accepted or
    # being confused with structurally corrupt metadata.
    stale = "1-2" if original_version != "1-2" and archive_id != "1-2" else "3-4"
    for root, args in ((live, ("dataset-verify", "--graph", "DEFAULT", "--expect-version", stale)),
                       (archive, ("dataset-backup-verify", "--graph", "DEFAULT", "--expect-archive-id", stale))):
        outcome = call(binary, root, *args, check=False)
        assert outcome.returncode == 4 and not outcome.stdout, outcome
    assert json.loads(call(binary, live, "dataset-verify", "--graph", "DEFAULT", "--expect-version", original_version,
                           "--with-triple-count").stdout)["triples"] == 1
    counts = json.loads(call(binary, archive, "dataset-backup-verify", "--expect-archive-id", archive_id,
                             "--with-graph-counts").stdout)["graph_counts"]
    assert counts == [{"graph": None, "triples": 1}, {"graph": "urn:other", "triples": 1}], counts
    restored = fixture / "restored"
    call(binary, archive, "dataset-restore", restored, "--expect-archive-id", archive_id)
    for root in (live, restored):
        assert call(binary, root, "dataset-export", "turtle", "--graph", "DEFAULT").stdout.splitlines() == [default]
        assert call(binary, root, "dataset-export", "turtle", "--graph", "urn:other").stdout.splitlines() == [named]
    print(f"catalog identity: {len(variants) * 9} malformed operation refusals, four uint64 boundary checks, two stale refusals, exact restore/reopen passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tb-catalog-id-") as tmp:
        run(Path(sys.argv[1]).resolve(), Path(tmp))
