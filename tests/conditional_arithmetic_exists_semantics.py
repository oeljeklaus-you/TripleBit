"""Independent exact typed arithmetic-branch COUNT/SUM(IF(EXISTS)) qualification."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from lubm import run
from http_service import serving

NS = "http://www.w3.org/2001/XMLSchema#"
PREFIX = "PREFIX ex: <urn:> PREFIX xsd: <" + NS + "> "
DEFAULT = "<urn:c> <urn:sent> <urn:cross-graph-decoy> .\n"
SHIPPING = """<urn:a> <urn:sent> <urn:w1> .
<urn:a> <urn:sent> <urn:w2> .
<urn:b> <urn:sent> <urn:w3> .
<urn:d> <urn:sent> <urn:w4> .
<urn:f> <urn:sent> <urn:w5> .
"""
V = """VALUES (?g ?line ?qty ?price) {
 (ex:g1 ex:a 2 3) (ex:g1 ex:a 2 3) (ex:g1 ex:b 3 2)
 (ex:g1 ex:c 5 7) (ex:g1 ex:d 4 2)
 (ex:g2 ex:e 2 10) (ex:g2 ex:f 2 5)
}"""
W = "EXISTS { GRAPH ex:shipping { ?line ex:sent ?local } }"
E = f"IF({W},?qty*?price,0)"
ORDER = " GROUP BY ?g ORDER BY ?g"

def uri(value):
    return ("uri", value, "", "")

def lit(value, datatype="integer"):
    return ("literal", str(value), NS + datatype, "")

UNBOUND = ("unbound", "", "", "")
G1, G2 = uri("urn:g1"), uri("urn:g2")

def typed(rows):
    return [tuple(lit(c) if isinstance(c,int) else c for c in row) for row in rows]

def result(raw, columns):
    obj = json.loads(raw)
    assert tuple(obj["head"]["vars"]) == columns, obj["head"]
    out = []
    for row in obj["results"]["bindings"]:
        assert set(row) <= set(columns), row
        values = []
        for c in columns:
            t = row.get(c)
            if t is None:
                values.append(UNBOUND)
            else:
                ty = "literal" if t["type"] == "typed-literal" else t["type"]
                values.append((ty,t["value"],t.get("datatype",""),t.get("xml:lang","")))
        out.append(tuple(values))
    return out

CASES = (
    ("grouped monetary",f"SELECT ?g (SUM({E}) AS ?s) (SUM(DISTINCT {E}) AS ?ds) (COUNT({E}) AS ?n) "
     f"(COUNT(DISTINCT {E}) AS ?dn) (COUNT(DISTINCT *) AS ?domain) {{ {V} }}"+ORDER,
     ("g","s","ds","n","dn","domain"),typed([(G1,26,14,5,3,4),(G2,10,10,2,2,2)])),
    ("explicit BIND rewrite",f"SELECT ?g (SUM(?v) AS ?s) (SUM(DISTINCT ?v) AS ?ds) (COUNT(?v) AS ?n) "
     f"(COUNT(DISTINCT ?v) AS ?dn) {{ {V} BIND({E} AS ?v) }}"+ORDER,
     ("g","s","ds","n","dn"),typed([(G1,26,14,5,3),(G2,10,10,2,2)])),
    ("original DISTINCT star domain",f"SELECT ?g (COUNT(DISTINCT*) AS ?domain) {{ {V} }}"+ORDER,
     ("g","domain"),typed([(G1,4),(G2,2)])),
    ("global monetary",f"SELECT (SUM({E}) AS ?s) (SUM(DISTINCT {E}) AS ?d) {{ {V} }}",
     ("s","d"),typed([(36,24)])),
    ("anti witness",f"SELECT ?g (SUM(IF(NOT {W},?qty*?price,0)) AS ?s) {{ {V} }}"+ORDER,
     ("g","s"),typed([(G1,35),(G2,20)])),
    ("default graph decoy",f"SELECT ?g (SUM(IF(EXISTS {{ ?line ex:sent ?local }},?qty*?price,0)) AS ?s) {{ {V} }}"+ORDER,
     ("g","s"),typed([(G1,35),(G2,0)])),
    ("named active",f"SELECT ?g ?s {{ GRAPH ex:shipping {{ {{ SELECT ?g (SUM(IF(EXISTS {{ ?line ex:sent ?local }},?qty*?price,0)) AS ?s) {{ {V} }} GROUP BY ?g }} }} }} ORDER BY ?g",
     ("g","s"),typed([(G1,26),(G2,10)])),
    ("hidden HAVING",f"SELECT ?g (COUNT(*) AS ?n) {{ {V} }} GROUP BY ?g HAVING (SUM({E}) > 20) ORDER BY ?g",
     ("g","n"),typed([(G1,5)])),
    ("hidden ORDER",f"SELECT ?g (COUNT(*) AS ?n) {{ {V} }} GROUP BY ?g ORDER BY SUM(DISTINCT {E}) ?g",
     ("g","n"),typed([(G2,2),(G1,5)])),
    ("operator tree","SELECT (SUM(IF(EXISTS {},(3+2)*4-1,0)) AS ?s) {}",
     ("s",),typed([(19,)])),
    ("decimal multiply","SELECT (SUM(IF(EXISTS {},1.5*3,0)) AS ?s) {}",
     ("s",),[(lit("4.5","decimal"),)]),
    ("decimal divide","SELECT (SUM(IF(EXISTS {},3/2,0)) AS ?s) {}",
     ("s",),[(lit("1.5","decimal"),)]),
    ("selected UNDEF","SELECT (COUNT(IF(EXISTS {},?x*2,0)) AS ?n) (SUM(IF(EXISTS {},?x*2,0)) AS ?s) { VALUES ?x { 2 UNDEF 3 } }",
     ("n","s"),typed([(2,UNBOUND)])),
    ("selected wrong type","SELECT (COUNT(DISTINCT IF(EXISTS {},?x*2,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?x*2,0)) AS ?s) { VALUES ?x { 2 \"bad\" 2 } }",
     ("n","s"),typed([(1,UNBOUND)])),
    ("selected divide zero","SELECT (COUNT(IF(EXISTS {},1/?x,0)) AS ?n) (SUM(IF(EXISTS {},1/?x,0)) AS ?s) { VALUES ?x { 0 2 } }",
     ("n","s"),typed([(1,UNBOUND)])),
    ("unselected errors","SELECT (SUM(IF(EXISTS {},6*2,1/0)) AS ?s) (SUM(IF(NOT EXISTS {},?missing*2,8-1)) AS ?t) {}",
     ("s","t"),typed([(12,7)])),
    ("distinct computed lexical","SELECT (COUNT(DISTINCT IF(EXISTS {},?v*1,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v*1,0)) AS ?s) { VALUES ?v { \"02\"^^xsd:integer \"2\"^^xsd:integer } }",
     ("n","s"),typed([(1,2)])),
    ("distinct term unchanged","SELECT (COUNT(DISTINCT IF(EXISTS {},?v,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { VALUES ?v { \"02\"^^xsd:integer \"2\"^^xsd:integer } }",
     ("n","s"),typed([(2,4)])),
    ("empty implicit","SELECT (SUM(DISTINCT IF(EXISTS {},?x*2,0)) AS ?s) { ?x ex:absent ?y }",
     ("s",),typed([(0,)])),
    ("empty explicit","SELECT ?x (SUM(IF(EXISTS {},?x*2,0)) AS ?s) { ?x ex:absent ?y } GROUP BY ?x",
     ("x","s"),[]),
    ("group alias","SELECT ?k (SUM(IF(EXISTS {},?k*2,0)) AS ?s) { VALUES ?v { 1 2 } } GROUP BY (?v+1 AS ?k) ORDER BY ?k",
     ("k","s"),typed([(2,4),(3,6)])),
    ("group alias explicit BIND","SELECT ?k (SUM(IF(EXISTS {},?k*2,0)) AS ?s) { VALUES ?v { 1 2 } BIND(?v+1 AS ?k) } GROUP BY ?k ORDER BY ?k",
     ("k","s"),typed([(2,4),(3,6)])),
)

def qualify(cli, jena, http=False):
    with TemporaryDirectory(prefix="tb-conditional-arithmetic-") as tmp, ExitStack() as stack:
        w = Path(tmp)
        nt, named, db, gn = (w/name for name in ("default.nt","shipping.nt","default.tb","shipping.tb"))
        nt.write_text(DEFAULT); named.write_text(SHIPPING)
        run(cli,"build",nt,db); run(cli,"build",named,gn)
        if jena:
            trig=w/"data.trig"; trig.write_text("{ "+DEFAULT+" }\n<urn:shipping> { "+SHIPPING+" }\n")
            tdb=w/"tdb";tdb.mkdir()
            run(jena/"tdb2.tdbloader","--loc",tdb,trig)
        urls=[]
        if http:
            dataset=w/"managed";update=w/"fixture.ru"
            update.write_text("INSERT DATA { "+DEFAULT+" GRAPH <urn:shipping> { "+SHIPPING+" } }")
            run(cli,"dataset-create",dataset);run(cli,"dataset-update",dataset,update)
            urls=[stack.enter_context(serving(cli,dataset,False,dataset=True,dataset_disk_reads=disk))
                  for disk in (False,True)]
        exact_jena=0; jena_divergences=0
        for label,text,columns,expected in CASES:
            text=PREFIX+text
            q=w/"query.rq";q.write_text(text)
            for mode in ((),("--memory-mib","1")):
                actual=result(run(cli,"query",db,q,"--named-graph","<urn:shipping>",gn,"--format","json",*mode).stdout,columns)
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=result(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,columns)
                if label=="group alias":
                    # Jena 5.4.0 direct GROUP BY expression alias loses the
                    # alias inside this aggregate argument. SPARQL 1.1 §11.2
                    # defines GROUP BY (expr AS ?k) as pre-BIND then GROUP BY
                    # ?k. Pin the observed divergence, and independently
                    # require the explicit BIND rewrite to match both engines.
                    assert actual==typed([(2,UNBOUND),(3,UNBOUND)]),(label,"Jena changed divergence",actual)
                    jena_divergences+=1
                    print(label+": pinned Jena 5.4.0 direct alias divergence (unbound aggregate)",flush=True)
                else:
                    assert actual==expected,(label,"Jena",actual,expected)
                    exact_jena+=1
            for url in urls:
                request=Request(url+"/v1/sparql",data=text.encode(),headers={"Content-Type":"application/sparql-query",
                    "Accept":"application/sparql-results+json"})
                with urlopen(request,timeout=20) as response:
                    actual=result(response.read(),columns)
                assert actual==expected,(label,"HTTP",actual,expected)
            print(label+": exact",flush=True)
        print(f"{len(CASES)} exact typed native eager/disk cases"+
              (f"; Jena exact {exact_jena}, pinned divergences {jena_divergences}" if jena else "")+
              ("; HTTP eager/disk all exact" if http else ""),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("triplebit",type=Path);p.add_argument("--jena-bin",type=Path);p.add_argument("--http",action="store_true")
    a=p.parse_args();qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None,a.http)
