"""Pure exact natural SELECT diagnostic receipt and stopped-process adapter."""
import hashlib,math,re
import umpc_resident_receipts as receipt
READY=b'B1_WORKLOAD_READY_V1\n'
ORDER=('off','on','on','off')
AS_SOFT=268435456
RSS_MAX=1073741824
FLOOR=100000000
def need(v,msg):
    if not v:raise ValueError(msg)
def sha(v):return hashlib.sha256(v).hexdigest()
def metrics(xs):
    need(type(xs) is list and xs and all(type(x) is int and 0<=x<2**64 for x in xs),'exact bounded sample inventory')
    s=sorted(xs);n=len(s)
    return {'n':n,'sum_ns':sum(s),'min_ns':s[0],'p50_ns':s[(50*n+99)//100-1],'p95_ns':s[(95*n+99)//100-1],'p99_ns':s[(99*n+99)//100-1],'max_ns':s[-1]}
def exact_receipt(stdout,stderr,mode,group):
    need(__debug__ and type(group) is int and group in receipt.CASES and mode in ORDER and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and 0<len(stdout)<=1048576 and stdout.startswith(READY) and b'\r' not in stdout and all(x==10 or 32<=x<127 for x in stdout),'fixed exact bounded stdout')
    parsed=receipt.verify(stdout,group,mode=='on')
    classes=[]
    for label,rows,n in receipt.CASES[group]:
        q=parsed[label]
        call=[metrics(xs) for xs in q['call']]
        parse=[metrics([x[i] for x in q['parse']]) for i in range(4)]
        need(all(x['n']==n for x in call+parse) and sum(x['sum_ns'] for x in parse[:3])==parse[3]['sum_ns'],'exact native sample counts and parse clock decomposition')
        trace=[]
        for arm,tr in enumerate(q['traces']):
            if not tr:continue
            need(mode=='on' and arm in (1,2) and len(tr)==n,'exact armed trace family')
            # A non-Other stage can receive clock time only after an actual
            # Scope::enter for that stage. Each entry switches at most once
            # entering and once restoring, plus Session::finish final switch.
            for sample in tr:
                need(all(ns==0 or sample['entries'][i]>0 or receipt.STAGES[i]=='Other'
                         for i,ns in enumerate(sample['stage'])),'non-Other positive time must have actual stage entry')
                by_stage=dict(zip(receipt.STAGES,sample['entries']))
                constants=int(label[-2:])
                star=label.startswith('star')
                stats_lookups=0 if group==0 else constants+2*(constants*(constants-1)//2 if star else constants-1)
                need(by_stage['Planning']==1 and by_stage['ConstantLookup']==constants and by_stage['PairCost']==1
                     and by_stage['StatsLookup']==stats_lookups and by_stage['Algebra']==by_stage['DistinctSort']==0
                     and by_stage['Project']==by_stage['Callback']==rows,'exact genuine ordinary/analyzed source phase entry counters')
                distinct_non_other=sum(n>0 for name,n in zip(receipt.STAGES,sample['entries']) if name!='Other')
                need(1+distinct_non_other<=sample['switches']<=2*sum(sample['entries'])+1,'transition count bounded by actual entered scopes plus finish')
            stage=[metrics([x['stage'][i] for x in tr]) for i in range(len(receipt.STAGES))]
            elapsed=metrics([x['elapsed'] for x in tr])
            need(sum(x['sum_ns'] for x in stage)==elapsed['sum_ns']<=call[arm]['sum_ns'],'exact arm exclusive stage time and actual outer SELECT wall')
            trace.append({'arm':arm,'elapsed':elapsed,'switches':sum(x['switches'] for x in tr),'callbacks':sum(x['entries'][receipt.STAGES.index('Callback')] for x in tr),'entries':[sum(x['entries'][i] for x in tr) for i in range(len(receipt.STAGES))],'stages':stage})
        need(len(trace)==(2 if mode=='on' else 0),'exact expected armed state')
        profile={k:q[k] for k in ('rows','strategy','actual','physical','plan','stats')}
        # Source-fixed one-row natural chain and star: actual untimed
        # public Explain/Profile pair and endpoint statistics are retained.
        route=5 if label.startswith('chain') else 6
        need(profile['strategy']==profile['actual']==route,'exact source-derived natural route')
        for physical in profile['physical']:
            reduction,merge,probe,parallel=(physical[i:i+4] for i in (0,4,8,12))
            if route==0:
                need(not any(physical),'empty route has no physical work')
            elif route in (2,4):
                need(not any(reduction+merge+parallel+physical[17:]) and probe[0]>0 and probe[1]>0,'indexed/serial route exact active probe, other arrays inactive')
            elif route==5:
                need(not any(merge+parallel+physical[17:]) and probe[0]>0 and probe[1]>0,'semijoin exact active probe, merge/parallel/groups inactive')
            elif route==6:
                need(not any(reduction+probe+parallel) and merge[0]>0 and merge[1]>0 and physical[17]>0 and physical[18]>0,'merge route exact active merge and buffered group witnesses')

        classes.append({'label':label,'n':n,'profile':profile,'call':call,'parse':parse,'trace':trace,'initial_parse_ns':q['init_parse']})
    measured=sum(sum(x['sum_ns'] for x in c['call'])+c['parse'][3]['sum_ns']+sum(c['initial_parse_ns']) for c in classes)
    return {'verified':True,'mode':mode,'group':group,'classes':classes,'timed_queries':sum(5*c['n'] for c in classes),'measured_intervals_sum_ns':measured,'operation':'SELECT_DIAGNOSTIC','stdout_sha256':sha(stdout),'body_stdout_sha256':sha(stdout[len(READY):]),'prework_marker_sha256':sha(READY),'store_retained_at_exit':False}
def memory_from_verified_exit(raw_status,aggregate_at_stop,peak_aggregate,child_vms):
    """Only after exact independent kernel-stop identity verifier succeeds.
    The helper has destructed its Store; this is not retained graph RSS.
    Raw Linux proc status belongs to exact normal-exit child, not supervisor.
    No process inspection/actions or grants here.
    """
    need(type(raw_status) is str and raw_status.isascii() and 0<len(raw_status)<=65536,'bounded exact raw child status')
    def kb(key):
        # Collect every exact named row first, including malformed/zero rows.
        # Parsing only matching positives would silently hide duplicate errors.
        fields=[line for line in raw_status.splitlines() if line.startswith(key+':')]
        need(len(fields)==1,'unique named '+key)
        tokens=fields[0].split()
        need(len(tokens)==3 and tokens[0]==key+':' and tokens[2]=='kB' and re.fullmatch(r'[1-9][0-9]*',tokens[1]) is not None,'canonical positive kB '+key)
        return int(tokens[1])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    need(type(child_vms) is int and child_vms==vms and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT,'exact stopped child memory within original AS bound')
    need(type(aggregate_at_stop) is type(peak_aggregate) is int and rss<=aggregate_at_stop<=peak_aggregate<=RSS_MAX,'original aggregate resource cap and stop cross-check')
    return {'stopped_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms,'aggregate_at_stop':aggregate_at_stop,'peak_aggregate_rss':peak_aggregate}

def summarize(arms,group):
    need(__debug__ and type(group) is int and group in receipt.CASES and len(arms)==4 and tuple(a['mode'] for a in arms)==ORDER,'exact fixed same-host outer roles')
    expected=receipt.CASES[group];classes=[]
    for a in arms:
        need(a['group']==group and a['operation']=='SELECT_DIAGNOSTIC' and a['verified'] is True and a['store_retained_at_exit'] is False and [c['label'] for c in a['classes']]==[x[0] for x in expected],'exact group scope')
        need(a['timed_queries']==sum(5*c['n'] for c in a['classes']) and 0<a['measured_intervals_sum_ns']<=int(a['guard_elapsed_s']*1e9)<=int(a['controller_elapsed_s']*1e9)<180000000000,'actual measured disjoint intervals within guarded time, no invented whole clock')
    for i,(label,rows,n) in enumerate(expected):
        cs=[a['classes'][i] for a in arms]
        need(all(c['n']==n and c['profile']==cs[0]['profile'] for c in cs),'exact matched source strategy and all physical arrays')
        # External OFF/DIAG unarmed tax, fixed same sample/inner arm 0 and 3;
        # and within the same DIAG process inner 0->1, 3->2. No pooled ratio.
        ext=[];inside=[]
        for off,on in ((0,1),(3,2)):
            for j in (0,3):
                x,y=cs[off]['call'][j]['sum_ns'],cs[on]['call'][j]['sum_ns']
                adequate=min(cs[k]['call'][j]['sum_ns'] for k in range(4))>=FLOOR
                ext.append({'external_off':off,'external_diag':on,'inner':j,'off_sum_ns':x,'diag_unarmed_sum_ns':y,'adequate':adequate,'above_5pct_observer_tax':y*100>x*105 if adequate else None})
            for unarmed,armed in ((0,1),(3,2)):
                x,y=cs[on]['call'][unarmed]['sum_ns'],cs[on]['call'][armed]['sum_ns']
                adequate=min(k['sum_ns'] for k in cs[on]['call'])>=FLOOR
                inside.append({'external_diag':on,'inner_unarmed':unarmed,'inner_armed':armed,'unarmed_sum_ns':x,'armed_sum_ns':y,'adequate':adequate,'above_5pct_observer_tax':y*100>x*105 if adequate else None})
        classes.append({'label':label,'n':n,'rows':rows,'profile':cs[0]['profile'],'external_unarmed':ext,'within_diag_armed':inside})
    return {'classes':classes,'group':group,'diagnostic_only':True,'absolute_stage_times_include_observer':True,'no_official_performance_claim':True,'no_automatic_merge':True,'store_retained_at_exit':False,'no_whole_native_or_direct_class_clock':True}
