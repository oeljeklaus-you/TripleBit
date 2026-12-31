"""Pure actual same-arm renewed benign raw verification; no child launch."""
import sys,json,base64
import recovery_guard as g,prework_probe as p,observe_prework_probe as o,kernel_exit_observer as oracle
LAUNCHER='7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20'
OBSERVER='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
def verify(f,ci):
    ob=f['prework-probe-observed.json'];need=g.need;need(ob==f['prework-observer-normal-return.json'],'independent actual renewed benign normal return')
    x=g.unique_json(ob);need(x['ci']==ci and x['returncode']==0 and x['kernel_exit_stop_observed'] is True,'actual same-arm renewed benign normal0')
    pref='prework-probe-run1/';t,m,stdout,stderr,status,vr=[f[pref+n] for n in ('terminal.json','completion.json','native.stdout','native.stderr','gate-status.partial','probe-verification.json')]
    a=f['prework-probe-proof/approval.json'];b=f['prework-probe-proof/attempt-once.json'];d=g.unique_json(t)
    app=p.approval_schema(a,g.sha(a),LAUNCHER)
    need(app['ci']==ci and b==g.canon({'kind':'benign-prework-attempt-once-v1','approval_sha256':g.sha(a),'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':LAUNCHER})+b'\n','exact renewed actual same-job one attempt')
    v=p.validate_completion({**d,'final_event':'PASS'},t,m,stdout,stderr,status,app,x['elapsed_s'])
    v.update({'approval_sha256':g.sha(a),'prework_guard_sha256':p.PREWORK_SHA,'launcher_sha256':LAUNCHER,'attempt_sha256':g.sha(b),'ci':ci})
    need(vr==g.canon(v)+b'\n' and ob==g.canon(o.observation(v,vr,LAUNCHER,OBSERVER,ci,x['elapsed_s']))+b'\n' and oracle.verify(d,stdout,stderr,status),'exact renewed actual owned kernel proof and external observer')
    return x
if __name__=='__main__':
    q=json.load(sys.stdin);print(json.dumps(verify({n:base64.b64decode(b,validate=True) for n,b in q['files'].items()},q['ci']),sort_keys=True))
