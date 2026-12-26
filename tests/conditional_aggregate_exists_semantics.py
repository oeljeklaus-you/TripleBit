"""Narrow COUNT/SUM IF(EXISTS/NOT EXISTS, term, term) independent RDF oracle.

Exact eager/disk rows and optional local Jena TDB2 reference, no timings or
external corpus. Witnesses are evaluated before grouping on input solutions.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

DATA="""<urn:l1> <urn:factory> <urn:f1> .
<urn:l1> <urn:qty> "3"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l2> <urn:factory> <urn:f1> .
<urn:l2> <urn:qty> "4"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l3> <urn:factory> <urn:f2> .
<urn:l3> <urn:qty> "5"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l4> <urn:factory> <urn:f2> .
<urn:l4> <urn:qty> "6"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l1> <urn:flag> <urn:yes> .
<urn:l3> <urn:flag> <urn:yes> .
<urn:l3> <urn:flag> <urn:other> .
_:same <urn:blankFactory> <urn:f1> .
_:same <urn:flag> <urn:yes> .
"""
NAMED="""<urn:l1> <urn:factory> <urn:f1> .
<urn:l1> <urn:qty> "3"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l2> <urn:factory> <urn:f1> .
<urn:l2> <urn:qty> "4"^^<http://www.w3.org/2001/XMLSchema#integer> .
<urn:l2> <urn:flag> <urn:yes> .
_:same <urn:blankFactory> <urn:f1> .
_:same <urn:flag> <urn:yes> .
"""
PREFIX="PREFIX ex: <urn:> "
NS="http://www.w3.org/2001/XMLSchema#"
def integer(n):return f'"{n}"^^<{NS}integer>'
F1,F2="<urn:f1>","<urn:f2>"
W="EXISTS { ?line ex:flag ex:yes }"
G=" { ?line ex:factory ?f ; ex:qty ?qty }"
O=" GROUP BY ?f ORDER BY ?f"
S="SUM(IF("+W+",?qty,0))"
C="COUNT(IF("+W+",?line,?missing))"
def rows(*data):
    return [tuple(integer(x) if isinstance(x,int) else x for x in row) for row in data]

CASES=(
 ("grouped","SELECT ?f ("+S+" AS ?sum) ("+C+" AS ?n)"+G+O,rows((F1,3,1),(F2,5,1)),("f","sum","n")),
 ("global","SELECT ("+S+" AS ?sum) ("+C+" AS ?n)"+G,rows((8,2)),("sum","n")),
 ("witness-only-binding","SELECT ?f (SUM(IF("+W+",1,0)) AS ?n)"+G+O,rows((F1,1),(F2,1)),("f","n")),
 ("anti","SELECT ?f (COUNT(IF(NOT "+W+",?line,?missing)) AS ?n)"+G+O,rows((F1,1),(F2,1)),("f","n")),
 ("multiple-witnesses","SELECT (SUM(IF(EXISTS { ?line ex:flag ?local },1,0)) AS ?n)"+G,rows((2,)),("n",)),
 ("unbound-input","SELECT (SUM(IF("+W+",1,0)) AS ?sum) ("+C+" AS ?n) { VALUES ?line { ex:l1 UNDEF } }",rows((2,1)),("sum","n")),
 ("companion-distinct","SELECT ?f ("+S+" AS ?sum) ("+C+" AS ?n) (COUNT(DISTINCT *) AS ?d) (COUNT(DISTINCT ?line) AS ?u) { ?line ex:factory ?f ; ex:qty ?qty VALUES ?copy { 1 1 2 } }"+O,rows((F1,9,3,4,2),(F2,15,3,4,2)),("f","sum","n","d","u")),
 ("empty-global","SELECT (SUM(IF("+W+",?qty,0)) AS ?sum) ("+C+" AS ?n) { ?line ex:absent ?qty }",rows((0,0)),("sum","n")),
 ("empty-group","SELECT ?line (SUM(IF("+W+",1,0)) AS ?sum) { ?line ex:absent ?qty } GROUP BY ?line",[],("line","sum")),
 ("count-error","SELECT (COUNT(IF(EXISTS {},?missing,1)) AS ?n) {}",rows((0,)),("n",)),
 ("sum-type-error",'SELECT (SUM(IF(EXISTS {},"bad",0)) AS ?sum) {}',rows(("",)),("sum",)),
 ("sum-unbound","SELECT (SUM(IF(EXISTS {},?missing,0)) AS ?sum) {}",rows((0,)),("sum",)),
 ("sum-mixed-unbound","SELECT (SUM(IF(EXISTS {},?x,0)) AS ?sum) { VALUES ?x { 1 UNDEF } }",rows((1,)),("sum",)),
 ("group-alias","SELECT ?k (SUM(IF(EXISTS { ?k ex:flag ex:yes },1,0)) AS ?n)"+G+" GROUP BY (?line AS ?k) ORDER BY ?k",rows(("<urn:l1>",1),("<urn:l2>",0),("<urn:l3>",1),("<urn:l4>",0)),("k","n")),
 ("group-alias-explicit-bind","SELECT ?k (SUM(IF(EXISTS { ?k ex:flag ex:yes },1,0)) AS ?n) { ?line ex:factory ?f ; ex:qty ?qty BIND(?line AS ?k) } GROUP BY ?k ORDER BY ?k",rows(("<urn:l1>",1),("<urn:l2>",0),("<urn:l3>",1),("<urn:l4>",0)),("k","n")),
 ("having","SELECT ?f (COUNT(*) AS ?n)"+G+" GROUP BY ?f HAVING("+S+" >= 5) ORDER BY ?f",rows((F2,2)),("f","n")),
 ("order","SELECT ?f (COUNT(*) AS ?n)"+G+" GROUP BY ?f ORDER BY DESC("+S+") ?f",rows((F2,2),(F1,2)),("f","n")),
 ("explicit-named","SELECT ?f (SUM(IF(EXISTS { GRAPH ex:g { ?line ex:flag ex:yes } },?qty,0)) AS ?sum)"+G+O,rows((F1,4),(F2,0)),("f","sum")),
 ("root-active","SELECT ?f ("+S+" AS ?sum) { GRAPH ex:g { ?line ex:factory ?f ; ex:qty ?qty } }"+O,rows((F1,3)),("f","sum")),
 ("named-active","SELECT ?f ?sum { GRAPH ex:g { { SELECT ?f ("+S+" AS ?sum)"+G+" GROUP BY ?f } } }",rows((F1,4)),("f","sum")),
 ("variable-active","SELECT ?f ?sum { GRAPH ?g { { SELECT ?f ("+S+" AS ?sum)"+G+" GROUP BY ?f } } }",rows((F1,4)),("f","sum")),
 ("explicit-active-control","SELECT ?f ?sum { GRAPH ex:g { { SELECT ?f (SUM(IF(EXISTS { GRAPH ex:g { ?line ex:flag ex:yes } },?qty,0)) AS ?sum)"+G+" GROUP BY ?f } } }",rows((F1,4)),("f","sum")),
 ("blank-default","SELECT ?f (COUNT(IF(EXISTS { ?b ex:flag ex:yes },?b,?missing)) AS ?n) { ?b ex:blankFactory ?f } GROUP BY ?f",rows((F1,1)),("f","n")),
 ("blank-cross","SELECT ?f (COUNT(IF(EXISTS { GRAPH ex:g { ?b ex:flag ex:yes } },?b,?missing)) AS ?n) { ?b ex:blankFactory ?f } GROUP BY ?f",rows((F1,0)),("f","n")),
 ("blank-root-active","SELECT ?f (COUNT(IF(EXISTS { ?b ex:flag ex:yes },?b,?missing)) AS ?n) { GRAPH ex:g { ?b ex:blankFactory ?f } } GROUP BY ?f",rows((F1,0)),("f","n")),
)

def reference_rows(raw,columns):
    obj=json.loads(raw);assert tuple(obj["head"]["vars"])==columns,obj["head"]
    out=[]
    for row in obj["results"]["bindings"]:
        assert set(row)<=set(columns),row
        values=[]
        for c in columns:
            t=row.get(c)
            if t is None:values.append("")
            elif t["type"]=="uri":values.append("<"+t["value"]+">")
            else:
                assert t["type"] in ("literal","typed-literal") and t["datatype"]==NS+"integer",t
                assert str(int(t["value"]))==t["value"],t
                values.append(integer(int(t["value"])))
        out.append(tuple(values))
    return out

def native_rows(raw,columns):
    # A singleton projected unbound field is a single blank TSV line,
    # not an empty result sequence.
    return [tuple(line.split("\t")) for line in raw.splitlines()]

def qualify(cli,jena):
    with TemporaryDirectory(prefix="triplebit-conditional-aggregate-exists-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb";named=w/"named.nt";gn=w/"named.tb"
        nt.write_text(DATA);named.write_text(NAMED);run(cli,"build",nt,db);run(cli,"build",named,gn)
        exact_jena=0
        ref_differences=0
        jena_version=run(jena/"riot","--version").stdout.strip() if jena else None
        if jena:
            print(jena_version,flush=True)
            # Separate graph-source snapshots have different blank scopes.
            # Give their source blank labels distinct identities in a single
            # external TriG serialization as required by that import model.
            trig=w/"graph.trig";trig.write_text("{ "+DATA.replace("_:same","_:default_same")+" }\n<urn:g> { "+NAMED.replace("_:same","_:named_same")+" }\n")
            tdb=w/"tdb";tdb.mkdir();run(jena/"tdb2.tdbloader","--loc",tdb,trig)
        for label,query,expected,columns in CASES:
            q=w/"query.rq";q.write_text(PREFIX+query)
            for mode in ((),("--memory-mib","1")):
                actual=native_rows(run(cli,"query",db,q,"--named-graph","<urn:g>",gn,*mode).stdout,columns)
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=reference_rows(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,columns)
                if label in ("sum-unbound","sum-mixed-unbound") and actual!=expected:
                    # Existing ordinary SUM skips an unbound expression input.
                    # Prior native SUM(?missing), SUM(?x) with mixed UNDEF,
                    # and the BIND rewrite return the same values as this new
                    # conditional path; Jena 5.4 leaves the aggregate unbound.
                    assert jena_version=="Apache Jena RIOT version 5.4.0" and actual==rows(("",)),(
                        label,jena_version,actual,expected)
                    ref_differences+=1
                    print(f"{label}: inherited native SUM error-policy difference: Jena unbound, native {expected}",flush=True)
                elif label=="group-alias" and actual!=expected:
                    # W3C GROUP BY (expr AS ?key) is equivalent to BIND
                    # followed by GROUP BY ?key. Explicit control must match
                    # both native readers and Jena; only this pinned shorthand
                    # reference result differs, with all witness counts one.
                    assert jena_version=="Apache Jena RIOT version 5.4.0" and actual==rows(
                        ("<urn:l1>",1),("<urn:l2>",1),("<urn:l3>",1),("<urn:l4>",1)),(
                        label,jena_version,actual,expected)
                    ref_differences+=1
                    print("group-alias: pinned Jena GROUP alias witness difference: 1,1,1,1 vs 1,0,1,0",flush=True)
                else:
                    assert actual==expected,(label,"Jena",actual,expected)
                    exact_jena+=1
            print(label+": native exact",flush=True)
        print(f"{len(CASES)} exact ordered rows per eager/disk reader; "+(f"Jena {exact_jena} exact, {ref_differences} documented differences" if jena else "explicit oracle only"),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("triplebit",type=Path);ap.add_argument("--jena-bin",type=Path);a=ap.parse_args()
    qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None)

if __name__=="__main__":main()
