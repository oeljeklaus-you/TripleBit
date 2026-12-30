"""One fixed sequential same-runner ABBA for an externally approved A0 cell.
No timing report on partial/HOLD. Raw synthetic proof captured, not printed.
"""
from __future__ import annotations
import argparse,math,os,pathlib,stat,subprocess,sys,time
import recovery_guard as g
import a0_admission as c
import a0_input as a
import pipe_proof as pp
NEED=g.need

def verify_arm(spec,ret,out,elapsed):
    NEED(type(ret) is dict and ret.get('final_event')=='PASS' and type(elapsed) in (float,int) and 0<elapsed<g.DEADLINE,'actual bounded result')
    NEED(out.resolve(strict=True)==out and out.is_dir() and not out.is_symlink() and {p.name for p in out.iterdir()}=={'input','terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial'},'exact arm file inventory')
    raw=g.read_regular(out/'terminal.json',g.MIB);marker=g.read_regular(out/'completion.json',4096);d=g.unique_json(raw)
    NEED(raw==g.canon({**ret,'final_event':'PASS_PENDING_COMPLETION_MARKER'})+b'\n' and marker==g.canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':g.sha(raw),'completion_candidate':True})+b'\n','exact returned/disk terminal and marker')
    NEED(d['kind']=='new-guard-recovery-candidate-v1' and d['original_guard_recovered'] is False and d['scope']==spec.scope and d['typed_native_failure'] is None and g.exit_race_terminal(d) is True,'common v3 complete actual positive terminal and exact cleanup')
    NEED(len(d['quiet_cpu_samples'])==5 and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=25 for v in d['quiet_cpu_samples']) and 0<d['elapsed_s']<g.DEADLINE and 0<d['peak_aggregate_rss']<=g.RSS_MAX and d['workspace_free_min']>=g.WORK_MIN and d['tmp_free_min']>=g.TMP_MIN and 0<=d['scratch_peak']<=g.SCRATCH_MAX,'exact actual unchanged resource evidence')
    NEED(spec.verify_provenance() is True,'independently unchanged exact artifact/CI/probe provenance')
    rd=d['positive_preexec'];ed=d['positive_exec'];ident=rd['identity'];st=spec.binary.stat()
    NEED(ident==ed['identity'] and type(ident['pid']) is int and ident['sid']==ident['pgid']==ident['pid']>0 and ident['start']>0 and (ident['dev'],ident['ino'])==(st.st_dev,st.st_ino) and ed['actual_exe']==[st.st_dev,st.st_ino],'actual exact native identity')
    NEED(rd['limits']==ed['limits']==[g.AS_SOFT,g.AS_HARD] and rd['pidfd_positive'] is True and ed['pidfd_positive'] is True and ed['exec_status_eof'] is True and g.shape(rd['ready_frame_sha256']),'positive exact PIDFD/limits/exec')
    pre=rd['observed_fds'];post=ed['observed_fds']
    NEED(pre==rd['expected_fds'] and post==ed['expected_fds'] and len(pre)==6 and set(post)=={'0','1','2'} and post=={k:pre[k] for k in post},'positive exact descriptors')
    extras={k:v for k,v in pre.items() if k not in post};pinned=[v for v in extras.values() if v[:2]==[st.st_dev,st.st_ino]]
    NEED(len(pinned)==1 and pinned[0][2:]==[stat.S_IFREG,os.O_CLOEXEC] and all(v[3]==os.O_CLOEXEC for v in extras.values()) and all(v[3]==0 for v in post.values()),'exact executable file and CLOEXEC descriptors')
    stdout=g.read_regular(out/'native.stdout',g.MIB,d['stdout_sha256'])
    c.common.empty_regular(out/'native.stderr');c.common.empty_regular(out/'gate-status.partial')
    NEED(d['gate_status_sha256']==g.sha(b''),'no exec error output')
    cell=a.build_cell(spec.cell_name)
    with a.InputPin(out/'input',cell) as pin:
        NEED(pin.verify()==d['input_cleanup_pin'],'actual exact immutable input after cleanup')
    NEED(pp.validate_transport_terminal(d,cell,stdout,b''),'independent complete input proof and exact raw receipt')
    result=spec.verify_receipts(stdout,b'',d['result']['protocol'])
    NEED(result==d['result'] and result['verified'] is True,'independent exact source-specific oracle')
    # Full schedule wall and all samples from actual monotonic controller.
    NEED(math.fsum(z['elapsed_s'] for z in result['protocol']['samples'])<=d['input_transport']['schedule_wall_s']<=d['elapsed_s'],'sequential actual sample intervals fit actual wall')
    return d,result,g.sha(raw),g.sha(marker)

def sample_stats(xs):
    NEED(xs and all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in xs),'positive actual samples')
    y=sorted(xs);n=len(y)
    def p(q):return y[max(0,math.ceil(q*n)-1)]
    return {'n':n,'sum_s':math.fsum(xs),'p50_s':p(.50),'p95_s':p(.95),'max_s':y[-1]}
def metrics(cell,result,wall,rss):
    p=result['protocol'];samples=p['samples']
    NEED(p['cell']==cell and type(wall) in (int,float) and 0<wall<175 and type(rss) is int and 0<rss<=g.RSS_MAX,'same complete actual cell metrics')
    out={'cell':cell,'schedule_first_write_to_end_s':wall,'peak_aggregate_rss_bytes':rss}
    def times(*ph):return [v['elapsed_s'] for v in samples if v['phase'] in ph]
    if cell=='hot-only':
        hot=times('learn','trigger','after');cold=times('learn');trigger=times('trigger');post=times('after')
        NEED(len(hot)==256 and len(cold)==128 and len(trigger)==1 and len(post)==127,'exact full hot sample count')
        out.update({'hot_roundtrips':sample_stats(hot),'learning128':sample_stats(cold),'trigger_s':trigger[0],'post127':sample_stats(post),'serial_hot_roundtrips_per_sum_s':256/math.fsum(hot)})
    else:
        phase='balanced-control' if cell=='balanced-only' else 'broad-control'
        v=times(phase);NEED(len(v)==(32 if cell=='balanced-only' else 16),'exact control samples')
        out['control_roundtrips']=sample_stats(v)
    return out
def equivalent(cell,arms):
    NEED(len(arms)==4 and [x['mode'] for x in arms]==c.SEQUENCE and all(x['cell']==cell for x in arms),'complete fixed same-work ABBA')
    epochs=[x['result']['protocol']['epoch'] for x in arms]
    NEED(len(set(epochs))==4,'fresh distinct actual worker epochs')
    frames=a.build_cell(cell).frames
    def work(x):return [(v['seq'],v['revision'],v['phase'],v['rows'],v['request_sha256']) for v in x['result']['protocol']['receipts']]
    NEED(len(work(arms[0]))==len(frames) and all(work(x)==work(arms[0]) for x in arms),'exact matched requests/revisions/result cardinality; raw order may differ')
    return True
def summary(cell,arms):
    NEED(equivalent(cell,arms),'complete exact same-work arms')
    m=[metrics(cell,x['result'],x['schedule_wall_s'],x['peak_aggregate_rss']) for x in arms]
    pairs=[]
    for i,j in ((0,1),(3,2)):
        off,on=m[i],m[j]
        q={'off_arm':i,'on_arm':j,'schedule_wall_ratio_on_over_off':on['schedule_first_write_to_end_s']/off['schedule_first_write_to_end_s'],'rss_ratio_on_over_off':on['peak_aggregate_rss_bytes']/off['peak_aggregate_rss_bytes']}
        stat_key='hot_roundtrips' if cell=='hot-only' else 'control_roundtrips'
        for k in ('sum_s','p50_s','p95_s','max_s'):q[stat_key+'_'+k+'_ratio_on_over_off']=on[stat_key][k]/off[stat_key][k]
        if cell=='hot-only':q['hot_serial_roundtrips_ratio_on_over_off']=on['serial_hot_roundtrips_per_sum_s']/off['serial_hot_roundtrips_per_sum_s'];q['trigger_ratio_on_over_off']=on['trigger_s']/off['trigger_s']
        pairs.append(q)
    return {'kind':'a0-ci-abba-result-v1','final_event':'ABBA_PASS','cell':cell,'scope':'synthetic one-cell fresh serial ABBA; observed round-trip transport + guard overhead, not engine-only or concurrent throughput','arms':[{'index':x['index'],'mode':x['mode'],'terminal_sha256':x['terminal_sha256'],'epoch':x['result']['protocol']['epoch'],'metrics':y} for x,y in zip(arms,m)],'pairs':pairs,'interpretation':'two matched synthetic repetitions only; the hot-only cell includes learning and trigger; adverse cells are separate, raw result order not asserted; no general speed claim'}
def execute(workspace,cell,plan_sha,observed_sha):
    work,proof=c.paths(workspace,cell)
    approval=c.expected_approval(workspace,cell,plan_sha,observed_sha)
    NEED(not proof.exists() and not proof.is_symlink() and all(not (work/f'a0-{cell}-arm-{i}').exists() and not (work/f'a0-{cell}-arm-{i}').is_symlink() for i in range(4)) and not (work/f'a0-{cell}-exclusive.lock').exists() and not (work/f'a0-{cell}-exclusive.lock').is_symlink(),'fresh one-cell no-retry batch')
    raw=g.canon(approval)+b'\n';approval_sha=g.sha(raw)
    proof.mkdir(mode=0o700);g.write_new(proof/'approval.json',raw);NEED(g.read_regular(proof/'approval.json',g.MIB,approval_sha)==raw,'exact approved batch readback')
    g.write_new(proof/'batch-attempt.json',g.canon({'kind':'a0-ci-batch-attempt-v1','cell':cell,'approval_sha256':approval_sha,'plan_sha256':plan_sha,'input_probe_observed_sha256':observed_sha,'ci':approval['ci']})+b'\n')
    arms=[];start=time.monotonic();end=start+4*g.DEADLINE
    for i,mode in enumerate(c.SEQUENCE):
        spec=c.Adapter(workspace,cell,i,plan_sha,approval_sha,observed_sha)
        NEED(spec.verify_provenance() and g.logical_size((work,))<=g.SCRATCH_MAX,'whole batch capacity and exact source')
        t=time.monotonic();remaining=end-t;NEED(remaining>0,'full ABBA deadline')
        cmd=[sys.executable,'-B','/bench-code/a0_arm_runner.py','--workspace',workspace,'--cell',cell,'--index',str(i),'--plan-sha256',plan_sha,'--approval-sha256',approval_sha,'--input-probe-observed-sha256',observed_sha]
        child=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=min(g.DEADLINE,remaining),check=False)
        elapsed=time.monotonic()-t
        NEED(child.returncode==0 and not child.stderr and 0<len(child.stdout)<=g.MIB and 0<elapsed<g.DEADLINE and time.monotonic()<end,'actual normal bounded isolated arm controller exit')
        ret=g.unique_json(child.stdout);NEED(child.stdout==g.canon(ret)+b'\n','actual exact canonical controller output')
        d,res,terminal,marker=verify_arm(spec,ret,work/f'a0-{cell}-arm-{i}',elapsed)
        q={'kind':'a0-ci-arm-observed-v1','cell':cell,'index':i,'mode':mode,'approval_sha256':approval_sha,'input_probe_observed_sha256':observed_sha,'actual_normal_return':True,'ci':approval['ci'],'terminal_sha256':terminal,'completion_candidate_sha256':marker,'returned_stdout_sha256':g.sha(child.stdout),'result':res,'schedule_wall_s':d['input_transport']['schedule_wall_s'],'peak_aggregate_rss':d['peak_aggregate_rss'],'controller_elapsed_s':elapsed,'exit_readiness_revision':d['exit_readiness_revision'],'exit_race':d['exit_race'],'native_resource_evidence':{k:d[k] for k in ('quiet_cpu_samples','scratch_peak','workspace_free_min','tmp_free_min')}}
        e=g.canon(q)+b'\n';g.write_new(proof/f'arm-{i}-observed.json',e);NEED(g.read_regular(proof/f'arm-{i}-observed.json',g.MIB)==e and g.logical_size((work,))<=g.SCRATCH_MAX,'whole batch scratch and exact actual observation readback')
        arms.append(q)
    result=summary(cell,arms);result.update({'plan_sha256':plan_sha,'approval_sha256':approval_sha,'input_probe_observed_sha256':observed_sha,'ci':approval['ci']})
    raw=g.canon(result)+b'\n';g.write_new(proof/'result.json',raw);NEED(g.read_regular(proof/'result.json',g.MIB)==raw and time.monotonic()<end,'actual complete bounded ABBA result')
    # Only metric summary + hashes printed, no input or output payload/credentials.
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--cell',choices=sorted(a.SCHEDULE_PINS),required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--input-probe-observed-sha256',required=True);x=p.parse_args()
    execute(x.workspace,x.cell,x.plan_sha256,x.input_probe_observed_sha256)
if __name__=='__main__':main()
