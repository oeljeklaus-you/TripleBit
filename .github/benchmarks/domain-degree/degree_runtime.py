"""Fail closed: one exact degree query ABBA, after external reviewed actual plan and same-job benign proof.
No product execution on import; no arbitrary command/input/runtime fallback/retry.
Actual provider-pinned plan is not present until independent root approval.
"""
import argparse, io, os, pathlib, stat, sys, subprocess, time, zipfile
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import observe_prework_probe as benign
import long_receipt_oracle as oracle
import degree_buffered_acceptance as acceptance

CODE=pathlib.Path('/bench-code')
WORK=pathlib.Path('/bench')
INPUT=WORK/'degree-input'
RESULT=WORK/'degree-result'
PLAN=CODE/'degree-plan.json'
PROOF=WORK/'degree-proof'
APPROVAL=PROOF/'degree-approved.json'
TARGET='triplebit_domain_degree_timing'
HEAD='50897e74f17708121bb2b232f4cb5f5786a78f80'
TREE='3db535cbcbc31efb39c1fbda2132194e51f4768b'
PARENT='7ec6ae11c8765420984849545fcb583e48eaf2eb'
QUALIFIED=PARENT
DIAGNOSTIC='a1fd864f6b4b26f3551144854a48fc677251acc4'
SCOPED='416d4a043c0ca254ffb400871b8421ca374f7102'
MAC='b63b08069bac9bb453ee2ed1c321414c2745208e'
MAC_REVIEW_SHA='5d2230c07a6c48548cf45c22cc9c7bf7acf5a9e12ecbb812c64e7a6a59eebd6f'
# Exact original result is retained, never converted to a green run.
ORIGINAL_JOBS={'focused (b1, off)':{'id':163079063805,'conclusion':'success'},'focused (b1, on)':{'id':163079064146,'conclusion':'success'},'focused (default, off)':{'id':163079064101,'conclusion':'success'},'focused (default, on)':{'id':163079064160,'conclusion':'success'},'focused (frozen, off)':{'id':163079064116,'conclusion':'success'},'focused (frozen, on)':{'id':163079064058,'conclusion':'success'},'focused (max, off)':{'id':163079064086,'conclusion':'success'},'focused (max, on)':{'id':163079064176,'conclusion':'success'},'focused (p1, off)':{'id':163079064096,'conclusion':'success'},'focused (p1, on)':{'id':163079064212,'conclusion':'success'},'maximum (macos-latest, off)':{'id':163079063767,'conclusion':'cancelled'},'maximum (macos-latest, on)':{'id':163079063957,'conclusion':'cancelled'},'maximum (ubuntu-latest, off)':{'id':163079063828,'conclusion':'success'},'maximum (ubuntu-latest, on)':{'id':163079063864,'conclusion':'success'},'maximum-sanitizer (off)':{'id':163079063729,'conclusion':'failure'},'maximum-sanitizer (on)':{'id':163079063423,'conclusion':'failure'}}
SCOPED_JOBS={'maximum-sanitizer-scoped (off)':{'id':163109115562,'conclusion':'success'},'maximum-sanitizer-scoped (on)':{'id':163109115148,'conclusion':'success'}}
MAC_EXPECTED_JOBS={'maximum-mac (off)':{'id':163111118713,'conclusion':'success'},'maximum-mac (on)':{'id':163111119114,'conclusion':'success'}}
STACK='default'
SCHEDULE=('off','on','on','off')
SCOPE='exact synthetic single-reader SP/OP degree 61440 interleaved query ABBA arm, no writes / durable / HTTP'
BASE_GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_GUARD_SHA='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
NAMES={'manifest.json','SHA256SUMS','degree-off','degree-on'}

def need(x,msg):return g.need(x,msg)
def read_plan(digest):
    need(g.shape(digest) and PLAN.resolve(strict=True)==PLAN and os.statvfs(CODE).f_flag&os.ST_RDONLY,'externally reviewed exact read-only plan')
    raw=g.read_regular(PLAN,g.MIB,digest);p=g.unique_json(raw)
    need(set(p)=={'kind','explicit_root_review','source','qualified','job','build_run','build_job','artifact','ordinary','dedicated','scoped','mac','mac_review_sha256','files','code','limits','schedule','scope','allocator','protocol','qualification'},'strict actual plan shape')
    need(p['kind']=='degree-runtime-reviewed-actual-plan-v2' and p['explicit_root_review'] is True and p['source']=={'head':HEAD,'tree':TREE,'parent':PARENT} and p['qualified']==QUALIFIED and p['job']=='degree-runtime' and p['scope']==SCOPE and p['schedule']==list(SCHEDULE) and p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['qualification']=='standalone-benign-same-job-positive-required','exact fixed degree scope, unchanged caps and actual benign gate')
    need(p['code'].get('recovery_guard.py')==BASE_GUARD_SHA and p['code'].get('prework_guard.py')==PREWORK_GUARD_SHA and set(p['code'])=={'recovery_guard.py','prework_guard.py','benign_probe.py','benign_prework.cpp','prework_probe.py','observe_prework_probe.py','base_oracle.py','long_receipt_oracle.py','degree_runtime.py','degree_buffered_acceptance.py'},'exact reviewed runtime code inventory')
    for name,sha in p['code'].items():g.read_regular(CODE/name,g.MIB,sha)
    need(set(p['files'])==NAMES and all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=16*g.MIB for v in p['files'].values()),'exact pinned pair files')
    a=p['artifact'];need(set(a)=={'id','name','sha256','size'} and type(a['id']) is int and a['id']>0 and a['name']=='domain-degree-b1-'+STACK+'-pair-'+HEAD and g.shape(a['sha256']) and 0<a['size']<=32*g.MIB,'actual provider archive only')
    # Authenticate the actual corrected original failures/cancellations
    # and BOTH newly completed exact replacement gates. A missing Mac
    # review is a hard HOLD (no plan or actual provider proof may exist).
    need(g.shape(MAC_REVIEW_SHA) and p['mac_review_sha256']==MAC_REVIEW_SHA,'actual reviewed complete Mac replacement proof required')
    for key,head,run,conclusion in (('ordinary',QUALIFIED,52690043753,'success'),('dedicated',DIAGNOSTIC,52694541003,'failure'),('scoped',SCOPED,52703743574,'success'),('mac',MAC,52704365700,'success')):
        v=p[key];need(set(v)=={'run_id','head','attempt','conclusion','jobs'} and v['head']==head and v['attempt']==1 and v['conclusion']==conclusion and v['run_id']==run and type(v['jobs']) is dict,'actual exact independent gate '+key)
    need({k:v['conclusion'] for k,v in p['ordinary']['jobs'].items()}=={'build (ubuntu-latest)':'success','build (macos-latest)':'success','container':'success','sanitizer':'success','release-artifacts':'skipped','publish-release':'skipped'},'actual stock clean green')
    need(p['dedicated']['jobs']==ORIGINAL_JOBS,'preserve corrected original exact 12 success + 2 broad ASan failures + 2 no-step Mac cancellations')
    need(p['scoped']['jobs']==SCOPED_JOBS,'actual exact two scoped compatible 11-test sanitized maximum gates')
    need(p['mac']['jobs']==MAC_EXPECTED_JOBS,'actual exact two full Mac 66-test replacements, no substituted jobs')
    need(p['build_run']==52709369982 and p['build_job']==163127527888,'exact actual compile-only first attempt')
    return p

def validate_pair(p,materialize=False):
    need(INPUT.resolve(strict=True)==INPUT and not INPUT.is_symlink(),'exact dedicated pair directory')
    if materialize:need({x.name for x in INPUT.iterdir()}=={'artifact.zip'},'only fresh pinned archive before materialization')
    a=p['artifact'];raw=g.read_regular(INPUT/'artifact.zip',32*g.MIB,a['sha256']);need(len(raw)==a['size'],'exact archive size')
    files={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(NAMES) and set(z.namelist())==NAMES,'exact bounded seven-file pair inventory')
        for x in z.infolist():
            f=p['files'][x.filename];need(not x.is_dir() and not stat.S_ISLNK(x.external_attr>>16) and not x.flag_bits&1 and x.file_size==f['size'],'safe exact archive member')
            b=z.read(x);need(len(b)==f['size'] and g.sha(b)==f['sha256'],'exact archive member digest');files[x.filename]=b
    pair=g.unique_json(files['manifest.json'])
    need(pair['kind']=='standalone-degree-b1-pair-build-only-v1' and pair['stack']==STACK and pair['native_workload_executed'] is False and pair['performance_benchmark_executed'] is False and pair['source']['head']==HEAD and pair['source']['tree']==TREE and pair['source']['parent']==PARENT and pair['source']['parent_tree']=='e5db37c5fc22500265b313e8e14e9ae5934a705d','actual standalone B1 build-only proof')
    opts=['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'] if STACK=='max' else []
    need(pair['optional_flags']==opts and pair['feature_delta']=='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE=1','exact stack and sole degree macro')
    need(pair['compiler_sha256']=='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b','exact compiler')
    off,on=pair['modes']['OFF'],pair['modes']['ON']
    need(set(off['core_objects'])==set(on['core_objects']) and len(off['core_objects'])==21 and {k for k in off['core_objects'] if off['core_objects'][k]!=on['core_objects'][k]}=={'src/query/execution.cpp'},'exact sole product object change')
    need(off['helper_object_sha256']==on['helper_object_sha256']=='50bec0764e9a6f0310be62a8dbdc14f92ac90778a8ae5240088338b372689e68','exact independently verified fully buffered helper object')
    for m in ('off','on'):
        name='degree-'+m;bin_=files[name];v=pair['modes'][m.upper()]
        need(v['binary_sha256']==g.sha(bin_) and v['binary_size']==len(bin_) and bin_[:6]==b'\x7fELF\x02\x01' and bin_[18:20]==b'>\0','exact approved ELF')
    need(files['SHA256SUMS']==''.join(g.sha(files[k])+'  '+k+'\n' for k in ['degree-off','degree-on','manifest.json']).encode(),'exact whole archive member sums')
    # Materialize only the two approved binaries and exact proof members.
    wanted={'manifest.json','SHA256SUMS','degree-off','degree-on'}
    for n in wanted:
        b=files[n];dest=INPUT/n
        if materialize:
            need(not dest.exists() and not dest.is_symlink(),'fresh pair materialization')
            g.write_new(dest,b)
            os.chmod(dest,0o500 if n.startswith('degree-') else 0o400)
        need(g.read_regular(dest,16*g.MIB,p['files'][n]['sha256'])==b,'actual stable exact materialized member')
    need(all(not x.is_symlink() and x.is_file() for x in INPUT.iterdir()) and {x.name for x in INPUT.iterdir()}==wanted|{'artifact.zip'},'exact selected input inventory')
    return pair

def observed(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),p['code']['prework_probe.py'],p['code']['observe_prework_probe.py'],normal.ci_context(),digest)
def approval(p,plan_sha,obs_sha):
    ci=normal.ci_context();need(ci['job']==p['job'],'exact approved runtime job identity')
    o=observed(p,obs_sha)
    return {'kind':'degree-bound-runtime-observation-v1','plan_sha256':plan_sha,'same_job_prework_observed_sha256':obs_sha,'actual_benign_terminal_sha256':o['terminal_sha256'],'ci':ci,'schedule':list(SCHEDULE)}
def verify_host_provider(p):
    raw=g.read_regular(WORK/'degree-provider-verified.json',g.MIB)
    expect={'kind':'domain-degree-actual-provider-verification-v2','source':p['source'],'artifact':p['artifact'],'build_run':p['build_run'],'build_job':p['build_job'],'ordinary':p['ordinary'],'dedicated':p['dedicated'],'scoped':p['scoped'],'mac':p['mac'],'mac_review_sha256':p['mac_review_sha256'],'files':p['files'],'native_executed':False}
    need(raw==g.canon(expect)+b'\n','actual exact prior host provider proof')
    return raw
def read_approval(p,plan_sha,approval_sha):
    raw=g.read_regular(APPROVAL,g.MIB,approval_sha);v=g.unique_json(raw)
    need(raw==g.canon(approval(p,plan_sha,v['same_job_prework_observed_sha256']))+b'\n','actual same-job approved observed proof')
    need(g.read_regular(PROOF/'benign-observed.json',g.MIB,v['same_job_prework_observed_sha256'])==g.read_regular(WORK/benign.OBSERVED,g.MIB,v['same_job_prework_observed_sha256']),'exact same-job gate observation copied into guarded proof root')
    need(g.read_regular(PROOF/'provider-verified.json',g.MIB)==verify_host_provider(p),'actual exact host provider proof inside guarded scope')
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
        need(set(x)=={'kind','index','mode','returncode','terminal_sha256','completion_sha256','stdout_sha256','result','peak_aggregate_rss','elapsed_s','approval_sha256'} and x['kind']=='degree-observed-arm-v1' and x['index']==j and x['mode']==SCHEDULE[j] and x['returncode']==0 and x['approval_sha256']==approval_sha and x['terminal_sha256']==g.sha(terminal) and x['completion_sha256']==g.sha(marker) and x['stdout_sha256']==g.sha(stdout) and x['result']==d['result']=={'verified':True,**oracle.parse(stdout,SCHEDULE[j])} and x['peak_aggregate_rss']==d['peak_aggregate_rss'] and x['elapsed_s']==d['elapsed_s'],'exact preceding observed PASS')
        need(g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(terminal),'completion_candidate':True} and h.prework_terminal(d,stdout,err,status) is True,'prior independent positive terminal')
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    scope=SCOPE
    def __init__(self,i,p,plan_sha,approval_sha):
        self.i=i;self.mode=SCHEDULE[i];self.p=p;self.plan_sha=plan_sha;self.approval_sha=approval_sha
        self.binary=INPUT/('degree-'+self.mode)
        self.binary_sha=p['files']['degree-'+self.mode]['sha256'];self.binary_size=p['files']['degree-'+self.mode]['size']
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
        result=oracle.parse(stdout,self.mode)
        need(all(x['sum_timed_ns']>=100_000_000 for x in result['classes']),'predeclared minimum 100ms each class')
        return {'verified':True,**result}

def controller(i,p,plan_sha,approval_sha):
    previous(i,approval_sha);spec=Adapter(i,p,plan_sha,approval_sha)
    ret=h.run_prework_arm(WORK,RESULT/arm_name(i),spec,WORK/'degree-exclusive.lock')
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
    x={'kind':'degree-observed-arm-v1','index':i,'mode':SCHEDULE[i],'returncode':0,'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(raw),'result':disk['result'],'peak_aggregate_rss':disk['peak_aggregate_rss'],'elapsed_s':disk['elapsed_s'],'approval_sha256':approval_sha}
    g.write_new(q/'observed.json',g.canon(x)+b'\n');return x

def run_batch(p,plan_sha,obs_sha):
    need(WORK.resolve(strict=True)==WORK and not RESULT.exists() and not PROOF.exists() and not PROOF.is_symlink(),'fresh session, no retry')
    validate_pair(p,materialize=True)
    provider=verify_host_provider(p)
    a=approval(p,plan_sha,obs_sha);PROOF.mkdir(mode=0o700)
    g.write_new(PROOF/'provider-verified.json',provider)
    g.write_new(PROOF/'benign-observed.json',g.read_regular(WORK/benign.OBSERVED,g.MIB,obs_sha))
    raw=g.canon(a)+b'\n';g.write_new(APPROVAL,raw)
    digest=g.sha(raw);RESULT.mkdir(mode=0o700)
    results=[]
    for i in range(4):
        previous(i,digest)
        t=time.monotonic()
        child=subprocess.run([sys.executable,'-B',str(CODE/'degree_runtime.py'),'--plan-sha256',plan_sha,'--approval-sha256',digest,'--arm',str(i)],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False,
                             env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')})
        results.append(observe_arm(i,p,plan_sha,digest,child,time.monotonic()-t))
    need([x['mode'] for x in results]==list(SCHEDULE),'all four exact same job arms')
    previous(4,digest)
    raw_arms=[g.read_regular(RESULT/arm_name(i)/'native.stdout',g.OUTPUT_MAX) for i in range(4)]
    comparison=acceptance.evaluate(raw_arms)
    need(all({'verified':True,**a}==r['result'] for a,r in zip(comparison['arms'],results)),'exact independently reparsed all four raw semantic/measurement receipts')
    g.write_new(WORK/'degree-summary.json',g.canon({'kind':'degree-buffered-pair-actual-abba-v1','arms':results,'pairs':comparison['pairs'],'performance_gate':comparison['all_pass'],'plan_sha256':plan_sha,'approval_sha256':digest})+b'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4))
    x=ap.parse_args();p=read_plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'external observed digest required for batch')
        run_batch(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'fixed child arm authorized prior batch')
        sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
