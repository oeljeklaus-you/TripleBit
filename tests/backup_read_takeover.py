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
OBSOLETE = '<urn:take:old> <urn:status> "superseded"'
SECOND = '<urn:take:second> <urn:status> "captured-next"'
SECOND_NAMED = '<urn:take:paired> <urn:status> "same-commit"'
THIRD = '<urn:take:third> <urn:status> "ack-after-backup"'
GRAPH = "urn:take:named"


def files(root):
    """Record fixture bytes, not filesystem timestamps."""
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


@contextmanager
def service(binary, dataset, python_root, *, writable=False, options=()):
    command = [sys.executable, "-m", "triplebit_http.server", dataset,
               "--binary", binary, "--dataset", "--port", "0"]
    if writable:
        command.append("--allow-update")
    command.extend(options)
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


def post(port, operation, *, update=False, status=200, write_id=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        media = "application/sparql-update" if update else "application/sparql-query"
        headers = {"Content-Type": media, "Accept": "application/sparql-results+json"}
        if write_id is not None:
            headers["X-TripleBit-Write-ID"] = write_id
        conn.request("POST", "/v1/sparql", operation.encode("utf-8"), headers)
        response = conn.getresponse()
        payload = response.read()
        assert response.status == status, (response.status, status, payload)
        assert response.getheader("X-TripleBit-API-Version") == "1"
        return payload
    finally:
        conn.close()


def receipt(port, write_id):
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", f"/v1/write-receipts/{write_id}")
        response = conn.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200, (response.status, payload)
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

    def wal_segments(dataset):
        return {name: int(count) for name, _, count in
                (line.split("\t") for line in cli("dataset-info", dataset).splitlines()[1:])}

    def backup(destination, token):
        receipt = json.loads(cli("dataset-backup", primary, destination,
                                 "--expect-version", token, "--with-archive-id"))
        archive_id = receipt["archive_id"]
        assert archive_id and archive_id != token
        assert receipt == {"status": "backed_up", "source_version": token, "archive_id": archive_id, "graphs": 3}
        assert cli("dataset-backup-verify", destination) == "verified\t3 graphs\n"
        verified = {"status": "verified", "archive_id": archive_id, "graphs": 3}
        assert json.loads(cli("dataset-backup-verify", destination, "--with-archive-id")) == verified
        assert json.loads(cli("dataset-backup-verify", destination, "--expect-archive-id", archive_id)) == verified
        return archive_id

    def restore(archive, destination, expected, archive_id, captured_version):
        receipt = json.loads(cli("dataset-restore", archive, destination,
                                 "--expect-archive-id", archive_id, "--with-receipt"))
        restored_version = receipt["restored_version"]
        assert restored_version and restored_version not in (archive_id, captured_version)
        assert receipt == {"status": "restored", "archive_id": archive_id,
                           "restored_version": restored_version, "graphs": 3}
        check = json.loads(cli("dataset-verify", destination, "--expect-version", restored_version))
        assert check == {"status": "verified", "scope": "dataset",
                         "version": restored_version, "graphs": 3}
        # A source version cannot fence this independently restored catalog.
        cli("dataset-verify", destination, "--expect-version", captured_version, status=4)
        assert wal_segments(destination) == {"DEFAULT": 0, "<urn:take:empty>": 0, f"<{GRAPH}>": 0}
        assert cli("dataset-list", destination).splitlines() == ["DEFAULT", "<urn:take:empty>", f"<{GRAPH}>"]
        out = cli("dataset-export", destination, "nquads").splitlines()
        assert sorted(out) == sorted(expected), out

        return restored_version

    cli("dataset-create", primary)
    first_rows = [BASE + " .", NAMED + f" <{GRAPH}> .", OBSOLETE + f" <{GRAPH}> ."]
    second_rows = [BASE + " .", NAMED + f" <{GRAPH}> .", SECOND + " .", SECOND_NAMED + f" <{GRAPH}> ."]
    with service(binary, primary, python_root, writable=True) as (process, port):
        seed = (f"CREATE GRAPH <urn:take:empty>; INSERT DATA {{ {BASE} . "
                f"GRAPH <{GRAPH}> {{ {NAMED} . {OBSOLETE} }} }}")
        assert not post(port, seed, update=True, status=204)
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} . {OBSOLETE} }}", True)
        initial_wal = wal_segments(primary)
        assert any(count > 0 for count in initial_wal.values())
        a = version()
        id_a = backup(backup_a, a)
        duplicate = root / "duplicate-a"
        same_version = json.loads(cli("dataset-backup", primary, duplicate, "--with-archive-id"))
        assert same_version["source_version"] == a and same_version["archive_id"] != id_a
        cli("dataset-backup-verify", duplicate, "--expect-archive-id", id_a, status=4)
        # One acknowledged transaction modifies the default and named graphs.
        # A physical WAL component is per graph, not a complete transaction.
        change = (f"DELETE DATA {{ GRAPH <{GRAPH}> {{ {OBSOLETE} }} }}; "
                  f"INSERT DATA {{ {SECOND} . GRAPH <{GRAPH}> {{ {SECOND_NAMED} }} }}")
        assert not post(port, change, update=True, status=204)
        ask(port, SECOND + f" . GRAPH <{GRAPH}> {{ {SECOND_NAMED} }}", True)
        ask(port, f"GRAPH <{GRAPH}> {{ {OBSOLETE} }}", False)
        assert wal_segments(primary) == {**initial_wal,
            "DEFAULT": initial_wal["DEFAULT"] + 1, f"<{GRAPH}>": initial_wal[f"<{GRAPH}>"] + 1}
        source_commit = version()
        assert a != source_commit
        assert sorted(cli("dataset-export", primary, "nquads").splitlines()) == sorted(second_rows)
        cli("dataset-checkpoint", primary)
        assert wal_segments(primary) == dict.fromkeys(initial_wal, 0)
        b = version()
        assert source_commit != b
        assert sorted(cli("dataset-export", primary, "nquads").splitlines()) == sorted(second_rows)
        cli("dataset-verify", primary, "--expect-version", source_commit, status=4)
        cli("dataset-backup", primary, stale, "--expect-version", a, status=4)
        assert not stale.exists()
        id_b = backup(backup_b, b)
        assert id_b != id_a
        # This acknowledged edit belongs only to the live catalog: no third backup.
        assert not post(port, f"INSERT DATA {{ GRAPH <{GRAPH}> {{ {THIRD} }} }}", update=True, status=204)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", True)
        assert version() != b
        process.kill()
        assert process.wait(timeout=10) < 0
    primary.rename(sealed)
    assert not primary.exists()
    untouched = {path: files(path) for path in (sealed, backup_a, backup_b)}

    # Both otherwise valid archives contain the same graph count. Do not
    # substitute a mismatched archive even after the source is offline.
    siblings = set(root.iterdir())
    cli("dataset-backup-verify", backup_b, "--with-archive-id", "--expect-archive-id", id_b, status=1)
    cli("dataset-restore", backup_b, rejected, "--expect-archive-id", "", status=1)
    cli("dataset-backup-verify", backup_b, "--expect-archive-id", id_a, status=4)
    cli("dataset-restore", backup_b, rejected, "--with-receipt", "--expect-archive-id", id_a, status=4)
    cli("dataset-restore", backup_b, rejected, "--with-receipt", "--with-receipt", status=1)
    assert set(root.iterdir()) == siblings
    restore(backup_a, reader_a, first_rows, id_a, a)
    with service(binary, reader_a, python_root) as (_, port):
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} }}", True)
        ask(port, SECOND, False)
        ask(port, f"GRAPH <{GRAPH}> {{ {SECOND_NAMED} }}", False)
        ask(port, f"GRAPH <{GRAPH}> {{ {OBSOLETE} }}", True)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)

        # Change only a disposable copy. A failed candidate must not replace
        # either the previously served restore or the untouched good backup.
        a_before = files(reader_a)
        shutil.copytree(backup_b, corrupt)
        payload = min(corrupt.glob("graph-*.tb"))
        damaged = bytearray(payload.read_bytes())
        damaged[-1] ^= 1
        payload.write_bytes(damaged)
        cli("dataset-backup-verify", corrupt, "--expect-archive-id", id_b, status=1)
        cli("dataset-restore", corrupt, rejected, "--expect-archive-id", id_b, "--with-receipt", status=1)
        assert not rejected.exists()
        cli("dataset-restore", backup_b, reader_a, "--with-receipt", status=1)
        assert files(reader_a) == a_before
        ask(port, SECOND, False)

    relocated = root / "relocated-b"
    shutil.copytree(backup_b, relocated)
    assert files(relocated) == files(backup_b)
    restore(relocated, reader_b, second_rows, id_b, b)
    with service(binary, reader_b, python_root) as (_, port):
        ask(port, BASE + f" . GRAPH <{GRAPH}> {{ {NAMED} }}", True)
        ask(port, SECOND + f" . GRAPH <{GRAPH}> {{ {SECOND_NAMED} }}", True)
        ask(port, f"GRAPH <{GRAPH}> {{ {OBSOLETE} }}", False)
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)
        denied = post(port, f"INSERT DATA {{ {THIRD} }}", update=True, status=403)
        assert json.loads(denied)["code"] == "read_only"
        ask(port, THIRD, False)
    # The read-only replica remains unchanged. A distinct synthetic restore
    # receives the first new write only after its pinned verification.
    writer = root / "writer-b"
    protected = {path: files(path) for path in (reader_a, reader_b, relocated)}
    restored_version = restore(relocated, writer, second_rows, id_b, b)
    usage = json.loads(cli("dataset-write-receipts", writer))
    assert (usage["version"], usage["used"], usage["remaining"]) == (restored_version, 0, 1024)
    flags = ("--dataset-coordinate-writes", "--dataset-write-receipts", "--require-receipt-headroom", "1023")
    pin_flag = "--expect-startup-version"

    def refuses_startup(pin, detail, options=flags):
        cmd = [sys.executable, "-m", "triplebit_http.server", writer, "--binary", binary,
               "--dataset", "--port", "0", "--allow-update", *options, pin_flag, pin]
        state_before = files(writer)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                                env={**os.environ, "PYTHONPATH": str(python_root)})
        assert result.returncode == 2 and not result.stdout and detail in result.stderr, result
        assert files(writer) == state_before

    refuses_startup(b, "catalog version does not match")
    refuses_startup("not-a-version", "invalid startup catalog version")
    refuses_startup(restored_version, "requires --dataset-write-receipts", options=())
    write_id = "69ef3704873c45dfa5ea23346d2243b6"
    # A fresh blank node would create an extra triple if replayed as a new update.
    write_body = 'INSERT DATA { _:resume <urn:take:resume> "fresh after restore" }'
    with service(binary, writer, python_root, writable=True, options=(*flags, pin_flag, restored_version)) as (_, port):
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)
        assert not post(port, write_body, update=True, status=204, write_id=write_id)
        committed = receipt(port, write_id)
        assert committed["previous_version"] == restored_version and committed["inserted"] == 1
        assert committed["deleted"] == 0 and committed["committed_version"] != restored_version
        state = json.loads(cli("dataset-write-receipts", writer))
        assert (state["version"], state["used"], state["remaining"]) == (committed["committed_version"], 1, 1023)

    refuses_startup(restored_version, "catalog version does not match")
    with service(binary, writer, python_root, writable=True, options=(
            "--dataset-coordinate-writes", "--dataset-write-receipts", pin_flag, committed["committed_version"])) as (_, port):
        old_head = (writer / "HEAD").read_bytes()
        assert receipt(port, write_id) == committed
        assert not post(port, write_body, update=True, status=204, write_id=write_id)
        rejected = post(port, write_body + " ", update=True, status=409, write_id=write_id)
        assert json.loads(rejected)["code"] == "write_request_mismatch"
        assert (writer / "HEAD").read_bytes() == old_head and receipt(port, write_id) == committed
        assert json.loads(cli("dataset-write-receipts", writer)) == state
        rows = json.loads(post(port, 'SELECT ?s { ?s <urn:take:resume> "fresh after restore" }'))
        assert len(rows["results"]["bindings"]) == 1
        ask(port, f"GRAPH <{GRAPH}> {{ {THIRD} }}", False)
    assert all(files(path) == original for path, original in protected.items())
    print("Recorded-write startup checks the restored catalog version before opening the listener")
    print("Independent HTTP restore accepts one first recorded write; restart and replay preserve its receipt")

    assert all(files(path) == original for path, original in untouched.items())
    assert not primary.exists()
    print("Backup-only read takeover verified after primary stop: two versions, exact RDF, "
          "corrupt candidate refused and acknowledged post-backup write absent")
    print("Installed backup archive ID pairs receipts with verified restores; "
          "mismatched valid archives and damaged matching archives are refused")
    print("Installed restore receipt identifies the exact archive and new verified catalog after publication")
    print("Managed recovery keeps a cross-graph commit together; checkpoint and restore do not preserve a replay cursor")


if __name__ == "__main__":
    executable = Path(sys.argv[1]).resolve()
    source = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "python"
    with TemporaryDirectory(prefix="triplebit-backup-takeover-") as work:
        exercise(executable, source, Path(work))
