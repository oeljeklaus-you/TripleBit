"""Authenticate exact public provider metadata/compile-only archive, no native."""
import argparse,json,pathlib,hashlib,os
import pair_archive as pair
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(meta,plan,model):
    for key,pin in plan['provider_runs'].items():
        r=load(meta/(key+'-run.json'));j=load(meta/(key+'-jobs.json'));c=load(meta/(key+'-commit.json'))
        need(r['id']==pin['run'] and r['workflow_id']==pin['workflow'] and r['path']==pin['path'] and r['head_sha']==pin['head'] and r['head_branch']==pin['branch'] and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','exact first-attempt provider '+key)
        need(c['sha']==pin['head'] and c['tree']['sha']==pin['tree'] and [x['sha'] for x in c['parents']]==[pin['parent']],'exact provider source lineage '+key)
        want={x['name']:x for x in model[str(pin['run'])]}
        need(j['total_count']==len(j['jobs'])==len(want) and {x['name'] for x in j['jobs']}==set(want),'exact job inventory '+key)
        for x in j['jobs']:
            w=want[x['name']]
            need(x['id']==w['id'] and x['run_id']==pin['run'] and x['head_sha']==pin['head'] and x['status']=='completed' and x['conclusion']=='success','exact prior successful job '+key)
            need([[v['name'],v['status'],v['conclusion'],v['number']] for v in x['steps']]==w['steps'],'exact actual named step statuses '+key)
    a=load(meta/'build-artifacts.json');pin=plan['artifact'];need(a['total_count']==len(a['artifacts'])==1,'exact one compile archive')
    x=a['artifacts'][0];need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==plan['build_run'] and x['workflow_run']['head_sha']==plan['source']['head'] and x['workflow_run']['head_branch']==plan['provider_runs']['build']['branch'],'exact actual live artifact')
def envelope(plan,ci):
    return dict(kind='v1a-actual-provider-verification-v1',source=plan['source'],artifact=plan['artifact'],build_run=plan['build_run'],build_job=plan['build_job'],qualification=plan['qualification'],provider_runs=plan['provider_runs'],source_jobs_sha256=plan['actual_source_jobs_sha256'],files=plan['files'],ci=ci,cohort=plan['job_cohort'][ci['job']],native_executed=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    root=pathlib.Path(__file__).parent;plan=load(root/'v1a-plan.json')
    model_raw=(root/'source-jobs.json').read_bytes();need(sha(model_raw)==plan['actual_source_jobs_sha256'],'exact independently observed job model')
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    need(ci['job'] in plan['job_cohort'] and ci['run_attempt']=='1','fixed first attempt cohort')
    verify(pathlib.Path(a.metadata),plan,json.loads(model_raw));raw=pathlib.Path(a.zip).read_bytes();pair.validate(raw,plan)
    dest=pathlib.Path(a.workspace)/'v1a-input';need(not dest.exists() and not dest.is_symlink(),'fresh input only');dest.mkdir(mode=0o700);z=dest/'artifact.zip';z.write_bytes(raw);z.chmod(0o400)
    print(json.dumps(envelope(plan,ci),sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
