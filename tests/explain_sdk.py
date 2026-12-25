"""Python / Node local EXPLAIN: strict read-document transport and native estimated plan."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Event, Thread
from urllib.parse import urlsplit
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
# Standalone source invocation selects this checkout just like http_service.
# When imported by javascript_sdk.py, preserve its selected python_root so
# installed-package and source-package fixture runs test their intended SDK.
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "python"))

from triplebit_http import Client, ServiceError
from http_service import serving
from javascript_graph_creation import local_trap

SOURCE = "SELECT ?o WHERE { <urn:a> <urn:label> ?o }"
PLAN = "query_executed=false\nstrategy=Ω\n"


@contextmanager
def fake_service(handler):
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join(timeout=5)


def expect(call, code, status=None, secrets_to_hide=()):
    try:
        call()
    except ServiceError as error:
        assert code is None or error.code==code, (code,error.code)
        assert status is None or error.status==status, (status,error.status)
        assert all(secret not in str(error) for secret in secrets_to_hide)
    else:
        raise AssertionError("expected a query plan service error")


def bad_python_responses(token, trap):
    spec={}; seen=[]
    class Reply(BaseHTTPRequestHandler):
        def log_message(self,*_):
            pass

        def do_GET(self):
            seen.append(("unexpected GET",self.path))
            self.send_error(500)

        def do_POST(self):
            body=self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, body, self.headers.get("Authorization"),
                         self.headers["Accept"], self.headers["Content-Type"]))
            if spec.get("drop"):
                self.close_connection=True
                return
            if spec.get("slow"):
                Event().wait(0.6)
                self.close_connection=True
                return
            self.send_response(spec["status"])
            for k,v in spec["headers"]:
                self.send_header(k,v)
            self.end_headers()
            try:
                self.wfile.write(spec["body"])
            except (BrokenPipeError,ConnectionResetError):
                pass

    with fake_service(Reply) as url:
        anon=Client(url,timeout=3)
        auth=Client(url,token=token,timeout=3)
        def case(body,*,result=None,code=None,status=200,headers=None,auth_client=False,drop=False,
                 transport_failure=False,slow=False):
            raw=body if isinstance(body,bytes) else body.encode() if isinstance(body,str) else json.dumps(body).encode()
            if headers is None:
                headers=[("X-TripleBit-API-Version","1"),("Content-Type","text/plain" if status==200 else "application/json"),
                         ("Content-Length",str(len(raw)))]
            spec.update(status=status,body=raw,headers=headers,drop=drop,slow=slow)
            before=len(seen); client=Client(url,timeout=0.2) if slow else auth if auth_client else anon
            if code is not None or transport_failure:
                expect(lambda:client.explain(SOURCE),code,None if transport_failure else status,(token,SOURCE))
            else:
                assert client.explain(SOURCE)==result
            assert seen[before:]==[("/v1/explain",SOURCE.encode(),"Bearer "+token if auth_client else None,
                                    "text/plain","application/sparql-query; charset=utf-8")]

        case(PLAN,result=PLAN)
        case(PLAN,result=PLAN,auth_client=True)
        case("x"*1048576,result="x"*1048576)
        case("\ufeff"+PLAN,result="\ufeff"+PLAN)
        case("",code="response_format")
        case(b"\xff",code="response_format")
        good=[("X-TripleBit-API-Version","1"),("Content-Type","text/plain"),("Content-Length",str(len(PLAN.encode())))]
        for extra in (("Content-Encoding","gzip"),("Location","urn:other"),("Content-Type","text/plain"),
                      ("Content-Length",str(len(PLAN.encode())))):
            case(PLAN,code="response_format",headers=good+[extra])
        case(PLAN,code="version_mismatch",headers=good+[("X-TripleBit-API-Version","1")])
        case(PLAN,code="version_mismatch",headers=good[1:])
        case(PLAN,code="response_format",headers=good[:2])
        case(PLAN,code="response_format",headers=[good[0],("Content-Type","text/turtle"),good[2]])
        case(PLAN,code="response_too_large",headers=[*good[:2],("Content-Length","1048577")])
        case(PLAN,code="response_format",headers=[*good[:2],("Content-Length","100")])
        case("",code="http_status",status=307,auth_client=True,headers=[("X-TripleBit-API-Version","1"),
             ("Content-Length","0"),("Location",trap+"/trap")])
        case("",code="http_status",status=204)
        case("",transport_failure=True,drop=True)
        case("",code="timeout",transport_failure=True,slow=True)
        for status,code in ((400,"invalid_sparql"),(400,"encoding"),(401,"unauthenticated"),(403,"forbidden"),
                            (404,"not_found"),(411,"length_required"),(413,"request_too_large"),(413,"result_too_large"),
                            (415,"content_type"),(422,"memory_budget"),(500,"engine_error"),(503,"busy"),
                            (503,"audit_unavailable"),(504,"timeout")):
            case({"code":code,"message":token+SOURCE},code=code,status=status,auth_client=True)
        case({"code":"unrecognized","message":token},code="http_status",status=503)
        case(b'{"code":"invalid_sparql","co\\u0064e":"encoding","message":"x"}',code="response_format",status=400)
        case({"code":"invalid_sparql","message":token,"extra":1},code="response_format",status=400)
        case({"code":"invalid_sparql","message":token,"write_outcome":"unknown"},code="response_format",status=400)
        case("x"*8193,code="response_too_large",status=400)
        before=len(seen)
        for client in (anon,auth):
            for invalid in ("",b"",None,"\ud800","轴"*350000):
                try:
                    client.explain(invalid)
                except (ValueError,TypeError):
                    pass
                else:
                    raise AssertionError("invalid query accepted")
        auth.endpoint=trap+"/v1/sparql"
        try:
            auth.explain(SOURCE)
        except ValueError:
            pass
        else:
            raise AssertionError("changed authenticated endpoint accepted")
        assert len(seen)==before
    print("Python query plan strict framing, sanitized failures and fixed single POST passed")


def check_explain_sdk(binary, *, node=False):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit

    with tempfile.TemporaryDirectory(prefix="triplebit-sdk-explain-") as scratch, local_trap() as (trap,visits):
        tokens={k:secrets.token_urlsafe(32) for k in ("operator","read")}
        proxies=dict(HTTP_PROXY=trap,HTTPS_PROXY=trap,http_proxy=trap,https_proxy=trap,
                     ALL_PROXY=trap,all_proxy=trap,NO_PROXY="",no_proxy="")
        env=dict(os.environ,**proxies,NODE_USE_ENV_PROXY="1",TB_SYNTHETIC_EXPLAIN_TOKEN=tokens["operator"])

        def run_node(*args):
            return subprocess.check_output(["node",ROOT/"tests/javascript_explain.mjs",*map(str,args)],
                                           env=env,timeout=60).decode("utf-8").strip()

        with patch.dict(os.environ,proxies):
            bad_python_responses(tokens["operator"],trap)
        if node:
            print(run_node("fake",0,urlsplit(trap).port))
        work=Path(scratch); db=work/"data"
        def cli(*args,data=None):
            return subprocess.check_output([binary,*args],input=data,timeout=25)
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=b'INSERT DATA { <urn:a> <urn:label> "never-return-query-value" . }')
        expected=cli("dataset-explain",db,"-","--graph-memory-mib","1",data=SOURCE.encode()).decode()
        assert "query_executed=false" in expected and "strategy=" in expected and "<urn:label>" in expected
        assert "never-return-query-value" not in expected
        head=(db/"HEAD").read_bytes()
        cfg=work/"auth.json";cfg.touch(mode=0o600)
        cfg.write_text(json.dumps({"version":2,"tokens":[{"role":k,"principal_id":"plan-"+k,
            "sha256":sha256(v.encode()).hexdigest()} for k,v in tokens.items()]}))
        journal=work/"audit.jsonl"
        with AuthorizationAudit(journal,version=2) as audit, serving(binary,db,False,dataset=True) as anon, serving(
                binary,db,False,dataset=True,auth_policy=AuthPolicy.load(cfg),auth_audit=audit) as secured:
            with patch.dict(os.environ,proxies):
                assert Client(anon).explain(SOURCE)==expected
                assert Client(secured,token=tokens["read"]).explain(SOURCE)==expected
                assert Client(secured,token=tokens["operator"]).explain(SOURCE)==expected
                expect(lambda:Client(secured).explain(SOURCE),"unauthenticated",401)
                expect(lambda:Client(anon).explain("INSERT DATA { <urn:x> <urn:p> <urn:y> }"),"invalid_sparql",400)
                expect(lambda:Client(secured,token=tokens["operator"]).explain("SELECT nonsense"),"invalid_sparql",400)
            if node:
                actual=json.loads(run_node("live",urlsplit(anon).port,urlsplit(secured).port))
                assert actual["plan"]==expected
        # A credential with only the v3 physical graph export permission
        # must not gain an EXPLAIN capability via Python's general client.
        scoped=work/"scoped-auth.json";scoped.touch(mode=0o600)
        scoped.write_text(json.dumps({"version":3,"tokens":[{"role":"read","principal_id":"scoped-plan",
            "graph_iri":"urn:restricted","sha256":sha256(tokens["read"].encode()).hexdigest()}]}))
        with serving(binary,db,False,dataset=True,auth_policy=AuthPolicy.load(scoped)) as scoped_url:
            with patch.dict(os.environ,proxies):
                expect(lambda:Client(scoped_url,token=tokens["read"]).explain(SOURCE),"forbidden",403)
        assert (db/"HEAD").read_bytes()==head
        assert cli("dataset-export",db,"nquads").splitlines()==[b'<urn:a> <urn:label> "never-return-query-value" .']
        assert all(value not in journal.read_text() for value in (*tokens.values(),SOURCE,"never-return-query-value"))
        assert not visits,visits
        print(("Python / Node" if node else "Python")+" estimated plan: exact native output, no query execution or publication, authenticated scope and no proxy/audit leaks")


if __name__=="__main__":
    check_explain_sdk(Path(sys.argv[1]).resolve(), node="--node" in sys.argv[2:])
