"""SPARQL 1.1 SUM expression errors: independently specified exact row oracle."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run

NS="http://www.w3.org/2001/XMLSchema#"
DATA="""<urn:a> <urn:witness> <urn:yes> .
<urn:a> <urn:p> <urn:x> .
<urn:b> <urn:p> <urn:x> .
<urn:a> <urn:n> "2"^^<http://www.w3.org/2001/XMLSchema#integer> .
"""
def number(x,kind="integer"):
    return f'"{x}"^^<{NS}{kind}>'
def case(label,q,columns,rows):
    return label,q,tuple(columns.split()),rows
def tri(label,body,expected,expr="?v"):
    return case(label,f"SELECT (SUM({expr}) AS ?sum) (COUNT({expr}) AS ?n) (COUNT(*) AS ?all) {{ {body} }}","sum n all",[expected])
def ints(*xs):
    return tuple("" if x is None else number(x) for x in xs)

CASES=[
    tri("empty-implicit","?s <urn:absent> ?v",ints(0,0,0)),
    case("empty-explicit","SELECT ?s (SUM(?v) AS ?sum) { ?s <urn:absent> ?v } GROUP BY ?s ORDER BY ?s","s sum",[]),
    tri("only-unbound","VALUES ?v { UNDEF }",ints(None,0,1)),
    tri("early-unbound","VALUES ?v { UNDEF 1 2 }",ints(None,2,3)),
    tri("late-unbound","VALUES ?v { 1 2 UNDEF }",ints(None,2,3)),
    tri("only-nonnumeric","VALUES ?v { \"bad\" }",ints(None,1,1)),
    tri("valid-numeric","VALUES ?v { 1 2.5 -1 }",(number("2.5","decimal"),number(3),number(3))),
    tri("binary-missing","VALUES (?x ?y) { (1 2) (UNDEF 3) (4 5) }",ints(None,2,3),expr="?x+?y"),
    tri("binary-invalid","VALUES (?x ?y) { (1 2) (\"bad\" 3) (4 5) }",ints(None,2,3),expr="?x+?y"),
    tri("division-error","VALUES (?x ?y) { (2 1) (2 0) (4 2) }",ints(None,2,3),expr="?x/?y"),
    tri("optional-unbound","?s <urn:p> <urn:x> OPTIONAL { ?s <urn:n> ?v }",ints(None,1,2)),
    case("distinct-only","SELECT (SUM(DISTINCT ?v) AS ?sum) { VALUES ?v { 1 UNDEF 1 } }","sum",[("",)]),
    case("distinct-companions","SELECT (SUM(DISTINCT ?v) AS ?sum) (COUNT(DISTINCT ?v) AS ?n) (COUNT(*) AS ?all) { VALUES ?v { 1 UNDEF 1 2 } }","sum n all",[ints(None,2,4)]),
    case("distinct-valid","SELECT (SUM(DISTINCT ?v) AS ?sum) (COUNT(DISTINCT ?v) AS ?n) { VALUES ?v { 1 2 1 2 } }","sum n",[ints(3,2)]),
    case("coalesce-error","SELECT (COALESCE(SUM(?v),99) AS ?sum) (COUNT(?v) AS ?n) { VALUES ?v { 1 UNDEF } }","sum n",[ints(99,1)]),
    case("coalesce-input","SELECT (SUM(COALESCE(?v,0)) AS ?sum) (COUNT(?v) AS ?n) { VALUES ?v { 1 UNDEF 2 } }","sum n",[ints(3,2)]),
    case("group-isolation","SELECT ?g (SUM(?v) AS ?sum) (COUNT(?v) AS ?n) { VALUES (?g ?v) { (<urn:a> 1) (<urn:a> UNDEF) (<urn:b> 2) (<urn:b> 3) } } GROUP BY ?g ORDER BY ?g","g sum n",[("<urn:a>","",number(1)),("<urn:b>",number(5),number(2))]),
    case("hidden-having","SELECT ?g (COUNT(*) AS ?n) { VALUES (?g ?v) { (<urn:a> 1) (<urn:a> UNDEF) (<urn:b> 2) (<urn:b> 3) } } GROUP BY ?g HAVING(SUM(?v)>0) ORDER BY ?g","g n",[("<urn:b>",number(2))]),
]
for pos in (0,63,64,69):
    values=["1"]*70;values[pos]="UNDEF"
    CASES.append(tri(f"term-lane-{pos}","VALUES ?v { "+" ".join(values)+" }",ints(None,69,70)))
    pairs=["(2 3)"]*70;pairs[pos]="(UNDEF 3)"
    CASES.append(tri(f"binary-lane-{pos}","VALUES (?x ?y) { "+" ".join(pairs)+" }",ints(None,69,70),expr="?x+?y"))

CONDITIONAL="IF(EXISTS { ?s <urn:witness> <urn:yes> },?v,7)"
CASES.append(case("if-exists-error",f"SELECT (SUM({CONDITIONAL}) AS ?sum) (COUNT(*) AS ?all) {{ VALUES (?s ?v) {{ (<urn:a> UNDEF) (<urn:b> 2) }} }}","sum all",[ints(None,2)]))
CASES += [
    case("distinct-paired-bind-error",f"SELECT (SUM(DISTINCT ?x) AS ?sum) (COUNT(DISTINCT ?x) AS ?n) {{ VALUES (?s ?v) {{ (<urn:a> UNDEF) (<urn:b> 2) (<urn:b> 2) }} BIND({CONDITIONAL} AS ?x) }}","sum n",[ints(None,1)]),
    case("paired-bind-error",f"SELECT (SUM(?x) AS ?sum) (COUNT(?x) AS ?n) {{ VALUES (?s ?v) {{ (<urn:a> UNDEF) (<urn:b> 2) }} BIND({CONDITIONAL} AS ?x) }}","sum n",[ints(None,1)]),
    case("if-lazy-valid","SELECT (SUM(IF(EXISTS { ?s <urn:witness> <urn:yes> },1,?v)) AS ?sum) (COUNT(*) AS ?all) { VALUES (?s ?v) { (<urn:a> UNDEF) (<urn:b> 2) } }","sum all",[ints(3,2)]),
    case("if-not-exists-error","SELECT (SUM(IF(NOT EXISTS { ?s <urn:witness> <urn:yes> },?v,0)) AS ?sum) (COUNT(*) AS ?all) { VALUES (?s ?v) { (<urn:a> 1) (<urn:b> UNDEF) } }","sum all",[ints(None,2)]),
]

def reference_rows(raw,columns):
    obj = json.loads(raw)
    assert tuple(obj["head"]["vars"]) == columns, obj["head"]
    rows=[]
    for row in obj["results"]["bindings"]:
        assert set(row) <= set(columns),row
        result=[]
        for col in columns:
            term=row.get(col)
            if term is None:result.append("")
            elif term["type"]=="uri":result.append("<"+term["value"]+">")
            else:
                assert term["type"] in ("literal","typed-literal")
                assert term["datatype"] in (NS+"integer",NS+"decimal"),term
                result.append('"'+term["value"]+'"^^<'+term["datatype"]+">")
        rows.append(tuple(result))
    return rows

def qualify(cli,jena):
    with TemporaryDirectory(prefix="triplebit-sum-errors-") as temp:
        w=Path(temp);nt=w/"data.nt";db=w/"data.tb";nt.write_text(DATA)
        run(cli,"build",nt,db)
        if jena:
            print(run(jena/"riot","--version").stdout.strip(),flush=True)
            tdb=w/"tdb";tdb.mkdir();run(jena/"tdb2.tdbloader","--loc",tdb,nt)
        for label,query,columns,expected in CASES:
            q=w/"query.rq";q.write_text(query)
            for mode in ((),("--memory-mib","1")):
                raw=run(cli,"query",db,q,*mode).stdout
                actual=[tuple(line.split("\t")) for line in raw.splitlines()]
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=reference_rows(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,columns)
                assert actual==expected,(label,"Jena",actual,expected)
            print(label+": exact",flush=True)
        print(f"{len(CASES)} exact native eager/disk and "+(f"Jena {len(CASES)} exact" if jena else "explicit oracle only"),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("binary",type=Path);p.add_argument("--jena-bin",type=Path)
    a=p.parse_args();qualify(a.binary.resolve(),a.jena_bin.resolve() if a.jena_bin else None)
