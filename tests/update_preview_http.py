"""Real loopback operator preview; never commits or allocates a receipt."""
import argparse
from contextlib import contextmanager
from http.client import HTTPConnection
import hashlib
import fcntl
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Lock
from urllib.parse import urlencode, urlsplit

from http_service import serving, expect_error
from unittest.mock import patch
from triplebit_http import Client, UpdatePreview, UpdatePreviewRejection, ShaclReport, ShaclViolation
from triplebit_http.auth import AuthPolicy
from triplebit_http.server import Endpoint


def check(binary, root):
    db = root / "preview-http"
    subprocess.run([binary, "dataset-create", db], check=True)
    stale = json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
    subprocess.run([binary, "dataset-update", db, "-"], input="""
        PREFIX sh: <http://www.w3.org/ns/shacl#>
        INSERT DATA { <urn:order> <urn:reference> <urn:value> .
            GRAPH <urn:rules> { <urn:rule> sh:targetNode <urn:order> ; sh:path <urn:reference> ; sh:minCount 1 . } }
        """, text=True, check=True)
    version = json.loads(subprocess.check_output([binary, "dataset-list", db, "--json"]))["version"]
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor")}
    config = root / "preview-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    opts = dict(dataset=True, auth_policy=AuthPolicy.load(config), timeout_ms=3000)
    route = "/v1/maintenance/update-preview"
    plain = route + "?" + urlencode({"version": version})
    guarded = plain + "&" + urlencode({"data": "DEFAULT", "shapes": "urn:rules"})
    add = "INSERT DATA { GRAPH <urn:preview> { <urn:extra> <urn:p> <urn:o> } }"
    remove = "DELETE DATA { <urn:order> <urn:reference> <urn:value> }"

    # A Content-Length response can be consumed before the server releases
    # the inspection/admission/connection slots. For the strictly sequential
    # smoke assertions, arm exactly one connection and wait for its actual
    # handler completion. No service changes, sleep, retry or busy masking.
    class Completion:
        def __init__(self):
            self.lock = Lock()
            self.pending = None
            self.claimed = False

        @contextmanager
        def request(self):
            done = Event()
            with self.lock:
                assert self.pending is None
                self.pending = done
                self.claimed = False
            try:
                yield
            finally:
                assert done.wait(8), "preview request handler did not complete"
                with self.lock:
                    assert self.pending is done and self.claimed
                    self.pending = None

        def claim(self):
            with self.lock:
                assert self.pending is not None and not self.claimed, "unexpected concurrent fixture connection"
                self.claimed = True
                return self.pending

    completion = None

    @contextmanager
    def request_boundary():
        if completion is None:
            yield
        else:
            with completion.request():
                yield

    class SequentialPreview(Endpoint):
        def _handle_connection(self, request, address):
            done = completion.claim()
            try:
                super()._handle_connection(request, address)
            finally:
                done.set()

    class SequentialClient(Client):
        def _request(self, *args, **kwargs):
            with request_boundary():
                return super()._request(*args, **kwargs)

    def request(url, path=plain, body=add, role="operator", method="POST", media="application/sparql-update", extra=None):
        with request_boundary():
            return raw_request(url, path, body, role, method, media, extra)

    def raw_request(url, path, body, role, method, media, extra):
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
        headers = {"Content-Type": media, **({"Authorization": "Bearer " + tokens[role]} if role else {}),
                   **(extra or {})}
        try:
            conn.request(method, path, body, headers)
            response = conn.getresponse()
            return response.status, response.getheader("Cache-Control"), json.loads(response.read())
        finally:
            conn.close()

    with serving(binary, db, False, **opts) as url:
        assert request(url)[0] == 404
    enabled = dict(opts, dataset_update_preview_address_space_mib=128)
    if not sys.platform.startswith("linux"):
        try:
            Endpoint(binary, db, **enabled)
        except ValueError:
            return
        raise AssertionError("non-Linux preview enabled")
    scoped_config = root / "preview-scoped.json"
    scoped_config.write_text(json.dumps({"version": 3, "tokens": [{
        "role": "read", "principal_id": "scoped", "graph_iri": "urn:rules",
        "sha256": hashlib.sha256(secrets.token_urlsafe(32).encode()).hexdigest()}]}))
    scoped_config.chmod(0o600)
    for invalid in ({"dataset": True}, {"dataset": False, "auth_policy": opts["auth_policy"]},
                    dict(opts, fixed_catalog_version=version, dataset_disk_reads=True),
                    dict(opts, auth_policy=AuthPolicy.load(scoped_config))):
        try:
            Endpoint(binary, db, dataset_update_preview_address_space_mib=128, **invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("preview enabled outside authenticated unrestricted dataset")
    for invalid_budget in (0, True, 31, 4097):
        try:
            Endpoint(binary, db, dataset_update_preview_address_space_mib=invalid_budget, **opts)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid preview budget")
    before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
    class BusyPreview(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            assert self._verification_lock.acquire(blocking=False)
    with serving(binary, db, False, endpoint=BusyPreview, **enabled) as url:
        status, cache, problem = request(url)
        assert (status, cache, problem["code"]) == (503, "no-store", "busy")
    # Deterministic demonstration: finish sending the real first response,
    # then pause its inspection release. A second request must be refused
    # while the first handler still owns the lock, despite the first 200
    # already being consumed by the client. Release and wait for actual
    # cleanup, then a new request must succeed. This is legitimate 503.
    at_release, permit_release, first_done = Event(), Event(), Event()

    class PausedRelease:
        def __init__(self, original):
            self.original = original
            self.first = True

        def acquire(self, *args, **kwargs):
            return self.original.acquire(*args, **kwargs)

        def release(self):
            if self.first:
                self.first = False
                at_release.set()
                assert permit_release.wait(8), "preview deterministic release gate did not open"
            self.original.release()

    class PausedPreview(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._verification_lock = PausedRelease(self._verification_lock)
            self.first_started = False

        def _handle_connection(self, request, address):
            first = not self.first_started
            self.first_started = True
            try:
                super()._handle_connection(request, address)
            finally:
                if first:
                    first_done.set()

    with serving(binary, db, False, endpoint=PausedPreview, **enabled) as url:
        try:
            assert request(url)[0] == 200
            assert at_release.wait(8) and not first_done.is_set()
            status, cache, problem = request(url)
            assert (status, cache, problem["code"]) == (503, "no-store", "busy")
        finally:
            permit_release.set()
        assert first_done.wait(8), "first preview handler did not complete"
        assert request(url)[0] == 200
    print("Preview cleanup proof: first 200 received, concurrent admission 503, completed handler permits next 200")
    # A malformed native reply must never be forwarded as success.
    class MalformedPreview(Endpoint):
        def _managed_read(self, *a, **kw):
            return json.dumps({"status": "preview", "version": version, "staged_inserted": True,
                               "staged_deleted": 0, "registered_graphs": [], "removed_graphs": []}).encode(), 0
    with serving(binary, db, False, endpoint=MalformedPreview, **enabled) as url:
        assert request(url)[0] == 500

    completion = Completion()
    with serving(binary, db, False, endpoint=SequentialPreview, **enabled) as url:
        assert request(url, role=None)[0] == 401
        for role in ("read", "write", "receipt_monitor"):
            assert request(url, role=role)[0] == 403
        assert request(url, method="GET", body=None)[0] == 404
        assert request(url, media="application/sparql-query")[0] == 415
        # Refuse oversized declared length without reading the body.
        with request_boundary():
            conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=8)
            try:
                conn.request("POST", plain, headers={"Content-Type": "application/sparql-update",
                    "Authorization": "Bearer " + tokens["operator"], "Content-Length": str(1024 * 1024 + 1)})
                response = conn.getresponse()
                assert (response.status, response.getheader("Cache-Control"), json.loads(response.read())["code"]) == (
                    413, "no-store", "request_too_large")
            finally:
                conn.close()
        for args in ("", "version=bad", "version="+version+"&version="+version,
                     "version="+version+"&data=DEFAULT", "version="+version+"&shapes=urn%ZZ"):
            assert request(url, route + "?" + args)[0] == 400
        assert request(url, route + "?" + urlencode({"version": stale}))[2]["code"] == "stale_dataset"
        assert request(url, extra={"X-TripleBit-Write-ID": "a"*32})[0] == 400
        assert request(url, extra={"X-TripleBit-Write-Expect-Version": version})[0] == 400
        assert request(url, plain, body="LOAD <https://example.invalid/document>")[0] == 400
        expect = {"status": "preview", "version": version, "registered_graphs": ["urn:preview"],
                  "removed_graphs": [], "staged_inserted": 1, "staged_deleted": 0}
        assert request(url) == (200, "no-store", expect)
        assert request(url, guarded) == (200, "no-store", dict(expect, shacl_conforms=True))
        assert request(url, guarded, remove + ";" + add) == (200, "no-store", {
            "status": "rejected", "version": version, "shacl_conforms": False,
            "data_graph": None, "shapes_graph": "urn:rules", "results": [
                {"shape": "<urn:rule>", "focus": "<urn:order>", "path": "<urn:reference>",
                 "constraint": "minCount", "count": 0, "bound": 1}]})
        assert request(url, guarded, "DROP GRAPH <urn:rules>")[0] == 404
        assert request(url, guarded, "INSERT DATA { GRAPH <urn:rules> { <urn:new> <urn:p> <urn:o> } }")[0] == 400
        assert request(url, guarded, "INSERT DATA { <urn:po> <urn:p> <urn:o> }")[0] == 200
        client = SequentialClient(url, token=tokens["operator"])
        assert client.preview_update(add, version=version) == UpdatePreview(version, 1, 0, ("urn:preview",), (), None)
        assert client.preview_update(add, version=version, data_graph="DEFAULT", shapes_graph="urn:rules") == UpdatePreview(
            version, 1, 0, ("urn:preview",), (), True)
        rejected = client.preview_update(remove + ";" + add, version=version, data_graph="DEFAULT", shapes_graph="urn:rules")
        assert rejected == UpdatePreviewRejection(ShaclReport(False, version, None, "urn:rules", (
            ShaclViolation("<urn:rule>", "<urn:order>", "<urn:reference>", "minCount", count=0, bound=1),)))
        assert rejected.status == "rejected" and not rejected.shacl_conforms and not hasattr(rejected, "staged_inserted")
        expect_error(lambda: client.preview_update(add, version=stale), 409, "stale_dataset")
        expect_error(lambda: SequentialClient(url, token=tokens["read"]).preview_update(add, version=version), 403, "forbidden")
        for invalid in (
            {"version": "bad"}, {"version": version, "data_graph": "DEFAULT"},
            {"version": version, "shapes_graph": "urn:rules"},
            {"version": version, "data_graph": "urn:rules", "shapes_graph": "urn:rules"}):
            try:
                client.preview_update(add, **invalid)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid preview arguments accepted")
        try:
            Client(url).preview_update(add, version=version)
        except ValueError:
            pass
        else:
            raise AssertionError("anonymous SDK preview accepted")
        # The SDK validates the public wire independently of the native
        # decoder, including exact requested scope and nonconformance.
        reject_doc = {"status": "rejected", "version": version, "shacl_conforms": False,
                      "data_graph": None, "shapes_graph": "urn:rules", "results": [
                          {"shape": "<urn:rule>", "focus": "<urn:order>", "path": "<urn:reference>",
                           "constraint": "minCount", "count": 0, "bound": 1}]}
        malformed = [dict(expect, version=stale), dict(expect, staged_inserted=True),
                     dict(expect, removed_graphs=["urn:preview"]), dict(expect, shacl_conforms=False),
                     dict(reject_doc, version=stale), dict(reject_doc, shapes_graph="urn:other"),
                     dict(reject_doc, results=[]), dict(reject_doc, staged_inserted=0),
                     dict(reject_doc, shacl_conforms=True)]
        for doc in malformed:
            params = {} if doc["status"] == "preview" else {"data_graph": "DEFAULT", "shapes_graph": "urn:rules"}
            with patch.object(client, "_request", return_value=("application/json", json.dumps(doc))):
                expect_error(lambda: client.preview_update(add, version=version, **params), 200, "response_format")
        with patch.object(client, "_request", return_value=("application/json",
                json.dumps(expect).replace('"status": "preview"', '"status": "preview", "status": "preview"'))):
            expect_error(lambda: client.preview_update(add, version=version), 200, "response_format")
    completion = None
    with serving(binary, db, False, **dict(enabled, timeout_ms=150)) as url:
        with (db / "READERS").open("rb") as pin:
            fcntl.flock(pin, fcntl.LOCK_EX | fcntl.LOCK_NB)
            status, cache, problem = request(url)
            assert (status, cache, problem["code"]) == (504, "no-store", "timeout")
    assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
    print("Operator staged preview: opt-in, auth/version/SHACL rejection, LOAD refused, no publication")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        check(args.binary.resolve(), Path(tmp))
