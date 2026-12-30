"""Fixed same-graph 128 accepted-ID comparator; no generic CLI/commands or retry."""
from __future__ import annotations
import argparse, io, json, math, os, pathlib, re, stat, subprocess, sys, time, zipfile
import recovery_guard as g
import prework_guard as h
import benign_probe as bp
import samegraph_adapter as a
from samegraph_ci_probe_verify import verify_probe
import samegraph_parent_observer as parent_observer
HERE=pathlib.Path(__file__).resolve().parent
NEED=g.need
ANCHOR_SHA='3ef1e46e4a237c61f0bc0e06fd6fda8e8ab13b110d7084cd05a3af8c236c62c5'
SCOPE='samegraph above fixed 128 accepted-ID serial equal-work comparator; OFF ON ON OFF, no historical timing or multiwriter claim'
SEQUENCE=(('frozen-off','controls',1),('frozen-on','controls',1),('frozen-off','equal-work',1),('frozen-on','equal-work',1),('frozen-on','equal-work',2),('frozen-off','equal-work',2))
SOURCE_FILES=('same_graph_baseline.cpp','model.py','inputs.json','qualify.py','same-graph-baseline-validation.yml','base-CMakeLists.txt')
PIN_ENV={
 'TRIPLEBIT_CI_GUARD_SHA256':'recovery_guard.py','TRIPLEBIT_CI_PROBE_SHA256':'benign_probe.py','TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256':'prework_guard.py',
 'TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256':'prework_probe.py','TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256':'observe_prework_probe.py','TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256':'benign_prework.cpp',
 'TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256':'samegraph_adapter.py','TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256':'samegraph_ci_probe_verify.py','TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256':'samegraph_parent_observer.py',
 'TRIPLEBIT_CI_SG_EQUAL_RUNNER_SHA256':'equal_work_runner.py','TRIPLEBIT_CI_SG_EQUAL_PLAN_SHA256':'reviewed-equal-work-plan.json'}
CI_ENV=('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_ACTIONS')
# No execution until exact root-reviewed new plan in read-only mount and current CI context.
def pins():
    NEED(HERE==pathlib.Path('/bench-code') and os.statvfs(HERE).f_flag&os.ST_RDONLY,'exact reviewed immutable code mount')
    for key,name in PIN_ENV.items():
        digest=os.environ.get(key,'');NEED(g.shape(digest),'required independently pinned '+name);g.read_regular(HERE/name,g.MIB,digest)
    return {k:os.environ[k] for k in PIN_ENV}
def strict_workspace(arg):
    p=pathlib.Path(arg);NEED(p==pathlib.Path('/bench') and p.is_dir() and not p.is_symlink() and p.resolve(strict=True)==p,'canonical dedicated CI workspace');return p
def ci_child_env():
    NEED(os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41' and bp.ci_context()['job']=='samegraph-equal-work','exact isolated CI libc/job')
    return {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1',**{k:os.environ[k] for k in CI_ENV},**pins(),'TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256':os.environ['TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256']}
def plan_record():
    digest=os.environ.get('TRIPLEBIT_CI_SG_EQUAL_PLAN_SHA256','');NEED(g.shape(digest),'externally reviewed exact plan SHA');p=g.unique_json(g.read_regular(HERE/'reviewed-equal-work-plan.json',g.MIB,digest))
    expected={'kind':'samegraph-prework-fixed-equal-work-reviewed-plan-v1','authorization_ref':'independent-linux-ci-samegraph-prework-matched128-abba-v1','scope':SCOPE,'source':a.S,'tree':a.T,'ordinary_sha256':a.ORDINARY_SHA,'manifest_sha256':a.MANIFEST_SHA,'product_artifact_id':a.ART_ID,'product_zip_sha256':a.ZIP_SHA,'anchor_sha256':ANCHOR_SHA,'prior_verified_native_run_id':52672619387,'prior_verified_native_artifact_id':18209200229,'prior_verified_native_zip_sha256':'a806af364d8f3daa82be6b8edd90aab688d943a72b6ba7ba781779b528ae43c2','prior_harmless_gate_run_id':52668475350,'benign_build_artifact_id':18205038239,'protocol':h.PREWORK_PROTOCOL,'allocator':'single-arena','sequence':[list(x) for x in SEQUENCE],'limits':bp.LIMITS,'same_job_sg_standalone_required':True,'matched_128_script_only':True,'synthetic_only':True,'no_main_release':True,'first_attempt_only':True,'native_authorized':True,'matched_comparator_only':True,'historical_timing_reuse':False,'true_same_graph_parallel_commit_claim':False}
    NEED(p==expected and bp.ci_context()['job']=='samegraph-equal-work','exact external fixed comparator plan and job');return digest

def setup_source(workspace):
    root=workspace/'samegraph-source';root.mkdir(mode=0o700);(root/'source').mkdir(mode=0o700);packaged=HERE/'source'
    for name in SOURCE_FILES:g.write_new(root/'source'/name,g.read_regular(packaged/'source'/name,g.MIB,a.SRC[name][1]))
    g.write_new(root/'lineage.json',g.read_regular(packaged/'lineage.json',g.MIB,a.LINEAGE_SHA));g.write_new(root/'ordinary-actual-green.json',g.read_regular(packaged/'ordinary-actual-green.json',g.MIB,a.ORDINARY_SHA));a.verify_ordinary_pin(root/'ordinary-actual-green.json',a.ORDINARY_SHA);return root

def materialize(workspace,archive,source):
    archive=pathlib.Path(archive);NEED(archive==pathlib.Path('/bench-input/samegraph.zip') and archive.resolve(strict=True)==archive and os.statvfs(archive.parent).f_flag&os.ST_RDONLY,'fixed reviewed product archive read-only mount')
    raw=g.read_regular(archive,32*g.MIB,a.ZIP_SHA);NEED(len(raw)==a.ZIP_SIZE,'exact provider archive size');root=workspace/'samegraph-artifact';root.mkdir(mode=0o700)
    expect={**{k:(v['sha256'],v['size']) for k,v in a.BINARIES.items()},'manifest.json':(a.MANIFEST_SHA,None),'SHA256SUMS':(a.SUMS_SHA,None)}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        NEED(len(z.infolist())==len(expect) and set(z.namelist())==set(expect),'exact flat member inventory')
        for i in z.infolist():
            name=i.filename;digest,size=expect[name];NEED(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB and (size is None or i.file_size==size),'exact bounded archive member');b=z.read(i);NEED(g.sha(b)==digest and len(b)==i.file_size,'exact member digest');g.write_new(root/name,b)
            if name in a.BINARIES:os.chmod(root/name,0o700)
    g.write_new(root/'artifact.zip',raw);a.check_artifact(root,a.validate_source(source));return root

def stage_anchor(workspace):
    root=workspace/'equal-work-anchor';root.mkdir(mode=0o700);raw=g.read_regular(HERE/'source-anchor/anchor.json',g.MIB,ANCHOR_SHA);p=g.unique_json(raw);g.write_new(root/'anchor.json',raw)
    for n,v in p['files'].items():
        NEED(n in {'terminal.json','completion.json','samegraph-observed-completion.json','native.stdout','native.stderr','gate-status.partial'},'exact allowed anchor member')
        b=g.read_regular(HERE/'source-anchor'/n,g.MIB,v['sha256']) if v['size'] else b''
        NEED(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact independently verified old anchor bytes');g.write_new(root/n,b)
    return root

def verify_anchor(root,model):
    raw=g.read_regular(root/'anchor.json',g.MIB,ANCHOR_SHA);p=g.unique_json(raw)
    NEED(p['kind']=='samegraph-exact-actual-n4-off-accepted-script-v1' and p['source']==a.S and p['tree']==a.T and p['ordinary_sha256']==a.ORDINARY_SHA and p['prior_admission_sha256']=='8627c4a812732639c085e4809b61c65e9ae44b57a1a38e5f33789d789c6d9f27' and p['prior_runtime_head']=='ba659065eed4c1c5b26922cdf3c0d55c4f18deb5' and p['prior_runtime_run_id']==52672619387 and p['prior_runtime_job_id']==163007280617 and p['prior_runtime_artifact_id']==18209200229 and p['prior_result_zip_sha256']=='a806af364d8f3daa82be6b8edd90aab688d943a72b6ba7ba781779b528ae43c2' and p['prior_result_zip_size']==81654 and p['prior_root_verified_summary_sha256']=='88d8c644584ee787e4bdbfc868044662bef0b8ac9795ab0c140024350fec59e8' and p['arm']=='above-grid-n4-frozen-off-a1' and p['prior_n']==4 and p['prior_exact_mode']=='frozen-off' and p['no_historical_timing_reuse'] is True,'exact root-reviewed actual old N4 anchor identity')
    names={'terminal.json','completion.json','samegraph-observed-completion.json','native.stdout','native.stderr','gate-status.partial'};NEED(set(p['files'])==names and {n.name for n in root.iterdir()}==names|{'anchor.json'},'exact anchor inventory')
    for n,v in p['files'].items():
        b=a.empty_capture(root/n) if not v['size'] else g.read_regular(root/n,g.MIB,v['sha256']);NEED(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact anchor bytes')
    body,result=a.prior_arm(root,root/'samegraph-observed-completion.json',p['files']['samegraph-observed-completion.json']['sha256'],'frozen-off','above','grid',4,a.ORDINARY_SHA,p['prior_admission_sha256']);verified=a.grid(model,4,body);ids=verified['accepted_ids'];NEED(ids==p['exact_accepted_ids']==result['accepted_ids'] and len(ids)==len(set(ids))==128 and all(i//4==j for j,i in enumerate(ids)) and verified['counts']=={'accepted':128,'writer_busy':384,'stale':0} and verified['expected_final_bag_sha256']==p['expected_final_bag_sha256']==result['expected_final_bag_sha256']==model.oracle(ids) and verified['raw_attempts']==result['raw_attempts'],'exact 128 accepted IDs from actual verified old RDF ledger, no timing reuse')
    return ids,p['expected_final_bag_sha256']

def admission(workspace):
    plan_sha=plan_record();proof=verify_probe(workspace)
    return {'kind':'samegraph-prework-fixed-equal-work-observed-admission-v1','scope':SCOPE,'plan_sha256':plan_sha,'guard_sha256':a.G_SHA,'prework_guard_sha256':a.PREWORK_GUARD_SHA,'source':a.S,'tree':a.T,'manifest_sha256':a.MANIFEST_SHA,'ordinary_sha256':a.ORDINARY_SHA,'anchor_sha256':ANCHOR_SHA,'runner_sha256':os.environ['TRIPLEBIT_CI_SG_EQUAL_RUNNER_SHA256'],'adapter_sha256':os.environ['TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256'],'allocator':'single-arena','sequence':[list(x) for x in SEQUENCE],'prework_probe_observation_sha256':proof['prework_observation_sha256'],'prework_probe_terminal_sha256':proof['prework_terminal_sha256'],'prework_probe_completion_sha256':proof['prework_completion_sha256'],'prework_probe_evidence_sha256':proof['prework_evidence_sha256'],'ci':proof['ci']}

def key_name(key):return '-'.join(map(str,key))
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,workspace,key,approval_sha):
        NEED(key in SEQUENCE and g.shape(approval_sha),'exact fixed control/replay arm and admission SHA');self.w=workspace;self.mode,self.kind,self.occ=key;self.key=key;self.approval_sha=approval_sha;self.scope=SCOPE+' '+key_name(key);self.allocator='single-arena';self.directory=workspace/'samegraph-artifact';self.source=workspace/'samegraph-source';self.anchor=workspace/'equal-work-anchor';self.binary=self.directory/a.MODES[self.mode];v=a.BINARIES[a.MODES[self.mode]];self.binary_sha=v['sha256'];self.binary_size=v['size'];self.model=None;self.ids=None;self.bag=None;self.argv=[str(self.binary),'above','controls' if self.kind=='controls' else 'equal-work'];self.artifact_roots=(self.directory,self.source,self.anchor,workspace/'prework-probe-proof',workspace/'prework-probe-run1',workspace/'prework-benign-input',*tuple(workspace/'equal-work-results'/key_name(k) for k in SEQUENCE[:SEQUENCE.index(key)]))
    def verify_ordinary_ci(self):a.verify_ordinary_pin(self.source/'ordinary-actual-green.json',a.ORDINARY_SHA);return True
    def verify_runtime_approval(self):
        pins();expected=admission(self.w);raw=g.read_regular(self.source/'equal-work-admission.json',g.MIB,self.approval_sha);NEED(raw==g.canon(expected)+b'\n','exact independently reviewed same-job root scope and SG gate approval');return True
    def verify_provenance(self):
        inp=a.validate_source(self.source);a.check_artifact(self.directory,inp);model=a.load_model(self.source,'above');a.fixture_check(model,inp,'above');ids,bag=verify_anchor(self.anchor,model);self.model=model;self.ids=ids;self.bag=bag
        if self.kind=='equal-work':self.argv=[str(self.binary),'above','equal-work',*map(str,ids)]
        return True
    def verify_receipts(self,stdout,stderr):
        NEED(self.model is not None and self.ids is not None and self.bag is not None,'exact pre-provenance');body=a.body_only(stdout,stderr)
        if self.kind=='controls':r=a.controls(self.model,body,stderr)
        else:r=a.equal_work(self.model,4,body,self.ids,stderr);NEED(r['accepted']==128 and r['accepted_ids']==self.ids and r['expected_final_bag_sha256']==self.bag,'all exact matched serial commits and final old/new graph proof')
        r.update(source=a.S,tree=a.T,manifest_sha256=a.MANIFEST_SHA,ordinary_sha256=a.ORDINARY_SHA,approval_sha256=self.approval_sha,anchor_sha256=ANCHOR_SHA,mode=self.mode,kind=self.kind,occurrence=self.occ,allocator=self.allocator,stdout_sha256=g.sha(stdout),stderr_sha256=g.sha(stderr),body_sha256=g.sha(body),prework_marker_sha256=g.sha(h.PREWORK_READY));return r

def verify_prior(workspace,key,approval_sha):
    target=workspace/'equal-work-results'/key_name(key);raw=g.read_regular(target/'terminal.json',g.MIB);disk=g.unique_json(raw);completion=g.read_regular(target/'completion.json',4096);stdout=g.read_regular(target/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256']);stderr=a.empty_capture(target/'native.stderr');status=a.empty_capture(target/'gate-status.partial');att=g.unique_json(g.read_regular(target/'equal-work-observed-completion.json',g.MIB));expected={'kind':'equal-work-actual-controller-observed-v1','returncode':0,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),'stderr_sha256':g.sha(stderr),'scope':SCOPE,'key':list(key),'approval_sha256':approval_sha,'anchor_sha256':ANCHOR_SHA,'elapsed_s':att['elapsed_s']};NEED(att==expected,'actual independently observed previous fresh controller return envelope');NEED(h.validate_completion({**disk,'final_event':'PASS'},raw,completion,stdout,stderr,status,att['elapsed_s'])==disk and a.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'exact positive prior SG guard, exact arm scope and exit proof');spec=Adapter(workspace,key,approval_sha);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'exact prior arm source/approval');result=spec.verify_receipts(stdout,stderr);NEED(g.canon(result)==g.canon(disk['result']),'exact prior semantic result');return result,disk

def controller(workspace,key,approval_sha):
    pins();plan_record();verify_probe(workspace);NEED(key in SEQUENCE,'exact arm schedule')
    root=workspace/'equal-work-results';expected=[key_name(k) for k in SEQUENCE[:SEQUENCE.index(key)]];NEED({p.name for p in root.iterdir()}==set(expected),'exact fresh sequential prefix; no retries')
    for k in SEQUENCE[:SEQUENCE.index(key)]:verify_prior(workspace,k,approval_sha)
    spec=Adapter(workspace,key,approval_sha);terminal=h.run_prework_arm(workspace,root/key_name(key),spec,workspace/'equal-work-exclusive.lock');print(g.canon(terminal).decode('ascii'),flush=True);return 0 if terminal.get('final_event')=='PASS' else 2

def observe(workspace,key,approval_sha,completed,elapsed):
    NEED(completed.returncode==0 and not completed.stderr and 0<len(completed.stdout)<=8*g.MIB and completed.stdout.endswith(b'\n') and completed.stdout.count(b'\n')==1 and 0<elapsed<g.DEADLINE,'actual bounded normal controller return')
    returned=g.unique_json(completed.stdout);target=workspace/'equal-work-results'/key_name(key);raw=g.read_regular(target/'terminal.json',g.MIB);disk=g.unique_json(raw);completion=g.read_regular(target/'completion.json',4096);stdout=g.read_regular(target/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256']);stderr=a.empty_capture(target/'native.stderr');status=a.empty_capture(target/'gate-status.partial');NEED(h.validate_completion(returned,raw,completion,stdout,stderr,status,elapsed)==disk and a.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'actual normal positive prework, exact arm scope and exit proof')
    spec=Adapter(workspace,key,approval_sha);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'independent exact actual approval/source');rn=spec.verify_receipts(stdout,stderr);NEED(g.canon(rn)==g.canon(disk['result']),'independent exact receipts');ident=disk['positive_exec']['identity'];st=spec.binary.stat();NEED((ident['dev'],ident['ino'])==(st.st_dev,st.st_ino),'actual exact binary inode')
    att={'kind':'equal-work-actual-controller-observed-v1','returncode':0,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),'stderr_sha256':g.sha(stderr),'scope':SCOPE,'key':list(key),'approval_sha256':approval_sha,'anchor_sha256':ANCHOR_SHA,'elapsed_s':elapsed};g.write_new(target/'equal-work-observed-completion.json',g.canon(att)+b'\n');check=verify_prior(workspace,key,approval_sha);NEED(g.canon(check[0])==g.canon(rn),'actual independent observed receipt readback');return rn,disk

def summary(results):
    NEED(len(results)==6 and [x[0] for x in results]==list(SEQUENCE),'complete controls plus ABBA only')
    base=[];matched=[];ids=None;bag=None
    for key,res,disk,tele in results:
        mode,kind,occ=key;NEED(res['verified'] is True and res['anchor_sha256']==ANCHOR_SHA and res['allocator']=='single-arena' and res['mode']==mode and res['kind']==kind and res['occurrence']==occ and tele['native_live_allocator_env_mismatch'] is False and tele['native_live_allocator_env_verified'] is True,'exact verified arm and observed allocator environment')
        row={'mode':mode,'kind':kind,'occurrence':occ,'aggregate_peak_rss_bytes':disk['peak_aggregate_rss'],'parent_memory_observation':tele}
        if kind=='controls':row['typed_outcomes']=res['control_outcomes']
        else:
            if ids is None:ids=res['accepted_ids'];bag=res['expected_final_bag_sha256']
            NEED(ids==res['accepted_ids'] and bag==res['expected_final_bag_sha256'] and res['accepted']==128 and len(ids)==128 and all(z['receipt'][-2:]==[1,1] for z in res['raw_attempts']),'all matched exact accepted IDs, count, 256 edits and final RDF bag')
            row.update(offered=128,accepted=128,writer_busy=0,oom=0,accepted_ids=ids,final_bag_sha256=bag,wall_ns=res['wall_ns'],successful_commits_per_s=res['accepted_per_s'],successful_api_ns=res['all_successful_api']);matched.append(row)
        base.append(row)
    NEED([z['mode'] for z in matched]==['frozen-off','frozen-on','frozen-on','frozen-off'],'actual ABBA matched four arms')
    pairs=[]
    for i,j in ((0,1),(3,2)):
        off,on=matched[i],matched[j];pairs.append({'off_occurrence':off['occurrence'],'on_occurrence':on['occurrence'],'same_commits':128,'successful_commits_per_s_ratio_on_to_off':on['successful_commits_per_s']/off['successful_commits_per_s'],'wall_latency_reduction_percent':100*(1-on['wall_ns']/off['wall_ns']),'successful_p95_reduction_percent':100*(1-on['successful_api_ns']['p95_ns']/off['successful_api_ns']['p95_ns'])})
    return {'kind':'samegraph-prework-matched128-actual-abba-v1','scope':SCOPE,'anchor_sha256':ANCHOR_SHA,'all_six_arms_complete':True,'matched_same_script':True,'same_runner':True,'matched_comparison_allowed':True,'true_same_graph_parallel_commit_claim':False,'historical_timing_reuse':False,'comparison_scope':'two descriptive matched serial pairs on one runner only; not statistical/universal, not concurrent successful commit performance','rows':base,'pairs':pairs}

def run(workspace,archive):
    pins();plan_record();verify_probe(workspace);env=ci_child_env();NEED({p.name for p in workspace.iterdir()}=={'prework-probe-proof','prework-probe-run1','prework-probe-exclusive.lock','prework-probe-observed.json','prework-observer-normal-return.json','prework-benign-input'},'exact pristine workspace after same-job SG harmless gate')
    source=setup_source(workspace);materialize(workspace,archive,source);stage_anchor(workspace);raw=g.canon(admission(workspace))+b'\n';approval_sha=g.sha(raw);g.write_new(source/'equal-work-admission.json',raw);(workspace/'equal-work-results').mkdir(mode=0o700);rows=[]
    for key in SEQUENCE:
        print('ARM_BEGIN '+key_name(key),flush=True);args=[sys.executable,'-B',str(HERE/'equal_work_runner.py'),'--workspace',str(workspace),'--controller-key',g.canon(list(key)).decode('ascii'),'--approval-sha256',approval_sha];start=time.monotonic();completed,collector=parent_observer.capture(args,env,workspace,workspace/'samegraph-artifact'/a.MODES[key[0]]);elapsed=time.monotonic()-start;target=workspace/'equal-work-results'/key_name(key);tp=target/'terminal.json';terminal=g.unique_json(g.read_regular(tp,g.MIB)) if tp.is_file() and not tp.is_symlink() else None;tele=collector.report(terminal)
        if target.is_dir() and not target.is_symlink():g.write_new(target/'parent-memory-observation.json',g.canon(tele)+b'\n')
        if completed.returncode!=0 or tele['native_live_allocator_env_mismatch'] or not 0<elapsed<g.DEADLINE:
            hold={'kind':'samegraph-matched128-hold-v1','key':list(key),'returncode':completed.returncode,'completed_prior_arms':len(rows),'controller_stdout_sha256':g.sha(completed.stdout),'controller_stderr_sha256':g.sha(completed.stderr),'matched_comparison_allowed':False};g.write_new(workspace/'equal-work-hold.json',g.canon(hold)+b'\n');raise g.Hold('actual comparator HOLD; no next arm or ratio')
        result,disk=observe(workspace,key,approval_sha,completed,elapsed);rows.append((key,result,disk,tele));print('ARM_OBSERVED '+key_name(key),flush=True)
    out=summary(rows);b=g.canon(out)+b'\n';g.write_new(workspace/'equal-work-complete-summary.json',b);NEED(g.read_regular(workspace/'equal-work-complete-summary.json',g.MIB,g.sha(b))==b,'exact final matched summary');print('EQUAL_WORK_ABBA '+g.sha(b),flush=True);return 0

def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--archive');p.add_argument('--controller-key');p.add_argument('--approval-sha256');x=p.parse_args();w=strict_workspace(x.workspace)
    if x.controller_key is None:NEED(x.archive and x.approval_sha256 is None,'exact parent invocation');return run(w,x.archive)
    NEED(x.archive is None and g.shape(x.approval_sha256),'exact controller invocation');k=tuple(g.unique_json(x.controller_key.encode()));NEED(k in SEQUENCE,'exact fixed controller arm');return controller(w,k,x.approval_sha256)
if __name__=='__main__':sys.exit(main())
