"""Actual same-job observation of the fixed bounded-input qualification.
Cannot establish PASS from disk alone: main requires actual normal launcher
zero, complete exact stdout and independently checked files/proof.
"""
from __future__ import annotations
import argparse,pathlib,subprocess,sys,time
import recovery_guard as g
import benign_input_probe as b
import benign_probe as common
import echo_protocol as echo

OBSERVED_KIND='benign-input-gate-observed-v1'

def verify_files(paths,pins,ci,elapsed):
    g.need(paths.proof.is_dir() and not paths.proof.is_symlink() and paths.proof.resolve(strict=True)==paths.proof and paths.output.is_dir() and not paths.output.is_symlink() and paths.output.resolve(strict=True)==paths.output,'exact input probe directories')
    g.need({p.name for p in paths.proof.iterdir()}=={'approval.json','attempt-once.json'} and {p.name for p in paths.output.iterdir()}=={'input','terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial','probe-verification.json'},'exact positive input probe inventory')
    raw=g.read_regular(paths.approval,g.MIB);digest=g.sha(raw);x=b.approval_schema(raw,digest,pins)
    g.need(x['ci']==ci and b.output_probe(paths,pins,ci,x['output_probe_sha256'])==x['output_probe_sha256'],'actual same-job output probe retained')
    attempt=g.read_regular(paths.attempt,4096)
    g.need(attempt==g.canon({'kind':'benign-input-gate-attempt-once-v1','approval_sha256':digest,'sources':pins})+b'\n','exact consumed-once record')
    terminal=g.read_regular(paths.output/'terminal.json',g.MIB);marker=g.read_regular(paths.output/'completion.json',4096);disk=g.unique_json(terminal)
    # This reconstruction is only structural. The independent observation
    # envelope from actual main is what distinguishes real execution.
    v=b.validate_completion({**disk,'final_event':'PASS'},terminal,marker,x,elapsed)
    b.verify_disk_input(paths,echo.EchoCell(),disk)
    v.update({'approval_sha256':digest,'attempt_sha256':g.sha(attempt),'sources':pins,'ci':ci,'output_probe_sha256':x['output_probe_sha256']})
    vr=g.read_regular(paths.output/'probe-verification.json',g.MIB)
    g.need(vr==g.canon(v)+b'\n','exact input verification file readback')
    return v,vr
def build_observation(v,vr,pins,ci,elapsed):
    g.need(type(elapsed) in (int,float) and 0<elapsed<180 and v['final_event']=='INPUT_GATE_PASS' and v['sources']==pins and v['ci']==ci,'bounded actual distinct input observation')
    return {'kind':OBSERVED_KIND,'returncode':0,'stdout_sha256':g.sha(vr),'stderr_sha256':g.sha(b''),'verification_sha256':g.sha(vr),'approval_sha256':v['approval_sha256'],'terminal_sha256':v['terminal_sha256'],'completion_candidate_sha256':v['completion_candidate_sha256'],'attempt_sha256':v['attempt_sha256'],'input_sha256':v['input_sha256'],'output_probe_sha256':v['output_probe_sha256'],'sources':pins,'ci':ci,'elapsed_s':elapsed}

def verify_observed_input_probe(workspace,pins,ci):
    """Revalidate actual same-job observed proof only. Never initiates a run."""
    paths=b.Paths.from_arg(workspace);b.check_sources(pins)
    g.need(pathlib.Path(__file__).resolve(strict=True)==pathlib.Path('/bench-code/observe_input_probe.py') and common.ci_context()==ci,'exact same first-attempt CI and source identity')
    raw=g.read_regular(paths.observed,g.MIB);v=g.unique_json(raw)
    g.need(type(v) is dict and v.get('kind')==OBSERVED_KIND and type(v.get('returncode')) is int and v['returncode']==0 and type(v.get('elapsed_s')) in (int,float) and 0<v['elapsed_s']<180,'actual bounded observation envelope')
    verification,vr=verify_files(paths,pins,ci,v['elapsed_s'])
    expected=build_observation(verification,vr,pins,ci,v['elapsed_s'])
    g.need(raw==g.canon(expected)+b'\n','exact observed actual normal launcher and file hashes')
    return expected

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--workspace',required=True);p.add_argument('--approval-sha256',required=True);p.add_argument('--source-pins-json',required=True)
    args=p.parse_args();paths=b.Paths.from_arg(args.workspace);pins=b.check_sources(g.unique_json(args.source_pins_json));ci=common.ci_context()
    g.need(pathlib.Path(__file__).resolve(strict=True)==pathlib.Path('/bench-code/observe_input_probe.py') and not any(x.exists() or x.is_symlink() for x in (paths.observed,paths.attempt,paths.output,paths.lock)),'fresh actual observation')
    raw=g.read_regular(paths.approval,g.MIB,args.approval_sha256);x=b.approval_schema(raw,args.approval_sha256,pins)
    g.need(x['ci']==ci and b.output_probe(paths,pins,ci,x['output_probe_sha256'])==x['output_probe_sha256'],'same externally approved job and actual output gate')
    t=time.monotonic()
    child=subprocess.run([sys.executable,'-B','/bench-code/benign_input_probe.py','--workspace',str(paths.workspace),'--approval-sha256',args.approval_sha256,'--source-pins-json',args.source_pins_json],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180,check=False)
    elapsed=time.monotonic()-t
    g.need(child.returncode==0 and 0<elapsed<180 and 0<len(child.stdout)<=g.MIB and child.stderr==b'','actual bounded normal input controller return')
    v,vr=verify_files(paths,pins,ci,elapsed)
    g.need(child.stdout==vr and v['approval_sha256']==args.approval_sha256,'actual stdout matches exact persisted verification')
    obs=build_observation(v,vr,pins,ci,elapsed);raw=g.canon(obs)+b'\n';g.write_new(paths.observed,raw)
    g.need(g.read_regular(paths.observed,g.MIB)==raw and time.monotonic()-t<180,'actual proof readback before deadline')
    print(raw.decode(),end='',flush=True)
if __name__=='__main__':main()
