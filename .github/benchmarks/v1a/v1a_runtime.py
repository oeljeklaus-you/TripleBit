"""Exact independently reviewed Linux-only protected V1a timing adapter."""
import os,pathlib,stat,sys,time,subprocess
import recovery_guard as g
import prework_guard as h
import benign_probe as normal
import observe_prework_probe as benign
import receipt_oracle as oracle
import pair_archive
import metrics
import prepare_v1a_provider as provider
WORK=pathlib.Path('/bench');CODE=pathlib.Path('/bench-code')
INPUT=WORK/'v1a-input';PROOF=WORK/'v1a-proof';RESULT=WORK/'v1a-result'
APPROVAL=PROOF/'v1a-approved.json'
PLAN=CODE/'v1a-plan.json'
SCHEDULE=metrics.SCHEDULE
SCOPE='Exact V1a same-algorithm synthetic API overhead, one fixed reviewed cohort; no writes, no general database performance or automatic merge.'
def need(x,msg):return g.need(x,msg)
def get_cohort(p):
    ci=normal.ci_context();need(ci['job'] in p['job_cohort'],'explicit fixed job/call cohort only')
    cohort=p['job_cohort'][ci['job']];need(cohort in oracle.COHORTS,'fixed known cohort')
    return cohort
def read_plan(digest):
    need(g.shape(digest) and PLAN.resolve(strict=True)==PLAN and os.statvfs(CODE).f_flag&os.ST_RDONLY,'reviewed readonly plan')
    p=g.unique_json(g.read_regular(PLAN,g.MIB,digest))
    need(p['explicit_root_review'] is True and p['kind']=='physical-v1a-protected-runtime-reviewed-v1','root exact runtime approval REQUIRED')
    need(p['limits']==normal.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['schedule']==list(SCHEDULE),'all original caps, fixed protocol and schedule')
    need(p['source']['head']=='8f2b97c3db4316c6fa711a893ecf12356c8d2b46' and p['source']['tree']=='47ca5d7992795924bf254345a21a9f8ffd7145e6' and p['artifact']['id']==18251034041 and p['build_run']==52778250938 and p['build_job']==163360207653,'exact compile-only prior source and artifact')
    need(set(p['job_cohort'].values())==set(oracle.COHORTS) and len(p['job_cohort'])==len(oracle.COHORTS),'no missing or duplicate cohort scope')
    need(p['qualification']['mac_default']==p['qualification']['mac_max']=='missing' and p['state']=='Linux-only independent timing scope; Mac default/MAX remain missing; no merge or generalization','explicit Linux-only scope, no Mac qualification')
    need(p['adverse']=={'min_api_wall_each_arm_ns':100_000_000,'max_qps_loss_pct':5,'max_p95_regression_pct':5,'max_p99_regression_pct':5,'max_wall_regression_pct':5,'rss_review_bytes_floor':8388608,'rss_review_pct':10},'exact predeclared adverse controls')
    expected_jobs={'v1a-'+x:x for x in oracle.COHORTS};need(p['job_cohort']==expected_jobs,'exact eight independent job scopes')
    expected_code={'recovery_guard.py','prework_guard.py','benign_probe.py','benign_prework.cpp','prework_probe.py','observe_prework_probe.py','receipt_oracle.py','pair_archive.py','metrics.py','prepare_v1a_provider.py','v1a_runtime.py','source-jobs.json'}
    need(set(p['code'])==expected_code and p['code']['recovery_guard.py']=='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0' and p['code']['prework_guard.py']=='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9','exact unchanged guard source')
    for name,digest in p['code'].items():g.read_regular(CODE/name,g.MIB,digest)
    get_cohort(p);return p
def validate_pair(p,materialize=False):
    need(INPUT.resolve(strict=True)==INPUT and not INPUT.is_symlink(),'exact dedicated input')
    a=p['artifact'];raw=g.read_regular(INPUT/'artifact.zip',32*g.MIB,a['sha256'])
    files=pair_archive.validate(raw,p)
    if materialize:need({x.name for x in INPUT.iterdir()}=={'artifact.zip'},'fresh materialization only')
    for k,b in files.items():
        q=INPUT/k
        if materialize:
            need(not q.exists() and not q.is_symlink(),'fresh file')
            q.parent.mkdir(mode=0o700,exist_ok=True);need(q.parent.resolve(strict=True)==q.parent and not q.parent.is_symlink(),'exact input parent')
            g.write_new(q,b);q.chmod(0o500 if q.name==pair_archive.NAME else 0o400)
        need(g.read_regular(q,16*g.MIB,g.sha(b))==b,'stable exact materialized file')
    need(all(not x.is_symlink() for x in INPUT.rglob('*')) and {x.relative_to(INPUT).as_posix() for x in INPUT.rglob('*') if x.is_file()}==set(files)|{'artifact.zip'} and {x.relative_to(INPUT).as_posix() for x in INPUT.rglob('*') if x.is_dir()}=={'off','on'},'exact input directory inventory')
    return True
def observed(p,digest):
    return benign.verify_observed_prework_probe(str(WORK),'7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d','d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775',normal.ci_context(),digest)
def approval(p,plan_sha,obs_sha,provider_sha):
    return {'kind':'v1a-exact-runtime-observation-v1','plan_sha256':plan_sha,'same_job_prework_observed_sha256':obs_sha,'actual_benign_terminal_sha256':observed(p,obs_sha)['terminal_sha256'],'provider_sha256':provider_sha,'ci':normal.ci_context(),'cohort':get_cohort(p),'schedule':list(SCHEDULE)}
def verify_host_provider(p):
    raw=g.read_regular(WORK/'v1a-provider-verified.json',g.MIB)
    need(raw==g.canon(provider.envelope(p,normal.ci_context()))+b'\n','exact host provider envelope bound to cohort and real same job identity')
    return raw
def read_approval(p,plan_sha,s):
    raw=g.read_regular(APPROVAL,g.MIB,s);v=g.unique_json(raw)
    need(raw==g.canon(approval(p,plan_sha,v['same_job_prework_observed_sha256'],v['provider_sha256']))+b'\n','same exact observed scope')
    need(g.read_regular(PROOF/'benign-observed.json',g.MIB,v['same_job_prework_observed_sha256'])==g.read_regular(WORK/benign.OBSERVED,g.MIB,v['same_job_prework_observed_sha256']),'copied actual same-job proof exact')
    need(g.read_regular(PROOF/'provider-verified.json',g.MIB,v['provider_sha256'])==verify_host_provider(p),'exact provider evidence')
    return v
def arm_name(i):return f'{i+1:02d}-{SCHEDULE[i]}'
def parsed(raw,p,mode):return {'mode':mode,'cohort':get_cohort(p),'classes':oracle.parse(raw,get_cohort(p))}
def previous(i,p,approval_sha):
    need({x.name for x in RESULT.iterdir()}=={arm_name(j) for j in range(i)},'no skipped/repeated arm')
    for j in range(i):
        q=RESULT/arm_name(j);r=g.read_regular(q/'terminal.json',g.MIB);d=g.unique_json(r)
        stdout=g.read_regular(q/'native.stdout',g.OUTPUT_MAX);err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
        marker=g.read_regular(q/'completion.json',4096);o=g.unique_json(g.read_regular(q/'observed.json',g.MIB))
        need(set(o)=={'kind','index','mode','returncode','terminal_sha256','completion_sha256','stdout_sha256','result','peak_aggregate_rss','elapsed_s','approval_sha256'} and o['kind']=='v1a-observed-arm-v1' and o['index']==j and o['mode']==SCHEDULE[j] and o['returncode']==0 and o['approval_sha256']==approval_sha and o['terminal_sha256']==g.sha(r) and o['completion_sha256']==g.sha(marker) and o['stdout_sha256']==g.sha(stdout) and o['result']==d['result']=={'verified':True,**parsed(stdout,p,SCHEDULE[j])} and o['peak_aggregate_rss']==d['peak_aggregate_rss'] and o['elapsed_s']==d['elapsed_s'],'prior arm exact receipt')
        need(g.unique_json(marker)=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(r),'completion_candidate':True} and h.prework_terminal(d,stdout,err,status) is True,'prior strict positive terminal')
class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    scope=SCOPE
    def __init__(self,i,p,plan_sha,approval_sha):
        self.i=i;self.p=p;self.mode=SCHEDULE[i];self.plan_sha=plan_sha;self.approval_sha=approval_sha
        self.binary=INPUT/self.mode/pair_archive.NAME;f=p['files'][self.mode+'/'+pair_archive.NAME]
        self.binary_sha=f['sha256'];self.binary_size=f['size'];self.argv=[str(self.binary),get_cohort(p)];self.allocator='single-arena'
        self.artifact_roots=(INPUT,PROOF,WORK/'prework-benign-input',WORK/'prework-probe-proof',WORK/'prework-probe-run1',*(RESULT/arm_name(j) for j in range(i)))
    def verify_ordinary_ci(self):return read_plan(self.plan_sha)==self.p
    def verify_runtime_approval(self):return read_approval(self.p,self.plan_sha,self.approval_sha)['plan_sha256']==self.plan_sha
    def verify_provenance(self):return validate_pair(self.p) and self.verify_ordinary_ci() and self.verify_runtime_approval()
    def verify_receipts(self,stdout,stderr):
        need(not stderr,'empty native stderr')
        # A completed helper must retire every synthetic fixture, including
        # on-disk sidecars. Counted output is otherwise empty until guard writes
        # recovery terminal streams/marker after this check.
        root=RESULT/arm_name(self.i)
        names={x.name for x in root.iterdir()}
        need(names in (set(),{'native.stdout','native.stderr','gate-status.partial','terminal.json','completion.json'}) and all(x.is_file() and not x.is_symlink() for x in root.iterdir()),'no retained native fixture or unknown files')
        return {'verified':True,**parsed(stdout,self.p,self.mode)}
def controller(i,p,plan_sha,approval_sha):
    previous(i,p,approval_sha);spec=Adapter(i,p,plan_sha,approval_sha)
    need(spec.verify_provenance(),'prior exact scoped approval and provider')
    target=RESULT/arm_name(i);need(not target.exists() and not target.is_symlink(),'fresh counted scratch root')
    need('TMPDIR' not in os.environ,'no inherited TMPDIR')
    os.environ['TMPDIR']=str(target)
    try:ret=h.run_prework_arm(WORK,target,spec,WORK/'v1a-exclusive.lock')
    finally:os.environ.pop('TMPDIR',None)
    print(g.canon(ret).decode('ascii'),flush=True)
    return 0 if ret['final_event']=='PASS' else 2

def observe_arm(i,p,plan_sha,approval_sha,child,elapsed):
    need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and child.stdout.endswith(b'\n') and child.stdout.count(b'\n')==1,'actual fresh controller normal return')
    returned=g.unique_json(child.stdout);q=RESULT/arm_name(i)
    terminal=g.read_regular(q/'terminal.json',g.MIB);marker=g.read_regular(q/'completion.json',4096)
    raw=g.read_regular(q/'native.stdout',g.OUTPUT_MAX);err=benign.p.read_capture(q/'native.stderr',g.OUTPUT_MAX);status=benign.p.read_capture(q/'gate-status.partial',g.OUTPUT_MAX)
    disk=h.validate_completion(returned,terminal,marker,raw,err,status,elapsed)
    spec=Adapter(i,p,plan_sha,approval_sha);need(spec.verify_provenance() and spec.verify_receipts(raw,err)==disk['result'],'independent exact semantic/provenance proof')
    st=spec.binary.stat();need(disk['positive_exec']['actual_exe']==[st.st_dev,st.st_ino],'actual pinned executable inode')
    out={'kind':'v1a-observed-arm-v1','index':i,'mode':SCHEDULE[i],'returncode':0,'terminal_sha256':g.sha(terminal),'completion_sha256':g.sha(marker),'stdout_sha256':g.sha(raw),'result':disk['result'],'peak_aggregate_rss':disk['peak_aggregate_rss'],'elapsed_s':disk['elapsed_s'],'approval_sha256':approval_sha}
    g.write_new(q/'observed.json',g.canon(out)+b'\n');return out

def run_batch(p,plan_sha,obs_sha):
    need(WORK.resolve(strict=True)==WORK and not RESULT.exists() and not PROOF.exists() and not PROOF.is_symlink(),'fresh scope, no retry')
    validate_pair(p,materialize=True)
    provider_raw=verify_host_provider(p)
    a=approval(p,plan_sha,obs_sha,g.sha(provider_raw));PROOF.mkdir(mode=0o700)
    g.write_new(PROOF/'provider-verified.json',provider_raw)
    g.write_new(PROOF/'benign-observed.json',g.read_regular(WORK/benign.OBSERVED,g.MIB,obs_sha))
    raw=g.canon(a)+b'\n';g.write_new(APPROVAL,raw);digest=g.sha(raw);RESULT.mkdir(mode=0o700)
    results=[];batch_start=time.monotonic()
    for i in range(4):
        previous(i,p,digest)
        t=time.monotonic()
        child=subprocess.run([sys.executable,'-B',str(CODE/'v1a_runtime.py'),'--plan-sha256',plan_sha,'--approval-sha256',digest,'--arm',str(i)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False,env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB')})
        results.append(observe_arm(i,p,plan_sha,digest,child,time.monotonic()-t))
        need(time.monotonic()-batch_start<=4*g.DEADLINE,'bounded four-arm including cleanup')
    need([x['mode'] for x in results]==list(SCHEDULE),'all four same-job actual arms')
    rpt=metrics.summarize(get_cohort(p),results)
    g.write_new(WORK/'v1a-summary.json',g.canon({'kind':'v1a-actual-same-host-abba-v1','cohort':get_cohort(p),'ci':normal.ci_context(),'arms':results,'plan_sha256':plan_sha,'approval_sha256':digest,'report':rpt})+b'\n')

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--plan-sha256',required=True);ap.add_argument('--observed-sha256');ap.add_argument('--approval-sha256');ap.add_argument('--arm',type=int,choices=range(4))
    x=ap.parse_args();p=read_plan(x.plan_sha256)
    if x.arm is None:
        need(x.observed_sha256 and not x.approval_sha256,'external actual observed digest only')
        run_batch(p,x.plan_sha256,x.observed_sha256)
    else:
        need(x.approval_sha256 and not x.observed_sha256,'fixed prior approved arm only')
        sys.exit(controller(x.arm,p,x.plan_sha256,x.approval_sha256))
