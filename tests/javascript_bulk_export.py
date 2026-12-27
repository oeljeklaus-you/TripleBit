"""Node 24 bounded version-pinned bulk TSV, real managed HTTP/TLS and strict wire."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import quote
from secrets import token_urlsafe
import json
import os
import ssl
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))
# The normal SDK runner selects its service package (possibly installed,
# not source). Import that package first and preserve the selected path
# around the older fixture helper's source-path setup.
import triplebit_http
selected_path = list(sys.path)
try:
    from bulk_tsv_export import (build_fixture, call, version, service, headers,
                                 soon, quiet, ordinary_read, file_digest, ROWS, LITERAL, IRI)
finally:
    sys.path[:] = selected_path
from http_tls import credentials, entry, generate_certificate
from sdk_https import synthetic_peer, wrong_hostname_certificate
GRAPH = "urn:report:%2F+&name#北京"
QUERY = b"SELECT ?s ?v ?missing WHERE { ?s <urn:p> ?v . OPTIONAL { ?s <urn:missing> ?missing } VALUES ?copy { 1 1 } } ORDER BY ?s ?v"
LARGE_QUERY = b"SELECT ?value { ?subject <urn:p1> ?mid . ?mid <urn:p2> ?hub . ?hub <urn:payload> ?value }"
TYPE = b"<http://www.w3.org/2001/XMLSchema#integer>"
EXPECTED = {
    "default": b'?s\t?v\t?missing\n' + b'<urn:a>\t"default"\t\n' * 2,
    "named": b'?s\t?v\t?missing\n' + (b'<urn:a>\t"01"^^' + TYPE + b'\t\n') * 2
             + '<urn:b>\t"北京"@zh\t\n'.encode() * 2,
}


def check(binary):
    from triplebit_http.auth import AuthPolicy, Credential
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.transport_tls import local_tls_context

    binary = Path(binary).resolve()
    with TemporaryDirectory(prefix="tb-node-bulk-") as temp:
        root = Path(temp)
        spool = root / "private"
        spool.mkdir(mode=0o700)
        tokens = {role: token_urlsafe(32) for role in ("read", "operator", "write")}
        tls_available = sys.platform.startswith("linux")
        cert, key = generate_certificate(root, "bulk") if tls_available else (None, None)
        wrong_cert, wrong_key = wrong_hostname_certificate(root) if tls_available else (None, None)
        context = ssl.create_default_context(cafile=str(cert)) if tls_available else None
        config = root / "auth.json"
        credentials(config, [entry(role, value, "node-bulk-" + role) for role, value in tokens.items()], version=2)
        policy = AuthPolicy.load(config)

        with synthetic_peer() as (trap_port, trap_visits):
            env = {**os.environ, "TMPDIR": str(spool), "NODE_USE_ENV_PROXY": "1",
                   "NO_PROXY": "", "no_proxy": "", "NODE_TLS_REJECT_UNAUTHORIZED": "0"}
            env.pop("NODE_EXTRA_CA_CERTS", None)
            proxy = f"http://127.0.0.1:{trap_port}"
            env.update({k: proxy for k in ("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","http_proxy","https_proxy","all_proxy")})

            def node(mode, port=0, ca="-", tls_key="-", pin="123-456", role="read"):
                subprocess.run(["node", ROOT / "tests/javascript_bulk_export.mjs", mode, str(port),
                                str(ca), str(tls_key), pin, str(root), str(trap_port)],
                               env={**env,"TB_BULK_TOKEN":tokens[role]}, check=True, timeout=75)
                assert not list(spool.iterdir())

            node("wire")
            if tls_available:
                node("wire-tls", ca=cert, tls_key=key)
                with synthetic_peer(wrong_cert,wrong_key) as (port, visits):
                    node("wrong", port, ca=wrong_cert)
                    assert not visits
                with synthetic_peer(cert,key) as (port, visits):
                    node("untrusted", port)
                    assert not visits

            db = root / "small"
            call(binary,"dataset-create",db)
            call(binary,"dataset-update",db,"-",data=(
                'INSERT DATA { <urn:a> <urn:p> "default" . GRAPH <'+GRAPH+
                '> { <urn:a> <urn:p> "01"^^<http://www.w3.org/2001/XMLSchema#integer> . '
                '<urn:b> <urn:p> "北京"@zh . } GRAPH <urn:decoy> { <urn:a> <urn:p> "decoy" . } }').encode())
            pin=version(binary,db)
            head=(db/"HEAD").read_bytes()
            for mode,expected in EXPECTED.items():
                native=call(binary,"dataset-bulk-tsv-query",db,"-","--graph",
                            "DEFAULT" if mode=="default" else "<"+GRAPH+">","--expect-version",pin,
                            "--graph-memory-mib","4","--timeout-ms","15000",data=QUERY)
                assert native==expected,(mode,native)
                (root/(mode+".tsv")).write_bytes(expected)
            for tls in (False,True) if tls_available else (False,):
                tls_context=local_tls_context(cert,key,authenticated=True) if tls else None
                with AuthorizationAudit(root/f"small-{tls}.jsonl",version=2) as audit,service(
                        binary,db,policy,dataset_bulk_export_mib=64,tls_context=tls_context,auth_audit=audit) as (endpoint,_):
                    for mode,expected in EXPECTED.items():
                        soon(lambda:quiet(endpoint))
                        path="/v1/export-query?"+("default" if mode=="default" else "graph="+quote(GRAPH,safe=""))
                        conn=(HTTPSConnection("127.0.0.1",endpoint.server_port,context=context,timeout=15)
                              if tls else HTTPConnection("127.0.0.1",endpoint.server_port,timeout=15))
                        try:
                            conn.request("POST",path,QUERY,headers(tokens["read"],pin))
                            with conn.getresponse() as response:
                                assert response.status==200
                                assert response.getheader("X-TripleBit-Dataset-Version")==pin
                                assert response.getheader("X-TripleBit-Result-SHA256")==sha256(expected).hexdigest()
                                assert response.read()==expected
                        finally:
                            conn.close()
                    for role in ("read","operator"):
                        soon(lambda:quiet(endpoint))
                        node("live" if tls else "plain",endpoint.server_port,ca=cert if tls else "-",pin=pin,role=role)
                    soon(lambda:quiet(endpoint))
                    node("forbidden",endpoint.server_port,ca=cert if tls else "-",pin=pin,role="write")
                    soon(lambda:quiet(endpoint))
                    node("stale_dataset",endpoint.server_port,ca=cert if tls else "-",pin="0-0")
                assert (db/"HEAD").read_bytes()==head and version(binary,db)==pin
                assert all(token not in (root/f"small-{tls}.jsonl").read_text() for token in tokens.values())

            # Same independent known fixture as the native and Java bulk gate.
            large=build_fixture(binary,root)
            large_pin=version(binary,large); large_head=(large/"HEAD").read_bytes()
            expected_rows=ROWS*2; row=LITERAL+b"\n"; size=len(b"?value\n")+len(row)*expected_rows
            digest=sha256(b"?value\n")
            for _ in range(expected_rows): digest.update(row)
            expected=digest.hexdigest()
            assert (expected_rows,size,expected)==(48000,37008007,"c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed")
            native=root/"large-native.tsv"
            with native.open("wb") as output:
                call(binary,"dataset-bulk-tsv-query",large,"-","--graph","<"+IRI+">",
                     "--expect-version",large_pin,"--graph-memory-mib","4","--timeout-ms","30000",
                     data=LARGE_QUERY,output=output)
            assert native.stat().st_size==size and file_digest(native)==expected
            # Ordinary read cap remains independent of the bulk profile.
            plain_policy=AuthPolicy(1,((sha256(tokens["read"].encode()).digest(),Credential("read")),))
            with service(binary,large,plain_policy,dataset_bulk_export_mib=64) as (endpoint,url):
                try:
                    with ordinary_read(url,tokens["read"],LARGE_QUERY,selected_report=True):
                        raise AssertionError("ordinary query exceeded its cap")
                except HTTPError as refused:
                    with refused:
                        assert refused.code==413 and json.load(refused)["code"]=="result_too_large"
                soon(lambda:quiet(endpoint))
                node("large",endpoint.server_port,pin=large_pin)
                soon(lambda:quiet(endpoint))
            assert (large/"HEAD").read_bytes()==large_head and version(binary,large)==large_pin
            assert not trap_visits
    print("Node bulk TSV: exact native/HTTP/SDK bytes and graph scope, trusted TLS/no proxy or retry, 48000 rows 37008007 bytes, ordinary413, private cleanup PASS")


if __name__=="__main__":
    check(sys.argv[1])
