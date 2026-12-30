"""Verify actual historical CI and exact same-graph artifact association."""
import json,pathlib,sys
def need(x,msg):
    if not x:raise ValueError(msg)
def load(p):
    with open(p,'rb') as f:b=f.read(8*1024**2+1)
    need(len(b)<=8*1024**2,'bounded metadata');return json.loads(b)
def joblist(d,want,run,head):
    need(d['total_count']==len(want) and len(d['jobs'])==len(want),'exact job count')
    by={x['name']:x for x in d['jobs']};need(set(by)==set(want),'exact names')
    for k,x in want.items():
        j=by[k];need(j['id']==x['id'] and j['conclusion']==x['conclusion'] and j['status']=='completed' and j['run_id']==run and j['run_attempt']==1 and j['head_sha']==head,'exact CI job '+k)
if __name__=='__main__':
    p=load(sys.argv[1]);d=pathlib.Path(sys.argv[2]);need(p['kind']=='samegraph-actual-ordinary-ci-green-v1','exact samegraph pin')
    for n,run,jobs in (('ordinary',p['run_id'],p['jobs']),('dedicated',p['dedicated_run_id'],p['dedicated_jobs'])):
        r=load(d/(n+'-run.json'));need(r['id']==run and r['head_sha']==p['head'] and r['head_branch']==p['branch'] and r['event']==p['event'] and r['status']=='completed' and r['run_attempt']==p['attempt'] and r['conclusion']==p['conclusion'],'exact terminal CI run '+n)
        joblist(load(d/(n+'-jobs.json')),jobs,run,p['head'])
    a=load(d/'dedicated-artifacts.json');need(a['total_count']==1 and len(a['artifacts'])==1,'exact artifact count')
    x=a['artifacts'][0];q=p['artifact'];need(x['id']==q['id'] and x['name']==q['name'] and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==p['dedicated_run_id'] and x['workflow_run']['head_sha']==p['head'] and x['workflow_run']['head_branch']==p['branch'],'exact artifact source association')
    print('Samegraph prior ordinary, dedicated CI and source artifact associations verified')
