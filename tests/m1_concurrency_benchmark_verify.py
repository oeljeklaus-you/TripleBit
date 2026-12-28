#!/usr/bin/env python3
"""Independent lexical/ACK/timing oracle for the guarded retention policy helper.
No native process launch; use only after externally verified clean exit.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

CHAINS=4096
GRAPH_TRIPLES=2*CHAINS+2
SEED_CHUNK=256
SEED_REVISION=(GRAPH_TRIPLES+SEED_CHUNK-1)//SEED_CHUNK
SEED='<urn:m1:state:seed>'
BUDGET_NS=300_000_000
WRITE_REFUSALS={'busy':'memory retained generation limit reached','retention_timeout':'memory retained generation wait expired','deadline_exceeded':'memory update deadline expired','cancelled':'query cancelled'}

def check(ok,why):
    if not ok:raise RuntimeError(why)

def term(k,i):return f'<urn:m1:chain:{k}:{i}>'
def event_state(i):return f'<urn:m1:state:event:{i}>'
def fields(line,prefix):
    check(line.startswith(prefix+' '),'unexpected line');parts=line.split()[1:];out=dict(p.split('=',1) for p in parts);check(len(out)==len(parts),'duplicate field');return out

def num(e,k):return int(e[k])
def timing(e,wall):
    s,b,z=(num(e,k) for k in ('submit_ns','begin_ns','end_ns'))
    check(0<=s<=b<=z<=wall,'invalid in-flight interval')
    check((b-s,z-b,z-s)==tuple(num(e,k) for k in ('queue_ns','exec_ns','total_ns')),'timing identity mismatch')
    return b,z

def percentile(values,p):return sorted(values)[math.ceil(p*len(values)/100)-1]
def metric(records):
    out={'n':len(records)}
    if records:
        for name in ('queue','exec','total'):
            for pct in (50,95):out[f'{name}_p{pct}_ns']=percentile([num(e,name+'_ns') for e in records],pct)
    return out

def overlaps(a,b):return a[0]<b[1] and b[0]<a[1]

def admitted_lines(path):
    lines=path.read_text().splitlines()
    check(lines and lines[0]=='READY m1-retention-wait-v1','missing exact START/READY admission evidence')
    check(sum(line=='READY m1-retention-wait-v1' for line in lines)==1,'duplicated READY evidence')
    return lines[1:]

def verify(path,mode,workload,readers):
    lines=admitted_lines(path);check(lines and lines[-1]=='PASS exact M1 retention policy workload','missing native PASS')
    summary=fields(lines[0],'SUMMARY');check(summary['mode']==mode and summary['workload']==workload and num(summary,'readers')==readers,'run identity')
    check(num(summary,'graph_triples')==8194 and num(summary,'read_attempts')==256 and num(summary,'write_attempts')==(64 if workload=='mixed' else 0),'attempt/cardinality contract')
    check(num(summary,'seed_batches')==num(summary,'base_revision')==SEED_REVISION,'cumulative seed revision')
    check(mode in ('refuse','wait') and workload=='mixed' and readers in (1,2,4),'unexpected policy/workload')
    check(num(summary,'write_budget_ns')==(BUDGET_NS if mode=='wait' else 0),'absolute deadline policy')
    wall=num(summary,'elapsed_ns');check(wall>0,'nonpositive measured interval')
    metrics={};reads={};writes={};rb={};wb={};triples=[]
    for line in lines[1:-1]:
        if line.startswith('METRIC '):
            kind=line.split()[1];check(kind not in metrics,'duplicate metrics');metrics[kind]={k:int(v) for k,v in fields(' '.join(['METRIC']+line.split()[2:]),'METRIC').items()}
        elif line.startswith('READ '):
            e=fields(line,'READ');i=num(e,'event');check(i not in reads and 0<=i<256,'duplicate/invalid read event');reads[i]=e
        elif line.startswith('WRITE '):
            e=fields(line,'WRITE');i=num(e,'event');check(i not in writes and 0<=i<64,'duplicate/invalid write event');writes[i]=e
        elif line.startswith('READ_BUSY ') or line.startswith('WRITE_REFUSAL '):
            kind,event,reason=line.split(' ',2);i=int(event.split('=',1)[1]);check(reason.startswith('reason='),'refusal reason missing');out=rb if kind=='READ_BUSY' else wb;check(i not in out,'duplicate refusal reason');out[i]=reason[7:]
        elif line.startswith('TRIPLE '):
            t=tuple(line.split()[1:]);check(len(t)==3,'final triple shape');triples.append(t)
        else:raise RuntimeError('unexpected output line')
    check(set(reads)==set(range(256)) and set(writes)==(set(range(64)) if workload=='mixed' else set()),'missing/extra attempt')
    states={SEED_REVISION:SEED};rev=SEED_REVISION;write_ok=[];write_refusals={kind:[] for kind in WRITE_REFUSALS};w_intervals=[]
    for i,e in sorted(writes.items()):
        interval=timing(e,wall);start,end,deadline=(num(e,k) for k in ('api_begin_ns','api_return_ns','deadline_ns'))
        check(interval[0]<=start<=end<=interval[1],'writer API outside operation');check(num(e,'previous')==rev,'latest verified ACK chain mismatch')
        check(deadline==(start+BUDGET_NS if mode=='wait' else 0),'deadline not absolute/fixed')
        status=e['status']
        if status in WRITE_REFUSALS:
            check(num(e,'current')==rev and num(e,'inserted')==num(e,'deleted')==0,'refusal changed state')
            check(wb.get(i)==WRITE_REFUSALS[status],'unexpected refusal reason under fixed single-writer and logical budgets')
            if status in ('retention_timeout','deadline_exceeded'):check(mode=='wait' and end>=deadline,'typed timeout before absolute deadline')
            if status=='busy':check(mode=='refuse','wait owner unexpectedly refused retained generation')
            write_refusals[status].append(e)
        else:
            check(e['status']=='accepted' and num(e,'current')==rev+1 and num(e,'inserted')==num(e,'deleted')==2 and i not in wb,'invalid ACK')
            rev+=1;states[rev]=event_state(i);write_ok.append(e);w_intervals.append(interval)
    check(len(wb)==sum(map(len,write_refusals.values())),'orphan refusal reason')
    check(len(write_ok)+sum(map(len,write_refusals.values()))==64,'incomplete write outcomes')
    read_ok=[];read_busy=[];r_intervals=[];result_rows=0
    for i,e in sorted(reads.items()):
        interval=timing(e,wall);broad=(i%16+i//16)%2==0
        check(num(e,'thread')==(i%16)%readers and e['type']==('broad' if broad else 'selective'),'fixed per-reader trace changed')
        if e['status']=='busy':
            read_busy.append(e);check(i in rb and num(e,'rows')==0,'read Busy shape')
        else:
            check(e['status']=='accepted' and i not in rb and num(e,'rows')==(CHAINS if broad else 1),'exact per-read shape')
            check(states.get(num(e,'revision'))==e['witness'],'pinned revision not the accepted state')
            ac,qe,rbeg,dend=(num(e,k) for k in ('pin_acquired_ns','query_end_ns','pin_release_begin_ns','pin_destroy_end_ns'))
            check(interval[0]<=ac<=qe<=rbeg<=dend<=interval[1],'pin lifetime timing outside full operation')
            read_ok.append(e);r_intervals.append(interval);result_rows+=num(e,'rows')
    check(not read_busy and not rb and len(read_ok)==256 and result_rows==128*CHAINS+128,'incomplete accepted read work')
    expected={(term('a',i),'<urn:m1:p>',term('b',i)) for i in range(CHAINS)}|{(term('b',i),'<urn:m1:q>',term('c',i)) for i in range(CHAINS)}|{(f'<urn:m1:witness:{i}>','<urn:m1:state>',states[rev]) for i in range(2)}
    check(len(triples)==8194 and len(set(triples))==8194 and set(triples)==expected,'independent final RDF set mismatch')
    counts={'read_accepted':len(read_ok),'read_busy':len(read_busy),'write_accepted':len(write_ok),**{'write_'+k:len(v) for k,v in write_refusals.items()},'result_rows':result_rows,'final_revision':rev,'exact_final_graph':1}
    check(all(num(summary,k)==v for k,v in counts.items()) and summary['final_witness']==states[rev],'native summary mismatch')
    ro=sum(any(i!=j and overlaps(a,b) for j,b in enumerate(r_intervals)) for i,a in enumerate(r_intervals))
    rw=sum(any(overlaps(a,b) for b in w_intervals) for a in r_intervals)
    maxr=max(sum(b<=a[0]<z for b,z in r_intervals) for a in r_intervals)
    check((ro,rw,maxr)==tuple(num(summary,k) for k in ('reads_overlapping_reads','reads_overlapping_accepted_writes','max_readers_in_flight')),'actual overlap summary mismatch')
    check(maxr<=readers,'reader admission excess')
    groups={'read_accepted':read_ok,'read_busy':read_busy,'write_accepted':write_ok,**{'write_'+k:v for k,v in write_refusals.items()}}
    recomputed={k:metric(v) for k,v in groups.items()}
    check(metrics==recomputed,'quantile mismatch')
    read_classes={}
    for name in ('broad','selective'):
        rows=[e for e in read_ok if e['type']==name];check(len(rows)==128,'read class count')
        d=[num(e,'pin_destroy_end_ns')-num(e,'pin_release_begin_ns') for e in rows]
        read_classes[name]=metric(rows)|{'pin_teardown_p50_ns':percentile(d,50),'pin_teardown_p95_ns':percentile(d,95),'pin_teardown_max_ns':max(d)}
    check(sum(num(e,'rows') for e in read_ok)==524416,'exact result rows')
    release=[num(e,'pin_destroy_end_ns')-num(e,'pin_release_begin_ns') for e in read_ok]
    writer_return=[num(e,'api_return_ns')-num(e,'api_begin_ns') for e in write_ok]
    attribution={'pin_release_p50_ns':percentile(release,50),'pin_release_p95_ns':percentile(release,95)}
    if writer_return:attribution.update(writer_api_return_p50_ns=percentile(writer_return,50),writer_api_return_p95_ns=percentile(writer_return,95))
    return {'verified':True,'mode':mode,'workload':workload,'readers':readers,'elapsed_ns':wall,**counts,'read_accepted_per_second':len(read_ok)*1e9/wall,'write_accepted_per_second':len(write_ok)*1e9/wall,'write_attempt_per_second':len(writes)*1e9/wall,'max_readers_in_flight':maxr,'reads_overlapping_reads':ro,'reads_overlapping_accepted_writes':rw,'metrics':recomputed,'attribution':attribution,'read_classes':read_classes,'accepted_ids':[num(e,'event') for e in write_ok],'accepted_ack_chain':[{k:num(e,k) for k in ('event','previous','current','inserted','deleted')} for e in write_ok],'refused_ids':{k:[num(e,'event') for e in v] for k,v in write_refusals.items()},'final_witness':states[rev],'write_api_ns_by_outcome':{k:[num(e,'api_return_ns')-num(e,'api_begin_ns') for e in v] for k,v in groups.items() if k.startswith('write_')},'final_rdf_sha256':hashlib.sha256(('\n'.join(' '.join(t) for t in sorted(triples))+'\n').encode()).hexdigest(),'comparison_caveat':'all 64 exact ACK IDs required across arms for same-work speed comparison; successful retention wait not instrumented; full API return is not wait-only duration'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--mode',choices=('refuse','wait'));p.add_argument('--workload',choices=('mixed',));p.add_argument('--readers',type=int,choices=(1,2,4));a=p.parse_args()
    check(a.mode and a.workload and a.readers,'benchmark identity required');result=verify(a.output,a.mode,a.workload,a.readers)
    print(json.dumps(result,indent=2))
