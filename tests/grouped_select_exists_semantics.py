"""Narrow grouped SELECT EXISTS projection: independent typed row oracle.

Pinned local Jena comparison, no timings or external dataset. The first
profile allows only constants, group keys and earlier SELECT aliases in
plain triple/GRAPH witnesses; missing members and inner-only variables
remain rejected rather than silently broadening grouping semantics.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

DATA="""<urn:a> <urn:p> <urn:x> .
<urn:a> <urn:p> <urn:y> .
<urn:b> <urn:p> <urn:x> .
<urn:a> <urn:q> <urn:w> .
<urn:count> <urn:number> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .
"""
NAMED="""<urn:a> <urn:p> <urn:x> .
<urn:b> <urn:p> <urn:x> .
<urn:b> <urn:q> <urn:w> .
"""
PREFIX="PREFIX ex: <urn:> "
W="EXISTS { ?s ex:q ex:w }"
G=" { ?s ex:p ?v } GROUP BY ?s"
O=" ORDER BY ?s"
NS="http://www.w3.org/2001/XMLSchema#"
def integer(n):return f'"{n}"^^<{NS}integer>'
TRUE=f'"true"^^<{NS}boolean>'
FALSE=f'"false"^^<{NS}boolean>'
A,B="<urn:a>","<urn:b>"
CASES=(
 ("group-key","SELECT ?s (COUNT(*) AS ?n) ("+W+" AS ?f)"+G+O,[(A,integer(2),TRUE),(B,integer(1),FALSE)],("s","n","f")),
 ("anti","SELECT ?s (NOT "+W+" AS ?f)"+G+O,[(A,FALSE),(B,TRUE)],("s","f")),
 ("aggregate-formula","SELECT ?s (IF("+W+",COUNT(*),0) AS ?n)"+G+O,[(A,integer(2)),(B,integer(0))],("s","n")),
 ("aggregate-alias","SELECT ?s (COUNT(*) AS ?n) (EXISTS { ex:count ex:number ?n } AS ?f)"+G+O,[(A,integer(2),TRUE),(B,integer(1),FALSE)],("s","n","f")),
 ("prior-alias","SELECT ?s (?s AS ?k) (EXISTS { ?k ex:q ex:w } AS ?f)"+G+O,[(A,A,TRUE),(B,B,FALSE)],("s","k","f")),
 ("having","SELECT ?s (COUNT(*) AS ?n) ("+W+" AS ?f)"+G+" HAVING(COUNT(*)=1)"+O,[(B,integer(1),FALSE)],("s","n","f")),
 ("having-exists","SELECT ?s ("+W+" AS ?f)"+G+" HAVING(EXISTS { ?s ex:q ?local })"+O,[(A,TRUE)],("s","f")),
 ("trailing-group-key","SELECT ?s ("+W+" AS ?f)"+G+O+" VALUES ?s { ex:a ex:a ex:b }",[(A,TRUE),(A,TRUE),(B,FALSE)],("s","f")),
 ("distinct-slice","SELECT DISTINCT ?s ("+W+" AS ?f)"+G+" ORDER BY DESC(?f) ?s LIMIT 1 OFFSET 1 VALUES ?s { ex:a ex:a ex:b }",[(B,FALSE)],("s","f")),
 ("unbound","SELECT ?s (COUNT(*) AS ?n) ("+W+" AS ?f) { VALUES ?s { ex:b UNDEF } } GROUP BY ?s"+O,[("",integer(1),TRUE),(B,integer(1),FALSE)],("s","n","f")),
 ("empty-implicit","SELECT (COUNT(*) AS ?n) (EXISTS { ex:a ex:q ex:w } AS ?f) { ?s ex:absent ?v }",[(integer(0),TRUE)],("n","f")),
 ("unit-implicit","SELECT (EXISTS {} AS ?f) (COUNT(*) AS ?n) {}",[(TRUE,integer(1))],("f","n")),
 ("empty-explicit","SELECT (EXISTS { ex:a ex:q ex:w } AS ?f) (COUNT(*) AS ?n) { ?s ex:absent ?v } GROUP BY ?s",[],("f","n")),
 ("key-alias","SELECT ?key (EXISTS { ?key ex:q ex:w } AS ?f) { ?s ex:p ?v } GROUP BY (?s AS ?key) ORDER BY ?key",[(A,TRUE),(B,FALSE)],("key","f")),
 ("short-circuit","SELECT ?s (true || "+W+" AS ?f)"+G+O,[(A,TRUE),(B,TRUE)],("s","f")),
 ("expression-error","SELECT ?s (IF(true,1/0,"+W+") AS ?f)"+G+O,[(A,""),(B,"")],("s","f")),
 ("named","SELECT ?s (EXISTS { GRAPH ex:g { ?s ex:q ex:w } } AS ?f)"+G+O,[(A,FALSE),(B,TRUE)],("s","f")),
 ("root-active","SELECT ?s ("+W+" AS ?f) { GRAPH ex:g { ?s ex:p ?v } } GROUP BY ?s"+O,[(A,TRUE),(B,FALSE)],("s","f")),
 ("named-active","SELECT ?s ?f { GRAPH ex:g { { SELECT ?s ("+W+" AS ?f)"+G+" } } }"+O,[(A,FALSE),(B,TRUE)],("s","f")),
 ("variable-active","SELECT ?s ?f { GRAPH ?g { { SELECT ?s ("+W+" AS ?f)"+G+" } } }"+O,[(A,FALSE),(B,TRUE)],("s","f")),
 ("nested-explicit","SELECT ?s ?f { GRAPH ex:g { { SELECT ?s (EXISTS { GRAPH ex:g { ?s ex:q ex:w } } AS ?f)"+G+" } } }"+O,[(A,FALSE),(B,TRUE)],("s","f")),
 ("missing-named","SELECT ?s (EXISTS { GRAPH ex:missing { ?s ex:q ex:w } } AS ?f)"+G+O,[(A,FALSE),(B,FALSE)],("s","f")),
 ("grouped-graph-key","SELECT ?s ?g (EXISTS { GRAPH ?g { ?s ex:q ex:w } } AS ?f) { VALUES ?g { ex:g ex:missing } ?s ex:p ?v } GROUP BY ?s ?g ORDER BY ?s ?g",[(A,"<urn:g>",FALSE),(A,"<urn:missing>",FALSE),(B,"<urn:g>",TRUE),(B,"<urn:missing>",FALSE)],("s","g","f")),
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
    with TemporaryDirectory(prefix="triplebit-grouped-select-exists-") as temp:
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
