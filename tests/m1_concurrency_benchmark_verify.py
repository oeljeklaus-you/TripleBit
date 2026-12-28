#!/usr/bin/env python3
"""Independent lexical/ACK/timing oracle for the future guarded M1 helper output.
No native process launch; use only after externally verified clean exit.
"""
import argparse
import json
import math
from pathlib import Path

CHAINS=4096
GRAPH_TRIPLES=2*CHAINS+2
SEED_CHUNK=256
SEED_REVISION=(GRAPH_TRIPLES+SEED_CHUNK-1)//SEED_CHUNK
SEED='<urn:m1:state:seed>'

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
    check(lines and lines[0]=='READY m1-concurrency-v1','missing exact START/READY admission evidence')
    check(sum(line=='READY m1-concurrency-v1' for line in lines)==1,'duplicated READY evidence')
    return lines[1:]

def verify(path,mode,workload,readers):
    lines=admitted_lines(path);check(lines and lines[-1]=='PASS exact M1 concurrency benchmark workload','missing native PASS')
    summary=fields(lines[0],'SUMMARY');check(summary['mode']==mode and summary['workload']==workload and num(summary,'readers')==readers,'run identity')
    check(num(summary,'graph_triples')==8194 and num(summary,'read_attempts')==256 and num(summary,'write_attempts')==(64 if workload=='mixed' else 0),'attempt/cardinality contract')
    check(num(summary,'seed_batches')==num(summary,'base_revision')==SEED_REVISION,'cumulative seed revision')
    wall=num(summary,'elapsed_ns');check(wall>0,'nonpositive measured interval')
    metrics={};reads={};writes={};rb={};wb={};triples=[]
    for line in lines[1:-1]:
        if line.startswith('METRIC '):
            kind=line.split()[1];check(kind not in metrics,'duplicate metrics');metrics[kind]={k:int(v) for k,v in fields(' '.join(['METRIC']+line.split()[2:]),'METRIC').items()}
        elif line.startswith('READ '):
            e=fields(line,'READ');i=num(e,'event');check(i not in reads and 0<=i<256,'duplicate/invalid read event');reads[i]=e
        elif line.startswith('WRITE '):
            e=fields(line,'WRITE');i=num(e,'event');check(i not in writes and 0<=i<64,'duplicate/invalid write event');writes[i]=e
        elif line.startswith('READ_BUSY ') or line.startswith('WRITE_BUSY '):
            kind,event,reason=line.split(' ',2);i=int(event.split('=',1)[1]);check(reason.startswith('reason='),'Busy reason missing');out=rb if kind=='READ_BUSY' else wb;check(i not in out,'duplicate Busy reason');out[i]=reason[7:]
        elif line.startswith('TRIPLE '):
            t=tuple(line.split()[1:]);check(len(t)==3,'final triple shape');triples.append(t)
        else:raise RuntimeError('unexpected output line')
    check(set(reads)==set(range(256)) and set(writes)==(set(range(64)) if workload=='mixed' else set()),'missing/extra attempt')
    states={SEED_REVISION:SEED};rev=SEED_REVISION;write_ok=[];write_busy=[];w_intervals=[]
    for i,e in sorted(writes.items()):
        interval=timing(e,wall);check(interval[0]<=num(e,'api_return_ns')<=interval[1],'writer full return outside operation');check(num(e,'previous')==rev,'latest verified ACK chain mismatch')
        if e['status']=='busy':
            check(num(e,'current')==rev and num(e,'inserted')==num(e,'deleted')==0,'Busy changed state')
            check(wb.get(i)=='memory retained generation limit reached','unexpected Busy reason under fixed single-writer and logical budgets')
            write_busy.append(e)
        else:
            check(e['status']=='accepted' and num(e,'current')==rev+1 and num(e,'inserted')==num(e,'deleted')==2 and i not in wb,'invalid ACK')
            rev+=1;states[rev]=event_state(i);write_ok.append(e);w_intervals.append(interval)
    check(len(wb)==len(write_busy),'orphan Busy reason');check(mode!='serialized' or not write_busy,'serialized writer refusal')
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
    counts={'read_accepted':len(read_ok),'read_busy':len(read_busy),'write_accepted':len(write_ok),'write_busy':len(write_busy),'result_rows':result_rows,'final_revision':rev,'exact_final_graph':1}
    check(all(num(summary,k)==v for k,v in counts.items()) and summary['final_witness']==states[rev],'native summary mismatch')
    ro=sum(any(i!=j and overlaps(a,b) for j,b in enumerate(r_intervals)) for i,a in enumerate(r_intervals))
    rw=sum(any(overlaps(a,b) for b in w_intervals) for a in r_intervals)
    maxr=max(sum(b<=a[0]<z for b,z in r_intervals) for a in r_intervals)
    check((ro,rw,maxr)==tuple(num(summary,k) for k in ('reads_overlapping_reads','reads_overlapping_accepted_writes','max_readers_in_flight')),'actual overlap summary mismatch')
    check(mode!='serialized' or (ro==rw==0 and maxr==1),'serialized in-flight overlap')
    check(maxr<=readers,'reader admission excess')
    recomputed={k:metric(v) for k,v in [('read_accepted',read_ok),('read_busy',read_busy),('write_accepted',write_ok),('write_busy',write_busy)]}
    check(metrics==recomputed,'quantile mismatch')
    release=[num(e,'pin_destroy_end_ns')-num(e,'pin_release_begin_ns') for e in read_ok]
    writer_return=[num(e,'api_return_ns')-num(e,'begin_ns') for e in write_ok]
    attribution={'pin_release_p50_ns':percentile(release,50),'pin_release_p95_ns':percentile(release,95)}
    if writer_return:attribution.update(writer_api_return_p50_ns=percentile(writer_return,50),writer_api_return_p95_ns=percentile(writer_return,95))
    return {'verified':True,'mode':mode,'workload':workload,'readers':readers,'elapsed_ns':wall,**counts,'read_accepted_per_second':len(read_ok)*1e9/wall,'write_accepted_per_second':len(write_ok)*1e9/wall,'write_attempt_per_second':len(writes)*1e9/wall,'max_readers_in_flight':maxr,'reads_overlapping_reads':ro,'reads_overlapping_accepted_writes':rw,'metrics':recomputed,'attribution':attribution,'comparison_caveat':'accepted write counts and Busy must be reported separately; no claim from fewer accepted writes'}

def diagnostic(path,kind):
    lines=admitted_lines(path)
    if kind=='last-release':
        check(len(lines)==4 and lines[-1]=='PASS exact M1 last-reference diagnostic','release diagnostic count/PASS')
        rows=[fields(x,'RELEASE') for x in lines[:-1]]
        check([num(x,'retained_old_pins') for x in rows]==[1,2,0],'exact release pair/no-pin order')
        for e in rows:
            pins=num(e,'retained_old_pins');check(num(e,'base_revision')==SEED_REVISION and num(e,'final_revision')==SEED_REVISION+1 and num(e,'exact')==1,'release sentinel/ACK')
            check(num(e,'writer_return_ns')>0 and num(e,'a_release_ns')>=0 and num(e,'spare_release_ns')>=0,'release clocks')
            check((pins>0 or num(e,'a_release_ns')==0) and (pins==2 or num(e,'spare_release_ns')==0),'unretained pin timing')
        return {'verified':True,'diagnostic':kind,'rows':rows,'caveat':'single sample per configuration, diagnostic only'}
    check(len(lines)==2 and lines[-1]=='PASS exact M1 retention diagnostic','retention diagnostic count/PASS')
    r=fields(lines[0],'RETENTION');check([num(r,'v'+str(i)) for i in (1,2,3,4)]==list(range(SEED_REVISION,SEED_REVISION+4)) and num(r,'busy')==num(r,'exact')==1,'cap-three refusal/ACK/sentinel contract')
    check(all(num(r,k)>=0 for k in ('write2_return_ns','write3_return_ns','busy_return_ns','dropped_v1_ns','fresh_write4_return_ns')),'retention clocks')
    return {'verified':True,'diagnostic':kind,'row':r,'caveat':'single controlled retention sequence, not throughput or latency percentile'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--mode',choices=('serialized','concurrent'));p.add_argument('--workload',choices=('reads','mixed'));p.add_argument('--readers',type=int,choices=(1,2,4,8));p.add_argument('--diagnostic',choices=('last-release','retention-pressure'));a=p.parse_args()
    if a.diagnostic:check(a.mode is None and a.workload is None and a.readers is None,'diagnostic separate');result=diagnostic(a.output,a.diagnostic)
    else:check(a.mode and a.workload and a.readers,'benchmark identity required');result=verify(a.output,a.mode,a.workload,a.readers)
    print(json.dumps(result,indent=2))
