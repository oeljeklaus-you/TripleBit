"""Observe actual normal return of the fixed harmless prework launcher.
No product benchmark, no retry, external reviewed pins and approval required.
"""
from __future__ import annotations
import argparse, math, os, pathlib, subprocess, sys, time
import recovery_guard as g
import smf_trace_prework_guard as h
import smf_prework_probe as p
import benign_probe as normal
import smf_kernel_exit_observer as kernel_oracle
import default_scope_observer as dso
OBSERVED='prework-probe-observed.json'
def source_pins(launcher_sha,observer_sha):
    src=pathlib.Path(__file__).resolve(strict=True)
    g.need(src==p.CODE/'smf_observe_prework_probe.py' and pathlib.Path(p.__file__).resolve(strict=True)==p.CODE/'smf_prework_probe.py' and g.shape(observer_sha) and p.source_pins(launcher_sha) is True,'exact independently reviewed prework observation source')
    g.read_regular(src,g.MIB,observer_sha)
    g.need(pathlib.Path(kernel_oracle.__file__).resolve(strict=True)==p.CODE/'smf_kernel_exit_observer.py','exact separate observer source path')
    g.read_regular(p.CODE/'smf_kernel_exit_observer.py',g.MIB,'c2f4a6eca1dcfd0fdd289069179dd554bc6556ce9a5058d7df65f96b7ffc339c')
def verify_files(paths,launcher_sha,ci,elapsed):
    g.need(paths.proof.resolve(strict=True)==paths.proof and paths.output.resolve(strict=True)==paths.output and {n.name for n in paths.proof.iterdir()}=={'approval.json','attempt-once.json'} and {n.name for n in paths.output.iterdir()}=={'terminal.json','completion.json','probe-verification.json','native.stdout','native.stderr','gate-status.partial','default-scope.json'},'exact positive prework probe inventory, no HOLD')
    approval=g.read_regular(paths.approval,g.MIB);approval_sha=g.sha(approval);x=p.approval_schema(approval,approval_sha,launcher_sha)
    g.need(x['ci']==ci,'same actual CI approval')
    spec=p.BenignPrework(x,approval_sha,launcher_sha,paths);g.need(spec.verify_provenance() is True,'unchanged exact benign input and prior normal gate proof')
    attempt=g.read_regular(paths.attempt,4096);g.need(attempt==g.canon({'kind':'smf-benign-prework-attempt-once-v1','approval_sha256':approval_sha,'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':launcher_sha})+b'\n','exact consumed-once record')
    terminal=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096);disk=g.unique_json(terminal)
    captures=[p.read_capture(paths.output/n,g.OUTPUT_MAX) for n in ('native.stdout','native.stderr','gate-status.partial')]
    # Consumer acceptance also depends on actual observer normal-return record.
    v=p.validate_completion({**disk,'final_event':'PASS'},terminal,marker,*captures,x,elapsed)
    g.need(kernel_oracle.verify(disk,*captures) is True,'independent actual kernel exit stop proof')
    scope_raw=g.read_regular(paths.output/'default-scope.json',g.MIB);dso.verify_scope(scope_raw,disk);v['default_scope_sha256']=g.sha(scope_raw)
    v.update({'approval_sha256':approval_sha,'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':launcher_sha,'attempt_sha256':g.sha(attempt),'ci':ci})
    raw=g.read_regular(paths.output/'probe-verification.json',g.MIB);g.need(raw==g.canon(v)+b'\n','exact verified persisted harmless prework result')
    return v,raw
def observation(v,raw,launcher_sha,observer_sha,ci,elapsed):
    g.need(type(elapsed) in (float,int) and math.isfinite(elapsed) and 0<elapsed<g.DEADLINE and v['final_event']=='PREWORK_PROBE_PASS' and v['ci']==ci and v['launcher_sha256']==launcher_sha and v['prework_guard_sha256']==p.PREWORK_SHA and g.shape(observer_sha),'actual positive harmless prework launcher observation')
    return {'kind':'smf-benign-kernel-exit-observed-v1','returncode':0,'stdout_sha256':g.sha(raw),'stderr_sha256':g.sha(b''),'verification_sha256':g.sha(raw),'approval_sha256':v['approval_sha256'],'terminal_sha256':v['terminal_sha256'],'completion_candidate_sha256':v['completion_candidate_sha256'],'prework_evidence_sha256':v['prework_evidence_sha256'],'ptrace_revision':v['ptrace_revision'],'kernel_exit_stop_observed':v['kernel_exit_stop_observed'],'ptrace_evidence_sha256':v['ptrace_evidence_sha256'],'build_proof_sha256':v['build_proof_sha256'],'default_scope_sha256':v['default_scope_sha256'],'runner_identity_sha256':v['runner_identity_sha256'],'stable_maps_revision':v['stable_maps_revision'],'stable_maps_evidence_sha256':v['stable_maps_evidence_sha256'],'attempt_sha256':v['attempt_sha256'],'base_guard_sha256':p.BASE_SHA,'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':launcher_sha,'observer_sha256':observer_sha,'ci':ci,'elapsed_s':elapsed}

def verify_observed_prework_probe(workspace,launcher_sha,observer_sha,ci,observed_sha):
    paths=p.Paths.from_arg(workspace);source_pins(launcher_sha,observer_sha)
    g.need(normal.ci_context()==ci and g.shape(observed_sha),'same actual first-attempt CI and external observed digest')
    raw=g.read_regular(paths.workspace/OBSERVED,g.MIB,observed_sha);x=g.unique_json(raw)
    g.need(type(x) is dict and x.get('kind')=='smf-benign-kernel-exit-observed-v1' and type(x.get('returncode')) is int and x['returncode']==0 and type(x.get('elapsed_s')) in (int,float) and math.isfinite(x['elapsed_s']) and 0<x['elapsed_s']<g.DEADLINE,'actual bounded observed normal launcher return')
    v,vr=verify_files(paths,launcher_sha,ci,x['elapsed_s']);expected=observation(v,vr,launcher_sha,observer_sha,ci,x['elapsed_s'])
    g.need(raw==g.canon(expected)+b'\n','exact independent observation envelope binds real normal return and prework proof')
    return expected

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--approval-sha256',required=True);ap.add_argument('--launcher-sha256',required=True);ap.add_argument('--observer-sha256',required=True);a=ap.parse_args()
    paths=p.Paths.from_arg(a.workspace);source_pins(a.launcher_sha256,a.observer_sha256);ci=normal.ci_context()
    g.need(not (paths.workspace/OBSERVED).exists() and not (paths.workspace/OBSERVED).is_symlink() and not paths.attempt.exists() and not paths.output.exists() and not paths.lock.exists(),'fresh one benign prework observation only')
    x=p.approval_schema(g.read_regular(paths.approval,g.MIB,a.approval_sha256),a.approval_sha256,a.launcher_sha256)
    g.need(x['ci']==ci,'actual external approval for this CI')
    start=time.monotonic()
    child=subprocess.run([sys.executable,'-B','/bench-code/smf_prework_probe.py','--workspace',str(paths.workspace),'--approval-sha256',a.approval_sha256],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=g.DEADLINE,check=False)
    elapsed=time.monotonic()-start
    g.need(child.returncode==0 and 0<elapsed<g.DEADLINE and not child.stderr and 0<len(child.stdout)<=g.MIB,'actual bounded independent launcher normal return')
    v,vr=verify_files(paths,a.launcher_sha256,ci,elapsed)
    g.need(child.stdout==vr and v['approval_sha256']==a.approval_sha256,'actual launcher stdout equals verified file')
    proof=g.canon(observation(v,vr,a.launcher_sha256,a.observer_sha256,ci,elapsed))+b'\n'
    g.write_new(paths.workspace/OBSERVED,proof);g.need(g.read_regular(paths.workspace/OBSERVED,g.MIB)==proof and time.monotonic()-start<g.DEADLINE,'actual bounded independent observer completion')
    print(proof.decode(),end='',flush=True)
if __name__=='__main__':main()
