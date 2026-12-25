#!/usr/bin/env python3
"""Fixed-predicate bounded joins preserve exact estimate semantics across WAL and disk corruption."""
from collections import Counter
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI=Path(sys.argv[1]).resolve()
def run(*args,data=None,error=None):
    r=subprocess.run([CLI,*args],input=data,capture_output=True,timeout=60)
    if error: assert r.returncode!=0 and error in r.stderr.decode() and not r.stdout,r
    else: assert r.returncode==0,r
    return r.stdout.decode()
with TemporaryDirectory() as temp:
    root=Path(temp)
    db=root/"managed"
    graph=root/"standalone.tb"
    # Repeated fixed predicate and hot endpoint estimates, both directions,
    # with many distinct keys that collide or evict cache slots.
    data="".join(
        f"<urn:s:{i}> <urn:member> <urn:d:{i%8}> .\n"
        f"<urn:s:{i}> <urn:advisor> <urn:t:{i%16}> .\n"
        f"<urn:s:{i}> <urn:tag> <urn:x:{i%2}> .\n"
        for i in range(1024))
    data+="".join(f"<urn:t:{i}> <urn:works> <urn:d:{i%8}> .\n" for i in range(16))
    q=b"SELECT ?s ?t { ?s <urn:member> <urn:d:0> . ?s <urn:advisor> ?t . ?t <urn:works> <urn:d:0> . ?s <urn:tag> <urn:x:0> }"
    gold=Counter(f"<urn:s:{i}>\t<urn:t:{i%16}>" for i in range(0,1024,8))
    run("build","-",graph,data=data.encode())
    assert Counter(run("query",graph,"-","--memory-mib","1",data=q).splitlines())==gold
    # Corrupt the independent outgoing posting checksums before a new query;
    # neither descriptor cache nor immutable-view cache may hide this.
    original=graph.read_bytes()
    footer=len(original)-124
    offset,n=struct.unpack_from("<QQ", original, footer+16+4*16)
    assert n>100
    bad=bytearray(original)
    for i in range(n): bad[offset+28*i+27]^=1
    graph.write_bytes(bad)
    run("query",graph,"-","--memory-mib","1",data=q,error="disk index checksum mismatch")
    graph.write_bytes(original)
    assert Counter(run("query",graph,"-","--memory-mib","1",data=q).splitlines())==gold
    # Corrupt precisely the root comparison of each posting table. The
    # cache must check a visited upper node before it can reuse that record;
    # its graph/query-local scope cannot turn a damaged new view into a hit.
    for table in (4,5):
        offset,n=struct.unpack_from("<QQ",original,footer+16+table*16)
        assert n>0
        bad=bytearray(original)
        bad[offset+28*(n//2)+27]^=1
        graph.write_bytes(bad)
        run("query",graph,"-","--memory-mib","1",data=q,error="disk index checksum mismatch")
        graph.write_bytes(original)
    assert Counter(run("query",graph,"-","--memory-mib","1",data=q).splitlines())==gold
    run("dataset-create",db)
    run("dataset-update",db,"-",data=("INSERT DATA {"+data+"}").encode())
    run("dataset-checkpoint",db,"--memory-mib","8")
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==gold
    # The base incoming and outgoing degrees do not see WAL edits.
    # A newly inserted endpoint must not be rejected by a cached zero base
    # degree, and a deleted endpoint must not be returned from a cached count.
    run("dataset-update",db,"-",data=b"""DELETE DATA { <urn:s:0> <urn:tag> <urn:x:0> };
       INSERT DATA { <urn:new> <urn:member> <urn:d:0> . <urn:new> <urn:advisor> <urn:t:0> .
       <urn:new> <urn:tag> <urn:x:0> }""")
    gold["<urn:s:0>\t<urn:t:0>"]-=1
    gold["<urn:new>\t<urn:t:0>"]+=1
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==+gold
    run("dataset-checkpoint",db,"--memory-mib","8")
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==+gold
    # Variable predicate scans are excluded from the bounded-degree cache.
    q=b"SELECT ?p ?o { <urn:s:8> ?p ?o }"
    assert Counter(run("dataset-query",db,"-","--graph-memory-mib","1",data=q).splitlines())==Counter(
        ["<urn:member>\t<urn:d:0>","<urn:advisor>\t<urn:t:8>","<urn:tag>\t<urn:x:0>"])
print("Join degree cache: exact fixed/variable predicates, both directions, WAL, checkpoint and corruption refusal passed")
