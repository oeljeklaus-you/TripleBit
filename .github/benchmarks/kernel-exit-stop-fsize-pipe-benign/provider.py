"""Exact new build-only provider and immutable qualification source admission.
Host preparation only; no program execution and no arbitrary artifact input."""
import os,pathlib,stat,zipfile,io,json,hashlib,re,subprocess,sys
import static_build_receipt as static
import live_expiry as expiry
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BASE_CI_SHA='8a5e2cf9550dc39caa5bdaa1e2d15cd6ce17590b037d3d8c17399ccefba824f4'
REPO='oeljeklaus-you/TripleBit'
BRANCH='refs/heads/validation/kernel-exit-stop-fsize-pipe-benign-20270101-v3'
FOLDER='.github/benchmarks/kernel-exit-stop-fsize-pipe-benign'
WORKFLOW='.github/workflows/kernel-exit-stop-fsize-pipe-benign.yml'
BUILD_HEAD='a542ec20d9968ebef06354495f5f291b7937e592'
BUILD_TREE='a9f561a94e7eeb94cb300a2d5b84e71b60aad6ae'
BUILD_BRANCH='validation/kernel-exit-stop-fsize-pipe-benign-build-only-20270101-v2'
RUN=53157342516;JOB=164609825478;WORKFLOW_ID=476822303;ART=18409275503
ZIP_SHA='862f5a635cd1d567ea09e22d6122f5a0c7d020e8b0c9b37d6d06a12ca23494ca'
ZIP_SIZE=4277
MEMBERS={'benign_prework':{'sha256':'4b680ffc8265c67688c77d52307ad4301a71141630920f8623561bbbdabd3357','bytes':16392},'build-proof.json':{'sha256':'83238361c4d9adda6387ecec4631e9e1c123f8fbceb8e99f0b39ae83b461d4a9','bytes':1075},'SHA256SUMS':{'sha256':'74a18cf59934c8aae372ae7ff3a016fa037d1fc16a06838e98ec34cceba49ba3','bytes':164}}
STEPS=[(1,'Set up job'),(2,'Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262'),(3,'Build fixed harmless source (never execute helper)'),(4,'Independent static raw closure and ELF gate'),(5,'Upload exact new benign build-only artifact'),(10,'Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262'),(11,'Complete job')]
BUILD_CI={'run_id':str(RUN),'run_attempt':'1','head_sha':BUILD_HEAD,'job':'benign-build-only'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    return static.strict(raw)
def digest(s,n=64):return type(s) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',s) is not None
def read(path,cap):return static.read(path,cap)
def write_new(path,data,mode=0o400):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode)
    need(read(path,1048576)==data,'exact fsync readback')
def source_pins(code,expected,readonly):
    need(digest(expected) and code.resolve(strict=True)==code and code.is_dir() and not code.is_symlink(),'exact code root')
    if readonly:need(os.statvfs(code).f_flag&os.ST_RDONLY,'prior read-only code mount')
    raw=read(code/'SOURCE-PINS.json',1048576);need(sha(raw)==expected,'external reviewed source inventory digest')
    pins=strict(raw);need(raw==canon(pins)+b'\n' and type(pins) is dict and pins,'exact canonical source inventory')
    need(set(p.name for p in code.iterdir())==set(pins)|{'SOURCE-PINS.json'},'closed source path inventory')
    for n,v in pins.items():
        need(type(n) is str and re.fullmatch('[A-Za-z0-9_.-]+',n) and type(v) is dict and set(v)=={'bytes','sha256'} and type(v['bytes']) is int and 0<v['bytes']<=1048576 and digest(v['sha256']),'exact pinned source row')
        b=read(code/n,1048576);need(len(b)==v['bytes'] and sha(b)==v['sha256'],'exact source bytes '+n)
    return pins
def env_ci():
    vals={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and vals['run_attempt']=='1' and vals['job']=='kernel-exit-stop-fsize-pipe-benign' and type(vals['run_id']) is str and re.fullmatch('[1-9][0-9]{0,19}',vals['run_id']) and digest(vals['head_sha'],40) and vals['head_sha']!='0'*40,'actual exact separate harmless CI')
    return vals
def event_projection(raw,head):
    v=strict(raw);need(type(v) is dict and v.get('created') is True and v.get('deleted') is False and v.get('forced') is False and v.get('before')=='0'*40 and v.get('after')==head and v.get('ref')==BRANCH and type(v.get('repository')) is dict and v['repository'].get('full_name')==REPO,'strict typed first-created event')
    return {'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':BRANCH,'repository':REPO}
def source_scope(expected):
    code=pathlib.Path(__file__).resolve(strict=True).parent;repo=code.parents[2]
    pins=source_pins(code,expected,False);ci=env_ci()
    def git(*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=10)
    need(git('rev-parse','HEAD')==(ci['head_sha']+'\n').encode() and git('rev-list','--parents','-n','1','HEAD')==(ci['head_sha']+' '+BASE+'\n').encode() and git('rev-parse',BASE+'^{tree}')==(BASE_TREE+'\n').encode() and git('status','--porcelain','--untracked-files=all')==b'' and git('diff','--check','HEAD^','HEAD')==b'','exact current sole parent, clean status and reviewed parent tree')
    allowed=sorted(['M\t.github/workflows/ci.yml','A\t'+WORKFLOW,*['A\t'+FOLDER+'/'+n for n in sorted(set(pins)|{'SOURCE-PINS.json'})]])
    need(sorted(git('diff','--name-status','--no-renames','HEAD^','HEAD').decode('ascii').splitlines())==allowed,'exact full harmless source diff closure')
    base=git('show',BASE+':.github/workflows/ci.yml');current=read(repo/'.github/workflows/ci.yml',65536)
    old=b'on:\n  push:\n  pull_request:\n';new=b'on:\n  push:\n    branches-ignore:\n      - '+BRANCH.removeprefix('refs/heads/').encode()+b'\n  pull_request:\n'
    need(len(base)==43905 and sha(base)==BASE_CI_SHA and base.count(old)==1 and current==base.replace(old,new,1) and current.replace(new,old,1)==base,'exact branch-only CI exclusion')
    tree=git('rev-parse','HEAD^{tree}').decode().strip();need(digest(tree,40),'actual source tree')
    return {'ci':ci,'source_pins_sha256':expected,'tree':tree,'parent':BASE,'parent_tree':BASE_TREE,'event':event_projection(read(pathlib.Path(os.environ['GITHUB_EVENT_PATH']),1048576),ci['head_sha'])}
def provider_projection(run,jobs,arts,commit):
    need(type(run) is dict and type(run.get('id')) is int and run['id']==RUN and type(run.get('workflow_id')) is int and run['workflow_id']==WORKFLOW_ID and run.get('head_sha')==BUILD_HEAD and run.get('head_branch')==BUILD_BRANCH and run.get('event')=='push' and type(run.get('run_attempt')) is int and run['run_attempt']==1 and run.get('status')=='completed' and run.get('conclusion')=='success' and run.get('name')=='Fixed stronger FSIZE pipe harmless compiler only' and run.get('repository',{}).get('full_name')==REPO,'exact actual compile-only provider run')
    need(type(jobs.get('total_count')) is int and jobs['total_count']==1 and type(jobs.get('jobs')) is list and len(jobs['jobs'])==1,'sole compiler-only job')
    j=jobs['jobs'][0];need(type(j) is dict and type(j.get('id')) is int and j['id']==JOB and type(j.get('run_id')) is int and j['run_id']==RUN and type(j.get('run_attempt')) is int and j['run_attempt']==1 and j.get('head_sha')==BUILD_HEAD and j.get('name')=='benign-build-only' and j.get('status')=='completed' and j.get('conclusion')=='success','exact build-only job')
    steps=j.get('steps');need(type(steps) is list and [(s.get('number'),s.get('name')) for s in steps]==STEPS and all(type(s['number']) is int and s.get('status')=='completed' and s.get('conclusion')=='success' for s in steps),'exact all seven successful build-only steps')
    need(type(arts.get('total_count')) is int and arts['total_count']==1 and type(arts.get('artifacts')) is list and len(arts['artifacts'])==1,'exact sole artifact')
    a=arts['artifacts'][0];need(type(a) is dict and type(a.get('id')) is int and a['id']==ART and a.get('name')=='fsize-pipe-benign-build-only-'+BUILD_HEAD and type(a.get('size_in_bytes')) is int and a['size_in_bytes']==ZIP_SIZE and a.get('digest')=='sha256:'+ZIP_SHA and a.get('expired') is False and a.get('created_at')==expiry.CREATED_UTC and a.get('expires_at')==expiry.EXPIRES_UTC and type(a.get('workflow_run')) is dict and all(type(a['workflow_run'].get(k)) is int for k in ('id','repository_id','head_repository_id')) and a['workflow_run']=={'id':RUN,'repository_id':1478038091,'head_repository_id':1478038091,'head_branch':BUILD_BRANCH,'head_sha':BUILD_HEAD},'exact new live artifact pins')
    need(commit.get('sha')==BUILD_HEAD and commit.get('tree',{}).get('sha')==BUILD_TREE and [p.get('sha') for p in commit.get('parents',[])]==[BASE],'exact new build source parent/tree')
    return {'kind':'fsize-benign-new-build-provider-v1','run':RUN,'job':JOB,'workflow':WORKFLOW_ID,'artifact':ART,'head':BUILD_HEAD,'tree':BUILD_TREE,'parent':BASE,'branch':BUILD_BRANCH,'zip_size':ZIP_SIZE,'zip_sha256':ZIP_SHA,'created':expiry.CREATED_UTC,'expires':expiry.EXPIRES_UTC,'members':MEMBERS,'native_executed':False,'performance_claim':False}
def expected_provider():
    return {'kind':'fsize-benign-new-build-provider-v1','run':RUN,'job':JOB,'workflow':WORKFLOW_ID,'artifact':ART,'head':BUILD_HEAD,'tree':BUILD_TREE,'parent':BASE,'branch':BUILD_BRANCH,'zip_size':ZIP_SIZE,'zip_sha256':ZIP_SHA,'created':expiry.CREATED_UTC,'expires':expiry.EXPIRES_UTC,'members':MEMBERS,'native_executed':False,'performance_claim':False}
def artifact(raw):
    need(type(raw) is bytes and len(raw)==ZIP_SIZE and sha(raw)==ZIP_SHA,'exact new ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==3 and len(set(z.namelist()))==3 and set(z.namelist())==set(MEMBERS) and z.testzip() is None,'exact closed safe ZIP/CRC')
        files={}
        for m in z.infolist():
            v=MEMBERS[m.filename];mode=m.external_attr>>16
            need(not m.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and not stat.S_ISLNK(mode) and not m.flag_bits&1 and m.file_size==v['bytes'],'exact flat bounded regular unencrypted ZIP member')
            b=z.read(m);need(len(b)==v['bytes'] and sha(b)==v['sha256'],'exact new member bytes');files[m.filename]=b
        proof=static.raw_verify(files,z.getinfo('benign_prework').external_attr>>16,BUILD_CI)
        need(proof['native_executed'] is False and proof['runtime_authority'] is False,'exact new compiler-only proof')
    return files
def host_prepare(expected):
    ci=source_scope(expected);expiry.require_live('batch')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);meta=temp/'fsize-provider';bench=temp/'fsize-bounded';zip_path=temp/'fsize-benign.zip'
    need(meta.is_dir() and not meta.is_symlink() and bench.is_dir() and not bench.is_symlink() and not list(bench.iterdir()),'exact fresh host roots')
    data=[strict(read(meta/n,1048576)) for n in ('run.json','jobs.json','artifacts.json','commit.json')]
    proof=provider_projection(*data);need(proof==expected_provider(),'exact new provider projection')
    raw=read(zip_path,32768);files=artifact(raw);expiry.require_live('batch')
    dest=bench/'fsize-benign-input';dest.mkdir(mode=0o700)
    for n,b in {**files,'artifact.zip':raw,'provider.json':canon(proof)+b'\n','ci.json':canon(ci)+b'\n'}.items():write_new(dest/n,b,0o500 if n=='benign_prework' else 0o400)
    print((canon(proof)+b'\n').decode(),end='',flush=True)
def verify_input(root,pins_sha):
    need(root==pathlib.Path('/bench/fsize-benign-input') and root.resolve(strict=True)==root and root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()}==set(MEMBERS)|{'artifact.zip','provider.json','ci.json'},'exact mounted input inventory')
    raw=read(root/'artifact.zip',32768);files=artifact(raw)
    for n,b in files.items():need(read(root/n,1048576)==b,'unchanged extracted artifact bytes')
    proof=read(root/'provider.json',1048576);need(proof==canon(expected_provider())+b'\n','exact host provider projection')
    ci_raw=read(root/'ci.json',1048576);ci=strict(ci_raw)
    expected=env_ci();need(ci_raw==canon(ci)+b'\n' and set(ci)=={'ci','source_pins_sha256','tree','parent','parent_tree','event'} and ci['ci']==expected and ci['source_pins_sha256']==pins_sha and ci['parent']==BASE and ci['parent_tree']==BASE_TREE and digest(ci['tree'],40) and canon(ci['event'])==canon({'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':expected['head_sha'],'ref':BRANCH,'repository':REPO}),'exact new standalone harmless CI/source context')
    return ci,sha(proof),sha(ci_raw)
if __name__=='__main__':
    need(sys.argv==[sys.argv[0],'--scope-only'] or sys.argv==[sys.argv[0],'--host-prepare'],'fixed host source/provider operation only')
    pins=os.environ.get('FSIZE_SOURCE_PINS_SHA')
    if sys.argv[1]=='--scope-only':print(json.dumps(source_scope(pins),sort_keys=True))
    else:host_prepare(pins)
