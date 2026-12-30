"""Read-only exact prior CI/API metadata check. No product execution."""
import json, pathlib, sys
def need(x, message):
    if not x: raise ValueError(message)
def load(p):
    with open(p, 'rb') as f:
        data=f.read(8*1024**2+1)
    need(len(data)<=8*1024**2,'bounded provider metadata')
    return json.loads(data)
def exact_projection(actual, expected):
    if isinstance(expected,dict):
        return isinstance(actual,dict) and all(key in actual and exact_projection(actual[key],value) for key,value in expected.items())
    if isinstance(expected,list):
        return actual==expected
    return actual==expected
def check_list(actual,expected,key):
    need(actual.get('total_count')==len(expected),'exact provider list count '+key)
    rows=actual.get(key)
    need(isinstance(rows,list) and len(rows)==len(expected),'complete provider list '+key)
    table={q['id']:q for q in rows}
    need(len(table)==len(rows) and set(table)=={q['id'] for q in expected},'exact provider IDs '+key)
    for p in expected:
        need(exact_projection(table[p['id']],p),'exact provider row '+str(p['id']))
if __name__=='__main__':
    p=load(sys.argv[1]);d=pathlib.Path(sys.argv[2])
    need(p['kind']=='p1-actual-public-ci-and-artifact-proof-v1','exact P1 provider scope')
    for name in ('ordinary','dedicated'):
        run=p[name]['run']
        need(exact_projection(load(d/(name+'-run.json')),run),'exact completed CI run '+name)
        check_list(load(d/(name+'-jobs.json')),p[name]['jobs'],'jobs')
        if name=='dedicated':
            check_list(load(d/'dedicated-artifacts.json'),p[name]['artifacts'],'artifacts')
    print('P1 prior exact ordinary and dedicated CI / source artifact associations verified')
