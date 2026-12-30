"""Fail closed: one exact sprc query ABBA, after external reviewed actual plan and same-job benign proof.
No product execution on import; no arbitrary command/input/runtime fallback/retry.
Actual provider-pinned plan is not present until independent root approval.
"""
import argparse, io, os, pathlib, stat, sys, subprocess, time, zipfile
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import observe_prework_probe as benign
import receipt_oracle as oracle

CODE=pathlib.Path('/bench-code')
WORK=pathlib.Path('/bench')
INPUT=WORK/'sprc-input'
RESULT=WORK/'sprc-result'
PLAN=CODE/'sprc-plan.json'
PROOF=WORK/'sprc-proof'
APPROVAL=PROOF/'sprc-approved.json'
TARGET='triplebit_sprc_read_bench'
HEAD='7de41e84f90718cd38abb6da6700a6e387990d89'
TREE='aee3cf8009f761e0f993ea5a56a0aaf04e5787cc'
QUALIFIED='7512450c1ea6cae84c8a9e6b8d22b2baa77d634d'
FULL_ON='23c9259d36cdbc568d4fd48a70b484d9a4c731e2'
SCHEDULE=('off','on','on','off')
SCOPE='exact fixed synthetic SPRC long read 28 degree-batch, cursor and enumeration classes 1974272 calls and 77824 sampled latencies per ABBA arm; no writes / durable / HTTP; separate maintenance and RSS gate required'
BASE_GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_GUARD_SHA='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
NAMES={'pair.json','receipt-oracle.json','state.txt',*[f'{m}/{n}' for m in ('off','on') for n in ('SHA256SUMS','manifest.json',TARGET)]}

def need(x,msg):return g.need(x,msg)
def read_plan(digest):
    need(g.shape(digest) and PLAN.resolve(strict=True)==PLAN and os.statvfs(CODE).f_flag&os.ST_RDONLY,'externally reviewed exact read-only plan')
    raw=g.read_regular(PLAN,g.MIB,digest);p=g.unique_json(raw)
    need(set(p)=={'kind','explicit_root_review','source','qualified','job','build_run','build_job','artifact','ordinary','dedicated','full_on','files','code','limits','schedule','scope','allocator','protocol','qualification','thresholds','prior_pilot'},'strict actual plan shape')
    need(p['kind']=='sprc-long-runtime-reviewed-actual-plan-v1' and p['explicit_root_review'] is True and p['source']=={'head':HEAD,'tree':TREE, 'parent':'7e0596478b731fe6bca8bfba6a6e3291a1bbec54'} and p['qualified']==QUALIFIED and p['job']=='sprc-runtime' and p['scope']==SCOPE and p['schedule']==list(SCHEDULE) and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['qualification']=='standalone-benign-same-job-positive-required','exact fixed sprc scope, unchanged caps and actual benign gate')
    need(p['thresholds']=={'targeted_classes':['OS_late_hit','OS_late_miss','SO_late_hit','SO_late_miss'],'min_class_each_arm_ns':100000000,'target_qps_gain_pct':10,'target_p95_reduction_pct':10,'max_adverse_qps_loss_pct':5,'max_adverse_p95_regression_pct':5,'raw_p99_regression_review_pct':20,'confirmation':'independent BAAB and separate build/write/RSS gate and integration review; no automatic merge'},'predeclared exact thresholds')
    need(p['prior_pilot']=={'run_id': 52684697099, 'job_id': 163046913802, 'head': '694f8a7c73367e5ab3fef9474cad2bd2a38c4a27', 'artifact_id': 18214175315, 'artifact_sha256': 'b9d05f1fda5764303269d9cd3a8aa3276f2e6e0f4d012ee1facf07d3ad827703', 'independent_result_sha256': '91c5464ed200a959ebfe16ee1de1853602c4d18231583ac07f3799a0c6ead8ed', 'adequate_classes': 4, 'all_classes': 28, 'gate_pass': False},'earlier exact pilot insufficient duration retained as HOLD, not overwritten')
    need(p['code'].get('recovery_guard.py')==BASE_GUARD_SHA and p['code'].get('prework_guard.py')==PREWORK_GUARD_SHA and set(p['code'])=={'recovery_guard.py','prework_guard.py','benign_probe.py','benign_prework.cpp','prework_probe.py','observe_prework_probe.py','receipt_oracle.py','sprc_runtime.py'},'exact reviewed runtime code inventory')
    for name,sha in p['code'].items():g.read_regular(CODE/name,g.MIB,sha)
    need(set(p['files'])==NAMES and all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=16*g.MIB for v in p['files'].values()),'exact pinned pair files')
    a=p['artifact'];need(set(a)=={'id','name','sha256','size'} and type(a['id']) is int and a['id']>0 and a['name']=='sprc-long-read-compiler-only-pair-'+HEAD and g.shape(a['sha256']) and 0<a['size']<=32*g.MIB,'actual provider archive only')
    # Actual normalized CI and artifact proof, prepared by external parent
    # from authenticated source/provider records, must be pinned at review.
    for key in ('ordinary','dedicated','full_on'):
        v=p[key];need(set(v)=={'run_id','head','attempt','conclusion','jobs'} and v['head']==(FULL_ON if key=='full_on' else QUALIFIED) and v['attempt']==1 and v['conclusion']=='success' and type(v['run_id']) is int and type(v['jobs']) is dict,'actual independent product CI '+key)
    need(p['ordinary']['run_id']==52673290367 and p['dedicated']['run_id']==52673290496 and p['full_on']['run_id']==52679955817,'exact actual source qualification runs')
    need({k:v['conclusion'] for k,v in p['ordinary']['jobs'].items()}=={'build (ubuntu-latest)':'success','build (macos-latest)':'success','container':'success','sanitizer':'success','release-artifacts':'skipped','publish-release':'skipped'},'full original ordinary green, release skipped')
    need({k:v['conclusion'] for k,v in p['dedicated']['jobs'].items()}=={
        'exact-correctness (release-off, OFF, Release, false)':'success',
        'exact-correctness (release-on, ON, Release, false)':'success',
        'exact-correctness (sanitizer-on, ON, Debug, true)':'success'},'focused all exact native correctness green')
    need({k:v['conclusion'] for k,v in p['full_on']['jobs'].items()}=={'build (ubuntu-latest)':'success','build (macos-latest)':'success','container':'success','sanitizer':'success'},'full feature-ON stock qualification green')
    need(p['build_run']==52685949921 and p['build_job']==163050967113,'exact actual compile-only first attempt')
    return p

def validate_pair(p,materialize=False):
    need(INPUT.resolve(strict=True)==INPUT and not INPUT.is_symlink(),'exact dedicated pair directory')
    if materialize:need({x.name for x in INPUT.iterdir()}=={'artifact.zip'},'only fresh pinned archive before materialization')
    a=p['artifact'];raw=g.read_regular(INPUT/'artifact.zip',32*g.MIB,a['sha256']);need(len(raw)==a['size'],'exact archive size')
    files={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(NAMES) and set(z.namelist())==NAMES,'exact bounded nine-file pair inventory')
        for x in z.infolist():
            f=p['files'][x.filename];need(not x.is_dir() and stat.S_ISREG(x.external_attr>>16) and not x.flag_bits&1 and x.file_size==f['size'],'safe exact archive member')
            b=z.read(x);need(len(b)==f['size'] and g.sha(b)==f['sha256'],'exact archive member digest');files[x.filename]=b
    model=g.unique_json(files['receipt-oracle.json'])
    need(model['kind']=='synthetic long oracle only' and model['positive']==2 and model['negative_rejected']==13 and model['raw_bytes']==391542 and model['classes']==oracle.expected(),'exact synthetic oracle packaging only')
    need(files['state.txt']==b'Compiler-only; neither binary executed; no correctness or performance claim\n','exact build-only state')
    pair=g.unique_json(files['pair.json'])
    need(set(pair)=={'kind','source','off_manifest_sha256','on_manifest_sha256','differing_core_objects','runtime_executed','abi_macro_uniform','previous_core_exact'} and pair['kind']=='sprc-long-read-exact-pair-build-only-v1' and pair['previous_core_exact'] is True and pair['abi_macro_uniform'] is True and pair['runtime_executed'] is False and pair['differing_core_objects']==['src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/storage.cpp'],'actual pair build-only proof')
    modes={}
    for m in ('off','on'):
        manifest=files[f'{m}/manifest.json'];bin_=files[f'{m}/{TARGET}'];rows=g.unique_json(manifest);modes[m]=rows
        need(pair[m+'_manifest_sha256']==g.sha(manifest) and rows['source']==pair['source'] and rows['mode']==m and rows['runtime_executed'] is False and rows['previous_core_exact'] is True and rows['binary_sha256']==g.sha(bin_) and rows['binary_bytes']==len(bin_) and set(rows['feature_sources'])==(set(rows['compile_controls']) if m=='on' else set()),'exact mode/proof/binary pins')
        need(bin_[:6]==b'\x7fELF\x02\x01' and bin_[18:20]==b'>\0','actual Linux x86_64 ELF')
        need(files[f'{m}/SHA256SUMS']==(g.sha(manifest)+'  manifest.json\n'+g.sha(bin_)+'  '+TARGET+'\n').encode(),'exact per-mode checksums')
    need(pair['source']['head']==HEAD and pair['source']['tree']==TREE and pair['source']['parent']=='7e0596478b731fe6bca8bfba6a6e3291a1bbec54','exact actual approved source')
    off,on=modes['off'],modes['on']
    need(all(off[k]==on[k] for k in ('source','compiler_version','compiler_sha256','compile_controls','link_controls','needed_libraries','elf_header')) and set(off['core_object_sha256'])==set(on['core_object_sha256']) and len(off['core_object_sha256'])==21 and len(off['compile_controls'])==28 and off['helper_object_sha256']!=on['helper_object_sha256'] and {k for k in off['core_object_sha256'] if off['core_object_sha256'][k]!=on['core_object_sha256'][k]}=={'src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/storage.cpp'},'pair uniform ABI flags and changed exact core Cursor users, helper expected distinct')
    need(off['archive_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' and on['archive_sha256']=='239e585684c126fd82c7d0fbf6018a8e30ed33e85e8579e664ff512bf646153f' and off['compiler_sha256']=='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769','exact prior per-mode core archives and compiler')
    for n,b in files.items():
        dest=INPUT/n
        if materialize:
            need(not dest.exists() and not dest.is_symlink(),'fresh pair materialization')
            dest.parent.mkdir(mode=0o700,exist_ok=True)
            need(dest.parent.resolve(strict=True)==dest.parent and not dest.parent.is_symlink(),'exact pair parent directory')
            g.write_new(dest,b)
            if dest.name==TARGET:os.chmod(dest,0o500)
            else:os.chmod(dest,0o400)
        need(g.read_regular(dest,16*g.MIB,p['files'][n]['sha256'])==b,'actual stable exact materialized member')
    need(all(not x.is_symlink() for x in INPUT.rglob('*')) and {x.relative_to(INPUT).as_posix() for x in INPUT.rglob('*') if x.is_file()}==NAMES|{'artifact.zip'} and {x.relative_to(INPUT).as_posix() for x in INPUT.rglob('*') if x.is_dir()}=={'off','on'},'exact input directory inventory')
    return pair

def observed(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),p['code']['prework_probe.py'],p['code']['observe_prework_probe.py'],normal.ci_context(),digest)
def approval(p,plan_sha,obs_sha):
    ci=normal.ci_context();need(ci['job']==p['job'],'exact approved runtime job identity')
    o=observed(p,obs_sha)
    return {'kind':'sprc-bound-runtime-observation-v1','plan_sha256':plan_sha,'same_job_prework_observed_sha256':obs_sha,'actual_benign_terminal_sha256':o['terminal_sha256'],'ci':ci,'schedule':list(SCHEDULE)}
def verify_host_provider(p):
    raw=g.read_regular(WORK/'sprc-provider-verified.json',g.MIB)
    expect={'kind':'sprc-actual-provider-verification-v1','source':p['source'],'artifact':p['artifact'],'build_run':p['build_run'],'build_job':p['build_job'],'ordinary':p['ordinary'],'dedicated':p['dedicated'],'full_on':p['full_on'],'files':p['files'],'native_executed':False}
    need(raw==g.canon(expect)+b'\n','actual exact prior host provider proof')
    return raw
def read_approval(p,plan_sha,approval_sha):
    raw=g.read_regular(APPROVAL,g.MIB,approval_sha);v=g.unique_json(raw)
    need(raw==g.canon(approval(p,plan_sha,v['same_job_prework_observed_sha256']))+b'\n','actual same-job approved observed proof')
    need(g.read_regular(PROOF/'benign-observed.json',g.MIB,v['same_job_prework_observed_sha256'])==g.read_regular(WORK/benign.OBSERVED,g.MIB,v['same_job_prework_observed_sha256']),'exact same-job gate observation copied into guarded proof root')
    need(g.read_regular(PROOF/'provider-verified.json',g.MIB)==verify_host_provider(p),'actual exact host provider proof inside guarded scope')
    return v
def arm_name(i): return f'{i+1:02d}-{SCHEDULE[i]}'
def parsed(stdout,mode):
    need(mode in SCHEDULE,'exact pinned mode from binary')
    return {"mode":mode,**{k:v for k,v in oracle.parse(stdout,mode.upper()).items() if k!='mode'}}
def previous(i,approval_sha):
    need(set(x.name for x in RESULT.iterdir())=={arm_name(j) for j in range(i)},'exact no missing, repeated or held arm')
    for j in range(i):
        q=RESULT/arm_name(j)
        raw=g.read_regular(q/'observed.json',g.MIB)
        x=g.unique_json(raw)
        terminal=g.read_regular(q/'terminal.json',g.MIB);d=g.unique_json(terminal);stdout=g.read_regular(q/'native.stdout',g.OUTPUT_MAX)
        marker=g.read_regular(q/'completion.json',4096);err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
        need(set(x)=={'kind','index','mode','returncode','terminal_sha256','completion_sha256','stdout_sha256','result','peak_aggregate_rss','elapsed_s','approval_sha256'} and x['kind']=='sprc-observed-arm-v1' and x['index']==j and x['mode']==SCHEDULE[j] and x['returncode']==0 and x['approval_sha256']==approval_sha and x['terminal_sha256']==g.sha(terminal) and x['completion_sha256']==g.sha(marker) and x['stdout_sha256']==g.sha(stdout) and x['result']==d['result']=={'verified':True,**parsed(stdout,SCHEDULE[j])} and x['peak_aggregate_rss']==d['peak_aggregate_rss'] and x['elapsed_s']==d['elapsed_s'],'exact preceding observed PASS')
        need(g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(terminal),'completion_candidate':True} and h.prework_terminal(d,stdout,err,status) is True,'prior independent positive terminal')
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    scope=SCOPE
    def __init__(self,i,p,plan_sha,approval_sha):
        self.i=i;self.mode=SCHEDULE[i];self.p=p;self.plan_sha=plan_sha;self.approval_sha=approval_sha
        self.binary=INPUT/self.mode/TARGET
        self.binary_sha=p['files'][f'{self.mode}/{TARGET}']['sha256'];self.binary_size=p['files'][f'{self.mode}/{TARGET}']['size']
        self.argv=[str(self.binary)];self.allocator='single-arena'
        self.artifact_roots=(INPUT,PROOF,WORK/'prework-benign-input',WORK/'prework-probe-proof',WORK/'prework-probe-run1',*(RESULT/arm_name(j) for j in range(i)))
    def verify_ordinary_ci(self):
        return read_plan(self.plan_sha)==self.p
    def verify_runtime_approval(self):
        return read_approval(self.p,self.plan_sha,self.approval_sha)['plan_sha256']==self.plan_sha
    def verify_provenance(self):
        validate_pair(self.p);return self.verify_ordinary_ci() and self.verify_runtime_approval()
    def verify_receipts(self,stdout,stderr):
        need(not stderr,'empty native stderr')
        return {'verified':True,**parsed(stdout,self.mode)}

def controller(i,p,plan_sha,approval_sha):
    previous(i,approval_sha);spec=Adapter(i,p,plan_sha,approval_sha)
    ret=h.run_prework_arm(WORK,RESULT/arm_name(i),spec,WORK/'sprc-exclusive.lock')
    print(g.canon(ret).decode('ascii'),flush=True)
    return 0 if ret['final_event']=='PASS' else 2
def observe_arm(i,p,plan_sha,approval_sha,result,elapsed):
    need(result.returncode==0 and not result.stderr and 0<len(result.stdout)<=g.MIB and result.stdout.endswith(b'\n') and result.stdout.count(b'\n')==1,'actual fresh controller normal return')
    returned=g.unique_json(result.stdout);q=RESULT/arm_name(i)
    terminal=g.read_regular(q/'terminal.json',g.MIB);marker=g.read_regular(q/'completion.json',4096)
    raw=g.read_regular(q/'native.stdout',g.OUTPUT_MAX)
    # Captured empty status/stderr are writer-owned regular files.
    err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
    disk=h.validate_completion(returned,terminal,marker,raw,err,status,elapsed)
    spec=Adapter(i,p,plan_sha,approval_sha);need(spec.verify_provenance() and spec.verify_receipts(raw,err)==disk['result'],'independent same actual source+semantic proof')
    st=spec.binary.stat();need(disk['positive_exec']['actual_exe']==[st.st_dev,st.st_ino],'actual observed pinned executable inode')
    x={'kind':'sprc-observed-arm-v1','index':i,'mode':SCHEDULE[i],'returncode':0,'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(raw),'result':disk['result'],'peak_aggregate_rss':disk['peak_aggregate_rss'],'elapsed_s':disk['elapsed_s'],'approval_sha256':approval_sha}
    g.write_new(q/'observed.json',g.canon(x)+b'\n');return x

def summarize(arms):
    need(len(arms)==4 and [x['mode'] for x in arms]==list(SCHEDULE),'exact ABBA schedule')
    out=[]
    target={'SO_late_hit','SO_late_miss','OS_late_hit','OS_late_miss'}
    for i,shape in enumerate(oracle.expected()):
        name=shape['name'];m=[a['result']['classes'][i] for a in arms]
        need(all(all(c[k]==shape[k] for k in tuple(shape)) for c in m),'same exact class receipt')
        enough=all(c['adequate_all_call_duration'] is True and c['sum_ns_all_calls']>=100000000 for c in m)
        pairs=[]
        if enough:
            for b,c in ((m[0],m[1]),(m[3],m[2])):
                pairs.append({'ops_per_second_gain_pct':100*(c['timed_ops_per_second_all_calls']/b['timed_ops_per_second_all_calls']-1),
                              'sampled_p50_reduction_pct':100*(1-c['sampled_p50_ns']/b['sampled_p50_ns']),
                              'sampled_p95_reduction_pct':100*(1-c['sampled_p95_ns']/b['sampled_p95_ns']),
                              'sampled_p99_regression_pct':100*(c['sampled_p99_ns']/b['sampled_p99_ns']-1)})
        review_tail=enough and any(x['sampled_p99_regression_pct']>20 for x in pairs)
        if name in target:
            status='candidate-positive' if enough and all(x['ops_per_second_gain_pct']>=10 and x['sampled_p95_reduction_pct']>=10 for x in pairs) and not review_tail else ('HOLD-inadequate' if not enough else 'HOLD-target-gate')
        else:
            status='no-material-adverse' if enough and all(x['ops_per_second_gain_pct']>=-5 and x['sampled_p95_reduction_pct']>=-5 for x in pairs) and not review_tail else ('HOLD-inadequate' if not enough else 'HOLD-adverse-or-tail')
        out.append({'class':name,'targeted':name in target,'adequate_duration':enough,'paired_percent_if_adequate':pairs,'tail_review':review_tail,'status':status,'arms':m})
    return {'class_results':out, 'long_read_target_and_adverse_gates':all(c['status'] in ('candidate-positive','no-material-adverse') for c in out),
            'scope':'same-host all-call degree operation throughput and sampled batch latency (not query latency), cursor and enum all-call throughput and sampled per-query latency; long ABBA, any inadequate class HOLD; BAAB and independent build/write/RSS and integration gates',
            'memory_peak_bytes_each_arm':[x['peak_aggregate_rss'] for x in arms],'auto_merge':False}
def run_batch(p,plan_sha,obs_sha):
    need(WORK.resolve(strict=True)==WORK and not RESULT.exists() and not PROOF.exists() and not PROOF.is_symlink(),'fresh session, no retry')
    validate_pair(p,materialize=True)
    provider=verify_host_provider(p)
    a=approval(p,plan_sha,obs_sha);PROOF.mkdir(mode=0o700)
    g.write_new(PROOF/'provider-verified.json',provider)
    g.write_new(PROOF/'benign-observed.json',g.read_regular(WORK/benign.OBSERVED,g.MIB,obs_sha))
    raw=g.canon(a)+b'\n';g.write_new(APPROVAL,raw)
    digest=g.sha(raw);RESULT.mkdir(mode=0o700)
    results=[];batch_start=time.monotonic()
    for i in range(4):
        previous(i,digest)
        t=time.monotonic()
        child=subprocess.run([sys.executable,'-B',str(CODE/'sprc_runtime.py'),'--plan-sha256',plan_sha,'--approval-sha256',digest,'--arm',str(i)],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False,
                             env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')})
        results.append(observe_arm(i,p,plan_sha,digest,child,time.monotonic()-t))
        need(time.monotonic()-batch_start<=4*g.DEADLINE,"bounded batch duration including child cleanup")
    need([x['mode'] for x in results]==list(SCHEDULE),'all four exact same job arms')
    g.write_new(WORK/'sprc-summary.json',g.canon({'kind':'sprc-long-pair-actual-abba-v1','arms':results,'plan_sha256':plan_sha,'approval_sha256':digest,'report':{**summarize(results),'prior_pilot':p['prior_pilot'],'maintenance_build_write_rss_gate':'not_run_required','overall_merge_gate':False}})+b'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4))
    x=ap.parse_args();p=read_plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'external observed digest required for batch')
        run_batch(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'fixed child arm authorized prior batch')
        sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
