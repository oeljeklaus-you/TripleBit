"""Native recorded-write reserve: observed capacity without filling the disk."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def check(binary, root):
    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=15)

    cli("dataset-create", root)

    def usage():
        return json.loads(cli("dataset-write-receipts", root))

    def files():
        return {str(p.relative_to(root)): p.read_bytes()
                for p in root.rglob("*") if p.is_file()}

    def receipt(key):
        return json.loads(cli("dataset-write-receipt", root, key))

    version = usage()["version"]
    request_a = b"INSERT DATA { <urn:a> <urn:p> <urn:b> }"
    request_b = b"INSERT DATA { <urn:c> <urn:p> <urn:d> }"
    key_a, key_b = "1"*32, "2"*32

    def frame(opcode, key, payload, fence=None):
        digest = hashlib.sha256(payload).hexdigest()
        data = (key + digest).encode() + (fence.encode() + b"\n" if fence else b"") + payload
        return opcode + b" " + str(len(data)).encode() + b"\n" + data

    def worker(minimum=None):
        flags = ["--bounded-data-writes", "--coordinate-writes", "--write-receipts"]
        if minimum is not None:
            flags.extend(["--recorded-min-free-bytes", str(minimum)])
        return subprocess.Popen([binary, "dataset-protocol-worker", root, *flags,
                                 "--memory-mib", "64", "--timeout-ms", "5000"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def call(child, frame):
        child.stdin.write(frame)
        child.stdin.flush()
        header = child.stdout.readline().split()
        assert header, child.stderr.read()
        n = int(header[-1])
        output = child.stdout.read(n)
        assert len(output) == n
        if header[0] == b"OK":
            assert header[1] == b"-" and not output
            return b"OK"
        assert header[0] == b"ERR"
        return header[1] if len(header)==3 else output

    def finish(child):
        child.stdin.close()
        assert child.wait(timeout=10) == 0, child.stderr.read()
        child.stdout.close()
        child.stderr.close()

    child = worker()
    try:
        assert call(child, frame(b"T", key_a, request_a, version)) == b"OK"
    finally:
        finish(child)
    first = receipt(key_a)
    current = usage()["version"]
    assert first["status"] == "committed" and first["committed_version"] == current
    before = files()

    # The configured high reserve is above real service-account availability,
    # not an artificial ENOSPC and never a disk fill.
    high = (1 << 63) - 1
    stats = os.statvfs(root)
    assert stats.f_bavail * stats.f_frsize < high
    child = worker(high)
    try:
        assert call(child, frame(b"T", key_a, request_a, version)) == b"OK"
        assert receipt(key_a) == first
        assert call(child, frame(b"T", key_a, request_b, version)) == b"write request ID is already bound to a different digest"
        assert call(child, frame(b"T", key_b, request_b, version)) == b"recorded write catalog version is stale"
        assert call(child, frame(b"T", key_b, request_b, current)) == b"STORAGE_RESERVE"
        assert call(child, frame(b"R", key_b, request_b)) == b"STORAGE_RESERVE"
        assert receipt(key_b)["status"] != "committed"
        assert usage()["version"] == current
        assert files() == before
    finally:
        finish(child)

    # Enabling fencing preserves the receipt; a fresh unfenced request
    # must fail the fence policy, not report capacity refusal.
    cli("dataset-write-receipt-policy", root, "--require-fenced", "--expect-version", current)
    current = usage()["version"]
    fenced_before = files()
    child = worker(high)
    try:
        assert call(child, frame(b"R", key_a, request_a)) == b"OK"
        assert call(child, frame(b"R", key_b, request_b)) == b"recorded writes require the original catalog version"
        assert call(child, frame(b"T", key_b, request_b, current)) == b"STORAGE_RESERVE"
        assert files() == fenced_before
    finally:
        finish(child)

    child = worker(1)
    try:
        assert call(child, frame(b"T", key_b, request_b, current)) == b"OK"
    finally:
        finish(child)
    second = receipt(key_b)
    assert second["status"] == "committed" and second["inserted"] == 1 and second["deleted"] == 0
    assert usage()["used"] == 2
    assert receipt(key_a) == first
    rdf = cli("dataset-export", root, "nquads")
    assert sorted(rdf.splitlines()) == [
        b"<urn:a> <urn:p> <urn:b> .", b"<urn:c> <urn:p> <urn:d> ."]
    assert json.loads(cli("dataset-verify", root, "--with-version"))["status"] == "verified"

    flags = ["--coordinate-writes", "--write-receipts"]
    for bad in ("0", "-1", "1.0", "9223372036854775808", "18446744073709551616", "junk"):
        result = subprocess.run([binary, "dataset-protocol-worker", root, *flags,
            "--recorded-min-free-bytes", bad, "--memory-mib", "64"], input=b"",
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        assert result.returncode != 0 and b"recorded-min-free-bytes" in result.stderr, result.stderr
    result = subprocess.run([binary, "dataset-protocol-worker", root,
        "--recorded-min-free-bytes", "1", "--memory-mib", "64"], input=b"",
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
    assert result.returncode != 0 and b"requires write receipts" in result.stderr
    print("Recorded reserve preserved exact replay/fence/digest priority; fresh refusal unchanged; recovered exact RDF and receipts")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="tb-recorded-reserve-") as tmp:
        check(Path(sys.argv[1]).resolve(strict=True), Path(tmp) / "database")
