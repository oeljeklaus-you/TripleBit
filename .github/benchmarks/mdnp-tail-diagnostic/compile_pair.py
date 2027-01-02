"""HARD MDNP diagnostic old-ON/new-ON matched compiler-only gate; no generated helper execution."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
FOLDER=".github/benchmarks/mdnp-tail-diagnostic"
BRANCHES={0:"validation/mdnp-tail-diagnostic-old-new-on-compile-20270102"}
WORKFLOW=".github/workflows/mdnp-tail-diagnostic-old-new-on-compile.yml"
PINS={".github/benchmarks/mdnp-tail-diagnostic/fixture_oracle.py":{"sha256":"d6e4fd6bdd0bd833b78e69d63fec6c1d3bfb856c6ba18618f59667c90cb7c2c4","bytes":3413},".github/benchmarks/mdnp-tail-diagnostic/EXPECTED-FIXTURES.json":{"sha256":"e5fb7d2917678b97b135643711fd806a5398b8d94c2a56932ae32712621c44c8","bytes":20361},".github/benchmarks/mdnp-tail-diagnostic/tail_diag.cpp":{"sha256":"1758381c4e95c15c21554b398dc84b258c5b7953778ee53e403451cba32f1ee3","bytes":28559},".github/benchmarks/mdnp-tail-diagnostic/receive_tail_diag.py":{"sha256":"211177468d79505691996017a5771022e3a06bf127371739b719c6f124669847","bytes":4002},".github/benchmarks/mdnp-tail-diagnostic/EXACT-EDITS.json":{"sha256":"c11832ade29432b8f3950dbd8da057d96e2a429a9f005c28358b5f4bd2444694","bytes":13298},".github/benchmarks/mdnp-tail-diagnostic/compile.py":{"sha256":"0258e313ce3f6b27cd1e60ef04dd5dfd1617e4c94c27b5af1b947b00dacd93b2","bytes":14155},".github/benchmarks/mdnp-tail-diagnostic/static_parser.py":{"sha256":"1b102f6480803797afe5e870c704fee53556dcdbc8834eb157e309af11fd5a2d","bytes":6060},"src/storage/graph.hpp":{"bytes":14733,"sha256":"b1bc83250f891c7e3c4b1149077c698fd237284cc090040b80f437b378d7d3b2"},"src/storage/storage.cpp":{"bytes":41974,"sha256":"81dee42402d2ec95362b5e6065c2d21e4f7522108a8e8454a8b46b983c68bd71"},"src/storage/snapshot.cpp":{"bytes":501849,"sha256":"474fb3305207dafda77b3fd5acc65100febcd875d9fbe19e97dc1b75dd2b02db"}}
PRODUCT=["src/storage/graph.hpp","src/storage/storage.cpp","src/storage/snapshot.cpp"]
ADDITIONS=[".github/benchmarks/mdnp-tail-diagnostic/fixture_oracle.py",".github/benchmarks/mdnp-tail-diagnostic/EXPECTED-FIXTURES.json",".github/benchmarks/mdnp-tail-diagnostic/tail_diag.cpp",".github/benchmarks/mdnp-tail-diagnostic/receive_tail_diag.py",".github/benchmarks/mdnp-tail-diagnostic/EXACT-EDITS.json",".github/benchmarks/mdnp-tail-diagnostic/compile.py",".github/benchmarks/mdnp-tail-diagnostic/compile_pair.py",".github/benchmarks/mdnp-tail-diagnostic/static_parser.py",".github/workflows/mdnp-tail-diagnostic-old-new-on-compile.yml"]
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
CLEAN_TREE="4aaf3b427faa3355f2cff6aa52ce661477c16443"
FIXTURE_TREE="c9e159921fe03ccd673fa9148dda6928a9617a99"
MACRO="TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE"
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
    need(set(paths)=={'A\t'+p for p in ADDITIONS}|{'M\t'+p for p in PRODUCT} and len(paths)==len(ADDITIONS)+len(PRODUCT) and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact closed validation sources')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'all inherited workflows exact')
    for n,p in PINS.items():exact(repo/n,p,LOG)
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    fixed={k:v for k,v in expected.items() if k not in ADDITIONS}
    rows=[[p,'100644',fixed[p]] for p in sorted(fixed)]
    need(len(expected)==1491+len(ADDITIONS) and len(dirs)==54 and static.tree(rows)==CLEAN_TREE,'exact frozen clean product tree')
    fixture={k:v for k,v in expected.items() if k not in [".github/benchmarks/mdnp-tail-diagnostic/compile.py",".github/benchmarks/mdnp-tail-diagnostic/compile_pair.py",".github/benchmarks/mdnp-tail-diagnostic/static_parser.py",".github/workflows/mdnp-tail-diagnostic-old-new-on-compile.yml"]}
    need(len(fixture)==1496 and static.tree([[p,'100644',fixture[p]] for p in sorted(fixture)])==FIXTURE_TREE,'exact frozen clean product and fixture tree')
    return head
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity')
def flags(variant,s2):
    need(type(variant) is type(s2) is int and variant in (0,1) and s2==0,'exact old/new role selector')
    return ['-D'+MACRO+'=1','-O3','-DNDEBUG','-std=c++20','-pthread']
def exact_compile_defines(argv,variant,s2):
    want=[x for x in flags(variant,s2) if x.startswith('-D')]
    actual=[x for x in argv if x.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def verify_roles(m,static,records,root,s2,repo,head,work):
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(expected[m.CONF['helper']]==m.HELPER_PIN['git_blob'],'exact frozen clean helper')
    def receipt(files):
        return {'leaves':len(files),'dirs':len(dirs),'digest':sha(b''.join(('100644 '+files[p]+'\t'+p+'\0').encode() for p in sorted(files)))}
    clean=receipt(expected)
    old=dict(expected);old[m.SNAPSHOT_PATH]=m.OLD_SNAPSHOT['git_blob']
    projected={'old':old,'new':expected}
    a,b=records['old'],records['new']
    for variant,name in enumerate(('old','new')):
        v=records[name];role_source=receipt(projected[name])
        need(set(v)=={'phase','variant','on_macro','s2','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and type(v['variant']) is type(v['s2']) is type(v['on_macro']) is int and v['variant']==variant and v['on_macro']==1 and v['s2']==s2 and v['phase']=='diagnostic-compiler-only' and set(v['objects'])==set(m.CORE) and canon(v['clean_source'])==canon(clean) and canon(v['source_before'])==canon(v['source_after'])==canon(role_source),'exact old/new ON source and role')
    same=[x for x in m.CORE if canon({k:a['objects'][x][k] for k in ('bytes','sha256')})==canon({k:b['objects'][x][k] for k in ('bytes','sha256')})]
    changed=[m.SNAPSHOT_PATH]
    need(len(same)==20 and set(m.CORE)-set(same)==set(changed),'exact isolated MDNP changed core objects')
    need(canon(a['entry'])==canon(b['entry']) and canon(a['archive'])!=canon(b['archive']) and canon(a['binary'])!=canon(b['binary']) and a['needed']==b['needed']==static.LIBS,'same role-neutral helper, exact dependency names')
    def normalized(dep):
        q=dict(dep);q['repo']=dict(dep['repo'])
        if m.SNAPSHOT_PATH in q['repo']:q['repo'][m.SNAPSHOT_PATH]=m.NEW_SNAPSHOT['git_blob']
        return q
    need(all(canon(normalized(a['objects'][k]['dependencies']))==canon(b['objects'][k]['dependencies']) for k in m.CORE),'same source/system dependencies except exact snapshot source blob')
    static.base=m;static.WORK=work
    src=work/'source';build=work/'build'
    for name,rec in records.items():
        fs=flags(rec['variant'],s2)
        role_expected=projected[name]
        def argv(p,obj):
            return [m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+fs+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
        objs=[build/(Path(p).name+'.o') for p in m.CORE]
        archive=build/'libtriplebit_core.a';entry=build/'tail_diag.o'
        commands=[argv(p,o) for p,o in zip(m.CORE,objs)]+[[m.AR,'qc',str(archive),*[str(p) for p in objs]],[m.RANLIB,str(archive)],argv(m.CONF['helper'],entry),[m.GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(build/'tail_diag'),str(archive),*m.LIBS]]
        need(canon(rec['recipes'])==canon(commands),'exact fixed 25 static producer recipes')
        role_root=root/name
        raw_archive=raw(role_root/'libtriplebit_core.a',m.MEMBER);members=static.archive(raw_archive)
        need(list(members)==[p.name for p in objs] and canon(rec['archive'])==canon(info(raw_archive)),'exact raw ar and archive pin')
        for p,o in zip(m.CORE,objs):
            x=rec['objects'][p];dep=raw(role_root/(o.name+'.d'),m.LOG)
            need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']==o.name and canon(info(members[o.name]))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,p,o.name,role_expected)),'exact raw object and reconstructed dependencies')
        x=rec['entry'];dep=raw(role_root/'tail_diag.o.d',m.LOG)
        need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']=='tail_diag.o' and canon(info(raw(role_root/'tail_diag.o',m.MEMBER)))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,m.CONF['helper'],'tail_diag.o',role_expected)),'exact raw clean helper dependency')
        static.log_commands(raw(role_root/'compiler.log',m.LOG),commands)
        binary=raw(role_root/'tail_diag',m.MEMBER)
        need(canon(info(binary))==canon(rec['binary']),'exact raw ELF pin')
        static.checked_elf(role_root/'tail_diag',binary,raw(role_root/'elf-headers.txt',m.LOG),raw(role_root/'elf-dynamic.txt',m.LOG))
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['variant'],s2) for x in lines),'uniform all22 exact role macros')
    need(raw(root/'old'/'tail_diag.o',m.MEMBER)==raw(root/'new'/'tail_diag.o',m.MEMBER),'same exact raw clean helper')
    return {'s2':s2,'on_macro':1,'role_source':{k:receipt(v) for k,v in projected.items()},'same_core':same,'changed_core':changed,'same_helper':True,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'native_executed':False}
CORE_RECEIPTS={'compiler.log','role.json','libtriplebit_core.a','tail_diag','tail_diag.o','tail_diag.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(x).name+'.o.d' for x in 'src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()}

def collect(path,final=False,checksums=False):
    need(stat.S_ISDIR(path.lstat().st_mode),'exact output directory')
    files={};total=0
    want={'source.json','identity.json','old','new'}
    if final:want|={'summary.json','cleanup.json'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in path.iterdir()}==want,'exact closed static root')
    def take(q,cap):
        nonlocal total
        b=raw(q,cap);total+=len(b);files[q.relative_to(path).as_posix()]=b
    for p in sorted(path.iterdir()):
        if p.name in ('old','new'):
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
    return {'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'on_macro':1,'s2':s2,'old_source':{'compiler_head':'08248b9229c60f201e7abfdf4590cf5eac809cb1','product_tree':'b3bdbe327a59cea1b868ee6362cbd100626bd462','snapshot_blob':'8f33ee084c43ef2e9f5b5f16756c531f21b94e61'},'new_source':{'focused_head':'13bb79532be50cbb4ee1ab108d7ee8d753286a1d','product_tree':'4aaf3b427faa3355f2cff6aa52ce661477c16443','snapshot_blob':'043cfa72262be87e20597261912d66c4ac5bf1af'},'provider':provider_identity(),'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[s2]},'native_executed':False,'timing_executed':False,'data_acquired':False}
def validate_receipts(files,m,static,out,checksums,s2,head,repo,work):
    def obj(n):
        b=files[n];v=strict(b);need(b==canon(v)+b'\n','exact canonical typed receipt');return v
    need(canon(obj('source.json'))==canon(source_receipt(repo,head,s2)),'exact static source')
    roles={name:obj(name+'/role.json') for name in ('old','new')}
    need(canon(verify_roles(m,static,roles,out,s2,repo,head,work))==canon(obj('identity.json')),'independent exact static role recheck')
    expected={'status':'PASS_DIAGNOSTIC_OLD_NEW_ON_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True}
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
    runner=Path(os.environ['RUNNER_TEMP']).resolve();work=runner/'mdnp-tail-diagnostic-compiler-work';out=runner/'mdnp-tail-diagnostic-static'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists(),'exact artifact path, no private scratch')
        validate_receipts(collect(out,True,True),m,static,out,True,s2,head,repo,work);return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed no-argument compiler-only source')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);scratch_ok(repo,[work,out])
    record_json(out/'source.json',source_receipt(repo,head,s2));records={}
    for name,variant in (('old',0),('new',1)):
        target=out/name;target.mkdir()
        records[name]=m.role(repo,head,variant,s2,'diagnostic-compiler-only',work,target);scratch_ok(repo,[work,out])
    record_json(out/'identity.json',verify_roles(m,static,records,out,s2,repo,head,work));collect(out)
    tools(m);need(fixed_git_identity(repo,s2,m,static)==head and provider_identity()==provider,'exact post source/provider')
    shutil.rmtree(work);need(not work.exists(),'exact private scratch absent')
    record_json(out/'cleanup.json',{'work_absent':True,'native_executed':False})
    record_json(out/'summary.json',{'status':'PASS_DIAGNOSTIC_OLD_NEW_ON_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,m,static,out,False,s2,head,repo,work)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),m,static,out,True,s2,head,repo,work)
if __name__=='__main__':main()
