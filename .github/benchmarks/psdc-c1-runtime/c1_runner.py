"""Fixed C1 multi serial-write ABBA on one CI runner; exact same-job gate, no retries."""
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
COHORTS={'single-write':('single','write'),'small-write':('small','write'),'single-point1':('single','point1'),'single-point8':('single','point8'),'single-scan1':('single','scan1'),'single-scan8':('single','scan8')}
COHORT=os.environ.get('PSDC_C1_COHORT','')
SHAPE,MODE=COHORTS.get(COHORT,('invalid','invalid'))
JOB='psdc-c1-abba'
SCOPE='PSDC C1 fixed synthetic '+COHORT+' exact matched work; OFF ON ON OFF, warm excluded, single-arena diagnostic'
SEQ=metrics.SEQUENCE
ZIP_SHA='229728f4a7794686ebc702ba689c6e5dc37fa0fd9c8ea4b79983a1f888d43f8e';ZIP_SIZE=2357874
PAIR_SHA='48597def466a32f2783b8c91270d6f0fbcee4615d7170214cf62a4fd99091777'
GREEN_SHA='72f8a359506d0d8ea8d7b2e7bfff54a2bb25b91bbffbf6bc13e99f87ccd55a00'
MANIFEST_SHA='7720235a2131e47529d4920831c99e16da3f1f94b3b23a60b3d6101792931dcb'
SUMS_SHA='69ec0f8df4fa7a900228d0c7438b1faa8545b7d07fe4a69dd99b8654ed773632'
HEAD='c8b5931285917ffabf1f66733afa4e9776368ca0';TREE='0a5ea8d0024b665fd223a9effacc2caf49573856'
PRODUCT_ARTIFACT=18218446637
FILE_SET={'psdc-c1-off', 'compiler-start.json', 'model.json', 'on-helper-dependency.d', 'SHA256SUMS', 'off-compile_commands.json', 'off-core-dependencies.json', 'off-link.txt', 'manifest.json', 'off-helper-dependency.d', 'on-compile_commands.json', 'on-link.txt', 'psdc-c1-on', 'source.txt', 'on-archive-members.json', 'off-archive-members.json', 'on-core-dependencies.json'}
PIN_ENV={
 'TRIPLEBIT_CI_GUARD_SHA256':'recovery_guard.py','TRIPLEBIT_CI_PROBE_SHA256':'benign_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256':'prework_guard.py','TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256':'prework_probe.py',
 'TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256':'observe_prework_probe.py','TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256':'benign_prework.cpp',
 'TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256':'samegraph_ci_probe_verify.py','TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256':'samegraph_parent_observer.py',
 'TRIPLEBIT_CI_C1_TERMINAL_VERIFY_SHA256':'terminal_verify.py','TRIPLEBIT_CI_C1_MODEL_SHA256':'model.py',
 'TRIPLEBIT_CI_C1_METRICS_SHA256':'metrics.py','TRIPLEBIT_CI_C1_RUNNER_SHA256':'c1_runner.py','TRIPLEBIT_CI_C1_PLAN_SHA256':'reviewed-plan.json',
 'TRIPLEBIT_CI_C1_PAIR_PROOF_SHA256':'pair-proof.json','TRIPLEBIT_CI_C1_GREEN_SHA256':'source-green.json','TRIPLEBIT_CI_C1_PROVIDER_VERIFY_SHA256':'verify_provider.py'}
CI_ENV=('PSDC_C1_COHORT','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_ACTIONS')
def pins():
    NEED(HERE==pathlib.Path('/bench-code') and os.statvfs(HERE).f_flag&os.ST_RDONLY,'reviewed immutable code mount')
    for key,name in PIN_ENV.items():
        digest=os.environ.get(key,'');NEED(g.shape(digest),'externally pinned '+name);g.read_regular(HERE/name,g.MIB,digest)
    NEED(os.environ['TRIPLEBIT_CI_C1_PAIR_PROOF_SHA256']==PAIR_SHA and os.environ['TRIPLEBIT_CI_C1_GREEN_SHA256']==GREEN_SHA,'actual source proof pins')
    return {k:os.environ[k] for k in PIN_ENV}
def workspace_path(arg):
    p=pathlib.Path(arg);NEED(p==pathlib.Path('/bench') and p.is_dir() and not p.is_symlink() and p.resolve(strict=True)==p,'canonical dedicated CI workspace');return p
def plan():
    digest=os.environ['TRIPLEBIT_CI_C1_PLAN_SHA256']
    obj=g.unique_json(g.read_regular(HERE/'reviewed-plan.json',g.MIB,digest))
    expected={'kind':'psdc-c1-exact-matrix-guarded-plan-v1','authorization_ref':'independent-linux-ci-psdc-c1-six-cohort-abba-v1','cohorts':{k:list(v) for k,v in COHORTS.items()},'job':JOB,'source':HEAD,'tree':TREE,'product_artifact':PRODUCT_ARTIFACT,'product_zip_sha256':ZIP_SHA,
      'pair_proof_sha256':PAIR_SHA,'source_green_sha256':GREEN_SHA,'protocol':h.PREWORK_PROTOCOL,'allocator':'single-arena',
      'sequence':[list(x) for x in SEQ],'limits':bp.LIMITS,'same_job_harmless_sg_required':True,'first_attempt_only':True,
      'synthetic_only':True,'native_authorized':True,'no_main_release':True,'linux_measurement_only':True,'mac_integration_required':True,'portable_correctness_required_before_runtime':True,'no_linux_only_waiver':True,
      'all_four_exact_accepted_required':True,'historical_timing_reuse':False,'true_multiwriter_claim':False,
      'minimum_duration_ns':metrics.MIN_DURATION_NS,'write_gain_ratio_both_pairs':metrics.WRITE_GAIN,'tail_p99_ratio_max':metrics.TAIL_P99_MAX,'all_four_adequacy_and_family_sums_required':True,'no_mixed_read_latency':True,
      'aggregate_throughput_floor':metrics.THROUGHPUT_FLOOR,'write_p95_ratio_max':metrics.WRITE_P95_MAX,
      'read_class_p95_ratio_max':metrics.READ_P95_MAX,'rss_growth_bytes_floor':metrics.RSS_ABSOLUTE_TOLERANCE,
      'rss_growth_fraction':metrics.RSS_RELATIVE_TOLERANCE}
    NEED(obj==expected and COHORT in COHORTS and model.valid(SHAPE,MODE) and bp.ci_context()['job']==JOB,'exact root-reviewed fixed cohort and actual CI job')
    return digest

def read_proofs():
    pair=g.unique_json(g.read_regular(HERE/'pair-proof.json',g.MIB,PAIR_SHA))
    green=g.unique_json(g.read_regular(HERE/'source-green.json',g.MIB,GREEN_SHA))
    NEED(pair['artifact_id']==PRODUCT_ARTIFACT and pair['zip_bytes']==ZIP_SIZE and pair['zip_sha256']==ZIP_SHA and pair['manifest_sha256']==MANIFEST_SHA and pair['sums_sha256']==SUMS_SHA and set(pair['members'])==FILE_SET and pair['native_executions']==0,'actual verified compile pair')
    m=pair['manifest'];NEED(m['native_executions']==0 and m['source_commit']==HEAD and m['source_tree']==TREE and m['macro_off']==['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1', '-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'] and m['macro_on']==['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1', '-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1', '-DTRIPLEBIT_PRIVATE_MEMORY_C1_BLOCK_PAYLOADS=1'] and len(m['different_core_objects'])==6 and pair['normalized_compile_and_link_equal'] is True and pair['exact_core_dependency_sets_equal'] is True,'source-matched no-hook macro-only pair')
    p=m['pair'];NEED(set(p)=={'off','on'} and p['off']['compile_tokens_sha256']==p['on']['compile_tokens_sha256'] and p['off']['link_tokens_sha256']==p['on']['link_tokens_sha256'] and p['off']['repo_dependencies']==p['on']['repo_dependencies']==['include/triplebit.hpp','src/storage/memory_generation.hpp','src/storage/memory_session.hpp','tests/private_psdc_c1_pair/bench.cpp'] and p['off']['helper_dependency_sha256']==p['on']['helper_dependency_sha256'] and all(p[k]['archive_member_count']==21 for k in p),'exact actual compile/link and source deps')
    NEED(green['focused']['run']==52691873594 and green['full']['run']==52693124407 and len(green['focused']['jobs'])==4 and len(green['full']['jobs'])==10,'exact actual focused and portable full source gates')
    return pair,green
def provider_record():
    d=pathlib.Path('/bench-input/provider')
    NEED(d.is_dir() and not d.is_symlink() and d.resolve(strict=True)==d and os.statvfs(d).f_flag&os.ST_RDONLY,'exact read-only actual provider metadata mount')
    EXPECT={f'{p}-{k}.json' for p in ('focused','full','pair') for k in ('run','jobs','artifacts','commit')}|{'verification.json'}
    NEED({p.name for p in d.iterdir()}==EXPECT,'exact provider evidence inventory')
    actual=verify_provider.verify(d);raw=g.read_regular(d/'verification.json',g.MIB)
    NEED(g.unique_json(raw)==actual and raw==json.dumps(actual,sort_keys=True).encode()+b'\n' and actual['full_source_qualification'] is True and actual['source_conclusion']=='success' and actual['cohort']==COHORT,'independent full Linux+Mac source qualification and exact build provider record')
    return g.sha(raw)

def verify_archive(archive,pair):
    a=pathlib.Path(archive)
    NEED(a==pathlib.Path('/bench-input/psdc-c1.zip') and a.resolve(strict=True)==a and os.statvfs(a.parent).f_flag&os.ST_RDONLY,'exact archive read-only mount')
    raw=g.read_regular(a,32*g.MIB,ZIP_SHA);NEED(len(raw)==ZIP_SIZE,'exact ZIP bytes')
    data={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        NEED(len(z.infolist())==17 and set(z.namelist())==FILE_SET,'exact archive inventory')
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
    pair,_=read_proofs();data=verify_archive(archive,pair);d=w/'c1-product';d.mkdir(mode=0o700)
    for mode in ('off','on'):
        n=pair['manifest']['pair'][mode]['binary']['file'];g.write_new(d/n,data[n]);os.chmod(d/n,0o700)
    g.write_new(d/'manifest.json',data['manifest.json']);g.write_new(d/'SHA256SUMS',data['SHA256SUMS'])
    return d
def key_name(key):return '-'.join(map(str,key))
def admission(w):
    psha=plan();v=verify_probe(w);provider_sha=provider_record()
    return {'kind':'psdc-c1-exact-primary-observed-admission-v1','scope':SCOPE,'shape':SHAPE,'operation':MODE,'cohort':COHORT,
      'plan_sha256':psha,'source':HEAD,'tree':TREE,'pair_proof_sha256':PAIR_SHA,'green_sha256':GREEN_SHA,
      'manifest_sha256':MANIFEST_SHA,'provider_verification_sha256':provider_sha,'runner_sha256':os.environ['TRIPLEBIT_CI_C1_RUNNER_SHA256'],
      'model_sha256':os.environ['TRIPLEBIT_CI_C1_MODEL_SHA256'],'metrics_sha256':os.environ['TRIPLEBIT_CI_C1_METRICS_SHA256'],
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
        self.directory=w/'c1-product';pair,_=read_proofs();b=pair['manifest']['pair'][self.mode]['binary']
        self.binary=self.directory/b['file'];self.binary_sha=b['sha256'];self.binary_size=b['bytes'];self.argv=[str(self.binary),SHAPE,MODE]
        self.artifact_roots=(self.directory,w/'c1-admission',w/'prework-probe-proof',w/'prework-probe-run1',w/'prework-benign-input',*tuple(w/'c1-results'/key_name(k) for k in SEQ[:SEQ.index(key)]))
    def verify_ordinary_ci(self):read_proofs();provider_record();return True
    def verify_runtime_approval(self):
        pins();expected=admission(self.w);raw=g.read_regular(self.w/'c1-admission'/'admission.json',g.MIB,self.approval_sha)
        NEED(raw==g.canon(expected)+b'\n','actual exact same-job guard/root plan admission');return True
    def verify_provenance(self):
        pair,_=read_proofs();data=verify_archive('/bench-input/psdc-c1.zip',pair)
        NEED({p.name for p in self.directory.iterdir()}=={'psdc-c1-off','psdc-c1-on','manifest.json','SHA256SUMS'},'exact materialized artifact subset')
        for name in ('psdc-c1-off','psdc-c1-on','manifest.json','SHA256SUMS'):
            NEED(g.read_regular(self.directory/name,16*g.MIB,g.sha(data[name]))==data[name],'exact materialized binary/source manifest')
        return True
    def verify_receipts(self,stdout,stderr):
        NEED(type(stdout) is bytes and type(stderr) is bytes and not stderr and stdout.startswith(h.PREWORK_READY) and stdout.count(h.PREWORK_READY)==1 and len(stdout)<=g.OUTPUT_MAX,'exact one prework marker and bounded receipt output')
        r=model.parse(stdout,SHAPE,MODE,self.mode)
        r.update(verified=True,cohort=COHORT,source=HEAD,tree=TREE,manifest_sha256=MANIFEST_SHA,approval_sha256=self.approval_sha,
                 allocator=self.allocator,occurrence=self.occ,stdout_sha256=g.sha(stdout),stderr_sha256=g.sha(stderr),prework_marker_sha256=g.sha(h.PREWORK_READY))
        return r
def verify_telemetry(tele,disk):
    NEED(tele['kind']=='samegraph-single-arena-parent-observation-v1' and tele['allocator_requested']=='single-arena' and tele['native_live_allocator_env_verified'] is True and tele['native_live_allocator_env_mismatch'] is False and tele['supported'] is True and tele['native_identity']==disk['positive_exec']['identity'] and tele['verified_samples']>0 and tele['not_full_peak_measurement'] is True,'actual identity-bound single-arena observation')
    NEED(tele['environment_sample_counts']['match']>0 and tele['environment_sample_counts']['mismatch']==0 and all(type(tele[k]) is int and tele[k]>0 for k in ('sampled_vm_size_max_bytes','sampled_vm_peak_max_bytes','sampled_native_threads_max')),'actual bounded native VM observation')
    return True
def read_arm(w,key,approval):
    root=w/'c1-results'/key_name(key);raw=g.read_regular(root/'terminal.json',g.MIB);disk=g.unique_json(raw)
    completion=g.read_regular(root/'completion.json',4096);stdout=g.read_regular(root/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256'])
    stderr=tv.empty_capture(root/'native.stderr');status=tv.empty_capture(root/'gate-status.partial')
    tele_raw=g.read_regular(root/'parent-memory-observation.json',g.MIB);tele=g.unique_json(tele_raw)
    att=g.unique_json(g.read_regular(root/'actual-controller-observed.json',g.MIB))
    exact={'kind':'psdc-c1-actual-controller-observed-v1','returncode':0,'ci':bp.ci_context(),'scope':SCOPE,'cohort':COHORT,'key':list(key),
     'approval_sha256':approval,'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),
     'stderr_sha256':g.sha(stderr),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':att['elapsed_s']}
    NEED(att==exact and h.validate_completion({**disk,'final_event':'PASS'},raw,completion,stdout,stderr,status,att['elapsed_s'])==disk and tv.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'exact actual previous fresh controller observed return and SG exit')
    NEED(verify_telemetry(tele,disk),'exact previous actual memory observation')
    spec=Adapter(w,key,approval);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'exact previous source/provenance/approval')
    rn=spec.verify_receipts(stdout,stderr);NEED(g.canon(rn)==g.canon(disk['result']),'independent exact prior semantic receipt')
    return rn,disk,tele
def controller(w,key,approval):
    pins();plan();verify_probe(w);NEED(key in SEQ,'fixed arm scope')
    root=w/'c1-results';NEED({p.name for p in root.iterdir()}=={key_name(k) for k in SEQ[:SEQ.index(key)]},'fresh exact prefix, never retry')
    for k in SEQ[:SEQ.index(key)]:read_arm(w,k,approval)
    spec=Adapter(w,key,approval);t=h.run_prework_arm(w,root/key_name(key),spec,w/'c1-exclusive.lock')
    print(g.canon(t).decode('ascii'),flush=True);return 0 if t.get('final_event')=='PASS' else 2
def observe(w,key,approval,completed,elapsed,tele):
    NEED(completed.returncode==0 and not completed.stderr and 0<len(completed.stdout)<=8*g.MIB and completed.stdout.endswith(b'\n') and completed.stdout.count(b'\n')==1 and 0<elapsed<g.DEADLINE,'actual bounded normal controller return')
    root=w/'c1-results'/key_name(key);returned=g.unique_json(completed.stdout)
    raw=g.read_regular(root/'terminal.json',g.MIB);disk=g.unique_json(raw);completion=g.read_regular(root/'completion.json',4096)
    stdout=g.read_regular(root/'native.stdout',g.OUTPUT_MAX,disk['stdout_sha256']);stderr=tv.empty_capture(root/'native.stderr');status=tv.empty_capture(root/'gate-status.partial')
    NEED(h.validate_completion(returned,raw,completion,stdout,stderr,status,elapsed)==disk and tv.verify_exit_race_terminal(disk) and disk['scope']==SCOPE+' '+key_name(key),'actual normal positive prework exact arm and exit proof')
    NEED(verify_telemetry(tele,disk),'exact actual allocator and sample identity')
    spec=Adapter(w,key,approval);NEED(spec.verify_ordinary_ci() and spec.verify_runtime_approval() and spec.verify_provenance(),'independent exact source/qualification')
    rn=spec.verify_receipts(stdout,stderr);NEED(g.canon(rn)==g.canon(disk['result']),'exact actual independent receipt')
    ident=disk['positive_exec']['identity'];st=spec.binary.stat();NEED((ident['dev'],ident['ino'])==(st.st_dev,st.st_ino),'actual exact ELF inode')
    tele_raw=g.read_regular(root/'parent-memory-observation.json',g.MIB);NEED(g.unique_json(tele_raw)==tele,'actual outer memory evidence')
    att={'kind':'psdc-c1-actual-controller-observed-v1','returncode':0,'ci':bp.ci_context(),'scope':SCOPE,'cohort':COHORT,'key':list(key),'approval_sha256':approval,
         'terminal_sha256':g.sha(raw),'completion_sha256':g.sha(completion),'stdout_sha256':g.sha(stdout),'stderr_sha256':g.sha(stderr),'telemetry_sha256':g.sha(tele_raw),'elapsed_s':elapsed}
    g.write_new(root/'actual-controller-observed.json',g.canon(att)+b'\n')
    check=read_arm(w,key,approval);NEED(g.canon(check[0])==g.canon(rn),'actual independent observed readback');return rn,disk
def run(w,archive):
    pins();plan();verify_probe(w);env=child_env()
    NEED({p.name for p in w.iterdir()}=={'prework-probe-proof','prework-probe-run1','prework-probe-exclusive.lock','prework-probe-observed.json','prework-observer-normal-return.json','prework-benign-input'},'exact pristine workspace after harmless SG positive gate')
    d=materialize(w,archive);(w/'c1-admission').mkdir(mode=0o700)
    raw=g.canon(admission(w))+b'\n';approval=g.sha(raw);g.write_new(w/'c1-admission'/'admission.json',raw)
    (w/'c1-results').mkdir(mode=0o700);rows=[];pair,_=read_proofs()
    for key in SEQ:
        print('ARM_BEGIN '+key_name(key),flush=True)
        args=[sys.executable,'-B',str(HERE/'c1_runner.py'),'--workspace',str(w),'--controller-key',g.canon(list(key)).decode('ascii'),'--approval-sha256',approval]
        start=time.monotonic()
        completed,col=parent.capture(args,env,w,d/pair['manifest']['pair'][key[0]]['binary']['file'])
        elapsed=time.monotonic()-start;root=w/'c1-results'/key_name(key);tp=root/'terminal.json'
        t=g.unique_json(g.read_regular(tp,g.MIB)) if tp.is_file() and not tp.is_symlink() else None;tele=col.report(t)
        if root.is_dir() and not root.is_symlink():g.write_new(root/'parent-memory-observation.json',g.canon(tele)+b'\n')
        if completed.returncode!=0 or tele['native_live_allocator_env_verified'] is not True or tele['native_live_allocator_env_mismatch'] or not 0<elapsed<g.DEADLINE:
            g.write_new(w/'c1-hold.json',g.canon({'kind':'psdc-c1-hold-v1','key':list(key),'returncode':completed.returncode,
             'completed_prior_arms':len(rows),'controller_stdout_sha256':g.sha(completed.stdout),'controller_stderr_sha256':g.sha(completed.stderr),
             'matched_comparison_allowed':False})+b'\n');raise g.Hold('actual cohort HOLD; no next arm or ratio')
        try:rn,disk=observe(w,key,approval,completed,elapsed,tele)
        except (g.Hold,RuntimeError,ValueError,KeyError,TypeError,IndexError) as exc:
            g.write_new(w/'c1-hold.json',g.canon({'kind':'psdc-c1-hold-v1','key':list(key),'failure':type(exc).__name__,
               'completed_prior_arms':len(rows),'matched_comparison_allowed':False})+b'\n');raise
        rows.append({'mode':key[0],'occurrence':key[1],'ci':bp.ci_context(),'receipts':rn,'terminal':disk,'parent_observation':tele})
        print('ARM_OBSERVED '+key_name(key),flush=True)
    out=metrics.cohort(SHAPE,MODE,rows,model,g.RSS_MAX)
    out.update(source=HEAD,tree=TREE,manifest_sha256=MANIFEST_SHA,approval_sha256=approval,plan_sha256=plan(),same_job_harmless_sg=True,cohort=COHORT)
    b=g.canon(out)+b'\n';g.write_new(w/'c1-complete-summary.json',b);NEED(g.read_regular(w/'c1-complete-summary.json',g.MIB,g.sha(b))==b,'exact final matched summary');print('C1_ABBA '+g.sha(b),flush=True);return 0
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--archive');p.add_argument('--controller-key');p.add_argument('--approval-sha256');x=p.parse_args();w=workspace_path(x.workspace)
    if x.controller_key is None:NEED(x.archive and x.approval_sha256 is None,'exact runner invocation');return run(w,x.archive)
    NEED(x.archive is None and g.shape(x.approval_sha256),'exact controller invocation');key=tuple(g.unique_json(x.controller_key.encode()));NEED(key in SEQ,'exact scheduled arm');return controller(w,key,x.approval_sha256)
if __name__=='__main__':sys.exit(main())
