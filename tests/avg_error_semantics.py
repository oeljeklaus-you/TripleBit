"""SPARQL 1.1 AVG expression error exact typed oracle (not a timed benchmark).

The 25 cases are the fixed reference-first queries and strict 1.1 expected
rows; the old expected rows are retained to describe the intentional
compatibility distinction, not accepted by this regression.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run
from decimal import Decimal
import json,re
NS="http://www.w3.org/2001/XMLSchema#"
DATA="<urn:a> <urn:p> <urn:x> .\n<urn:b> <urn:p> <urn:x> .\n<urn:a> <urn:n> \"2\"^^<"+NS+"integer> .\n"
def lit(x,kind="integer"):return f'"{x}"^^<{NS}{kind}>'
def dec(x):return lit(x,"decimal")
U=""
def scalar(label,body,old,strict,n,all_n,expr="?v",distinct=False):
    dis="DISTINCT " if distinct else ""
    return {"label":label,"query":f"SELECT (AVG({dis}{expr}) AS ?avg) (COUNT({dis}{expr}) AS ?n) (COUNT(*) AS ?all) {{ {body} }}",
            "columns":["avg","n","all"],"old":[[old,lit(n),lit(all_n)]],"strict11":[[strict,lit(n),lit(all_n)]]}
CASES=[
 scalar("empty-implicit","?s <urn:absent> ?v",lit(0),lit(0),0,0),
 {"label":"empty-explicit","query":"SELECT ?s (AVG(?v) AS ?avg) { ?s <urn:absent> ?v } GROUP BY ?s ORDER BY ?s",
  "columns":["s","avg"],"old":[],"strict11":[]},
 scalar("only-unbound","VALUES ?v { UNDEF }",lit(0),U,0,1),
 scalar("early-unbound","VALUES ?v { UNDEF 2 4 6 }",dec("4.0"),U,3,4),
 scalar("late-unbound","VALUES ?v { 2 4 6 UNDEF }",dec("4.0"),U,3,4),
 scalar("only-unbound-distinct","VALUES ?v { UNDEF UNDEF }",lit(0),U,0,2,distinct=True),
 scalar("mixed-unbound-distinct","VALUES ?v { 2 2 4 UNDEF }",dec("3.0"),U,2,4,distinct=True),
 scalar("optional-absent","?s <urn:p> <urn:x> OPTIONAL { ?s <urn:n> ?v }",dec("2.0"),U,1,2),
 scalar("division-error","VALUES ?v { 1 0 1 }",dec("2.0"),U,2,3,expr="2/?v"),
 scalar("only-division-error","VALUES ?v { 0 }",lit(0),U,0,1,expr="2/?v"),
 scalar("nonnumeric-control",'VALUES ?v { 2 "bad" }',U,U,2,2),
 scalar("coalesce-input-control","VALUES ?v { 2 4 UNDEF }",dec("2.0"),dec("2.0"),3,3,expr="COALESCE(?v,0)"),
 scalar("valid-distinct-control","VALUES ?v { 2 2 4 }",dec("3.0"),dec("3.0"),2,3,distinct=True),
 scalar("decimal-promotion-control","VALUES ?v { 2 3.5 }",dec("2.75"),dec("2.75"),2,2),
 scalar("double-promotion-control","VALUES ?v { 1 3e0 }",lit("2.0","double"),lit("2.0","double"),2,2),
 {"label":"group-isolation","query":"SELECT ?g (AVG(?v) AS ?avg) (COUNT(?v) AS ?n) { VALUES (?g ?v) { (<urn:a> 2) (<urn:a> UNDEF) (<urn:b> 2) (<urn:b> 4) } } GROUP BY ?g ORDER BY ?g",
  "columns":["g","avg","n"],"old":[["<urn:a>",dec("2.0"),lit(1)],["<urn:b>",dec("3.0"),lit(2)]],
  "strict11":[["<urn:a>",U,lit(1)],["<urn:b>",dec("3.0"),lit(2)]]},
 {"label":"coalesce-output","query":"SELECT (COALESCE(AVG(?v),99) AS ?avg) { VALUES ?v { 2 UNDEF } }",
  "columns":["avg"],"old":[[dec("2.0")]],"strict11":[[lit(99)]]},
]
for pos in (0,63,64,69):
    values=["2"]*70;values[pos]="UNDEF"
    CASES.append(scalar(f"term-lane-{pos}","VALUES ?v { "+" ".join(values)+" }",dec("2.0"),U,69,70))
    pairs=["(2 4)"]*70;pairs[pos]="(UNDEF 4)"
    CASES.append(scalar(f"binary-lane-{pos}","VALUES (?x ?y) { "+" ".join(pairs)+" }",dec("6.0"),U,69,70,expr="?x+?y"))
assert len(CASES)==25 and len({c["label"] for c in CASES})==25

def native_rows(raw,columns):
    rows=[line.split("\t") for line in raw.decode("utf-8").splitlines()]
    assert all(len(row)==len(columns) for row in rows)
    return rows

def json_rows(raw,columns):
    obj=json.loads(raw);assert obj["head"]["vars"]==columns
    ans=[]
    for row in obj["results"]["bindings"]:
        assert set(row)<=set(columns)
        terms=[]
        for col in columns:
            t=row.get(col)
            if t is None:terms.append("")
            elif t["type"]=="uri":terms.append("<"+t["value"]+">")
            else:
                assert t["type"] in ("literal","typed-literal") and t.get("datatype") in {NS+i for i in ("integer","decimal","float","double")}
                assert not t.get("xml:lang")
                terms.append('"'+t["value"]+'"^^<'+t["datatype"]+">")
        ans.append(terms)
    return ans

NUM=re.compile(r'"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"\^\^<'+re.escape(NS)+r'(integer|decimal|float|double)>')
def typed(term):
    if term=="":return ("unbound",)
    if term.startswith("<") and term.endswith(">"):return ("uri",term)
    m=NUM.fullmatch(term);assert m is not None, "unexpected typed result"
    return (m[2],Decimal(m[1]))
def equivalent(a,b):
    # Datatypes and row multiplicities/order exact. Numeric lexical forms
    # are retained in raw ledger and compared by exact decimal value only.
    return [[typed(x) for x in row] for row in a]==[[typed(x) for x in row] for row in b]

def qualify(binary, jena=None):
    with TemporaryDirectory(prefix="triplebit-avg-errors-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb"
        nt.write_text(DATA);run(binary,"build",nt,db)
        if jena is not None:
            tdb=w/"tdb";tdb.mkdir()
            print(run(jena/"riot","--version").stdout.strip(),flush=True)
            run(jena/"tdb2.tdbloader","--loc",tdb,nt)
        for c in CASES:
            q=w/"query.rq";q.write_text(c["query"]+"\n")
            for mode in ((),("--memory-mib","1")):
                actual=native_rows(run(binary,"query",db,q,*mode).stdout.encode("utf-8"),c["columns"])
                assert equivalent(actual,c["strict11"]),(c["label"],mode,actual,c["strict11"])
            if jena is not None:
                got=json_rows(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,c["columns"])
                assert equivalent(got,c["strict11"]),(c["label"],"Jena",got,c["strict11"])
            print(c["label"]+": exact",flush=True)
        print(f"{len(CASES)} exact AVG native eager/disk cases"+(f" and {len(CASES)} Jena cases" if jena else ""),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path);p.add_argument("--jena-bin",type=Path)
    a=p.parse_args();qualify(a.binary.resolve(),a.jena_bin.resolve() if a.jena_bin else None)
