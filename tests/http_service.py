"""Exercise the installed HTTP endpoint and public v1 client over loopback."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import json


@contextmanager
def serving(binary, database, updates):
    from triplebit_http.server import Endpoint
    with Endpoint(binary, database, updates=updates, memory_mib=1) as service:
        thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{service.server_port}"
        finally:
            service.shutdown()
            thread.join()


def expect_error(call, status, code):
    from triplebit_http import ServiceError
    try:
        call()
    except ServiceError as error:
        assert (error.status, error.code) == (status, code), (error.status, error.code)
    else:
        raise AssertionError("missing SDK error")


def exercise(binary, directory):
    from triplebit_http import Client, Table
    db = directory / "graph.tb"
    subprocess.run([binary, "build", "-", db], input=b'<urn:a> <urn:p> "hello" .\n', check=True)
    with serving(binary, db, False) as url:
        client = Client(url)
        assert client.query("ASK { ?s ?p ?o }") is True
        expect_error(lambda: client.update("CLEAR DEFAULT"), 403, "read_only")
    with serving(binary, db, True) as url:
        client = Client(url)
        assert client.query("SELECT ?s ?x { ?s <urn:p> ?o OPTIONAL { ?s <urn:missing> ?x } }") == Table(
            ("s", "x"), (("<urn:a>", None),))
        assert client.query("SELECT ?s { ?s <urn:missing> ?o }") == Table(("s",), ())
        assert client.query("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }") == '<urn:a> <urn:p> "hello" .\n'
        client.update('INSERT DATA { <urn:b> <urn:p> "北京"@zh }')
        assert client.query('ASK { <urn:b> <urn:p> "北京"@zh }')
        expect_error(lambda: client.query("SELECT {"), 400, "invalid_sparql")
        expect_error(lambda: client.update("INSERT DATA {"), 400, "invalid_sparql")
        assert client.query("ASK { <urn:missing> ?p ?o }") is False
        request = Request(url + "/v1/sparql", data=b"ASK {}", headers={"Content-Type": "text/plain"})
        try:
            urlopen(request)
        except HTTPError as exc:
            with exc:
                assert exc.code == 415 and json.load(exc)["code"] == "content_type"
        else:
            raise AssertionError("wrong media type accepted")
    with serving(binary, db, False) as url:
        assert Client(url).query('ASK { <urn:b> <urn:p> "北京"@zh }')
    return db


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    with tempfile.TemporaryDirectory() as temp:
        exercise(args.binary.resolve(), Path(temp))
    print("HTTP API and SDK passed")
