"""Exact read-only previous B1 CI and artifact proof (no product execution)."""
import json, pathlib, sys
def need(x,message):
    if not x:raise ValueError(message)
def load(p):
    with open(p,'rb') as f:data=f.read(8*1024**2+1)
    need(len(data)<=8*1024**2,'bounded metadata');return json.loads(data)
def eq(a,e):
    if isinstance(e,list):return isinstance(a,list) and len(a)==len(e) and all(eq(x,y) for x,y in zip(a,e))
    if isinstance(e,dict):return isinstance(a,dict) and all(k in a and eq(a[k],v) for k,v in e.items())
    return a==e
def check(a,e,k):
    need(a.get('total_count')==e['total_count'] and len(a[k])==len(e[k]),'exact list count')
    table={x['id']:x for x in a[k]}
    need(len(table)==len(a[k]) and set(table)=={x['id'] for x in e[k]},'exact IDs')
    for x in e[k]:need(eq(table[x['id']],x),'exact provider row '+str(x['id']))
if __name__=='__main__':
    p=load(sys.argv[1]);d=pathlib.Path(sys.argv[2]);need(p['kind']=='b1-actual-provider-proof-v1','exact B1 proof')
    for n in ('ordinary','dedicated'):
        need(eq(load(d/(n+'-run.json')),p[n]['run']),'exact run '+n)
        check(load(d/(n+'-jobs.json')),p[n]['jobs'],'jobs')
    check(load(d/'dedicated-artifacts.json'),p['dedicated']['artifacts'],'artifacts')
    need(eq(load(d/'canceled-run.json'),p['zero_step_cancel']['run']),'prior zero-step canceled run')
    q=[x for x in load(d/'canceled-jobs.json')['jobs'] if x['id']==p['zero_step_cancel']['job']['id']]
    need(len(q)==1 and eq(q[0],p['zero_step_cancel']['job']),'exact prior zero-step canceled job')
    print('B1 prior exact ordinary/dedicated CI, canceled Mac attempt and artifact associations verified')
