"""Paired full backup verification with unchanged index corruption detection."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import statistics
import zlib

from benchmark_bounded_multigraph import GRAPHS, point, edits, clause, cli, manifest

def build(binary,root,items):
    root.mkdir()
    data=root/"live";archive=root/"archive"
    cli(binary,"dataset-create",data)
    points=[([point(i,n) for n in range(items)]+edits(i,8,0)) for i in range(2)]
    cli(binary,"dataset-update",data,"-",data=("; ".join("CREATE GRAPH "+g for g in GRAPHS)+"; "+
        clause("INSERT",list(zip(GRAPHS,points)))).encode())
    cli(binary,"dataset-checkpoint",data,"--memory-mib","64")
    cli(binary,"dataset-backup",data,archive)
    return archive

def verify(binary, archive):
    start=time.perf_counter_ns()
    result=cli(binary,"dataset-backup-verify",archive,"--with-archive-id")
    elapsed=time.perf_counter_ns()-start
    return result,elapsed

def corruption(binaries,archive):
    graph=max(archive.glob("graph-*.tb"),key=lambda p:p.stat().st_size)
    original=graph.read_bytes()
    footer=len(original)-124
    def field(offset):
        return int.from_bytes(original[offset:offset+8],"little")
    failures=0
    for table,stride in ((0,44),(1,12),(4,28),(5,28)):
        first,count=field(footer+16+table*16),field(footer+24+table*16)
        assert count>514
        for row in (0,513,count-1):
            damaged=bytearray(original)
            damaged[first+row*stride+stride-1]^=1
            graph.write_bytes(damaged)
            try:
                for b in binaries:
                    response=subprocess.run([b,"dataset-backup-verify",archive,"--with-archive-id"],capture_output=True,timeout=60)
                    assert response.returncode==1 and not response.stdout and b"checksum" in response.stderr,(table,row,response.stderr)
                    failures+=1
            finally:graph.write_bytes(original)
    for b in binaries:verify(b,archive)
    return failures

def term_payload_edges(binaries,root):
    root.mkdir()
    live,archive=root/"live",root/"archive"
    before=binaries[0]
    cli(before,"dataset-create",live)
    prefix="https://example.org/"+("p"*6000)+"/"
    literal="x"*12500
    data=(f'INSERT DATA {{ <{prefix}a> <urn:p> "{literal}" . '
          f'<{prefix}b> <urn:p> <{prefix}c> . <urn:s> <urn:p> <urn:o> . }}').encode()
    cli(before,"dataset-update",live,"-",data=data)
    cli(before,"dataset-backup",live,archive)
    initial=manifest(archive)
    verified=verify(before,archive)[0]
    assert verify(binaries[1],archive)[0]==verified
    graph=max(archive.glob("graph-*.tb"),key=lambda f:f.stat().st_size)
    original=graph.read_bytes();footer=len(original)-124
    def field(offset):return int.from_bytes(original[offset:offset+8],"little")
    start,count=field(footer+16),field(footer+24)
    assert count>4
    lengths=[field(start+i*44+8)+field(start+i*44+24) for i in range(count)]
    assert max(lengths)>8192
    failures=0
    for row in (0,lengths.index(max(lengths)),count-1):
        damaged=bytearray(original);record=start+row*44
        # Keep the descriptor CRC valid, but tamper with the stored checksum
        # of the actual term materialized from its prefix and suffix bytes.
        damaged[record+32]^=1
        damaged[record+40:record+44]=zlib.crc32(damaged[record:record+40]).to_bytes(4,"little")
        graph.write_bytes(damaged)
        try:
            for binary in binaries:
                r=subprocess.run([binary,"dataset-backup-verify",archive,"--with-archive-id"],capture_output=True,timeout=60)
                assert r.returncode==1 and not r.stdout and (b"disk term checksum mismatch" in r.stderr or b"disk term differs from sequential snapshot" in r.stderr),r.stderr
                failures+=1
        finally:graph.write_bytes(original)
    assert all(verify(binary,archive)[0]==verified for binary in binaries)
    assert manifest(archive)==initial
    return failures

def run(before,after,items,output):
    with tempfile.TemporaryDirectory(prefix="tb-backup-index-verify-") as tmp:
        root=Path(tmp)
        damaged=build(before,root/"small",2048)
        failure_checks=corruption((before,after),damaged)
        term_checks=term_payload_edges((before,after),root/"payload")
        archive=build(before,root/"large",items)
        initial=manifest(archive)
        first,_=verify(before,archive)
        assert verify(after,archive)[0]==first
        samples={"baseline":[],"candidate":[]}
        for label in ("baseline","candidate","candidate","baseline","candidate","baseline","baseline","candidate"):
            binary=before if label=="baseline" else after
            actual,elapsed=verify(binary,archive)
            assert actual==first
            samples[label].append(elapsed)
            print(f"{label} {elapsed/1e9:.4f}s",flush=True)
        assert manifest(archive)==initial
        result={"quads":2*(items+8),"baseline_sha256":hashlib.sha256(before.read_bytes()).hexdigest(),
            "candidate_sha256":hashlib.sha256(after.read_bytes()).hexdigest(),
            "exact_verified_receipt":json.loads(first),"corruption_refusals":failure_checks,"term_payload_checksum_refusals":term_checks,
            "samples_ns":samples,"median_seconds":{k:statistics.median(v)/1e9 for k,v in samples.items()},
            "archive_unchanged":True}
        result["median_reduction_percent"]=100*(1-result["median_seconds"]["candidate"]/result["median_seconds"]["baseline"])
        output.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("--items",type=int,default=500000);p.add_argument("--output",type=Path,required=True)
    args=p.parse_args();run(args.baseline.resolve(),args.candidate.resolve(),args.items,args.output.resolve())
