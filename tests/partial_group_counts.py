#!/usr/bin/env python3
"""Exact bounded COUNT(*) coalescing and high-cardinality fallback."""
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI = Path(sys.argv[1]).resolve()
XSD = "^^<http://www.w3.org/2001/XMLSchema#integer>"
def number(n):
    return f'"{n}"{XSD}'
def run(*args, data=None):
    result = subprocess.run([CLI, *args], input=data, capture_output=True, timeout=60)
    assert result.returncode == 0, result
    return result.stdout.decode(), result.stderr.decode()
def stat(diag, name):
    return int(re.search(r"\b"+name+r"=(\d+)", diag)[1])
def profile(path, query):
    return run("profile", path, "-", "--memory-mib", "1", data=query.encode())
def bag(output):
    return Counter(output.splitlines())

with TemporaryDirectory() as temp:
    root = Path(temp)
    path = root/"groups.tb"
    # 250 interleaved keys; the input order alternates across all groups.
    data = "".join(f"<urn:s:{i}> <urn:p> <urn:g:{i%250}> .\n" for i in range(10000))
    # 3,000 mostly unique groups, plus another row for every first key.
    data += "".join(f"<urn:u:{i}> <urn:q> <urn:key:{i}> .\n" for i in range(3000))
    data += "".join(f"<urn:later:{i}> <urn:q> <urn:key:{i}> .\n" for i in range(500))
    run("build", "-", path, data=data.encode())
    q = "SELECT ?g (COUNT(*) AS ?n) { ?s <urn:p> ?g } GROUP BY ?g"
    output, diag = profile(path, q)
    assert bag(output) == Counter(f"<urn:g:{i}>\t{number(40)}" for i in range(250))
    assert stat(diag,"aggregate_input_rows")==10000 and stat(diag,"aggregate_groups")==250
    assert stat(diag,"group_peak_rows")==250 and stat(diag,"group_spill_runs")==0
    assert stat(diag,"count_batches")==0, diag
    # Non-decomposable COUNT(DISTINCT) must still use the existing path.
    q = "SELECT ?g (COUNT(DISTINCT ?s) AS ?n) { ?s <urn:p> ?g } GROUP BY ?g"
    output, diag = profile(path,q)
    assert bag(output)==Counter(f"<urn:g:{i}>\t{number(40)}" for i in range(250))
    assert stat(diag,"aggregate_distinct_peak_rows")>0
    # Input groups from the partial table can occur again after fallback,
    # and must not be double-counted or omitted in the final merge.
    q = "SELECT ?g (COUNT(*) AS ?n) { ?s <urn:q> ?g } GROUP BY ?g"
    output,diag=profile(path,q)
    assert bag(output)==Counter(f"<urn:key:{i}>\t{number(2 if i<500 else 1)}" for i in range(3000))
    assert stat(diag,"aggregate_input_rows")==3500 and stat(diag,"aggregate_groups")==3000
    assert stat(diag,"count_batches")>0 and stat(diag,"group_spill_runs")>0,diag
    # Group expressions, duplicate solutions, unbound key and final window.
    q = ("SELECT ?g (COUNT(*) AS ?n) { VALUES ?g { <urn:a> <urn:a> <urn:a> "
         "<urn:b> <urn:b> UNDEF } } GROUP BY ?g ORDER BY DESC(?n) OFFSET 1 LIMIT 2")
    output,_=profile(path,q)
    assert output.splitlines()==[f"<urn:b>\t{number(2)}",f"\t{number(1)}"],output
    q=("SELECT ?k (COUNT(*) AS ?n) { VALUES ?v { UNDEF 1 1 2 } } "
       "GROUP BY (STR(?v) AS ?k)")
    output,_=profile(path,q)
    assert bag(output)==Counter([f"\t{number(1)}",f'"1"\t{number(2)}',f'"2"\t{number(1)}']),output
    q=("SELECT ?g (COUNT(*) AS ?n) { ?s <urn:p> ?g } "
       "GROUP BY ?g HAVING (COUNT(*) > 39) ORDER BY ?g LIMIT 1")
    output,_=profile(path,q)
    assert output.strip()==f"<urn:g:0>\t{number(40)}",output
    output,_=profile(path,"SELECT ?g (COUNT(*) AS ?n) { ?s <urn:missing> ?g } GROUP BY ?g")
    assert not output
    # A key larger than the partial table's whole budget is not lost.
    long_key='"'+"x"*70000+'"'
    q=f"SELECT ?g (COUNT(*) AS ?n) {{ VALUES ?g {{ <urn:small> <urn:small> {long_key} <urn:small> }} }} GROUP BY ?g"
    output,_=profile(path,q)
    assert bag(output)==Counter([f"<urn:small>\t{number(3)}",f"{long_key}\t{number(1)}"])
    # Distinct graph-scoped blank identities must not become one count.
    db=root/"dataset"
    run("dataset-create",db)
    run("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:a> { <urn:s> <urn:p> _:b } }")
    run("dataset-update",db,"-",data=b"INSERT DATA { GRAPH <urn:b> { <urn:s> <urn:p> _:b } }")
    run("dataset-checkpoint",db,"--memory-mib","8")
    q=b"SELECT ?b (COUNT(*) AS ?n) { GRAPH ?g { ?s <urn:p> ?b } } GROUP BY ?b"
    output,_=run("dataset-profile",db,"-","--graph-memory-mib","1",data=q)
    rows=[line.split("\t") for line in output.splitlines()]
    assert len(rows)==2 and rows[0][0]!=rows[1][0] and all(b.startswith("_:") and n==number(1) for b,n in rows),rows
print("Partial grouped counts: exact low-cardinality, mixed fallback records, DISTINCT, unbound, expressions, HAVING, windows, oversized keys and blank scopes passed")
