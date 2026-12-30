"""Exact authenticated MJS buffered provider admission (no product execution)."""
import argparse,hashlib,json,pathlib,stat,zipfile,io
import mjs_kernel_qualification as kernel
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
STOCK='c488ccf8c06819e51d739878225f368909c0ad56'
FULL='6d6639b60ac0a7a8d0825f6d1622fa172e96ac1d'
FOCUSED='4229a9dbe50b6f412202ae3fb09dd03602952897'
BUILD='fd49060f3dba04485dddffe5f81bc81153f1b9b5'
ARTIFACT_SHA='34a80ba72eb8e39c4285bbd8ae4dfef3f3e94258d9d599b67a7d8f561940d60e'
ARTIFACT_ID='18222233683'
STOCK_JOBS={'build (macos-latest)':{'id':163058015363,'conclusion':'success'},'build (ubuntu-latest)':{'id':163058015251,'conclusion':'success'},'container':{'id':163058015537,'conclusion':'success'},'publish-release':{'id':163068167388,'conclusion':'skipped'},'release-artifacts':{'id':163058014973,'conclusion':'success'},'sanitizer':{'id':163058015505,'conclusion':'success'}}
FULL_JOBS={'full (macos-latest, off, default)':{'id':163078949767,'conclusion':'success'},'full (macos-latest, off, max)':{'id':163078949441,'conclusion':'success'},'full (macos-latest, on, default)':{'id':163078949597,'conclusion':'success'},'full (macos-latest, on, max)':{'id':163078949510,'conclusion':'success'},'full (ubuntu-latest, off, default)':{'id':163078949789,'conclusion':'success'},'full (ubuntu-latest, off, max)':{'id':163078949549,'conclusion':'success'},'full (ubuntu-latest, on, default)':{'id':163078949636,'conclusion':'success'},'full (ubuntu-latest, on, max)':{'id':163078949742,'conclusion':'success'},'sanitizer (off)':{'id':163078949610,'conclusion':'success'},'sanitizer (on)':{'id':163078949043,'conclusion':'success'}}
FOCUSED_JOBS={'focused (off, off)':{'id':163072242981,'conclusion':'success'},'focused (on, off)':{'id':163072243396,'conclusion':'success'},'focused (on, on)':{'id':163072243371,'conclusion':'success'}}
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);p.add_argument('--kernel-zip',required=True);a=p.parse_args()
    d=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace);plan=load(pathlib.Path(__file__).parent/'mjs-plan.json')
    pin=plan['artifact'];need(len(ARTIFACT_SHA)==64 and all(c in '0123456789abcdef' for c in ARTIFACT_SHA) and pin['sha256']==ARTIFACT_SHA and str(pin['id'])==ARTIFACT_ID,'actual buffered pair proof required')
    need(plan['stock']['jobs']==STOCK_JOBS and plan['full']['jobs']==FULL_JOBS and plan['focused']['jobs']==FOCUSED_JOBS,'exact predeclared actual correctness gate inventories')
    for key,workflow,path,head,branch,run,expected in (
        ('stock',435844491,'.github/workflows/ci.yml',STOCK,'main',52688103636,STOCK_JOBS),
        ('full',473971788,'.github/workflows/mjs-nohook-full.yml',FULL,'validation/mjs-nohook-full-20261230',52694506907,FULL_JOBS),
        ('focused',473959676,'.github/workflows/mjs-focused.yml',FOCUSED,'validation/mjs-focused-20261230',52692466995,FOCUSED_JOBS),
        ('build',473983153,'.github/workflows/mjs-timing-build.yml',BUILD,'validation/mjs-timing-build-expanded-20261230',52708309725,{'pair (default)':{'id':163124045124,'conclusion':'success'}})):
        r=load(d/(key+'-run.json'));j=load(d/(key+'-jobs.json'))
        need(r['id']==run and r['workflow_id']==workflow and r['path']==path and r['head_sha']==head and r['head_branch']==branch and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','actual exact successful first attempt '+key)
        need(j['total_count']==len(expected) and len(j['jobs'])==len(expected) and {v['name'] for v in j['jobs']}==set(expected),'exact job inventory '+key)
        for v in j['jobs']:
            want=expected[v['name']]
            need(v['id']==want['id'] and v['run_id']==run and v['head_sha']==head and v['status']=='completed' and v['conclusion']==want['conclusion'],'exact actual job conclusion '+key)
            if key=='build':
                need(all(x['status']=='completed' and x['conclusion']=='success' for x in v['steps']),'actual compile-only all steps success')
                need([x['name'] for x in v['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact matched no-hook MJS pair build only','Upload exact compile-only pair and proof','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact build-only workflow step names')
    for file,head,tree,parent in (
        ('stock-commit.json',STOCK,'109d22dd74be764bb604a05f738b98ec49ecacb1','0e58d233a9469933db5e0aff179f9ef7f19d9efb'),
        ('full-commit.json',FULL,'9666ad972ef3363c3baddf6f3d818dec92438f0a',STOCK),
        ('focused-commit.json',FOCUSED,'937b3753a934d8c6c670189eddc8f9583d0e33e8',STOCK),
        ('build-commit.json',BUILD,'7a0dd038774399730c3a4a7d942f13a8ac5cf3bb',FULL)):
        c=load(d/file);need(c['sha']==head and c['tree']['sha']==tree and [v['sha'] for v in c['parents']]==[parent],'actual exact reviewed source lineage')
    ar=load(d/'build-artifacts.json');need(ar['total_count']==1 and len(ar['artifacts'])==1,'exact single build artifact')
    x=ar['artifacts'][0]
    need(x['id']==pin['id'] and x['name']==pin['name'] and x['size_in_bytes']==pin['size'] and x['digest']=='sha256:'+pin['sha256'] and x['expired'] is False and x['workflow_run']['id']==52708309725 and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']=='validation/mjs-timing-build-expanded-20261230','exact live authenticated buffered artifact')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==pin['size'] and sha(raw)==pin['sha256'],'actual approved archive digest/size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(plan['files']) and set(z.namelist())==set(plan['files']),'exact approved archive inventory')
        for i in z.infolist():
            f=plan['files'][i.filename]
            need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==f['size'],'exact bounded regular member')
            data=z.read(i);need(len(data)==f['size'] and sha(data)==f['sha256'],'exact actual approved member')
    need(kernel.verify_kernel_metadata(*(load(d/('kernel-'+k+'.json')) for k in ('run','jobs','commit','artifacts'))) is True and kernel.verify_kernel_qualification(a.kernel_zip) is True,'actual prior harmless direct kernel stop')
    kres=kernel.kernel_pins();kr=pathlib.Path(a.kernel_zip).read_bytes()
    need(len(kr)==kres['zip_size'] and sha(kr)==kres['zip_sha256'],'exact raw prior harmless qualification')
    dest=w/'kernel-qualification.zip';need(not dest.exists() and not dest.is_symlink(),'fresh exact kernel qualification')
    with dest.open('xb') as f:f.write(kr)
    dest.chmod(0o400)
    out=w/'mjs-input';need(not out.exists() and not out.is_symlink(),'fresh pair input');out.mkdir(mode=0o700)
    (out/'artifact.zip').write_bytes(raw);(out/'artifact.zip').chmod(0o400)
    print(json.dumps({'kind':'mjs-actual-provider-verification-v1','source':plan['source'],'artifact':pin,'build_run':plan['build_run'],'build_job':plan['build_job'],'stock':plan['stock'],'full':plan['full'],'focused':plan['focused'],'files':plan['files'],'kernel_qualification_sha256':kres['zip_sha256'],'native_executed':False},sort_keys=True,separators=(',',':')))
if __name__=='__main__':main()
