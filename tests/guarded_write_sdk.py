"""Python guarded recorded write SDK, strict outcome and real native endpoint."""
import argparse
from dataclasses import FrozenInstanceError
from email.message import Message
from io import BytesIO
import fcntl
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from http_service import serving


def check(binary, directory):
    from triplebit_http import Client, GuardedWriteRejection, ServiceError, WriteOutcomeUnknown, WriteReceipt
    from triplebit_http.auth import AuthPolicy

    secret = secrets.token_urlsafe(32)
    client = Client("http://127.0.0.1:1234", token=secret)
    ident, version = "a" * 32, "1-2"
    opts = dict(request_id=ident, expected_version=version, data_graph="DEFAULT", shapes_graph="urn:rules")
    body = "INSERT DATA { <urn:s> <urn:p> <urn:o> }"

    def submit(**overrides):
        return client.update_recorded_validated_at(body, **{**opts, **overrides})
    def unknown(callback, cause=None):
        try:
            callback()
        except WriteOutcomeUnknown as exc:
            assert exc.request_id == ident and secret not in str(exc)
            if cause is not None:
                assert exc.cause_code == cause, exc.cause_code
        else:
            raise AssertionError("expected unknown guarded write outcome")

    committed = {"status": "committed", "request_id": ident, "previous_version": version,
                 "committed_version": "3-4", "inserted": 2**64 - 1, "deleted": 0}
    with patch.object(client, "_request", return_value=("application/json", json.dumps(committed))) as send:
        receipt = submit()
        assert receipt == WriteReceipt(ident, version, "3-4", 2**64 - 1, 0)
        request = send.call_args.args[0]
        assert urlsplit(request.full_url).path == "/v1/guarded-recorded-sparql"
        assert parse_qs(urlsplit(request.full_url).query) == {"data": ["DEFAULT"], "shapes": ["urn:rules"]}
        assert request.get_method() == "POST" and request.data == body.encode()
        assert request.get_header("X-triplebit-write-id") == ident
        assert request.get_header("X-triplebit-write-expect-version") == version
        assert send.call_count == 1
    violation = {"shape": "<urn:r>", "focus": "<urn:s>", "path": "<urn:p>", "constraint": "minCount",
                 "count": 0, "bound": 1, "messages": ['"必须提供"@zh']}
    rejected = {"status": "rejected", "request_id": ident, "version": version, "data_graph": None,
                "shapes_graph": "urn:rules", "shacl_conforms": False, "results": [violation]}
    with patch.object(client, "_request", return_value=("application/json", json.dumps(rejected))) as send:
        result = submit()
        assert isinstance(result, GuardedWriteRejection) and result.version == version
        assert result.report.results[0].messages == ('"必须提供"@zh',)
        assert result.report.conforms is False and send.call_count == 1
        try:
            result.request_id = "other"
        except FrozenInstanceError:
            pass
        else:
            raise AssertionError("guarded rejection must be immutable")
    malformed = (
        {**committed, "inserted": True}, {**committed, "inserted": 2**64},
        {**committed, "previous_version": "1-1"}, {**committed, "committed_version": version},
        {**committed, "request_id": "b"*32}, {**committed, "extra": True},
        {**rejected, "data_graph": "urn:wrong"}, {**rejected, "version": "1-1"},
        {**rejected, "shacl_conforms": True}, {**rejected, "results": []}, {**rejected, "inserted": 1},
    )
    for response in [json.dumps(x) for x in malformed] + [b'{"status":"committed",' + json.dumps(committed).encode()[1:], "bad"]:
        with patch.object(client, "_request", return_value=("application/json", response)) as send:
            unknown(submit, "response_format")
            assert send.call_count == 1

    for changes in ({"request_id": "A"*32}, {"expected_version": "latest"}, {"data_graph": "bad"},
                    {"shapes_graph": "DEFAULT"}, {"data_graph": "urn:rules"}):
        with patch.object(client, "_request") as send:
            try:
                submit(**changes)
            except ValueError:
                send.assert_not_called()
            else:
                raise AssertionError(changes)
    client.endpoint = "http://127.0.0.1:4321/v1/sparql"
    with patch.object(client, "_request") as send:
        try:
            submit()
        except ValueError:
            send.assert_not_called()
        else:
            raise AssertionError("mutable endpoint must not move write credential")
    client.endpoint = "http://127.0.0.1:1234/v1/sparql"

    def http_error(status, error_code, outcome=None):
        headers = Message()
        headers["Content-Type"] = "application/json"
        headers["X-TripleBit-API-Version"] = "1"
        doc = {"code": error_code, "message": "secret " + secret}
        if outcome is not None:
            doc["write_outcome"] = outcome
        return HTTPError(client.endpoint, status, "error", headers, BytesIO(json.dumps(doc).encode()))
    for status, code, outcome in ((504, "guarded_write_timeout", "unknown"), (500, "guarded_write_unknown", "unknown"),
                                  (503, "busy", "unknown"), (409, "stale_write_catalog", None),
                                  (507, "storage_reserve", None), (503, "storage_probe_unavailable", "unknown"),
                                  (504, "write_admission_timeout", "bogus")):
        with patch.object(client._auth_opener, "open", side_effect=http_error(status, code, outcome)) as send:
            unknown(submit)
            assert send.call_count == 1
    for status, code, outcome in ((409, "stale_write_catalog", "not_committed"), (503, "busy", None),
                                  (403, "forbidden", None), (507, "storage_reserve", "not_committed"),
                                  (503, "storage_probe_unavailable", "not_committed")):
        with patch.object(client._auth_opener, "open", side_effect=http_error(status, code, outcome)) as send:
            try:
                submit()
            except ServiceError as exc:
                assert not isinstance(exc, WriteOutcomeUnknown)
                assert (exc.status, exc.code, exc.write_outcome) == (status, code, "not_committed")
                assert secret not in str(exc) and send.call_count == 1
            else:
                raise AssertionError("expected typed prepublication refusal")
    if not sys.platform.startswith("linux"):
        return

    db = directory / "guarded-sdk-db"
    def cli(*args, input=None):
        p = subprocess.run([binary, *args], text=True, input=input, capture_output=True, timeout=30)
        assert p.returncode == 0, p.stderr
        return p.stdout
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input="""INSERT DATA {
        <urn:s> <urn:p> <urn:old> .
        GRAPH <urn:rules> {
          <urn:r> <http://www.w3.org/ns/shacl#targetNode> <urn:s> ;
            <http://www.w3.org/ns/shacl#path> <urn:p> ; <http://www.w3.org/ns/shacl#minCount> 1 .
        }
    }""")
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    opts["expected_version"] = version
    config = directory / "guarded-sdk-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": "write", "principal_id": "writer", "sha256": hashlib.sha256(secret.encode()).hexdigest()}]}))
    config.chmod(0o600)
    service = dict(dataset=True, auth_policy=AuthPolicy.load(config), dataset_coordinate_writes=True,
                   dataset_write_receipts=True, dataset_guarded_write_address_space_mib=256)
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=secret)
        violation = writer.update_recorded_validated_at("DELETE DATA { <urn:s> <urn:p> <urn:old> }", **opts)
        assert isinstance(violation, GuardedWriteRejection) and writer.write_receipt(ident) is None
        receipt = writer.update_recorded_validated_at(body, **opts)
        assert isinstance(receipt, WriteReceipt) and receipt.inserted == 1
        assert writer.write_receipt(ident) == receipt and writer.update_recorded_validated_at(body, **opts) == receipt
        try:
            writer.update_recorded_validated_at(body, **{**opts, "request_id": "b"*32})
        except ServiceError as exc:
            assert (exc.status, exc.code, exc.write_outcome) == (409, "stale_write_catalog", "not_committed")
        else:
            raise AssertionError("fresh old-version attempt accepted")
    with serving(binary, db, True, recorded_min_free_bytes=2**63-1, **service) as url:
        writer = Client(url, token=secret)
        try:
            writer.update_recorded_validated_at(body, **{**opts, "request_id": "d"*32,
                "expected_version": receipt.committed_version})
        except ServiceError as exc:
            assert (exc.status, exc.code, exc.write_outcome) == (507, "storage_reserve", "not_committed")
            assert not isinstance(exc, WriteOutcomeUnknown)
        else:
            raise AssertionError("guarded reserve bypassed")
        assert writer.write_receipt("d"*32) is None
        assert writer.update_recorded_validated_at(body, **opts) == receipt
    with serving(binary, db, True, timeout_ms=750, **service) as url:
        writer = Client(url, token=secret)
        with (db / "READERS").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                try:
                    writer.update_recorded_validated_at(body, **{**opts, "request_id": "c"*32,
                        "expected_version": receipt.committed_version})
                except WriteOutcomeUnknown as exc:
                    assert exc.request_id == "c"*32 and exc.cause_code == "guarded_write_timeout"
                else:
                    raise AssertionError("locked guarded write did not return unknown")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        assert writer.write_receipt("c"*32) is None
    print("Python guarded write SDK: exact receipt and bilingual rejection, pre-dispatch checks, unknown outcomes, real loopback replay")
    check_or_guarded(binary, directory)
    check_logical_guarded(binary, directory)
    check_not_guarded(binary, directory)
    check_qualified_guarded(binary, directory)
    check_qualified_disjoint_guarded(binary, directory)
    check_node_guarded(binary, directory)


def check_or_guarded(binary, directory):
    """Actual version-fenced managed HTTP disjunction preview/rejection/commit."""
    from triplebit_http import (Client, GuardedWriteRejection, ShaclReport,
                                ShaclViolation, WriteReceipt)
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return

    db = directory / "guarded-or-sdk-db"
    def cli(*args, input=None):
        result = subprocess.run([binary, *args], text=True, input=input, capture_output=True, timeout=30)
        assert result.returncode == 0, result.stderr
        return result.stdout
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
      PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:s> <urn:choice> "valid" }
        GRAPH <urn:archive> { <urn:bad> a <urn:Approved> . }
        GRAPH <urn:rules> {
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:choice>; sh:or <urn:list> .
          <urn:list> rdf:first <urn:stringLeaf>; rdf:rest <urn:rest> .
          <urn:rest> rdf:first <urn:classLeaf>; rdf:rest rdf:nil .
          <urn:stringLeaf> sh:datatype xsd:string .
          <urn:classLeaf> sh:class <urn:Approved> .
        }
      }""")
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    cli("dataset-write-receipt-policy", db, "--require-fenced", "--expect-version", version)
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    before = cli("dataset-export", db, "nquads")
    head = (db / "HEAD").read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "write", "read")}
    config = directory / "guarded-or-sdk-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    service = dict(dataset=True, auth_policy=AuthPolicy.load(config), dataset_coordinate_writes=True,
                   dataset_write_receipts=True, dataset_guarded_write_address_space_mib=256,
                   dataset_update_preview_address_space_mib=256)
    bad = "INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:choice> <urn:bad> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    good = 'INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:choice> "new" } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }'
    expected = ShaclReport(False, version, "urn:live", "urn:rules", (
        ShaclViolation("<urn:r>", "<urn:s>", "<urn:choice>", "or", value="<urn:bad>", expected="<urn:list>"),))
    opts = dict(expected_version=version, data_graph="urn:live", shapes_graph="urn:rules")
    # Each related admission-sensitive request is in a finished endpoint
    # context; no retry or assumption that a sent response released a lock.
    with serving(binary, db, True, **service) as url:
        operator = Client(url, token=tokens["operator"])
        preview = operator.preview_update(bad, version=version, data_graph="urn:live", shapes_graph="urn:rules")
        assert isinstance(preview, UpdatePreviewRejection) and preview.report == expected
    assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
    rejected_id = "e" * 32
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=tokens["write"])
        rejected = writer.update_recorded_validated_at(bad, request_id=rejected_id, **opts)
        assert isinstance(rejected, GuardedWriteRejection) and rejected.report == expected
        assert writer.write_receipt(rejected_id) is None
    assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
    accepted_id = "f" * 32
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=tokens["write"])
        receipt = writer.update_recorded_validated_at(good, request_id=accepted_id, **opts)
        assert isinstance(receipt, WriteReceipt) and receipt.inserted == 2 and receipt.deleted == 0
        assert writer.write_receipt(accepted_id) == receipt and writer.write_receipt(rejected_id) is None
    after = cli("dataset-export", db, "nquads")
    assert sorted(after.splitlines()) == sorted(before.splitlines() + [
        '<urn:s> <urn:choice> "new" <urn:live> .', '<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db / "HEAD").read_bytes() != head
    print("Actual recorded guarded sh:or HTTP: preview/rejected report exact, no rejected receipt, accepted two-graph write exact")


def check_logical_guarded(binary, directory):
    """Actual AND/XONE independent failure and accepted fenced transaction."""
    from triplebit_http import Client, GuardedWriteRejection, ShaclReport, ShaclViolation, WriteReceipt
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return
    db = directory / "guarded-and-xone-sdk-db"
    def cli(*args, input=None):
        result = subprocess.run([binary, *args], text=True, input=input, capture_output=True, timeout=30)
        assert result.returncode == 0, result.stderr
        return result.stdout
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:A> . }
        GRAPH <urn:archive> { <urn:bad> a <urn:A> . }
        GRAPH <urn:rules> {
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:and <urn:andList>; sh:xone <urn:xoneList> .
          <urn:a> sh:class <urn:A> . <urn:b> sh:class <urn:B> . <urn:iri> sh:nodeKind sh:IRI .
          <urn:andList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:iri>;
              <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:andRest> .
          <urn:andRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:a>;
              <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
          <urn:xoneList> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:a>;
              <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <urn:xoneRest> .
          <urn:xoneRest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> <urn:b>;
              <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
        }
      }""")
    stale = json.loads(cli("dataset-list", db, "--json"))["version"]
    cli("dataset-write-receipt-policy", db, "--require-fenced", "--expect-version", stale)
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    before = cli("dataset-export", db, "nquads")
    head = (db / "HEAD").read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "write", "read")}
    config = directory / "guarded-and-xone-sdk-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    service = dict(dataset=True, auth_policy=AuthPolicy.load(config), dataset_coordinate_writes=True,
                   dataset_write_receipts=True, dataset_guarded_write_address_space_mib=256,
                   dataset_update_preview_address_space_mib=256)
    opts = dict(expected_version=version, data_graph="urn:live", shapes_graph="urn:rules")
    # AND failure with one XONE match (class B only); and separate XONE
    # failure with AND matching (class A and B simultaneously).
    failed = [
        ("a"*32, "<urn:s> <urn:p> <urn:bad> . <urn:bad> a <urn:B> .", "<urn:bad>", "and", "<urn:andList>"),
        ("b"*32, "<urn:good> a <urn:B> .", "<urn:good>", "xone", "<urn:xoneList>"),
    ]
    for request_id, body, value, kind, list_head in failed:
        bad = f"INSERT DATA {{ GRAPH <urn:live> {{ {body} }} GRAPH <urn:extra> {{ <urn:x> <urn:p> <urn:y> }} }}"
        expected = ShaclReport(False, version, "urn:live", "urn:rules", (
            ShaclViolation("<urn:r>", "<urn:s>", "<urn:p>", kind, value=value, expected=list_head),))
        with serving(binary, db, True, **service) as url:
            client = Client(url, token=tokens["operator"])
            assert client.validate_shacl("urn:live", "urn:rules", version=version) == ShaclReport(True, version, "urn:live", "urn:rules", ())
        with serving(binary, db, True, **service) as url:
            operator = Client(url, token=tokens["operator"])
            preview = operator.preview_update(bad, version=version, data_graph="urn:live", shapes_graph="urn:rules")
            assert isinstance(preview, UpdatePreviewRejection) and preview.report == expected
        assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
        with serving(binary, db, True, **service) as url:
            writer = Client(url, token=tokens["write"])
            rejected = writer.update_recorded_validated_at(bad, request_id=request_id, **opts)
            assert isinstance(rejected, GuardedWriteRejection) and rejected.report == expected
            assert writer.write_receipt(request_id) is None
        assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
    good = "INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> . <urn:ok> a <urn:A> . } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    accepted_id = "c" * 32
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=tokens["write"])
        receipt = writer.update_recorded_validated_at(good, request_id=accepted_id, **opts)
        assert isinstance(receipt, WriteReceipt) and receipt.inserted == 3 and receipt.deleted == 0
        assert writer.write_receipt(accepted_id) == receipt
        assert all(writer.write_receipt(row[0]) is None for row in failed)
    after = cli("dataset-export", db, "nquads")
    assert sorted(after.splitlines()) == sorted(before.splitlines() + [
        '<urn:s> <urn:p> <urn:ok> <urn:live> .',
        '<urn:ok> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> <urn:A> <urn:live> .',
        '<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db / "HEAD").read_bytes() != head
    print("Actual recorded guarded sh:and/sh:xone HTTP: distinct rejected reports and exact accepted receipt/model")


def check_not_guarded(binary, directory):
    """Actual version-fenced NOT preview, rejected and accepted transactions."""
    from triplebit_http import Client, GuardedWriteRejection, ShaclReport, ShaclViolation, WriteReceipt
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return
    db = directory / "guarded-not-sdk-db"
    def cli(*args, input=None):
        result = subprocess.run([binary, *args], text=True, input=input, capture_output=True, timeout=30)
        assert result.returncode == 0, result.stderr
        return result.stdout
    cli("dataset-create", db)
    cli("dataset-update", db, "-", input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:Other> . }
        GRAPH <urn:archive> { <urn:ok> a <urn:Blocked> . }
        GRAPH <urn:rules> {
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:not <urn:n> .
          <urn:n> sh:class <urn:Blocked> .
        }
      }""")
    stale = json.loads(cli("dataset-list", db, "--json"))["version"]
    cli("dataset-write-receipt-policy", db, "--require-fenced", "--expect-version", stale)
    version = json.loads(cli("dataset-list", db, "--json"))["version"]
    before = cli("dataset-export", db, "nquads")
    head = (db / "HEAD").read_bytes()
    tokens = {role: secrets.token_urlsafe(32) for role in ("operator", "write", "read")}
    config = directory / "guarded-not-sdk-auth.json"
    config.write_text(json.dumps({"version": 2, "tokens": [
        {"role": role, "principal_id": role, "sha256": hashlib.sha256(token.encode()).hexdigest()}
        for role, token in tokens.items()]}))
    config.chmod(0o600)
    service = dict(dataset=True, auth_policy=AuthPolicy.load(config), dataset_coordinate_writes=True,
                   dataset_write_receipts=True, dataset_guarded_write_address_space_mib=256,
                   dataset_update_preview_address_space_mib=256)
    opts = dict(expected_version=version, data_graph="urn:live", shapes_graph="urn:rules")
    bad = "INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:bad> . <urn:bad> a <urn:Blocked> . } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    expected = ShaclReport(False, version, "urn:live", "urn:rules", (
        ShaclViolation("<urn:r>", "<urn:s>", "<urn:p>", "not", value="<urn:bad>", expected="<urn:n>"),))
    with serving(binary, db, True, **service) as url:
        operator = Client(url, token=tokens["operator"])
        assert operator.validate_shacl("urn:live", "urn:rules", version=version) == ShaclReport(True, version, "urn:live", "urn:rules", ())
    with serving(binary, db, True, **service) as url:
        operator = Client(url, token=tokens["operator"])
        preview = operator.preview_update(bad, version=version, data_graph="urn:live", shapes_graph="urn:rules")
        assert isinstance(preview, UpdatePreviewRejection) and preview.report == expected
    assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
    rejected_id = "d" * 32
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=tokens["write"])
        rejected = writer.update_recorded_validated_at(bad, request_id=rejected_id, **opts)
        assert isinstance(rejected, GuardedWriteRejection) and rejected.report == expected
        assert writer.write_receipt(rejected_id) is None
    assert (db / "HEAD").read_bytes() == head and cli("dataset-export", db, "nquads") == before
    # Class membership in the archive does not invalidate a live value.
    good = "INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    accepted_id = "e" * 32
    with serving(binary, db, True, **service) as url:
        writer = Client(url, token=tokens["write"])
        receipt = writer.update_recorded_validated_at(good, request_id=accepted_id, **opts)
        assert isinstance(receipt, WriteReceipt) and receipt.inserted == 2 and receipt.deleted == 0
        assert writer.write_receipt(accepted_id) == receipt and writer.write_receipt(rejected_id) is None
    after = cli("dataset-export", db, "nquads")
    assert sorted(after.splitlines()) == sorted(before.splitlines() + [
        '<urn:s> <urn:p> <urn:ok> <urn:live> .', '<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db / "HEAD").read_bytes() != head
    print("Actual recorded guarded sh:not HTTP: exact rejected report, absent rejected receipt and pinned accepted model")


def check_qualified_guarded(binary, directory):
    """Actual qualified min/max fenced rejection, preview and exact accepted model."""
    from triplebit_http import Client, GuardedWriteRejection, ShaclReport, ShaclViolation, WriteReceipt
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return
    db = directory / "guarded-qualified-sdk-db"
    def cli(*args,input=None):
        result=subprocess.run([binary,*args],text=True,input=input,capture_output=True,timeout=30)
        assert result.returncode==0,result.stderr
        return result.stdout
    cli("dataset-create",db)
    cli("dataset-update",db,"-",input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:s> <urn:p> <urn:good> . <urn:good> a <urn:Approved> . }
        GRAPH <urn:archive> { <urn:ok> a <urn:Approved> . }
        GRAPH <urn:rules> {
          <urn:r> sh:targetNode <urn:s>; sh:path <urn:p>; sh:qualifiedValueShape <urn:leaf>;
              sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1 .
          <urn:leaf> sh:class <urn:Approved> .
        }
      }""")
    stale=json.loads(cli("dataset-list",db,"--json"))["version"]
    cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",stale)
    version=json.loads(cli("dataset-list",db,"--json"))["version"]
    before=cli("dataset-export",db,"nquads");head=(db/"HEAD").read_bytes()
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","write","read")}
    config=directory/"guarded-qualified-sdk-auth.json"
    config.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    config.chmod(0o600)
    service=dict(dataset=True,auth_policy=AuthPolicy.load(config),dataset_coordinate_writes=True,
                 dataset_write_receipts=True,dataset_guarded_write_address_space_mib=256,
                 dataset_update_preview_address_space_mib=256)
    opts=dict(expected_version=version,data_graph="urn:live",shapes_graph="urn:rules")
    failed=[
        ("a"*32,"DELETE DATA { GRAPH <urn:live> { <urn:good> a <urn:Approved> } };","qualifiedMinCount",0),
        ("b"*32,"INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:bad> . <urn:bad> a <urn:Approved> } };","qualifiedMaxCount",2),
    ]
    for req,body,kind,count in failed:
        bad=body+" INSERT DATA { GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
        expected=ShaclReport(False,version,"urn:live","urn:rules",(
            ShaclViolation("<urn:r>","<urn:s>","<urn:p>",kind,count=count,bound=1,expected="<urn:leaf>"),))
        with serving(binary,db,True,**service) as url:
            operator=Client(url,token=tokens["operator"])
            assert operator.validate_shacl("urn:live","urn:rules",version=version)==ShaclReport(True,version,"urn:live","urn:rules",())
        with serving(binary,db,True,**service) as url:
            operator=Client(url,token=tokens["operator"])
            preview=operator.preview_update(bad,version=version,data_graph="urn:live",shapes_graph="urn:rules")
            assert isinstance(preview,UpdatePreviewRejection) and preview.report==expected
        assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
        with serving(binary,db,True,**service) as url:
            writer=Client(url,token=tokens["write"])
            rejected=writer.update_recorded_validated_at(bad,request_id=req,**opts)
            assert isinstance(rejected,GuardedWriteRejection) and rejected.report==expected
            assert writer.write_receipt(req) is None
        assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
    good="INSERT DATA { GRAPH <urn:live> { <urn:s> <urn:p> <urn:ok> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    accepted_id="c"*32
    with serving(binary,db,True,**service) as url:
        writer=Client(url,token=tokens["write"])
        receipt=writer.update_recorded_validated_at(good,request_id=accepted_id,**opts)
        assert isinstance(receipt,WriteReceipt) and receipt.inserted==2 and receipt.deleted==0
        assert writer.write_receipt(accepted_id)==receipt and all(writer.write_receipt(r[0]) is None for r in failed)
    after=cli("dataset-export",db,"nquads")
    assert sorted(after.splitlines())==sorted(before.splitlines()+[
        '<urn:s> <urn:p> <urn:ok> <urn:live> .','<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db/"HEAD").read_bytes()!=head
    print("Actual recorded guarded SHACL qualified cardinality HTTP: exact min/max rejection, receipt and accepted model")


def check_qualified_disjoint_guarded(binary, directory):
    """Recorded sibling exclusion is enforced atomically, not ordinary count."""
    from triplebit_http import Client, GuardedWriteRejection, ShaclReport, ShaclViolation, WriteReceipt
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return
    db=directory/"guarded-qualified-disjoint-sdk-db"
    def cli(*args,input=None):
        result=subprocess.run([binary,*args],text=True,input=input,capture_output=True,timeout=30)
        assert result.returncode==0,result.stderr
        return result.stdout
    cli("dataset-create",db)
    cli("dataset-update",db,"-",input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:f> <urn:p> <urn:good> . <urn:good> a <urn:ClassA> . }
        GRAPH <urn:archive> { <urn:good> a <urn:ClassB> . }
        GRAPH <urn:rules> {
          <urn:A> sh:class <urn:ClassA> . <urn:B> sh:class <urn:ClassB> .
          <urn:q> sh:targetNode <urn:f>; sh:path <urn:p>; sh:qualifiedValueShape <urn:A>;
              sh:qualifiedMinCount 1; sh:qualifiedMaxCount 1; sh:qualifiedValueShapesDisjoint true .
          <urn:s> sh:path <urn:p>; sh:qualifiedValueShape <urn:B>; sh:qualifiedMinCount 0 .
          <urn:parent> sh:property <urn:q>, <urn:s> .
        }
      }""")
    stale=json.loads(cli("dataset-list",db,"--json"))["version"]
    cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",stale)
    version=json.loads(cli("dataset-list",db,"--json"))["version"]
    before=cli("dataset-export",db,"nquads");head=(db/"HEAD").read_bytes()
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","write","read")}
    config=directory/"guarded-qualified-disjoint-sdk-auth.json"
    config.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    config.chmod(0o600)
    service=dict(dataset=True,auth_policy=AuthPolicy.load(config),dataset_coordinate_writes=True,
                 dataset_write_receipts=True,dataset_guarded_write_address_space_mib=256,
                 dataset_update_preview_address_space_mib=256)
    opts=dict(expected_version=version,data_graph="urn:live",shapes_graph="urn:rules")
    # Making the single A value also match B excludes it, even though A
    # remains true. Without sibling exclusion the count would still be one.
    bad="INSERT DATA { GRAPH <urn:live> { <urn:good> a <urn:ClassB> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    expected=ShaclReport(False,version,"urn:live","urn:rules",(
        ShaclViolation("<urn:q>","<urn:f>","<urn:p>","qualifiedMinCount",count=0,bound=1,expected="<urn:A>"),))
    with serving(binary,db,True,**service) as url:
        operator=Client(url,token=tokens["operator"])
        assert operator.validate_shacl("urn:live","urn:rules",version=version)==ShaclReport(True,version,"urn:live","urn:rules",())
    with serving(binary,db,True,**service) as url:
        operator=Client(url,token=tokens["operator"])
        preview=operator.preview_update(bad,version=version,data_graph="urn:live",shapes_graph="urn:rules")
        assert isinstance(preview,UpdatePreviewRejection) and preview.report==expected
    assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
    rejected_id="d"*32
    with serving(binary,db,True,**service) as url:
        writer=Client(url,token=tokens["write"])
        denied=writer.update_recorded_validated_at(bad,request_id=rejected_id,**opts)
        assert isinstance(denied,GuardedWriteRejection) and denied.report==expected
        assert writer.write_receipt(rejected_id) is None
    assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
    # A new overlap value is not counted. The original exclusive A remains.
    good="INSERT DATA { GRAPH <urn:live> { <urn:f> <urn:p> <urn:overlap> . <urn:overlap> a <urn:ClassA>, <urn:ClassB> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    accepted_id="e"*32
    with serving(binary,db,True,**service) as url:
        writer=Client(url,token=tokens["write"])
        receipt=writer.update_recorded_validated_at(good,request_id=accepted_id,**opts)
        assert isinstance(receipt,WriteReceipt) and receipt.inserted==4 and receipt.deleted==0
        assert writer.write_receipt(accepted_id)==receipt and writer.write_receipt(rejected_id) is None
    after=cli("dataset-export",db,"nquads")
    rdf_type="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    assert sorted(after.splitlines())==sorted(before.splitlines()+[
        '<urn:f> <urn:p> <urn:overlap> <urn:live> .',
        f'<urn:overlap> {rdf_type} <urn:ClassA> <urn:live> .',
        f'<urn:overlap> {rdf_type} <urn:ClassB> <urn:live> .',
        '<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db/"HEAD").read_bytes()!=head
    print("Actual recorded guarded qualified disjoint HTTP: exact exclusion rejection and accepted overlap model")


def check_node_guarded(binary, directory):
    """Recorded nested value conformance is enforced atomically."""
    from triplebit_http import Client, GuardedWriteRejection, ShaclReport, ShaclViolation, WriteReceipt
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.update_preview import UpdatePreviewRejection
    if not sys.platform.startswith("linux"):
        return
    db=directory/"guarded-node-sdk-db"
    def cli(*args,input=None):
        result=subprocess.run([binary,*args],text=True,input=input,capture_output=True,timeout=30)
        assert result.returncode==0,result.stderr
        return result.stdout
    cli("dataset-create",db)
    cli("dataset-update",db,"-",input="""
      PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA {
        GRAPH <urn:live> { <urn:f> <urn:p> <urn:good> . <urn:good> <urn:postal> "123" . }
        GRAPH <urn:archive> { <urn:bad> <urn:postal> "archive only" . }
        GRAPH <urn:rules> {
          <urn:n> sh:property <urn:postalRule> .
          <urn:postalRule> sh:path <urn:postal>; sh:minCount 1; sh:maxCount 1;
              sh:datatype <http://www.w3.org/2001/XMLSchema#string> .
          <urn:q> sh:targetNode <urn:f>; sh:path <urn:p>; sh:node <urn:n> .
        }
      }""")
    stale=json.loads(cli("dataset-list",db,"--json"))["version"]
    cli("dataset-write-receipt-policy",db,"--require-fenced","--expect-version",stale)
    version=json.loads(cli("dataset-list",db,"--json"))["version"]
    before=cli("dataset-export",db,"nquads");head=(db/"HEAD").read_bytes()
    tokens={role:secrets.token_urlsafe(32) for role in ("operator","write","read")}
    config=directory/"guarded-node-sdk-auth.json"
    config.write_text(json.dumps({"version":2,"tokens":[
        {"role":role,"principal_id":role,"sha256":hashlib.sha256(token.encode()).hexdigest()}
        for role,token in tokens.items()]}))
    config.chmod(0o600)
    service=dict(dataset=True,auth_policy=AuthPolicy.load(config),dataset_coordinate_writes=True,
                 dataset_write_receipts=True,dataset_guarded_write_address_space_mib=256,
                 dataset_update_preview_address_space_mib=256)
    opts=dict(expected_version=version,data_graph="urn:live",shapes_graph="urn:rules")
    # New linked object has no postal field in the selected graph.
    bad="INSERT DATA { GRAPH <urn:live> { <urn:f> <urn:p> <urn:bad> } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }"
    expected=ShaclReport(False,version,"urn:live","urn:rules",(
        ShaclViolation("<urn:q>","<urn:f>","<urn:p>","node",value="<urn:bad>",expected="<urn:n>"),))
    with serving(binary,db,True,**service) as url:
        operator=Client(url,token=tokens["operator"])
        assert operator.validate_shacl("urn:live","urn:rules",version=version)==ShaclReport(True,version,"urn:live","urn:rules",())
    with serving(binary,db,True,**service) as url:
        operator=Client(url,token=tokens["operator"])
        preview=operator.preview_update(bad,version=version,data_graph="urn:live",shapes_graph="urn:rules")
        assert isinstance(preview,UpdatePreviewRejection) and preview.report==expected
    assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
    rejected_id="d"*32
    with serving(binary,db,True,**service) as url:
        writer=Client(url,token=tokens["write"])
        denied=writer.update_recorded_validated_at(bad,request_id=rejected_id,**opts)
        assert isinstance(denied,GuardedWriteRejection) and denied.report==expected
        assert writer.write_receipt(rejected_id) is None
    assert (db/"HEAD").read_bytes()==head and cli("dataset-export",db,"nquads")==before
    # The complete nested value conforms in the exact selected graph.
    good='INSERT DATA { GRAPH <urn:live> { <urn:f> <urn:p> <urn:new> . <urn:new> <urn:postal> "456" } GRAPH <urn:extra> { <urn:x> <urn:p> <urn:y> } }'
    accepted_id="e"*32
    with serving(binary,db,True,**service) as url:
        writer=Client(url,token=tokens["write"])
        receipt=writer.update_recorded_validated_at(good,request_id=accepted_id,**opts)
        assert isinstance(receipt,WriteReceipt) and receipt.inserted==3 and receipt.deleted==0
        assert writer.write_receipt(accepted_id)==receipt and writer.write_receipt(rejected_id) is None
    after=cli("dataset-export",db,"nquads")
    assert sorted(after.splitlines())==sorted(before.splitlines()+[
        '<urn:f> <urn:p> <urn:new> <urn:live> .',
        '<urn:new> <urn:postal> "456" <urn:live> .',
        '<urn:x> <urn:p> <urn:y> <urn:extra> .'])
    assert (db/"HEAD").read_bytes()!=head
    print("Actual recorded guarded nested SHACL HTTP: one outer rejection and exact accepted model")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--python-root", type=Path, default=Path(__file__).resolve().parents[1] / "python")
    args = parser.parse_args()
    sys.path.insert(0, str(args.python_root.resolve()))
    with tempfile.TemporaryDirectory(prefix="triplebit-guarded-sdk-") as work:
        check(args.binary.resolve(), Path(work))
