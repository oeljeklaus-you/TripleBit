"""Fixed A1 multi serial-write ABBA on one CI runner; exact same-job gate, no retries."""
from __future__ import annotations
import argparse,io,json,os,pathlib,stat,subprocess,sys,time,zipfile
import recovery_guard as g
import prework_guard as h
import benign_probe as bp
import model,metrics,terminal_verify as tv,verify_provider
from samegraph_ci_probe_verify import verify_probe
import samegraph_parent_observer as parent
HERE=pathlib.Path(__file__).resolve().parent
NEED=g.need
MODE='write'
SHAPE='multi'
JOB='psdc-a1-write'
SCOPE='PSDC A1 multi-predicate exact matched serial 128 accepted commits, one retained old pin; OFF ON ON OFF, warm excluded, single-arena diagnostic'
SEQ=metrics.SEQUENCE
ZIP_SHA='cb38f84b5c0cd6ebc3a3c3b7821068c03ae615b4ac3d9ecbb3166d4214b8e66c';ZIP_SIZE=2329326
PAIR_SHA='9d8cee06b0b24dac220bed39646665b5cd17ebc3f4d3bd1f5f8d206e188c6ed6'
GREEN_SHA='572b68149bac050d75fde93800f948394701c12eb7142c3d2ffd6b6749a2a609'
MANIFEST_SHA='ed04932499a010cef2a3fd3bb117452808c6fee8141262a4caaae2f5d19b78ef'
SUMS_SHA='6aca064653908de7abcbc8703a7d3f2b35786011a06aacc2fbbeba533316c414'
HEAD='5835989207f40e846f0c9dfd3ec82c1e105eee93';TREE='d599511bc0cabac4cdfcb7ce53c92c605b4301c7'
PRODUCT_ARTIFACT=18212315783
FILE_SET={'source.txt','model.json','psdc-a1-off','psdc-a1-on','off-compile_commands.json','on-compile_commands.json','off-link.txt','on-link.txt','off-helper-dependency.d','on-helper-dependency.d','manifest.json','SHA256SUMS'}
PIN_ENV={
 'TRIPLEBIT_CI_GUARD_SHA256':'recovery_guard.py','TRIPLEBIT_CI_PROBE_SHA256':'benign_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256':'prework_guard.py','TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256':'prework_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256':'observe_prework_probe.py','TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256':'benign_prework.cpp',
 'TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256':'samegraph_ci_probe_verify.py','TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256':'samegraph_parent_observer.py',
 'TRIPLEBIT_CI_A1_TERMINAL_VERIFY_SHA256':'terminal_verify.py','TRIPLEBIT_CI_A1_MODEL_SHA256':'model.py',
 'TRIPLEBIT_CI_A1_METRICS_SHA256':'metrics.py','TRIPLEBIT_CI_A1_RUNNER_SHA256':'a1_runner.py','TRIPLEBIT_CI_A1_PLAN_SHA256':'reviewed-plan.json',
 'TRIPLEBIT_CI_A1_PAIR_PROOF_SHA256':'pair-proof.json','TRIPLEBIT_CI_A1_GREEN_SHA256':'source-green.json','TRIPLEBIT_CI_A1_PROVIDER_VERIFY_SHA256':'verify_provider.py'}
CI_ENV=('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_ACTIONS')
def pins():
    NEED(HERE==pathlib.Path('/bench-code') and os.statvfs(HERE).f_flag&os.ST_RDONLY,'reviewed immutable code mount')
    for key,name in PIN_ENV.items():
        digest=os.environ.get(key,'');NEED(g.shape(digest),'externally pinned '+name);g.read_regular(HERE/name,g.MIB,digest)
    NEED(os.environ['TRIPLEBIT_CI_A1_PAIR_PROOF_SHA256']==PAIR_SHA and os.environ['TRIPLEBIT_CI_A1_GREEN_SHA256']==GREEN_SHA,'actual source proof pins')
    return {k:os.environ[k] for k in PIN_ENV}
def workspace_path(arg):
    p=pathlib.Path(arg);NEED(p==pathlib.Path('/bench') and p.is_dir() and not p.is_symlink() and p.resolve(strict=True)==p,'canonical dedicated CI workspace');return p
def plan():
    digest=os.environ['TRIPLEBIT_CI_A1_PLAN_SHA256']
    obj=g.unique_json(g.read_regular(HERE/'reviewed-plan.json',g.MIB,digest))
    expected={'kind':'psdc-a1-exact-primary-guarded-plan-v1','authorization_ref':'independent-linux-ci-psdc-a1-multi-write-portable-abba-v2','scope':SCOPE,
      'shape':SHAPE,'operation':MODE,'job':JOB,'source':HEAD,'tree':TREE,'product_artifact':PRODUCT_ARTIFACT,'product_zip_sha256':ZIP_SHA,
      'pair_proof_sha256':PAIR_SHA,'source_green_sha256':GREEN_SHA,'protocol':h.PREWORK_PROTOCOL,'allocator':'single-arena',
      'sequence':[list(x) for x in SEQ],'limits':bp.LIMITS,'same_job_harmless_sg_required':True,'first_attempt_only':True,
      'synthetic_only':True,'native_authorized':True,'no_main_release':True,'linux_measurement_only':True,'mac_integration_required':True,'portable_correctness_required_before_runtime':True,'no_linux_only_waiver':True,
      'all_four_exact_accepted_required':True,'historical_timing_reuse':False,'true_multiwriter_claim':False,
      'minimum_duration_ns':metrics.MIN_DURATION_NS,'write_gain_ratio_both_pairs':metrics.WRITE_GAIN,
      'aggregate_throughput_floor':metrics.THROUGHPUT_FLOOR,'write_p95_ratio_max':metrics.WRITE_P95_MAX,
      'read_class_p95_ratio_max':metrics.READ_P95_MAX,'p99_ratio_max':metrics.P99_MAX,'all_four_minimum_api_and_wall':True,'rss_growth_bytes_floor':metrics.RSS_ABSOLUTE_TOLERANCE,
      'rss_growth_fraction':metrics.RSS_RELATIVE_TOLERANCE}
    NEED(obj==expected and bp.ci_context()['job']==JOB,'exact root-reviewed fixed cohort and actual CI job')
    return digest

def read_proofs():
    pair=g.unique_json(g.read_regular(HERE/'pair-proof.json',g.MIB,PAIR_SHA))
    green=g.unique_json(g.read_regular(HERE/'source-green.json',g.MIB,GREEN_SHA))
    NEED(pair['source']==HEAD and pair['tree']==TREE and pair['provider_artifact']==PRODUCT_ARTIFACT and pair['zip_bytes']==ZIP_SIZE and pair['zip_sha256']==ZIP_SHA and pair['manifest_sha256']==MANIFEST_SHA and pair['sums_sha256']==SUMS_SHA and pair['member_count']==12 and pair['mode_helper_diff'] is True and pair['native_executions']==0,'actual verified compile pair')
    NEED(pair['manifest']['native_executions']==0 and pair['manifest']['source_commit']==HEAD and pair['manifest']['source_tree']==TREE and pair['manifest']['macro_off']==[] and pair['manifest']['macro_on']==['-DTRIPLEBIT_PRIVATE_MEMORY_SHARED_BUCKETS=1'] and len(pair['actual_diff_core_objects'])==6,'source-matched no-hook macro-only pair')
    p=pair['manifest']['pair'];NEED(set(p)=={'off','on'} and p['off']['compile_tokens_sha256']==p['on']['compile_tokens_sha256'] and p['off']['link_tokens_sha256']==p['on']['link_tokens_sha256'] and p['off']['repo_dependencies']==p['on']['repo_dependencies']==['include/triplebit.hpp','src/storage/memory_generation.hpp','src/storage/memory_session.hpp','tests/private_psdc_a1_pair/bench.cpp'] and p['off']['helper_dependency_sha256']==p['on']['helper_dependency_sha256'] and p['off']['helper_object_sha256']!=p['on']['helper_object_sha256'],'exact actual compile/link and source deps')
    NEED(green['run_id']==52677669399 and green['head']=='5e15046e0be5546d3573b103ca7501d9df6f5122' and green['tree']=='d98aa2d7508112c39899de9b666368cfe7cbf0f2' and green['linux_measurement_only'] is True and green['mac_integration_required'] is True,'source qualification for isolated Linux only')
    NEED({x['job_id'] for x in green['linux']}=={163023847300,163023847167,163023847133,163023847220} and len(green['linux'])==4 and all(x['conclusion']=='success' and x['result']['tests_passed']==(10 if x['result']['sanitizer'] else 75) for x in green['linux']),'exact Linux actual correctness gates')
    return pair,green
def provider_record():
    d=pathlib.Path('/bench-input/provider')
    NEED(d.is_dir() and not d.is_symlink() and d.resolve(strict=True)==d and os.statvfs(d).f_flag&os.ST_RDONLY,'exact read-only actual provider metadata mount')
    EXPECT={'correct-run.json','correct-jobs.json','correct-artifacts.json','correct-commit.json','pair-run.json','pair-jobs.json','pair-artifacts.json','pair-commit.json','mac26-run.json','mac26-jobs.json','mac26-artifacts.json','mac26-commit.json','macon-run.json','macon-jobs.json','macon-artifacts.json','macon-commit.json','verification.json'}
    NEED({p.name for p in d.iterdir()}==EXPECT,'exact provider evidence inventory')
    actual=verify_provider.verify(d);raw=g.read_regular(d/'verification.json',g.MIB)
    NEED(g.unique_json(raw)==actual and raw==json.dumps(actual,sort_keys=True).encode()+b'\n' and actual['full_source_qualification'] is True and actual['source_conclusion']=='historical_failure_linux_success_and_three_exact_portable_passes' and actual['historical_mac_failure_preserved'] is True,'independent full Linux+Mac source qualification and exact build provider record')
    return g.sha(raw)

def verify_archive(archive,pair):
    a=pathlib.Path(archive)
    NEED(a==pathlib.Path('/bench-input/psdc-a1.zip') and a.resolve(strict=True)==a and os.statvfs(a.parent).f_flag&os.ST_RDONLY,'exact archive read-only mount')
    raw=g.read_regular(a,32*g.MIB,ZIP_SHA);NEED(len(raw)==ZIP_SIZE,'exact ZIP bytes')
    data={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        NEED(len(z.infolist())==12 and set(z.namelist())==FILE_SET,'exact archive inventory')
        NEED(sum(x.file_size for x in z.infolist())<=16*g.MIB,'bounded flat archive')
        for i in z.infolist():
            NEED(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=16*g.MIB,'safe exact member')
            b=z.read(i);NEED(len(b)==i.file_size,'member bytes');data[i.filename]=b
    NEED(g.sha(data['manifest.json'])==MANIFEST_SHA and g.unique_json(data['manifest.json'])==pair['manifest'] and g.sha(data['SHA256SUMS'])==SUMS_SHA,'exact independently verified pair manifest')
    expected=FILE_SET-{'SHA256SUMS'};seen=set()
    for line in data['SHA256SUMS'].decode('ascii').splitlines():
        x=line.split('  ');NEED(len(x)==2 and x[1] in expected and x[1] not in seen and x[0]==g.sha(data[x[1]]),'all actual member bytes');seen.add(x[1])
    NEED(seen==expected,'exact full sums')
    for mode in ('off','on'):
        b=pair['manifest']['pair'][mode]['binary'];NEED(len(data[b['file']])==b['bytes'] and g.sha(data[b['file']])==b['sha256'],'exact actual paired ELF')
    return data
def materialize(w,archive):
    pair,_=read_proofs();data=verify_archive(archive,pair);d=w/'a1-product';d.mkdir(mode=0o700)
    for mode in ('off','on'):
        n=pair['manifest']['pair'][mode]['binary']['file'];g.write_new(d/n,data[n]);os.chmod(d/n,0o700)
    g.write_new(d/'manifest.json',data['manifest.json']);g.write_new(d/'SHA256SUMS',data['SHA256SUMS'])
    return d
def key_name(key):return '-'.join(map(str,key))
def admission(w):
    psha=plan();v=verify_probe(w);provider_sha=provider_record()
    return {'kind':'psdc-a1-exact-primary-observed-admission-v1','scope':SCOPE,'shape':SHAPE,'operation':MODE,
      'plan_sha256':psha,'source':HEAD,'tree':TREE,'pair_proof_sha256':PAIR_SHA,'green_sha256':GREEN_SHA,
      'manifest_sha256':MANIFEST_SHA,'provider_verification_sha256':provider_sha,'runner_sha256':os.environ['TRIPLEBIT_CI_A1_RUNNER_SHA256'],
      'model_sha256':os.environ['TRIPLEBIT_CI_A1_MODEL_SHA256'],'metrics_sha256':os.environ['TRIPLEBIT_CI_A1_METRICS_SHA256'],
      'guard_sha256':os.environ['TRIPLEBIT_CI_GUARD_SHA256'],'prework_guard_sha256':os.environ['TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256'],
      'allocator':'single-arena','sequence':[list(x) for x in SEQ],
      'prework_probe_observation_sha256':v['prework_observation_sha256'],'prework_probe_terminal_sha256':v['prework_terminal_sha256'],
      'prework_probe_completion_sha256':v['prework_completion_sha256'],'prework_probe_evidence_sha256':v['prework_evidence_sha256'],'ci':v['ci']}
def child_env():
    NEED(os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41' and bp.ci_context()['job']==JOB,'exact Linux host libc and job')
    return {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TZ':'UTC','PYTHONDONTWRITEBYTECODE':'1',**{k:os.environ[k] for k in CI_ENV},**pins(),'TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256':os.environ['TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256']}
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    def __init__(self,w,key,admission_sha):
        NEED(key in SEQ and g.shape(admission_sha),'fixed exactly one scheduled arm')
        self.w=w;self.key=key;self.mode,self.occ=key;self.approval_sha=admission_sha;self.scope=SCOPE+' '+key_name(key);self.allocator='single-arena'
        self.directory=w/'a1-product';pair,_=read_proofs();b=pair['manifest']['pair'][self.mode]['binary']
        self.binary=self.directory/b['file'];self.binary_sha=b['sha256'];self.binary_size=b['bytes'];self.argv=[str(self.binary),SHAPE,MODE]
        self.artifact_roots=(self.directory,w/'a1-admission',w/'prework-probe-proof',w/'prework-probe-run1',w/'prework-benign-input',*tuple(w/'a1-results'/key_name(k) for k in SEQ[:SEQ.index(key)]))
    def verify_ordinary_ci(self):read_proofs();provider_record();return True
    def verify_runtime_approval(self):
        pins();expected=admission(self.w);raw=g.read_regular(self.w/'a1-admission'/'admission.json',g.MIB,self.approval_sha)
        NEED(raw==g.canon(expected)+b'\n','actual exact same-job guard/root plan admission');return True
    def verify_provenance(self):
        pair,_=read_proofs();data=verify_archive('/bench-input/psdc-a1.zip',pair)
        NEED({p.name for p in self.directory.iterdir()}=={'psdc-a1-off','psdc-a1-on','manifest.json','SHA256SUMS'},'exact materialized artifact subset')
        for name in ('psdc-a1-off','psdc-a1-on','manifest.json','SHA256SUMS'):
            NEED(g.read_regular(self.directory/name,16*g.MIB,g.sha(data[name]))==data[name],'exact materialized binary/source manifest')
        return True
    def verify_receipts(self,stdout,stderr):
        NEED(type(stdout) is bytes and type(stderr) is bytes and not stderr and stdout.startswith(h.PREWORK_READY) and stdout.count(h.PREWORK_READY)==1 and len(stdout)<=g.OUTPUT_MAX,'exact one prework marker and bounded receipt output')
        r=model.parse_lines(stdout,SHAPE,MODE,self.mode)
        r.update(verified=True,source=HEAD,tree=TREE,manifest_sha256=MANIFEST_SHA,approval_sha256=self.approval_sha,
                 allocator=self.allocator,occurrence=self.occ,stdout_sha256=g.sha(stdout),stderr_sha256=g.sha(stderr),prework_marker_sha256=g.sha(h.PREWORK_READY))
        return r
def verify_telemetry(tele,disk):
    NEED(tele['kind']=='samegraph-single-arena-parent-observation-v1' and tele['allocator_requested']=='single-arena' and tele['native_live_allocator_env_verified'] is True and tele['native_live_allocator_env_mismatch'] is False and tele['supported'] is True and tele['native_identity']==disk['positive_exec']['identity'] and tele['verified_samples']>0 and tele['not_full_peak_measurement'] is True,'actual identity-bound single-arena observation')
    NEED(tele['environment_sample_counts']['match']>0 and tele['environment_sample_counts']['mismatch']==0 and all(type(tele[k]) is int and tele[k]>0 for k in ('sampled_vm_size_max_bytes','sampled_vm_peak_max_bytes','sampled_native_threads_max')),'actual bounded native VM observation')
    return True
def read_arm(w,key,approval):
    root=w/'a1-results'/key_name(key);raw=g.read_regular(root/'terminal.json',g.MIB);disk=g.unique_json(raw)
    completion=g.read_regular(root/'completion.json',4096);stdout=g.read_regular(root/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256'])
    stderr=tv.empty_capture(root/'native.stderr');status=tv.empty_capture(root/'gate-status.partial')
    tele_raw=g.read_regular(root/'parent-memory-observation.json',g.MIB);tele=g.unique_json(tele_raw)
    att=g.unique_json(g.read_regular(root/'actual-controller-observed.json',g.MIB))
    exact={'kind':'psdc-a1-actual-controller-observed-v1','returncode':0,'ci':bp.ci_context(),'scope':SCOPE,'key':list(key),
     'approval_sha256':approval,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),
     'stderr_sha256':g.sha(stderr),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':att['elapsed_s']}
    NEED(att==exact and h.validate_completion({**disk,'final_event':'PASS'},raw,completion,stdout,stderr,status,att['elapsed_s'])==disk and tv.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'exact actual previous fresh controller observed return and SG exit')
    NEED(verify_telemetry(tele,disk),'exact previous actual memory observation')
    spec=Adapter(w,key,approval);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'exact previous source/provenance/approval')
    rn=spec.verify_receipts(stdout,stderr);NEED(g.canon(rn)==g.canon(disk['result']),'independent exact prior semantic receipt')
    return rn,disk,tele
def controller(w,key,approval):
    pins();plan();verify_probe(w);NEED(key in SEQ,'fixed arm scope')
    root=w/'a1-results';NEED({p.name for p in root.iterdir()}=={key_name(k) for k in SEQ[:SEQ.index(key)]},'fresh exact prefix, never retry')
    for k in SEQ[:SEQ.index(key)]:read_arm(w,k,approval)
    spec=Adapter(w,key,approval);t=h.run_prework_arm(w,root/key_name(key),spec,w/'a1-exclusive.lock')
    print(g.canon(t).decode('ascii'),flush=True);return 0 if t.get('final_event')=='PASS' else 2
def observe(w,key,approval,completed,elapsed,tele):
    NEED(completed.returncode==0 and not completed.stderr and 0<len(completed.stdout)<=8*g.MIB and completed.stdout.endswith(b'\n') and completed.stdout.count(b'\n')==1 and 0<elapsed<g.DEADLINE,'actual bounded normal controller return')
    root=w/'a1-results'/key_name(key);returned=g.unique_json(completed.stdout)
    raw=g.read_regular(root/'terminal.json',g.MIB);disk=g.unique_json(raw);completion=g.read_regular(root/'completion.json',4096)
    stdout=g.read_regular(root/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256']);stderr=tv.empty_capture(root/'native.stderr');status=tv.empty_capture(root/'gate-status.partial')
    NEED(h.validate_completion(returned,raw,completion,stdout,stderr,status,elapsed)==disk and tv.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'actual normal positive prework exact arm and exit proof')
    NEED(verify_telemetry(tele,disk),'exact actual allocator and sample identity')
    spec=Adapter(w,key,approval);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'independent exact source/qualification')
    rn=spec.verify_receipts(stdout,stderr);NEED(g.canon(rn)==g.canon(disk['result']),'exact actual independent receipt')
    ident=disk['positive_exec']['identity'];st=spec.binary.stat();NEED((ident['dev'],ident['ino'])==(st.st_dev,st.st_ino),'actual exact ELF inode')
    tele_raw=g.read_regular(root/'parent-memory-observation.json',g.MIB);NEED(g.unique_json(tele_raw)==tele,'actual outer memory evidence')
    att={'kind':'psdc-a1-actual-controller-observed-v1','returncode':0,'ci':bp.ci_context(),'scope':SCOPE,'key':list(key),'approval_sha256':approval,
         'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),'stderr_sha256':g.sha(stderr),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':elapsed}
    g.write_new(root/'actual-controller-observed.json',g.canon(att)+b'\n')
    check=read_arm(w,key,approval);NEED(g.canon(check[0])==g.canon(rn),'actual independent observed readback');return rn,disk
def run(w,archive):
    pins();plan();verify_probe(w);env=child_env()
    NEED({p.name for p in w.iterdir()}=={'prework-probe-proof','prework-probe-run1','prework-probe-exclusive.lock','prework-probe-observed.json','prework-observer-normal-return.json','prework-benign-input'},'exact pristine workspace after harmless SG positive gate')
    d=materialize(w,archive);(w/'a1-admission').mkdir(mode=0o700)
    raw=g.canon(admission(w))+b'\n';approval=g.sha(raw);g.write_new(w/'a1-admission'/'admission.json',raw)
    (w/'a1-results').mkdir(mode=0o700);rows=[];pair,_=read_proofs()
    for key in SEQ:
        print('ARM_BEGIN '+key_name(key),flush=True)
        args=[sys.executable,'-B',str(HERE/'a1_runner.py'),'--workspace',str(w),'--controller-key',g.canon(list(key)).decode('ascii'),'--approval-sha256',approval]
        start=time.monotonic()
        completed,col=parent.capture(args,env,w,d/pair['manifest']['pair'][key[0]]['binary']['file'])
        elapsed=time.monotonic()-start;root=w/'a1-results'/key_name(key);tp=root/'terminal.json'
        t=g.unique_json(g.read_regular(tp,g.MIB)) if tp.is_file() and not tp.is_symlink() else None;tele=col.report(t)
        if root.is_dir() and not root.is_symlink():g.write_new(root/'parent-memory-observation.json',g.canon(tele)+b'\n')
        if completed.returncode!=0 or tele['native_live_allocator_env_verified'] is not True or tele['native_live_allocator_env_mismatch'] or not 0<elapsed<g.DEADLINE:
            g.write_new(w/'a1-hold.json',g.canon({'kind':'psdc-a1-hold-v1','key':list(key),'returncode':completed.returncode,
             'completed_prior_arms':len(rows),'controller_stdout_sha256':g.sha(completed.stdout),'controller_stderr_sha256':g.sha(completed.stderr),
             'matched_comparison_allowed':False})+b'\n');raise g.Hold('actual cohort HOLD; no next arm or ratio')
        try:rn,disk=observe(w,key,approval,completed,elapsed,tele)
        except (g.Hold,RuntimeError,ValueError,KeyError,TypeError,IndexError) as exc:
            g.write_new(w/'a1-hold.json',g.canon({'kind':'psdc-a1-hold-v1','key':list(key),'failure':type(exc).__name__,
               'completed_prior_arms':len(rows),'matched_comparison_allowed':False})+b'\n');raise
        rows.append({'mode':key[0],'occurrence':key[1],'ci':bp.ci_context(),'receipts':rn,'terminal':disk,'parent_observation':tele})
        print('ARM_OBSERVED '+key_name(key),flush=True)
    out=metrics.cohort(SHAPE,MODE,rows,model.expected(SHAPE),g.RSS_MAX)
    out.update(source=HEAD,tree=TREE,manifest_sha256=MANIFEST_SHA,approval_sha256=approval,plan_sha256=plan(),same_job_harmless_sg=True)
    b=g.canon(out)+b'\n';g.write_new(w/'a1-complete-summary.json',b);NEED(g.read_regular(w/'a1-complete-summary.json',g.MIB,g.sha(b))==b,'exact final matched summary');print('A1_WRITE_ABBA '+g.sha(b),flush=True);return 0
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--archive');p.add_argument('--controller-key');p.add_argument('--approval-sha256');x=p.parse_args();w=workspace_path(x.workspace)
    if x.controller_key is None:NEED(x.archive and x.approval_sha256 is None,'exact runner invocation');return run(w,x.archive)
    NEED(x.archive is None and g.shape(x.approval_sha256),'exact controller invocation');key=tuple(g.unique_json(x.controller_key.encode()));NEED(key in SEQ,'exact scheduled arm');return controller(w,key,x.approval_sha256)
if __name__=='__main__':sys.exit(main())
