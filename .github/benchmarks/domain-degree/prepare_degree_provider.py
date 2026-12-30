"""Strict actual provider record validation and exact input materialization. Never execute product."""
import argparse,hashlib,json,pathlib,stat,zipfile,io
def need(x,msg):
    if not x: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    d=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace)
    plan=load(pathlib.Path(__file__).parent/'degree-plan.json')
    q=plan['qualified'];s=plan['source']
    for key,workflow,path,head,branch,run,jobs in (
        ('ordinary',435844491,'.github/workflows/ci.yml',q,'validation/domain-degree-linux-first-20261230',plan['ordinary']['run_id'],plan['ordinary']['jobs']),
        ('dedicated',473823989,'.github/workflows/domain-degree-qualification.yml',q,'validation/domain-degree-linux-first-20261230',plan['dedicated']['run_id'],plan['dedicated']['jobs']),
        ('build',473852695,'.github/workflows/domain-degree-long-build.yml',s['head'],'validation/domain-degree-long-build-20261230',plan['build_run'],{'pair':{'id':plan['build_job'],'conclusion':'success'}})):
        r=load(d/(key+'-run.json'));j=load(d/(key+'-jobs.json'))
        need(r['id']==run and r['workflow_id']==workflow and r['path']==path and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','actual exact successful first attempt '+key)
        need(j['total_count']==len(jobs) and len(j['jobs'])==len(jobs) and {v['name'] for v in j['jobs']}==set(jobs),'exact job inventory '+key)
        for v in j['jobs']:
            want=jobs[v['name']]
            need(v['id']==want['id'] and v['run_id']==run and v['head_sha']==head and v['status']=='completed' and v['conclusion']==want['conclusion'],'exact actual job conclusion '+key)
            if key=='build':
                need(all(x['status']=='completed' and x['conclusion']=='success' for x in v['steps']),'actual compile-only all steps success')
                need([x['name'] for x in v['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Admit exact source branch before compilation','Compile OFF release without counters','Compile feature-only ON, verify exact object and link pair','Upload build-only binary pair and proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact build-only workflow step names')
    for file,head,tree,parent in [('build-commit.json',s['head'],s['tree'],'a99f9a7ca9a0936939989107537d2da537bdec54'),('build-parent-commit.json','a99f9a7ca9a0936939989107537d2da537bdec54','bca339ee06c3c52a1c0908f6cf80ef0239e34a9b',q),('qualified-commit.json',q,'b63ad59bb38fb4b88b7738085856f474f149a2b7','0e58d233a9469933db5e0aff179f9ef7f19d9efb')]:
        c=load(d/file);need(c['sha']==head and c['tree']['sha']==tree and [p['sha'] for p in c['parents']]==[parent],'actual exact reviewed source lineage')
    art=load(d/'build-artifacts.json');need(art['total_count']==1 and len(art['artifacts'])==1,'exact one provider build artifact')
    x=art['artifacts'][0];pin=plan['artifact']
    need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==plan['build_run'] and x['workflow_run']['head_sha']==s['head'] and x['workflow_run']['head_branch']=='validation/domain-degree-long-build-20261230','exact live authenticated artifact')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==pin['size'] and sha(raw)==pin['sha256'],'actual approved archive digest/size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(plan['files']) and set(z.namelist())==set(plan['files']),'exact approved archive inventory')
        for i in z.infolist():
            f=plan['files'][i.filename]
            need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==f['size'],'exact bounded regular member')
            data=z.read(i);need(len(data)==f['size'] and sha(data)==f['sha256'],'exact actual approved member')
    out=w/'degree-input';need(not out.exists() and not out.is_symlink(),'fresh pair input');out.mkdir(mode=0o700)
    (out/'artifact.zip').write_bytes(raw);(out/'artifact.zip').chmod(0o400)
    print(json.dumps({'kind':'domain-degree-actual-provider-verification-v1','source':s,'artifact':pin,'build_run':plan['build_run'],'build_job':plan['build_job'],'ordinary':plan['ordinary'],'dedicated':plan['dedicated'],'files':plan['files'],'native_executed':False},sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
