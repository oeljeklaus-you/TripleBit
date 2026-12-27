"""Exact independent multi-witness GROUP BY typed result and BIND rewrite oracle."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from lubm import run
from http_service import serving

NS="http://www.w3.org/2001/XMLSchema#"
PREFIX="PREFIX ex: <urn:> PREFIX xsd: <"+NS+"> "
DEFAULT="""<urn:o4> <urn:shipment> <urn:default-decoy> .
<urn:o2> <urn:invoice> <urn:default-decoy> .
<urn:rule> <urn:sent> "true"^^<http://www.w3.org/2001/XMLSchema#boolean> .
<urn:rule> <urn:billed> "true"^^<http://www.w3.org/2001/XMLSchema#boolean> .
_:same <urn:blank> <urn:x> .
_:same <urn:shipment> <urn:proof> .
"""
SHIP="""<urn:o1> <urn:shipment> <urn:s1> .
<urn:o1> <urn:shipment> <urn:s2> .
<urn:o2> <urn:shipment> <urn:s3> .
<urn:o3> <urn:invoice> <urn:decoy> .
_:same <urn:shipment> <urn:proof> .
"""
BILL="""<urn:o1> <urn:invoice> <urn:b1> .
<urn:o3> <urn:invoice> <urn:b2> .
<urn:o2> <urn:shipment> <urn:decoy> .
"""
V="VALUES (?order ?qty) { (ex:o1 2) (ex:o1 2) (ex:o2 3) (ex:o3 4) (ex:o4 5) (UNDEF 6) }"
S="EXISTS { GRAPH ex:ship { ?order ex:shipment ?proof } }"
B="EXISTS { GRAPH ex:bill { ?order ex:invoice ?proof } }"
KEYS=f" GROUP BY ({S} AS ?sent) ({B} AS ?billed)"
ORDER=" ORDER BY ?sent ?billed"
SEL="SELECT ?sent ?billed (COUNT(*) AS ?n) (COUNT(?order) AS ?bound) (COUNT(DISTINCT *) AS ?domain) (SUM(?qty) AS ?sum)"
COLUMNS=("sent","billed","n","bound","domain","sum")

def term(v):
    if isinstance(v,bool):return ("literal",str(v).lower(),NS+"boolean","")
    if isinstance(v,int):return ("literal",str(v),NS+"integer","")
    if v is None:return ("unbound","","","")
    return ("uri",v,"","")

def typed(*rows):
    return [tuple(term(c) for c in row) for row in rows]

TRUTH=typed((False,False,1,1,1,5),(False,True,1,1,1,4),(True,False,1,1,1,3),(True,True,3,2,2,10))
GROUPS=typed((False,False,1),(False,True,1),(True,False,1),(True,True,3))
# Every expected order derives from explicit ordering or a singleton.
CASES=(
    ("two independent axes",SEL+" {"+V+"}"+KEYS+ORDER,COLUMNS,TRUTH),
    ("two BIND equivalence",SEL+f" {{{V} BIND({S} AS ?sent) BIND({B} AS ?billed)}} GROUP BY ?sent ?billed"+ORDER,COLUMNS,TRUTH),
    ("reverse key order",SEL+f" {{{V}}} GROUP BY ({B} AS ?billed) ({S} AS ?sent)"+ORDER,COLUMNS,TRUTH),
    ("variable key",f"SELECT ?g ?sent ?billed (COUNT(*) AS ?n) {{ {V} VALUES ?g {{ ex:g1 }} }} GROUP BY ?g ({S} AS ?sent) ({B} AS ?billed) ORDER BY ?g ?sent ?billed",("g","sent","billed","n"),typed(("urn:g1",False,False,1),("urn:g1",False,True,1),("urn:g1",True,False,1),("urn:g1",True,True,3))),
    ("anti key",f"SELECT ?sent ?unbilled (COUNT(*) AS ?n) {{ {V} }} GROUP BY ({S} AS ?sent) (NOT {B} AS ?unbilled) ORDER BY ?sent ?unbilled",("sent","unbilled","n"),typed((False,False,1),(False,True,1),(True,False,3),(True,True,1))),
    ("empty explicit",f"SELECT ?sent ?billed (COUNT(*) AS ?n) {{ {V} FILTER(false) }}"+KEYS+ORDER,("sent","billed","n"),[]),
    ("postgroup HAVING",f"SELECT ?sent ?billed (COUNT(*) AS ?n) {{ {V} }}"+KEYS+" HAVING (?sent && ?billed)"+ORDER,("sent","billed","n"),typed((True,True,3))),
    ("postgroup SELECT witness",f"SELECT ?sent ?billed (EXISTS {{ ex:rule ex:sent ?sent ; ex:billed ?billed }} AS ?both) (COUNT(*) AS ?n) {{ {V} }}"+KEYS+ORDER,("sent","billed","both","n"),typed((False,False,False,1),(False,True,False,1),(True,False,False,1),(True,True,True,3))),
    ("postgroup ORDER witness",f"SELECT ?sent ?billed (COUNT(*) AS ?n) {{ {V} }}"+KEYS+" ORDER BY DESC(EXISTS { ex:rule ex:sent ?sent ; ex:billed ?billed }) ?sent ?billed",("sent","billed","n"),typed((True,True,3),(False,False,1),(False,True,1),(True,False,1))),
    ("four axes cap",f"SELECT ?sent ?billed ?defaultSent ?defaultBill (COUNT(*) AS ?n) {{ VALUES ?order {{ ex:o1 }} }}"+KEYS+" (EXISTS { ?order ex:shipment ?proof } AS ?defaultSent) (NOT EXISTS { ?order ex:invoice ?proof } AS ?defaultBill)",("sent","billed","defaultSent","defaultBill","n"),typed((True,True,False,True,1))),
    ("arithmetic aggregate companion",f"SELECT ?sent ?billed (SUM(IF({S},?qty*2,0)) AS ?value) {{{V}}}"+KEYS+ORDER,("sent","billed","value"),typed((False,False,0),(False,True,0),(True,False,6),(True,True,20))),
    ("blank scope",f"SELECT ?local ?cross (COUNT(*) AS ?n) {{ ?order ex:blank ex:x }} GROUP BY (EXISTS {{ ?order ex:shipment ?proof }} AS ?local) ({S} AS ?cross)",("local","cross","n"),typed((True,False,1))),
    ("default graph witness",f"SELECT ?defaultSent ?billed (COUNT(*) AS ?n) {{ {V} }} GROUP BY (EXISTS {{ ?order ex:shipment ?proof }} AS ?defaultSent) ({B} AS ?billed) ORDER BY ?defaultSent ?billed",("defaultSent","billed","n"),typed((False,False,1),(False,True,3),(True,False,1),(True,True,1))),
    ("named active subquery",f"SELECT ?sent ?billed ?n {{ GRAPH ex:ship {{ {{ SELECT ?sent ?billed (COUNT(*) AS ?n) {{ {V} }} GROUP BY (EXISTS {{ ?order ex:shipment ?proof }} AS ?sent) ({B} AS ?billed) }} }} }}"+ORDER,("sent","billed","n"),GROUPS),
)

def normalize(raw,columns):
    obj=json.loads(raw);assert tuple(obj["head"]["vars"])==columns,obj["head"]
    rows=[]
    for row in obj["results"]["bindings"]:
        assert set(row)<=set(columns)
        terms=[]
        for col in columns:
            t=row.get(col)
            if t is None:terms.append(term(None))
            else:terms.append(("literal" if t["type"]=="typed-literal" else t["type"],t["value"],t.get("datatype",""),t.get("xml:lang","")))
        rows.append(tuple(terms))
    return rows

def qualify(cli,jena,http=False):
    with TemporaryDirectory(prefix="tb-multiple-group-key-") as temp, ExitStack() as stack:
        w=Path(temp);args=[]
        for graph,data in (("default",DEFAULT),("ship",SHIP),("bill",BILL)):
            nt=w/(graph+".nt");db=w/(graph+".tb");nt.write_text(data);run(cli,"build",nt,db)
            if graph!="default":args+=["--named-graph",f"<urn:{graph}>",db]
        db=w/"default.tb"
        # Each source snapshot's blank labels represent distinct identities.
        trig="{ "+DEFAULT.replace("_:same","_:default_same")+" }\n<urn:ship> { "+SHIP.replace("_:same","_:ship_same")+" }\n<urn:bill> { "+BILL+" }\n"
        if jena:
            source=w/"data.trig";source.write_text(trig);tdb=w/"tdb";tdb.mkdir()
            run(jena/"tdb2.tdbloader","--loc",tdb,source)
        urls=[]
        if http:
            update=w/"fixture.ru";dataset=w/"managed"
            update.write_text("INSERT DATA { "+DEFAULT.replace("_:same","_:default_same")+" GRAPH <urn:ship> { "+
                              SHIP.replace("_:same","_:ship_same")+" } GRAPH <urn:bill> { "+BILL+" } }")
            run(cli,"dataset-create",dataset);run(cli,"dataset-update",dataset,update)
            urls=[stack.enter_context(serving(cli,dataset,False,dataset=True,dataset_disk_reads=disk))
                  for disk in (False,True)]
        for label,text,cols,expected in CASES:
            text=PREFIX+text;q=w/"query.rq";q.write_text(text)
            for mode in ((),("--memory-mib","1")):
                actual=normalize(run(cli,"query",db,q,*args,*mode,"--format","json").stdout,cols)
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=normalize(run(jena/"tdb2.tdbquery","--loc",tdb,"--query",q,"--results=JSON").stdout,cols)
                assert actual==expected,(label,"Jena",actual,expected)
            for url in urls:
                req=Request(url+"/v1/sparql",data=text.encode(),headers={"Content-Type":"application/sparql-query","Accept":"application/sparql-results+json"})
                with urlopen(req,timeout=20) as response: actual=normalize(response.read(),cols)
                assert actual==expected,(label,"HTTP",actual,expected)
            print(label+": exact",flush=True)
        print(f"{len(CASES)} exact typed eager/disk cases"+(" and Jena" if jena else "")+(" and HTTP eager/disk" if http else ""),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("triplebit",type=Path);p.add_argument("--jena-bin",type=Path);p.add_argument("--http",action="store_true")
    a=p.parse_args();qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None,a.http)
