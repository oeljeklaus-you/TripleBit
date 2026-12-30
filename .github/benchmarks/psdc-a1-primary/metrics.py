"""Pure exact A1 cohort reducer. Requires guard-qualified actual arm records."""
import math
COUNT=128
MIN_DURATION_NS=100_000_000
WRITE_GAIN=1.05
THROUGHPUT_FLOOR=.95
WRITE_P95_MAX=1.05
READ_P95_MAX=1.05
P99_MAX=1.20
RSS_ABSOLUTE_TOLERANCE=8*1024*1024
RSS_RELATIVE_TOLERANCE=.10
SEQUENCE=(('off',1),('on',1),('on',2),('off',2))
FAMILIES=(('ask',32),('subject',32),('object',32),('predicate',16),('full',16))
def need(x,m):
    if not x:raise RuntimeError(m)
def stats(samples):
    need(isinstance(samples,list) and samples and all(type(x) is int and x>0 for x in samples),'positive exact samples')
    q=sorted(samples);n=len(q)
    return {'n':n,'sum_ns':sum(q),'min_ns':q[0],'p50_ns':q[math.ceil(n*.50)-1],
            'p95_ns':q[math.ceil(n*.95)-1],'p99_ns':q[math.ceil(n*.99)-1],'max_ns':q[-1]}
def cohort(shape,operation,arms,oracle,guard_rss_max):
    need(shape in ('multi','small','single') and operation in ('write','read1','read8'),'fixed cohort')
    need(len(arms)==4 and [(x['mode'],x['occurrence']) for x in arms]==list(SEQUENCE),'complete actual ABBA only')
    need(oracle['shape']==shape and len(oracle['write_accepted_ids'])==COUNT,'exact independent fixture')
    ci=arms[0]['ci']
    need(isinstance(ci,dict) and ci.get('run_attempt')=='1' and all(a['ci']==ci for a in arms),'exact common first-attempt runner context')
    result=[]
    for a in arms:
        r=a['receipts'];t=a['terminal'];tele=a['parent_observation']
        need(r['shape']==shape and r['op']==operation and r['compiled']==a['mode'],'exact matched actual mode/shape/op')
        need(t['failure'] is None and t['phase']=='pass' and t['exitcode']==0 and t['child_reaped'] is True and t['remaining_owned_children']==[] and t['cleanup_errors']==[],'actual positive terminal already independently verified')
        need(t['peak_aggregate_rss']>0 and t['peak_aggregate_rss']<=guard_rss_max,'exact unchanged aggregate RSS bound')
        need(tele['native_live_allocator_env_verified'] is True and tele['native_live_allocator_env_mismatch'] is False and tele['allocator_requested']=='single-arena','actual same allocator environment')
        lat=r['latency_ns'];wall=r['wall_ns']
        need(len(lat)==COUNT and type(wall) is int and wall>0,'complete measured sample count')
        overall=stats(lat)
        need(max(lat)<=wall,'wall encloses all actual samples')
        row={'mode':a['mode'],'occurrence':a['occurrence'],'shape':shape,'operation':operation,
             'successful_operations':COUNT,'wall_ns':wall,'successful_operations_per_s':COUNT*1e9/wall,
             'actual_samples_ns':overall,'whole_process_aggregate_peak_rss_bytes':t['peak_aggregate_rss'],
             'sampled_native_vm_peak_bytes':tele['sampled_vm_peak_max_bytes'],'allocator':'single-arena',
             'exact_final_bag_sha256':r['exact_final_rdf']}
        if operation=='write':
            need(r['accepted_ids']==oracle['write_accepted_ids'] and r['exact_old_rdf']==oracle['old_rdf_numeric_sha256'] and r['exact_final_rdf']==oracle['write_final_numeric_sha256'] and sum(lat)<=wall,'equal accepted write IDs, old/new bags and wall')
            row['accepted_ids']=r['accepted_ids'];row['exact_triple_edits']=2*COUNT
            row['concurrent_writers']=1;row['retained_old_read_pin']=1
        else:
            n=1 if operation=='read1' else 8
            need(r['read_ids']==list(range(COUNT)) and r['exact_final_rdf']==oracle['old_rdf_numeric_sha256'] and sum(lat)<=n*wall,'read-only equal IDs, unchanged exact RDF and wall')
            need(set(r['families'])=={k for k,_ in FAMILIES},'exact query families')
            pos=0;details={}
            for k,count in FAMILIES:
                need(r['families'][k]==lat[pos:pos+count],'per-family order and counts')
                details[k]=stats(r['families'][k]);pos+=count
            need(pos==COUNT,'all read samples')
            row['read_ids']=r['read_ids'];row['reader_threads']=n;row['per_family_latency_ns']=details
        result.append(row)
    def pct(off,on):return 100*(1-on/off)
    pairs=[];adverse=[];short=[]
    all4_wall=min(x['wall_ns'] for x in result)>=MIN_DURATION_NS
    all4_api=min(x['actual_samples_ns']['sum_ns'] for x in result)>=MIN_DURATION_NS
    all4_ready=all4_wall and all4_api
    for i,j in ((0,1),(3,2)):
        off,on=result[i],result[j]
        # Aggregate ratios only for complete exact matched work with each
        # measured wall >=100ms, never from an undersized cohort.
        ready=all4_ready
        pair={'off_occurrence':off['occurrence'],'on_occurrence':on['occurrence'],
              'timing_status':'COMPARABLE' if ready else 'HOLD_SHORT_AGGREGATE',
              'successful_operations_throughput_ratio':on['successful_operations_per_s']/off['successful_operations_per_s'] if ready else None,
              'wall_reduction_percent':pct(off['wall_ns'],on['wall_ns']) if ready else None,
              'p50_reduction_percent':pct(off['actual_samples_ns']['p50_ns'],on['actual_samples_ns']['p50_ns']) if ready else None,
              'p95_reduction_percent':pct(off['actual_samples_ns']['p95_ns'],on['actual_samples_ns']['p95_ns']) if ready else None,
              'p99_reduction_percent':pct(off['actual_samples_ns']['p99_ns'],on['actual_samples_ns']['p99_ns']) if ready else None,
              'whole_process_peak_rss_reduction_percent':pct(off['whole_process_aggregate_peak_rss_bytes'],on['whole_process_aggregate_peak_rss_bytes'])}
        name=f"off{off['occurrence']}/on{on['occurrence']}"
        if not ready:short.append(name+':aggregate')
        else:
            if pair['successful_operations_throughput_ratio']<THROUGHPUT_FLOOR:adverse.append(name+':throughput')
            if operation=='write' and on['actual_samples_ns']['p95_ns']>off['actual_samples_ns']['p95_ns']*WRITE_P95_MAX:adverse.append(name+':write_p95')
            if operation=='write' and on['actual_samples_ns']['p99_ns']>off['actual_samples_ns']['p99_ns']*P99_MAX:adverse.append(name+':write_p99')
        if operation!='write':
            details={}
            for k,_ in FAMILIES:
                x,y=off['per_family_latency_ns'][k],on['per_family_latency_ns'][k]
                adequate=ready and min(a['per_family_latency_ns'][k]['sum_ns'] for a in result)>=MIN_DURATION_NS
                details[k]={'timing_status':'COMPARABLE' if adequate else ('HOLD_SHORT_AGGREGATE' if not ready else 'HOLD_SHORT_FAMILY'),
                            'minimum_aggregate_family_ns':min(x['sum_ns'],y['sum_ns']),
                            'latency_reduction_percent':{z:pct(x[z+'_ns'],y[z+'_ns']) for z in ('p50','p95','p99')} if adequate else None}
                if not adequate:short.append(name+':'+k)
                else:
                    if y['p95_ns']>x['p95_ns']*READ_P95_MAX:adverse.append(name+':'+k+'_p95')
                    if y['p99_ns']>x['p99_ns']*P99_MAX:adverse.append(name+':'+k+'_p99')
            pair['per_family_latency']=details
        off_rss,on_rss=off['whole_process_aggregate_peak_rss_bytes'],on['whole_process_aggregate_peak_rss_bytes']
        if on_rss-off_rss>max(RSS_ABSOLUTE_TOLERANCE,off_rss*RSS_RELATIVE_TOLERANCE):adverse.append(name+':peak_rss')
        x,y=off['sampled_native_vm_peak_bytes'],on['sampled_native_vm_peak_bytes']
        if type(x) is int and type(y) is int and x>0 and y>0:pair['sampled_vm_peak_reduction_percent']=pct(x,y)
        pairs.append(pair)
    if adverse:decision='ADVERSE'
    elif short:decision='HOLD_SHORT_MEASUREMENTS'
    elif operation=='write' and all(x['successful_operations_throughput_ratio']>=WRITE_GAIN for x in pairs):decision='MATCHED_WRITE_BENEFIT'
    elif operation=='write':decision='NO_CLEAR_WRITE_GAIN'
    else:decision='MEASURED_READ_NONADVERSE'
    return {'kind':'psdc-a1-actual-complete-abba-v1','shape':shape,'operation':operation,
            'all_four_arms_attested_required':True,'same_runner_required':True,'ci':ci,
            'matched_same_accepted_work':True,'true_multiwriter_claim':False,
            'scope':'descriptive same-host matched pair; whole process RSS and sampled VM peak, not allocator bytes; read callback includes exact result consumption',
            'latency_quantile_policy':'nearest rank; P99 of 16 samples is maximum',
            'acceptance_gate':{'decision':decision,'adverse':adverse,'hold_short':short,'minimum_duration_ns':MIN_DURATION_NS,
             'write_gain_ratio_both_pairs':WRITE_GAIN,'aggregate_throughput_floor':THROUGHPUT_FLOOR,
             'write_p95_ratio_max':WRITE_P95_MAX,'read_class_p95_ratio_max':READ_P95_MAX,
             'rss_adverse_growth_bytes_floor':RSS_ABSOLUTE_TOLERANCE,'rss_adverse_growth_fraction':RSS_RELATIVE_TOLERANCE,
             'merge_authorized':False,'short_extensions_require_fresh_plan':True},
            'rows':result,'pairs':pairs}
