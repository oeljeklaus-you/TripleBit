"""Two local service instances race the same recorded request ID and catalog fence.

All catalogs, credentials, and RDF are disposable. Explicitly hold the native
writer gate until both independent writer lanes have entered dispatch.
"""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit
import fcntl
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile

from http_service import serving


def exercise(binary, root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    db = root / "dataset"
    subprocess.run([binary, "dataset-create", db], check=True, timeout=20)
    token = secrets.token_urlsafe(32)
    cfg = root / "auth.json"
    cfg.write_text(json.dumps({"version": 1, "tokens": [
        {"role": "write", "sha256": hashlib.sha256(token.encode()).hexdigest()}]}))
    cfg.chmod(0o600)
    opts = dict(dataset=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                dataset_bounded_data_writes=True, auth_policy=AuthPolicy.load(cfg), timeout_ms=15000)
    entered = [Event(), Event()]

    def lane(index):
        class Observed(Endpoint):
            def _execute_measured(self, update, body, output, control, scoped, queued_at, receipt_opcode=None):
                if update:
                    entered[index].set()
                return super()._execute_measured(update, body, output, control, scoped, queued_at, receipt_opcode)
        return Observed

    def call(url, method, path, payload=None, *, rid=None, version=None):
        headers = {"Authorization": "Bearer " + token, "Connection": "close"}
        if payload is not None:
            headers["Content-Type"] = "application/sparql-update"
        if rid is not None:
            headers["X-TripleBit-Write-ID"] = rid
        if version is not None:
            headers["X-TripleBit-Write-Expect-Version"] = version
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=20)
        try:
            conn.request(method, path, body=payload, headers=headers)
            res = conn.getresponse()
            body = res.read()
            assert res.getheader("X-TripleBit-API-Version") == "1"
            assert res.getheader("Cache-Control") == "no-store"
            return res.status, json.loads(body) if body else None
        finally:
            conn.close()

    def usage(url):
        status, result = call(url, "GET", "/v1/write-receipts")
        assert status == 200
        return result

    def receipt(url, rid):
        return call(url, "GET", "/v1/write-receipts/" + rid)

    def cli(*args):
        return subprocess.check_output([binary, *args], timeout=20)

    def insert(name):
        # A duplicate blank-node INSERT is observable as a second triple.
        return f"INSERT DATA {{ _:fresh <urn:race:kind> <urn:race:{name}> }}".encode()

    def race(left, right, ids, payloads, *, fence=None):
        path = "/v1/recorded-sparql" if fence is not None else "/v1/sparql"
        for e in entered:
            e.clear()
        with ThreadPoolExecutor(max_workers=2) as pool:
            with (db / "WRITERS").open("rb") as hold:
                fcntl.flock(hold, fcntl.LOCK_EX)
                jobs = [pool.submit(call, url, "POST", path, body, rid=rid, version=fence)
                        for url, rid, body in zip((left, right), ids, payloads)]
                try:
                    assert all(e.wait(5) for e in entered), "both native writer lanes must be entered"
                    assert not any(job.done() for job in jobs), "writer returned while admission was held"
                finally:
                    fcntl.flock(hold, fcntl.LOCK_UN)
            return [job.result(timeout=20) for job in jobs]

    expected = []
    confirmed = {}
    absent = []
    with serving(binary, db, True, endpoint=lane(0), **opts) as left, \
         serving(binary, db, True, endpoint=lane(1), **opts) as right:
        start = usage(left)["version"]
        same = "1" * 32
        assert race(left, right, (same, same), (insert("same"), insert("same"))) == [(204, None)] * 2
        status, saved = receipt(right, same)
        assert status == 200 and saved["previous_version"] == start
        assert (saved["inserted"], saved["deleted"]) == (1, 0)
        assert usage(left)["used"] == 1 and usage(left)["version"] == saved["committed_version"]
        expected.append("same"); confirmed[same] = saved

        conflict = "2" * 32
        choices = ("different-a", "different-b")
        results = race(left, right, (conflict, conflict), tuple(insert(x) for x in choices))
        assert sorted(status for status, _ in results) == [204, 409], results
        winner = next(i for i, (status, _) in enumerate(results) if status == 204)
        assert results[1-winner][1]["code"] == "write_request_mismatch"
        status, saved = receipt(left, conflict)
        assert status == 200 and saved["previous_version"] == confirmed[same]["committed_version"]
        assert (saved["inserted"], saved["deleted"]) == (1, 0)
        before = (db / "HEAD").read_bytes()
        assert call(right, "POST", "/v1/sparql", insert(choices[winner]), rid=conflict) == (204, None)
        assert before == (db / "HEAD").read_bytes()
        expected.append(choices[winner]); confirmed[conflict] = saved

        fence = usage(left)["version"]
        ids = ("3" * 32, "4" * 32)
        choices = ("fenced-a", "fenced-b")
        results = race(left, right, ids, tuple(insert(x) for x in choices), fence=fence)
        assert sorted(status for status, _ in results) == [204, 409], results
        winner = next(i for i, (status, _) in enumerate(results) if status == 204)
        rejected = results[1-winner][1]
        assert (rejected["code"], rejected["write_outcome"]) == ("stale_write_catalog", "not_committed")
        assert receipt(right, ids[1-winner])[0] == 404
        absent.append(ids[1-winner])
        status, saved = receipt(right, ids[winner])
        assert status == 200 and saved["previous_version"] == fence and saved["inserted"] == 1
        before = (db / "HEAD").read_bytes()
        assert call(left, "POST", "/v1/recorded-sparql", insert(choices[winner]), rid=ids[winner], version=fence) == (204, None)
        assert before == (db / "HEAD").read_bytes()
        expected.append(choices[winner]); confirmed[ids[winner]] = saved

        fence = usage(left)["version"]
        identical = "5" * 32
        assert race(left, right, (identical, identical), (insert("fenced-same"), insert("fenced-same")), fence=fence) == [(204, None)] * 2
        status, saved = receipt(right, identical)
        assert status == 200 and saved["previous_version"] == fence and saved["inserted"] == 1
        expected.append("fenced-same"); confirmed[identical] = saved
        final = usage(left)
        assert final["used"] == 4 and final["version"] == saved["committed_version"]
        assert usage(right) == final

    # Complete reopened RDF verification, distinct subjects and version chain.
    rows = cli("dataset-export", db, "nquads").decode().splitlines()
    assert len(rows) == len(expected) == 4 and len({row.split(" ", 1)[0] for row in rows}) == 4
    assert sorted(row.split(" <urn:race:kind> <urn:race:", 1)[1].split(">", 1)[0] for row in rows) == sorted(expected)
    report = json.loads(cli("dataset-verify", db, "--expect-version", final["version"]))
    assert report == {"scope": "dataset", "status": "verified", "graphs": 1, "version": final["version"]}
    previous = start
    for saved in confirmed.values():
        assert saved["previous_version"] == previous
        previous = saved["committed_version"]
    assert previous == final["version"]
    with serving(binary, db, True, **opts) as reopened:
        assert usage(reopened) == final
        for rid, saved in confirmed.items():
            assert receipt(reopened, rid) == (200, saved)
        for rid in absent:
            assert receipt(reopened, rid)[0] == 404
    print("Concurrent same-ID replay, mismatched payload race and same-version fencing: four exact commits and receipts after reopen")


if __name__ == "__main__":
    # CI runs the source tests before installing the SDK on its system Python.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(sys.argv[1]).resolve(), Path(temp))
