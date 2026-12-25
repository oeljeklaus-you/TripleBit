"""Ordered bag oracle for non-aggregate SELECT ORDER BY correlated EXISTS.

Exact native eager/disk row sequences and independently constructed expected
values; optionally compare pinned local Jena TDB2 JSON. No timing claims.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

PREFIX="PREFIX ex: <urn:> "
DATA="""<urn:a> <urn:p> <urn:o> .
<urn:b> <urn:p> <urn:o> .
<urn:c> <urn:p> <urn:o> .
<urn:a> <urn:q> <urn:x> .
<urn:a> <urn:q> <urn:y> .
<urn:c> <urn:q> <urn:z> .
"""
NAMED="""<urn:a> <urn:p> <urn:o> .
<urn:b> <urn:p> <urn:o> .
<urn:b> <urn:q> <urn:tag> .
"""
V="{ VALUES (?s ?i) { (ex:a 1) (ex:a 2) (ex:b 3) (ex:c 4) (UNDEF 5) } }"
W="EXISTS { ?s ex:q ?local }"
def rows(*names):return [("<urn:"+x+">" if x else "",) for x in names]
CASES=(
 ("if-numeric",f"SELECT ?s {V} ORDER BY IF({W},1,0) ?i",rows("b","a","a","c",""),("s",)),
 ("desc",f"SELECT ?s {V} ORDER BY DESC({W}) ?i",rows("a","a","c","","b"),("s",)),
 ("not-exists",f"SELECT ?s {V} ORDER BY ASC(NOT {W}) ?i",rows("a","a","c","","b"),("s",)),
 ("distinct-slice","SELECT DISTINCT ?s { VALUES ?s { ex:a ex:a ex:b ex:c } } ORDER BY IF(EXISTS { ?s ex:q ?local },1,0) ?s LIMIT 1 OFFSET 1",rows("a"),("s",)),
 ("trailing-values",f"SELECT ?s {{}} ORDER BY IF({W},1,0) ?s VALUES ?s {{ ex:a ex:b ex:c }}",rows("b","a","c"),("s",)),
 ("star-hidden",f"SELECT * {{ ?s ex:p ex:o }} ORDER BY DESC({W}) ?s",rows("a","c","b"),("s",)),
 ("short-circuit",f"SELECT ?s {{ ?s ex:p ex:o }} ORDER BY IF(false,{W},0) ?s",rows("a","b","c"),("s",)),
 ("both-expressions",f"SELECT ?s {{ ?s ex:p ex:o }} ORDER BY IF(true,IF({W},1,0),2) ?s",rows("b","a","c"),("s",)),
 ("nested-witness","SELECT ?s { ?s ex:p ex:o } ORDER BY IF(EXISTS { ?s ex:q ?local FILTER EXISTS { ?s ex:p ex:o } },1,0) ?s",rows("b","a","c"),("s",)),
 ("subquery",f"SELECT ?s {{ {{ SELECT ?s {{ ?s ex:p ex:o }} ORDER BY DESC({W}) ?s LIMIT 1 }} }}",rows("a"),("s",)),
 ("root-active",f"SELECT ?s {{ GRAPH ex:g {{ ?s ex:p ex:o }} }} ORDER BY DESC({W}) ?s",rows("a","b"),("s",)),
 ("explicit-named","SELECT ?s { ?s ex:p ex:o } ORDER BY DESC(EXISTS { GRAPH ex:g { ?s ex:q ?local } }) ?s",rows("b","a","c"),("s",)),
 ("missing-named","SELECT ?s { ?s ex:p ex:o } ORDER BY IF(EXISTS { GRAPH ex:missing { ?s ex:q ?local } },1,0) ?s",rows("a","b","c"),("s",)),
 ("subquery-active",f"SELECT ?s {{ GRAPH ex:g {{ {{ SELECT ?s {{ ?s ex:p ex:o }} ORDER BY DESC({W}) ?s LIMIT 1 }} }} }}",rows("b"),("s",)),
 ("subquery-variable-active",f"SELECT ?s {{ GRAPH ?g {{ {{ SELECT ?s {{ ?s ex:p ex:o }} ORDER BY DESC({W}) ?s LIMIT 1 }} }} }}",rows("b"),("s",)),
 ("subquery-explicit-witness","SELECT ?s { GRAPH ex:g { { SELECT ?s { ?s ex:p ex:o } ORDER BY DESC(EXISTS { GRAPH ex:g { ?s ex:q ?local } }) ?s LIMIT 1 } } }",rows("b"),("s",)),
 ("subquery-bind-witness",f"SELECT ?s {{ GRAPH ex:g {{ {{ SELECT ?s {{ ?s ex:p ex:o BIND({W} AS ?has) }} ORDER BY DESC(?has) ?s LIMIT 1 }} }} }}",rows("b"),("s",)),
 ("subquery-project-witness",f"SELECT ?s ?has {{ GRAPH ex:g {{ {{ SELECT ?s ({W} AS ?has) {{ ?s ex:p ex:o }} ORDER BY DESC(?has) ?s LIMIT 1 }} }} }}",
  [("<urn:b>",'"true"^^<http://www.w3.org/2001/XMLSchema#boolean>')],("s","has")),
)
# Pinned Jena 5.4 direct sort expression in a named-active SELECT with LIMIT
# returned the default witness (a), unlike its explicit GRAPH/alias controls.
# Independent active graph has only b as the q subject (W3C §18.6).
JENA_ACTIVE_LIMIT_DIVERGENCES={"subquery-active","subquery-variable-active"}

def reference_rows(raw,columns):
    doc=json.loads(raw);assert tuple(doc["head"]["vars"])==columns
    output=[]
    for row in doc["results"]["bindings"]:
        assert set(row)<=set(columns)
        mapped=[]
        for c in columns:
            t=row.get(c)
            if t is None:mapped.append("")
            else:
                if t["type"]=="uri":mapped.append("<"+t["value"]+">")
                else:
                    assert t["type"] in ("literal","typed-literal") and t["datatype"]=="http://www.w3.org/2001/XMLSchema#boolean",t
                    assert t["value"] in ("true","false"),t
                    mapped.append('"'+t["value"]+'"^^<'+t["datatype"]+'>')
        output.append(tuple(mapped))
    return output

def qualify(cli,jena):
    exact_jena=0;divergences=0
    jena_version=run(jena/"riot","--version").stdout.strip() if jena else None
    with TemporaryDirectory(prefix="triplebit-order-exists-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb";named=w/"named.nt";gn=w/"named.tb";nt.write_text(DATA);named.write_text(NAMED)
        run(cli,"build",nt,db);run(cli,"build",named,gn)
        if jena:
            trig=w/"graph.trig";trig.write_text("{ "+DATA+" }\n<urn:g> { "+NAMED+" }\n")
            tdb=w/"tdb";tdb.mkdir();run(jena/"tdb2.tdbloader","--loc",tdb,trig)
        for label,query,expected,columns in CASES:
            q=w/"query.rq";q.write_text(PREFIX+query)
            if jena:
                actual=reference_rows(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,columns)
                if label in JENA_ACTIVE_LIMIT_DIVERGENCES and actual!=expected:
                    assert jena_version=="Apache Jena RIOT version 5.4.0" and actual==rows("a"),(
                        label,"unexpected Jena divergence",jena_version,actual,expected)
                    divergences+=1
                    print(label+": pinned Jena named-active ORDER/LIMIT divergence (a vs independently expected b)",flush=True)
                else:
                    assert actual==expected,(label,"Jena",actual,expected)
                    exact_jena+=1
            for mode in ((),("--memory-mib","1")):
                got=run(cli,"query",db,q,"--named-graph","<urn:g>",gn,*mode).stdout
                actual=[tuple(line.split("\t")) for line in got.splitlines()]
                assert actual==expected,(label,mode,actual,expected)
            print(label+": exact",flush=True)
        print(f"{len(CASES)} exact ordered bags in eager/disk; "+(f"Jena {exact_jena} exact, {divergences} documented divergences" if jena else "explicit oracle only"))

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("triplebit",type=Path);ap.add_argument("--jena-bin",type=Path);a=ap.parse_args()
    qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None)

if __name__=="__main__":main()
