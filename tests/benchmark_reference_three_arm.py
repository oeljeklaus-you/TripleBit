#!/usr/bin/env python3
"""Same-host synthetic HTTP comparison: current/prior TripleBit + pinned Oxigraph.

All three read-only services stay live; every request is serial. Both
TripleBit native CLIs use the same server source and immutable snapshot.
Every result bag must agree with untimed Jena AND an independent arithmetic
oracle. This is warm loopback HTTP, not pure native, BSBM, or cold storage.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
from itertools import permutations
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tarfile
from urllib.request import ProxyHandler, build_opener

from benchmark_reference_reads import CASES, NS, data_file
from bsbm_reads import OX_SHA, XSD, COUNT_QUERY, checked_count, fetch, result, require
from lubm_scale import digest, run
from s3_http_reads import server

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA = {
    65536: "de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df",
    222222: "567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0",
}
JENA_ARCHIVE_SHA = "290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84"

QUERIES = {
    "point": CASES["point"],
    "properties": CASES["properties"],
    "three_hop": CASES["three_hop"],
    "numeric_42": CASES["numeric_join"],
    "numeric_996": CASES["numeric_join"].replace("item:42", "item:996"),
    "category_pair": f"""SELECT ?s ?v WHERE {{
      ?s <{NS}category> <{NS}group:42> . ?s <{NS}value> ?v
    }}""",
    "group_count": CASES["group_count"],
}

def uri(value):
    return ("uri", NS+value)

def integer(value):
    return ("literal", str(value), XSD+"integer", "")

def string(value):
    return ("literal", value, XSD+"string", "")

def bag(columns, rows):
    return tuple(columns), Counter(rows), None

def arithmetic(items):
    truth = {
        "point": bag(("value",), [(integer(42),)]),
        "properties": bag(("name","value","peer","tag"),
                          [(string("item 42"),integer(42),uri("item:43"),uri("tag:3"))]),
        "three_hop": bag(("target","value"), [(uri("item:45"), integer(45))]),
        "category_pair": bag(("s","v"), ((uri(f"item:{i}"), integer(i%997))
                          for i in range(42,items,64))),
        "group_count": bag(("category","n"), ((uri(f"group:{c}"),integer(len(range(c,items,64))))
                         for c in range(64))),
    }
    for anchor in (42,996):
        truth[f"numeric_{anchor}"] = bag(("other","value"),
            ((uri(f"item:{i}"), integer(i%997))
                for i in range(anchor%64,items,64)
                if i!=anchor and anchor%997-100 < i%997 < anchor%997+100))
    assert set(truth)==set(QUERIES)
    return truth

def signature(value):
    columns, rows, ordered = value
    # Sorting canonical row encodings avoids relying on RDF term or None
    # ordering. Preserve column order, every exact lexical/datatype/lang and
    # multiplicity; none of these SELECT shapes require a SQL/SPARQL row order.
    encodings=sorted((json.dumps(row,separators=(",",":"),ensure_ascii=False),count)
                     for row,count in rows.items())
    return hashlib.sha256(json.dumps((columns,encodings,ordered),
        separators=(",",":"),ensure_ascii=False).encode()).hexdigest()

def python_manifest():
    files=sorted((ROOT/"python"/"triplebit_http").rglob("*.py"))
    return {str(p.relative_to(ROOT)):digest(p) for p in files}

def ox_manifest(store):
    # RocksDB may create logs and lock metadata even for read-only opens.
    # Guard actual immutable data/index manifests, independently recheck
    # whole triple count and every exact query bag before/after each order.
    paths=sorted(p for p in store.rglob("*") if p.is_file() and
        (p.suffix in (".sst",".ldb",".blob") or (p.suffix==".log" and p.stem.isdigit()) or
         p.name.startswith("MANIFEST-") or p.name=="CURRENT"))
    assert any(p.suffix in (".sst",".ldb") for p in paths), "no Oxigraph SST files"
    return {str(p.relative_to(store)):digest(p) for p in paths}

def verify_jena(jena):
    archive=jena.parent.parent/"apache-jena-5.4.0.tar.gz"
    require(archive,JENA_ARCHIVE_SHA)
    manifest={}
    # Compare actual extracted scripts and JARs to the pinned local archive,
    # not merely its name or a reported version. No writes/extraction.
    with tarfile.open(archive,"r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            path=Path(member.name)
            if len(path.parts)!=3 or path.parts[0]!="apache-jena-5.4.0":
                continue
            if path.parts[1]!="bin" and not (path.parts[1]=="lib" and path.suffix==".jar"):
                continue
            local=jena.parent.joinpath(*path.parts[1:])
            expected=hashlib.sha256(tar.extractfile(member).read()).hexdigest()
            require(local,expected)
            manifest[str(local.relative_to(jena.parent))]=expected
    assert "bin/tdb2.tdbloader" in manifest and "bin/tdb2.tdbquery" in manifest and "bin/riot" in manifest
    assert {str(p.relative_to(jena.parent)) for p in (jena.parent/"lib").glob("*.jar")} == {
        name for name in manifest if name.startswith("lib/")}, "unverified extra Jena classpath file"
    return manifest

def compare(work, binaries, jena, items, samples, warmup, output):
    source=work/"data.nt"
    snapshot=work/"snapshot.tb"
    oxstore=work/"oxigraph"
    tdb=work/"tdb"
    triples=data_file(source,items)
    input_hash=digest(source)
    assert triples==items*4+(items+1)//2
    if items in SOURCE_SHA:
        assert input_hash==SOURCE_SHA[items]
    run(binaries["current"], "build", source, snapshot)
    run(binaries["oxigraph"], "load", "--location", oxstore, "--file", source)
    run(jena/"tdb2.tdbloader", "--loc", tdb, source)

    def jena_query(name, query):
        file=work/(name+".rq")
        file.write_text(query, encoding="utf-8")
        return json.loads(run(jena/"tdb2.tdbquery", "--loc", tdb, "--query", file, "--results=JSON"))

    checked_count(jena_query("count",COUNT_QUERY.decode()),triples,"Jena")
    truth=arithmetic(items)
    signatures={}
    for name,query in QUERIES.items():
        actual=result(jena_query(name,query))
        assert actual == truth[name], (items,name,"Jena/arithmetic mismatch",actual,truth[name])
        assert truth[name][1], (items,name,"empty oracle bag")
        signatures[name]=signature(actual)
    snap_hash=digest(snapshot)
    ox_hashes=ox_manifest(oxstore)
    meta=dict(kind="fixture",items=items,triples=triples,input_sha256=input_hash,
              snapshot_sha256=snap_hash,ox_data_sha256=ox_hashes,
              hashes={name:digest(p) for name,p in binaries.items()},
              cases={name:dict(query=q,query_sha256=hashlib.sha256(q.encode()).hexdigest(),
                  result_sha256=signatures[name],rows=sum(truth[name][1].values()))
                  for name,q in QUERIES.items()})
    output.write(json.dumps(meta)+"\n")
    output.flush()
    print(json.dumps({"items":items,"triples":triples,"fixture":input_hash,
        "snapshot":snap_hash,"oracle_cases":list(QUERIES)}),flush=True)

    opener=build_opener(ProxyHandler({}))
    for order_no, startup in enumerate((("current","prior","oxigraph"),("oxigraph","prior","current"))):
        with ExitStack() as stack:
            urls={}
            for name in startup:
                is_ox=name=="oxigraph"
                urls[name]=stack.enter_context(server("oxigraph" if is_ox else "triplebit",
                    oxstore if is_ox else snapshot,binaries[name],opener))
            for name in startup:
                checked_count(fetch(opener,urls[name],COUNT_QUERY)[0],triples,name)
            schedules=list(permutations(startup))
            for i in range(samples+warmup):
                order=schedules[i%len(schedules)]
                for shape,query in QUERIES.items():
                    values={}
                    for name in order:
                        received,ns=fetch(opener,urls[name],query.encode())
                        if result(received)!=truth[shape]:
                            raise AssertionError((items,order_no,i,shape,name,"exact bag mismatch"))
                        values[name]=ns
                    if i>=warmup:
                        output.write(json.dumps(dict(kind="timing",items=items,round=order_no,
                            shape=shape,index=i-warmup,order=order,result_sha256=signatures[shape],
                            arms_ns=values))+"\n")
                output.flush()
            for name in startup:
                checked_count(fetch(opener,urls[name],COUNT_QUERY)[0],triples,name)
        assert digest(source)==input_hash and digest(snapshot)==snap_hash
        assert ox_manifest(oxstore)==ox_hashes, "Oxigraph read-only data files changed"
        print(f"{items} paired order {order_no}: all exact; input and DB files unchanged",flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("current",type=Path)
    p.add_argument("prior",type=Path)
    p.add_argument("oxigraph",type=Path)
    p.add_argument("jena_bin",type=Path)
    p.add_argument("--items",type=int,nargs="+",default=[65536,222222])
    p.add_argument("--samples",type=int,default=50)
    p.add_argument("--warmup",type=int,default=2)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if min(a.items)<1024 or not 1<=a.samples<=100 or a.warmup<1:
        p.error("requires >=1024 items, 1–100 samples and at least one warmup")
    jena=a.jena_bin.resolve()
    binaries={name:getattr(a,name).resolve() for name in ("current","prior","oxigraph")}
    require(binaries["oxigraph"], OX_SHA)
    jena_manifest=verify_jena(jena)
    assert run(binaries["oxigraph"],"--version").strip()=="oxigraph 0.5.4"
    assert "5.4.0" in run(jena/"riot","--version")
    with a.output.open("x") as output:
        output.write(json.dumps(dict(kind="setup",workers=1,graph_workspace_mib=64,
            affinity=sorted(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else None,
            samples=a.samples,warmup=a.warmup,python_sha256=python_manifest(),
            jena_archive_sha256=JENA_ARCHIVE_SHA,jena_manifest=jena_manifest,oxigraph_sha256=OX_SHA))+"\n")
        output.flush()
        for items in a.items:
            with TemporaryDirectory(prefix="tb-three-arm-reference-") as temp:
                compare(Path(temp),binaries,jena,items,a.samples,a.warmup,output)

if __name__=="__main__":
    main()
