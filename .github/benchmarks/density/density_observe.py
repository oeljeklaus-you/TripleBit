"""External independent normal-return and raw receipt observer; one graph only."""
import argparse,os,stat,subprocess,sys,time,pathlib
import recovery_guard as g
import density_trace_guard as h
import density_admission as c
import density_provider as p
import density_kernel_oracle as oracle
def read_native(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());g.need(stat.S_ISREG(a.st_mode) and 0<=a.st_size<=limit,'bounded regular native capture')
        data=f.read(limit+1);b=os.fstat(f.fileno())
        g.need(len(data)==a.st_size and all(getattr(a,k)==getattr(b,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable exact native bytes')
        return data
def verify_result(w,ret,elapsed,bundle):
    r=w/'density-arm';raw=g.read_regular(r/'terminal.json',g.MIB);marker=g.read_regular(r/'completion.json',4096)
    out=read_native(r/'native.stdout',g.OUTPUT_MAX);err=read_native(r/'native.stderr',g.OUTPUT_MAX);gate=read_native(r/'gate-status.partial',g.OUTPUT_MAX)
    d=h.validate_completion(ret,raw,marker,out,err,gate,elapsed)
    res=oracle.exact_receipt(out,err,'BASE',bundle)
    st=(w/'density-artifacts/density-correctness').stat();ident=d['positive_exec']['identity']
    g.need((ident['dev'],ident['ino'])==(st.st_dev,st.st_ino) and d['scope']==oracle.scope(bundle) and d['result']==res and res['verified'] is True and d['exit_race'] is None and d['fd_exit_race'] is None,'same immutable actual binary, complete exact independent receipt and no old exit recovery')
    g.need({q.name for q in r.iterdir()}=={'native.stdout','native.stderr','gate-status.partial','terminal.json','completion.json'} and g.logical_size((w,))<=g.SCRATCH_MAX,'exact native-only inventory and total workspace scratch')
    return d,res,g.sha(raw),g.sha(marker)
def main():
    p0=argparse.ArgumentParser()
    for n in ('workspace','plan-sha256','prework-observed-sha256','provider-sha256'):p0.add_argument('--'+n,required=True)
    a=p0.parse_args();w,proof=c.root_paths(a.workspace)
    approval=c.expected_approval(w,a.plan_sha256,a.prework_observed_sha256,a.provider_sha256);bundle=approval['class']
    g.need(not proof.exists() and not proof.is_symlink() and not (w/'density-arm').exists() and not (w/'density-exclusive.lock').exists(),'fresh one graph/one attempt')
    proof.mkdir(mode=0o700);raw=g.canon(approval)+b'\n';ap=g.sha(raw);g.write_new(proof/'approval.json',raw)
    g.need(g.read_regular(proof/'approval.json',g.MIB,ap)==raw and p.validate_artifact(w,materialize=True) is True and g.logical_size((w,))<=g.SCRATCH_MAX,'exact one admission and full initial scratch cap')
    env={k:os.environ[k] for k in ('PATH','LANG','LC_ALL','TZ','GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','DENSITY_CLASS') if k in os.environ}
    cmd=[sys.executable,'-B','/bench-code/density_arm_runner.py','--workspace',str(w),'--plan-sha256',a.plan_sha256,'--approval-sha256',ap,'--prework-observed-sha256',a.prework_observed_sha256,'--provider-sha256',a.provider_sha256]
    t=time.monotonic();child=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False);elapsed=time.monotonic()-t
    g.need(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE,'actual independent bounded normal controller return')
    ret=g.unique_json(child.stdout);g.need(child.stdout==g.canon(ret)+b'\n','exact returned canonical proof')
    d,res,terminal,marker=verify_result(w,ret,elapsed,bundle)
    event={'kind':'density-one-graph-observed-v1','final_event':'DENSITY_CORRECTNESS_PASS','class':bundle,'ci':approval['ci'],'approval_sha256':ap,'provider_sha256':a.provider_sha256,'prework_observed_sha256':a.prework_observed_sha256,'plan_sha256':a.plan_sha256,'terminal_sha256':terminal,'completion_candidate_sha256':marker,'actual_normal_return':True,'returned_stdout_sha256':g.sha(child.stdout),'receipt':res,'peak_aggregate_rss_bytes':d['peak_aggregate_rss'],'scratch_peak':d['scratch_peak'],'workspace_free_min':d['workspace_free_min'],'tmp_free_min':d['tmp_free_min'],'quiet_cpu_samples':d['quiet_cpu_samples'],'ptrace_evidence_sha256':g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])),'prework_evidence_sha256':g.sha(g.canon(d['positive_prework'])),'guard_elapsed_s_for_cap_only':d['elapsed_s'],'controller_elapsed_s_for_cap_only':elapsed,'retained_rss':None,'performance_measured':False}
    raw=g.canon(event)+b'\n';g.write_new(proof/'observed.json',raw);g.need(g.read_regular(proof/'observed.json',g.MIB)==raw,'exact independent observed resource/correctness')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
if __name__=='__main__':main()
