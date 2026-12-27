"""Packaged Java verified bulk export over a real pinned managed dataset and trusted TLS."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import which
from urllib.parse import quote
from secrets import token_urlsafe
from hashlib import sha256
import os
import sys
import subprocess
import ssl
from http.client import HTTPConnection, HTTPSConnection

from bulk_tsv_export import call, version, service, headers, soon, quiet
from http_tls import generate_certificate, credentials, entry

ROOT = Path(__file__).resolve().parents[1]
GRAPH = "urn:report:%2F+&name#北京"
QUERY = b"SELECT ?s ?v ?missing WHERE { ?s <urn:p> ?v . OPTIONAL { ?s <urn:missing> ?missing } VALUES ?copy { 1 1 } } ORDER BY ?s ?v"
TYPE = b"<http://www.w3.org/2001/XMLSchema#integer>"
EXPECTED = {
    "default": b'?s\t?v\t?missing\n' + b'<urn:a>\t"default"\t\n' * 2,
    "named": b'?s\t?v\t?missing\n' + b'<urn:a>\t"01"^^' + TYPE + b'\t\n' +
             b'<urn:a>\t"01"^^' + TYPE + b'\t\n' + '<urn:b>\t"北京"@zh\t\n'.encode() * 2,
}


def check(binary, classpath):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.transport_tls import local_tls_context
    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-java-bulk-") as temp:
        root = Path(temp)
        classes, spool, db = root / "classes", root / "private", root / "dataset"
        classes.mkdir()
        spool.mkdir(mode=0o700)
        compiler = ["javac"] if which("javac") else ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
        subprocess.run([*compiler, "-cp", classpath, "-d", str(classes),
                        str(ROOT / "sdk/java/src/test/fixtures/InstalledBulkExport.java")], check=True, timeout=45)
        cp = os.pathsep.join((str(classes), classpath))
        call(binary, "dataset-create", db)
        call(binary, "dataset-update", db, "-", data=(
            'INSERT DATA { <urn:a> <urn:p> "default" . GRAPH <' + GRAPH +
            '> { <urn:a> <urn:p> "01"^^<http://www.w3.org/2001/XMLSchema#integer> . '
            '<urn:b> <urn:p> "北京"@zh . } GRAPH <urn:decoy> { <urn:a> <urn:p> "decoy" . } }').encode())
        pin = version(binary, db)
        baseline = (db / "HEAD").read_bytes()
        for mode, expected in EXPECTED.items():
            native = call(binary, "dataset-bulk-tsv-query", db, "-", "--graph",
                          "DEFAULT" if mode == "default" else "<" + GRAPH + ">",
                          "--expect-version", pin, "--graph-memory-mib", "4", "--timeout-ms", "15000", data=QUERY)
            assert native == expected, (mode, native)
            (root / (mode + ".tsv")).write_bytes(expected)
        tokens = {role: token_urlsafe(32) for role in ("read", "operator", "write")}
        config = root / "auth.json"
        credentials(config, [entry(role, token, "bulk-" + role) for role, token in tokens.items()], version=2)
        policy = AuthPolicy.load(config)
        use_tls = sys.platform.startswith("linux")
        cert, key = generate_certificate(root, "local") if use_tls else (None, None)
        context = ssl.create_default_context(cafile=str(cert)) if use_tls else None
        for tls in (False, True) if use_tls else (False,):
            tls_context = local_tls_context(cert, key, authenticated=True) if tls else None
            with AuthorizationAudit(root / f"auth-{tls}.jsonl", version=2) as audit, service(
                    binary, db, policy, dataset_bulk_export_mib=64, tls_context=tls_context,
                    auth_audit=audit) as (endpoint, url):
                def java(mode, role, expected_version=pin):
                    soon(lambda: quiet(endpoint))
                    subprocess.run(["java", "-Djava.io.tmpdir=" + str(spool),
                                    "-Djdk.httpclient.enableAllMethodRetry=true", "-cp", cp, "InstalledBulkExport",
                                    url, str(cert) if tls else "-", expected_version, mode,
                                    str(root / (mode + ".tsv"))],
                                   env={**os.environ, "TB_BULK_TOKEN": tokens[role]}, check=True, timeout=30)
                    assert not list(spool.iterdir())
                for mode, expected in EXPECTED.items():
                    soon(lambda: quiet(endpoint))
                    path = "/v1/export-query?" + ("default" if mode == "default" else "graph=" + quote(GRAPH, safe=""))
                    connection = (HTTPSConnection("127.0.0.1", endpoint.server_port, context=context, timeout=15)
                                  if tls else HTTPConnection("127.0.0.1", endpoint.server_port, timeout=15))
                    try:
                        connection.request("POST", path, QUERY, headers(tokens["read"], pin))
                        with connection.getresponse() as response:
                            assert response.status == 200
                            assert response.getheader("X-TripleBit-Dataset-Version") == pin
                            assert response.getheader("X-TripleBit-Result-SHA256") == sha256(expected).hexdigest()
                            assert response.read() == expected
                    finally:
                        connection.close()
                    java(mode, "read")
                java("named", "operator")
                java("forbidden", "write")
                java("stale_dataset", "read", "0-0")
            assert (db / "HEAD").read_bytes() == baseline
            assert version(binary, db) == pin
        print("Java verified bulk TSV: independent exact typed bytes, managed native/HTTP/SDK, graph selection, role and version refusals; verified local TLS where enabled: PASS")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
    check(sys.argv[1], sys.argv[2])
