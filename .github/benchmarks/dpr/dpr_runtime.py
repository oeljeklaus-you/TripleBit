"""Exact two distinct-job DPR three primary ABBA cohorts. No native on import."""
import argparse,os,pathlib,stat,sys,time
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import observe_prework_probe as benign
import receipt_oracle as oracle
import prepare_dpr_provider as provider
import samegraph_parent_observer as parent
import terminal_verify as tv
CODE=pathlib.Path('/bench-code');WORK=pathlib.Path('/bench');INPUT=pathlib.Path('/bench-input')
PROOF=WORK/'dpr-proof';RESULT=WORK/'dpr-result';PRODUCT=WORK/'dpr-product'
SEQ=('off','on','on','off')
HEAD='45f3f380f90f156af6e54a17f1c089c9fd9027e0';TREE='a809689dcc91ba624b4cca67e263b00a260a8ca2'
QUAL='dfbc2d311126456afccbeeff2a611e6903b84c8d'
need=g.need
def group():
    job=normal.ci_context()['job'];need(job in ('dpr-subject','dpr-dual','dpr-write'),'three explicit distinct job IDs only')
    return {'dpr-subject':'subject','dpr-dual':'dual','dpr-write':'write-stage'}[job]
def plan(digest):
    need(__debug__,'receipt parser must not run optimized Python')
    need(CODE.resolve(strict=True)==CODE and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact readonly reviewed code')
    raw=g.read_regular(CODE/'dpr-plan.json',g.MIB,digest);p=g.unique_json(raw)
    need(p['kind']=='dpr-exact-nohook-primary-three-cohort-v1' and p['source']['head']==HEAD and p['source']['tree']==TREE and p['qualified']['head']==QUAL and p['source']['parent']==QUAL and p['protocol']==h.PREWORK_PROTOCOL and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['schedule']==list(SEQ) and p['synthetic_only'] is True and p['no_main_release'] is True and p['same_job_harmless_required'] is True,'exact fixed source scope and unchanged guard')
    a=p['groups'][normal.ci_context()['job']];need(a['shape']=='dense' and a['op']==group(),'exact distinct job fixed primary cohort')
    n,old,new,results=oracle.expected('dense',group())
    need(a['rows']==n and a['before_sha256']==old and a['after_sha256']==new and a['calls']==len(results) and a['max_stdout_bytes']<g.OUTPUT_MAX,'exact independent primary workload')
    expected={sh+'/'+op for sh in oracle.SHAPES for op in oracle.READS}|{sh+'/build' for sh in oracle.SHAPES}|{sh+'/'+op for sh in oracle.SHAPES if oracle.SHAPES[sh][1] for op in ('write-stage','topology-stage')}
    need(set(p['all_predeclared_cohorts'])==expected and len(expected)==38 and set(p['groups'])=={'dpr-subject','dpr-dual','dpr-write'} and p['thresholds']['phase2_only_if_primary_clear_and_fresh_review'] is True and p['thresholds']['all38_mandatory_before_promotion'] is True,'all38 source predeclared cohorts preserved')
    for f,h_ in p['code'].items():g.read_regular(CODE/f,g.MIB,h_)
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
    need(m==proof['manifest'] and m['source_commit']==HEAD and m['source_tree']==TREE and m['parent']==QUAL and m['native_executions']==0 and m['different_core_objects']==['src/query/algebra.cpp.o','src/query/execution.cpp.o','src/query/explore.cpp.o','src/query/parallel/parallel_scan.cpp.o','src/storage/scan.cpp.o','src/storage/snapshot.cpp.o','src/storage/storage.cpp.o'] and m['macro_off']==[] and m['macro_on']==['-DTRIPLEBIT_EXPERIMENTAL_DENSE_PREDICATE_RANK=1'],'actual independently verified exact ABI pair')
    need(g.sha(files['model.json'])==m['model_result_sha256'] and g.sha(g.read_regular(CODE/'receipt_oracle.py',g.MIB))==m['model_source_sha256'],'exact static oracle identity')
    need(set(m['pair'])=={'off','on'} and m['pair']['off']['compile_tokens_sha256']==m['pair']['on']['compile_tokens_sha256'] and m['pair']['off']['link_tokens_sha256']==m['pair']['on']['link_tokens_sha256'],'normalized one-macro exact')
    checks={}
    for line in files['SHA256SUMS'].decode().splitlines():
        d,n=line.split('  ',1);need(n in files and n not in checks and d==g.sha(files[n]),'exact checksum');checks[n]=d
    need(set(checks)==set(files)-{'SHA256SUMS'},'complete member sums')
    if materialize:PRODUCT.mkdir(mode=0o700)
    need(PRODUCT.resolve(strict=True)==PRODUCT,'exact materialized product directory')
    for mode in ('off','on'):
        b=m['pair'][mode]['binary'];name=b['file'];dest=PRODUCT/name
        need(name=='dpr-matched-'+mode and b['sha256']==g.sha(files[name]) and b['bytes']==len(files[name]) and files[name][:6]==b'\x7fELF\x02\x01','exact actual native binary')
        if materialize:g.write_new(dest,files[name]);os.chmod(dest,0o500)
        need(g.read_regular(dest,16*g.MIB,b['sha256'])==files[name],'exact materialized pinned ELF')
    need({x.name for x in PRODUCT.iterdir()}=={'dpr-matched-off','dpr-matched-on'},'exact materialized input only')
    return m
def observation(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),p['code']['prework_probe.py'],p['code']['observe_prework_probe.py'],normal.ci_context(),digest)
def envelope(p,plan_sha,obs_sha):
    v=observation(p,obs_sha)
    return {'kind':'dpr-primary-observed-admission-v1','source':HEAD,'tree':TREE,'group':group(),'ci':normal.ci_context(),'sequence':list(SEQ),'plan_sha256':plan_sha,'provider_verification_sha256':provider_record(p),'actual_same_job_observation_sha256':obs_sha,'actual_benign_terminal_sha256':v['terminal_sha256']}
def approval(p,plan_sha,digest):
    raw=g.read_regular(PROOF/'admission.json',g.MIB,digest);x=g.unique_json(raw)
    need(raw==g.canon(envelope(p,plan_sha,x['actual_same_job_observation_sha256']))+b'\n','actual same-job observed bound group approval')
    return x
def key(i):return f'{i+1:02d}-{SEQ[i]}'
def parsed(raw,mode):
    return {'verified':True,'mode':mode,'shape':'dense','operation':group(),**oracle.parse(raw,'dense',group(),mode)}
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    allocator='single-arena'
    def __init__(self,i,p,ps,ap):
        self.i=i;self.mode=SEQ[i];self.p=p;self.plan_sha=ps;self.approval_sha=ap
        self.scope='DPR primary dense '+group()+' '+key(i)+' exact synthetic read or serial private stage only'
        b=verify_pair(p)['pair'][self.mode]['binary'];self.binary=PRODUCT/b['file'];self.binary_sha=b['sha256'];self.binary_size=b['bytes'];self.argv=[str(self.binary),'dense',group()]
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
    exact={'kind':'dpr-primary-observed-controller-v1','group':group(),'ci':normal.ci_context(),'key':key(i),'returncode':0,'approval_sha256':ap,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(out),'stderr_sha256':g.sha(err),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':elapsed}
    need(h.validate_completion(returned,raw,completion,out,err,status,elapsed)==t and tv.verify_exit_race_terminal(t),'actual positive prior prework and normal exit')
    if att is None:g.write_new(q/'observed.json',g.canon(exact)+b'\n')
    else:need(att==exact,'exact prior controller observation normal return')
    return {'mode':SEQ[i],'group':group(),'ci':normal.ci_context(),'result':t['result'],'peak_aggregate_rss':t['peak_aggregate_rss'],'parent_observation':tele,'terminal_sha256':g.sha(raw),'stdout_sha256':g.sha(out)}
def previous(i,p,ps,ap):
    need({x.name for x in RESULT.iterdir()}=={key(j) for j in range(i)},'exact fresh prefix no retries')
    return [read_arm(j,p,ps,ap) for j in range(i)]
def controller(i,p,ps,ap):
    previous(i,p,ps,ap);spec=Adapter(i,p,ps,ap);r=h.run_prework_arm(WORK,RESULT/key(i),spec,WORK/'dpr-exclusive.lock')
    print(g.canon(r).decode(),flush=True);return 0 if r['final_event']=='PASS' else 2
def summarize(arms,p,grp):
    need(len(arms)==4 and [x['mode'] for x in arms]==list(SEQ) and all(x['group']==grp and x['ci']==arms[0]['ci'] for x in arms),'exact same-cohort host ABBA')
    n,old,new,spec=oracle.expected('dense',grp);results=[a['result'] for a in arms]
    need(all(x['count']==len(spec) and x['shape']=='dense' and x['operation']==grp and len(x['samples_ns'])==len(spec) and sum(x['samples_ns'])==x['api_sum_ns'] for x in results),'all exact independently parsed per-call counts/samples and RDF')
    adequate=all(x['api_sum_ns']>=100_000_000 and x['wall_ns']>=100_000_000 for x in results)
    pairs=[];rss=[];status='HOLD-short-all-four'
    for a,b in ((arms[0],arms[1]),(arms[3],arms[2])):
        x,y=a['peak_aggregate_rss'],b['peak_aggregate_rss'];rss.append({'off_bytes':x,'on_bytes':y,'growth_pct':100*(y/x-1),'adverse':y-x>max(8388608,.1*x)})
        if adequate:
            x,y=a['result'],b['result']
            pairs.append({'api_ops_per_second_gain_pct':100*(x['api_sum_ns']/y['api_sum_ns']-1),'harness_wall_completion_gain_pct':100*(x['wall_ns']/y['wall_ns']-1),'p50_reduction_pct':100*(1-y['p50_ns']/x['p50_ns']),'p95_reduction_pct':100*(1-y['p95_ns']/x['p95_ns']),'p99_regression_pct':100*(y['p99_ns']/x['p99_ns']-1)})
    if adequate:
        if any(q['p99_regression_pct']>5 for q in pairs):status='HOLD-P99-review'
        elif any(q['adverse'] for q in rss):status='HOLD-RSS-review'
        elif grp=='write-stage':status='no-material-stage-adverse' if all(q['api_ops_per_second_gain_pct']>=-5 and q['p95_reduction_pct']>=-5 for q in pairs) else 'HOLD-stage-adverse'
        else:status='candidate-primary-read-positive' if all(q['api_ops_per_second_gain_pct']>=10 and q['p95_reduction_pct']>=10 for q in pairs) else 'HOLD-target'
    return {'kind':'dpr-primary-actual-complete-abba-v1','group':grp,'shape':'dense','scope':'per-query Store API latency or whole MemorySession private stage latency; harness wall includes independent verifier and parse for reads; not true concurrent writer/publication/durable','all_four_adequate':adequate,'exact_rows':n,'before_rdf_sha256':old,'after_rdf_sha256':new,'accepted_calls':len(spec),'status':status,'pairs_if_adequate':pairs,'whole_process_peak_rss_pairs':rss,'p99_over20_review':adequate and any(q['p99_regression_pct']>20 for q in pairs),'phase2_requires_all_three_primary_clear_and_fresh_root_review':True,'all38_predeclared_required_before_adoption':True,'auto_merge':False,'arms':arms}
def run(p,ps,obs):
    need(WORK.resolve(strict=True)==WORK and not PRODUCT.exists() and not PROOF.exists() and not RESULT.exists(),'fresh workspace no retry')
    v=envelope(p,ps,obs);verify_pair(p,True);PROOF.mkdir(mode=0o700);raw=g.canon(v)+b'\n';ap=g.sha(raw);g.write_new(PROOF/'admission.json',raw);RESULT.mkdir(mode=0o700)
    rows=[];env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')}
    for i in range(4):
        previous(i,p,ps,ap);spec=Adapter(i,p,ps,ap);t=time.monotonic()
        args=[sys.executable,'-B',str(CODE/'dpr_runtime.py'),'--plan-sha256',ps,'--approval-sha256',ap,'--arm',str(i)]
        child,col=parent.capture(args,env,WORK,spec.binary);elapsed=time.monotonic()-t
        q=RESULT/key(i);tp=q/'terminal.json';terminal=g.unique_json(g.read_regular(tp,g.MIB)) if tp.is_file() and not tp.is_symlink() else None
        tele=col.report(terminal)
        if q.is_dir() and not q.is_symlink():g.write_new(q/'parent-memory-observation.json',g.canon(tele)+b'\n')
        if child.returncode!=0 or child.stderr or not child.stdout.endswith(b'\n') or child.stdout.count(b'\n')!=1 or not 0<elapsed<g.DEADLINE:
            g.write_new(WORK/'dpr-hold.json',g.canon({'kind':'dpr-primary-runtime-hold-v1','group':group(),'completed_prior':len(rows),'key':key(i),'returncode':child.returncode,'no_comparison':True})+b'\n');raise g.Hold('actual arm HOLD, no next arm')
        try:
            rows.append(read_arm(i,p,ps,ap,g.unique_json(child.stdout),elapsed))
        except (g.Hold,RuntimeError,ValueError,KeyError,TypeError,IndexError) as exc:
            g.write_new(WORK/'dpr-hold.json',g.canon({'kind':'dpr-primary-runtime-hold-v1','group':group(),'completed_prior':len(rows),'key':key(i),'failure':type(exc).__name__,'no_comparison':True})+b'\n');raise
    out=summarize(rows,p,group());out.update(plan_sha256=ps,approval_sha256=ap,ci=normal.ci_context(),same_job_harmless=True)
    g.write_new(WORK/'dpr-summary.json',g.canon(out)+b'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4));x=ap.parse_args();p=plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'exact actual external observation');run(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'exact arm approval only');sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
