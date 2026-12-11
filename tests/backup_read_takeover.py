"""Verify the manual, backup-only read takeover boundary on one host."""
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


BASE = '<urn:take:base> <urn:status> "captured"'
NAMED = '<urn:take:review> <urn:status> "审核"@zh'
SECOND = '<urn:take:second> <urn:status> "captured-next"'
THIRD = '<urn:take:third> <urn:status> "ack-after-backup"'
GRAPH = "urn:take:named"


def files(root):
    """Record fixture bytes, not filesystem timestamps."""
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@contextmanager
def service(binary, dataset, python_root, *, writable=False):
    command = [sys.executable, "-m", "triplebit_http.server", dataset,
               "--binary", binary, "--dataset", "--port", "0"]
    if writable:
        command.append("--allow-update")
    with subprocess.Popen(command, env={**os.environ, "PYTHONPATH": str(python_root)},
                          stdout=subprocess.PIPE, text=True) as process:
        try:
            with selectors.DefaultSelector() as event:
                event.register(process.stdout, selectors.EVENT_READ)
                assert event.select(15), "test service did not publish its local address"
            address = urlsplit(process.stdout.readline().strip())
            assert address.scheme == "http" and address.hostname == "127.0.0.1" and address.port
            yield process, address.port
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def post(port, operation, *, update=False, status=200):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        media = "application/sparql-update" if update else "application/sparql-query"
        conn.request("POST", "/v1/sparql", operation.encode("utf-8"),
                     {"Content-Type": media, "Accept": "application/sparql-results+json"})
        response = conn.getresponse()
        payload = response.read()
        assert response.status == status, (response.status, status, payload)
        assert response.getheader("X-TripleBit-API-Version") == "1"
        return payload
    finally:
        conn.close()


def ask(port, pattern, expected):
    result = json.loads(post(port, "ASK { " + pattern + " }"))
    assert result["boolean"] is expected, (pattern, result, expected)


def exercise(binary, python_root, root):
    def cli(*args, status=0):
        result = subprocess.run([binary, *args], capture_output=True, text=True,
                                encoding="utf-8", timeout=30)
        assert result.returncode == status, (args, result.returncode, result.stderr)
        if status:
            assert not result.stdout and result.stderr, (args, result.stdout, result.stderr)
        return result.stdout

    primary, sealed, backup_a, backup_b, corrupt, reader_a, reader_b, rejected, stale = (
        root / name for name in ("primary", "primary-offline", "backup-a", "backup-b", "corrupt",
                                 "reader-a", "reader-b", "rejected", "stale")
    )

    def version():
        result = json.loads(cli("dataset-verify", primary, "--with-version"))
        assert result["status"] == "verified" and result["scope"] == "dataset" and result["graphs"] == 3
        return result["version"]

    def wal_segments():
        return [int(line.rsplit("\t", 1)[1])
                for line in cli("dataset-info", primary).splitlines()[1:]]

    def backup(destination, token):
        receipt = json.loads(cli("dataset-backup", primary, destination, "--expect-version", token))
        assert receipt == {"status": "backed_up", "source_version": token, "graphs": 3}
        assert cli("dataset-backup-verify", destination) == "verified\t3 graphs\n"

    def restore(archive, destination, expected):
        cli("dataset-restore", archive, destination)
        assert cli("dataset-verify", destination) == "verified\t3 graphs\n"
        assert cli("dataset-list", destination).splitlines() == ["DEFAULT", "<urn:take:empty>", f"<{GRAPH}>"]
        out = cli("dataset-export", destination, "nquads").splitlines()
        assert sorted(out) == sorted(expected), out

    cli("dataset-create", primary)
    first_rows = [BASE + " .", NAMED + f" <{GRAPH}> ."]
    second_rows = [*first_rows, SECOND + " ."]
    with service(binary, primary, python_root, writable=True) as (process, port):
        seed = f"CREATE GRAPH <urn:take:empty>; INSERT DATA {{ {BASE} . GRAPH <{GRAPH}> {{ {NAMED} }} }}"
        assert not post(port, seed, update=True, status=204)
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} }}", True)
        assert any(count > 0 for count in wal_segments())
        a = version()
        backup(backup_a, a)
        assert not post(port, f"INSERT DATA {{ {SECOND} }}", update=True, status=204)
        ask(port, SECOND, True)
        cli("dataset-checkpoint", primary)
        assert wal_segments() == [0, 0, 0]
        b = version()
        assert a != b
        cli("dataset-backup", primary, stale, "--expect-version", a, status=4)
        assert not stale.exists()
        backup(backup_b, b)
        # This acknowledged edit belongs only to the live catalog: no third backup.
        assert not post(port, f"INSERT DATA {{ GRAPH <{GRAPH}> {{ {THIRD} }} }}", update=True, status=204)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", True)
        assert version() != b
        process.kill()
        assert process.wait(timeout=10) < 0
    primary.rename(sealed)
    assert not primary.exists()
    untouched = {path: files(path) for path in (sealed, backup_a, backup_b)}

    restore(backup_a, reader_a, first_rows)
    with service(binary, reader_a, python_root) as (_, port):
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} }}", True)
        ask(port, SECOND, False)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)

        # Change only a disposable copy. A failed candidate must not replace
        # either the previously served restore or the untouched good backup.
        a_before = files(reader_a)
        shutil.copytree(backup_b, corrupt)
        payload = min(corrupt.glob("graph-*.tb"))
        damaged = bytearray(payload.read_bytes())
        damaged[-1] ^= 1
        payload.write_bytes(damaged)
        cli("dataset-backup-verify", corrupt, status=1)
        cli("dataset-restore", corrupt, rejected, status=1)
        assert not rejected.exists()
        cli("dataset-restore", backup_b, reader_a, status=1)
        assert files(reader_a) == a_before
        ask(port, SECOND, False)

    restore(backup_b, reader_b, second_rows)
    with service(binary, reader_b, python_root) as (_, port):
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} }}", True)
        ask(port, SECOND, True)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)
        denied = post(port, f"INSERT DATA {{ {THIRD} }}", update=True, status=403)
        assert json.loads(denied)["code"] == "read_only"
        ask(port, THIRD, False)
    assert all(files(path) == original for path, original in untouched.items())
    assert not primary.exists()
    print("Backup-only read takeover verified after primary stop: two versions, exact RDF, "
          "corrupt candidate refused and acknowledged post-backup write absent")


if __name__ == "__main__":
    executable = Path(sys.argv[1]).resolve()
    source = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "python"
    with TemporaryDirectory(prefix="triplebit-backup-takeover-") as work:
        exercise(executable, source, Path(work))
