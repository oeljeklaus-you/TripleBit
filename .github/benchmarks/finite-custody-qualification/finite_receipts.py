"""Source-only exact receipt receiver for private finite-write correctness and eventual timing.
No runtime invocation; callers must independently validate process/guard/caps/positive exits.
"""
import re, math, json
N=128
U64=(1<<64)-1
MAX_BYTES=1<<20
def need(x,msg):
    if not x: raise ValueError(msg)
def uint(s):
    need(re.fullmatch(r'0|[1-9][0-9]{0,19}',s) is not None,'canonical uint64')
    n=int(s);need(n<=U64,'uint64 bound');return n
def raw_lines(raw):
    need(type(raw) is bytes and 0<len(raw)<=MAX_BYTES and raw.endswith(b'\n'),'exact bytes/frame cap')
    s=raw.decode('ascii')
    need('\r' not in s and '\x00' not in s,'ASCII LF only')
    return s[:-1].split('\n')
def correctness(raw,shape):
    need(shape in 'UDH' and len(shape)==1,'one exact shape')
    lines=raw_lines(raw);expected=[]
    for mode in 'PMS':
        for actor in (0,1):
            expected.append(f'APC_FINITE_WRITE_CORRECT {shape} {mode} {actor} {2 if mode=="S" else 3} {0 if mode=="S" else 1} 2 4 4 8202 1029 12 1')
    need(lines==expected,'all six exact native receipt lines')
    return {'mode':'correctness','shape':shape,'cases':6,'accepted':12,'stale':4,'builds':16,'timing':False}
def timing(raw,shape,mode,diag=False):
    need(shape in 'UDH' and len(shape)==1 and mode in 'PMS' and len(mode)==1,'exact predeclared mode and shape')
    lines=raw_lines(raw);need(len(lines)==N+2,'exact frames')
    h=lines[0].split(' ')
    need(h[:5]==['APC_FINITE_WRITE_V2',str(int(diag)),mode,shape,str(N)] and len(h)==6,'exact header')
    total=uint(h[5]);need(total>0,'direct class wall')
    need(lines[-1]==f'APC_FINITE_WRITE_END {mode} {shape} {N}','exact terminal frame')
    samples=[]
    for i,line in enumerate(lines[1:-1]):
        tok=line.split(' ');need(tok[0]=='B' and len(tok)==(42 if diag else 20),'exact burst fields')
        row=list(map(uint,tok[1:]))
        index,winner,builds,stale,overlap,wall,burst,a0,a1=row[:9]
        status=row[9:12]
        want=[1,1,0] if mode=='S' else [1,2,1]
        need(index==i and winner==i%2 and builds==(2 if mode=='S' else 3) and stale==(0 if mode=='S' else 1) and status==want,'actual exact mode-specific work')
        need(wall>=burst>0 and 0<a0<=burst and 0<a1<=burst and [a0,a1][winner]<[a0,a1][1-winner],'true accepted end-to-end and burst order')
        need(row[-7:]==[2,4,4,8202,1029,12,1],'exact native ACK/delete/insert/bag/cursor/check/cleanup witness')
        phases=[];life=[]
        if diag:
            for j in range(3):
                p=row[12+j*6:18+j*6];phases.append(p)
                if j<builds:
                    need(0<p[0]<=p[1]<p[2]<=p[3]<=p[4]<=p[5]<=burst,'exact chronological phase bounds')
                else:need(p==[0]*6,'unused attempt remains zero')
            need(phases[0][4]==[a0,a1][winner] and phases[builds-1][4]==[a0,a1][1-winner] and phases[builds-1][5]==burst,'actual ACK/cleanup clock binding')
            need(phases[0][5]<=phases[1][3],'winner complete before second publication')
            if mode!='S':need(phases[1][5]<=phases[2][0],'stale cleanup precedes explicit V1 retry')
            else:need(phases[0][5]<=phases[1][0],'serial second fresh start after first completion')
            q=int(mode!='S' and phases[0][1]<phases[1][2] and phases[1][1]<phases[0][2])
            need(overlap==q and (mode=='P' or overlap==0),'actual phase overlap, serialized non-overlap')
            life=row[30:34];need(len(life)==4 and burst<=life[0]<=life[1]<=life[2]<=life[3]<=wall,'actual reader/reclamation chronology')
        else:need(overlap==0,'official path contains no phase instrumentation')
        samples.append(dict(index=i,winner=winner,wall=wall,burst=burst,accepted=[a0,a1],builds=builds,stale=stale,overlap=overlap,phases=phases,life=life))
    wall=sum(s['wall'] for s in samples);burst=sum(s['burst'] for s in samples)
    need(total>=wall>=burst,'direct class wall encompasses all burst walls and setup')
    need(not diag or mode!='P' or sum(s['overlap'] for s in samples)>0,'observed at least one diagnostic actual overlap')
    return {'shape':shape,'mode':mode,'diagnostic':diag,'count':N,'accepted_count':2*N,'build_count':sum(s['builds'] for s in samples),'stale_count':sum(s['stale'] for s in samples),'total_ns':total,'burst_ns':burst,'adequate':min(total,burst)>=100_000_000,'samples':samples}
def pct(xs,p):
    need(bool(xs),'nonempty samples')
    return sorted(xs)[math.ceil(p*len(xs))-1]
def metrics(arm):
    need(arm['adequate'] and not arm['diagnostic'],'official adequate only')
    xs=[x for s in arm['samples'] for x in s['accepted']]
    ys=[s['burst'] for s in arm['samples']]
    return dict(accepted_qps=arm['accepted_count']*1e9/arm['burst_ns'],fullwall_qps=arm['accepted_count']*1e9/arm['total_ns'],
                p50=pct(xs,.50),p95=pct(xs,.95),p99=pct(xs,.99),burst_p50=pct(ys,.50),burst_p95=pct(ys,.95),burst_p99=pct(ys,.99))
def compare(arms,baseline,actual_peak_rss):
    need(baseline in ('M','S') and len(arms)==len(actual_peak_rss)==4,'fixed ABBA')
    need([a['mode'] for a in arms]==[baseline,'P','P',baseline] and len({a['shape'] for a in arms})==1 and not any(a['diagnostic'] for a in arms),'exact one host shape and official ABBA role')
    need(all(type(v) is int and 0<v<=1<<30 for v in actual_peak_rss),'positive independently verified aggregate RSS within cap')
    if not all(a['adequate'] for a in arms):return {'decision':'HOLD_INADEQUATE','ratios':None}
    a=list(map(metrics,arms));pairs=[]
    for off,on in ((0,1),(3,2)):
        x,y=a[off],a[on]
        ratio={k:y[k]/x[k] for k in x}
        rss=actual_peak_rss[on]/actual_peak_rss[off]
        good=arms[off]['burst_ns']*10>=arms[on]['burst_ns']*11 and y['p95']*10<=x['p95']*9 and y['p50']*20<=x['p50']*21 and y['p99']*20<=x['p99']*21 and arms[off]['total_ns']*20>=arms[on]['total_ns']*19 and actual_peak_rss[on]*20<=actual_peak_rss[off]*21
        pairs.append(dict(control=x,parallel=y,ratios=ratio,aggregate_rss_ratio=rss,pass_gate=good))
    return {'decision':'PASS_PRIVATE_FINITE_ONLY' if all(p['pass_gate'] for p in pairs) else 'HOLD_GATE','pairs':pairs}

def diagnostic_summary(arm):
    need(arm['diagnostic'],'separate diagnostic only')
    def stats(xs):
        return {'p50_ns':pct(xs,.50),'p95_ns':pct(xs,.95),'p99_ns':pct(xs,.99),'sum_ns':sum(xs),'count':len(xs)}
    names=['initial_winner','fresh_second'] if arm['mode']=='S' else ['initial_winner','stale','fresh_retry']
    phases={}
    for i,name in enumerate(names):
        q=[s['phases'][i] for s in arm['samples']]
        phases[name]={k:stats([x[b]-x[a] for x in q]) for k,(a,b) in {'reserve_and_queue':(0,1),'prepare_build':(1,2),'ready_to_publish':(2,3),'publish':(3,4),'retire_cleanup':(4,5)}.items()}
    return {'mode':arm['mode'],'shape':arm['shape'],'adequate':arm['adequate'],'actual_overlap_count':sum(s['overlap'] for s in arm['samples']),'absolute_phase_ns':phases,
       'old_reader_drain':stats([s['life'][1]-s['life'][0] for s in arm['samples']]),'reclaim':stats([s['life'][3]-s['life'][2] for s in arm['samples']]),'comparison_ratio':None}
