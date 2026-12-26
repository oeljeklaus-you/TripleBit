"""Exact RDF-term DISTINCT conditional COUNT/SUM oracle, no performance claims."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from lubm import run
from conditional_aggregate_exists_semantics import rows, native_rows, reference_rows

DATA='''_:same <urn:blank> <urn:x> .
_:same <urn:flag> <urn:yes> .
'''
SHIPPING='''<urn:o1> <urn:step1> <urn:s1> .
<urn:o1> <urn:step1> <urn:s2> .
<urn:s1> <urn:step2> <urn:c> .
<urn:s2> <urn:step2> <urn:c> .
<urn:o2> <urn:step1> <urn:s3> .
<urn:s3> <urn:step2> <urn:c> .
<urn:c> <urn:step3> <urn:done> .
<urn:o3> <urn:step1> <urn:decoy> .
<urn:decoy> <urn:step2> <urn:other> .
<urn:other> <urn:step3> <urn:notdone> .
_:same <urn:flag> <urn:yes> .
'''
PREFIX='PREFIX ex: <urn:> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> '
CHAIN='?order ex:step1 ?s . ?s ex:step2 ?c . ?c ex:step3 ex:done'
W='EXISTS { GRAPH ex:shipping { '+CHAIN+' } }'
V='VALUES (?order ?qty) { (ex:o1 2) (ex:o1 2) (ex:o2 2) (ex:o3 3) (UNDEF 4) }'
VG='VALUES (?g ?order ?qty) { (ex:f1 ex:o1 2) (ex:f1 ex:o1 2) (ex:f1 ex:o2 2) (ex:f1 ex:o3 3) (ex:f1 UNDEF 4) (ex:f2 ex:o3 3) (ex:f2 ex:o3 3) }'
C='COUNT(DISTINCT IF('+W+',?order,?missing))'
S='SUM(DISTINCT IF('+W+',?qty,0))'
I='COUNT(DISTINCT IF(EXISTS { '+CHAIN+' },?order,?missing))'
F1,F2='<urn:f1>','<urn:f2>'
CASES=(
 ("global-three-hop",f'SELECT ({C} AS ?dc) ({S} AS ?ds) (COUNT(IF({W},?order,?missing)) AS ?c) (SUM(IF({W},?qty,0)) AS ?total) (COUNT(*) AS ?n) (COUNT(DISTINCT *) AS ?domain) {{ {V} }}',rows((2,6,3,10,5,4)),("dc","ds","c","total","n","domain")),
 ("grouped-three-hop",f'SELECT ?g ({C} AS ?dc) ({S} AS ?ds) (COUNT(DISTINCT *) AS ?domain) {{ {VG} }} GROUP BY ?g ORDER BY ?g',rows((F1,2,6,4),(F2,0,0,1)),("g","dc","ds","domain")),
 ("explicit-bind-control",f'SELECT (COUNT(DISTINCT ?v) AS ?dc) (SUM(DISTINCT ?amount) AS ?ds) {{ {V} BIND(IF({W},?order,?missing) AS ?v) BIND(IF({W},?qty,0) AS ?amount) }}',rows((2,6)),("dc","ds")),
 ("original-distinct-star-domain",f'SELECT (COUNT(DISTINCT *) AS ?domain) {{ {V} }}',rows((4,)),("domain",)),
 ("anti",f'SELECT (COUNT(DISTINCT IF(NOT {W},?order,?missing)) AS ?dc) (SUM(DISTINCT IF(NOT {W},?qty,0)) AS ?ds) {{ {V} }}',rows((1,3)),("dc","ds")),
 ("having",f'SELECT ?g (COUNT(*) AS ?n) {{ {VG} }} GROUP BY ?g HAVING ({S} > 0) ORDER BY ?g',rows((F1,5)),("g","n")),
 ("order-hidden",f'SELECT ?g (COUNT(*) AS ?n) {{ {VG} }} GROUP BY ?g ORDER BY ASC({S}) ?g',rows((F2,2),(F1,5)),("g","n")),
 ("lexical-rdf-distinct",'SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) { VALUES ?v { "02"^^xsd:integer "2"^^xsd:integer "02"^^xsd:integer } }',rows((2,4)),("n","s")),
 ("unbound-selected",'SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) { VALUES ?v { 2 UNDEF 2 } }',rows((1,"")),("n","s")),
 ("nonnumeric-selected",'SELECT (COUNT(DISTINCT IF(EXISTS {},?v,?missing)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,?missing)) AS ?s) { VALUES ?v { 2 "bad" 2 } }',rows((2,"")),("n","s")),
 ("unused-unbound",'SELECT (COUNT(DISTINCT IF(NOT EXISTS {},?missing,2)) AS ?n) (SUM(DISTINCT IF(NOT EXISTS {},?missing,2)) AS ?s) { VALUES ?row { 1 1 2 } }',rows((1,2)),("n","s")),
 ("empty-implicit",'SELECT (COUNT(DISTINCT IF(EXISTS {},?v,0)) AS ?n) (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { ?v ex:absent ?x }',rows((0,0)),("n","s")),
 ("empty-explicit",'SELECT ?v (SUM(DISTINCT IF(EXISTS {},?v,0)) AS ?s) { ?v ex:absent ?x } GROUP BY ?v',[],("v","s")),
 ("default-active",f'SELECT ({I} AS ?n) {{ {V} }}',rows((0,)),("n",)),
 ("named-active",f'SELECT ?n {{ GRAPH ex:shipping {{ {{ SELECT ({I} AS ?n) {{ {V} }} }} }} }}',rows((2,)),("n",)),
 ("blank-local",'SELECT (COUNT(DISTINCT IF(EXISTS { ?b ex:flag ex:yes },?b,?missing)) AS ?n) { ?b ex:blank ex:x VALUES ?copy { 1 1 2 } }',rows((1,)),("n",)),
 ("blank-cross",'SELECT (COUNT(DISTINCT IF(EXISTS { GRAPH ex:shipping { ?b ex:flag ex:yes } },?b,?missing)) AS ?n) { ?b ex:blank ex:x }',rows((0,)),("n",)),
 ("optional-outer",f'SELECT (COUNT(DISTINCT IF({W},?v,?missing)) AS ?n) {{ VALUES ?order {{ ex:o1 ex:o1 ex:o3 }} OPTIONAL {{ GRAPH ex:shipping {{ ?order ex:step1 ?v }} }} }}',rows((2,)),("n",)),
)

def qualify(cli,jena):
    with TemporaryDirectory(prefix='triplebit-conditional-distinct-aggregate-') as temp:
        w=Path(temp);nt=w/'data.nt';db=w/'data.tb';ship=w/'ship.nt';gn=w/'ship.tb'
        nt.write_text(DATA);ship.write_text(SHIPPING)
        run(cli,'build',nt,db);run(cli,'build',ship,gn)
        if jena:
            trig=w/'graph.trig';trig.write_text('{ '+DATA.replace('_:same','_:default_same')+' }\n<urn:shipping> { '+SHIPPING.replace('_:same','_:named_same')+' }\n')
            tdb=w/'tdb';tdb.mkdir();run(jena/'tdb2.tdbloader','--loc',tdb,trig)
        for label,query,expected,columns in CASES:
            q=w/'query.rq';q.write_text(PREFIX+query)
            for mode in ((),('--memory-mib','1')):
                actual=native_rows(run(cli,'query',db,q,'--named-graph','<urn:shipping>',gn,*mode).stdout,columns)
                assert actual==expected,(label,mode,actual,expected)
            if jena:
                actual=reference_rows(run(jena/'tdb2.tdbquery','--loc',tdb,'--query',q,'--results=JSON').stdout,columns)
                assert actual==expected,(label,'independent Jena',actual,expected)
            print(label+': exact',flush=True)
        print(f'{len(CASES)} exact ordered typed results per eager/disk reader'+(' and independent Jena TDB2' if jena else ''),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('triplebit',type=Path);p.add_argument('--jena-bin',type=Path);a=p.parse_args()
    qualify(a.triplebit.resolve(),a.jena_bin.resolve() if a.jena_bin else None)

if __name__=='__main__':main()
