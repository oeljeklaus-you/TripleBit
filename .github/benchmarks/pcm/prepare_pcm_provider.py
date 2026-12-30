"""Exact authenticated PCM buffered provider admission (no product execution)."""
import argparse,hashlib,json,pathlib,stat,zipfile,io
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
STOCK='c488ccf8c06819e51d739878225f368909c0ad56'
FULL='dffd209a207a88c3ac46991c2eba13f689411f5f'
FOCUSED='cd4e3e0d8f754561494cef87fcfcd7c931474442'
BUILD='ad7c107eabc9834f5f0677012367e32cf34642c2'
ARTIFACT_SHA='702ab760c2a1770e72f791761b232bdb1a9b211c29113d5f05ba6d1de9e46857'
ARTIFACT_ID='18221560989'
STOCK_JOBS={'build (macos-latest)':{'id':163058015363,'conclusion':'success'},'build (ubuntu-latest)':{'id':163058015251,'conclusion':'success'},'container':{'id':163058015537,'conclusion':'success'},'publish-release':{'id':163068167388,'conclusion':'skipped'},'release-artifacts':{'id':163058014973,'conclusion':'success'},'sanitizer':{'id':163058015505,'conclusion':'success'}}
FULL_JOBS={'full (macos-latest, off, default)': {'id': 163101932341, 'conclusion': 'success'}, 'full (macos-latest, off, max)': {'id': 163101932077, 'conclusion': 'success'}, 'full (macos-latest, on, default)': {'id': 163101932239, 'conclusion': 'success'}, 'full (macos-latest, on, max)': {'id': 163101932103, 'conclusion': 'success'}, 'full (ubuntu-latest, off, default)': {'id': 163101932319, 'conclusion': 'success'}, 'full (ubuntu-latest, off, max)': {'id': 163101932137, 'conclusion': 'success'}, 'full (ubuntu-latest, on, default)': {'id': 163101932240, 'conclusion': 'success'}, 'full (ubuntu-latest, on, max)': {'id': 163101932322, 'conclusion': 'success'}, 'sanitizer (off)': {'id': 163101931778, 'conclusion': 'success'}, 'sanitizer (on)': {'id': 163101932166, 'conclusion': 'success'}}
FOCUSED_JOBS={'focused (off, default)': {'id': 163095574837, 'conclusion': 'success'}, 'focused (off, max)': {'id': 163095575143, 'conclusion': 'success'}, 'focused (on, default)': {'id': 163095574939, 'conclusion': 'success'}, 'focused (on, max)': {'id': 163095574696, 'conclusion': 'success'}, 'sanitizer (off)': {'id': 163095574850, 'conclusion': 'success'}, 'sanitizer (on)': {'id': 163095574525, 'conclusion': 'success'}}
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args()
    d=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace);plan=load(pathlib.Path(__file__).parent/'pcm-plan.json')
    pin=plan['artifact'];need(len(ARTIFACT_SHA)==64 and all(c in '0123456789abcdef' for c in ARTIFACT_SHA) and pin['sha256']==ARTIFACT_SHA and str(pin['id'])==ARTIFACT_ID,'actual buffered pair proof required')
    need(plan['stock']['jobs']==STOCK_JOBS and plan['full']['jobs']==FULL_JOBS and plan['focused']['jobs']==FOCUSED_JOBS,'exact predeclared actual correctness gate inventories')
    for key,workflow,path,head,branch,run,expected in (
        ('stock',435844491,'.github/workflows/ci.yml',STOCK,'main',52688103636,STOCK_JOBS),
        ('full',474016053,'.github/workflows/pcm-nohook-full.yml',FULL,'validation/pcm-nohook-full-20261230',52701553141,FULL_JOBS),
        ('focused',474004610,'.github/workflows/pcm-focused.yml',FOCUSED,'validation/pcm-focused-20261230',52699618310,FOCUSED_JOBS),
        ('build',474025467,'.github/workflows/pcm-timing-build.yml',BUILD,'validation/pcm-timing-build-20261230',52702958275,{'pair (default)':{'id':163106534837,'conclusion':'success'}})):
        r=load(d/(key+'-run.json'));j=load(d/(key+'-jobs.json'))
        need(r['id']==run and r['workflow_id']==workflow and r['path']==path and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','actual exact successful first attempt '+key)
        need(j['total_count']==len(expected) and len(j['jobs'])==len(expected) and {v['name'] for v in j['jobs']}==set(expected),'exact job inventory '+key)
        for v in j['jobs']:
            want=expected[v['name']]
            need(v['id']==want['id'] and v['run_id']==run and v['head_sha']==head and v['status']=='completed' and v['conclusion']==want['conclusion'],'exact actual job conclusion '+key)
            if key=='build':
                need(all(x['status']=='completed' and x['conclusion']=='success' for x in v['steps']),'actual compile-only all steps success')
                need([x['name'] for x in v['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact matched no-hook PCM pair build only','Upload exact compile-only pair and proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact build-only workflow step names')
    for file,head,tree,parent in (
        ('stock-commit.json',STOCK,'109d22dd74be764bb604a05f738b98ec49ecacb1','0e58d233a9469933db5e0aff179f9ef7f19d9efb'),
        ('full-commit.json',FULL,'7e64049ad7f1dd33cbdfbb9def54c9b35ea250c0',STOCK),
        ('focused-commit.json',FOCUSED,'05b7ddf910dfbb32d8dfa433243f4fc89ac8b890',STOCK),
        ('build-commit.json',BUILD,'d4acace283a21cdbab805edcd3898dd0d8071ab6',FULL)):
        c=load(d/file);need(c['sha']==head and c['tree']['sha']==tree and [v['sha'] for v in c['parents']]==[parent],'actual exact reviewed source lineage')
    ar=load(d/'build-artifacts.json');need(ar['total_count']==1 and len(ar['artifacts'])==1,'exact single build artifact')
    x=ar['artifacts'][0]
    need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==52702958275 and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']=='validation/pcm-timing-build-20261230','exact live authenticated buffered artifact')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==pin['size'] and sha(raw)==pin['sha256'],'actual approved archive digest/size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(plan['files']) and set(z.namelist())==set(plan['files']),'exact approved archive inventory')
        for i in z.infolist():
            f=plan['files'][i.filename]
            need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==f['size'],'exact bounded regular member')
            data=z.read(i);need(len(data)==f['size'] and sha(data)==f['sha256'],'exact actual approved member')
    out=w/'pcm-input';need(not out.exists() and not out.is_symlink(),'fresh pair input');out.mkdir(mode=0o700)
    (out/'artifact.zip').write_bytes(raw);(out/'artifact.zip').chmod(0o400)
    print(json.dumps({'kind':'pcm-actual-provider-verification-v1','source':plan['source'],'artifact':pin,'build_run':plan['build_run'],'build_job':plan['build_job'],'stock':plan['stock'],'full':plan['full'],'focused':plan['focused'],'files':plan['files'],'native_executed':False},sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
