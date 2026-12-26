"""Grouped SELECT HAVING EXISTS exact independent row oracle.

Compare native eager/disk and optionally local Jena TDB2; no timing.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

DATA="""<urn:a> <urn:p> <urn:x> .
<urn:a> <urn:p> <urn:y> .
<urn:b> <urn:p> <urn:x> .
<urn:c> <urn:p> <urn:x> .
<urn:a> <urn:q> <urn:w> .
<urn:c> <urn:q> <urn:w> .
<urn:z> <urn:r> <urn:w> .
"""
NAMED="""<urn:a> <urn:p> <urn:x> .
<urn:b> <urn:p> <urn:x> .
<urn:b> <urn:q> <urn:w> .
"""
PREFIX="PREFIX ex: <urn:> "
Q="SELECT ?s (COUNT(*) AS ?n) { ?s ex:p ?v } GROUP BY ?s HAVING "
W="EXISTS { ?s ex:q ?local }"
O=" ORDER BY ?s"
NS="http://www.w3.org/2001/XMLSchema#"
def integer(n):return f'"{n}"^^<{NS}integer>'
def rows(*pairs):return [("<urn:"+s+">" if s else "",integer(n)) for s,n in pairs]
def group(name,condition,truth):return (name,Q+condition+O,truth,("s","n"))

CASES=(
 group("pair","("+W+")",rows(("a",2),("c",1))),
 group("anti","(NOT "+W+")",rows(("b",1))),
 group("aggregate","(COUNT(?v) >= 2 && "+W+")",rows(("a",2))),
 group("separate-constraints","(COUNT(?v)=1) ("+W+")",rows(("c",1))),
 group("short-circuit","(true || "+W+")",rows(("a",2),("b",1),("c",1))),
 group("nonmember-local","(EXISTS { ?v ex:r ex:w })",rows(("a",2),("b",1),("c",1))),
 group("nested","(EXISTS { ?s ex:q ?local FILTER EXISTS { ?s ex:p ?m } })",rows(("a",2),("c",1))),
 group("named","(EXISTS { GRAPH ex:g { ?s ex:q ?local } })",rows(("b",1))),
 group("missing-named","(EXISTS { GRAPH ex:missing { ?s ex:q ?local } })",[]),
 ("group-no-aggregate","SELECT ?s { ?s ex:p ?v } GROUP BY ?s HAVING ("+W+")"+O,[("<urn:a>",),("<urn:c>",)],("s",)),
 ("slice",Q+"("+W+")"+O+" LIMIT 1 OFFSET 1",rows(("c",1)),("s","n")),
 ("key-alias","SELECT ?key (COUNT(*) AS ?n) { ?s ex:p ?v } GROUP BY (?s AS ?key) HAVING (EXISTS { ?key ex:q ?local }) ORDER BY ?key",rows(("a",2),("c",1)),("key","n")),
 ("unbound","SELECT ?s (COUNT(*) AS ?n) { VALUES ?s { ex:a ex:a UNDEF } } GROUP BY ?s HAVING ("+W+") ORDER BY DESC(?n) ?s",rows(("a",2),("",1)),("s","n")),
 ("implicit","SELECT (COUNT(*) AS ?n) { ?s ex:p ?v } HAVING (EXISTS {})",[(integer(4),)],("n",)),
 ("empty-implicit","SELECT (COUNT(*) AS ?n) { ?s ex:absent ?v } HAVING (EXISTS { ex:a ex:q ?local })",[(integer(0),)],("n",)),
 ("empty-anti","SELECT (COUNT(*) AS ?n) { ?s ex:absent ?v } HAVING (NOT EXISTS { ex:a ex:q ?local })",[],("n",)),
 ("root-active","SELECT ?s (COUNT(*) AS ?n) { GRAPH ex:g { ?s ex:p ?v } } GROUP BY ?s HAVING ("+W+")"+O,rows(("a",1)),("s","n")),
 ("named-active","SELECT ?s ?n { GRAPH ex:g { { "+Q+"("+W+") } } }",rows(("b",1)),("s","n")),
 ("variable-active","SELECT ?s ?n { GRAPH ?g { { "+Q+"("+W+") } } }",rows(("b",1)),("s","n")),
 ("explicit-witness-control","SELECT ?s ?n { GRAPH ex:g { { "+Q+"(EXISTS { GRAPH ex:g { ?s ex:q ?local } }) } } }",rows(("b",1)),("s","n")),
)

def reference_rows(raw,columns):
    obj=json.loads(raw);assert tuple(obj["head"]["vars"])==columns,obj["head"]
    data=[]
    for row in obj["results"]["bindings"]:
        assert set(row)<=set(columns),row
        out=[]
        for c in columns:
            term=row.get(c)
            if term is None:out.append("")
            elif term["type"]=="uri":out.append("<"+term["value"]+">")
            else:
                assert term["type"] in ("literal","typed-literal") and term["datatype"]==NS+"integer",term
                out.append(integer(int(term["value"])))
                assert out[-1]=='"'+term["value"]+'"^^<'+term["datatype"]+'>',term
        data.append(tuple(out))
    return data

def qualify(cli,jena):
    with TemporaryDirectory(prefix="triplebit-having-exists-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb";named=w/"named.nt";gn=w/"named.tb";nt.write_text(DATA);named.write_text(NAMED)
        run(cli,"build",nt,db);run(cli,"build",named,gn)
        if jena:
            print(run(jena/"riot","--version").stdout.strip(),flush=True)
            trig=w/"graph.trig";trig.write_text("{ "+DATA+" }\n<urn:g> { "+NAMED+" }\n")
            tdb=w/"tdb";tdb.mkdir();run(jena/"tdb2.tdbloader","--loc",tdb,trig)
        for label,query,expected,columns in CASES:
            q=w/"query.rq";q.write_text(PREFIX+query)
            for mode in ((),("--memory-mib","1")):
                raw=run(cli,"query",db,q,"--named-graph","<urn:g>",gn,*mode).stdout
                actual=[tuple(line.split("\t")) for line in raw.splitlines()]
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=reference_rows(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,columns)
                assert actual==expected,(label,"Jena",actual,expected)
            print(label+": exact",flush=True)
        print(f"{len(CASES)} exact ordered rows in eager/disk; "+(f"Jena {len(CASES)} exact" if jena else "explicit oracle only"),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("triplebit",type=Path);ap.add_argument("--jena-bin",type=Path);a=ap.parse_args()
    qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None)

if __name__=="__main__":main()
