"""Actual Node CONSTRUCT/DESCRIBE graph results, scope, exact transport and cancellation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

from http_service import serving
from javascript_graph_creation import local_trap

ROOT = Path(__file__).resolve().parents[1]


def check_graph_query(binary):
    from triplebit_http import Client

    with tempfile.TemporaryDirectory(prefix="triplebit-node-graph-query-") as scratch, local_trap() as (trap,visits):
        work=Path(scratch)
        env=dict(os.environ,NODE_USE_ENV_PROXY="1",HTTP_PROXY=trap,HTTPS_PROXY=trap,http_proxy=trap,
                 https_proxy=trap,ALL_PROXY=trap,all_proxy=trap,NO_PROXY="",no_proxy="")

        def node(*args):
            return subprocess.check_output(["node",ROOT/"tests/javascript_graph_query.mjs",*map(str,args)],
                                           env=env,timeout=60).decode("utf-8").strip()

        print(node("fake",0,urlsplit(trap).port))

        def cli(*args,data=None):
            return subprocess.check_output([binary,*args],input=data,timeout=25)

        db=work/"managed"
        encoded="https://example.invalid/café?q=a+b&keep=%2B#片"
        cli("dataset-create",db)
        cli("dataset-update",db,"-",data=f'''INSERT DATA {{
          <urn:d> <urn:label> "default-denied" .
          GRAPH <urn:alpha> {{ <urn:a> <urn:label> "alpha-allowed Ω" }}
          GRAPH <urn:beta> {{ <urn:b> <urn:label> "beta-denied 轴" }}
          GRAPH <{encoded}> {{ <urn:e> <urn:label> "encoded-graph" }}
        }}'''.encode())
        head=(db/"HEAD").read_bytes()
        original=cli("dataset-export",db,"nquads")
        construct="CONSTRUCT { ?s <urn:copy> ?o } WHERE { ?s <urn:label> ?o }"
        queries={
            "default": (construct, (), ()),
            "alpha": (construct, ("urn:alpha",), ()),
            "override": ("CONSTRUCT { ?s <urn:copy> ?o } FROM <urn:beta> WHERE { ?s <urn:label> ?o }",("urn:alpha",),()),
            "selected": (construct,("urn:alpha",encoded),("urn:beta",)),
            "named": ("CONSTRUCT { ?s <urn:copy> ?o } WHERE { GRAPH ?g { ?s <urn:label> ?o } }",(),("urn:beta",)),
            "describe": ("DESCRIBE <urn:b>",("urn:beta",),()),
            "empty": ("CONSTRUCT { ?s <urn:p> ?o } WHERE { ?s <urn:missing> ?o }",(),()),
        }
        # Use actual writable managed endpoint for the malicious update-as-query
        # refusal, then confirm the catalog/data have not moved.
        for disk in (False,True):
            with serving(binary,db,True,dataset=True,dataset_disk_reads=disk) as url:
                actual=json.loads(node("live",urlsplit(url).port))
                oracle=Client(url)
                expected={k:oracle.query(q,default_graph_uris=default,named_graph_uris=named)
                          for k,(q,default,named) in queries.items()}
                assert actual==expected
            assert (db/"HEAD").read_bytes()==head
            assert cli("dataset-export",db,"nquads")==original
        print("Node graph query: exact Python/native eager and disk CONSTRUCT, DESCRIBE, scoped override and empty graph; no writes")
        snapshot=work/"slow.tb"
        rows="".join(f"<urn:slow:{i}> <urn:p> <urn:o> .\n" for i in range(2000))
        cli("build","-",snapshot,data=rows.encode())
        before=snapshot.read_bytes()
        with serving(binary,snapshot,False,workers=1,queue_size=1,timeout_ms=15000) as url:
            print(node("cancel",urlsplit(url).port))
        assert snapshot.read_bytes()==before
        assert not visits,visits
        print("Node graph query: cancellation leaves native data and proxy trap untouched")


if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"python"))
    check_graph_query(Path(sys.argv[1]).resolve())
