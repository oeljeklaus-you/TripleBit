"""Pure exact lexical COUNT and fixed receipt oracle; never admits/executes.
All timing statistics are batch totals (not individual query tails).
"""
import collections,hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
TOTAL=185344
BATCHES=[160,160,160,64,64,160,64,64,64]
MIN_NS=100000000
MAX_NS=180*10**9
ROWS=[4608,4356,4356,4356,4224,4608,4608,4608,320]
COUNT=[8192,1024,1024,0,4096,512,512,0,256]
REPS=[64,256,256,1024,16,64,64,64,128]
PATHS=['dense','sparse','sparse','sparse','ordinary','dense','ordinary','ordinary','ordinary']
# Root-approved predeclared before any timing, from the independent dense and
# sparse work models. No-match is conservatively a control because ordinary
# evaluation may already cheaply prune it.
TARGETS=('1','2','3')
CONTROLS=('4','5','6','7','8','9')
CRITERIA={'kind':'bfc-long-predeclared-per-class-v1','source_focused_run':52678779566,'prior_actual_hold_run':52689157812,'duration_extension':'predeclared fixed 160 batches for prior duration-short classes1,2,3,6 only; 64 all other classes; no adaptive sampling and no class omitted',
 'model_manifest_sha256':'57cd322a4f3de884eee94d6a056ee79948b7010644fe215d88fc38501d8f700f',
 'target_classes':list(TARGETS),'control_classes':list(CONTROLS),
 'target_rationale':'dense balanced, sparse left, sparse right are intended work-model benefits; sparse no-overlap, saturation, early-hot adverse, late-hot, disjoint, static small are controls',
 'min_internal_ns_per_class_arm':MIN_NS,
 'target_qps_on_over_off_min':1.10,'target_batch_p95_on_over_off_max':0.90,
 'control_qps_on_over_off_min':0.95,'control_batch_p95_on_over_off_max':1.05,
 'batch_p99_review_if_on_over_off_gt':1.20,
 'threshold_arithmetic':'exact integer cross-products of positive observed ns, equal queries per class',
 'required_pairs':'both matched ABBA pairs, every listed class',
 'no_merge_if_any_class_insufficient':True,'no_auto_merge_if_p99_review':True,'no_aggregate_substitution':True}

def need(x,s):
    if not x:raise ValueError(s)
def uint(s):
    need(type(s) is str and len(s)<=19 and re.fullmatch(r'0|[1-9][0-9]*',s) is not None,'canonical unsigned')
    return int(s)
def fixture(scene):
    def t(role,i):return (role,i)
    l,c,r=set(),set(),set()
    if scene in (2,3,4,5):
        for y in range(64):
            for z in range(64):c.add((t('y',y),t('z',z)))
        if scene==5:
            for i in range(64):l.add((t('a',i),t('y',i)));r.add((t('z',i),t('b',0)))
        elif scene==3:
            for j in range(4):r.add((t('z',3),t('b',j)))
            for i in range(64):
                for j in range(4):l.add((t('a',j),t('y',i)))
        else:
            for j in range(4):l.add((t('a',j),t('x' if scene==4 else 'y',3)))
            for i in range(64):
                for j in range(4):r.add((t('z',i),t('b',j)))
    else:
        C,D=(64,2) if scene==9 else (512,4)
        for i in range(C):
            c.add((t('y',i),t('z',i)))
            live=scene in (1,9) or scene==6 and i<32 or scene==7 and i>=C-32
            for j in range(D):
                l.add((t('a',j),t('y' if live else 'x',i)));r.add((t('z',i),t('b',j)))
    left=collections.defaultdict(list);right=collections.defaultdict(list)
    for a,y in l:left[y].append(a)
    for z,b in r:right[z].append(b)
    # Enumerate exact lexical join solutions; no product graph/degree index.
    count=sum(1 for y,z in c for a in left[y] for b in right[z])
    return len(l)+len(c)+len(r),count
def verify_receipts(stdout,stderr,mode):
    need(mode in ('off','on') and type(stdout) is bytes and type(stderr) is bytes and not stderr and stdout.startswith(READY) and stdout.endswith(b'\n') and len(stdout)<=1048576 and b'\r' not in stdout and b'\0' not in stdout,'exact bounded native streams')
    lines=stdout[len(READY):].decode('ascii').splitlines()
    need(len(lines)==979 and lines[-1]=='PASS 185344','exact full terminal')
    pos=0;scenes={};all_ns=all_queries=0
    for k in range(9):
        rows,count=fixture(k+1);need((rows,count)==(ROWS[k],COUNT[k]),'independent lexical fixture exact')
        want=PATHS[k] if mode=='on' else 'ordinary'
        f=lines[pos].split(' ');pos+=1
        need(len(f)==7 and f[0]=='FIXTURE' and [uint(x) for x in f[1:4]]==[k+1,rows,count] and f[4]==want and uint(f[5])==REPS[k] and uint(f[6])==BATCHES[k],'exact fixture and actual public profile marker')
        n=ns=0;vals=[]
        for b in range(BATCHES[k]):
            f=lines[pos].split(' ');pos+=1
            need(len(f)==6 and f[0]=='BATCH' and [uint(x) for x in f[1:5]]==[k+1,b,REPS[k],count],'fixed batch and exact typed count')
            t=uint(f[5]);need(0<t<MAX_NS,'nonzero measured interval');ns+=t;n+=REPS[k];vals.append(t)
        f=lines[pos].split(' ');pos+=1
        need(len(f)==5 and f[0]=='SCENE' and [uint(x) for x in f[1:]]==[k+1,n,count,ns],'exact scene timing/count totals')
        # Correctness is distinct from adequacy; preserve actual short scene
        # proof but fail performance eligibility before any ratio qualification.
        vals.sort();scenes[str(k+1)]={'rows':rows,'exact_count':count,'queries':n,'batches':BATCHES[k],'path':want,'internal_ns':ns,'timing_adequate':ns>=MIN_NS,'queries_per_second':n*1e9/ns,**{f'batch_p{p}_ns':vals[math.ceil(p/100*len(vals))-1] for p in (50,95,99)}}
        all_ns+=ns;all_queries+=n
    need(pos==len(lines)-1 and all_queries==TOTAL and 0<all_ns<MAX_NS,'exact 185344 native counts and absolute elapsed cap')
    return {'verified':True,'validated':TOTAL,'scenes':scenes,'internal_ns':all_ns,'timing_adequate':all(x['timing_adequate'] for x in scenes.values()),'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'body_sha256':hashlib.sha256(stdout[len(READY):]).hexdigest()}
def summary(arms):
    need(type(arms) is list and len(arms)==4 and [x['mode'] for x in arms]==['off','on','on','off'] and [x['index'] for x in arms]==list(range(4)),'exact sequential ABBA')
    need(all(x['actual_normal_return'] is True and x['result']['verified'] is True and x['result']['validated']==TOTAL and 0<x['peak_aggregate_rss']<=1073741824 for x in arms),'exact all four native results and resource bound')
    for x in arms:
        r=x['result'];need(set(r['scenes'])=={str(i) for i in range(1,10)},'all nine timing/adverse classes retained')
        for i in range(9):
            q=r['scenes'][str(i+1)]
            need((q['rows'],q['exact_count'],q['queries'],q['path'])==(ROWS[i],COUNT[i],BATCHES[i]*REPS[i],PATHS[i] if x['mode']=='on' else 'ordinary') and q['batches']==BATCHES[i] and q['timing_adequate']==(q['internal_ns']>=MIN_NS),'exact four-arm class semantics/path and independent adequacy')
    adequate=all(x['result']['timing_adequate'] and all(y['timing_adequate'] for y in x['result']['scenes'].values()) for x in arms)
    out={'kind':'bfc-fixed185344-duration-balanced-abba-v1','scope':'one caller, resident public select plain COUNT, exact nine classes incl gate fallback; 160 batch-total latency samples for classes1,2,3,6, 64 others, unchanged per-class batch size; no individual query P95, no HTTP/durable/concurrent claim','arms':arms,'timing_adequate':adequate,'performance_criteria':CRITERIA,'performance_pass':False}
    # No partial ratios even if only one duration falls short.
    if not adequate:
        out['hold_reason']='one or more fixed native class durations below 100 ms; exact count proof retained, no performance ratio'
        return out
    need(set(TARGETS).isdisjoint(CONTROLS) and set(TARGETS)|set(CONTROLS)=={str(k) for k in range(1,10)},'predeclared complete class partition')
    pairs=[]
    gate=[]
    for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
        o,n=off['result'],on['result'];ratios={}
        for k in o['scenes']:
            a,b=o['scenes'][k],n['scenes'][k]
            ratios[k]={'throughput_on_over_off':b['queries_per_second']/a['queries_per_second'],**{f'batch_p{p}_on_over_off':b[f'batch_p{p}_ns']/a[f'batch_p{p}_ns'] for p in (50,95,99)}}
        pairs.append({'off_arm':off['index'],'on_arm':on['index'],'aggregate_rss_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss'],'scene_ratios':ratios})
        target_fail=[k for k in TARGETS if 100*o['scenes'][k]['internal_ns']<110*n['scenes'][k]['internal_ns'] or 100*n['scenes'][k]['batch_p95_ns']>90*o['scenes'][k]['batch_p95_ns']]
        control_fail=[k for k in CONTROLS if 100*o['scenes'][k]['internal_ns']<95*n['scenes'][k]['internal_ns'] or 100*n['scenes'][k]['batch_p95_ns']>105*o['scenes'][k]['batch_p95_ns']]
        p99_review=[k for k in sorted(ratios) if 100*n['scenes'][k]['batch_p99_ns']>120*o['scenes'][k]['batch_p99_ns']]
        gate.append({'off_arm':off['index'],'on_arm':on['index'],'target_failures':target_fail,'control_failures':control_fail,'batch_p99_review':p99_review,'pass':not(target_fail or control_fail or p99_review)})

    out['pairs']=pairs
    out['performance_gate']=gate
    out['performance_pass']=all(x['pass'] for x in gate)
    if not out['performance_pass']:
        out['hold_reason']='predeclared per-class target/control threshold or batch P99 review failed; no automatic merge'
    return out
