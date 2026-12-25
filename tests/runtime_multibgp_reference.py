"""Exact skewed disk-BGP transport and explicit plan regression."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from triplebit_http import Client
from http_service import serving
from static_verify import call, manifest, table


def build(binary, root):
    call(binary,root,"dataset-create")
    rows=[]
    rare=(17,833)
    for i in range(4096):
        s=f"<urn:s:{i:04}>";x=f"<urn:x:{i:04}:0>"
        rows += [f"{s} <urn:common> <urn:tag> .", f"{s} <urn:next> {x} .",
                 f"{x} <urn:out> <urn:shared> ."]
        if i in rare:
            y=f"<urn:x:{i:04}:1>"
            rows += [f"{s} <urn:rare> <urn:target> .",
                     f"{s} <urn:next> {y} .",f"{y} <urn:out> <urn:shared> ."]
    call(binary,root,"dataset-update","-",data="INSERT DATA { "+"\n".join(rows)+" }")
    call(binary,root,"dataset-checkpoint","--memory-mib","64")
    call(binary,root,"dataset-update","-",data="INSERT DATA { <urn:s:0042> <urn:rare> <urn:target> . }")


def request(url,route,query):
    with urlopen(Request(url+route,data=query.encode(),
                         headers={"Content-Type":"application/sparql-query"}),timeout=15) as p:
        return p.headers.get_content_type(),p.read()


PATTERNS="{ ?s <urn:common> <urn:tag> . ?s <urn:next> ?x . ?x <urn:out> ?v . ?s <urn:rare> <urn:target> }"
JOIN="SELECT ?v "+PATTERNS


def exercise(binary,root):
    original=manifest(root)
    args=("--graph-memory-mib","64","--threads","4")
    plan=call(binary,root,"dataset-explain","-",*args,data=JOIN).stdout
    assert "query_executed=false" in plan and "strategy=indexed-join" in plan and "initial_pattern=4" in plan,plan
    profile_result=call(binary,root,"dataset-profile","-",*args,data=JOIN)
    assert profile_result.stdout.splitlines()==["<urn:shared>"]*5,profile_result.stdout
    profile=profile_result.stderr
    deterministic=[line for line in profile.splitlines() if line.startswith(("scope=","strategy=","actual_workers=","pattern="))]
    assert any("actual_workers=1 actual_strategy=indexed-join solutions=5" in p and "output_rows=5" in p for p in deterministic),profile
    with serving(binary,root,False,dataset=True,dataset_disk_reads=True,
                 dataset_scope_default_reads=True,dataset_reuse_default_reads=True) as url:
        c=Client(url)
        result=c.query(JOIN)
        assert result.columns==("v",) and sorted(result.rows)==[("<urn:shared>",)]*5,result
        sorted_query="SELECT ?s ?x ?v "+PATTERNS+" ORDER BY ?s ?x ?v LIMIT 2 OFFSET 1"
        ordered=c.query(sorted_query)
        assert ordered.rows==(("<urn:s:0017>","<urn:x:0017:1>","<urn:shared>"),
                              ("<urn:s:0042>","<urn:x:0042:0>","<urn:shared>")),ordered
        assert c.query("ASK "+PATTERNS) is True
        assert c.query("ASK "+PATTERNS.replace("<urn:target>","<urn:missing>")) is False
        point=c.query("SELECT ?v { <urn:x:0017:0> <urn:out> ?v }")
        assert point.rows==(("<urn:shared>",),),point
        media,explain=request(url,"/v1/explain",JOIN)
        assert media=="text/plain" and b"query_executed=false" in explain and b"initial_pattern=4" in explain,explain
    assert manifest(root)==original
    return (plan,deterministic,explain)


def corrupt_refusal(binary,root):
    # Corrupt the CRC fields of active chunk index records. Because this is
    # a separate disposable copy, the actual selected cursor must fail
    # without a successful HTTP result irrespective of plan materialization.
    with tempfile.TemporaryDirectory(prefix="tb-multibgp-crc-") as tmp:
        corrupted=Path(tmp)/"data"
        shutil.copytree(root,corrupted)
        head=(corrupted/"HEAD").read_bytes()
        active,=[p for p in corrupted.glob("graph-*.tb") if p.name.encode() in head]
        raw=bytearray(active.read_bytes())
        at,count,stride=table(raw,3)
        assert count
        for i in range(count):raw[at+i*stride+stride-1]^=1
        active.write_bytes(raw)
        before=manifest(corrupted)
        with serving(binary,corrupted,False,dataset=True,dataset_disk_reads=True,
                     dataset_scope_default_reads=True,dataset_reuse_default_reads=True) as url:
            try:request(url,"/v1/sparql",JOIN)
            except HTTPError as error:
                with error:
                    payload=json.load(error)
                    assert error.code==500 and payload.get("code")=="engine_error" and "results" not in payload,payload
            else:raise AssertionError("damaged chunk record returned HTTP success")
        assert manifest(corrupted)==before


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidate",type=Path)
    p.add_argument("--baseline",type=Path)
    a=p.parse_args()
    b=a.baseline.resolve() if a.baseline else a.candidate.resolve()
    n=a.candidate.resolve()
    with tempfile.TemporaryDirectory(prefix="tb-runtime-multibgp-") as tmp:
        root=Path(tmp)/"data"
        build(b,root)
        baseline=exercise(b,root)
        corrupt_refusal(b,root)
        if n!=b:
            assert exercise(n,root)==baseline
            corrupt_refusal(n,root)
        print("Exact rare-last skewed disk join, binding multiplicity, ASK, point control, explicit plans/profile, corrupt index refusal and unchanged manifest verified")
