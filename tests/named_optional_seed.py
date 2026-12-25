"""Exact bounded disk named-OPTIONAL seeding and exclusion fixtures.

Synthetic standalone named snapshots (separate blank scopes), independent
explicit expected bags, optional pinned local Jena oracle. Compare baseline
and candidate profiles: only eligible constant named GRAPH with IRI shared
variables may reduce scan counts; excluded cases must remain identical.
"""
import argparse
from collections import Counter
import io
import json
import os
from pathlib import Path
import re
import subprocess
import signal
from time import monotonic,sleep
import psutil
from tempfile import TemporaryDirectory

from benchmark_reference_three_arm import verify_jena, JENA_ARCHIVE_SHA
from bsbm_reads import term
from business_workload_model import typed_bag, XSD
from business_workload_pilot import decoded, signature
from triplebit_http.results import encode_bindings

IRI=lambda x: f"<urn:{x}>"
U=lambda x: ("uri", "urn:"+x)
I=lambda x: ("literal",str(x),XSD+"integer","")
S=lambda x: ("literal",x,XSD+"string","")
CAP=128*1024**2


def run(binary,*args,body=None,expect=True):
    result=subprocess.run(["prlimit",f"--as={CAP}:{CAP}","--",str(binary),*map(str,args)],input=body,
                          capture_output=True,timeout=30)
    if expect:
        assert result.returncode==0,result.stderr.decode("utf-8","replace")
    return result


def cases():
    v="VALUES ?l { <urn:l0> <urn:l1> <urn:l1> <urn:l2> UNDEF } "
    graph="GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q }"
    positive=[(U("l1"),U("s1"),I(4)),(U("l2"),U("s2"),I(5)),(U("l2"),U("s3"),I(6))]
    noise=[(U(f"noise-line-{i}"),U(f"noise-ship-{i}"),I(9)) for i in range(64)]
    shared=("l","s","q")
    def add(label,query,columns,rows,eligible):
        return label,query,typed_bag(columns,rows),eligible
    yield add("iri_duplicate_unbound",f"SELECT ?l ?s ?q WHERE {{ {v} OPTIONAL {{ {graph} }} }}",shared,
              [(U("l0"),None,None)]+[positive[0]]*2+positive[1:]+positive+noise,True)
    yield add("missing_graph","SELECT ?l ?s ?q { VALUES ?l { <urn:l1> } OPTIONAL { GRAPH <urn:absent> { ?s <urn:line> ?l ; <urn:qty> ?q } } }",shared,[(U("l1"),None,None)],False)
    yield add("empty_graph","SELECT ?l ?s ?q { VALUES ?l { <urn:l1> } OPTIONAL { GRAPH <urn:empty> { ?s <urn:line> ?l ; <urn:qty> ?q } } }",shared,[(U("l1"),None,None)],True)
    yield add("variable_graph","SELECT ?l ?g ?s ?q { VALUES ?l { <urn:l1> } OPTIONAL { GRAPH ?g { ?s <urn:line> ?l ; <urn:qty> ?q } } }",("l","g","s","q"),[(U("l1"),U("shipping"),U("s1"),I(4)),(U("l1"),U("other"),U("other1"),I(99))],False)
    yield add("inner_filter","SELECT ?l ?s ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q FILTER(?q > 4) } } }",shared,[(U("l0"),None,None),(U("l1"),None,None)]+positive[1:],False)
    yield add("outer_filter","SELECT ?l ?s ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q } FILTER(?q > 4) } }",shared,[(U("l0"),None,None),(U("l1"),None,None)]+positive[1:],False)
    yield add("path","SELECT ?l ?s ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line>+ ?l ; <urn:qty> ?q } } }",shared,[(U("l0"),None,None)]+positive,False)
    yield add("nested","SELECT ?l ?s ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line> ?l OPTIONAL { ?s <urn:qty> ?q } } } }",shared,[(U("l0"),None,None)]+positive,False)
    yield add("anonymous","SELECT ?l ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } OPTIONAL { GRAPH <urn:shipping> { [] <urn:line> ?l ; <urn:qty> ?q } } }",("l","q"),[(U("l0"),None)]+[(l,q) for l,_,q in positive],False)
    yield add("literal_shared","SELECT ?v ?q { VALUES ?v { \"01\"^^<"+XSD+"integer> \"1\"^^<"+XSD+"integer> \"1\" } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:k> ?v ; <urn:label> ?q } } }",("v","q"),[(I("01"),None),(I(1),S("integer")),(S("1"),S("string"))],False)
    yield add("mixed_iri_literal","SELECT ?l ?q ?s { VALUES (?l ?q) { (<urn:l1> 5) (<urn:l1> 4) } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q } } }",("l","q","s"),[(U("l1"),I(5),None),(U("l1"),I(4),U("s1"))],False)
    yield add("blank_scope","SELECT ?q { <urn:left> <urn:blank> ?b OPTIONAL { GRAPH <urn:shipping> { ?b <urn:label> ?q } } }",("q",),[(None,)],False)
    yield add("no_shared","SELECT ?fixed ?q { VALUES ?fixed { <urn:left> } OPTIONAL { GRAPH <urn:shipping> { <urn:unshared> <urn:probe> ?q } } }",("fixed","q"),[(U("left"),S("independent"))],False)
    yield add("mandatory_control","SELECT ?l ?s ?q { VALUES ?l { <urn:l0> <urn:l1> <urn:l2> } GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q } }",shared,positive,False)


def profile(binary,default,named,query,truth):
    args=["profile",default,"-","--memory-mib","8"]
    for graph,path in named.items():args.extend(("--named-graph",IRI(graph),path))
    proc=run(binary,*args,body=query.encode())
    output=io.BytesIO()
    encode_bindings(io.BytesIO("\t".join("?"+x for x in truth[0]).encode()+b"\n"+proc.stdout),output,16*1024*1024)
    got=decoded(output.getvalue(),False)
    assert got==truth,(query,str(got)[:1500],str(truth)[:1500])
    diag=proc.stderr.decode();values=dict(re.findall(r"\b([a-z_]+)=([0-9]+)",diag))
    counts=tuple(int(values[k]) for k in ("bgp_rows","algebra_scan_opens","algebra_scan_rows","decoded_bytes"))
    return counts,diag


def fixture(work,baseline):
    lines={None:["<urn:left> <urn:blank> _:same ."],"shipping":[],"other":[],"empty":[]}
    for ship,line,qty in [("s1","l1",4),("s2","l2",5),("s3","l2",6)]+[(f"noise-ship-{i}",f"noise-line-{i}",9) for i in range(64)]:
        lines["shipping"] += [f"{IRI(ship)} <urn:line> {IRI(line)} .",f'{IRI(ship)} <urn:qty> "{qty}"^^<{XSD}integer> .']
    lines["shipping"] += [f'<urn:lit-int> <urn:k> "1"^^<{XSD}integer> .','<urn:lit-int> <urn:label> "integer" .',
                          '<urn:lit-str> <urn:k> "1" .','<urn:lit-str> <urn:label> "string" .',
                          '_:same <urn:label> "wrong-named-blank" .','<urn:unshared> <urn:probe> "independent" .']
    lines["other"] += ['<urn:other1> <urn:line> <urn:l1> .',f'<urn:other1> <urn:qty> "99"^^<{XSD}integer> .']
    paths={};nq=work/"fixture.nq"
    with nq.open("w") as out:
        for graph,triples in lines.items():
            nt=work/f"{graph or 'default'}.nt";tb=nt.with_suffix(".tb")
            nt.write_text("\n".join(triples)+("\n" if triples else ""))
            run(baseline,"build",nt,tb,"--memory-mib","8")
            paths[graph]=tb
            # Independent NQ scope: separate standalone source graph imports
            # use identical local blank spelling but must not cross-match.
            for row in triples:
                renamed=row.replace("_:same", "_:left" if graph is None else "_:right")
                out.write(renamed if graph is None else renamed[:-1]+IRI(graph)+" .")
                out.write("\n")
    return paths,nq


def corruption(work,baseline,candidate):
    nt=work/"crc.nt";tb=work/"crc.tb"
    nt.write_text('<urn:crcship> <urn:line> <urn:crcline> .\n<urn:crcship> <urn:qty> "crc-touched-marker-unique" .\n')
    run(baseline,"build",nt,tb,"--memory-mib","8")
    raw=bytearray(tb.read_bytes());marker=b"crc-touched-marker-unique"
    assert raw.count(marker)==1
    broken=work/"crc-broken.tb";raw[raw.index(marker)]^=1;broken.write_bytes(raw)
    q="SELECT ?q { VALUES ?l { <urn:crcline> } OPTIONAL { GRAPH <urn:shipping> { ?s <urn:line> ?l ; <urn:qty> ?q } } }"
    default=work/"default.tb"
    for binary in (baseline,candidate):
        profile(binary,default,{"shipping":tb},q,typed_bag(("q",),[(S("crc-touched-marker-unique"),)]))
        damaged=run(binary,"profile",default,"-","--memory-mib","8","--named-graph",IRI("shipping"),broken,
                    body=q.encode(),expect=False)
        assert damaged.returncode!=0 and b"checksum mismatch" in damaged.stderr,damaged.stderr
        print(json.dumps(dict(kind="touched_corruption",binary=str(binary),exit=damaged.returncode,stderr=damaged.stderr.decode())),flush=True)


def jena_run(args, work, label):
    env={**os.environ,"JVM_ARGS":"-Xmx128m -XX:ActiveProcessorCount=2","LC_ALL":"C.UTF-8","TZ":"UTC"}
    for key in ("JAVA_TOOL_OPTIONS","JDK_JAVA_OPTIONS","_JAVA_OPTIONS"):env.pop(key,None)
    path=work/"jena.out";err=work/"jena.err";peak=0;until=monotonic()+30
    with path.open("wb") as stdout,err.open("wb") as stderr:
        proc=subprocess.Popen([str(a) for a in args],stdout=stdout,stderr=stderr,env=env,start_new_session=True)
        try:
            while proc.poll() is None:
                try:
                    root=psutil.Process(proc.pid);children=[root,*root.children(recursive=True)]
                except psutil.NoSuchProcess:break
                rss=0
                for child in children:
                    try:rss+=child.memory_info().rss
                    except psutil.NoSuchProcess:pass
                peak=max(peak,rss);assert rss<=512*1024**2 and monotonic()<until,"Jena guard"
                sleep(.05)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    assert proc.returncode==0,err.read_text(errors="replace")
    print(json.dumps(dict(kind="jena",label=label,sampled_rss_peak=peak)),flush=True)
    return path.read_bytes()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--jena-bin",type=Path)
    a=p.parse_args();base=a.baseline.resolve();candidate=a.candidate.resolve()
    with TemporaryDirectory(prefix="tb-named-optional-fixtures-") as tmp:
        work=Path(tmp);paths,nq=fixture(work,base);default=paths.pop(None)
        if a.jena_bin:
            jena=a.jena_bin.resolve();manifest=verify_jena(jena)
            print(json.dumps(dict(kind="jena_verified",archive_sha256=JENA_ARCHIVE_SHA,manifest=manifest)),flush=True)
            tdb=work/"tdb";jena_run([jena/"tdb2.tdbloader","--loc",tdb,nq],work,"load")
            for name,q,truth,_ in cases():
                rq=work/"query.rq";rq.write_text(q)
                raw=jena_run([jena/"tdb2.tdbquery","--loc",tdb,"--query",rq,"--results=JSON"],work,name)
                got=decoded(raw,False)
                if name=="literal_shared":
                    # TDB2 uses a value-normalized inline integer here:
                    # it canonicalizes the lexical VALUES "01" to "1".
                    # Record this exact external reference difference;
                    # never normalize or relax the independent RDF lexical
                    # expected bag checked on both TripleBit binaries.
                    jena_truth=typed_bag(("v","q"),[(I(1),S("integer"))]*2+[(S("1"),S("string"))])
                    assert got==jena_truth,(name,got,jena_truth)
                    print(json.dumps(dict(kind="jena_known_lexical_difference",name=name,rows=sum(got[1].values()),
                                          jena_sha=signature(got),rdf_lexical_oracle_sha=signature(truth))),flush=True)
                else:
                    assert got==truth,(name,got,truth)
                    print(json.dumps(dict(kind="jena_exact",name=name,rows=sum(truth[1].values()),result_sha=signature(truth))),flush=True)
        for name,q,truth,eligible in cases():
            a_counts,a_diag=profile(base,default,paths,q,truth)
            b_counts,b_diag=profile(candidate,default,paths,q,truth)
            # For excluded shapes, execution path/counters are unchanged.
            if not eligible:assert a_counts==b_counts,(name,a_counts,b_counts)
            elif name=="iri_duplicate_unbound":assert b_counts[0]<a_counts[0] and b_counts[1]<a_counts[1] and b_counts[2]<a_counts[2],(a_counts,b_counts)
            print(json.dumps(dict(kind="case",name=name,eligible=eligible,rows=sum(truth[1].values()),result_sha=signature(truth),
                                  baseline_counts=a_counts,candidate_counts=b_counts,baseline_profile=a_diag,candidate_profile=b_diag)),flush=True)
        corruption(work,base,candidate)
    print("named optional exact scoped fixtures passed",flush=True)


if __name__=="__main__":main()
