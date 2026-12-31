"""Source-pinned one group admission; no native or generic provider input."""
import os,pathlib,json,stat
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import umpc_provider as provider
import umpc_scope as scope
import live_expiry as live
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
LAUNCHER_SHA='7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='independent-linux-ci-wprd-control-protected-renewed-kernel-exit-group-v1'
SCOPE=scope.SCOPE
DECISION=scope.DECISION
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'umpc-batch-proof'
def sequence(workspace):
    w,_=root_paths(workspace);return provider.selection(w)['sequence']
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'umpc_admission.py','external reviewed exact plan digest and source mount')
    p=g.unique_json(g.read_regular(CODE/'umpc-runtime-plan.json',g.MIB,plan_sha))
    req={'kind':'umpc-resident-kernel-exit-reviewed-group-plan-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','groups':scope.GROUPS,'stacks':list(scope.STACKS),'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'performance_decision':DECISION,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'resident_workload_receipt_blob':provider.pins()['receipt_blob'],'prior_full_correctness_run':provider.pins()['full_run'],'candidate_donor_stock_run':provider.pins()['candidate_stock_run'],'prior_focused_correctness_run':provider.pins()['prior_focused_run'],'prior_static_pair_build_run':provider.pins()['build_run'],'prior_protected_run':provider.pins()['prior_protected_run'],'prior_target_groups_not_retested':provider.pins()['prior_target_groups_not_retested'],'prior_static_run':provider.pins()['prior_static_run'],'prior_static_stock_run':provider.pins()['prior_static_stock_run'],'independent_current_stock_raw_proof_sha256':provider.pins()['independent_current_stock_raw_proof_sha256'],'original_fixture_model_sha256':provider.pins()['original_fixture_model_sha256'],'fixed_plan_sha256':provider.pins()['fixed_plan_sha256'],'fixture_model_sha256':provider.pins()['fixture_model_sha256'],'focused_raw_proof_sha256':provider.pins()['focused_raw_proof_sha256'],'static_raw_proof_sha256':provider.pins()['independent_raw_proof_sha256'],'persisted_reload_timing':False,'prior_no_donor_static_run':52903211972,'earliest_artifact_expiry':{'artifact_id':live.ARTIFACT,'created_utc':live.CREATED_UTC,'expires_utc':live.EXPIRES_UTC,'batch_headroom_s':live.HEADROOM['batch'],'arm_headroom_s':live.HEADROOM['arm']}}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed plan scope/artifact identities')
    fs=p['files'];required={'live_expiry.py','recovery_guard.py','prework_guard.py','trace_prework_guard.py','kernel_exit_observer.py','umpc_trace_prework_guard.py','umpc_kernel_exit_observer.py','kernel-qualification-pins.json','kernel-proof-summary.json','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','umpc-build-pins.json','umpc_provider.py','umpc_observe.py','umpc_observation.py','umpc_resident_receipts.py','umpc_scope.py','umpc_admission.py','umpc_adapter.py','arm_runner.py','paired_batch.py','wprd_resident_model.py','wprd_control_model.py','wprd_control_plan.json'}
    g.need(set(fs)==required and all(g.shape(v) for v in fs.values()) and fs['recovery_guard.py']==GUARD_SHA and fs['prework_guard.py']=='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d' and fs['trace_prework_guard.py']==PREWORK_SHA and fs['prework_probe.py']==LAUNCHER_SHA and fs['observe_prework_probe.py']==OBSERVER_SHA and fs['umpc-build-pins.json']==provider.PINS_SHA and fs['umpc_resident_receipts.py']==provider.pins()['stacks']['default']['members']['wprd_control_receipts.py']['sha256'] and fs['wprd_control_model.py']==provider.pins()['fixture_model_sha256'] and fs['wprd_resident_model.py']==provider.pins()['original_fixture_model_sha256'] and fs['wprd_control_plan.json']==provider.pins()['fixed_plan_sha256'] and fs['kernel-qualification-pins.json']==provider.KERNEL_PINS_SHA and fs['kernel-proof-summary.json']==provider.KERNEL_SUMMARY_SHA and fs['kernel_exit_observer.py']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','exact qualified unchanged guard and source files')
    for n,s in fs.items():g.read_regular(CODE/n,g.MIB,s)
    return p

def evidence_mode(st):
    return stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1 and stat.S_IMODE(st.st_mode)==0o400
def sealed_read(path,limit,digest=None,allow_empty=False):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);g.need(evidence_mode(a) and (0 if allow_empty else 1)<=a.st_size<=limit,'exact owner-only read-only bounded evidence')
        data=bytearray()
        while len(data)<=limit:
            b=os.read(fd,min(65536,limit+1-len(data)))
            if not b:break
            data.extend(b)
        z=os.fstat(fd);g.need(evidence_mode(z) and len(data)==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns','st_mode','st_uid','st_nlink')) and (digest is None or g.sha(data)==digest),'stable exact sealed evidence')
        return bytes(data)
    finally:os.close(fd)
def seal_existing(path,limit,allow_empty=False):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        z=os.fstat(fd);g.need(stat.S_ISREG(z.st_mode) and z.st_uid==os.getuid() and z.st_nlink==1 and stat.S_IMODE(z.st_mode) in (0o600,0o400) and (0 if allow_empty else 1)<=z.st_size<=limit,'exact owned evidence before sealing')
        os.fchmod(fd,0o400)
        g.need(evidence_mode(os.fstat(fd)),'actual sealed evidence mode')
    finally:os.close(fd)
    return sealed_read(path,limit,allow_empty=allow_empty)
def write_sealed(path,raw,limit):
    g.need(0<len(raw)<=limit,'bounded new wrapper evidence')
    g.write_new(path,raw)
    g.need(seal_existing(path,limit)==raw,'exact newly sealed evidence readback')
STREAM_FILES=('native.stdout','native.stderr','gate-status.partial')
def guard_evidence(directory,benign_only=False,seal=False):
    expected={'terminal.json':g.MIB,'completion.json':4096,**{n:g.OUTPUT_MAX for n in STREAM_FILES}}
    if benign_only:expected['probe-verification.json']=g.MIB
    g.need(directory.resolve(strict=True)==directory and {p.name for p in directory.iterdir()}==set(expected),'exact owned guard evidence inventory')
    for n,limit in expected.items():
        if seal:seal_existing(directory/n,limit,n in STREAM_FILES)
        else:sealed_read(directory/n,limit,allow_empty=n in STREAM_FILES)
def seal_benign(workspace,approval_sha,observed_sha):
    w,_=root_paths(workspace);p=w/'prework-probe-proof';out=w/'prework-probe-run1'
    g.need(p.resolve(strict=True)==p and {x.name for x in p.iterdir()}=={'approval.json','attempt-once.json'},'exact owned benign proof inventory')
    g.need(g.sha(seal_existing(p/'approval.json',g.MIB))==approval_sha,'actual original harmless approval digest')
    seal_existing(p/'attempt-once.json',4096);guard_evidence(out,True,True)
    g.need(g.sha(seal_existing(w/observer.OBSERVED,g.MIB))==observed_sha and seal_existing(w/'prework-observer-normal-return.json',g.MIB)==sealed_read(w/observer.OBSERVED,g.MIB,observed_sha),'actual same-job harmless normal return sealed')
    return same_job_observation(workspace,observed_sha)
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
    g.need(attempt=={'kind':'umpc-arm-attempt-v1','index':index,'mode':mode,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'ci':ci,'expiry_admission':inner} and attempt_raw==g.canon(attempt)+b'\n','exact immutable actual child attempt')
    g.need(launch=={'kind':'umpc-arm-launch-expiry-v1','index':index,'mode':mode,'attempt_sha256':g.sha(attempt_raw),'ci':ci,'expiry_launch':launch_expiry} and launch_raw==g.canon(launch)+b'\n','exact immutable actual child pre-guard launch')
    g.need(child_finish=={'kind':'umpc-arm-finish-expiry-v1','index':index,'mode':mode,'attempt_sha256':g.sha(attempt_raw),'launch_sha256':g.sha(launch_raw),'returned_stdout_sha256':g.sha(returned),'ci':ci,'expiry_finish':child_finish_expiry} and child_finish_raw==g.canon(child_finish)+b'\n','exact actual immutable child completion and normal return')
    return inner,launch_expiry,child_finish_expiry
def expiry_chain(workspace):
    w,_=root_paths(workspace)
    raw={n:sealed_read(w/n,4096) for n in EXPIRY_FILES}
    records=validate_expiry_chain([g.unique_json(raw[n]) for n in EXPIRY_FILES])
    for n,r in zip(EXPIRY_FILES,records):
        g.need(raw[n]==(json.dumps(r,sort_keys=True)+'\n').encode(),'exact immutable canonical host/probe UTC record bytes')
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=records[-1]['observed_utc_epoch_ns'],'actual current UTC follows same-job proof')
    return records,{n:g.sha(raw[n]) for n in EXPIRY_FILES}

def validate_final_expiry(approval,result,outer,batch_attempt,arm_records,expected):
    keys={'kind','final_event','scope','selection','arms','classes','performance_decision','expiry_chain','expiry_chain_sha256','expiry_file_sha256','expiry_batch_admission','expiry_finish','plan_sha256','approval_sha256','provider_sha256','prework_observed_sha256','ci'}
    g.need(approval==expected and approval['kind']=='umpc-resident-kernel-exit-runtime-admission-v1' and approval['scope']==SCOPE and benign.valid_ci(approval['ci']) and approval['ci']['job']=='umpc-resident-kernel-exit-group' and approval['sequence']==scope.GROUPS[approval['selection']['group']] and approval['selection']['sequence']==approval['sequence'],'exact externally rederived approval and finite group/CI scope')
    g.need(type(result) is dict and set(result)==keys and result['kind']=='umpc-resident-kernel-exit-guarded-group-v1' and result['final_event']=='GROUP_GUARD_PASS' and result['scope']==SCOPE and result['approval_sha256']==g.sha(g.canon(expected)+b'\n'),'exact final result kind, scope, schema and original approval digest')
    g.need(type(approval) is dict and type(result) is dict and type(arm_records) is list and [x['mode'] for x in arm_records]==approval['sequence'],'exact final selected sequence')
    for k in ('ci','selection','provider_sha256','plan_sha256','prework_observed_sha256','expiry_chain','expiry_chain_sha256','expiry_file_sha256'):
        g.need(result[k]==approval[k],'exact final approval binding '+k)
    g.need(result['expiry_chain_sha256']==g.sha(g.canon(validate_expiry_chain(result['expiry_chain']))) and result['arms']==arm_records and result['performance_decision']['no_automatic_merge'] is True,'exact final chain and persisted arms')
    g.need(batch_attempt=={'kind':'umpc-batch-attempt-v1','approval_sha256':result['approval_sha256'],'provider_sha256':result['provider_sha256'],'plan_sha256':result['plan_sha256'],'prework_observed_sha256':result['prework_observed_sha256'],'ci':result['ci'],'expiry_admission':result['expiry_batch_admission'],'expiry_chain_sha256':result['expiry_chain_sha256']},'exact consumed batch attempt binds final proof')
    b=result['expiry_batch_admission'];g.need(b==live.evaluate('batch',b['observed_utc_epoch_ns']) and b['observed_utc_epoch_ns']>=result['expiry_chain'][-1]['observed_utc_epoch_ns'],'batch admission follows seven stage proof')
    prev=b['observed_utc_epoch_ns']
    for i,e in enumerate(arm_records):
        g.need(e['index']==i and e['guard_pass'] is True and e['actual_normal_return'] is True and all(e[k]==result[k] for k in ('approval_sha256','provider_sha256','prework_observed_sha256','ci')),'exact independently observed arm bindings')
        prev=validate_arm_expiry_chain([e[k] for k in ('expiry_admission','expiry_inner_admission','expiry_child_launch','expiry_child_finish','expiry_finish')],prev)
        x=e['expiry_validated'];g.need(x==live.evaluate('finish',x['observed_utc_epoch_ns']) and x['observed_utc_epoch_ns']>=prev,'mandatory independently validated post-return stage')
        prev=x['observed_utc_epoch_ns']
    x=result['expiry_finish'];g.need(x==live.evaluate('finish',x['observed_utc_epoch_ns']) and outer==live.evaluate('finish',outer['observed_utc_epoch_ns']) and prev<=x['observed_utc_epoch_ns']<=outer['observed_utc_epoch_ns'],'final shell UTC follows all post-return validations')
    return True

def verify_final_files(workspace,plan_sha,observed_sha,provider_sha):
    import umpc_adapter as adapter,umpc_observe as oracle,paired_batch as controller
    w,proof=root_paths(workspace)
    expected=expected_approval(workspace,plan_sha,observed_sha,provider_sha)
    a_raw=sealed_read(proof/'approval.json',g.MIB);a=g.unique_json(a_raw);approval_sha=g.sha(a_raw)
    g.need(a_raw==g.canon(expected)+b'\n','actual rederived byte-exact source/provider/same-job CI approval from external original digests')
    result_raw=sealed_read(proof/'result.json',g.MIB);r=g.unique_json(result_raw)
    b_raw=sealed_read(proof/'batch-attempt.json',4096);b=g.unique_json(b_raw)
    o_raw=sealed_read(w/'expiry-batch-finish.json',4096);o=g.unique_json(o_raw)
    g.need(all(raw==g.canon(obj)+b'\n' for raw,obj in ((a_raw,a),(result_raw,r),(b_raw,b))) and o_raw==(json.dumps(o,sort_keys=True)+'\n').encode(),'exact immutable final record bytes')
    g.need(r['approval_sha256']==approval_sha and sealed_read(w/'umpc-batch-return.json',g.MIB)==result_raw and expiry_chain(w)==(a['expiry_chain'],a['expiry_file_sha256']),'exact final normal return, approval and seven named stage hashes')
    inventory={'approval.json','batch-attempt.json','result.json'}|{f'arm-{i}-{s}.json' for i in range(len(expected['sequence'])) for s in ('attempt','launch','finish','normal-return','observed')}
    g.need(proof.resolve(strict=True)==proof and {p.name for p in proof.iterdir()}==inventory,'exact final wrapper proof inventory')
    records=[]
    for i,mode in enumerate(expected['sequence']):
        e_raw=sealed_read(proof/f'arm-{i}-observed.json',g.MIB);e=g.unique_json(e_raw)
        g.need(e_raw==g.canon(e)+b'\n','exact persisted arm observed bytes')
        ai,la,fi=[sealed_read(proof/f'arm-{i}-{s}.json',4096,e[f'expiry_child_{s}_sha256']) for s in ('attempt','launch','finish')]
        returned=sealed_read(proof/f'arm-{i}-normal-return.json',g.MIB,e['returned_stdout_sha256']);ret=g.unique_json(returned)
        g.need(returned==g.canon(ret)+b'\n','exact controller-observed actual normal return bytes')
        inner,launch,finish=validate_child_expiry_files(i,mode,expected['ci'],approval_sha,provider_sha,observed_sha,returned,ai,la,fi)
        directory=w/f'umpc-arm-{i}';guard_evidence(directory)
        spec=adapter.Adapter(mode,w,plan_sha,approval_sha,observed_sha,provider_sha,i)
        g.need(spec.verify_provenance() is True,'actual rederived exact pair and original admission')
        d,res,terminal,marker=oracle.verify_arm(spec,ret,directory,e['controller_elapsed_s'])
        replay=controller.observed_event(i,mode,expected,approval_sha,provider_sha,observed_sha,returned,d,res,terminal,marker,e['controller_elapsed_s'],e['expiry_admission'],inner,e['expiry_finish'],launch,finish,e['expiry_validated'],ai,la,fi)
        g.need(e_raw==g.canon(replay)+b'\n','exact independently replayed complete guard/marker/native receipt and event')
        records.append(replay)
    g.need(controller.validate_group_arms(records,expected['sequence']) is True,'exact replayed unique terminals and original clock/resource constraints')
    classes,decision=controller.summarize(records,expected['selection'])
    g.need(r['classes']==classes and r['performance_decision']==decision,'exact replayed all-class performance decision; no substituted summary')
    g.need(validate_final_expiry(a,r,o,b,records,expected) is True and live.require_live('finish')['observed_utc_epoch_ns']>=o['observed_utc_epoch_ns'],'strict actual shell postvalidation expiry')
    return True
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual externally observed harmless prework result')
    ci=benign.ci_context();g.need(ci['job']=='umpc-resident-kernel-exit-group','exact dedicated reviewed job')
    raw=sealed_read(w/observer.OBSERVED,g.MIB,observed_sha)
    g.need(sealed_read(w/'prework-observer-normal-return.json',g.MIB,observed_sha)==raw,'exact sealed original harmless normal stdout')
    p=w/'prework-probe-proof';sealed_read(p/'approval.json',g.MIB);sealed_read(p/'attempt-once.json',4096);guard_evidence(w/'prework-probe-run1',True)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same job direct harmless kernel-stop positive return')
    return ci
def provider_proof(workspace,provider_sha):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual host-authenticated provider digest')
    raw=sealed_read(w/'umpc-provider.json',8*g.MIB,provider_sha);v=g.unique_json(raw)
    g.need(raw==g.canon(v)+b'\n' and sealed_read(w/'umpc-provider-sha.txt',128)==(provider_sha+'\n').encode() and sealed_read(w/'umpc-group.json',4096)==g.canon(v['selection'])+b'\n','exact sealed provider and selection bound to original external digest')
    g.need(v['selection']==provider.selection(w) and provider.verify_provider(v) is True and provider.verify_kernel_qualification(w/'kernel-qualification.zip') is True,'actual source/qualification and prior independently verified harmless proof')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);p=provider_proof(workspace,provider_sha);expiry,expiry_hashes=expiry_chain(workspace)
    w,_=root_paths(workspace);sel=provider.selection(w)
    return {'kind':'umpc-resident-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':sel['sequence'],'selection':sel,'prework_protocol':h.PREWORK_PROTOCOL,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'expiry_chain':expiry,'expiry_chain_sha256':g.sha(g.canon(expiry)),'expiry_file_sha256':expiry_hashes,'ci':ci,'persisted_reload_timing':False,'prior_no_donor_static_run':52903211972}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=sealed_read(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact consumed reviewed runtime envelope')
    return True
