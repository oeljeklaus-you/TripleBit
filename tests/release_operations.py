"""Validate installation, v1 client, backup/recovery and snapshot upgrades from release assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from managed_recovery import exercise as exercise_managed_recovery

LEGACY = bytes.fromhex(
    "545249504249540304000000010000000000000000073c75726e3a613e00"
    "073c75726e3a703e00073c75726e3a623e00073c75726e3a633e02000000"
    "0200000000000000040000000184048104000000830383020c9f4a0a")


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
    print("Published-format CLI and SDK verified: deploy, query, update, error, metrics, upgrade, backup, restore")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dist", type=Path)
    parser.add_argument("revision")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        main(args.dist.resolve(), Path(temp), args.revision)
