"""Restricted grouped ORDER EXISTS: exact independent result sequences.

Uses local native eager/disk and optionally pinned local Jena TDB2; no
timings. Plain triple/GRAPH witnesses use only group keys, SELECT aliases
or constants; local/member variables remain outside the grouped profile.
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
<urn:b> <urn:q> <urn:w> .
<urn:c> <urn:q> <urn:w> .
<urn:count> <urn:number> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .
"""
NAMED="""<urn:a> <urn:p> <urn:x> .
<urn:b> <urn:p> <urn:x> .
<urn:a> <urn:q> <urn:w> .
"""
PREFIX="PREFIX ex: <urn:> "
W="EXISTS { ?s ex:q ex:w }"
G=" { ?s ex:p ?v } GROUP BY ?s"
Q="SELECT ?s (COUNT(*) AS ?n)"+G
NS="http://www.w3.org/2001/XMLSchema#"
def integer(n):return f'"{n}"^^<{NS}integer>'
TRUE=f'"true"^^<{NS}boolean>'
FALSE=f'"false"^^<{NS}boolean>'
A,B,C="<urn:a>","<urn:b>","<urn:c>"
def rows(*values):return [(v,) for v in values]
def counts(*pairs):return [(s,integer(n)) for s,n in pairs]
POS=counts((B,1),(C,1),(A,2))
NEG=counts((A,2),(B,1),(C,1))
CASES=(
 ("desc",Q+" ORDER BY DESC("+W+") ?s",POS,("s","n")),
 ("asc-not",Q+" ORDER BY ASC(NOT "+W+") ?s",POS,("s","n")),
 ("aggregate-formula",Q+" ORDER BY IF("+W+",0,COUNT(*)) ?s",POS,("s","n")),
 ("aggregate-alias",Q+" ORDER BY DESC(EXISTS { ex:count ex:number ?n }) DESC(?s)",counts((A,2),(C,1),(B,1)),("s","n")),
 ("prior-alias","SELECT ?s (?s AS ?k)"+G+" ORDER BY DESC(EXISTS { ?k ex:q ex:w }) ?s",[(B,B),(C,C),(A,A)],("s","k")),
 ("grouped-projection","SELECT ?s ("+W+" AS ?has)"+G+" ORDER BY DESC("+W+") ?s",[(B,TRUE),(C,TRUE),(A,FALSE)],("s","has")),
 ("having",Q+" HAVING(COUNT(*)=1) ORDER BY DESC("+W+") ?s",counts((B,1),(C,1)),("s","n")),
 ("having-exists",Q+" HAVING(EXISTS { ?s ex:q ?local }) ORDER BY ASC("+W+") DESC(?s)",counts((C,1),(B,1)),("s","n")),
 ("trailing-group-key",Q+" ORDER BY DESC("+W+") ?s VALUES ?s { ex:a ex:b ex:b }",counts((B,1),(B,1),(A,2)),("s","n")),
 ("distinct-slice","SELECT DISTINCT ?s { ?s ex:p ?v } GROUP BY ?s ?v ORDER BY DESC("+W+") ?s LIMIT 2 OFFSET 1",rows(C,A),("s",)),
 ("unbound","SELECT ?s (COUNT(*) AS ?n) { VALUES ?s { ex:a ex:b UNDEF } } GROUP BY ?s ORDER BY DESC("+W+") ?s",counts(("",1),(B,1),(A,1)),("s","n")),
 ("empty-implicit","SELECT (COUNT(*) AS ?n) { ?s ex:absent ?v } ORDER BY EXISTS { ex:b ex:q ex:w }",[(integer(0),)],("n",)),
 ("empty-explicit","SELECT (COUNT(*) AS ?n) { ?s ex:absent ?v } GROUP BY ?s ORDER BY EXISTS {}",[],("n",)),
 ("key-alias","SELECT ?key { ?s ex:p ?v } GROUP BY (?s AS ?key) ORDER BY DESC(EXISTS { ?key ex:q ex:w }) ?key",rows(B,C,A),("key",)),
 ("short-circuit",Q+" ORDER BY IF(false,"+W+",0) ?s",NEG,("s","n")),
 ("named",Q+" ORDER BY DESC(EXISTS { GRAPH ex:g { ?s ex:q ex:w } }) ?s",NEG,("s","n")),
 ("root-active","SELECT ?s { GRAPH ex:g { ?s ex:p ?v } } GROUP BY ?s ORDER BY DESC("+W+") ?s",rows(B,A),("s",)),
 ("named-active","SELECT ?s ?n { GRAPH ex:g { { "+Q+" ORDER BY DESC("+W+") ?s LIMIT 1 } } }",counts((A,1)),("s","n")),
 ("variable-active","SELECT ?s ?n { GRAPH ?g { { "+Q+" ORDER BY DESC("+W+") ?s LIMIT 1 } } }",counts((A,1)),("s","n")),
 ("explicit-control","SELECT ?s ?n { GRAPH ex:g { { "+Q+" ORDER BY DESC(EXISTS { GRAPH ex:g { ?s ex:q ex:w } }) ?s LIMIT 1 } } }",counts((A,1)),("s","n")),
 ("alias-control","SELECT ?s ?n { GRAPH ex:g { { SELECT ?s (COUNT(*) AS ?n) ("+W+" AS ?has)"+G+" ORDER BY DESC(?has) ?s LIMIT 1 } } }",counts((A,1)),("s","n")),
 ("missing-named",Q+" ORDER BY DESC(EXISTS { GRAPH ex:missing { ?s ex:q ex:w } }) ?s",NEG,("s","n")),
 ("group-graph-key","SELECT ?s ?g { VALUES ?g { ex:g ex:missing } ?s ex:p ?v } GROUP BY ?s ?g ORDER BY DESC(EXISTS { GRAPH ?g { ?s ex:q ex:w } }) ?s ?g",[(A,"<urn:g>"),(A,"<urn:missing>"),(B,"<urn:g>"),(B,"<urn:missing>"),(C,"<urn:g>"),(C,"<urn:missing>")],("s","g")),
)

def reference_rows(raw,columns):
    obj=json.loads(raw);assert tuple(obj["head"]["vars"])==columns,obj["head"]
    data=[]
    for row in obj["results"]["bindings"]:
        assert set(row)<=set(columns),row
        out=[]
        for c in columns:
            t=row.get(c)
            if t is None:out.append("")
            elif t["type"]=="uri":out.append("<"+t["value"]+">")
            else:
                assert t["type"] in ("literal","typed-literal"),t
                assert (t["datatype"],t["value"]) in ((NS+"boolean","true"),(NS+"boolean","false")) or (
                    t["datatype"]==NS+"integer" and str(int(t["value"]))==t["value"]),t
                out.append('"'+t["value"]+'"^^<'+t["datatype"]+'>')
        data.append(tuple(out))
    return data

def qualify(cli,jena):
    with TemporaryDirectory(prefix="triplebit-grouped-order-exists-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb";named=w/"named.nt";gn=w/"named.tb";nt.write_text(DATA);named.write_text(NAMED)
        run(cli,"build",nt,db);run(cli,"build",named,gn)
        exact_jena=0
        ref_differences=0
        jena_version=run(jena/"riot","--version").stdout.strip() if jena else None
        if jena:
            print(jena_version,flush=True)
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
                if label in ("named-active","variable-active") and actual!=expected:
                    # Known active-graph ORDER/LIMIT reference behavior:
                    # Jena 5.4 uses the default graph witness b instead of
                    # the active named graph witness a. Keep independent
                    # native expected a exact; explicit GRAPH and projected
                    # alias controls below must still be exact on Jena.
                    assert jena_version=="Apache Jena RIOT version 5.4.0" and actual==counts((B,1)),(
                        label,jena_version,actual,expected)
                    ref_differences+=1
                    print(f"{label}: pinned Jena active-graph ORDER/LIMIT divergence: got b/1, expected a/1",flush=True)
                else:
                    assert actual==expected,(label,"Jena",actual,expected)
                    exact_jena+=1
            print(label+": native exact",flush=True)
        print(f"{len(CASES)} exact ordered rows in eager/disk; "+(f"Jena {exact_jena} exact, {ref_differences} documented differences" if jena else "explicit oracle only"),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("triplebit",type=Path);ap.add_argument("--jena-bin",type=Path);a=ap.parse_args()
    qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None)

if __name__=="__main__":main()
