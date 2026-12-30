"""Fail closed: one exact MJS query ABBA, after external reviewed actual plan and same-job benign proof.
No product execution on import; no arbitrary command/input/runtime fallback/retry.
Actual provider-pinned plan is not present until independent root approval.
"""
import argparse, io, os, pathlib, stat, sys, subprocess, time, zipfile
import recovery_guard as g
import mjs_trace_prework_guard as h
import mjs_kernel_exit_observer as stopped
import mjs_kernel_qualification as kernel
import benign_probe as normal
import observe_prework_probe as benign
import mjs_expanded_receipt_oracle as oracle

CODE=pathlib.Path('/bench-code')
WORK=pathlib.Path('/bench')
INPUT=WORK/'mjs-input'
RESULT=WORK/'mjs-result'
PLAN=CODE/'mjs-plan.json'
PROOF=WORK/'mjs-proof'
APPROVAL=PROOF/'mjs-approved.json'
TARGET='triplebit_mjs_timing'
HEAD='fd49060f3dba04485dddffe5f81bc81153f1b9b5'
TREE='7a0dd038774399730c3a4a7d942f13a8ac5cf3bb'
PARENT='6d6639b60ac0a7a8d0825f6d1622fa172e96ac1d'
QUALIFIED=PARENT
STOCK='c488ccf8c06819e51d739878225f368909c0ad56'
FOCUSED='4229a9dbe50b6f412202ae3fb09dd03602952897'
BUFFERED_ARTIFACT_SHA='34a80ba72eb8e39c4285bbd8ae4dfef3f3e94258d9d599b67a7d8f561940d60e'
BUFFERED_HELPER_SHA='1e43d9e15fb25aec86eefd2ca7c3a1f40b3d28b601935695aea37dbe042c19d1'
STOCK_JOBS={'build (macos-latest)':{'id':163058015363,'conclusion':'success'},'build (ubuntu-latest)':{'id':163058015251,'conclusion':'success'},'container':{'id':163058015537,'conclusion':'success'},'publish-release':{'id':163068167388,'conclusion':'skipped'},'release-artifacts':{'id':163058014973,'conclusion':'success'},'sanitizer':{'id':163058015505,'conclusion':'success'}}
FULL_JOBS={'full (macos-latest, off, default)':{'id':163078949767,'conclusion':'success'},'full (macos-latest, off, max)':{'id':163078949441,'conclusion':'success'},'full (macos-latest, on, default)':{'id':163078949597,'conclusion':'success'},'full (macos-latest, on, max)':{'id':163078949510,'conclusion':'success'},'full (ubuntu-latest, off, default)':{'id':163078949789,'conclusion':'success'},'full (ubuntu-latest, off, max)':{'id':163078949549,'conclusion':'success'},'full (ubuntu-latest, on, default)':{'id':163078949636,'conclusion':'success'},'full (ubuntu-latest, on, max)':{'id':163078949742,'conclusion':'success'},'sanitizer (off)':{'id':163078949610,'conclusion':'success'},'sanitizer (on)':{'id':163078949043,'conclusion':'success'}}
FOCUSED_JOBS={'focused (off, off)':{'id':163072242981,'conclusion':'success'},'focused (on, off)':{'id':163072243396,'conclusion':'success'},'focused (on, on)':{'id':163072243371,'conclusion':'success'}}
STACK='default'
SCHEDULE=('off','on','on','off')
SCOPE='exact synthetic single-reader resident monotone merge skip 28672 fixed query ABBA arm, no writes / durable / HTTP'
BASE_GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_GUARD_SHA='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d'
NAMES={'manifest.json','SHA256SUMS','mjs-off','mjs-on'}

def need(x,msg):return g.need(x,msg)
def read_plan(digest):
    need(g.shape(digest) and PLAN.resolve(strict=True)==PLAN and os.statvfs(CODE).f_flag&os.ST_RDONLY,'externally reviewed exact read-only plan')
    raw=g.read_regular(PLAN,g.MIB,digest);p=g.unique_json(raw)
    need(set(p)=={'kind','explicit_root_review','source','qualified','job','build_run','build_job','artifact','stock','full','focused','files','code','limits','schedule','scope','allocator','protocol','qualification'},'strict actual plan shape')
    need(p['kind']=='mjs-runtime-reviewed-actual-plan-v1' and p['explicit_root_review'] is True and p['source']=={'head':HEAD,'tree':TREE,'parent':PARENT} and p['qualified']==QUALIFIED and p['job']=='mjs-runtime' and p['scope']==SCOPE and p['schedule']==list(SCHEDULE) and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['qualification']=='standalone-benign-same-job-positive-required','exact fixed MJS scope, unchanged caps and actual benign gate')
    need(p['code'].get('recovery_guard.py')==BASE_GUARD_SHA and p['code'].get('prework_guard.py')==PREWORK_GUARD_SHA and set(p['code'])=={'recovery_guard.py','prework_guard.py','trace_prework_guard.py','kernel_exit_observer.py','benign_probe.py','benign_prework.cpp','prework_probe.py','observe_prework_probe.py','mjs_expanded_receipt_oracle.py','mjs_kernel_exit_observer.py','mjs_trace_prework_guard.py','mjs_kernel_adapter.py','mjs_kernel_qualification.py','mjs_runtime.py','kernel-proof-summary.json','kernel-qualification-pins.json'},'exact reviewed runtime code inventory')
    for name,sha in p['code'].items():g.read_regular(CODE/name,g.MIB,sha)
    need(set(p['files'])==NAMES and all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=16*g.MIB for v in p['files'].values()),'exact pinned pair files')
    a=p['artifact'];need(set(a)=={'id','name','sha256','size'} and type(a['id']) is int and a['id']>0 and a['name']=='mjs-default-pair-'+HEAD and g.shape(a['sha256']) and 0<a['size']<=32*g.MIB,'actual provider archive only')
    need(g.shape(BUFFERED_ARTIFACT_SHA) and g.shape(BUFFERED_HELPER_SHA) and a['sha256']==BUFFERED_ARTIFACT_SHA,'actual buffered pair HOLD until independent artifact proof')
    for key,head,run,want in (('stock',STOCK,52688103636,STOCK_JOBS),('full',QUALIFIED,52694506907,FULL_JOBS),('focused',FOCUSED,52692466995,FOCUSED_JOBS)):
        v=p[key];need(set(v)=={'run_id','head','attempt','conclusion','jobs'} and v['head']==head and v['attempt']==1 and v['conclusion']=='success' and v['run_id']==run and v['jobs']==want,'exact actual stock/full/focused product CI '+key)
    need(p['build_run']==52708309725 and p['build_job']==163124045124,'exact actual buffered compile-only first attempt')
    return p

def validate_pair(p,materialize=False):
    need(INPUT.resolve(strict=True)==INPUT and not INPUT.is_symlink(),'exact dedicated pair directory')
    if materialize:need({x.name for x in INPUT.iterdir()}=={'artifact.zip'},'only fresh pinned archive before materialization')
    a=p['artifact'];raw=g.read_regular(INPUT/'artifact.zip',32*g.MIB,a['sha256']);need(len(raw)==a['size'],'exact archive size')
    files={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(NAMES) and set(z.namelist())==NAMES,'exact bounded four-file pair inventory')
        for x in z.infolist():
            f=p['files'][x.filename];need(not x.is_dir() and not stat.S_ISLNK(x.external_attr>>16) and not x.flag_bits&1 and x.file_size==f['size'],'safe exact archive member')
            b=z.read(x);need(len(b)==f['size'] and g.sha(b)==f['sha256'],'exact archive member digest');files[x.filename]=b
    pair=g.unique_json(files['manifest.json'])
    need(pair['kind']=='mjs-default-pair-build-only-v1' and pair['stack']==STACK and pair['native_workload_executed'] is False and pair['performance_benchmark_executed'] is False and pair['source']['head']==HEAD and pair['source']['tree']==TREE and pair['source']['parent']==PARENT and pair['source']['parent_tree']=='9666ad972ef3363c3baddf6f3d818dec92438f0a','actual MJS buffered build-only proof')
    opts=[]
    need(pair['optional_flags']==opts and pair['feature_delta']=='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_MERGE_SKIP=1','exact stack and sole MJS macro')
    need(pair['compiler_sha256']=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b','exact compiler')
    off,on=pair['modes']['OFF'],pair['modes']['ON']
    need(set(off['core_objects'])==set(on['core_objects']) and len(off['core_objects'])==21 and {k for k in off['core_objects'] if off['core_objects'][k]!=on['core_objects'][k]}=={'src/query/execution.cpp','src/storage/scan.cpp'},'exact two product object changes')
    need(off['helper_object_sha256']==on['helper_object_sha256']==BUFFERED_HELPER_SHA,'exact actual class-buffered helper object')
    for m in ('off','on'):
        name='mjs-'+m;bin_=files[name];v=pair['modes'][m.upper()]
        need(v['binary_sha256']==g.sha(bin_) and v['binary_size']==len(bin_) and bin_[:6]==b'\x7fELF\x02\x01' and bin_[18:20]==b'>\0','exact approved ELF')
    need(files['SHA256SUMS']==''.join(g.sha(files[k])+'  '+k+'\n' for k in ['mjs-off','mjs-on','manifest.json']).encode(),'exact whole archive member sums')
    # Materialize only the two approved binaries and exact proof members.
    wanted={'manifest.json','SHA256SUMS','mjs-off','mjs-on'}
    for n in wanted:
        b=files[n];dest=INPUT/n
        if materialize:
            need(not dest.exists() and not dest.is_symlink(),'fresh pair materialization')
            g.write_new(dest,b)
            os.chmod(dest,0o500 if n.startswith('mjs-') else 0o400)
        need(g.read_regular(dest,16*g.MIB,p['files'][n]['sha256'])==b,'actual stable exact materialized member')
    need(all(not x.is_symlink() and x.is_file() for x in INPUT.iterdir()) and {x.name for x in INPUT.iterdir()}==wanted|{'artifact.zip'},'exact selected input inventory')
    return pair

def observed(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),p['code']['prework_probe.py'],p['code']['observe_prework_probe.py'],normal.ci_context(),digest)
def approval(p,plan_sha,obs_sha):
    ci=normal.ci_context();need(ci['job']==p['job'],'exact approved runtime job identity')
    o=observed(p,obs_sha)
    return {'kind':'mjs-bound-runtime-observation-v1','plan_sha256':plan_sha,'same_job_prework_observed_sha256':obs_sha,'actual_benign_terminal_sha256':o['terminal_sha256'],'actual_benign_kernel_exit_observed':o['kernel_exit_stop_observed'],'actual_benign_ptrace_evidence_sha256':o['ptrace_evidence_sha256'],'ci':ci,'schedule':list(SCHEDULE)}
def verify_host_provider(p):
    raw=g.read_regular(WORK/'mjs-provider-verified.json',g.MIB)
    expect={'kind':'mjs-actual-provider-verification-v1','source':p['source'],'artifact':p['artifact'],'build_run':p['build_run'],'build_job':p['build_job'],'stock':p['stock'],'full':p['full'],'focused':p['focused'],'files':p['files'],'kernel_qualification_sha256':kernel.kernel_pins()['zip_sha256'],'native_executed':False}
    need(raw==g.canon(expect)+b'\n','actual exact prior host provider proof')
    return raw
def read_approval(p,plan_sha,approval_sha):
    raw=g.read_regular(APPROVAL,g.MIB,approval_sha);v=g.unique_json(raw)
    need(raw==g.canon(approval(p,plan_sha,v['same_job_prework_observed_sha256']))+b'\n','actual same-job approved observed proof')
    need(g.read_regular(PROOF/'benign-observed.json',g.MIB,v['same_job_prework_observed_sha256'])==g.read_regular(WORK/benign.OBSERVED,g.MIB,v['same_job_prework_observed_sha256']),'exact same-job gate observation copied into guarded proof root')
    need(g.read_regular(PROOF/'provider-verified.json',g.MIB)==verify_host_provider(p),'actual exact host provider proof inside guarded scope')
    need(kernel.verify_kernel_qualification(PROOF/'kernel-qualification.zip') is True,'retained actual prior harmless kernel qualification')
    return v
def arm_name(i): return f'{i+1:02d}-{SCHEDULE[i]}'
def previous(i,approval_sha):
    need(set(x.name for x in RESULT.iterdir())=={arm_name(j) for j in range(i)},'exact no missing, repeated or held arm')
    for j in range(i):
        q=RESULT/arm_name(j)
        raw=g.read_regular(q/'observed.json',g.MIB)
        x=g.unique_json(raw)
        terminal=g.read_regular(q/'terminal.json',g.MIB);d=g.unique_json(terminal);stdout=g.read_regular(q/'native.stdout',g.OUTPUT_MAX)
        marker=g.read_regular(q/'completion.json',4096);err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
        need(set(x)=={'kind','index','mode','returncode','terminal_sha256','completion_sha256','stdout_sha256','result','peak_aggregate_rss','elapsed_s','approval_sha256'} and x['kind']=='mjs-observed-arm-v1' and x['index']==j and x['mode']==SCHEDULE[j] and x['returncode']==0 and x['approval_sha256']==approval_sha and x['terminal_sha256']==g.sha(terminal) and x['completion_sha256']==g.sha(marker) and x['stdout_sha256']==g.sha(stdout) and x['result']==d['result']=={'verified':True,**oracle.parse(stdout,SCHEDULE[j])} and x['peak_aggregate_rss']==d['peak_aggregate_rss'] and x['elapsed_s']==d['elapsed_s'],'exact preceding observed PASS')
        need(g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(terminal),'completion_candidate':True} and h.prework_terminal(d,stdout,err,status) is True,'prior independent positive terminal')
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    scope=SCOPE
    def __init__(self,i,p,plan_sha,approval_sha):
        self.i=i;self.mode=SCHEDULE[i];self.p=p;self.plan_sha=plan_sha;self.approval_sha=approval_sha
        self.binary=INPUT/('mjs-'+self.mode)
        self.binary_sha=p['files']['mjs-'+self.mode]['sha256'];self.binary_size=p['files']['mjs-'+self.mode]['size']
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
        return stopped.exact_receipt(stdout,stderr,self.mode)

def pinned_mode(spec):
    need(type(spec) is Adapter and read_plan(spec.plan_sha)==spec.p,'exact immutable source/plan pin')
    return spec.p['files']['mjs-'+spec.mode]

def controller(i,p,plan_sha,approval_sha):
    previous(i,approval_sha);spec=Adapter(i,p,plan_sha,approval_sha)
    ret=h.run_prework_arm(WORK,RESULT/arm_name(i),spec,WORK/'mjs-exclusive.lock')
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
    x={'kind':'mjs-observed-arm-v1','index':i,'mode':SCHEDULE[i],'returncode':0,'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(raw),'result':disk['result'],'peak_aggregate_rss':disk['peak_aggregate_rss'],'elapsed_s':disk['elapsed_s'],'approval_sha256':approval_sha}
    g.write_new(q/'observed.json',g.canon(x)+b'\n');return x

def run_batch(p,plan_sha,obs_sha):
    need(WORK.resolve(strict=True)==WORK and not RESULT.exists() and not PROOF.exists() and not PROOF.is_symlink(),'fresh session, no retry')
    validate_pair(p,materialize=True)
    provider=verify_host_provider(p)
    need(kernel.verify_kernel_qualification(WORK/'kernel-qualification.zip') is True,'actual prior harmless kernel qualification before any product')
    a=approval(p,plan_sha,obs_sha);PROOF.mkdir(mode=0o700)
    (WORK/'kernel-qualification.zip').rename(PROOF/'kernel-qualification.zip')
    need(kernel.verify_kernel_qualification(PROOF/'kernel-qualification.zip') is True,'retained exact prior harmless kernel qualification')
    g.write_new(PROOF/'provider-verified.json',provider)
    g.write_new(PROOF/'benign-observed.json',g.read_regular(WORK/benign.OBSERVED,g.MIB,obs_sha))
    raw=g.canon(a)+b'\n';g.write_new(APPROVAL,raw)
    digest=g.sha(raw);RESULT.mkdir(mode=0o700)
    results=[]
    for i in range(4):
        previous(i,digest)
        t=time.monotonic()
        child=subprocess.run([sys.executable,'-B',str(CODE/'mjs_runtime.py'),'--plan-sha256',plan_sha,'--approval-sha256',digest,'--arm',str(i)],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False,
                             env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')})
        results.append(observe_arm(i,p,plan_sha,digest,child,time.monotonic()-t))
    need([x['mode'] for x in results]==list(SCHEDULE),'all four exact same job arms')
    pairs=[oracle.compare(results[0]['result'],results[1]['result']),oracle.compare(results[3]['result'],results[2]['result'])]
    g.write_new(WORK/'mjs-summary.json',g.canon({'kind':'mjs-pair-actual-abba-v1','arms':results,'pairs':pairs,'performance_gate':all(row['gate'] for p in pairs for row in p),'plan_sha256':plan_sha,'approval_sha256':digest})+b'\n')
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4))
    x=ap.parse_args();p=read_plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'external observed digest required for batch')
        run_batch(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'fixed child arm authorized prior batch')
        sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
