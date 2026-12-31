"""B1 matched exact prior artifact acquisition, only externally reviewed first-ref runtime scope."""
if not __debug__:raise RuntimeError("assertions required")
import datetime,hashlib,json,os,re,stat,subprocess,time
from pathlib import Path
import artifact_input as artifact
REPO='oeljeklaus-you/TripleBit'
REPO_ID=1478038091
API='https://api.github.com/repos/'+REPO
CAP=16*1024*1024
META_CAP=2_000_000
GROUPS=('static-off','static-on','stock-off','stock-on')
STOCK_JOBS={'build (ubuntu-latest)':75,'build (macos-latest)':72,'sanitizer':5,'container':7}
RELEASE_SKIPS={'release-artifacts','publish-release'}
def need(x,m):
    if not x:raise ValueError(m)
def strict(raw):return artifact.strict(raw)
def pin(raw):return artifact.pin(raw)
def canon(x):return artifact.canon(x)
def integer(n):return type(n) is int and 0<n<1<<64
def epoch_ns(s):
    need(type(s) is str and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',s) is not None,'strict provider UTC second')
    d=datetime.datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    delta=d-datetime.datetime(1970,1,1,tzinfo=datetime.timezone.utc)
    n=(delta.days*86400+delta.seconds)*1_000_000_000
    need(integer(n),'positive uint64 UTC');return n
def project(raw):
    need(type(raw) is dict and set(raw)=={'run','jobs','artifacts','commit'},'exact complete provider response set')
    r,j,a,c=(raw[k] for k in ('run','jobs','artifacts','commit'))
    need(type(j['total_count']) is int and j['total_count']==len(j['jobs']) and type(a['total_count']) is int and a['total_count']==len(a['artifacts']),'complete provider inventory')
    return {'run':{k:r[k] for k in ('id','head_sha','head_branch','event','run_attempt','status','conclusion')},'jobs':[{**{k:v[k] for k in ('id','run_id','head_sha','name','status','conclusion')},'steps':[{k:s[k] for k in ('name','status','conclusion')} for s in v.get('steps',[])]} for v in sorted(j['jobs'],key=lambda x:x['id'])],'artifacts':[{**{k:v[k] for k in ('id','name','size_in_bytes','digest','created_at','expires_at','expired')},'workflow_run':{k:v['workflow_run'][k] for k in ('id','repository_id','head_repository_id','head_sha','head_branch')}} for v in sorted(a['artifacts'],key=lambda x:x['id'])],'commit':{'sha':c['sha'],'tree':c['tree']['sha'],'parents':[x['sha'] for x in c['parents']]}}
def fixed_ids(prior):
    return {'static-'+r:(prior['pairs'][r]['provider']['run'],prior['pairs'][r]['provider']['head']) for r in ('off','on')}|{'stock-'+r:(prior['ordinary_stock'][r]['run'],prior['compile_source']['head']) for r in ('off','on')}
def check_projection(projected,prior,now_ns,expected):
    need(type(projected) is dict and set(projected)==set(GROUPS) and type(expected) is dict and canon(projected)==canon(expected) and integer(now_ns),'exact separately frozen provider projection')
    ids=fixed_ids(prior);head=prior['compile_source']['head'];tree=prior['compile_source']['tree'];parent=prior['compile_source']['parent']
    for k in GROUPS:
        v=projected[k];r=v['run'];rid,_=ids[k]
        need(type(r['id']) is int and r['id']==rid and r['head_sha']==head and r['event']=='push' and type(r['run_attempt']) is int and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success' and v['commit']=={'sha':head,'tree':tree,'parents':[parent]},'exact successful original provider source and first attempt')
        jobs=v['jobs'];need(len({j['id'] for j in jobs})==len(jobs) and all(integer(j['id']) and j['run_id']==rid and j['head_sha']==head and j['status']=='completed' for j in jobs),'exact unique completed provider job identities')
        role=k.rsplit('-',1)[1];pr=prior['pairs'][role]['provider']
        need(r['head_branch']==pr['branch'],'exact fixed prior branch')
        if k.startswith('static'):
            need(len(jobs)==1 and jobs[0]['id']==pr['job'] and jobs[0]['name']=='static' and jobs[0]['conclusion']=='success' and len(jobs[0]['steps'])==7 and all(s['status']=='completed' and s['conclusion']=='success' for s in jobs[0]['steps']),'exact actual prior static job and steps')
            need(len(v['artifacts'])==1,'one exact prior compiler artifact')
            a=v['artifacts'][0];w=a['workflow_run']
            need(type(a['id']) is int and a['id']==pr['artifact'] and type(a['size_in_bytes']) is int and a['size_in_bytes']==pr['zip_bytes']<=CAP and a['digest']=='sha256:'+pr['zip_sha256'] and a['expired'] is False and a['expires_at']==pr['expires_at'] and canon(w)==canon({'id':rid,'repository_id':REPO_ID,'head_repository_id':REPO_ID,'head_sha':head,'head_branch':pr['branch']}),'exact prior artifact provider identity')
            need(epoch_ns(a['created_at'])<=now_ns<epoch_ns(a['expires_at']),'all prior static artifacts live at observed UTC')
        else:
            need(v['artifacts']==[] and len(jobs)==6 and {j['name'] for j in jobs}==set(STOCK_JOBS)|RELEASE_SKIPS,'exact ordinary four jobs and two release skips, no artifact')
            for j in jobs:
                if j['name'] in STOCK_JOBS:need(j['conclusion']=='success' and len(j['steps'])==STOCK_JOBS[j['name']] and all(s['status']=='completed' and s['conclusion'] in ('success','skipped') for s in j['steps']),'actual ordinary named stock step inventory')
                else:need(j['conclusion']=='skipped' and j['steps']==[],'zero-step release skip')
    return projected
def check_stock(proof,prior):
    # Actual two independent ordinary stock proofs cannot be generated here.
    need(type(proof) is dict and set(proof)=={'off','on'},'both exact ordinary stock proof projections')
    for role in ('off','on'):
        v=proof[role];need(type(v) is dict and set(v)=={'run','head','tree','raw_proof','inventory','release_skips','provider_projection_sha256'} and v['run']==prior['ordinary_stock'][role]['run'] and v['head']==prior['compile_source']['head'] and v['tree']==prior['compile_source']['tree'],'exact actual stock proof source')
        need(type(v['raw_proof']) is dict and set(v['raw_proof'])=={'bytes','sha256'} and integer(v['raw_proof']['bytes']) and re.fullmatch('[0-9a-f]{64}',v['raw_proof']['sha256']) and re.fullmatch('[0-9a-f]{64}',v['provider_projection_sha256']),'exact independent actual stock hash proof')
        need(canon(v['inventory'])==canon({'Linux':74,'Mac':64,'sanitizer':15,'sanitizer_witnesses':11,'container':10}) and type(v['release_skips']) is int and v['release_skips']==2,'exact original named ordinary stock scope')
    return proof
BRANCHES={0:'validation/mandatory-count-sink-b1-off-combination-20270101',1:'validation/mandatory-count-sink-b1-on-combination-20270101'}
def launch_authority():
    head=os.environ.get('GITHUB_SHA','');ref=os.environ.get('GITHUB_REF')
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='focused' and os.environ.get('GITHUB_REPOSITORY')==REPO and ref in {'refs/heads/'+v for v in BRANCHES.values()} and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40,'exact external-root-reviewed first created runtime event')
    event=strict(read_regular(Path(os.environ['GITHUB_EVENT_PATH']),META_CAP))
    want={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':ref}
    need(type(event) is dict and all(k in event for k in want) and canon({k:event[k] for k in want})==canon(want),'exact strict first created payload')
    return want
def read_regular(path,limit):
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=limit,'bounded ordinary transfer file')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need((a.st_dev,a.st_ino,a.st_size)==(st.st_dev,st.st_ino,st.st_size),'exact transfer file identity')
        with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(a.st_size+1)
        z=os.fstat(fd);need(len(raw)==a.st_size and (z.st_dev,z.st_ino,z.st_size,z.st_mtime_ns)==(a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns),'stable bounded transfer')
        return raw
    finally:os.close(fd)
def fetch(url,path,cap):
    launch_authority()
    need(type(url) is str and url.startswith(API+'/') and type(cap) is int and 0<cap<=CAP and not path.exists() and not path.is_symlink(),'exact same-repo bounded exclusive transfer')
    token=os.environ.get('GH_TOKEN','');need(type(token) is str and 0<len(token)<=4096 and all(32<ord(x)<127 for x in token),'exact scoped provider credential')
    # Existing donor HTTPS-only provider transfer; no trusted cross-host credential redirect.
    result=subprocess.run(['curl','--fail','--silent','--show-error','--location','--proto','=https','--proto-redir','=https','--header','Authorization: Bearer '+token,'--header','Accept: application/vnd.github+json','--header','X-GitHub-Api-Version: 2022-11-28','--max-time','120','--max-filesize',str(cap),url,'-o',str(path)],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    need(type(result.returncode) is int and result.returncode==0,'bounded one-attempt provider transfer')
    return read_regular(path,cap)
def authority_shape(authority):
    need(type(authority) is dict and set(authority)=={'kind','actual_stock','live_provider','root_external','native_authority'} and authority['kind']=='B1_PROTECTED_RUNTIME_FINAL_SOURCE_AUTHORITY' and type(authority['actual_stock']) is dict and type(authority['live_provider']) is dict and authority['root_external'] is None and authority['native_authority'] is False,'exact actual prior proofs; root first-ref approval external, no detached source authority')
def materialize(static_input,prior,b1,authority,source):
    launch_authority()
    # Prior actual stock and live projection are separately reviewed; the
    # externally approved exact first-ref event is required before any transfer.
    need(type(b1) is int and b1 in (0,1) and source['b1']==b1 and not static_input.exists() and not static_input.is_symlink(),'fixed fresh selected pair input root')
    expected=authority['live_provider'];stocks=check_stock(authority['actual_stock'],prior)
    authority_shape(authority);need(source['event']==launch_authority() and authority['root_external'] is None,'exact external first-ref source identity, no self-issued authorization')
    static_input.mkdir(mode=0o700);meta=static_input/'metadata';meta.mkdir(mode=0o700)
    try:
        raw={};ids=fixed_ids(prior)
        for group,(rid,head) in ids.items():
            raw[group]={}
            for name,suffix in (('run',f'/actions/runs/{rid}'),('jobs',f'/actions/runs/{rid}/jobs?per_page=100'),('artifacts',f'/actions/runs/{rid}/artifacts?per_page=100'),('commit',f'/git/commits/{head}')):
                path=meta/(group+'-'+name+'.json');raw[group][name]=strict(fetch(API+suffix,path,META_CAP))
        projection={k:project(v) for k,v in raw.items()};before=time.time_ns();check_projection(projection,prior,before,expected)
        for role,q in stocks.items():need(artifact.sha(canon(projection['stock-'+role]))==q['provider_projection_sha256'],'actual stock projection bound to independent proof')
        role='on' if b1 else 'off';p=prior['pairs'][role]['provider'];z=static_input/'prior.zip'
        data=fetch(API+f"/actions/artifacts/{p['artifact']}/zip",z,p['zip_bytes'])
        binding,_=artifact.receive(data,prior,b1);after=time.time_ns();check_projection(projection,prior,after,expected)
        need(before<=after and pin(data)==binding['zip'],'exact selected static ZIP and ordered custody')
        z.chmod(0o400);need(stat.S_IMODE(z.lstat().st_mode)==0o400 and pin(read_regular(z,CAP))==binding['zip'],'exact immutable selected ZIP custody')
        for q in meta.iterdir():need(stat.S_ISREG(q.lstat().st_mode) and not q.is_symlink(),'owned ordinary metadata');q.unlink()
        meta.rmdir()
        need({q.name for q in static_input.iterdir()}=={'prior.zip'},'exact single selected immutable ZIP')
        return {'source':{'head':source['head'],'tree':source['tree'],'b1':b1,'provider':source['provider']},'provider_projection':projection,'stock':stocks,'observed_before_ns':before,'observed_after_ns':after,'selected_zip':binding['zip'],'selected_artifact':p['artifact'],'same_repo_only':True,'metadata_cleaned':True,'native':False}
    except BaseException:
        # Cleanup only the fresh owned directory; no native starts on any failure.
        for q in meta.iterdir() if meta.is_dir() and not meta.is_symlink() else ():
            if stat.S_ISREG(q.lstat().st_mode) and not q.is_symlink():q.unlink()
        if meta.is_dir() and not meta.is_symlink():meta.rmdir()
        z=static_input/'prior.zip'
        if z.exists() and stat.S_ISREG(z.lstat().st_mode) and not z.is_symlink():z.unlink()
        if static_input.is_dir() and not static_input.is_symlink() and not any(static_input.iterdir()):static_input.rmdir()
        raise
def finalize_before_native(r,prior,b1,authority,source):
    launch_authority()
    now=time.time_ns()
    out={**r,'observed_pre_native_ns':now}
    return verify_receipt(out,prior,b1,authority,source)
def verify_receipt(r,prior,b1,authority,source):
    need(type(r) is dict and set(r)=={'source','provider_projection','stock','observed_before_ns','observed_after_ns','observed_pre_native_ns','selected_zip','selected_artifact','same_repo_only','metadata_cleaned','native'},'closed acquisition receipt')
    need(canon(r['source'])==canon({'head':source['head'],'tree':source['tree'],'b1':b1,'provider':source['provider']}) and r['same_repo_only'] is r['metadata_cleaned'] is True and r['native'] is False,'exact actual acquisition source and cleanup')
    need(integer(r['observed_before_ns']) and integer(r['observed_after_ns']) and integer(r['observed_pre_native_ns']) and r['observed_before_ns']<=r['observed_after_ns']<=r['observed_pre_native_ns'],'bounded ordered acquisition and pre-native UTC')
    expected=authority['live_provider'];check_projection(r['provider_projection'],prior,r['observed_before_ns'],expected);check_projection(r['provider_projection'],prior,r['observed_after_ns'],expected);check_projection(r['provider_projection'],prior,r['observed_pre_native_ns'],expected)
    need(canon(r['stock'])==canon(check_stock(authority['actual_stock'],prior)),'exact both actual stock proof projections')
    for role,q in r['stock'].items():need(artifact.sha(canon(r['provider_projection']['stock-'+role]))==q['provider_projection_sha256'],'exact independent stock projection hash')
    p=prior['pairs']['on' if b1 else 'off']['provider'];need(type(r['selected_artifact']) is int and r['selected_artifact']==p['artifact'] and type(r['selected_zip']) is dict and set(r['selected_zip'])=={'bytes','sha256'} and type(r['selected_zip']['bytes']) is int and canon(r['selected_zip'])==canon({'bytes':p['zip_bytes'],'sha256':p['zip_sha256']}),'exact original typed selected artifact identity')
    return r
if __name__=='__main__':raise SystemExit(78)
