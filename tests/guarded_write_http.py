"""Real loopback guarded recorded writes: authority, bounds and recovery."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import time
import fcntl
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit

from http_service import serving


def check(binary, directory):
    from triplebit_http import Client
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint, GUARDED_WRITE_ROUTE

    db = directory / "guarded-recorded-http"
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "read", "write", "receipt_monitor")}

    def config(name, roles):
        path = directory / name
        path.write_text(json.dumps({"version": 2, "tokens": [
            {"role": role, "principal_id": role, "sha256": hashlib.sha256(tokens[role].encode()).hexdigest()}
            for role in roles]}), encoding="utf-8")
        path.chmod(0o600)
        return AuthPolicy.load(path)

    policy = config("guarded-write-auth.json", tokens)
    opts = dict(dataset=True, auth_policy=policy, dataset_coordinate_writes=True, dataset_write_receipts=True)
    limit = dict(dataset_guarded_write_address_space_mib=256)
    def cli(*args, input=None):
        p = subprocess.run([binary, *args], text=True, input=input, capture_output=True, timeout=30)
        assert p.returncode == 0, p.stderr
        return p.stdout
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input="""INSERT DATA {
        <urn:focus> <urn:p> <urn:old> .
        GRAPH <urn:rules> {
            <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:focus> ;
                <http://www.w3.org/ns/shacl#path> <urn:p> ;
                <http://www.w3.org/ns/shacl#minCount> 1 .
        }
    }""")
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    cli("dataset-write-receipt-policy", db, "--require-fenced", "--expect-version", version)
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    request_id, stale_id, lost_id = "a" * 32, "b" * 32, "c" * 32
    path = GUARDED_WRITE_ROUTE + "?" + urlencode({"data": "DEFAULT", "shapes": "urn:rules"})
    bad = b"DELETE DATA { <urn:focus> <urn:p> <urn:old> }"
    good = b"INSERT DATA { <urn:focus> <urn:p> <urn:new> }"

    def request(url, body=good, role="write", ident=request_id, token=version, target=path, headers=None):
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=20)
        try:
            fields = {"Content-Type": "application/sparql-update"}
            if role is not None:
                fields["Authorization"] = "Bearer " + tokens[role]
            if ident is not None:
                fields["X-TripleBit-Write-ID"] = ident
            if token is not None:
                fields["X-TripleBit-Write-Expect-Version"] = token
            fields.update(headers or {})
            conn.request("POST", target, body, fields)
            r = conn.getresponse()
            return r.status, r.getheader("Cache-Control"), json.loads(r.read())
        finally:
            conn.close()

    with serving(binary, db, True, **opts) as url:
        assert request(url)[:2] == (404, "no-store")
    for changes in (
        {"auth_policy": None}, {"auth_policy": config("guarded-read-only-token.json", ["operator", "read"])},
        {"dataset": False}, {"updates": False}, {"dataset_coordinate_writes": False},
        {"dataset_write_receipts": False}, {"fixed_catalog_version": version},
        {"service_base": "urn:base:"},
        {"dataset_guarded_write_address_space_mib": 31}, {"dataset_guarded_write_address_space_mib": 4097},
    ):
        configured = {**opts, **limit, "updates": True, **changes}
        try:
            with Endpoint(binary, db, **configured):
                raise AssertionError(f"guarded profile unexpectedly accepted {list(changes)}")
        except ValueError:
            pass
    if not sys.platform.startswith("linux"):
        return

    # The authorized writer uses the latest reviewed version. An operator
    # still has preview-only permission and cannot publish.
    before = cli("dataset-export", db, "nquads")
    audit_path = directory / "guarded-http-audit.jsonl"
    with AuthorizationAudit(audit_path, version=2) as audit, serving(
            binary, db, True, **opts, **limit, dataset_update_preview_address_space_mib=256, auth_audit=audit) as url:
        client = Client(url, token=tokens["operator"])
        preview = client.preview_update(good.decode(), version=version, data_graph="DEFAULT", shapes_graph="urn:rules")
        assert preview.staged_inserted == 1 and preview.shacl_conforms is True
        for role in ("operator", "read", "receipt_monitor"):
            assert request(url, role=role)[:2] == (403, "no-store"), role
        assert request(url, role=None)[:2] == (401, "no-store")
        for kwargs in (
            {"ident": None}, {"ident": "A" * 32}, {"token": None}, {"token": "stale"},
            {"target": GUARDED_WRITE_ROUTE}, {"target": path + "&version=" + version},
            {"target": path + "&data=DEFAULT"}, {"target": path + "&unknown=1"},
            {"target": GUARDED_WRITE_ROUTE + "?data=DEFAULT&shapes=%ZZ"},
            {"body": b""}, {"body": b"\xff"}, {"headers": {"Expect": "100-continue"}},
        ):
            assert request(url, **kwargs)[:2] == (400, "no-store"), kwargs
        assert request(url, headers={"Origin": "https://example.invalid"})[:2] == (403, "no-store")
        assert request(url, headers={"Content-Type": "application/sparql-query"})[:2] == (415, "no-store")
        assert request(url, body=b"", headers={"Content-Length": str(1024 * 1024 + 1)})[:2] == (413, "no-store")
        # Strict ID/version header cardinality, no duplicate header ambiguity.
        for field, value in (("X-TripleBit-Write-ID", request_id), ("X-TripleBit-Write-Expect-Version", version)):
            conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
            try:
                conn.putrequest("POST", path)
                conn.putheader("Authorization", "Bearer " + tokens["write"])
                conn.putheader("Content-Type", "application/sparql-update")
                conn.putheader("Content-Length", str(len(good)))
                conn.putheader("X-TripleBit-Write-ID", request_id)
                conn.putheader("X-TripleBit-Write-Expect-Version", version)
                conn.putheader(field, value)
                conn.endheaders(good)
                r = conn.getresponse()
                assert (r.status, r.getheader("Cache-Control")) == (400, "no-store")
                r.read()
            finally:
                conn.close()

        status, cache, rejection = request(url, body=bad)
        assert (status, cache) == (200, "no-store") and rejection["status"] == "rejected"
        assert rejection["request_id"] == request_id and rejection["shacl_conforms"] is False
        assert rejection["results"][0]["focus"] == "<urn:focus>"
        assert "inserted" not in rejection and "committed_version" not in rejection
        assert json.loads(cli("dataset-write-receipt", db, request_id))["status"] == "not_observed"
        assert cli("dataset-export", db, "nquads") == before

        status, cache, receipt = request(url)
        assert (status, cache) == (200, "no-store") and receipt["status"] == "committed"
        assert receipt["previous_version"] == version and receipt["inserted"] == 1 and receipt["deleted"] == 0
        assert json.loads(cli("dataset-write-receipt", db, request_id)) == receipt
        assert request(url)[2] == receipt
        status, cache, mismatch = request(url, body=bad)
        assert (status, cache, mismatch["write_outcome"]) == (500, "no-store", "unknown")
        assert str(db) not in json.dumps(mismatch) and tokens["write"] not in json.dumps(mismatch)
        status, cache, stale = request(url, ident=stale_id)
        assert (status, cache, stale["code"], stale["write_outcome"]) == (409, "no-store", "stale_write_catalog", "not_committed")
        assert json.loads(cli("dataset-write-receipt", db, stale_id))["status"] == "not_observed"

    audit_text = audit_path.read_text(encoding="utf-8")
    events = [json.loads(line) for line in audit_text.splitlines()]
    assert any(e["action"] == "write" and e["role"] == "write" and e["decision"] == "allow" for e in events)
    assert any(e["action"] == "write" and e["role"] == "operator" and e["decision"] == "deny" for e in events)
    assert not any(secret in audit_text for secret in [request_id, "urn:rules", good.decode(), *tokens.values()])

    # Block the native reader pin: deadline does not falsely assert noncommit.
    # This isolated fixture also checks that the killed child left no receipt.
    active = []
    class TrackedEndpoint(Endpoint):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            active.append(self)

    with serving(binary, db, True, **opts, **limit, timeout_ms=1500,
                 dataset_update_preview_address_space_mib=256, endpoint=TrackedEndpoint) as url:
        with (db / "READERS").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    pending = pool.submit(request, url, ident=lost_id, token=receipt["committed_version"])
                    deadline = time.monotonic() + 1
                    while not active[-1]._verification_lock.locked():
                        assert time.monotonic() < deadline, "guard did not enter shared inspection slot"
                        time.sleep(0.01)
                    assert request(url, ident=stale_id, token=receipt["committed_version"])[0] == 503
                    preview = Client(url, token=tokens["operator"])
                    from triplebit_http import ServiceError
                    try:
                        preview.preview_update(good.decode(), version=receipt["committed_version"],
                                               data_graph="DEFAULT", shapes_graph="urn:rules")
                    except ServiceError as error:
                        assert (error.status, error.code) == (503, "busy")
                    else:
                        raise AssertionError("shared preview/guarded write budget was bypassed")
                    status, cache, result = pending.result(timeout=5)
                    assert (status, cache, result["code"], result["write_outcome"]) == (504, "no-store", "guarded_write_timeout", "unknown")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        assert json.loads(cli("dataset-write-receipt", db, lost_id))["status"] == "not_observed"

    # Wrap only the guarded update process; the real native command publishes
    # then an intentionally lost response times out. Other commands run normally.
    marker = directory / "guarded-http-published"
    wrapper = directory / "guarded-http-lost-binary"
    wrapper.write_text(f"""#!{sys.executable}
import os, subprocess, sys, time
if sys.argv[1] == "dataset-update" and "--request-id" in sys.argv:
    result = subprocess.run([{str(binary)!r}, *sys.argv[1:]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode == 0:
        with open({str(marker)!r}, "w") as output:
            output.write(str(os.getpid()))
    time.sleep(30)
else:
    os.execv({str(binary)!r}, [{str(binary)!r}, *sys.argv[1:]])
""", encoding="utf-8")
    wrapper.chmod(0o700)
    lost_body = b"INSERT DATA { <urn:focus> <urn:p> <urn:another> }"
    with serving(wrapper, db, True, **opts, **limit, timeout_ms=4000) as url:
        status, cache, outcome = request(url, body=lost_body, ident=lost_id, token=receipt["committed_version"])
        assert (status, cache, outcome["code"], outcome["write_outcome"]) == (504, "no-store", "guarded_write_timeout", "unknown")
        assert marker.exists(), "native write must actually have committed before timeout"
        observed = Client(url, token=tokens["write"]).write_receipt(lost_id)
        assert observed is not None and observed.previous_version == receipt["committed_version"]
    with serving(binary, db, True, **opts, **limit) as url:
        status, cache, saved = request(url, body=lost_body, ident=lost_id, token=receipt["committed_version"])
        assert (status, cache, saved["status"]) == (200, "no-store", "committed")
        assert saved == json.loads(cli("dataset-write-receipt", db, lost_id))
        assert saved["committed_version"] == observed.committed_version
    # A configured native reserve applies to the guarded process as well.
    # A receipt replay does not require fresh capacity.
    reserve_id = "f" * 32
    reserve_body = b"INSERT DATA { <urn:focus> <urn:p> <urn:reserve> }"
    reserved_version = saved["committed_version"]
    with serving(binary, db, True, **opts, **limit, recorded_min_free_bytes=2**63-1) as url:
        status, cache, problem = request(url, body=reserve_body, ident=reserve_id, token=reserved_version)
        assert (status, cache, problem["code"], problem["write_outcome"]) == (507, "no-store", "storage_reserve", "not_committed")
        assert request(url, body=lost_body, ident=lost_id, token=receipt["committed_version"])[2] == saved
        conn = HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=10)
        try:
            conn.request("GET", "/v1/metrics", headers={"Authorization": "Bearer " + tokens["operator"]})
            r = conn.getresponse(); assert r.status == 200
            assert 'triplebit_recorded_storage_refusals_total{reason="reserve"} 1' in r.read().decode()
        finally: conn.close()
        assert json.loads(cli("dataset-write-receipt", db, reserve_id))["status"] == "not_observed"
        assert json.loads(cli("dataset-list", db, "--json"))["version"] == reserved_version
    with serving(binary, db, True, **opts, **limit, recorded_min_free_bytes=1) as url:
        status, cache, resumed = request(url, body=reserve_body, ident=reserve_id, token=reserved_version)
        assert (status, cache, resumed["status"]) == (200, "no-store", "committed")
        assert resumed["previous_version"] == reserved_version and resumed["inserted"] == 1
    assert cli("dataset-export", db, "nquads").count("<urn:another>") == 1
    assert cli("dataset-export", db, "nquads").count("<urn:reserve>") == 1
    cli("dataset-verify", db)
    print("Guarded recorded HTTP: profile and permissions, preview, rejection, exact replay, stale fence, killed before/after publication")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    with tempfile.TemporaryDirectory(prefix="triplebit-guarded-http-") as work:
        check(args.binary.resolve(), Path(work))
