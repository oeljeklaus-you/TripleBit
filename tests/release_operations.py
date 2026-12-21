"""Validate installation, v1 client, backup/recovery and snapshot upgrades from release assets."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from backup_read_takeover import service
from managed_recovery import exercise as exercise_managed_recovery

LEGACY = bytes.fromhex(
    "545249504249540304000000010000000000000000073c75726e3a613e00"
    "073c75726e3a703e00073c75726e3a623e00073c75726e3a633e02000000"
    "0200000000000000040000000184048104000000830383020c9f4a0a")


def exercise_installed_receipt_restore(binary, installed, work, cli):
    from triplebit_http import Client, ServiceError, __file__ as client_module
    assert Path(client_module).resolve().is_relative_to(installed.resolve())
    source, archive, restored = (work / name for name in ("receipt-source", "receipt-archive", "receipt-restored"))
    captured_id, later_id, retry_id = ("81" * 16, "82" * 16, "83" * 16)
    captured = 'INSERT DATA { _:a <urn:release:recorded> "captured" }'
    after = 'INSERT DATA { _:a <urn:release:recorded> "only on source" }'
    resumed = 'INSERT DATA { _:a <urn:release:recorded> "resumed" }'
    flags = ("--dataset-coordinate-writes", "--dataset-write-receipts", "--timeout-ms", "350")

    def client(port):
        return Client(f"http://127.0.0.1:{port}", timeout=5)

    def expect(action, status, code):
        try:
            action()
        except ServiceError as error:
            assert (error.status, error.code) == (status, code), (error.status, error.code)
        else:
            raise AssertionError(f"expected {status} {code}")

    cli("dataset-create", source)
    with service(binary, source, installed, writable=True, options=flags) as (_, port):
        live = client(port)
        live.update_recorded(captured, request_id=captured_id)
        receipt = live.write_receipt(captured_id)
        assert receipt is not None
        booked = json.loads(cli("dataset-backup", source, archive, "--with-archive-id"))
        live.update_recorded(after, request_id=later_id)
        assert live.write_receipt(later_id) is not None
    reviewed = booked["archive_id"]
    cli("dataset-backup-verify", archive, "--expect-archive-id", reviewed)
    cli("dataset-restore", archive, restored, "--expect-archive-id", reviewed,
        "--restore-receipt-limit", "4096", "--require-receipt-headroom", "4095")

    prior = (restored / "HEAD").read_bytes()
    with service(binary, restored, installed, writable=True, options=flags) as (_, port):
        target = client(port)
        assert target.write_receipt(captured_id) == receipt
        assert target.write_receipt(later_id) is None
        with (restored / "READERS").open("rb") as gate:
            fcntl.flock(gate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            expect(lambda: target.write_receipt(captured_id), 504, "timeout")
            expect(lambda: target.update_recorded(resumed, request_id=retry_id), 504, "write_admission_timeout")
            assert (restored / "HEAD").read_bytes() == prior
        assert target.write_receipt(retry_id) is None
        target.update_recorded(captured, request_id=captured_id)
        assert (restored / "HEAD").read_bytes() == prior
        target.update_recorded(resumed, request_id=retry_id)
        new_receipt = target.write_receipt(retry_id)
        assert new_receipt is not None

    cli("dataset-checkpoint", restored)
    latest = (restored / "HEAD").read_bytes()
    with service(binary, restored, installed, writable=True, options=flags) as (_, port):
        target = client(port)
        target.update_recorded(resumed, request_id=retry_id)
        assert target.write_receipt(retry_id) == new_receipt
        assert target.write_receipt(later_id) is None
        assert (restored / "HEAD").read_bytes() == latest
    assert cli("dataset-verify", restored).startswith(b"verified")
    usage = json.loads(cli("dataset-write-receipts", restored))
    assert (usage["used"], usage["limit"], usage["remaining"]) == (2, 4096, 4094)
    actual = cli("dataset-export", restored, "nquads").splitlines()
    assert len(actual) == 2 and all(row.startswith(b"_:") for row in actual)
    assert {row.split(b" ", 1)[1] for row in actual} == {
        b'<urn:release:recorded> "captured" .', b'<urn:release:recorded> "resumed" .',
    }
    print("Installed managed receipt recovery: timeout, exact retry, and replay after restart")


def main(dist, work, revision):
    for line in (dist / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256((dist / name).read_bytes()).hexdigest() == digest
    bundle, = dist.glob("*.tar.gz")
    subprocess.run(["tar", "-xzf", bundle, "-C", work], check=True)
    manifest = json.loads((work / "manifest.json").read_text())
    assert manifest["source"] == revision and manifest["api_major"] == 1
    wheel, = work.glob("*.whl")
    assert wheel.read_bytes() == (dist / wheel.name).read_bytes()
    client_path = work / "installed"
    subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", "install", "--no-compile",
                    "--no-deps", "--no-index", "--target", client_path, wheel], check=True)
    sys.path.insert(0, str(client_path))
    from triplebit_http import Client, Table, ServiceError, __version__
    assert __version__ == manifest["version"]
    binary = work / "bin/triplebit"
    db = work / "graph.tb"
    legacy = work / "v3.tb"
    legacy.write_bytes(LEGACY)

    def cli(*args, data=None):
        return subprocess.run([binary, *args], input=data, capture_output=True, check=True).stdout

    cli("insert", legacy, "-", data=b"<urn:added> <urn:p> <urn:b> .\n")
    query = b"SELECT ?s ?p ?o { ?s ?p ?o } ORDER BY ?s ?p ?o"
    before = cli("query", legacy, "-", data=query)
    cli("pack", legacy, db)
    assert db.read_bytes()[:10] == b"TRIPLEBIT\x05" and b"<urn:added>" in before
    assert cli("query", db, "-", data=query) == before and legacy.read_bytes() == LEGACY
    assert cli("verify", db).startswith(b"verified")
    env = dict(os.environ, PYTHONPATH=str(client_path), PYTHONNOUSERSITE="1")
    proc = subprocess.Popen([sys.executable, "-m", "triplebit_http.server", db, "--binary", binary,
                             "--port", "0", "--allow-update"], env=env, cwd=work, stdout=subprocess.PIPE, text=True)
    try:
        url = proc.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:")
        client = Client(url)
        client.update('INSERT DATA { <urn:test> <urn:release> "ready" }')
        assert client.query('SELECT ?s { ?s <urn:release> "ready" }') == Table(("s",), (("<urn:test>",),))
        try:
            client.query("SELECT {")
        except ServiceError as error:
            assert (error.status, error.code) == (400, "invalid_sparql")
        else:
            raise AssertionError("missing error")
        with urlopen(url + "/v1/metrics") as response:
            assert b"triplebit_wal_segments 1\n" in response.read()
        captured = cli("query", db, "-", data=query)
        backup = work / "backup.tb"
        cli("backup", db, backup)
        client.update('DELETE DATA { <urn:test> <urn:release> "ready" }')
        cli("checkpoint", db)
        assert cli("query", db, "-", data=query) != captured
        restored = work / "restored.tb"
        cli("restore", backup, restored)
        cli("verify", restored)
        assert cli("query", restored, "-", data=query) == captured
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    managed_work = work / "managed-drill"
    managed_work.mkdir()
    exercise_managed_recovery(binary, managed_work)
    exercise_installed_receipt_restore(binary, client_path, work, cli)
    print("Published-format CLI and SDK verified: deploy, query, update, error, metrics, upgrade, backup, restore")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dist", type=Path)
    parser.add_argument("revision")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        main(args.dist.resolve(), Path(temp), args.revision)
