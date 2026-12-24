"""Python bound recorded append SDK: strict replies and real lost-ack replay."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from threading import Thread

from triplebit_http import Client, RecordedGraphAppendOutcomeUnknown, RecordedGraphAppendRejected, WriteReceipt

KEY="a"*32
VERSION="1-2"
BODY='<urn:a> <urn:p> "Ω" .\n'
ROUTE="/v1/recorded-append-graph"

@contextmanager
def serve_http(handler):
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield f"http://127.0.0.1:{server.server_port}"
        finally:server.shutdown();thread.join(timeout=5)

def bad_responses():
    token=secrets.token_urlsafe(32)
    spec={};calls=[]
    class Reply(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_POST(self):
            body=self.rfile.read(int(self.headers["Content-Length"]))
            calls.append((self.path,body,self.headers.get("Authorization"),self.headers.get("X-TripleBit-Write-ID"),
                          self.headers.get("X-TripleBit-Write-Expect-Version")))
            if spec["drop"]:self.close_connection=True;return
            self.send_response(spec["status"])
            for k,v in spec["headers"]:self.send_header(k,v)
            self.end_headers()
            try:self.wfile.write(spec["body"])
            except (BrokenPipeError,ConnectionResetError):pass
        def do_GET(self):calls.append(("unexpected GET",self.path));self.send_error(500)
    success={"status":"committed","request_id":KEY,"previous_version":VERSION,"committed_version":"1-3","inserted":1,"deleted":0}
    with serve_http(Reply) as url:
        client=Client(url,token=token,timeout=3)
        def case(status,obj,*,expected=None,cause=None,rejected=None,headers=None,drop=False):
            raw=obj if isinstance(obj,bytes) else json.dumps(obj).encode()
            if headers is None:headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),("Content-Length",str(len(raw)))]
            spec.update(status=status,body=raw,headers=headers,drop=drop);before=len(calls)
            try:
                result=client.append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=VERSION)
                assert expected==result and cause is None and rejected is None
            except RecordedGraphAppendOutcomeUnknown as error:
                assert error.cause_code==cause and error.write_outcome=="unknown",(cause,error.cause_code)
                assert error.request_id==KEY and error.expected_version==VERSION
                assert token not in str(error) and BODY not in str(error)
            except RecordedGraphAppendRejected as error:
                assert (error.status,error.code,error.write_outcome)==(status,rejected,"not_committed")
                assert error.request_id==KEY and error.expected_version==VERSION
                assert token not in str(error) and BODY not in str(error)
            assert calls[before:]==[(ROUTE,BODY.encode(),"Bearer "+token,KEY,VERSION)]
        case(200,success,expected=WriteReceipt(KEY,VERSION,"1-3",1,0))
        for invalid in ({**success,"request_id":"b"*32},{**success,"previous_version":"1-1"},
                        {**success,"committed_version":VERSION},{**success,"inserted":True},
                        {**success,"inserted":65537},{**success,"deleted":1},{**success,"extra":0},
                        b'{"status":"committed","status":"committed"}',b'[]'):
            case(200,invalid,cause="response_format")
        case(302,b"",headers=[("X-TripleBit-API-Version","1"),("Location",url+"/wrong"),("Content-Length","0")],cause="redirect_refused")
        case(200,success,headers=[("X-TripleBit-API-Version","2"),("Content-Type","application/json"),("Content-Length","0")],cause="version_mismatch")
        raw=json.dumps(success).encode()
        common=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),("Content-Length",str(len(raw)))]
        for extra in (("Content-Encoding","gzip"),("Location",url+"/wrong"),
                      ("Content-Length",str(len(raw))),("Content-Type","application/json")):
            case(200,raw,headers=common+[extra],cause="response_format")
        case(200,raw,headers=[("X-TripleBit-API-Version","1"),("Content-Type","application/json"),
                              ("Content-Length","8193")],cause="response_format")

        for code,status in (("stale_write_catalog",409),("invalid_ground_batch",400),("write_request_conflict",409),
                            ("storage_reserve",507),("receipt_capacity",507),("graph_unavailable",404)):
            case(status,{"code":code,"message":token,"write_outcome":"not_committed"},rejected=code)
            case(status,{"code":code,"message":token},cause="server_error" if status>=500 else "unconfirmed_rejection")
        case(401,{"code":"unauthenticated","message":token},rejected="unauthenticated")
        case(503,{"code":"recorded_append_outcome_unknown","message":token,"write_outcome":"unknown"},
             cause="recorded_append_outcome_unknown")
        case(200,b"",drop=True,cause="transport_error")
        before=len(calls)
        for rdf in ("",b"\xff","\ud800",b"#"*65537,"轴"*22000,None):
            try:client.append_bound_graph_recorded_at(rdf,request_id=KEY,expected_version=VERSION)
            except (TypeError,ValueError):pass
            else:raise AssertionError("invalid data accepted")
        for kid,version in (("invalid",VERSION),(KEY,"invalid")):
            try:client.append_bound_graph_recorded_at(BODY,request_id=kid,expected_version=version)
            except ValueError:pass
            else:raise AssertionError("invalid fence accepted")
        try:Client(url).append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=VERSION)
        except ValueError:pass
        else:raise AssertionError("anonymous append accepted")
        client.endpoint=url+"/changed/v1/sparql"
        try:client.append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=VERSION)
        except ValueError:pass
        else:raise AssertionError("mutated endpoint accepted")
        assert len(calls)==before
    print("Recorded append SDK strictly validates receipts, typed refusals and scope without redirect or retry")

def real_replay(binary,root):
    from triplebit_http.auth import AuthPolicy
    from triplebit_http.auth_audit import AuthorizationAudit
    from triplebit_http.server import Endpoint
    root=root/"recorded-append-sdk-fixture"
    root.mkdir(mode=0o700)
    db=root/"db"
    def cli(*args,data=None):return subprocess.check_output([binary,*args],input=data,timeout=25)
    cli("dataset-create",db);cli("dataset-update",db,"-",data=b"CREATE GRAPH <urn:a>; CREATE GRAPH <urn:b>")
    def version():return json.loads(cli("dataset-list",db,"--json"))["version"]
    tokens={key:secrets.token_urlsafe(32) for key in ("a","b")}
    cfg=root/"auth.json";cfg.touch(mode=0o600)
    cfg.write_text(json.dumps({"version":5,"tokens":[{"role":"write","principal_id":key,"graph_iri":"urn:"+key,
        "sha256":hashlib.sha256(value.encode()).hexdigest()} for key,value in tokens.items()]}))
    initial=version();lost_key="b"*32
    with AuthorizationAudit(root/"audit.jsonl",version=2) as audit, Endpoint(
            binary,db,dataset=True,updates=True,auth_policy=AuthPolicy.load(cfg),auth_audit=audit,
            memory_mib=1,dataset_recorded_append_address_space_mib=128) as service:
        thread=Thread(target=service.serve_forever,kwargs={"poll_interval":0.02});thread.start()
        origin=f"http://127.0.0.1:{service.server_port}"
        a=Client(origin,token=tokens["a"]);b=Client(origin,token=tokens["b"])
        try:
            r=a.append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=initial)
            assert r.inserted==1 and r.committed_version==version()
            assert a.append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=initial)==r
            try:b.append_bound_graph_recorded_at(BODY,request_id=KEY,expected_version=initial)
            except RecordedGraphAppendRejected as err:assert err.code=="stale_write_catalog"
            else:raise AssertionError("cross-scope replay accepted")
            before=version();lost_body=b'<urn:x> <urn:p> "lost" .\n';seen=[]
            class LoseReply(BaseHTTPRequestHandler):
                def log_message(self,*_):pass
                def do_POST(self):
                    data=self.rfile.read(int(self.headers["Content-Length"]))
                    seen.append((self.path,data))
                    conn=HTTPConnection("127.0.0.1",service.server_port,timeout=10)
                    try:
                        conn.request("POST",self.path,body=data,headers={k:self.headers[k] for k in (
                            "Authorization","Content-Type","X-TripleBit-Write-ID","X-TripleBit-Write-Expect-Version")})
                        response=conn.getresponse()
                        assert response.status==200 and json.loads(response.read())["inserted"]==1
                    finally:conn.close()
                    self.close_connection=True
            with serve_http(LoseReply) as proxy:
                try:Client(proxy,token=tokens["a"]).append_bound_graph_recorded_at(lost_body,request_id=lost_key,expected_version=before)
                except RecordedGraphAppendOutcomeUnknown as error:assert error.request_id==lost_key and error.expected_version==before
                else:raise AssertionError("lost reply became success")
            assert seen==[(ROUTE,lost_body)]
            head=(db/"HEAD").read_bytes()
            rr=a.append_bound_graph_recorded_at(lost_body,request_id=lost_key,expected_version=before)
            assert rr.inserted==1 and rr.committed_version==version() and (db/"HEAD").read_bytes()==head
            assert set(cli("dataset-export",db,"nquads").splitlines())=={
                '<urn:a> <urn:p> "Ω" <urn:a> .'.encode(),b'<urn:x> <urn:p> "lost" <urn:a> .'}
        finally:service.shutdown();thread.join()
    print("Recorded append SDK preserves exact graph/result after lost acknowledgement and replay")

if __name__=="__main__":
    bad_responses()
    if sys.platform.startswith("linux"):
        with tempfile.TemporaryDirectory() as tmp:real_replay(Path(sys.argv[1]).resolve(),Path(tmp))
