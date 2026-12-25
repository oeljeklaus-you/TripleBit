"""Node credential-only graph export: strict wire and actual managed v3 graph isolation."""
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from contextlib import contextmanager

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_bound_export(binary):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import GRAPH_EXPORT_MAX_BYTES

    with tempfile.TemporaryDirectory(prefix="triplebit-node-bound-export-") as scratch, local_trap() as (trap, visits):
        work = Path(scratch)
        db = work / "dataset"
        graphs = {k: "urn:export-fixture:" + k for k in ("alpha", "beta", "empty", "missing", "large")}
        tokens = {k: secrets.token_urlsafe(32) for k in (*graphs, "invalid")}
        env = dict(os.environ, NODE_USE_ENV_PROXY="1", HTTP_PROXY=trap, HTTPS_PROXY=trap,
                   http_proxy=trap, https_proxy=trap, ALL_PROXY=trap, all_proxy=trap, NO_PROXY="", no_proxy="",
                   **{"TB_SYNTHETIC_EXPORT_" + k.upper(): v for k, v in tokens.items()})

        def node(*args):
            return subprocess.check_output(["node", ROOT / "tests/javascript_bound_export.mjs", *map(str, args)],
                                           env=env, timeout=60).decode("utf-8").strip()

        print(node("fake", 0, urlsplit(trap).port))

        def cli(*args, data=None):
            return subprocess.check_output([binary, *args], input=data, timeout=25)

        cli("dataset-create", db)
        cli("dataset-update", db, "-", data=f'''CREATE GRAPH <{graphs["empty"]}>;
          INSERT DATA {{ <urn:d> <urn:p> "default-denied" .
            GRAPH <{graphs["alpha"]}> {{ <urn:a> <urn:p> "alpha-allowed Ω" }}
            GRAPH <{graphs["beta"]}> {{ <urn:b> <urn:p> "beta-denied 轴" }} }}'''.encode())
        # Actual native graph >1 MiB must reject instead of returning a partial document.
        large = f'INSERT DATA {{ GRAPH <{graphs["large"]}> {{\n' + "".join(
            f'<urn:r:{i}> <urn:p> "{i}-{"x"*220}" .\n' for i in range(GRAPH_EXPORT_MAX_BYTES // 200 + 8)
        ) + "} }"
        cli("dataset-update", db, "-", data=large.encode())
        cfg = work / "auth.json"
        cfg.touch(mode=0o600)
        cfg.write_text(json.dumps({"version": 3, "tokens": [
            {"role": "read", "principal_id": "node-export-" + k, "graph_iri": uri,
             "sha256": sha256(tokens[k].encode()).hexdigest()} for k, uri in graphs.items()]}))
        journal = work / "audit.jsonl"
        head = (db / "HEAD").read_bytes()
        with AuthorizationAudit(journal, version=2) as audit, serving(
                binary, db, False, dataset=True, auth_policy=AuthPolicy.load(cfg), auth_audit=audit) as url:
            actual = json.loads(node("live", urlsplit(url).port, urlsplit(trap).port))
        for key in ("alpha", "beta"):
            exact = cli("dataset-export", db, "turtle", "--graph", graphs[key]).decode("utf-8")
            assert actual[key] == exact
        assert (db / "HEAD").read_bytes() == head
        log = journal.read_text()
        assert all(x not in log for x in (*tokens.values(), *graphs.values(), "alpha-allowed", "beta-denied"))
        if sys.platform.startswith("linux"):
            from http_tls import generate_certificate
            from sdk_https import synthetic_peer, wrong_hostname_certificate
            from triplebit_http.auth import Credential
            from triplebit_http.transport_tls import local_tls_context

            cert,key=generate_certificate(work,"v3-tls")
            wrong_cert,wrong_key=wrong_hostname_certificate(work)
            tls_env={**env,"NODE_TLS_REJECT_UNAUTHORIZED":"0"}
            tls_env.pop("NODE_EXTRA_CA_CERTS",None)
            def secure_node(mode,port=0,trust=cert):
                return subprocess.check_output(["node",ROOT/"tests/javascript_bound_export.mjs",mode,str(port),
                    str(urlsplit(trap).port),str(trust),str(key)],env=tls_env,timeout=60).decode().strip()

            @contextmanager
            def tls_service(policy,updates=False,**extra):
                with serving(binary,db,updates,dataset=True,auth_policy=policy,
                        tls_context=local_tls_context(cert,key,authenticated=True),**extra) as url:
                    yield urlsplit(url).port

            def digest():
                return {str(p.relative_to(db)):sha256(p.read_bytes()).hexdigest() for p in db.rglob("*") if p.is_file()}
            before=digest()
            print(secure_node("fake"))
            with synthetic_peer(wrong_cert,wrong_key) as (port,wrong_visits):
                secure_node("wrong",port,wrong_cert)
                assert not wrong_visits
            with synthetic_peer(cert,key) as (port,untrusted_visits):
                secure_node("untrusted",port,"-")
                assert not untrusted_visits
            tls_log=work/"audit-tls.jsonl"
            with AuthorizationAudit(tls_log,version=2) as audit,tls_service(AuthPolicy.load(cfg),auth_audit=audit) as port:
                assert json.loads(secure_node("live",port))==actual
            for profile,role in ((2,"read"),(4,"read"),(5,"write")):
                scoped=AuthPolicy(profile,((sha256(tokens["alpha"].encode()).digest(),
                    Credential(role,"tls-role",None if profile==2 else graphs["alpha"])),))
                with AuthorizationAudit(work/f"role-{profile}.jsonl",version=2) as audit,tls_service(
                        scoped,profile==5,auth_audit=audit) as port:
                    secure_node("broad-deny" if profile==2 else "role-deny",port)
            assert digest()==before
            assert all(x not in tls_log.read_text() for x in (*tokens.values(),*graphs.values(),"alpha-allowed","beta-denied"))
            print("Node verified v3 HTTPS: exact native/HTTP Turtle, 1 MiB bound and scope, wrong CA/SAN zero visits, no proxy/redirect or mutation")
        assert not visits, visits
        print("Node graph exporter: exact Turtle documents, empty/missing/oversized graph, graph isolation and no proxy/audit leak")


if __name__ == "__main__":
    check_bound_export(Path(sys.argv[1]).resolve())
