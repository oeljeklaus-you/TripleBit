"""Pure exact C1 cohort reducer. Requires guard-qualified actual arm records."""
import math
COUNT=128
MIN_DURATION_NS=100_000_000
WRITE_GAIN=1.05
THROUGHPUT_FLOOR=.95
WRITE_P95_MAX=1.05
READ_P95_MAX=1.05
TAIL_P99_MAX=1.20
RSS_ABSOLUTE_TOLERANCE=8*1024*1024
RSS_RELATIVE_TOLERANCE=.10
SEQUENCE=(('off',1),('on',1),('on',2),('off',2))
def families(op):return (('ask',4096),('subject',2048),('object',2048)) if op.startswith('point') else (('predicate',128),('full',128))
def need(x,m):
    if not x:raise RuntimeError(m)
def stats(samples):
    need(isinstance(samples,list) and samples and all(type(x) is int and x>0 for x in samples),'positive exact samples')
    q=sorted(samples);n=len(q)
    return {'n':n,'sum_ns':sum(q),'min_ns':q[0],'p50_ns':q[math.ceil(n*.50)-1],
            'p95_ns':q[math.ceil(n*.95)-1],'p99_ns':q[math.ceil(n*.99)-1],'max_ns':q[-1]}
def cohort(shape,operation,arms,oracle,guard_rss_max):
    need(oracle.valid(shape,operation),'fixed cohort')
    count=COUNT if operation=='write' else oracle.readcount(operation)
    FAMILIES=families(operation)
    need(len(arms)==4 and [(x['mode'],x['occurrence']) for x in arms]==list(SEQUENCE),'complete actual ABBA only')
    old=oracle.sha(oracle.rowtext(oracle.seed(shape)));final=oracle.sha(oracle.rowtext(oracle.final_write(shape) if operation=='write' else oracle.seed(shape)))
    ci=arms[0]['ci']
    need(isinstance(ci,dict) and ci.get('run_attempt')=='1' and all(a['ci']==ci for a in arms),'exact common first-attempt runner context')
    result=[]
    for a in arms:
        r=a['receipts'];t=a['terminal'];tele=a['parent_observation']
        need(r['shape']==shape and r['op']==operation and r['cohort']==shape+'-'+operation and r['mode']==a['mode'],'exact matched actual mode/shape/op')
        need(t['failure'] is None and t['phase']=='pass' and t['exitcode']==0 and t['child_reaped'] is True and t['remaining_owned_children']==[] and t['cleanup_errors']==[],'actual positive terminal already independently verified')
        need(t['peak_aggregate_rss']>0 and t['peak_aggregate_rss']<=guard_rss_max,'exact unchanged aggregate RSS bound')
        need(tele['native_live_allocator_env_verified'] is True and tele['native_live_allocator_env_mismatch'] is False and tele['allocator_requested']=='single-arena','actual same allocator environment')
        lat=r['latencies'];wall=r['wall_ns']
        need(len(lat)==count and type(wall) is int and wall>0,'complete measured sample count')
        overall=stats(lat)
        need(max(lat)<=wall,'wall encloses all actual samples')
        row={'mode':a['mode'],'occurrence':a['occurrence'],'shape':shape,'operation':operation,
             'successful_operations':count,'wall_ns':wall,'successful_operations_per_s':count*1e9/wall,
             'actual_samples_ns':overall,'whole_process_aggregate_peak_rss_bytes':t['peak_aggregate_rss'],
             'sampled_native_vm_peak_bytes':tele['sampled_vm_peak_max_bytes'],'allocator':'single-arena',
             'exact_final_bag_sha256':r['final_sha256']}
        if operation=='write':
            need(r['ids']==list(range(count)) and r['old_sha256']==old and r['final_sha256']==final and sum(lat)<=wall,'equal accepted write IDs, old/new bags and wall')
            row['accepted_ids']=r['ids'];row['exact_triple_edits']=2*COUNT
            row['concurrent_writers']=1;row['retained_old_read_pin']=1
        else:
            n=1 if operation.endswith('1') else 8
            need(r['ids']==list(range(count)) and r['final_sha256']==old and sum(lat)<=n*wall,'read-only equal IDs, unchanged exact RDF and wall')
            need(set(r['families'])=={k for k,_ in FAMILIES},'exact query families')
            pos=0;details={}
            for k,nfamily in FAMILIES:
                need(r['families'][k]==lat[pos:pos+nfamily],'per-family order and counts')
                details[k]=stats(r['families'][k]);pos+=nfamily
            need(pos==count,'all read samples')
            row['read_ids']=r['ids'];row['reader_threads']=n;row['per_family_latency_ns']=details
        result.append(row)
    def pct(off,on):return 100*(1-on/off)
    pairs=[];adverse=[];short=[];tail=[]
    # Require complete four-arm adequacy, both wall and actual timed API sums.
    aggregate_ready=all(min(r['wall_ns'],r['actual_samples_ns']['sum_ns'])>=MIN_DURATION_NS for r in result)
    family_ready={k:aggregate_ready and all(r['per_family_latency_ns'][k]['sum_ns']>=MIN_DURATION_NS for r in result) for k,_ in FAMILIES} if operation!='write' else {}
    ready=aggregate_ready and all(family_ready.values())
    if not aggregate_ready:short.append('all4:aggregate_wall_or_actual_api_sum')
    short.extend('all4:'+k for k,v in family_ready.items() if not v)
    for i,j in ((0,1),(3,2)):
        off,on=result[i],result[j]
        # Aggregate ratios only for complete exact matched work with each
        # measured wall >=100ms, never from an undersized cohort.
        pair={'off_occurrence':off['occurrence'],'on_occurrence':on['occurrence'],
              'timing_status':'COMPARABLE' if ready else 'HOLD_SHORT_AGGREGATE',
              'successful_operations_throughput_ratio':on['successful_operations_per_s']/off['successful_operations_per_s'] if ready else None,
              'wall_reduction_percent':pct(off['wall_ns'],on['wall_ns']) if ready else None,
              'p50_reduction_percent':pct(off['actual_samples_ns']['p50_ns'],on['actual_samples_ns']['p50_ns']) if ready and operation=='write' else None,
              'p95_reduction_percent':pct(off['actual_samples_ns']['p95_ns'],on['actual_samples_ns']['p95_ns']) if ready and operation=='write' else None,
              'p99_reduction_percent':pct(off['actual_samples_ns']['p99_ns'],on['actual_samples_ns']['p99_ns']) if ready and operation=='write' else None,
              'whole_process_peak_rss_reduction_percent':pct(off['whole_process_aggregate_peak_rss_bytes'],on['whole_process_aggregate_peak_rss_bytes'])}
        name=f"off{off['occurrence']}/on{on['occurrence']}"
        if ready:
            if pair['successful_operations_throughput_ratio']<THROUGHPUT_FLOOR:adverse.append(name+':throughput')
            if operation=='write' and on['actual_samples_ns']['p95_ns']>off['actual_samples_ns']['p95_ns']*WRITE_P95_MAX:adverse.append(name+':write_p95')
            if operation=='write' and on['actual_samples_ns']['p99_ns']>off['actual_samples_ns']['p99_ns']*TAIL_P99_MAX:tail.append(name+':write_p99')
        if operation!='write':
            details={}
            for k,_ in FAMILIES:
                x,y=off['per_family_latency_ns'][k],on['per_family_latency_ns'][k]
                adequate=family_ready[k] and ready
                details[k]={'timing_status':'COMPARABLE' if adequate else ('HOLD_SHORT_AGGREGATE' if not aggregate_ready else 'HOLD_SHORT_FAMILY'),
                            'minimum_aggregate_family_ns':min(x['sum_ns'],y['sum_ns']),
                            'latency_reduction_percent':{z:pct(x[z+'_ns'],y[z+'_ns']) for z in ('p50','p95','p99')} if adequate else None}
                if adequate and y['p95_ns']>x['p95_ns']*READ_P95_MAX:adverse.append(name+':'+k+'_p95')
                if adequate and y['p99_ns']>x['p99_ns']*TAIL_P99_MAX:tail.append(name+':'+k+'_p99')
            pair['per_family_latency']=details
        off_rss,on_rss=off['whole_process_aggregate_peak_rss_bytes'],on['whole_process_aggregate_peak_rss_bytes']
        if on_rss-off_rss>max(RSS_ABSOLUTE_TOLERANCE,off_rss*RSS_RELATIVE_TOLERANCE):adverse.append(name+':peak_rss')
        x,y=off['sampled_native_vm_peak_bytes'],on['sampled_native_vm_peak_bytes']
        if type(x) is int and type(y) is int and x>0 and y>0:pair['sampled_vm_peak_reduction_percent']=pct(x,y)
        pairs.append(pair)
    if adverse:decision='ADVERSE'
    elif short:decision='HOLD_SHORT_MEASUREMENTS'
    elif tail:decision='HOLD_TAIL_REVIEW'
    elif operation=='write' and all(x['successful_operations_throughput_ratio']>=WRITE_GAIN for x in pairs):decision='MATCHED_WRITE_BENEFIT'
    elif operation=='write':decision='NO_CLEAR_WRITE_GAIN'
    else:decision='MEASURED_READ_NONADVERSE'
    if operation!='write':
        for r in result:
            r['actual_timed_api_sum_ns']=r.pop('actual_samples_ns')['sum_ns']
    return {'kind':'psdc-c1-actual-complete-abba-v1','shape':shape,'operation':operation,
            'all_four_arms_attested_required':True,'same_runner_required':True,'ci':ci,
            'matched_same_accepted_work':True,'cohort':shape+'-'+operation,'true_multiwriter_claim':False,
            'scope':'descriptive same-host matched pair; whole process RSS and sampled VM peak, not allocator bytes; read callback includes exact result consumption',
            'latency_quantile_policy':'nearest rank; nearest rank exact complete samples',
            'acceptance_gate':{'decision':decision,'adverse':adverse,'hold_short':short,'hold_tail_review':tail,'all_four_aggregate_and_all_families_adequate':ready,'tail_p99_ratio_max':TAIL_P99_MAX,'minimum_duration_ns':MIN_DURATION_NS,
             'write_gain_ratio_both_pairs':WRITE_GAIN,'aggregate_throughput_floor':THROUGHPUT_FLOOR,
             'write_p95_ratio_max':WRITE_P95_MAX,'read_class_p95_ratio_max':READ_P95_MAX,
             'rss_adverse_growth_bytes_floor':RSS_ABSOLUTE_TOLERANCE,'rss_adverse_growth_fraction':RSS_RELATIVE_TOLERANCE,
             'merge_authorized':False,'short_extensions_require_fresh_plan':True},
            'rows':result,'pairs':pairs}
