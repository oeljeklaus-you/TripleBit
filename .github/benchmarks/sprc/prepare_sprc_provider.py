"""Strict actual provider record validation and exact input materialization. Never execute product."""
import argparse,hashlib,json,pathlib,stat,zipfile,io
def need(x,msg):
    if not x: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    d=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace)
    plan=load(pathlib.Path(__file__).parent/'sprc-plan.json')
    q=plan['qualified'];s=plan['source']
    for key,workflow,path,head,branch,run,jobs in (
        ('ordinary',435844491,'.github/workflows/ci.yml',q,'validation/sprc-posting-rank-20261230',plan['ordinary']['run_id'],plan['ordinary']['jobs']),
        ('dedicated',473850047,'.github/workflows/posting-rank-correctness.yml',q,'validation/sprc-posting-rank-20261230',plan['dedicated']['run_id'],plan['dedicated']['jobs']),
        ('full_on',473888447,'.github/workflows/sprc-full-on.yml',plan['full_on']['head'],'validation/sprc-full-on-20261230',plan['full_on']['run_id'],plan['full_on']['jobs']),
        ('build',473922583,'.github/workflows/sprc-long-read-pair-compile.yml',s['head'],'validation/sprc-long-read-pair-compile-20261230',plan['build_run'],{'compiler-only':{'id':plan['build_job'],'conclusion':'success'}})):
        r=load(d/(key+'-run.json'));j=load(d/(key+'-jobs.json'))
        need(r['id']==run and r['workflow_id']==workflow and r['path']==path and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','actual exact successful first attempt '+key)
        need(j['total_count']==len(jobs) and len(j['jobs'])==len(jobs) and {v['name'] for v in j['jobs']}==set(jobs),'exact job inventory '+key)
        for v in j['jobs']:
            want=jobs[v['name']]
            need(v['id']==want['id'] and v['run_id']==run and v['head_sha']==head and v['status']=='completed' and v['conclusion']==want['conclusion'],'exact actual job conclusion '+key)
            if key=='build':
                need(all(x['status']=='completed' and x['conclusion']=='success' for x in v['steps']),'actual compile-only all steps success')
                need([x['name'] for x in v['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact source branch before compilation','Compile exact paired Release binaries without execution','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact build-only workflow step names')
    for file,head,tree,parent in [('build-commit.json',s['head'],s['tree'],s['parent']),
        ('qualified-commit.json',q,'6f732a374a9b1acc283ce7a3891de1b357940c04','0e58d233a9469933db5e0aff179f9ef7f19d9efb'),
        ('full-on-commit.json',plan['full_on']['head'],'3a60a590547b27704a4088dfc99a1739fa3615d7',q)]:
        c=load(d/file);need(c['sha']==head and c['tree']['sha']==tree and [p['sha'] for p in c['parents']]==[parent],'actual exact reviewed source lineage')
    art=load(d/'build-artifacts.json');need(art['total_count']==1 and len(art['artifacts'])==1,'exact one provider build artifact')
    x=art['artifacts'][0];pin=plan['artifact']
    need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==plan['build_run'] and x['workflow_run']['head_sha']==s['head'] and x['workflow_run']['head_branch']=='validation/sprc-long-read-pair-compile-20261230','exact live authenticated artifact')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==pin['size'] and sha(raw)==pin['sha256'],'actual approved archive digest/size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(plan['files']) and set(z.namelist())==set(plan['files']),'exact approved archive inventory')
        for i in z.infolist():
            f=plan['files'][i.filename]
            need(not i.is_dir() and stat.S_ISREG(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==f['size'],'exact bounded regular member')
            data=z.read(i);need(len(data)==f['size'] and sha(data)==f['sha256'],'exact actual approved member')
    out=w/'sprc-input';need(not out.exists() and not out.is_symlink(),'fresh pair input');out.mkdir(mode=0o700)
    (out/'artifact.zip').write_bytes(raw);(out/'artifact.zip').chmod(0o400)
    print(json.dumps({'kind':'sprc-actual-provider-verification-v1','source':s,'artifact':pin,'build_run':plan['build_run'],'build_job':plan['build_job'],'ordinary':plan['ordinary'],'dedicated':plan['dedicated'],'full_on':plan['full_on'],'files':plan['files'],'native_executed':False},sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
