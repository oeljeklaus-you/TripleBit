"""External same-job observer of the fixed gate-only launcher.

The wrapper records an actual zero exit and exact stdout, not merely a disk
marker. On failure it never retries or allows another workload to follow.
"""
from __future__ import annotations
import argparse, os, pathlib, subprocess, sys, time
import benign_probe as b
import recovery_guard as g

OBSERVED='gate-probe-observed.json'
OBSERVED_KIND='benign-gate-only-observed-v1'

def source_pins(guard_sha,launcher_sha,observer_sha):
    source=pathlib.Path(__file__).resolve(strict=True)
    g.need(source==pathlib.Path('/bench-code/observe_probe.py') and pathlib.Path(g.__file__).resolve(strict=True)==source.with_name('recovery_guard.py') and pathlib.Path(b.__file__).resolve(strict=True)==source.with_name('benign_probe.py'),'exact reviewed sibling source paths')
    g.need(os.statvfs(source.parent).f_flag&os.ST_RDONLY,'actual read-only source mount')
    g.need(guard_sha==b.GUARD_SHA and all(g.shape(v) for v in (guard_sha,launcher_sha,observer_sha)),'external exact source pins')
    g.read_regular(pathlib.Path(g.__file__),g.MIB,guard_sha)
    g.read_regular(pathlib.Path(b.__file__),g.MIB,launcher_sha)
    g.read_regular(source,g.MIB,observer_sha)

def verify_probe_files(paths,guard_sha,launcher_sha,ci,elapsed):
    g.need(paths.proof.is_dir() and not paths.proof.is_symlink() and paths.output.is_dir() and not paths.output.is_symlink() and paths.proof.resolve(strict=True)==paths.proof and paths.output.resolve(strict=True)==paths.output,'exact proof directories')
    g.need({p.name for p in paths.proof.iterdir()}=={'approval.json','attempt-once.json'} and {p.name for p in paths.output.iterdir()}=={'terminal.json','completion.json','probe-verification.json','native.stdout','native.stderr','gate-status.partial'},'exact positive output inventory, no HOLD')
    approval=g.read_regular(paths.approval,g.MIB);approval_sha=g.sha(approval)
    x=b.approval_schema(approval,approval_sha,launcher_sha)
    g.need(guard_sha==x['guard_sha256'] and ci==x['ci'],'exact same-job approval')
    attempt=g.read_regular(paths.attempt,4096)
    g.need(attempt==g.canon({'kind':'benign-gate-only-attempt-once-v1','approval_sha256':approval_sha,'guard_sha256':guard_sha,'launcher_sha256':launcher_sha})+b'\n','actual consumed-once record')
    terminal=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096)
    disk=g.unique_json(terminal)
    # This reconstruction alone cannot establish a runtime PASS: main requires
    # the independently observed normal launcher result; consumers require its
    # exact observation envelope tied to the same reviewed CI run.
    g.need(g.exit_race_terminal(disk) is True,'independent exact v3 bounded-readiness-aware terminal proof')
    returned={**disk,'final_event':'PASS'}
    v=b.validate_completion(returned,terminal,marker,x,elapsed)
    v.update({'approval_sha256':approval_sha,'guard_sha256':guard_sha,'launcher_sha256':launcher_sha,'attempt_sha256':g.sha(attempt),'ci':ci})
    for n in ('native.stdout','native.stderr','gate-status.partial'):
        b.empty_regular(paths.output/n)
    g.need(disk['gate_status_sha256']==g.sha(b''),'consumed status frame empty evidence')
    vr=g.read_regular(paths.output/'probe-verification.json',g.MIB)
    g.need(vr==g.canon(v)+b'\n','exact positive verification file')
    return v,vr

def build_observation(v,vr,guard_sha,launcher_sha,observer_sha,ci,elapsed):
    g.need(type(elapsed) in (int,float) and 0<elapsed<180 and v['final_event']=='GATE_PROBE_PASS' and v['ci']==ci and v['guard_sha256']==guard_sha and v['launcher_sha256']==launcher_sha and g.shape(observer_sha),'bounded actual observation and exact CI pins')
    return {'kind':OBSERVED_KIND,'returncode':0,'stdout_sha256':g.sha(vr),'stderr_sha256':g.sha(b''),'verification_sha256':g.sha(vr),'approval_sha256':v['approval_sha256'],'terminal_sha256':v['terminal_sha256'],'completion_candidate_sha256':v['completion_candidate_sha256'],'attempt_sha256':v['attempt_sha256'],'guard_sha256':guard_sha,'launcher_sha256':launcher_sha,'observer_sha256':observer_sha,'ci':ci,'elapsed_s':elapsed}

def verify_observed_probe(workspace,expected_guard_sha,expected_launcher_sha,expected_observer_sha,ci):
    """Independently revalidate the exact same-job actual observation, no rerun."""
    paths=b.Paths.from_arg(workspace);source_pins(expected_guard_sha,expected_launcher_sha,expected_observer_sha)
    g.need(b.ci_context()==ci,'same actual first-attempt CI identity')
    raw=g.read_regular(paths.workspace/OBSERVED,g.MIB);x=g.unique_json(raw)
    g.need(type(x) is dict and x.get('kind')==OBSERVED_KIND and type(x.get('returncode')) is int and x['returncode']==0 and type(x.get('elapsed_s')) in (int,float) and 0<x['elapsed_s']<180,'actual normal bounded observer record')
    v,vr=verify_probe_files(paths,expected_guard_sha,expected_launcher_sha,ci,x['elapsed_s'])
    expected=build_observation(v,vr,expected_guard_sha,expected_launcher_sha,expected_observer_sha,ci,x['elapsed_s'])
    g.need(raw==g.canon(expected)+b'\n','exact observation record bound to launcher stdout, terminal, marker and actual first-attempt CI')
    return expected

def main():
    p=argparse.ArgumentParser(description='Observe one actual authorized fixed sleep3 qualification')
    p.add_argument('--workspace',required=True);p.add_argument('--approval-sha256',required=True)
    p.add_argument('--guard-sha256',required=True);p.add_argument('--launcher-sha256',required=True);p.add_argument('--observer-sha256',required=True)
    a=p.parse_args();paths=b.Paths.from_arg(a.workspace)
    source_pins(a.guard_sha256,a.launcher_sha256,a.observer_sha256);ci=b.ci_context()
    g.need(not (paths.workspace/OBSERVED).exists() and not (paths.workspace/OBSERVED).is_symlink() and not paths.attempt.exists() and not paths.output.exists() and not paths.lock.exists(),'fresh one-observation inventory')
    raw=g.read_regular(paths.approval,g.MIB,a.approval_sha256)
    g.need(b.approval_schema(raw,a.approval_sha256,a.launcher_sha256)['ci']==ci,'exact external approval')
    # Fixed, pinned launcher only. No shell/arbitrary argv. The launcher has its
    # own native capture limit, 180s watchdog and cleanup reserve. If this outer
    # observation is interrupted, the CI runtime must end and no work follows.
    t=time.monotonic()
    child=subprocess.run([sys.executable,'-B','/bench-code/benign_probe.py','--workspace',str(paths.workspace),'--approval-sha256',a.approval_sha256],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
    elapsed=time.monotonic()-t
    g.need(child.returncode==0 and 0<elapsed<180 and 0<len(child.stdout)<=g.MIB and child.stderr==b'','launcher actual normal bounded return required')
    v,vr=verify_probe_files(paths,a.guard_sha256,a.launcher_sha256,ci,elapsed)
    g.need(child.stdout==vr and v['approval_sha256']==a.approval_sha256,'actual launcher stdout matches exact persisted verification')
    x=build_observation(v,vr,a.guard_sha256,a.launcher_sha256,a.observer_sha256,ci,elapsed)
    proof=g.canon(x)+b'\n';g.write_new(paths.workspace/OBSERVED,proof)
    g.need(g.read_regular(paths.workspace/OBSERVED,g.MIB)==proof and time.monotonic()-t<180,'observer completion before deadline')
    print(proof.decode(),end='',flush=True)

if __name__=='__main__':main()
