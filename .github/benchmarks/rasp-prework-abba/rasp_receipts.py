"""Pure independent fixed lexical workload and strict timed receipt verifier.
Never launches, approves or invokes a native process. Batch percentiles are
for 32-query sums, explicitly not P95 of individual queries.
"""
import collections,hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
OUTPUT_MAX=1048576
DEADLINE_NS=180*10**9
TOTAL=131072
MIN_NS=100000000
# Declared before any timed execution, by the actual focused native anchor
# work changes (not by timing). Direction 0=SO, 1=OS.
TARGETS=('1:0','1:1','2:0','2:1','3:0','3:1','4:0','4:1','5:1')
FALLBACKS=('5:0','6:0','6:1','7:0','7:1','8:0','8:1')
# Original focused OFF->ON anchor counts. Scene 5 SO had no anchor probes;
# scenes6-8 are extended adverse timing classes not in focused work diagnostic.
FOCUSED_ANCHORS={'1:0':[1796,1065],'1:1':[1796,1065],
                 '2:0':[399,254],'2:1':[1796,1065],
                 '3:0':[1796,1065],'3:1':[399,254],
                 '4:0':[1471,866],'4:1':[1471,866],
                 '5:0':[0,0],'5:1':[634,359]}
CRITERIA={
 'kind':'rasp-predeclared-per-class-v1',
 'source_focused_run':52675701286,
 'anchor_counts_off_on':FOCUSED_ANCHORS,
 'target_classes':list(TARGETS),'fallback_classes':list(FALLBACKS),
 'min_internal_ns_per_class_arm':MIN_NS,
 'target_qps_on_over_off_min':1.10,'target_batch_p95_on_over_off_max':0.90,
 'fallback_qps_on_over_off_min':0.95,'fallback_batch_p95_on_over_off_max':1.05,
 'batch_p99_review_if_on_over_off_gt':1.20,
 'required_pairs':'both matched ABBA pairs, every listed class/direction',
 'no_merge_if_any_class_insufficient':True,
 'no_auto_merge_if_p99_review':True,
 'no_aggregate_substitution':True,'threshold_arithmetic':'exact integer cross-products of positive observed ns, equal queries per class'}

def need(x,s):
    if not x:raise ValueError(s)
def uint(x,maxv=2**63-1):
    need(type(x) is str and len(x)<=19 and re.fullmatch(r'0|[1-9][0-9]*',x) is not None,'canonical unsigned integer')
    n=int(x);need(n<=maxv,'bounded value');return n
def fixture():
    # Independent lexical set; orientation is derived from subject/object
    # incidence rather than native dictionary IDs or compressed cursor.
    r=set()
    for x in range(8192):
        r.add(('seed',0,('s',x)));r.add(('seed',0,('o',x)))
    for x in range(4099):
        r.add((x,1,x));r.add((x//8,2,x));r.add((x,3,x//8))
    for x in range(3073):
        k=x if x<1024 else x+1000 if x<2048 else x+2000;r.add((k,4,k))
    for x in range(1025):r.add((28,5,x))
    for x in range(4099):
        k=x if x<3500 else x+3500;r.add((k,6,k))
        r.add((x*x//4099,7,x));r.add((2*(x//2)+(4090 if x%2 else 0),8,x))
    need(len(r)==45076,'independent exact set')
    probe=[0,1,7,8,9,28,1023,1024,2047,2048,3072,4095,4098,4099,8190,8191]
    q=[probe[k] if k<16 else (k*37+11)%8192 for k in range(512)]
    out={}
    for p in range(1,9):
        for direction in range(2):
            c=collections.Counter(t[2 if direction else 0] for t in r if t[1]==p)
            out[(p,direction)]=[sum(c[k] for k in q[i:i+32]) for i in range(0,512,32)]
    return out
EXPECTED={
 (1,0):4592,(1,1):4592,(2,0):4224,(2,1):4592,(3,0):4592,(3,1):4224,
 (4,0):3264,(4,1):3264,(5,0):16400,(5,1):1200,(6,0):4576,(6,1):4576,
 (7,0):6224,(7,1):4592,(8,0):4080,(8,1):4592}
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and stdout.startswith(READY) and len(stdout)<=OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,'exact complete bounded stdout and marker')
    body=stdout[len(READY):];lines=body.decode('ascii').splitlines()
    need(len(lines)==4114 and lines[0]=='FIXTURE 45076 16 16 32' and lines[-1]=='PASS 131072','complete exact fixture/terminal')
    want=fixture();need({k:sum(v)*16 for k,v in want.items()}==EXPECTED,'independent model totals')
    scenes={};i=1;total_ns=0;total_queries=0
    for p in range(1,9):
        for d in range(2):
            n=rows=elapsed=0;values=[]
            for r in range(16):
                for b in range(16):
                    f=lines[i].split(' ');i+=1
                    need(len(f)==8 and f[0]=='BATCH' and [uint(x) for x in f[1:6]]==[p,d,r,b,32],'exact ordered batch identity')
                    count,ns=uint(f[6]),uint(f[7])
                    need(count==want[(p,d)][b] and 0<ns<DEADLINE_NS,'exact per-batch RDF cardinality and nonzero time')
                    n+=32;rows+=count;elapsed+=ns;values.append(ns)
            f=lines[i].split(' ');i+=1
            need(len(f)==6 and f[0]=='SCENE' and [uint(x) for x in f[1:]]==[p,d,n,rows,elapsed] and n==8192 and rows==EXPECTED[(p,d)],'exact scene accounting and independent row count')
            values.sort();stats={f'batch_p{p}_ns':values[math.ceil(p/100*len(values))-1] for p in (50,95,99)}
            scenes[f'{p}:{d}']={'queries':n,'rows':rows,'internal_cursor_ns':elapsed,'queries_per_second_internal':n*1e9/elapsed,'timing_adequate':elapsed>=MIN_NS,**stats}
            total_ns+=elapsed;total_queries+=n
    need(i==len(lines)-1 and total_queries==TOTAL and 0<total_ns<DEADLINE_NS,'exact complete timed workload, summed intervals within absolute arm cap')
    return {'verified':True,'graphs':1,'workers':1,'validated':TOTAL,'fixture_rows':45076,'scenes':scenes,'timing_adequate':all(x['timing_adequate'] for x in scenes.values()),'internal_cursor_ns':total_ns,'queries_per_second_internal':TOTAL*1e9/total_ns,'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'body_sha256':hashlib.sha256(body).hexdigest()}
def summary(arms):
    need(type(arms) is list and len(arms)==4 and [x['mode'] for x in arms]==['off','on','on','off'] and [x['index'] for x in arms]==list(range(4)),'exact sequential ABBA')
    need(all(x['actual_normal_return'] is True and x['result']['verified'] is True and x['result']['validated']==TOTAL and x['result']['fixture_rows']==45076 and x['result']['graphs']==x['result']['workers']==1 and 0<x['peak_aggregate_rss']<=1073741824 for x in arms),'exact all arm results/resources')
    # Each relevant scene/direction must independently accumulate >=100ms
    # of actual measured intervals in all four arms, before any ratios.
    keys={f'{p}:{d}' for p in range(1,9) for d in range(2)}
    for x in arms:
        r=x['result'];need(set(r['scenes'])==keys,'full 16 scenes retained')
        for k,v in r['scenes'].items():
            p,d=map(int,k.split(':'));need(v['queries']==8192 and v['rows']==EXPECTED[(p,d)] and v['timing_adequate']==(v['internal_cursor_ns']>=MIN_NS),'exact class identity and adequacy')
    adequate=all(x['result']['timing_adequate'] and all(y['timing_adequate'] for y in x['result']['scenes'].values()) for x in arms)
    out={'kind':'rasp-fixed131072-abba-v1','scope':'synthetic direct resident single endpoint cursor with result vector and sorting; all 16 scene directions, 32-query batch latency percentiles (not individual query latency); no planner/HTTP/durable claim','arms':arms,'timing_adequate':adequate,'performance_criteria':CRITERIA,'performance_pass':False}
    if not adequate:
        out['hold_reason']='at least one fixed class/direction in one arm accumulated <100 ms of internal cursor execution; exact correctness retained, no performance ratios'
        return out
    need(set(TARGETS).isdisjoint(FALLBACKS) and set(TARGETS)|set(FALLBACKS)==keys,'predeclared complete class partition')
    pairs=[]
    gate=[]
    for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
        o,n=off['result'],on['result'];ratios={}
        need(set(o['scenes'])==set(n['scenes'])=={f'{p}:{d}' for p in range(1,9) for d in range(2)},'exact all 16 scene directions')
        for k in o['scenes']:
            op,onp=o['scenes'][k],n['scenes'][k]
            need(op['queries']==onp['queries']==8192 and op['rows']==onp['rows'],'equal scene cardinality')
            ratios[k]={'throughput_on_over_off':onp['queries_per_second_internal']/op['queries_per_second_internal'],**{f'batch_p{p}_on_over_off':onp[f'batch_p{p}_ns']/op[f'batch_p{p}_ns'] for p in (50,95,99)}}
        pairs.append({'off_arm':off['index'],'on_arm':on['index'],'internal_throughput_on_over_off':n['queries_per_second_internal']/o['queries_per_second_internal'],'aggregate_rss_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss'],'scene_ratios':ratios})
        target_fail=[k for k in TARGETS if 100*o['scenes'][k]['internal_cursor_ns']<110*n['scenes'][k]['internal_cursor_ns'] or 100*n['scenes'][k]['batch_p95_ns']>90*o['scenes'][k]['batch_p95_ns']]
        fallback_fail=[k for k in FALLBACKS if 100*o['scenes'][k]['internal_cursor_ns']<95*n['scenes'][k]['internal_cursor_ns'] or 100*n['scenes'][k]['batch_p95_ns']>105*o['scenes'][k]['batch_p95_ns']]
        p99_review=[k for k in sorted(keys) if 100*n['scenes'][k]['batch_p99_ns']>120*o['scenes'][k]['batch_p99_ns']]
        gate.append({'off_arm':off['index'],'on_arm':on['index'],'target_failures':target_fail,'fallback_failures':fallback_fail,'batch_p99_review':p99_review,'pass':not(target_fail or fallback_fail or p99_review)})

    out['pairs']=pairs
    out['performance_gate']=gate
    out['performance_pass']=all(g['pass'] for g in gate)
    if not out['performance_pass']:
        out['hold_reason']='predeclared per-class target/fallback threshold or batch P99 review failed; no automatic merge'
    return out
