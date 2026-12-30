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
    diag='a1fd864f6b4b26f3551144854a48fc677251acc4'
    scoped='416d4a043c0ca254ffb400871b8421ca374f7102'
    mac='b63b08069bac9bb453ee2ed1c321414c2745208e'
    mac_review='5d2230c07a6c48548cf45c22cc9c7bf7acf5a9e12ecbb812c64e7a6a59eebd6f'
    need(len(mac_review)==64 and all(c in '0123456789abcdef' for c in mac_review) and plan['mac_review_sha256']==mac_review,'actual reviewed full Mac pair required')
    original_jobs={'focused (b1, off)':{'id':163079063805,'conclusion':'success'},'focused (b1, on)':{'id':163079064146,'conclusion':'success'},'focused (default, off)':{'id':163079064101,'conclusion':'success'},'focused (default, on)':{'id':163079064160,'conclusion':'success'},'focused (frozen, off)':{'id':163079064116,'conclusion':'success'},'focused (frozen, on)':{'id':163079064058,'conclusion':'success'},'focused (max, off)':{'id':163079064086,'conclusion':'success'},'focused (max, on)':{'id':163079064176,'conclusion':'success'},'focused (p1, off)':{'id':163079064096,'conclusion':'success'},'focused (p1, on)':{'id':163079064212,'conclusion':'success'},'maximum (macos-latest, off)':{'id':163079063767,'conclusion':'cancelled'},'maximum (macos-latest, on)':{'id':163079063957,'conclusion':'cancelled'},'maximum (ubuntu-latest, off)':{'id':163079063828,'conclusion':'success'},'maximum (ubuntu-latest, on)':{'id':163079063864,'conclusion':'success'},'maximum-sanitizer (off)':{'id':163079063729,'conclusion':'failure'},'maximum-sanitizer (on)':{'id':163079063423,'conclusion':'failure'}}
    scoped_jobs={'maximum-sanitizer-scoped (off)':{'id':163109115562,'conclusion':'success'},'maximum-sanitizer-scoped (on)':{'id':163109115148,'conclusion':'success'}}
    mac_jobs={'maximum-mac (off)':{'id':163111118713,'conclusion':'success'},'maximum-mac (on)':{'id':163111119114,'conclusion':'success'}}
    need(plan['dedicated']['jobs']==original_jobs and plan['scoped']['jobs']==scoped_jobs and plan['mac']['jobs']==mac_jobs,'exact preserved original and replacement job inventories')
    for key,workflow,path,head,branch,run,conclusion,jobs in (
        ('ordinary',435844491,'.github/workflows/ci.yml',q,'validation/domain-degree-b1-default-on-integration-20261230',52690043753,'success',plan['ordinary']['jobs']),
        ('dedicated',473954289,'.github/workflows/domain-degree-b1-diagnostics.yml',diag,'validation/domain-degree-b1-diagnostics-fixture-fix-20261230',52694541003,'failure',original_jobs),
        ('scoped',474030701,'.github/workflows/domain-degree-b1-sanitizer-scoped.yml',scoped,'validation/domain-degree-b1-sanitizer-scoped-20261230',52703743574,'success',scoped_jobs),
        ('mac',474034934,'.github/workflows/domain-degree-b1-mac-pair-compensate.yml',mac,'validation/domain-degree-b1-mac-pair-compensate-20261230',52704365700,'success',mac_jobs),
        ('build',473954733,'.github/workflows/domain-degree-b1-build.yml',s['head'],'validation/domain-degree-b1-timing-build-buffered-20261230',plan['build_run'],'success',{'pair (default)':{'id':163127527888,'conclusion':'success'},'pair (max)':{'id':163127528534,'conclusion':'success'}})):
        r=load(d/(key+'-run.json'));j=load(d/(key+'-jobs.json'))
        need(r['id']==run and r['workflow_id']==workflow and r['path']==path and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']==conclusion,'actual exact first attempt outcome '+key)
        need(j['total_count']==len(jobs) and len(j['jobs'])==len(jobs) and {v['name'] for v in j['jobs']}==set(jobs),'exact job inventory '+key)
        for v in j['jobs']:
            want=jobs[v['name']]
            need(v['id']==want['id'] and v['run_id']==run and v['head_sha']==head and v['status']=='completed' and v['conclusion']==want['conclusion'],'exact actual job conclusion '+key)
            if key=='dedicated' and want['conclusion']=='cancelled':
                need(v.get('steps') in (None,[]),'actual original Mac cancellation before any steps')
            if key=='build':
                need(all(x['status']=='completed' and x['conclusion']=='success' for x in v['steps']),'actual compile-only all steps success')
                need([x['name'] for x in v['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact matched no-hook degree pair build only','Upload exact compile-only pair and proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact build-only workflow step names')
    for file,head,tree,parent in [('build-commit.json',s['head'],s['tree'],q),('qualified-commit.json',q,'e5db37c5fc22500265b313e8e14e9ae5934a705d','c488ccf8c06819e51d739878225f368909c0ad56'),('diagnostic-commit.json',diag,'4252d1df88204d7ca7947b2baf713e23e2042c2d',q),('scoped-commit.json',scoped,'fa3d77832c3668a76468d69346219fd48ab13d22',diag),('mac-commit.json',mac,'63063bb29aed0780d619a06ce6b355ca3d427457',diag)]:
        c=load(d/file);need(c['sha']==head and c['tree']['sha']==tree and [p['sha'] for p in c['parents']]==[parent],'actual exact reviewed source lineage')
    art=load(d/'build-artifacts.json');need(art['total_count']==2 and len(art['artifacts'])==2 and {v['id'] for v in art['artifacts']}=={18224011417,18223421775},'exact one provider build artifact')
    pin=plan['artifact'];x=next(v for v in art['artifacts'] if v['id']==pin['id'])
    need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==plan['build_run'] and x['workflow_run']['head_sha']==s['head'] and x['workflow_run']['head_branch']=='validation/domain-degree-b1-timing-build-buffered-20261230','exact live authenticated artifact')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==pin['size'] and sha(raw)==pin['sha256'],'actual approved archive digest/size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(plan['files']) and set(z.namelist())==set(plan['files']),'exact approved archive inventory')
        for i in z.infolist():
            f=plan['files'][i.filename]
            need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==f['size'],'exact bounded regular member')
            data=z.read(i);need(len(data)==f['size'] and sha(data)==f['sha256'],'exact actual approved member')
    out=w/'degree-input';need(not out.exists() and not out.is_symlink(),'fresh pair input');out.mkdir(mode=0o700)
    (out/'artifact.zip').write_bytes(raw);(out/'artifact.zip').chmod(0o400)
    print(json.dumps({'kind':'domain-degree-actual-provider-verification-v2','source':s,'artifact':pin,'build_run':plan['build_run'],'build_job':plan['build_job'],'ordinary':plan['ordinary'],'dedicated':plan['dedicated'],'scoped':plan['scoped'],'mac':plan['mac'],'mac_review_sha256':plan['mac_review_sha256'],'files':plan['files'],'native_executed':False},sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
