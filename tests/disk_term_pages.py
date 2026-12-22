#!/usr/bin/env python3
"""Check read-ahead with exact bags, graph-local dictionaries, WAL and corrupted records."""
from collections import Counter
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI = Path(sys.argv[1]).resolve()
XSD = "^^<http://www.w3.org/2001/XMLSchema#integer>"
def lit(n):
    return f'"{n}"{XSD}'
def run(*args, data=None, error=None):
    result = subprocess.run([CLI, *args], input=data, capture_output=True, timeout=60)
    if error:
        assert result.returncode != 0 and error in result.stderr.decode() and not result.stdout, result
    else:
        assert result.returncode == 0, result
    return result.stdout.decode()

with TemporaryDirectory() as temp:
    root=Path(temp)
    path=root/"graph.tb"
    data="".join(f"<urn:s:{i}> <urn:p> <urn:o:{i}> .\n" for i in range(8400))
    run("build","-",path,data=data.encode())
    count=b"SELECT (COUNT(*) AS ?n) { ?s ?p ?o }"
    assert run("query",path,"-","--memory-mib","1",data=count).strip()==lit(8400)
    # Target a later term in a page (all terms are used). Its individual
    # descriptor checksum must be checked even if read-ahead loaded the page.
    original=path.read_bytes()
    footer=len(original)-124
    index,terms=struct.unpack_from("<QQ",original,footer+16)
    assert terms>128
    record=index+79*44
    corrupt=bytearray(original)
    corrupt[record+43]^=1
    path.write_bytes(corrupt)
    run("query",path,"-","--memory-mib","1",data=count,error="disk index checksum mismatch")
    # The selected payload is independently verified after the descriptor.
    offset,length=struct.unpack_from("<QQ",original,record+16)
    assert length>0
    corrupt=bytearray(original)
    corrupt[offset]^=1
    path.write_bytes(corrupt)
    run("query",path,"-","--memory-mib","1",data=count,error="disk term checksum mismatch")
    path.write_bytes(original)
    assert run("query",path,"-","--memory-mib","1",data=count).strip()==lit(8400)
    db=root/"dataset"
    run("dataset-create",db)
    def graph(name, label):
        return f"GRAPH <urn:{name}> {{ "+"".join(
            f"<urn:{label}:{i}> <urn:p> <urn:obj:{label}:{i%4}> . " for i in range(8400))+" }"
    run("dataset-update",db,"-",data=("INSERT DATA { "+graph("a","alpha")+graph("b","beta")+" }").encode())
    run("dataset-checkpoint",db,"--memory-mib","8")
    q=b"SELECT ?g ?o (COUNT(*) AS ?n) { GRAPH ?g { ?s <urn:p> ?o } } GROUP BY ?g ?o"
    expected=Counter(f"<urn:{g}>\t<urn:obj:{label}:{i}>\t{lit(2100)}"
                     for g,label in (("a","alpha"),("b","beta")) for i in range(4))
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==expected
    # The same dictionary ID in two graph snapshots must not share a page.
    run("dataset-update",db,"-",data=b"DELETE DATA { GRAPH <urn:a> { <urn:alpha:0> <urn:p> <urn:obj:alpha:0> } }; INSERT DATA { GRAPH <urn:b> { <urn:new:s> <urn:p> <urn:new:o> } }")
    expected[f"<urn:a>\t<urn:obj:alpha:0>\t{lit(2100)}"]-=1
    expected[f"<urn:a>\t<urn:obj:alpha:0>\t{lit(2099)}"]+=1
    expected[f"<urn:b>\t<urn:new:o>\t{lit(1)}"]+=1
    head=(db/"HEAD").read_bytes()
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==+expected
    assert (db/"HEAD").read_bytes()==head
print("Disk term read-ahead: per-record and payload checksum, exact multi-graph and WAL query results passed")
