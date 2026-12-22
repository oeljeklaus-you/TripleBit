"""Verify installed HTTP write recovery on a fresh isolated 8 MiB tmpfs."""
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

sys.path.append(str(Path(__file__).resolve().parent))
from installed_http_crash_receipts import service
from managed_enospc import check_volume, fill
from benchmark_managed_http_mix import native


def exercise(binary, launcher, volume, external, pages):
    from triplebit_http import Client, GraphCreationOutcomeUnknown, WriteOutcomeUnknown, __file__ as wheel_module

    assert Path(wheel_module).is_relative_to(sys.prefix), wheel_module
    assert launcher.parent.resolve() == (Path(sys.prefix) / "bin").resolve(), launcher
    check_volume(volume)
    assert external.stat().st_dev != volume.stat().st_dev
    assert pages in (0, 1)
    db, filler = volume / "db", volume / "filler"
    native(binary, "dataset-create", db)
    native(binary, "dataset-update", db, "-", data=b"CREATE GRAPH <urn:hot>; CREATE GRAPH <urn:empty>")
    auth = external / "auth.json"
    token = secrets.token_urlsafe(32)
    fd = os.open(auth, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump({"version": 1, "tokens": [{"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}, out)
    first = b"INSERT DATA { GRAPH <urn:hot> { <urn:seed> <urn:p> <urn:o> } }"
    second = b"INSERT DATA { GRAPH <urn:hot> { <urn:later> <urn:p> <urn:o> } }"
    replacement = b"<urn:replacement> <urn:p> <urn:o> .\n"
    ids = ("1" * 32, "2" * 32)
    route = "/v1/write-receipts"

    def graph(iri):
        return "/v1/data?" + urlencode({"graph": iri})

    def call(port, method, path, data=None, *, key=None, media=None):
        headers = {"Authorization": f"Bearer {token}", "Connection": "close"}
        if key:
            headers["X-TripleBit-Write-ID"] = key
        if media:
            headers["Content-Type"] = media
        conn = HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            conn.request(method, path, data, headers)
            response = conn.getresponse()
            body = response.read(65537)
            assert len(body) <= 65536 and response.getheader("X-TripleBit-API-Version") == "1"
            return response.status, body
        finally:
            conn.close()

    def submit(port, n, payload):
        return call(port, "POST", "/v1/sparql", payload, key=ids[n], media="application/sparql-update")

    def receipt(port, n):
        status, raw = call(port, "GET", f"{route}/{ids[n]}")
        return status, json.loads(raw)

    def usage(port):
        status, raw = call(port, "GET", route)
        assert status == 200, (status, raw)
        return json.loads(raw)

    def rows():
        return sorted(native(binary, "dataset-export", db, "nquads").decode().splitlines())

    def roster():
        return json.loads(native(binary, "dataset-list", db, "--json"))

    with service(launcher, binary, db, auth, True) as (_, port):
        assert submit(port, 0, first) == (204, b"")
        stable = rows()
        assert stable == ["<urn:seed> <urn:p> <urn:o> <urn:hot> ."]
        head = (db / "HEAD").read_bytes()
        before = roster()
        assert set(before["graphs"]) == {None, "urn:hot", "urn:empty"}
        old_usage = usage(port)
        assert old_usage["used"] == 1 and old_usage["version"] == before["version"]
        assert receipt(port, 0)[0] == 200
        errors = {}
        # The fixture writes at most 8 MiB on a dedicated tmpfs. fill()
        # independently proves the kernel refuses an extra byte.
        fill(volume, filler)
        try:
            if pages:
                page = os.statvfs(volume).f_frsize
                os.truncate(filler, filler.stat().st_size - page)
            assert os.statvfs(volume).f_bavail == pages
            # A prior key is replayable without a new commit, even when full.
            assert submit(port, 0, first) == (204, b"")
            for label, operation in (
                ("recorded", lambda: submit(port, 1, second)),
                ("create", lambda: call(port, "POST", graph("urn:new"), replacement, media="application/n-triples")),
                ("replace", lambda: call(port, "PUT", graph("urn:hot"), replacement, media="application/n-triples")),
                ("delete", lambda: call(port, "DELETE", graph("urn:empty"))),
            ):
                status, raw = operation()
                error = json.loads(raw)
                assert status == 507 and error["code"] == "storage_full", (label, status, error)
                assert error["write_outcome"] == "unknown", error
                errors[label] = {"status": status, "code": error["code"], "write_outcome": error["write_outcome"]}
                # All failures before publication must leave the prior HEAD.
                # A typed storage capacity error is not by itself a no-commit receipt.
                assert (db / "HEAD").read_bytes() == head
            # The SDK preserves uncertainty rather than treating 507 as a
            # guaranteed rejection or automatically replaying a write.
            client = Client(f"http://127.0.0.1:{port}", token=token)
            try:
                client.update_recorded(second.decode("ascii"), request_id=ids[1])
            except WriteOutcomeUnknown as problem:
                assert (problem.status, problem.request_id, problem.cause_code) == (507, ids[1], "storage_full")
            else:
                raise AssertionError("recorded write must surface unknown outcome on ENOSPC")
            try:
                client.create_graph(replacement)
            except GraphCreationOutcomeUnknown as problem:
                assert problem.status == 507 and problem.write_outcome == "unknown", problem
            else:
                raise AssertionError("generated graph create must surface unknown outcome on ENOSPC")
            assert (db / "HEAD").read_bytes() == head
            assert roster() == before
            assert rows() == stable
            assert receipt(port, 0)[0] == 200
            status, error = receipt(port, 1)
            assert status == 404 and error["code"] == "receipt_not_observed", (status, error)
            assert usage(port) == old_usage
            assert call(port, "GET", graph("urn:hot"))[0] == 200
            assert call(port, "GET", graph("urn:empty")) == (200, b"")
            assert call(port, "GET", graph("urn:new"))[0] == 404
        finally:
            filler.unlink()
        # Same service process, exact key and payload: now succeeds once.
        assert submit(port, 1, second) == (204, b"")
        recovered_head = (db / "HEAD").read_bytes()
        assert submit(port, 1, second) == (204, b"") and (db / "HEAD").read_bytes() == recovered_head
        status, record = receipt(port, 1)
        assert status == 200 and (record["status"], record["inserted"], record["deleted"]) == ("committed", 1, 0)
        assert usage(port)["used"] == 2
        assert rows() == sorted(stable + ["<urn:later> <urn:p> <urn:o> <urn:hot> ."])
        assert call(port, "POST", graph("urn:new"), replacement, media="application/n-triples") == (201, b"")
        assert call(port, "PUT", graph("urn:hot"), replacement, media="application/n-triples") == (204, b"")
        assert call(port, "DELETE", graph("urn:empty")) == (204, b"")
    expected = sorted(["<urn:replacement> <urn:p> <urn:o> <urn:hot> .",
                       "<urn:replacement> <urn:p> <urn:o> <urn:new> ."])
    assert rows() == expected
    after = roster()
    assert set(after["graphs"]) == {None, "urn:hot", "urn:new"}
    assert json.loads(native(binary, "dataset-verify", db, "--expect-version", after["version"])) == {
        "graphs": 3, "scope": "dataset", "status": "verified", "version": after["version"]}
    with service(launcher, binary, db, auth, True) as (_, port):
        assert all(receipt(port, n)[0] == 200 for n in range(2))
        assert usage(port)["used"] == 2
        assert submit(port, 1, second) == (204, b"")
        assert call(port, "GET", graph("urn:hot"))[0] == 200
        assert call(port, "GET", graph("urn:empty"))[0] == 404
    assert roster() == after and rows() == expected
    print(json.dumps({"available_pages_at_fault": pages, "errors": errors,
                      "recovered_receipts": 2, "reopened_graphs": 3, "reopened_quads": 2,
                      "exact_catalog_and_rdf": True}, sort_keys=True))


if __name__ == "__main__":
    binary, launcher, volume, pages = sys.argv[1:]
    with TemporaryDirectory(prefix="triplebit-http-enospc-external-") as tmp:
        exercise(Path(binary).resolve(), Path(launcher).absolute(), Path(volume).resolve(), Path(tmp), int(pages))
