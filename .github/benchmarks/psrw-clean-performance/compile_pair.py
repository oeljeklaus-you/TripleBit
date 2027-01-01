"""Exact clean DCC+PSRW matched compiler-only gate; no generated helper execution."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
FOLDER=".github/benchmarks/psrw-clean-performance"
BRANCHES={0:"validation/dcc-psrw-clean-performance-compile-20270101"}
WORKFLOW=".github/workflows/psrw-clean-performance-compile-only.yml"
PINS={"tests/dcc_psrw_timing.cpp":{"bytes":9840,"sha256":"cc929a39ea7432a620870a6f2d82e5511ab6f02798027b98f73031ae9db135d7"},".github/benchmarks/psrw-clean-performance/compile.py":{"bytes":12459,"sha256":"b14c11ed8054623231eac17ac1d1b06309bda7b5b6862d04718b8f3defd29a6f"},".github/benchmarks/psrw-clean-performance/static_parser.py":{"bytes":6060,"sha256":"1b102f6480803797afe5e870c704fee53556dcdbc8834eb157e309af11fd5a2d"},".github/workflows/ci.yml":{"bytes":44030,"sha256":"fde4f6a894642302228a86550b2a0749a5800874b1c4c7eb75b472b779bc0154"},"src/query/execution.cpp":{"bytes":66060,"sha256":"8d86f71638edc8cc88d2da264abb618b2e8677164207d7385f6de9fb900bab87"},"src/storage/domain_chunk_test.hpp":{"bytes":1502,"sha256":"41767974be30c9c80bdd4b2a637bdc0027f1956ec9c77151b2f18d4ff43da337"},"src/storage/graph.hpp":{"bytes":14491,"sha256":"6b673a018fb056ff6e4f3aaf4ef39aa1903cd0ffd450437f80464d0ed81c3292"},"src/storage/scan.cpp":{"bytes":28980,"sha256":"064f460b123ea524c97b88a6d3fd9833c5b59ac79dfb2270411f46a81d9ffd65"},"src/storage/storage.cpp":{"bytes":41507,"sha256":"1802e440b90f6f8d806f27c877d65bcf0fe370a03fa5b6cee5750786e2763501"},"tests/domain_chunk.cpp":{"bytes":29945,"sha256":"a58a2dce9b387ae92be3b9ea46b4739f3c73174b471a954d2b5ba0c35148f30c"}}
PRODUCT=[]
ADDITIONS=["tests/dcc_psrw_timing.cpp",".github/benchmarks/psrw-clean-performance/compile.py",".github/benchmarks/psrw-clean-performance/compile_pair.py",".github/benchmarks/psrw-clean-performance/static_parser.py",".github/workflows/psrw-clean-performance-compile-only.yml"]
BASE="beca61a44670c990984dc265485f6a0097888dff"
TREE="38e38a1a3fdaab9656d586c34c7f8dae5bdc1b66"
CLEAN_TREE="38e38a1a3fdaab9656d586c34c7f8dae5bdc1b66"
FIXTURE_TREE="38e38a1a3fdaab9656d586c34c7f8dae5bdc1b66"
MACRO="TRIPLEBIT_EXPERIMENTAL_DCC_PAID_SPAN_RESIDUAL"
CAP=65536;TOTAL=1024*1024;LOG=2_000_000
def need(x,msg):
    if not x:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def raw(p,cap=CAP,empty=False):
    before=p.lstat();n=before.st_size
    need(stat.S_ISREG(before.st_mode) and (0 if empty else 1)<=n<=cap,'bounded regular file')
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd);need(stat.S_ISREG(opened.st_mode) and (opened.st_dev,opened.st_ino,opened.st_size)==(before.st_dev,before.st_ino,n),'same regular file')
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(n+1)
        after=os.fstat(fd);need(len(b)==n and after.st_size==n and after.st_mtime_ns==opened.st_mtime_ns,'exact stable bounded bytes');return b
    finally:os.close(fd)
def info(b):return {'bytes':len(b),'sha256':sha(b)}
def exact(p,pin,cap=CAP):
    b=raw(p,cap);need(canon(info(b))==canon(pin),'exact pinned raw bytes '+p.name);return b
def git(repo,*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)
def record_json(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
def no_duplicate_json(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,'duplicate JSON key');out[k]=v
    return out

def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded raw event or receipt JSON')
    def pairs(items):
        out={}
        for k,v in items:
            need(k not in out,'duplicate raw JSON key');out[k]=v
        return out
    def bad(_):raise ValueError('nonfinite raw JSON')
    def finite_float(token):
        v=float(token);need(v==v and v not in (float('inf'),float('-inf')),'finite raw JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite_float)

def event_identity(event,head,s2):
    need(type(s2) is int and s2==0,'exact pair selector')
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'strict first created push flags')
    need(re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40 and event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+BRANCHES[s2] and type(event.get('repository')) is dict and event['repository'].get('full_name')=='oeljeklaus-you/TripleBit','exact first-created repository/ref/head')
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def fixed_git_identity(repo,s2,m,static):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCHES[s2] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first compiler-only source')
    event=strict(raw(Path(os.environ['GITHUB_EVENT_PATH']),LOG));event_identity(event,head,s2)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in ADDITIONS}|{'M\t.github/workflows/ci.yml'} and len(paths)==len(ADDITIONS)+1 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact closed validation sources')
    old_ci=git(repo,'show','HEAD^:.github/workflows/ci.yml')
    prior=b'branches-ignore: [validation/dcc-psrw-stock-explicit01-20270101]'
    new=b'branches-ignore: [validation/dcc-psrw-stock-explicit01-20270101, validation/dcc-psrw-clean-performance-compile-20270101]'
    need(sha(old_ci)=='d2b13f0d09ad03b62015fd7585d5ea8219c806beb5ed0984373342d73facac26' and old_ci.count(prior)==1 and (repo/'.github/workflows/ci.yml').read_bytes()==old_ci.replace(prior,new,1),'exact stock CI exclusion only')
    prev=git(repo,'ls-tree','-r','HEAD^','.github/workflows').splitlines()
    now=git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines()
    exclude=(b'\t.github/workflows/ci.yml',b'\t'+WORKFLOW.encode())
    need([p for p in prev if not p.endswith(exclude)]==[p for p in now if not p.endswith(exclude)],'all other inherited workflows exact')
    for n,p in PINS.items():exact(repo/n,p,LOG)
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    fixed={k:v for k,v in expected.items() if k not in ADDITIONS}
    fixed['.github/workflows/ci.yml']='97ebe9606f8d1f05b6fddc32be4f25b482c96c18'
    rows=[[p,'100644',fixed[p]] for p in sorted(fixed)]
    need(len(expected)==1495+len(ADDITIONS) and len(dirs)==54 and static.tree(rows)==CLEAN_TREE,'exact inverse frozen explicit ordinary product tree')
    return head
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity')
def flags(mode,s2):
    need(type(mode) is type(s2) is int and mode in (0,1) and s2==0,'exact role macro mode')
    return (['-D'+MACRO+'=1'] if mode else [])+['-O3','-DNDEBUG','-std=c++20','-pthread']
def exact_compile_defines(argv,mode,s2):
    want=[x for x in flags(mode,s2) if x.startswith('-D')]
    actual=[x for x in argv if x.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def verify_roles(m,static,records,root,s2,repo,head,work):
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(expected[m.CONF['helper']]==m.HELPER_PIN['git_blob'],'exact frozen clean helper')
    def receipt(files):
        return {'leaves':len(files),'dirs':len(dirs),'digest':sha(b''.join(('100644 '+files[p]+'\t'+p+'\0').encode() for p in sorted(files)))}
    clean=receipt(expected)
    a,b=records['off'],records['on']
    for mode,v in enumerate((a,b)):
        need(set(v)=={'phase','mode','s2','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and type(v['mode']) is type(v['s2']) is int and v['mode']==mode and v['s2']==s2 and v['phase']=='compiler-only' and set(v['objects'])==set(m.CORE) and canon(v['clean_source'])==canon(clean) and canon(v['source_before'])==canon(v['source_after'])==canon(clean),'exact source and role')
    same=[x for x in m.CORE if canon({k:a['objects'][x][k] for k in ('bytes','sha256')})==canon({k:b['objects'][x][k] for k in ('bytes','sha256')})]
    changed=['src/storage/scan.cpp']
    need(len(same)==20 and set(m.CORE)-set(same)==set(changed),'exact isolated PSRW changed core object')
    need(canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']) and canon({k:a['entry'][k] for k in ('bytes','sha256')})!=canon({k:b['entry'][k] for k in ('bytes','sha256')}) and canon(a['archive'])!=canon(b['archive']) and canon(a['binary'])!=canon(b['binary']) and a['needed']==b['needed']==static.LIBS,'same helper source and dependencies, mode label only, exact dependency names')
    need(all(canon(a['objects'][k]['dependencies'])==canon(b['objects'][k]['dependencies']) for k in m.CORE),'same source/system dependencies')
    static.base=m;static.WORK=work
    src=work/'source';build=work/'build'
    for name,rec in records.items():
        fs=flags(rec['mode'],s2)
        def argv(p,obj):
            return [m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+fs+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
        objs=[build/(Path(p).name+'.o') for p in m.CORE]
        archive=build/'libtriplebit_core.a';entry=build/'performance.o'
        commands=[argv(p,o) for p,o in zip(m.CORE,objs)]+[[m.AR,'qc',str(archive),*[str(p) for p in objs]],[m.RANLIB,str(archive)],argv(m.CONF['helper'],entry),[m.GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(build/'performance'),str(archive),*m.LIBS]]
        need(canon(rec['recipes'])==canon(commands),'exact fixed 25 static producer recipes')
        role_root=root/name
        raw_archive=raw(role_root/'libtriplebit_core.a',m.MEMBER);members=static.archive(raw_archive)
        need(list(members)==[p.name for p in objs] and canon(rec['archive'])==canon(info(raw_archive)),'exact raw ar and archive pin')
        for p,o in zip(m.CORE,objs):
            x=rec['objects'][p];dep=raw(role_root/(o.name+'.d'),m.LOG)
            need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']==o.name and canon(info(members[o.name]))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,p,o.name,expected)),'exact raw object and reconstructed dependencies')
        x=rec['entry'];dep=raw(role_root/'performance.o.d',m.LOG)
        need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']=='performance.o' and canon(info(raw(role_root/'performance.o',m.MEMBER)))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,m.CONF['helper'],'performance.o',expected)),'exact raw clean helper dependency')
        static.log_commands(raw(role_root/'compiler.log',m.LOG),commands)
        binary=raw(role_root/'performance',m.MEMBER)
        need(canon(info(binary))==canon(rec['binary']),'exact raw ELF pin')
        static.checked_elf(role_root/'performance',binary,raw(role_root/'elf-headers.txt',m.LOG),raw(role_root/'elf-dynamic.txt',m.LOG))
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['mode'],s2) for x in lines),'uniform all22 exact role macros')
    need(raw(root/'off'/'performance.o',m.MEMBER)!=raw(root/'on'/'performance.o',m.MEMBER),'mode label differs in exact raw helper')
    return {'s2':s2,'same_core':same,'changed_core':changed,'same_helper':False,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'native_executed':False}
CORE_RECEIPTS={'compiler.log','role.json','libtriplebit_core.a','performance','performance.o','performance.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(x).name+'.o.d' for x in 'src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()}

def collect(path,final=False,checksums=False):
    need(stat.S_ISDIR(path.lstat().st_mode),'exact output directory')
    files={};total=0
    want={'source.json','identity.json','off','on'}
    if final:want|={'summary.json','cleanup.json'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in path.iterdir()}==want,'exact closed static root')
    def take(q,cap):
        nonlocal total
        b=raw(q,cap);total+=len(b);files[q.relative_to(path).as_posix()]=b
    for p in sorted(path.iterdir()):
        if p.name in ('off','on'):
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}==CORE_RECEIPTS and len(CORE_RECEIPTS)==29,'exact static role closure')
            for q in p.iterdir():take(q,LOG if q.name.endswith(('.log','.txt','.d','.json')) else 16*1024*1024)
        else:take(p,LOG)
    need(total<=32*1024*1024 and len(files)==(63 if checksums else 62 if final else 60),'exact bounded static output closure')
    return files
def provider_identity():
    repo=os.environ.get('GITHUB_REPOSITORY');run=os.environ.get('GITHUB_RUN_ID','')
    need(repo=='oeljeklaus-you/TripleBit' and re.fullmatch('[1-9][0-9]{0,19}',run) and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_JOB')=='compile','exact provider scope')
    return {'repository':repo,'run_id':int(run),'run_attempt':1,'job':'compile'}
def source_receipt(repo,head,s2):
    return {'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'s2':s2,'provider':provider_identity(),'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[s2]},'native_executed':False,'timing_executed':False,'data_acquired':False}
def validate_receipts(files,m,static,out,checksums,s2,head,repo,work):
    def obj(n):
        b=files[n];v=strict(b);need(b==canon(v)+b'\n','exact canonical typed receipt');return v
    need(canon(obj('source.json'))==canon(source_receipt(repo,head,s2)),'exact static source')
    roles={name:obj(name+'/role.json') for name in ('off','on')}
    need(canon(verify_roles(m,static,roles,out,s2,repo,head,work))==canon(obj('identity.json')),'independent exact static role recheck')
    expected={'status':'PASS_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True}
    need(canon(obj('summary.json'))==canon(expected) and canon(obj('cleanup.json'))==canon({'work_absent':True,'native_executed':False}),'exact static terminal')
    if checksums:need(files['SHA256SUMS']==''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii'),'exact closed raw output checksum')
    return expected
def scratch_ok(repo,roots):
    need(shutil.disk_usage(repo).free>=5*1024**3 and shutil.disk_usage('/tmp').free>=2*1024**3,'original workspace free-space caps')
    total=0
    for root in roots:
        for p in root.rglob('*'):
            st=p.lstat();need(stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode),'ordinary owned scratch file')
            if stat.S_ISREG(st.st_mode):total+=st.st_size
    need(total<=1280*1024**2,'original bounded scratch cap')
def main():
    ref=os.environ.get('GITHUB_REF');pairs=[s for s,b in BRANCHES.items() if ref=='refs/heads/'+b]
    need(len(pairs)==1,'exact approved pair branch');s2=pairs[0]
    repo=Path.cwd().resolve();m=load_module(repo/FOLDER/'compile.py','compiler');static=load_module(repo/FOLDER/'static_parser.py','static_parser')
    head=fixed_git_identity(repo,s2,m,static);provider=provider_identity();tools(m)
    need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==MACRO and len(m.CORE)==len(set(m.CORE))==21,'exact compiler config')
    runner=Path(os.environ['RUNNER_TEMP']).resolve();work=runner/'psrw-clean-performance-compiler-work';out=runner/'psrw-clean-performance-static'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists(),'exact artifact path, no private scratch')
        validate_receipts(collect(out,True,True),m,static,out,True,s2,head,repo,work);return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed no-argument compiler-only source')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);scratch_ok(repo,[work,out])
    record_json(out/'source.json',source_receipt(repo,head,s2));records={}
    for name,mode in (('off',0),('on',1)):
        target=out/name;target.mkdir()
        records[name]=m.role(repo,head,mode,s2,'compiler-only',work,target);scratch_ok(repo,[work,out])
    record_json(out/'identity.json',verify_roles(m,static,records,out,s2,repo,head,work));collect(out)
    tools(m);need(fixed_git_identity(repo,s2,m,static)==head and provider_identity()==provider,'exact post source/provider')
    shutil.rmtree(work);need(not work.exists(),'exact private scratch absent')
    record_json(out/'cleanup.json',{'work_absent':True,'native_executed':False})
    record_json(out/'summary.json',{'status':'PASS_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,m,static,out,False,s2,head,repo,work)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),m,static,out,True,s2,head,repo,work)
if __name__=='__main__':main()
