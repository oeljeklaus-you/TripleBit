"""Fail closed: one exact rrk query ABBA, after external reviewed actual plan and same-job benign proof.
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
INPUT=WORK/'rrk-input'
RESULT=WORK/'rrk-result'
PLAN=CODE/'rrk-plan.json'
PROOF=WORK/'rrk-proof'
APPROVAL=PROOF/'rrk-approved.json'
TARGET='triplebit_resident_restart_pair_bench'
HEAD='8df4f6240c14aa8c9e78a9e920f7e42f68a64a3f'
TREE='71613c3cc59998c0d87e855be81cf2d672ec5a95'
QUALIFIED='de36ea3952c2e198734668026806f48b78225c71'
FULL_ON='cc291f54aa4b4b557d48cd7fd53a7b5bb4a5d663'
SCHEDULE=('on','off','off','on')
SCOPE='exact synthetic single-reader SO/OS resident restart key 8273920 calls and 81920 deterministic sampled query latencies per BAAB arm, no writes / durable / HTTP'
BASE_GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_GUARD_SHA='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
NAMES={'pair.json','receipt-oracle.json','state.txt',*[f'{m}/{n}' for m in ('off','on') for n in ('SHA256SUMS','manifest.json',TARGET)]}

def need(x,msg):return g.need(x,msg)
def read_plan(digest):
    need(g.shape(digest) and PLAN.resolve(strict=True)==PLAN and os.statvfs(CODE).f_flag&os.ST_RDONLY,'externally reviewed exact read-only plan')
    raw=g.read_regular(PLAN,g.MIB,digest);p=g.unique_json(raw)
    need(set(p)=={'kind','explicit_root_review','source','qualified','job','build_run','build_job','artifact','ordinary','dedicated','full_on','files','code','limits','schedule','scope','allocator','protocol','qualification','thresholds','prior_abba'},'strict actual plan shape')
    need(p['kind']=='rrk-long-runtime-reviewed-actual-plan-v1' and p['explicit_root_review'] is True and p['source']=={'head':HEAD,'tree':TREE, 'parent':'d71f82d705720eded58c236db26f8db6398c768f'} and p['qualified']==QUALIFIED and p['job']=='rrk-runtime' and p['scope']==SCOPE and p['schedule']==list(SCHEDULE) and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['qualification']=='standalone-benign-same-job-positive-required','exact fixed rrk scope, unchanged caps and actual benign gate')
    need(p['thresholds']=={'targeted_classes':['OS_far_hit','OS_far_miss','SO_far_hit','SO_far_miss'],'min_class_each_arm_ns':100000000,'target_qps_gain_pct':10,'target_p95_reduction_pct':10,'max_adverse_qps_loss_pct':5,'max_adverse_p95_regression_pct':5,'raw_p99_regression_review_pct':20,'confirmation':'diagnostic BAAB does not erase failed ABBA; no automatic merge'},'predeclared exact thresholds')
    need(p['prior_abba']=={'run_id': 52684037580, 'job_id': 163044756283, 'head': '8d64e4a22065b80f062171477a0aee1102b72403', 'artifact_id': 18213228252, 'artifact_sha256': '2c99ca0623adb246550292f21ca067e55275fcf12c24d77442f6102d74174683', 'independent_result_sha256': '7da289681a649aa95d8efb11584e146181c9225d7503991dd5a9347c61bc15d8', 'gate_pass': False, 'failed_class': 'SO_full_scan', 'paired_p95_regression_pct': [6.7626743713602, 4.28955605519552]},'exact previous failed ABBA proof preserved; diagnostic only')
    need(p['code'].get('recovery_guard.py')==BASE_GUARD_SHA and p['code'].get('prework_guard.py')==PREWORK_GUARD_SHA and set(p['code'])=={'recovery_guard.py','prework_guard.py','benign_probe.py','benign_prework.cpp','prework_probe.py','observe_prework_probe.py','receipt_oracle.py','rrk_runtime.py'},'exact reviewed runtime code inventory')
    for name,sha in p['code'].items():g.read_regular(CODE/name,g.MIB,sha)
    need(set(p['files'])==NAMES and all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=16*g.MIB for v in p['files'].values()),'exact pinned pair files')
    a=p['artifact'];need(set(a)=={'id','name','sha256','size'} and type(a['id']) is int and a['id']>0 and a['name']=='rrk-long-compiler-only-pair-'+HEAD and g.shape(a['sha256']) and 0<a['size']<=32*g.MIB,'actual provider archive only')
    # Actual normalized CI and artifact proof, prepared by external parent
    # from authenticated source/provider records, must be pinned at review.
    for key in ('ordinary','dedicated','full_on'):
        v=p[key];need(set(v)=={'run_id','head','attempt','conclusion','jobs'} and v['head']==(FULL_ON if key=='full_on' else QUALIFIED) and v['attempt']==1 and v['conclusion']=='success' and type(v['run_id']) is int and type(v['jobs']) is dict,'actual independent product CI '+key)
    need(p['ordinary']['run_id']==52672869779 and p['dedicated']['run_id']==52672869900 and p['full_on']['run_id']==52676089304,'exact actual source qualification runs')
    need({k:v['conclusion'] for k,v in p['ordinary']['jobs'].items()}=={'build (ubuntu-latest)':'success','build (macos-latest)':'success','container':'success','sanitizer':'success','release-artifacts':'skipped','publish-release':'skipped'},'full original ordinary green, release skipped')
    need({k:v['conclusion'] for k,v in p['dedicated']['jobs'].items()}=={
        'exact-correctness (release-off, OFF, Release, false)':'success',
        'exact-correctness (release-on, ON, Release, false)':'success',
        'exact-correctness (sanitizer-on, ON, Debug, true)':'success'},'focused all exact native correctness green')
    need({k:v['conclusion'] for k,v in p['full_on']['jobs'].items()}=={'build (ubuntu-latest)':'success','build (macos-latest)':'success','container':'success','sanitizer':'success'},'full feature-ON stock qualification green')
    need(p['build_run']==52682739759 and p['build_job']==163040495107,'exact actual compile-only first attempt')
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
    need(model['kind']=='synthetic-long-oracle-only' and model['positive']==1 and model['negative_rejected']==12 and model['raw_bytes']==411265 and model['classes']==oracle.expected(),'exact synthetic oracle packaging only')
    need(files['state.txt']==b'Compiler-only; neither binary executed, no correctness or performance claim\n','exact build-only state')
    pair=g.unique_json(files['pair.json'])
    need(set(pair)=={'kind','source','off_manifest_sha256','on_manifest_sha256', 'differing_core_objects','runtime_executed','previous_core_exact'} and pair['kind']=='resident-restart-key-long-exact-pair-build-only-v1' and pair['previous_core_exact'] is True and pair['runtime_executed'] is False and pair['differing_core_objects']==['src/storage/scan.cpp','src/storage/storage.cpp'],'actual pair build-only proof')
    modes={}
    for m in ('off','on'):
        manifest=files[f'{m}/manifest.json'];bin_=files[f'{m}/{TARGET}'];rows=g.unique_json(manifest);modes[m]=rows
        need(pair[m+'_manifest_sha256']==g.sha(manifest) and rows['source']==pair['source'] and rows['mode']==m and rows['runtime_executed'] is False and rows['previous_core_exact'] is True and rows['binary_sha256']==g.sha(bin_) and rows['binary_bytes']==len(bin_) and set(rows['feature_sources'])==(set(rows['core_object_sha256']) if m=='on' else set()),'exact mode/proof/binary pins')
        need(bin_[:6]==b'\x7fELF\x02\x01' and bin_[18:20]==b'>\0','actual Linux x86_64 ELF')
        need(files[f'{m}/SHA256SUMS']==(g.sha(manifest)+'  manifest.json\n'+g.sha(bin_)+'  '+TARGET+'\n').encode(),'exact per-mode checksums')
    need(pair['source']['head']==HEAD and pair['source']['tree']==TREE and pair['source']['parent']=='d71f82d705720eded58c236db26f8db6398c768f','exact actual approved source')
    off,on=modes['off'],modes['on']
    need(all(off[k]==on[k] for k in ('source','compiler_version','compiler_sha256','compile_controls','link_controls','helper_object_sha256','needed_libraries','elf_header')) and set(off['core_object_sha256'])==set(on['core_object_sha256']) and len(off['core_object_sha256'])==21 and {k for k in off['core_object_sha256'] if off['core_object_sha256'][k]!=on['core_object_sha256'][k]}=={'src/storage/scan.cpp','src/storage/storage.cpp'},'pair feature-only and identical helper/flags/link')
    need(off['archive_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' and on['archive_sha256']=='63a6501fde320091d9f8fe7616ad3e216fe5888642857001fa72677db6d16903' and off['compiler_sha256']=='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769','exact prior qualified core archives and compiler')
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
    return {'kind':'rrk-bound-runtime-observation-v1','plan_sha256':plan_sha,'same_job_prework_observed_sha256':obs_sha,'actual_benign_terminal_sha256':o['terminal_sha256'],'ci':ci,'schedule':list(SCHEDULE)}
def verify_host_provider(p):
    raw=g.read_regular(WORK/'rrk-provider-verified.json',g.MIB)
    expect={'kind':'rrk-actual-provider-verification-v1','source':p['source'],'artifact':p['artifact'],'build_run':p['build_run'],'build_job':p['build_job'],'ordinary':p['ordinary'],'dedicated':p['dedicated'],'full_on':p['full_on'],'files':p['files'],'native_executed':False}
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
    return {"mode":mode,**oracle.parse(stdout)}
def previous(i,approval_sha):
    need(set(x.name for x in RESULT.iterdir())=={arm_name(j) for j in range(i)},'exact no missing, repeated or held arm')
    for j in range(i):
        q=RESULT/arm_name(j)
        raw=g.read_regular(q/'observed.json',g.MIB)
        x=g.unique_json(raw)
        terminal=g.read_regular(q/'terminal.json',g.MIB);d=g.unique_json(terminal);stdout=g.read_regular(q/'native.stdout',g.OUTPUT_MAX)
        marker=g.read_regular(q/'completion.json',4096);err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
        need(set(x)=={'kind','index','mode','returncode','terminal_sha256','completion_sha256','stdout_sha256','result','peak_aggregate_rss','elapsed_s','approval_sha256'} and x['kind']=='rrk-observed-arm-v1' and x['index']==j and x['mode']==SCHEDULE[j] and x['returncode']==0 and x['approval_sha256']==approval_sha and x['terminal_sha256']==g.sha(terminal) and x['completion_sha256']==g.sha(marker) and x['stdout_sha256']==g.sha(stdout) and x['result']==d['result']=={'verified':True,**parsed(stdout,SCHEDULE[j])} and x['peak_aggregate_rss']==d['peak_aggregate_rss'] and x['elapsed_s']==d['elapsed_s'],'exact preceding observed PASS')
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
    ret=h.run_prework_arm(WORK,RESULT/arm_name(i),spec,WORK/'rrk-exclusive.lock')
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
    x={'kind':'rrk-observed-arm-v1','index':i,'mode':SCHEDULE[i],'returncode':0,'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(raw),'result':disk['result'],'peak_aggregate_rss':disk['peak_aggregate_rss'],'elapsed_s':disk['elapsed_s'],'approval_sha256':approval_sha}
    g.write_new(q/'observed.json',g.canon(x)+b'\n');return x

def summarize(arms):
    need(len(arms)==4 and [x['mode'] for x in arms]==list(SCHEDULE),'exact BAAB schedule')
    out=[]
    target={'SO_far_hit','SO_far_miss','OS_far_hit','OS_far_miss'}
    for i,shape in enumerate(oracle.expected()):
        name=shape['name'];m=[a['result']['classes'][i] for a in arms]
        need(all(all(c[k]==shape[k] for k in tuple(shape)) for c in m),'same exact class receipt')
        enough=all(c['adequate_all_call_duration'] is True and c['sum_ns_all_calls']>=100000000 for c in m)
        pairs=[]
        if enough:
            for b,c in ((m[1],m[0]),(m[2],m[3])):
                pairs.append({'qps_gain_pct':100*(c['timed_qps_all_calls']/b['timed_qps_all_calls']-1),
                              'sampled_p50_reduction_pct':100*(1-c['sampled_p50_ns']/b['sampled_p50_ns']),
                              'sampled_p95_reduction_pct':100*(1-c['sampled_p95_ns']/b['sampled_p95_ns']),
                              'sampled_p99_regression_pct':100*(c['sampled_p99_ns']/b['sampled_p99_ns']-1)})
        review_tail=enough and any(x['sampled_p99_regression_pct']>20 for x in pairs)
        if name in target:
            status='candidate-positive' if enough and all(x['qps_gain_pct']>=10 and x['sampled_p95_reduction_pct']>=10 for x in pairs) and not review_tail else ('HOLD-inadequate' if not enough else 'HOLD-target-gate')
        else:
            status='no-material-adverse' if enough and all(x['qps_gain_pct']>=-5 and x['sampled_p95_reduction_pct']>=-5 for x in pairs) and not review_tail else ('HOLD-inadequate' if not enough else 'HOLD-adverse-or-tail')
        out.append({'class':name,'targeted':name in target,'adequate_duration':enough,'paired_percent_if_adequate':pairs,'tail_review':review_tail,'status':status,'arms':m})
    return {'class_results':out,'all_target_and_adverse_gates':all(c['status'] in ('candidate-positive','no-material-adverse') for c in out),
            'scope':'same-host resident cursor materialization, QPS all calls; P50/P95/P99 of deterministic uniform sampled individual latencies only; independent diagnostic BAAB, earlier ABBA failed; no automatic merge',
            'memory_peak_bytes_each_arm':[x['peak_aggregate_rss'] for x in arms],'auto_merge':False}
def diagnostic_raw(raw, mode):
    """Predeclared post-timing diagnostic, never alters pooled gate."""
    verified=parsed(raw,mode)
    lines=raw.decode('ascii').splitlines()
    out={}
    def quantiles(values):
        z=sorted(values);n=len(z)
        return {'count':n,'min_ns':z[0],'p50_ns':z[(n+1)//2-1],
                'p95_ns':z[(95*n+99)//100-1],'p99_ns':z[(99*n+99)//100-1],'max_ns':z[-1]}
    for i,c in enumerate(verified['classes']):
        name=c['name']
        if name not in ('SO_high_fanout','OS_high_fanout','SO_full_scan','OS_full_scan'):continue
        v=list(map(int,lines[3+2*i].split(' ')[1:]))
        need(len(v)==4096 and c['samples']==4096,'predeclared exact diagnostic sample count')
        if name.endswith('high_fanout'):
            need(c['probes']==128 and c['stride']==41,'exact alternating hit/miss source schedule')
            # sample i is call i*41; fixture key=(probe*97)%128, so even indices are hits.
            hit=v[0::2];miss=v[1::2]
            out[name]={'hit':quantiles(hit),'miss':quantiles(miss),'miss_ge_min_hit':sum(x>=min(hit) for x in miss),
                       'pooled':quantiles(v)}
        else:
            need(c['probes']==1 and c['stride']==3,'exact full scan single-probe sample schedule')
            out[name]={'pooled':quantiles(v),'ordered_quarters':[quantiles(v[j:j+1024]) for j in range(0,4096,1024)]}
    need(len(out)==4,'exact diagnostic class inventory')
    return out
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
        child=subprocess.run([sys.executable,'-B',str(CODE/'rrk_runtime.py'),'--plan-sha256',plan_sha,'--approval-sha256',digest,'--arm',str(i)],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False,
                             env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')})
        results.append(observe_arm(i,p,plan_sha,digest,child,time.monotonic()-t))
        need(time.monotonic()-batch_start<=4*g.DEADLINE,"bounded batch duration including child cleanup")
    need([x['mode'] for x in results]==list(SCHEDULE),'all four exact same job arms')
    report=summarize(results)
    report['prior_abba']=p['prior_abba']
    report['overall_combined_gate']=False  # Original failed ABBA remains part of gate.
    report['diagnostic_subgroups_and_quarters']=[diagnostic_raw(g.read_regular(RESULT/arm_name(i)/'native.stdout',g.OUTPUT_MAX),SCHEDULE[i]) for i in range(4)]
    g.write_new(WORK/'rrk-summary.json',g.canon({'kind':'rrk-pair-actual-baab-diagnostic-v1','arms':results,'plan_sha256':plan_sha,'approval_sha256':digest,'report':report})+b'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4))
    x=ap.parse_args();p=read_plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'external observed digest required for batch')
        run_batch(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'fixed child arm authorized prior batch')
        sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
