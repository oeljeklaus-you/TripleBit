"""Read buffering stays bounded, rolls over, and never changes result bytes."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"python"))
from triplebit_http import Client
from http_service import serving
from static_verify import build,manifest


def request(url,query,media="text/tab-separated-values"):
    with urlopen(Request(url+"/v1/sparql",data=query.encode(),headers={
        "Content-Type":"application/sparql-query","Accept":media}),timeout=15) as rsp:
        body=rsp.read()
        assert int(rsp.headers["Content-Length"])==len(body)
        return rsp.headers.get_content_type(),body


def check(binary,root):
    before=manifest(root)
    original=tempfile.SpooledTemporaryFile
    observed=[]
    class Track(original):
        def __exit__(self,*args):
            observed.append((self._max_size,self._rolled))
            return super().__exit__(*args)
    def await_closed(n,rolled):
        deadline=time.monotonic()+3
        while len(observed)<n and time.monotonic()<deadline:time.sleep(.005)
        assert len(observed)>=n and observed[n-1]==(65536,rolled),observed
    with patch("triplebit_http.server.tempfile.SpooledTemporaryFile",Track):
        with serving(binary,root,True,dataset=True,dataset_disk_reads=True,
                     dataset_scope_default_reads=True,dataset_reuse_default_reads=True) as url:
            q="SELECT ?o { <https://example.test/s/000000123> <urn:p:large> ?o }"
            media,body=request(url,q)
            assert media=="text/tab-separated-values" and body.decode().splitlines()==["?o","<https://example.test/o/000000123>"]
            await_closed(1,False)
            media,body=request(url,q,"application/sparql-results+json")
            assert media=="application/sparql-results+json"
            assert json.loads(body)["results"]["bindings"]==[{"o":{"type":"uri","value":"https://example.test/o/000000123"}}]
            await_closed(2,False)
            media,body=request(url,"SELECT ?s ?o WHERE { ?s <urn:p:large> ?o } LIMIT 1024")
            lines=body.decode().splitlines()
            assert media=="text/tab-separated-values" and len(body)>65536 and len(lines)==1025 and lines[0]=="?s\t?o"
            for line in lines[1:]:
                s,o=line.split("\t"); assert s.replace("/s/","/o/")==o
            assert len(set(lines[1:]))==1024
            await_closed(3,True)
            try:request(url,q,"image/png")
            except HTTPError as err:
                with err: assert err.code==406 and json.load(err)["code"]=="not_acceptable"
            else:raise AssertionError("unsupported result type returned success")
            await_closed(4,False)
            # Reads remain staged on native failure; no partial bindings.
            try:request(url,"SELECT {")
            except HTTPError as err:
                with err: assert err.code==400 and json.load(err)["code"]=="invalid_sparql"
            else:raise AssertionError("invalid query returned success")
            # This syntactically malformed query is dispatched to the
            # native worker, so its read spool also closes on error.
            await_closed(5,False)
            assert manifest(root)==before
            count=len(observed)
            Client(url).update("INSERT DATA { <urn:spool:new> <urn:q> <urn:ok> }")
            assert len(observed)==count,"write unexpectedly used read result spool"
            assert Client(url).query("ASK { <urn:spool:new> <urn:q> <urn:ok> }") is True
            await_closed(count+1,False)
    print("Read spool small TSV/JSON stayed in memory, >64KiB exact TSV rolled over, errors remained private, write used original buffer")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tb-http-spool-") as tmp:
        root=Path(tmp)/"data"
        build(a.binary.resolve(),root,4096,"wide")
        check(a.binary.resolve(),root)
