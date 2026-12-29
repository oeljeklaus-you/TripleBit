"""Offline parser for the warm-only protocol. No process launch and no timing."""
import argparse
import json
from pathlib import Path
import re

CAP_KIB=256*1024
PHASES=("owner_admission","owner_stream","parse_updates","validate_updates",
        "graph_copy","apply_updates","rebuild_postings","generation_allocate","before_publish","published")
MAIN=("seeded","ready","warm_or_failed","quiesced","joined")
ERRORS={"none","busy","stale","oom","cancelled","exception","unknown","setup"}
def need(ok,message):
    if not ok:raise RuntimeError(message)
def integer(s):
    need(len(s)<=20 and re.fullmatch("0|[1-9][0-9]*",s),"noncanonical integer")
    v=int(s);need(v<2**64,"integer overflow");return v
def status(fields,allow_zero=False):
    valid,size,peak,rss=map(integer,fields)
    if allow_zero and valid==size==peak==rss==0:return None
    need(valid==1 and 0<size<=peak<=CAP_KIB and rss<=peak,"invalid process status")
    return {"vmsize_kib":size,"vmpeak_kib":peak,"rss_kib":rss}
def verify(data,stderr,workers,returncode):
    need(workers in (1,2,4) and not stderr and 0<len(data)<=32768 and data.endswith(b"\n"),"bounded stdout/empty stderr")
    text=data.decode("ascii");need("\r" not in text and "\x00" not in text,"noncanonical stream")
    lines=text.splitlines();cursor=0
    def read(kind,length):
        nonlocal cursor
        need(cursor<len(lines),"missing "+kind)
        fields=lines[cursor].split(" ");cursor+=1
        need(len(fields)==length and all(fields) and fields[0]==kind,"malformed "+kind)
        return fields[1:]
    need(read("WARM_DIAG",3)==["1",str(workers)],"wrong worker count")
    main={}
    for phase in MAIN:
        f=read("MAIN",16);need(f[0]==phase,"main phase order")
        st=status(f[1:5]);valid,lines_count,total,none,rw,largest,*stacks=map(integer,f[5:])
        need(valid==1 and 0<lines_count<=4096 and 0<total and none<=total and rw<=total and none+rw<=total and largest<=none and all(x<=total for x in stacks),"invalid maps summary")
        if phase=="seeded":need(not any(stacks),"seed map anchors")
        if phase in ("ready","quiesced"):
            need(all(stacks[w]>0 for w in range(workers)) and not any(stacks[workers:]),"live worker stack maps")
        main[phase]={**st,"map_lines":lines_count,"map_bytes":total,"anonymous_noaccess_bytes":none,
                     "anonymous_rw_bytes":rw,"largest_anon_noaccess_bytes":largest,"stack_mapping_bytes":stacks}
    worker_records=[]
    for w in range(workers):
        f=read("WORKER",12)
        i,calls,l,j,before=map(integer,f[:5])
        error,phase=f[5:7]
        st=status(f[7:],allow_zero=True)
        need(i==w and calls<=64//workers and error in ERRORS and phase in ("outside",*PHASES),"worker record")
        need((error=="none")== (st is None),"missing/unexpected failure sample")
        if calls:
            need(l in range(w,4,workers) and j<16 and before==16+j and phase!="outside","worker last operation")
        else:need(l==4 and j==16 and before==0 and phase=="outside","unexpected call details")
        samples={}
        while cursor<len(lines) and lines[cursor].startswith("SAMPLE "):
            f=read("SAMPLE",7)
            need(integer(f[0])==w and f[1] in PHASES and f[1] not in samples,"sample identity")
            samples[f[1]]=status(f[2:])
        need(list(samples)==list(PHASES[:len(samples)]) and (bool(samples)==bool(calls)),"sample phase prefix")
        if calls>1 or (calls==1 and error=="none"):need(tuple(samples)==PHASES,"first update trace incomplete")
        worker_records.append({"worker":w,"calls":calls,"last_lane":l,"last_j":j,"before_revision":before,
                               "error":error,"last_phase":phase,"failure_after_unwind":st,"first_update_samples":samples})
    lane_records=[]
    for l in range(4):
        i,k,rev,proof=map(integer,read("LANE",5))
        need(i==l and k<=16 and rev==16+k and proof==1,"partial-prefix lane proof failed")
        lane_records.append({"lane":l,"warm_commits":k,"revision":rev})
    result,k,proof,setup=read("FINAL",5)
    k,proof,setup=map(integer,(k,proof,setup))
    need(cursor==len(lines) and proof==1 and setup==0 and
         k==sum(x["warm_commits"] for x in lane_records),"terminal proof")
    failed=any(x["error"]!="none" for x in worker_records)
    for x in worker_records:
        w=x["worker"];committed=sum(lane_records[l]["warm_commits"] for l in range(w,4,workers))
        expected_calls=committed+int(x["error"]!="none" and x["calls"]>0)
        need(x["calls"]==expected_calls,"warm call/commit accounting")
        if x["calls"]:
            want=16+lane_records[x["last_lane"]]["warm_commits"]
            need(want==x["before_revision"]+(0 if x["error"]!="none" else 1),"last lane revision")
        if x["error"]=="none" and x["calls"]:need(x["last_phase"]=="published","successful call publication")
    if result=="WARM_COMPLETE":
        need(returncode==0 and not failed and k==64,"false complete result")
    elif result=="WARM_FAILED":
        need(returncode==2 and failed and k<64,"false failure result")
    else:raise RuntimeError("unverified diagnostic outcome: "+result)
    return {"diagnostic_only":True,"workers":workers,"warm_commits":k,"warm_offered":64,
            "timed_requests":0,"result":result,"main":main,"worker":worker_records,"lanes":lane_records}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("stdout",type=Path);p.add_argument("stderr",type=Path)
    p.add_argument("--workers",type=int,required=True);p.add_argument("--exit",type=int,required=True)
    a=p.parse_args()
    need(a.stdout.stat().st_size<=32768 and a.stderr.stat().st_size==0,"capture size")
    print(json.dumps(verify(a.stdout.read_bytes(),a.stderr.read_bytes(),a.workers,a.exit),indent=2,sort_keys=True))
if __name__=="__main__":main()
