"""Review-gated source and provider admission for exactly one REE ABBA."""
import os,pathlib,json
import live_expiry as live
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import combo_resident_provider as provider
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
LAUNCHER_SHA='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='resident-budgeted-query-cost-kernel-exit-v1'
SCOPE='Same-binary resident analyzed query-cost guarded ABBA; full vs budget and default vs budget separately; Explain and SELECT separate; fixed Linux nohook stack; no automatic merge/default'
SEQUENCE=['off','on','on','off']
JOBS={'group-0':0,'group-1':1,'group-2':2,'group-3':3,'group-4':4,'group-5':5,'group-6':6,'group-7':7}
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'resident-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'combo_resident_admission.py' and g.shape(plan_sha),'exact reviewed mounted plan')
    p=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB,plan_sha))
    g.need(p['kind']=='resident-budgeted-query-cost-reviewed-kernel-exit-v1' and p['scope']==SCOPE and p['sequence']==SEQUENCE and p['job_bundles']==JOBS and p['limits']==benign.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['ptrace_revision']==kernel.REVISION and p['explicit_root_review'] is True and p['one_build_per_arm'] is True and p['class_counts']==[[[0,32768],[2,32768]],[[0,4096],[1,4096],[6,4096]],[[2,16384],[3,16384],[4,16384],[5,16384]],[[7,65536]]] and p['distinct_rows']==33120 and p['predicate_count']==260 and p['fixed_stack']=='ABC000 nohook production default' and p['budget_max_predicates']==256 and p['min_predicate_rows']==1 and p['group_api_pairs']=={str(i):(['full','budget'] if i<4 else ['default','budget']) for i in range(8)} and p['decision']=={'all_three_floor_ns':100000000,'target_gain_pct':10,'control_loss_pct':5,'rss_hwm_review_pct':5,'no_automatic_merge':True,'no_build_timing':True,'no_cross_host_pooling':True},'fixed reviewed retained-build contract')
    g.need(p['earliest_artifact_expiry']=={'artifact_id':live.ARTIFACT,'created_utc':live.CREATED_UTC,'expires_utc':live.EXPIRES_UTC,'batch_headroom_s':live.HEADROOM['batch'],'arm_headroom_s':live.HEADROOM['arm']} and p['live_expiry_sha256']=='f1e5035744139b57520ddb1fd802d1691a6a1e251eb8548a9894962615529077' and p['prepare_benign_input_sha256']=='4f58670594a7524549cbe3588908fbf3371d203675a6e11424a2d4c8516f2d36','exact WEN V2 live provider prerequisite')
    provider.live_cutoff()
    g.read_regular(CODE/'live_expiry.py',g.MIB,p['live_expiry_sha256'])
    g.read_regular(CODE/'prepare_benign_input.py',g.MIB,p['prepare_benign_input_sha256'])
    provider.pair_pin(p);g.need(p['parser_sha256']==provider.RECEIPT_SHA,'original exact compiled helper receipt parser')
    g.need(p['exact_common_guard']==GUARD_SHA and p['exact_prior_kernel_guard']==PREWORK_SHA and p['exact_prior_kernel_oracle']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','unchanged guard pins')
    # The outer reviewed-files digest pins every local code object before actual harmless or any product launch.
    for n,d in {'recovery_guard.py':GUARD_SHA,'trace_prework_guard.py':PREWORK_SHA,'prework_probe.py':LAUNCHER_SHA,'observe_prework_probe.py':OBSERVER_SHA,'kernel_exit_observer.py':p['exact_prior_kernel_oracle'],'combo_trace_prework_guard.py':p['product_guard_sha256'],'combo_kernel_exit_observer.py':p['product_oracle_sha256'],'resident_analyzed_budgeted_query_cost_validate.py':p['parser_sha256'],'resident_analyzed_retained_validate.py':p['adapter_parser_sha256']}.items():g.read_regular(CODE/n,g.MIB,d)
    return p
EXPIRY_FILES=('expiry-host-before-fetch.json','expiry-host-before-benign-zip.json','expiry-host-after-provider.json','expiry-host-before-container.json','expiry-before-approval.json','expiry-before-probe.json','expiry-after-probe.json')
def validate_expiry_chain(records):
    g.need(type(records) is list and len(records)==len(EXPIRY_FILES),'exact complete UTC chain inventory')
    for value in records:
        g.need(value==live.evaluate('batch',value['observed_utc_epoch_ns']),'exact live UTC admission record')
    times=[r['observed_utc_epoch_ns'] for r in records]
    g.need(times==sorted(times),'actual ordered host and same-job standalone probe expiry records')
    return records
def validate_arm_expiry_chain(records,previous_utc):
    g.need(type(records) is list and len(records)==5 and type(previous_utc) is int,'exact host/child arm expiry inventory')
    for value,stage in zip(records,('arm','arm','arm','finish','finish')):
        g.need(value==live.evaluate(stage,value['observed_utc_epoch_ns']),'exact arm UTC evidence record')
    times=[r['observed_utc_epoch_ns'] for r in records]
    g.need(previous_utc<=times[0] and times==sorted(times),'actual chronological host/child launch and completion expiry records')
    return times[-1]
def validate_child_expiry_files(index,mode,ci,approval_sha,provider_sha,observed_sha,returned,attempt_raw,launch_raw,child_finish_raw):
    attempt,launch,child_finish=(g.unique_json(raw) for raw in (attempt_raw,launch_raw,child_finish_raw))
    inner=attempt['expiry_admission'];launch_expiry=launch['expiry_launch'];child_finish_expiry=child_finish['expiry_finish']
    g.need(attempt=={'kind':'resident-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':inner} and attempt_raw==g.canon(attempt)+b'\n','exact immutable actual child attempt')
    g.need(launch=={'kind':'resident-arm-launch-expiry-v1','index':index,'mode':mode,'attempt_sha256':g.sha(attempt_raw),'ci':ci,'expiry_launch':launch_expiry} and launch_raw==g.canon(launch)+b'\n','exact immutable actual child pre-guard launch')
    g.need(child_finish=={'kind':'resident-arm-finish-expiry-v1','index':index,'mode':mode,'attempt_sha256':g.sha(attempt_raw),'launch_sha256':g.sha(launch_raw),'returned_stdout_sha256':g.sha(returned),'ci':ci,'expiry_finish':child_finish_expiry} and child_finish_raw==g.canon(child_finish)+b'\n','exact actual immutable child completion and normal return')
    return inner,launch_expiry,child_finish_expiry
def expiry_chain(workspace):
    w,_=root_paths(workspace)
    raw={n:g.read_regular(w/n,4096) for n in EXPIRY_FILES}
    records=validate_expiry_chain([g.unique_json(raw[n]) for n in EXPIRY_FILES])
    for n,r in zip(EXPIRY_FILES,records):
        g.need(raw[n]==(json.dumps(r,sort_keys=True)+'\n').encode(),'exact immutable WEN V2 record bytes')
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=records[-1]['observed_utc_epoch_ns'],'actual current UTC follows same-job proof')
    return records,{n:g.sha(raw[n]) for n in EXPIRY_FILES}
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual external harmless digest')
    ci=benign.ci_context();g.need(ci['job'] in JOBS,'exact resident-only isolated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same-job direct kernel harmless positive normal return')
    return ci
def provider_proof(workspace,provider_sha,p):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual authenticated host digest')
    v=g.unique_json(g.read_regular(w/'physical-combo-provider/provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v,p) is True and provider.verify_kernel_qualification(w/'physical-combo-provider/kernel-qualification.zip') is True and v['ci']==benign.ci_context(),'same job exact previous source/build/qualification')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    p=plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha,p);expiry,expiry_hashes=expiry_chain(workspace)
    return {'kind':'resident-budgeted-query-cost-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'pair_zip_sha256':p['pair']['zip_sha256'],'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'sequence':SEQUENCE,'allocator':'single-arena','bundle':JOBS[ci['job']],'expiry_chain':expiry,'expiry_chain_sha256':g.sha(g.canon(expiry)),'expiry_file_sha256':expiry_hashes,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact one consumed reviewed envelope')
    return True
