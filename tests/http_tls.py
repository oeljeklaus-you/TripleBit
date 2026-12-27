"""Native-backed opt-in local TLS: transport, authorization and fail-closed startup."""
from contextlib import contextmanager, redirect_stderr
import hashlib
from io import StringIO
from http.client import HTTPConnection, HTTPSConnection
import json
import os
from pathlib import Path
import secrets
import selectors
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from threading import Thread
import warnings
from unittest.mock import patch


def generate_certificate(root, name):
    cert, key = root / f"{name}.crt", root / f"{name}.key"
    config = root / "openssl.cnf"
    config.write_text("[req]\nprompt=no\ndistinguished_name=dn\nx509_extensions=extensions\n"
                      "[dn]\nCN=127.0.0.1\n[extensions]\nsubjectAltName=IP:127.0.0.1\n"
                      "basicConstraints=critical,CA:FALSE\n")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", cert, "-days", "1", "-config", config],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=20)
    key.chmod(0o600)
    return cert, key


def launcher(binary, database, *args):
    import triplebit_http
    env = {**os.environ, "PYTHONPATH": str(Path(triplebit_http.__file__).resolve().parents[1])}
    return [sys.executable, "-m", "triplebit_http.server", str(database), "--binary", str(binary),
            "--port", "0", *map(str, args)], env


@contextmanager
def serve(binary, database, *args, scheme="https"):
    command, env = launcher(binary, database, *args)
    process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(timeout=15), "service did not print its address"
        value = process.stdout.readline().decode().strip()
        assert value.startswith(f"{scheme}://127.0.0.1:"), value
        yield int(value.rsplit(":", 1)[1])
    finally:
        process.terminate()
        stdout, stderr = process.communicate(timeout=15)
        assert not stdout and all(b"API request status=" in line for line in stderr.splitlines()), (stdout, stderr)


def credentials(path, entries, *, version=2):
    path.write_text(json.dumps({"version": version, "tokens": entries}))
    path.chmod(0o600)


def entry(role, token, principal_id, **extra):
    return {"role": role, "sha256": hashlib.sha256(token.encode("ascii")).hexdigest(),
            "principal_id": principal_id, **extra}


def request(port, context, *, path="/v1/sparql", query=None, update=False, token=None,
            headers=None):
    fields = {"Accept": "application/sparql-results+json", **(headers or {})}
    if query is not None:
        fields["Content-Type"] = "application/sparql-update" if update else "application/sparql-query"
    if token:
        fields["Authorization"] = "Bearer " + token
    conn = HTTPSConnection("127.0.0.1", port, timeout=4, context=context)
    try:
        conn.request("POST" if query is not None else "GET", path, body=query, headers=fields)
        response = conn.getresponse()
        negotiated = conn.sock.version() if conn.sock else None
        body = response.read()
        assert not token or token.encode() not in body
        return response.status, body, negotiated
    finally:
        conn.close()


def raw_no_http(port, payload=None):
    with socket.create_connection(("127.0.0.1", port), timeout=2) as sock:
        if payload:
            sock.sendall(payload)
        try:
            data = sock.recv(4096)
        except (ConnectionResetError, BrokenPipeError):
            data = b""
        assert b"HTTP/" not in data, data


def check_invalid(binary, database, root, config, cert, key, other_key):
    bad_key = root / "bad.key"
    bad_key.write_text("not a PEM file")
    bad_key.chmod(0o600)
    symbolic = root / "symlink.key"
    symbolic.symlink_to(key)
    fifo = root / "fifo.key"
    os.mkfifo(fifo, mode=0o600)
    public_key = root / "public.key"
    public_key.write_bytes(key.read_bytes())
    public_key.chmod(0o644)
    encrypted = root / "encrypted.key"
    subprocess.run(["openssl", "pkey", "-in", key, "-out", encrypted, "-aes256",
                    "-passout", "pass:synthetic-fixture"], check=True, timeout=10,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    encrypted.chmod(0o600)
    audit = root / "should-not-be-created.jsonl"
    base = ("--auth-config", config, "--auth-audit-log", audit)
    pairs = [
        (("--tls-certificate", cert), "requires both"),
        (("--tls-certificate", cert, "--tls-private-key", key), "requires --auth-config"),
        ((*base, "--tls-certificate", cert), "requires both"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", public_key), "permissions"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", symbolic), "regular service-owned"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", fifo), "permissions"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", bad_key), "usable PEM pair"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", encrypted), "usable PEM pair"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", other_key), "usable PEM pair"),
        ((*base, "--tls-certificate", cert, "--tls-private-key", key,
          "--dataset", "--dataset-direct-graph-store"), "does not support direct Graph Store"),
    ]
    for options, reason in pairs:
        command, env = launcher(binary, database, *options)
        result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=10)
        assert result.returncode == 2 and not result.stdout and reason.encode() in result.stderr, (
            reason, result.returncode, result.stdout, result.stderr)
        assert b"PRIVATE KEY" not in result.stderr and not audit.exists()
    print("TLS invalid-pair/permission/compatibility startup refusals: PASS")


def check_staged_tls(binary, root, cert, key, verified):
    """Exercise real staged native T commit/replay through verified HTTPS."""
    from triplebit_http import staged_transactions as stage

    assert verified.check_hostname and verified.verify_mode == ssl.CERT_REQUIRED
    writer, other_writer, reader = (secrets.token_urlsafe(32) for _ in range(3))
    auth_config = root / "staged-tls-auth.json"
    credentials(auth_config, [entry(role, token, principal) for role, token, principal in (
        ("write", writer, "alpha"), ("write", other_writer, "beta"), ("read", reader, "reader"))])
    database = root / "staged-tls-dataset"
    subprocess.run([binary, "dataset-create", database], check=True, stdout=subprocess.DEVNULL, timeout=15)
    head_path = database / "HEAD"

    def usage():
        return json.loads(subprocess.check_output([binary, "dataset-write-receipts", database], timeout=15))

    original = usage()["version"]
    assert usage()["used"] == 0
    transaction_id = secrets.token_hex(16)
    item = stage.ROUTE + "/" + transaction_id
    chunks = [b'INSERT DATA { <urn:tls-stage-a> <urn:p> "verified" };\n',
              b'INSERT DATA { GRAPH <urn:tls-stage-g> { <urn:tls-stage-b> <urn:p> "verified" } }']
    manifest = json.dumps({"operations": len(chunks),
                           "script_sha256": hashlib.sha256(b"".join(chunks)).hexdigest()}).encode("utf-8")
    begin = json.dumps({"request_id": transaction_id, "expected_version": original}).encode("utf-8")
    tls = ("--tls-certificate", cert, "--tls-private-key", key, "--auth-config", auth_config,
           "--dataset", "--allow-update", "--dataset-coordinate-writes", "--dataset-write-receipts",
           "--dataset-staged-transactions", "--workers", "2", "--queue-size", "2")

    def transact(port, method, path, *, auth=writer, token=None, data=None, media=None,
                 sequence=None, expected=200, context=verified, origin=None):
        headers = {"Authorization": "Bearer " + auth, "Accept": "application/json",
                   "Origin": origin or f"https://127.0.0.1:{port}"}
        if token is not None:
            headers[stage.TOKEN_HEADER] = token
        if media is not None:
            headers["Content-Type"] = media
        if sequence is not None:
            headers[stage.SEQUENCE_HEADER] = str(sequence)
        conn = HTTPSConnection("127.0.0.1", port, timeout=5, context=context)
        try:
            # Verify peer and negotiated TLS before placing any credentials
            # on the wire. HTTP/1.0 closes the server socket after each reply.
            conn.connect()
            assert isinstance(conn.sock, ssl.SSLSocket)
            assert conn.sock.version() in ("TLSv1.2", "TLSv1.3") and conn.sock.getpeercert()
            conn.request(method, path, body=data, headers=headers)
            with conn.getresponse() as response:
                assert response.status == expected, (response.status, expected)
                assert response.getheader("Cache-Control") == "no-store"
                raw = response.read()
            assert all(secret.encode("ascii") not in raw for secret in (writer, other_writer, reader))
            if token is not None:
                assert token.encode("ascii") not in raw
            if expected == 204:
                assert not raw
                return None
            return json.loads(raw)
        finally:
            conn.close()

    def stage_exact(port):
        response = transact(port, "POST", stage.ROUTE, data=begin, media="application/json", expected=201)
        assert response["request_id"] == transaction_id and response["expected_version"] == original
        token = response["token"]
        assert token not in (writer, other_writer, reader)
        for sequence, chunk in enumerate(chunks):
            status = transact(port, "POST", item + "/operations", token=token,
                              data=chunk, media="application/sparql-update", sequence=sequence)
            assert status["operations"] == sequence + 1
        assert status["script_sha256"] == json.loads(manifest)["script_sha256"]
        return token

    def ask(port, query):
        status, body, _ = request(port, verified, query=query, token=reader)
        assert status == 200
        return json.loads(body)["boolean"]

    with serve(binary, database, *tls) as port:
        # No plaintext HTTP response, and an untrusted certificate cannot
        # start a transaction or transmit the authenticated request.
        raw_no_http(port, b"POST /v1/transactions HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 0\r\n\r\n")
        try:
            transact(port, "POST", stage.ROUTE, data=begin, media="application/json",
                     expected=201, context=ssl.create_default_context())
        except ssl.SSLCertVerificationError:
            pass
        else:
            raise AssertionError("untrusted staged TLS request reached the service")
        transact(port, "POST", stage.ROUTE, data=begin, media="application/json",
                 expected=403, origin=f"http://127.0.0.1:{port}")
        transact(port, "POST", stage.ROUTE, auth=reader, data=begin,
                 media="application/json", expected=403)
        before = head_path.read_bytes()
        token = stage_exact(port)
        wrong_owner = transact(port, "GET", item, auth=other_writer, token=token, expected=404)
        wrong_token = transact(port, "GET", item, token=secrets.token_urlsafe(32), expected=404)
        absent = transact(port, "GET", stage.ROUTE + "/" + secrets.token_hex(16), token=token, expected=404)
        assert wrong_owner == wrong_token == absent == {"code": "not_found", "message": "unknown transaction"}
        transact(port, "POST", item + "/commit", auth=other_writer,
                 token=token, data=manifest, media="application/json", expected=404)
        transact(port, "GET", item, auth=reader, token=token, expected=403)
        assert head_path.read_bytes() == before and usage()["used"] == 0
        assert not ask(port, 'ASK { <urn:tls-stage-a> <urn:p> "verified" }')
        assert not ask(port, 'ASK { GRAPH <urn:tls-stage-g> { <urn:tls-stage-b> <urn:p> "verified" } }')
        transact(port, "POST", item + "/commit", token=token, data=manifest,
                 media="application/json", expected=204)
        committed = head_path.read_bytes()
        assert committed != before and usage()["used"] == 1 and usage()["version"] != original
        assert ask(port, 'ASK { <urn:tls-stage-a> <urn:p> "verified" }')
        assert ask(port, 'ASK { GRAPH <urn:tls-stage-g> { <urn:tls-stage-b> <urn:p> "verified" } }')
        # Repeat the exact manifest on the original session, rather than
        # beginning a fresh update on its newly committed catalog version.
        transact(port, "POST", item + "/commit", token=token, data=manifest,
                 media="application/json", expected=204)
        assert head_path.read_bytes() == committed and usage()["used"] == 1

    # A new verified TLS process cannot reuse any volatile session or success
    # cache. Restaging the same owner/ID/original version/exact script uses
    # native digest-verified replay, not a separate receipt-status endpoint.
    with serve(binary, database, *tls) as port:
        transact(port, "GET", item, token=token, expected=404)
        fresh_token = stage_exact(port)
        assert fresh_token != token
        transact(port, "POST", item + "/commit", token=fresh_token, data=manifest,
                 media="application/json", expected=204)
        assert head_path.read_bytes() == committed and usage()["used"] == 1
        assert ask(port, 'ASK { <urn:tls-stage-a> <urn:p> "verified" }')
        assert ask(port, 'ASK { GRAPH <urn:tls-stage-g> { <urn:tls-stage-b> <urn:p> "verified" } }')
    subprocess.run([binary, "dataset-verify", database], check=True,
                   stdout=subprocess.DEVNULL, timeout=15)
    print("TLS staged native atomic commit, owner isolation, exact original-fence restart replay: PASS")


def check_origin_contract(binary, directory):
    """Actual raw local HTTP/TLS headers, fail before a native dispatch."""
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint, Problem
    from triplebit_http.transport_tls import local_tls_context
    from triplebit_http import bulk_export

    root = directory / "origin-contract"
    root.mkdir(mode=0o700)
    cert, key = generate_certificate(root, "origin")
    verified = ssl.create_default_context(cafile=str(cert))
    assert verified.check_hostname and verified.verify_mode == ssl.CERT_REQUIRED
    tls = local_tls_context(cert, key, authenticated=True)
    db = root / "catalog"
    def cli(*args, payload=None):
        result = subprocess.run([binary, *map(str, args)], input=payload, capture_output=True,
                                check=True, timeout=10)
        return json.loads(result.stdout) if result.stdout else None
    subprocess.run([binary, "dataset-create", db], check=True, timeout=10, stdout=subprocess.DEVNULL)
    subprocess.run([binary, "dataset-update", db, "-"], input=b"INSERT DATA { <urn:origin:s> <urn:p> <urn:o> }",
                   check=True, timeout=10, stdout=subprocess.DEVNULL)
    initial_version = cli("dataset-write-receipts", db)["version"]
    cli("dataset-write-receipt-policy", db, "--require-fenced", "--expect-version", initial_version)
    usage = cli("dataset-write-receipts", db)
    version = usage["version"]
    head = (db / "HEAD").read_bytes()
    reader, writer = (secrets.token_urlsafe(32) for _ in range(2))
    conf = root / "auth.json"
    credentials(conf, [entry("read", reader, "reader"), entry("write", writer, "writer")])
    policy = AuthPolicy.load(conf)
    sentinel = "https://origin-synthetic-should-never-be-in-audit.invalid"
    ids = []
    failures = []
    logs = StringIO()

    def check_equal(actual, wanted, label):
        if actual != wanted:
            # Do not print wire data, credentials, IDs or untrusted header text.
            failures.append(label)

    with redirect_stderr(logs):
        for scheme, context in (("http", None), ("https", tls)):
            audit_path = root / (scheme + ".jsonl")
            with AuthorizationAudit(audit_path, version=2) as audit, Endpoint(
                    binary, db, dataset=True, dataset_disk_reads=True, memory_mib=1,
                    updates=True, dataset_coordinate_writes=True, dataset_write_receipts=True,
                    dataset_bulk_export_mib=1, auth_policy=policy, auth_audit=audit,
                    workers=2, queue_size=4, timeout_ms=5000,
                    request_header_timeout_ms=2000, tls_context=context) as service:
                thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
                thread.start()
                try:
                    port = service.server_port
                    host = f"127.0.0.1:{port}"
                    local = f"localhost:{port}"
                    origin = scheme + "://" + host
                    def wire(headers, *, token=reader, route="/v1/sparql", body=b"ASK { <urn:origin:s> <urn:p> <urn:o> }",
                             media="application/sparql-query", extra=()):
                        conn = (HTTPSConnection("127.0.0.1", port, timeout=4, context=verified)
                                if context is not None else HTTPConnection("127.0.0.1", port, timeout=4))
                        try:
                            # putheader preserves individual wire fields and their order.
                            conn.putrequest("POST", route, skip_host=True, skip_accept_encoding=True)
                            for field, value in headers:
                                conn.putheader(field, value)
                            if token is not None:
                                conn.putheader("Authorization", "Bearer " + token)
                            if not any(field.lower() == "accept" for field, _ in extra):
                                conn.putheader("Accept", "application/sparql-results+json")
                            for field, value in (*extra, ("Content-Type", media), ("Content-Length", str(len(body))),
                                                 ("Connection", "close")):
                                conn.putheader(field, value)
                            conn.endheaders(body)
                            response = conn.getresponse()
                            data = response.read(8193)
                            assert len(data) <= 8192
                            assert all(t.encode() not in data for t in (reader, writer))
                            assert response.headers.get_all("Cache-Control") == ["no-store"]
                            assert response.headers.get_all("X-TripleBit-API-Version") == ["1"]
                            return response.status, data, response.headers
                        finally:
                            conn.close()

                    for native_host in (host, local):
                        for fields in ([("Host", native_host)],
                                       [("Host", native_host), ("Origin", scheme + "://" + native_host)]):
                            code, data, _ = wire(fields)
                            assert code == 200 and json.loads(data).get("boolean") is True
                    bad = [
                        ("missing-host", [], "host"),
                        ("foreign-host", [("Host", "origin-synthetic-should-never-be-in-audit.invalid")], "host"),
                        ("duplicate-host-identical", [("Host", host), ("Host", host)], "host"),
                        ("duplicate-host-local-first", [("Host", host), ("Host", "elsewhere.invalid")], "host"),
                        ("duplicate-host-foreign-first", [("Host", "elsewhere.invalid"), ("Host", host)], "host"),
                        ("duplicate-host-distinct-local", [("Host", host), ("Host", local)], "host"),
                        ("foreign-origin", [("Host", host), ("Origin", sentinel)], "origin"),
                        ("duplicate-origin-identical", [("Host", host), ("Origin", origin), ("Origin", origin)], "origin"),
                        ("duplicate-origin-local-first", [("Host", host), ("Origin", origin), ("Origin", sentinel)], "origin"),
                        ("duplicate-origin-foreign-first", [("Host", host), ("Origin", sentinel), ("Origin", origin)], "origin"),
                        ("empty-origin", [("Host", host), ("Origin", "")], "origin"),
                    ]
                    # Actual receipt-enabled mutation route, but prevent any native
                    # work even on an unfixed service. A test-only dispatch fence
                    # returns 418 and records the call instead of mutating RDF.
                    for label, fields, reason in bad:
                        request_id = f"{len(ids)+1:032x}"
                        ids.append(request_id)
                        with patch.object(service, "execute", side_effect=Problem(418, "test_dispatch", "unexpected dispatch")) as native:
                            code, data, _ = wire(fields, token=writer, route="/v1/recorded-sparql",
                                                 body=b"INSERT DATA { <urn:refused-origin> <urn:p> <urn:o> }",
                                                 media="application/sparql-update", extra=(
                                                     ("X-TripleBit-Write-ID", request_id),
                                                     ("X-TripleBit-Write-Expect-Version", version)))
                            got = (code, json.loads(data).get("code"))
                            check_equal(got, (403, reason), scheme + "/" + label + "/typed")
                            check_equal(native.call_count, 0, scheme + "/" + label + "/dispatch")
                            print(f"{scheme} {label}: status={code}, code={got[1]}, dispatch={native.call_count}", flush=True)
                        events = [json.loads(line) for line in audit_path.read_text().splitlines()]
                        last = events[-1]
                        check_equal((last["action"], last["decision"], last["reason"], last["role"]),
                                    ("authenticate", "deny", "invalid_" + reason, None),
                                    scheme + "/" + label + "/audit")

                    # Valid singleton metadata never authenticates anonymous callers.
                    with patch.object(service, "execute", side_effect=Problem(418, "test_dispatch", "unexpected dispatch")) as native:
                        code, data, _ = wire([("Host", host), ("Origin", origin)], token=None)
                        assert code == 401 and json.loads(data)["code"] == "unauthenticated"
                        native.assert_not_called()

                    # The stricter existing bulk-export route continues to refuse
                    # duplicate Host and Origin. Valid singleton bulk remains exact.
                    extra = (("Accept", bulk_export.MEDIA), ("X-TripleBit-Expect-Version", version))
                    bulk_body = b"SELECT ?s WHERE { ?s <urn:p> <urn:o> }"
                    code, data, headers = wire([("Host", host)], route=bulk_export.ROUTE + "?default", body=bulk_body, extra=extra)
                    print(f"{scheme} valid bulk: status={code}, code={json.loads(data).get('code') if code != 200 else 'exact-check'}", flush=True)
                    assert code == 200 and data == b"?s\n<urn:origin:s>\n"
                    assert headers.get_all("X-TripleBit-Result-SHA256") == [hashlib.sha256(data).hexdigest()]
                    assert headers.get_all("X-TripleBit-Dataset-Version") == [version]
                    for label, fields, _ in bad:
                        if not label.startswith("duplicate-"):
                            continue
                        with patch.object(service._engines, "submit", side_effect=Problem(418, "test_dispatch", "unexpected dispatch")) as native:
                            code, data, _ = wire(fields, route=bulk_export.ROUTE + "?default", body=bulk_body, extra=extra)
                            print(f"{scheme} bulk {label}: status={code}, code={json.loads(data).get('code')}", flush=True)
                            assert code == 403 and json.loads(data)["code"] in ("host", "origin")
                            native.assert_not_called()
                finally:
                    service.shutdown()
                    thread.join(5)
                    assert not thread.is_alive()
            audit_text = audit_path.read_text()
            assert all(x not in audit_text for x in (reader, writer, sentinel, "urn:refused-origin", *ids))
            assert all(hashlib.sha256(x.encode()).hexdigest() not in audit_text for x in (reader, writer))
    assert all(x not in logs.getvalue() for x in (reader, writer, sentinel, "urn:refused-origin", *ids))
    assert (db / "HEAD").read_bytes() == head and cli("dataset-write-receipts", db) == usage
    assert all(cli("dataset-write-receipt", db, i)["status"] == "not_observed" for i in ids)
    print(f"local HTTP and verified TLS: unchanged HEAD/receipt inventory; {len(ids)} mutation IDs absent", flush=True)
    assert not failures, ("local origin boundary violations", failures)


def check(binary, directory):
    check_origin_contract(binary, directory)
    root = directory / "local-tls"
    root.mkdir(mode=0o700)
    cert, key = generate_certificate(root, "local")
    _, other_key = generate_certificate(root, "other")
    reader, writer, operator = (secrets.token_urlsafe(32) for _ in range(3))
    config = root / "auth.json"
    credentials(config, [entry(role, token, role) for role, token in (
        ("read", reader), ("write", writer), ("operator", operator))])
    database = root / "dataset"
    subprocess.run([binary, "dataset-create", database], check=True, stdout=subprocess.DEVNULL)
    initial = b'INSERT DATA { <urn:default> <urn:p> "default" . GRAPH <urn:allowed> { <urn:a> <urn:p> "allowed" } GRAPH <urn:other> { <urn:b> <urn:p> "other" } }'
    subprocess.run([binary, "dataset-update", database, "-"], input=initial,
                   check=True, stdout=subprocess.DEVNULL)
    check_invalid(binary, database, root, config, cert, key, other_key)
    tls = ("--tls-certificate", cert, "--tls-private-key", key, "--auth-config", config, "--dataset")
    verified = ssl.create_default_context(cafile=str(cert))
    assert verified.check_hostname and verified.verify_mode == ssl.CERT_REQUIRED
    with serve(binary, database, *tls, "--allow-update", "--workers", "1",
               "--queue-size", "0", "--request-header-timeout-ms", "1000") as port:
        assert request(port, verified, path="/v1/live")[0] == 200
        assert request(port, verified, query="ASK {}")[0] == 401
        assert request(port, verified, query="ASK {}", token=reader)[0] == 200
        assert request(port, verified, query="ASK {}", token=reader,
                       headers={"Origin": f"https://127.0.0.1:{port}"})[0] == 200
        assert request(port, verified, query="ASK {}", token=reader,
                       headers={"Origin": f"http://127.0.0.1:{port}"})[0] == 403
        assert request(port, verified, query="ASK {}", token=reader,
                       headers={"Host": "example.invalid"})[0] == 403
        head = (database / "HEAD").read_bytes()
        update = 'INSERT DATA { <urn:new> <urn:p> "tls" }'
        assert request(port, verified, query=update, update=True, token=reader)[0] == 403
        assert request(port, verified, path="/v1/metrics", token=reader)[0] == 403
        assert request(port, verified, path="/v1/metrics", token=operator)[0] == 200
        assert (database / "HEAD").read_bytes() == head
        assert request(port, verified, query=update, update=True, token=writer)[0] == 204
        status, body, _ = request(port, verified, query='ASK { <urn:new> <urn:p> "tls" }', token=reader)
        assert status == 200 and json.loads(body)["boolean"] is True
        untrusted = ssl.create_default_context()
        try:
            request(port, untrusted, path="/v1/live")
        except ssl.SSLCertVerificationError:
            pass
        else:
            raise AssertionError("untrusted server certificate accepted by verifying client")
        # Real TLS version negotiation, rather than relying on URL scheme.
        versions = [ssl.TLSVersion.TLSv1_2]
        if ssl.HAS_TLSv1_3:
            versions.append(ssl.TLSVersion.TLSv1_3)
        for version in versions:
            constrained = ssl.create_default_context(cafile=str(cert))
            constrained.minimum_version = constrained.maximum_version = version
            with socket.create_connection(("127.0.0.1", port), timeout=4) as raw:
                with constrained.wrap_socket(raw, server_hostname="127.0.0.1") as wrapped:
                    assert wrapped.version() == {ssl.TLSVersion.TLSv1_2: "TLSv1.2",
                                                  ssl.TLSVersion.TLSv1_3: "TLSv1.3"}[version]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            obsolete = ssl.create_default_context(cafile=str(cert))
            obsolete.minimum_version = obsolete.maximum_version = ssl.TLSVersion.TLSv1_1
        try:
            request(port, obsolete, path="/v1/live")
        except (ssl.SSLError, ConnectionResetError):
            pass
        else:
            raise AssertionError("obsolete TLS 1.1 accepted")
        # Plain HTTP is never handled or answered, even during admission pressure.
        raw_no_http(port, b"GET /v1/live HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        sockets = [socket.create_connection(("127.0.0.1", port), timeout=2) for _ in range(3)]
        try:
            raw_no_http(port)
        finally:
            for sock in sockets:
                sock.close()
        time.sleep(1.2)
        assert request(port, verified, path="/v1/live")[0] == 200
    print("TLS real launcher/read-write/operator/peer verification/overload: PASS")
    # Use the public server object to observe actual transport admission
    # and bounded shutdown while three peers leave handshakes unfinished.
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.server import Endpoint
    from triplebit_http.transport_tls import local_tls_context
    tls_context = local_tls_context(cert, key, authenticated=True)
    assert tls_context.minimum_version == ssl.TLSVersion.TLSv1_2
    service = Endpoint(binary, database, dataset=True, auth_policy=AuthPolicy.load(config),
                       tls_context=tls_context, workers=1, queue_size=0, request_header_timeout_ms=1500)
    thread = Thread(target=service.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    sockets = []
    try:
        sockets = [socket.create_connection(("127.0.0.1", service.server_port), timeout=2) for _ in range(3)]
        raw_no_http(service.server_port)
        assert service.metrics.rejected_connections == 1
    finally:
        service.shutdown()
        thread.join(timeout=5)
        closer = Thread(target=service.server_close)
        closer.start()
        closer.join(timeout=5)
        for sock in sockets:
            sock.close()
        assert not thread.is_alive() and not closer.is_alive()
    print("TLS bounded admission + idle handshake server shutdown: PASS")
    scope = root / "scoped.json"
    credentials(scope, [entry("read", reader, "bound", graph_iri="urn:allowed")], version=4)
    head = (database / "HEAD").read_bytes()
    with serve(binary, database, "--dataset", "--auth-config", scope,
               "--tls-certificate", cert, "--tls-private-key", key) as port:
        status, response, _ = request(port, verified, path="/v1/query-graph",
                                      query="SELECT ?value WHERE { ?s <urn:p> ?value }", token=reader)
        assert status == 200
        assert response == b'?value\n"allowed"\n'
        assert request(port, verified, query="ASK {}", token=reader)[0] == 403
        assert request(port, verified, path="/v1/query-graph", token=writer, query="ASK {}")[0] == 401
        assert request(port, verified, path="/v1/query-graph", token=reader,
                       query="SELECT ?s FROM <urn:other> WHERE { ?s ?p ?o }")[0] in (400, 403)
    assert (database / "HEAD").read_bytes() == head
    print("TLS v4 graph confinement and unchanged HEAD: PASS")
    check_staged_tls(binary, root, cert, key, verified)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    with tempfile.TemporaryDirectory() as directory:
        if sys.argv[2:] == ["--origin-contract-only"]:
            check_origin_contract(Path(sys.argv[1]).resolve(), Path(directory))
        else:
            assert not sys.argv[2:], "unexpected arguments"
            check(Path(sys.argv[1]).resolve(), Path(directory))
