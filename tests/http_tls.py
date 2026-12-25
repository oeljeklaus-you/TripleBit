"""Native-backed opt-in local TLS: transport, authorization and fail-closed startup."""
from contextlib import contextmanager
import hashlib
from http.client import HTTPSConnection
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


def check(binary, directory):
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


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
    with tempfile.TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(), Path(directory))
