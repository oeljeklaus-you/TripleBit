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
    c=load(d/'corefix-commit.json');need(c['sha']==p['head']=='56d857a00d673b7aa3d4e8cd7f0aaa4a89d561fb' and c['tree']['sha']==p['tree']=='3a80f96e1a6064f2f223bc318471ef66af1eab33' and [x['sha'] for x in c['parents']]==['3a9fa2fe910a89fbf304b1b8f59d4dc1662e2c98'],'source exact corefix tree/parent')
    prior=load(d/'prior-gate-run.json');need(prior['id']==52668475350 and prior['head_sha']=='e3df342fd05d9b62aa4b213b7cf013f4051844d7' and prior['head_branch']=='validation/samegraph-prework-benign-qualify-sortfix-20261230' and prior['event']=='push' and prior['run_attempt']==1 and prior['status']=='completed' and prior['conclusion']=='success','actual separate harmless SG gate qualification')
    joblist(load(d/'prior-gate-jobs.json'),{'benign-qualify-only':{'id':162993665462,'conclusion':'success'}},52668475350,prior['head_sha'])
    arts=load(d/'prior-gate-artifacts.json');need(arts['total_count']==1 and len(arts['artifacts'])==1,'exact prior harmless gate artifact inventory');q=arts['artifacts'][0];need(q['id']==18206681837 and q['size_in_bytes']==8004 and q['digest']=='sha256:fe541946acfcedba7a626922527bff5fe429612f0f5a60f0a22b114c7580ded3' and q['workflow_run']['id']==52668475350 and q['workflow_run']['head_sha']==prior['head_sha'],'exact independently verified earlier harmless gate evidence metadata; not reused as product admission')
    previous=load(d/'actual-grid-run.json');need(previous['id']==52672619387 and previous['head_sha']=='ba659065eed4c1c5b26922cdf3c0d55c4f18deb5' and previous['head_branch']=='validation/linux-ci-samegraph-prework-corefix-recordfix-20261230' and previous['event']=='push' and previous['run_attempt']==1 and previous['status']=='completed' and previous['conclusion']=='success','actual prior six-arm grid result source')
    joblist(load(d/'actual-grid-jobs.json'),{'samegraph-n4-n8':{'id':163007280617,'conclusion':'success'}},52672619387,previous['head_sha'])
    rr=load(d/'actual-grid-artifacts.json');need(rr['total_count']==1 and len(rr['artifacts'])==1,'exact prior observed native result archive inventory');q=rr['artifacts'][0];need(q['id']==18209200229 and q['size_in_bytes']==81654 and q['digest']=='sha256:a806af364d8f3daa82be6b8edd90aab688d943a72b6ba7ba781779b528ae43c2' and q['workflow_run']['id']==52672619387 and q['workflow_run']['head_sha']==previous['head_sha'],'exact independently verified prior accepted-ID anchor artifact; no prior timing reuse')
    print('Exact product ordinary/build/source, harmless SG and historical accepted-ID anchor provider metadata verified')
