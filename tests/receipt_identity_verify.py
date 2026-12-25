"""Durable receipt identity validation across inline, paged and portable layouts."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

from static_verify import call, manifest

KEY = "1" * 32
UNKNOWN_KEYS = ("0" * 32, "f" * 32)
DATA = b'INSERT DATA { <urn:s> <urn:p> "exact" . }'
DIGEST = hashlib.sha256(DATA).hexdigest()
ANCHOR = (KEY + DIGEST).encode()


def recorded(binary, root, *, success=True, request_id=KEY):
    payload = (request_id + DIGEST).encode() + DATA
    frame = b"R " + str(len(payload)).encode() + b"\n" + payload
    result = subprocess.run([binary, "dataset-protocol-worker", root, "--coordinate-writes", "--write-receipts",
                             "--memory-mib", "64", "--timeout-ms", "5000"], input=frame,
                            capture_output=True, timeout=15)
    if success:
        assert result.returncode == 0 and result.stdout.startswith(b"OK - "), result
    else:
        # Refuse a corrupted receipt before any retry can report a commit.
        # CLI initialization may refuse before opening the framed worker.
        assert not result.stdout.startswith(b"OK"), result
        assert b"receipt" in result.stdout.lower() or b"receipt" in result.stderr.lower(), result


def refuse(binary, root, command, *args):
    result = call(binary, root, command, *args, check=False)
    assert result.returncode == 1 and not result.stdout, (command, args, result)
    assert "receipt" in result.stderr.lower(), result


def resign_crc(body):
    return body + struct.pack("<I", zlib.crc32(body))


def replace_receipt_version(body, prior, committed, *, field, token):
    start = body.index(ANCHOR) + len(ANCHOR)
    old_size = body[start]
    assert body[start+1:start+1+old_size] == prior
    next_start = start+1+old_size
    next_size = body[next_start]
    assert body[next_start+1:next_start+1+next_size] == committed
    offset, size = (start, old_size) if field == "previous" else (next_start, next_size)
    assert len(token) < 128
    return body[:offset] + bytes([len(token)]) + token + body[offset+1+size:]


def run(binary, fixture):
    paged, archive, inline = (fixture / suffix for suffix in ("paged", "archive", "inline"))
    call(binary, paged, "dataset-create")
    recorded(binary, paged)
    receipt = json.loads(call(binary, paged, "dataset-write-receipt", KEY).stdout)
    assert receipt["status"] == "committed" and receipt["inserted"] == 1 and receipt["deleted"] == 0
    prior, committed = receipt["previous_version"].encode(), receipt["committed_version"].encode()
    assert prior != committed
    archive_id = json.loads(call(binary, paged, "dataset-backup", archive, "--with-archive-id").stdout)["archive_id"]
    call(binary, archive, "dataset-restore", inline, "--expect-archive-id", archive_id)
    assert (paged/"HEAD").read_bytes()[:8] == b"TBDSET05"
    assert (archive/"BACKUP").read_bytes()[:8] == b"TBDBAK03"
    assert (inline/"HEAD").read_bytes()[:8] == b"TBDSET04"
    page, = paged.glob("receipt-*.tbp")
    raw_page = page.read_bytes()
    leaf_hash = raw_page[-64:]
    assert hashlib.sha256(raw_page[:-64]).hexdigest().encode() == leaf_hash
    assert leaf_hash.decode() in page.name
    variants = [("committed", prior), ("previous", committed)]
    for field in ("previous", "committed"):
        variants += [(field, token) for token in (b"0-0", b"001-2", b"1-02", b"18446744073709551616-1",
                                                  b"1-18446744073709551616", b"123456789012345678901-1")]
    checks = 0
    for root, metadata in ((archive, "BACKUP"), (inline, "HEAD"), (paged, "HEAD")):
        catalog = root / metadata
        raw_catalog = catalog.read_bytes()
        original = manifest(root)
        assert struct.unpack("<I", raw_catalog[-4:])[0] == zlib.crc32(raw_catalog[:-4])
        for field, token in variants:
            forged_page = None
            if root == paged:
                body = replace_receipt_version(raw_page[:-64], prior, committed, field=field, token=token)
                digest = hashlib.sha256(body).hexdigest().encode()
                assert raw_catalog[:-4].count(leaf_hash) == 1
                forged_page = root / page.name.replace(leaf_hash.decode(), digest.decode())
                assert not forged_page.exists()
                forged_page.write_bytes(body + digest)
                catalog.write_bytes(resign_crc(raw_catalog[:-4].replace(leaf_hash, digest)))
            else:
                catalog.write_bytes(resign_crc(replace_receipt_version(raw_catalog[:-4], prior, committed,
                                                                      field=field, token=token)))
            damaged = manifest(root)
            target = fixture / "must-not-publish"
            try:
                if root == archive:
                    refuse(binary, root, "dataset-backup-write-receipt", KEY, "--expect-archive-id", archive_id)
                    # An inline catalog is decoded in full. A missing key
                    # cannot hide its malformed receipt metadata.
                    refuse(binary, root, "dataset-backup-write-receipt", UNKNOWN_KEYS[0], "--expect-archive-id", archive_id)
                    checks += 1
                    refuse(binary, root, "dataset-backup-verify", "--with-archive-id")
                    refuse(binary, root, "dataset-restore", target, "--expect-archive-id", archive_id)
                else:
                    refuse(binary, root, "dataset-write-receipt", KEY)
                    if root == inline:
                        refuse(binary, root, "dataset-write-receipt", UNKNOWN_KEYS[1])
                        checks += 1
                    refuse(binary, root, "dataset-verify", "--with-version")
                    refuse(binary, root, "dataset-backup", target, "--with-archive-id")
                    recorded(binary, root, success=False)
                    checks += 1
                checks += 3
                assert manifest(root) == damaged and not target.exists(), (root, field, token)
            finally:
                catalog.write_bytes(raw_catalog)
                if forged_page is not None:
                    forged_page.unlink()
            assert manifest(root) == original
        # Valid request-key extrema still distinguish an unobserved request
        # from a corrupt persisted version; the identity rules do not change
        # the independent 32-hex-digit request ID space.
        for key in UNKNOWN_KEYS:
            if root == archive:
                absent = json.loads(call(binary, root, "dataset-backup-write-receipt", key,
                                         "--expect-archive-id", archive_id).stdout)["receipt"]
            else:
                absent = json.loads(call(binary, root, "dataset-write-receipt", key).stdout)
            assert absent == {"status": "not_observed", "request_id": key}
        if root == archive:
            preserved = json.loads(call(binary, root, "dataset-backup-write-receipt", KEY,
                                       "--expect-archive-id", archive_id).stdout)
            assert preserved["receipt"] == receipt and preserved["digest"] == DIGEST
            assert json.loads(call(binary, root, "dataset-backup-verify", "--with-archive-id").stdout)["status"] == "verified"
        else:
            assert json.loads(call(binary, root, "dataset-write-receipt", KEY).stdout) == receipt
            recorded(binary, root)  # valid retry must not publish or duplicate data
            assert manifest(root) == original
            assert call(binary, root, "dataset-export", "turtle").stdout.splitlines() == ['<urn:s> <urn:p> "exact" .']
            version = json.loads(call(binary, root, "dataset-verify", "--with-version").stdout)["version"]
            # A distinct recorded no-op still creates a new durable version,
            # unlike a retry of the original id. Exercise the inline migration
            # as well as the already paged format.
            no_op_key = "2" * 32
            recorded(binary, root, request_id=no_op_key)
            no_op = json.loads(call(binary, root, "dataset-write-receipt", no_op_key).stdout)
            assert no_op["status"] == "committed" and no_op["inserted"] == no_op["deleted"] == 0
            assert no_op["previous_version"] == version and no_op["committed_version"] != version
            assert json.loads(call(binary, root, "dataset-list", "--json").stdout)["version"] == no_op["committed_version"]
            assert json.loads(call(binary, root, "dataset-write-receipt", KEY).stdout) == receipt
            unchanged = manifest(root)
            recorded(binary, root, request_id=no_op_key)
            assert manifest(root) == unchanged
            assert json.loads(call(binary, root, "dataset-write-receipt", no_op_key).stdout) == no_op
            assert call(binary, root, "dataset-export", "turtle").stdout.splitlines() == ['<urn:s> <urn:p> "exact" .']
    print(f"receipt identity: {checks} CRC/SHA-resigned corruption refusals, exact historical receipt/replay/restore and no-op commits passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tb-receipt-id-") as tmp:
        run(Path(sys.argv[1]).resolve(), Path(tmp))
