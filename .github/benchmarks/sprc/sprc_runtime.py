"""Exact three distinct-job SPRC lossless ABBA groups. No native on import."""
import argparse,os,pathlib,stat,sys,time
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import observe_prework_probe as benign
import receipt_oracle as oracle
import benchmark_sprc_fused_control_receipts as controls
import prepare_sprc_provider as provider
import samegraph_parent_observer as parent
import terminal_verify as tv
CODE=pathlib.Path('/bench-code');WORK=pathlib.Path('/bench');INPUT=pathlib.Path('/bench-input')
PROOF=WORK/'sprc-proof';RESULT=WORK/'sprc-result';PRODUCT=WORK/'sprc-product'
SEQ=('off','on','on','off')
HEAD='cf67bdd97ee1461572a377c22a016c91c30948d1';TREE='97a10bf6c02016fb74e002d90be084004e676dba'
QUAL='3c8f9b8fd56628b1614b847117354ca2480466c4'
need=g.need
def group():
    from prepare_approval import intended_ci
    intended_ci(normal.ci_context())
    return 'C'
def schedule(grp):return controls.expected() if grp=="C" else oracle.schedule(grp)
def group_bounds(grp):return controls.bounds() if grp=="C" else oracle.bounds(grp)
def plan(digest):
    need(CODE.resolve(strict=True)==CODE and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact readonly reviewed code')
    raw=g.read_regular(CODE/'sprc-plan.json',g.MIB,digest);p=g.unique_json(raw)
    need(p['kind']=='sprc-fused-range-current-b1-lossless-three-group-runtime-v1' and p['source']['head']==HEAD and p['source']['tree']==TREE and p['qualified']['head']==QUAL and p['source']['parent']==QUAL and p['protocol']==h.PREWORK_PROTOCOL and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['schedule']==list(SEQ) and p['synthetic_only'] is True and p['no_main_release'] is True and p['same_job_harmless_required'] is True,'exact fixed source scope and unchanged guard')
    need(p['compensation_c_only']=={'original_run':52749488724,'original_job':163262565768,'original_failure_proof_sha256':'779e260a7529a77a2cf67988a964a1e0286d8075ce4efcc50812c5eae169af80','original_no_native':True,'new_job':'sprc-c'},'exact original no-native HOLD and C-only scope')
    b=group_bounds(group());a=p['groups'][normal.ci_context()['job']]
    need(a=={'group':group(),'classes':b['classes'],'calls':b['all_calls'],'max_stdout':b['bounded_ascii_receipt_bytes']},'exact distinct job fixed group and capacity')
    need(set(p['groups'])=={'sprc-a','sprc-b','sprc-c'} and sum(q['calls'] for q in p['groups'].values())==2170880 and sum(q['classes'] for q in p['groups'].values())==34,'all fixed original work')
    need(p['thresholds']['all_four_per_class_api_and_wall_required'] is True and p['thresholds']['strict_adoption_p99_review_pct']==5 and p['thresholds']['raw_p99_regression_review_pct']==20,'exact all-four/tail gates')
    for f,s in p['code'].items():g.read_regular(CODE/f,g.MIB,s)
    return p
def provider_record(p):
    d=INPUT/'provider';need(d.resolve(strict=True)==d and os.statvfs(d).f_flag&os.ST_RDONLY,'readonly actual source metadata')
    files={f'{k}-{n}.json' for k in ('full','build') for n in ('run','jobs')}|{'qualified-commit.json','build-commit.json','build-artifacts.json','full-artifacts.json','verification.json'}
    need({x.name for x in d.iterdir()}==files,'exact provider metadata inventory')
    got=provider.verify(d);raw=g.read_regular(d/'verification.json',g.MIB)
    need(g.canon(got)+b'\n'==raw,'independent provider actual qualification revalidation')
    return g.sha(raw)
def verify_pair(p,materialize=False):
    need(INPUT.resolve(strict=True)==INPUT and os.statvfs(INPUT).f_flag&os.ST_RDONLY,'exact readonly artifact mount')
    raw=g.read_regular(INPUT/'pair.zip',32*g.MIB,p['artifact']['sha256']);files=provider.archive(raw,p)
    m=g.unique_json(files['manifest.json']);proof=g.unique_json(g.read_regular(CODE/'pair-proof.json',g.MIB,p['pair_proof_sha256']))
    need(m==proof['manifest'] and m['source_commit']==HEAD and m['source_tree']==TREE and m['parent']==QUAL and m['native_executions']==0 and m['different_core_objects']==['src/storage/storage.cpp.o'] and m['macro_off']==['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'] and m['macro_on']==m['macro_off']+['-DTRIPLEBIT_EXPERIMENTAL_ADAPTIVE_POSTING_DIRECTORY=1'],'actual independently verified exact ABI pair')
    need(g.sha(files['model.json'])==m['model_result_sha256'] and g.sha(g.read_regular(CODE/'receipt_oracle.py',g.MIB))==m['model_source_sha256'],'exact static oracle identity')
    need(g.sha(files['control-model.json'])==m['control_model_result_sha256'] and g.sha(g.read_regular(CODE/'benchmark_sprc_fused_control_receipts.py',g.MIB))==m['control_model_source_sha256'] and g.sha(g.read_regular(CODE/'benchmark_sprc_adaptive_buffer_receipts.py',g.MIB))==m['model_source_sha256'],'exact separate control oracle and original source identity')
    need(proof['prior_off_exact'] is True and m['prior_off_all_21_core_objects_exact'] and m['prior_ab_off_helper_object_exact'] and g.sha(files['codegen.json'])==m['codegen_report_sha256'] and g.sha(files['linked-cursor-layout.json'])==m['linked_cursor_layout_sha256'],'exact prior OFF and actual codegen proof')
    need(set(m['pair'])=={'off','on'} and m['pair']['off']['compile_tokens_sha256']==m['pair']['on']['compile_tokens_sha256'] and m['pair']['off']['link_tokens_sha256']==m['pair']['on']['link_tokens_sha256'] and m['pair']['off']['controls']['link_tokens_sha256']==m['pair']['on']['controls']['link_tokens_sha256'],'normalized one-macro exact')
    checks={}
    for line in files['SHA256SUMS'].decode().splitlines():
        d,n=line.split('  ',1);need(n in files and n not in checks and d==g.sha(files[n]),'exact checksum');checks[n]=d
    need(set(checks)==set(files)-{'SHA256SUMS'},'complete member sums')
    if materialize:PRODUCT.mkdir(mode=0o700)
    need(PRODUCT.resolve(strict=True)==PRODUCT,'exact materialized product directory')
    for mode in ('off','on'):
        for cohort,record in (('AB',m['pair'][mode]),('C',m['pair'][mode]['controls'])):
            b=record['binary'];name=b['file'];dest=PRODUCT/name
            expected=('sprc-adaptive-buffered-' if cohort=='AB' else 'sprc-fused-controls-')+mode
            need(name==expected and b['sha256']==g.sha(files[name]) and b['bytes']==len(files[name]) and files[name][:6]==b'\x7fELF\x02\x01','exact actual native binary')
            if materialize:g.write_new(dest,files[name]);os.chmod(dest,0o500)
            need(g.read_regular(dest,16*g.MIB,b['sha256'])==files[name],'exact materialized pinned ELF')
    need({x.name for x in PRODUCT.iterdir()}=={prefix+mode for prefix in ('sprc-adaptive-buffered-','sprc-fused-controls-') for mode in ('off','on')},'exact four materialized inputs only')
    return m
def observation(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),p['code']['prework_probe.py'],p['code']['observe_prework_probe.py'],normal.ci_context(),digest)
def envelope(p,plan_sha,obs_sha):
    v=observation(p,obs_sha)
    return {'kind':'sprc-fused-range-current-b1-group-observed-admission-v1','source':HEAD,'tree':TREE,'group':group(),'ci':normal.ci_context(),'sequence':list(SEQ),'plan_sha256':plan_sha,'provider_verification_sha256':provider_record(p),'actual_same_job_observation_sha256':obs_sha,'actual_benign_terminal_sha256':v['terminal_sha256']}
def approval(p,plan_sha,digest):
    raw=g.read_regular(PROOF/'admission.json',g.MIB,digest);x=g.unique_json(raw)
    need(raw==g.canon(envelope(p,plan_sha,x['actual_same_job_observation_sha256']))+b'\n','actual same-job observed bound group approval')
    return x
def key(i):return f'{i+1:02d}-{SEQ[i]}'
def parsed(raw,mode):
    return {'verified':True,**(controls.parse(raw,mode.upper()) if group()=='C' else oracle.parse(raw,mode.upper(),group()))}
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    allocator='single-arena'
    def __init__(self,i,p,ps,ap):
        self.i=i;self.mode=SEQ[i];self.p=p;self.plan_sha=ps;self.approval_sha=ap
        self.scope='SPRC fused range current B1 lossless group '+group()+' '+key(i)+' exact synthetic read only'
        record=verify_pair(p)['pair'][self.mode];b=(record['controls'] if group()=='C' else record)['binary'];self.binary=PRODUCT/b['file'];self.binary_sha=b['sha256'];self.binary_size=b['bytes'];self.argv=[str(self.binary),group()]
        self.artifact_roots=(PRODUCT,PROOF,WORK/'prework-benign-input',WORK/'prework-probe-proof',WORK/'prework-probe-run1',*(RESULT/key(j) for j in range(i)))
    def verify_ordinary_ci(self):
        return plan(self.plan_sha)==self.p and bool(provider_record(self.p))
    def verify_runtime_approval(self):
        return approval(self.p,self.plan_sha,self.approval_sha)['group']==group()
    def verify_provenance(self):
        verify_pair(self.p);return self.verify_ordinary_ci() and self.verify_runtime_approval()
    def verify_receipts(self,stdout,stderr):
        need(not stderr and stdout.startswith(h.PREWORK_READY) and stdout.count(h.PREWORK_READY)==1,'exact one fixed marker and empty stderr')
        return parsed(stdout,self.mode)
def telemetry(tele,t):
    need(tele['kind']=='samegraph-single-arena-parent-observation-v1' and tele['allocator_requested']=='single-arena' and tele['native_live_allocator_env_verified'] is True and tele['native_live_allocator_env_mismatch'] is False and tele['supported'] is True and tele['native_identity']==t['positive_exec']['identity'] and tele['verified_samples']>0 and tele['environment_sample_counts']['match']>0 and tele['environment_sample_counts']['mismatch']==0 and tele['sampled_vm_peak_max_bytes']>0,'actual same allocator and child identity memory telemetry')
def read_arm(i,p,ps,ap,returned=None,observed_elapsed=None):
    q=RESULT/key(i);raw=g.read_regular(q/'terminal.json',g.MIB);t=g.unique_json(raw)
    out=g.read_regular(q/'native.stdout',g.OUTPUT_MAX,t['stdout_sha256']);err=tv.empty_capture(q/'native.stderr');status=tv.empty_capture(q/'gate-status.partial');completion=g.read_regular(q/'completion.json',4096)
    tele_raw=g.read_regular(q/'parent-memory-observation.json',g.MIB);tele=g.unique_json(tele_raw);telemetry(tele,t)
    spec=Adapter(i,p,ps,ap);need(spec.verify_provenance() and spec.verify_receipts(out,err)==t['result'] and t['scope']==spec.scope,'exact same source, group and independent complete lossless receipt')
    st=spec.binary.stat();need(t['positive_exec']['actual_exe']==[st.st_dev,st.st_ino],'same actual executable inode')
    if returned is None:
        att=g.unique_json(g.read_regular(q/'observed.json',g.MIB));elapsed=att['elapsed_s'];returned={**t,'final_event':'PASS'}
    else:
        elapsed=observed_elapsed;att=None
    exact={'kind':'sprc-fused-range-current-b1-observed-controller-v1','group':group(),'ci':normal.ci_context(),'key':key(i),'returncode':0,'approval_sha256':ap,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(out),'stderr_sha256':g.sha(err),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':elapsed}
    need(h.validate_completion(returned,raw,completion,out,err,status,elapsed)==t and tv.verify_exit_race_terminal(t),'actual positive prior prework and normal exit')
    if att is None:g.write_new(q/'observed.json',g.canon(exact)+b'\n')
    else:need(att==exact,'exact prior controller observation normal return')
    return {'mode':SEQ[i],'group':group(),'ci':normal.ci_context(),'result':t['result'],'peak_aggregate_rss':t['peak_aggregate_rss'],'parent_observation':tele,'terminal_sha256':g.sha(raw),'stdout_sha256':g.sha(out)}
def previous(i,p,ps,ap):
    need({x.name for x in RESULT.iterdir()}=={key(j) for j in range(i)},'exact fresh prefix no retries')
    return [read_arm(j,p,ps,ap) for j in range(i)]
def controller(i,p,ps,ap):
    previous(i,p,ps,ap);spec=Adapter(i,p,ps,ap);r=h.run_prework_arm(WORK,RESULT/key(i),spec,WORK/'sprc-exclusive.lock')
    print(g.canon(r).decode(),flush=True);return 0 if r['final_event']=='PASS' else 2
def summarize(arms,p,grp):
    need(len(arms)==4 and [x['mode'] for x in arms]==list(SEQ) and all(x['group']==grp and x['ci']==arms[0]['ci'] for x in arms),'exact same-group host ABBA')
    policy_keys=('SO_HIGH','SO_RAW','OS_HIGH','OS_RAW') if grp=='C' else ('SO','OS')
    need(all(set(a['result']['policy'])==set(policy_keys) for a in arms),'actual preclock complete policy')
    for direction in policy_keys:
        records=[a['result']['policy'][direction] for a in arms]
        need(records[0]==records[3] and records[1]==records[2],'exact same-mode preclock geometry/capacity')
        fixed=('first_group','raw_bytes','raw_capacity','count_size','count_capacity','second_group','second_rank')
        need(all(all(r[k]==records[0][k] for k in fixed) for r in records),'same raw topology and capacity across mode')
    target=set(p['thresholds']['targeted_classes']);result=[]
    for i,shape in enumerate(schedule(grp)):
        c=[a['result']['classes'][i] for a in arms]
        need(all(all(x[k]==v for k,v in shape.items()) and x['actual_count']==shape['calls'] for x in c),'all calls exact same class')
        adequate=all(x['adequate_all_call_duration'] and x['sum_ns_all_calls']>=100_000_000 and x['class_wall_ns']>=100_000_000 for x in c)
        pairs=[]
        if adequate:
            for x,y in ((c[0],c[1]),(c[3],c[2])):
                pairs.append({'ops_per_second_gain_pct':100*(y['timed_ops_per_second_all_calls']/x['timed_ops_per_second_all_calls']-1),'wall_ops_per_second_gain_pct':100*(y['class_wall_ops_per_second']/x['class_wall_ops_per_second']-1),'p50_reduction_pct':100*(1-y['p50_ns']/x['p50_ns']),'p95_reduction_pct':100*(1-y['p95_ns']/x['p95_ns']),'p99_regression_pct':100*(y['p99_ns']/x['p99_ns']-1)})
        tail=adequate and any(x['p99_regression_pct']>5 for x in pairs)
        severe_tail=adequate and any(x['p99_regression_pct']>20 for x in pairs)
        name=shape['name'];status='HOLD-short-all-four' if not adequate else 'HOLD-P99-review' if tail else ('candidate-positive' if all(x['ops_per_second_gain_pct']>=10 and x['wall_ops_per_second_gain_pct']>=-5 and x['p95_reduction_pct']>=10 for x in pairs) else 'HOLD-target') if name in target else ('no-material-adverse' if all(x['ops_per_second_gain_pct']>=-5 and x['wall_ops_per_second_gain_pct']>=-5 and x['p95_reduction_pct']>=-5 for x in pairs) else 'HOLD-adverse')
        result.append({'class':name,'sample_unit':c[0]['sample_unit'],'all_four_adequate':adequate,'target':name in target,'paired_percent_if_adequate':pairs,'strict_p99_review':tail,'p99_over20_review':severe_tail,'status':status,'arms':c})
    rss=[]
    for a,b in ((arms[0],arms[1]),(arms[3],arms[2])):
        x,y=a['peak_aggregate_rss'],b['peak_aggregate_rss'];rss.append({'off_bytes':x,'on_bytes':y,'growth_pct':100*(y/x-1),'adverse':y-x>max(8388608,.1*x)})
    return {'kind':'sprc-fused-range-current-b1-actual-group-abba-v1','group':grp,'class_results':result,'whole_process_peak_rss_pairs':rss,'group_diagnostic_gate':all(c['status'] in ('candidate-positive','no-material-adverse') for c in result) and not any(x['adverse'] for x in rss),'source_only_read_diagnostic_not_merge':True,'maintenance_build_update_rss_required':True,'independent_confirmation_required':True,'auto_merge':False,'chronology_available':False,'no_cross_group_host_ratio':True,'arms':arms}
def run(p,ps,obs):
    need(WORK.resolve(strict=True)==WORK and not PRODUCT.exists() and not PROOF.exists() and not RESULT.exists(),'fresh workspace no retry')
    v=envelope(p,ps,obs);verify_pair(p,True);PROOF.mkdir(mode=0o700);raw=g.canon(v)+b'\n';ap=g.sha(raw);g.write_new(PROOF/'admission.json',raw);RESULT.mkdir(mode=0o700)
    rows=[];env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')}
    for i in range(4):
        previous(i,p,ps,ap);spec=Adapter(i,p,ps,ap);t=time.monotonic()
        args=[sys.executable,'-B',str(CODE/'sprc_runtime.py'),'--plan-sha256',ps,'--approval-sha256',ap,'--arm',str(i)]
        child,col=parent.capture(args,env,WORK,spec.binary);elapsed=time.monotonic()-t
        q=RESULT/key(i);tp=q/'terminal.json';terminal=g.unique_json(g.read_regular(tp,g.MIB)) if tp.is_file() and not tp.is_symlink() else None
        tele=col.report(terminal)
        if q.is_dir() and not q.is_symlink():g.write_new(q/'parent-memory-observation.json',g.canon(tele)+b'\n')
        if child.returncode!=0 or child.stderr or not child.stdout.endswith(b'\n') or child.stdout.count(b'\n')!=1 or not 0<elapsed<g.DEADLINE:
            g.write_new(WORK/'sprc-hold.json',g.canon({'kind':'sprc-fused-range-current-b1-runtime-hold-v1','group':group(),'completed_prior':len(rows),'key':key(i),'returncode':child.returncode,'no_comparison':True})+b'\n');raise g.Hold('actual arm HOLD, no next arm')
        try:
            rows.append(read_arm(i,p,ps,ap,g.unique_json(child.stdout),elapsed))
        except (g.Hold,RuntimeError,ValueError,KeyError,TypeError,IndexError) as exc:
            g.write_new(WORK/'sprc-hold.json',g.canon({'kind':'sprc-fused-range-current-b1-runtime-hold-v1','group':group(),'completed_prior':len(rows),'key':key(i),'failure':type(exc).__name__,'no_comparison':True})+b'\n');raise
    out=summarize(rows,p,group());out.update(plan_sha256=ps,approval_sha256=ap,ci=normal.ci_context(),same_job_harmless=True)
    g.write_new(WORK/'sprc-summary.json',g.canon(out)+b'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4));x=ap.parse_args();p=plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'exact actual external observation');run(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'exact arm approval only');sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
