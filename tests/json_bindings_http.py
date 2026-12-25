"""Focused actual native HTTP formats/cancellation and encoded-only overflow.

The overflow fixture injects only synthetic native TSV into the real
Handler to isolate the JSON cap; accepted/cancelled query tests use the
actual native binary and endpoint. No production data.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http_service import client_cancellation, result_formats, serving
from triplebit_http.server import Endpoint

MEDIA="application/sparql-results+json"
CAP=16*1024*1024
PREFIX=b'{"head":{"vars":["x"]},"results":{"bindings":['
ROW=b'{"x":{"type":"literal","value":"x"}}'
SUFFIX=b"]}}"


def overflow(binary, root):
    # Raw TSV comfortably under the cap, JSON exceeds the cap by a row.
    # This is an injected native-result fixture; Handler and encoder are real.
    n=(CAP-len(PREFIX)-len(SUFFIX)+1)//(len(ROW)+1)+1
    assert n*4+3 < CAP < len(PREFIX)+n*len(ROW)+n-1+len(SUFFIX)

    class SyntheticEndpoint(Endpoint):
        def execute(self, update, body, output, *args, **kwargs):
            assert not update
            output.write(b"?x\n")
            count = n if b"large" in body else 1
            for _ in range(count//4096):
                output.write(b'"x"\n'*4096)
            output.write(b'"x"\n'*(count%4096))
            return "text/tab-separated-values"

    with serving(binary,root,False,endpoint=SyntheticEndpoint) as url:
        def get(body):
            req=Request(url+"/v1/sparql",data=body,headers={
                "Content-Type":"application/sparql-query","Accept":MEDIA})
            return urlopen(req,timeout=30)
        try:
            get(b"SELECT ?x { ?s <urn:large> ?x }")
        except HTTPError as error:
            with error:
                assert error.code==413
                payload=error.read()
                assert json.loads(payload)["code"]=="result_too_large"
                assert b'"bindings"' not in payload
        else:
            raise AssertionError("encoded oversized result accepted")
        with get(b"SELECT ?x { ?s <urn:small> ?x }") as resp:
            assert resp.status==200 and resp.read()==PREFIX+ROW+SUFFIX
    print("real Handler encoded-only limit returns complete 413, next request intact")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    a=p.parse_args()
    binary=a.binary.resolve()
    with TemporaryDirectory(prefix="tb-json-formats-") as tmp:
        root=Path(tmp)
        result_formats(binary,root)
        client_cancellation(binary,root)
        overflow(binary,root)


if __name__=="__main__": main()
