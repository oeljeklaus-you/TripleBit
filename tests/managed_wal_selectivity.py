#!/usr/bin/env python3
"""WAL-aware planning must adjust fixed-predicate and endpoint selectivity safely."""
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

CLI=Path(sys.argv[1]).resolve()
def run(*args,data=None):
    r=subprocess.run([CLI,*args],input=data,capture_output=True,timeout=60)
    assert r.returncode==0,r
    return r.stdout.decode(),r.stderr.decode()
def profile(db,q,expected,anchor,counts):
    out,diag=run("dataset-profile",db,"-","--graph-memory-mib","1",data=q)
    assert Counter(out.splitlines())==expected,(out,expected)
    assert int(re.search(r"\binitial_pattern=(\d+)",diag)[1])==anchor,diag
    actual=tuple(map(int,re.findall(r"^pattern=\d+ estimated_rows=(\d+)",diag,re.M)[:2]))
    assert actual==counts,(actual,counts,diag)
def line(i,p,o):
    return f"<urn:s:{i}> <urn:{p}> <urn:{o}> .\n"
with TemporaryDirectory() as temp:
    base=Path(temp)
    for mode in ("predicate","object"):
        db=base/mode
        # In object mode both anchors have the SAME predicate, so an
        # accurate predicate-only total cannot choose the correct anchor.
        def anchor(i,which):
            return line(i,which,"yes") if mode=="predicate" else line(i,"flag",which)
        a=set(range(20)); b=set(range(10,1010))
        link="".join(line(i,"link",f"z:{i}")+f"<urn:z:{i}> <urn:t> <urn:v:{i%2}> .\n" for i in range(2000))
        seed=link+"".join(anchor(i,"a") for i in a)+"".join(anchor(i,"b") for i in b)
        run("dataset-create",db)
        run("dataset-update",db,"-",data=("INSERT DATA {"+seed+"}").encode())
        run("dataset-checkpoint",db,"--memory-mib","8")
        qa="?s <urn:a> <urn:yes> . ?s <urn:b> <urn:yes>" if mode=="predicate" else "?s <urn:flag> <urn:a> . ?s <urn:flag> <urn:b>"
        q=("SELECT ?s ?v { "+qa+" . ?s <urn:link> ?z . ?z <urn:t> ?v }").encode()
        gold=Counter(f"<urn:s:{i}>\t<urn:v:{i%2}>" for i in a&b)
        profile(db,q,gold,1,(20,1000))
        ids=sorted(a^b)
        delete="".join(anchor(i,"a" if i in a else "b") for i in ids)
        insert="".join(anchor(i,"b" if i in a else "a") for i in ids)
        run("dataset-update",db,"-",data=("DELETE DATA {"+delete+"}; INSERT DATA {"+insert+"}").encode())
        profile(db,q,gold,2,(1000,20))
        # A later pair of effective operations cancels in the summary,
        # including a base deletion followed by a reinsertion.
        change=anchor(10,"b")
        run("dataset-update",db,"-",data=("DELETE DATA {"+change+"}").encode())
        run("dataset-update",db,"-",data=("INSERT DATA {"+change+"}").encode())
        profile(db,q,gold,2,(1000,20))
        # New keys can collide in the small summary; query results must
        # remain complete even when precise estimates fall back.
        noise="".join(f"<urn:noise> <urn:unrelated:{i}> <urn:marker> .\n" for i in range(150))
        run("dataset-update",db,"-",data=("INSERT DATA {"+noise+"}").encode())
        observed,_=run("dataset-query",db,"-","--graph-memory-mib","1",data=q)
        assert Counter(observed.splitlines())==gold
        run("dataset-checkpoint",db,"--memory-mib","8")
        profile(db,q,gold,2,(1000,20))
        # Deleting an entire anchor does not create a new zero-pruning
        # path from the optional planning hint. A later insertion remains visible.
        run("dataset-update",db,"-",data=("DELETE DATA {"+"".join(anchor(i,"b") for i in a)+"}").encode())
        out,diag=run("dataset-profile",db,"-","--graph-memory-mib","1",data=q)
        assert not out
        estimates=tuple(map(int,re.findall(r"^pattern=\d+ estimated_rows=(\d+)",diag,re.M)[:2]))
        assert estimates==(1000,1),diag
        run("dataset-update",db,"-",data=("INSERT DATA {"+anchor(10,"b")+"}").encode())
        out,_=run("dataset-query",db,"-","--graph-memory-mib","1",data=q)
        assert Counter(out.splitlines())==Counter(["<urn:s:10>\t<urn:v:0>"])
print("Managed WAL selectivity: predicate and same-predicate endpoint reversal, cancellation and collision fallback exact")
