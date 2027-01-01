"""HARD PSRW pair correctness; exact original no-file and static donors.
No compiler, native, ref, provider or artifact authority in this source.
"""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
FOLDER=".github/benchmarks/psrw-focused"
BRANCHES={0:"validation/psrw-focused-nofile-v6-20270101"}
WORKFLOW=".github/workflows/psrw-focused-correctness.yml"
PINS={"src/storage/scan.cpp":{"bytes":28980,"sha256":"064f460b123ea524c97b88a6d3fd9833c5b59ac79dfb2270411f46a81d9ffd65"},"src/storage/domain_chunk_test.hpp":{"bytes":1502,"sha256":"41767974be30c9c80bdd4b2a637bdc0027f1956ec9c77151b2f18d4ff43da337"},"tests/domain_chunk.cpp":{"bytes":29945,"sha256":"a58a2dce9b387ae92be3b9ea46b4739f3c73174b471a954d2b5ba0c35148f30c"},".github/workflows/ci.yml":{"bytes":43971,"sha256":"f79c1139fe85f06bad187a39deee026c8951f5b2507ae169df6fcebfa0cc8ae0"},".github/benchmarks/psrw-focused/NOFILE-TEST-PROJECTION.json":{"bytes":4480,"sha256":"11b9e85af2e54aa2263f53b6d2b996681a03ef8c73e071e2561400aee29e0031"},".github/benchmarks/psrw-focused/receive.py":{"bytes":4646,"sha256":"af45b692b4cdbf40ee44347350e3020546b33219e0d6dc51487b460033043b6d"},".github/benchmarks/psrw-focused/compile.py":{"bytes":13372,"sha256":"3500ee83a06915c1d5ff66355b14ab0f856ad7e5fad9d43c513f3e2df701633e"},".github/benchmarks/psrw-focused/no_file_guard.py":{"bytes":12571,"sha256":"0b2841fe3beb6ce6fe4788441d8384c20c5cf8cc147ee096987caa0eed38dd6b"},".github/benchmarks/psrw-focused/static_parser.py":{"bytes":6060,"sha256":"1b102f6480803797afe5e870c704fee53556dcdbc8834eb157e309af11fd5a2d"}}
PRODUCT=["src/storage/scan.cpp","src/storage/domain_chunk_test.hpp","tests/domain_chunk.cpp",".github/workflows/ci.yml"]
ADDITIONS=[".github/benchmarks/psrw-focused/NOFILE-TEST-PROJECTION.json",".github/benchmarks/psrw-focused/receive.py",".github/benchmarks/psrw-focused/compile.py",".github/benchmarks/psrw-focused/no_file_guard.py",".github/benchmarks/psrw-focused/static_parser.py",".github/benchmarks/psrw-focused/focused.py",".github/workflows/psrw-focused-correctness.yml"]
BASE="b1c21814df7dab46d2af89d500a443af103105c1"
TREE="c371306faa143e1dcc27943a094f7004adb3a9cc"
FOCUSED_V2_TREE="2439e7664ae0053dc85d29ff1b8c4fcbb2198f71"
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

def actual_limit_rows(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded complete raw limit receipt')
    lines=raw[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        # Detect malformed horizontal whitespace variants too; only exact kernel labels may pass.
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full AS/FSIZE raw limit row')
    return True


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
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCHES[s2] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first focused source')
    event=strict(raw(Path(os.environ['GITHUB_EVENT_PATH']),LOG));event_identity(event,head,s2)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in ADDITIONS}|{'M\t'+p for p in PRODUCT} and len(paths)==len(ADDITIONS)+len(PRODUCT) and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact closed validation sources')
    def inherited(ref):
        return [x for x in git(repo,'ls-tree','-r',ref,'.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode()) and not x.endswith(b'\t.github/workflows/ci.yml')]
    need(inherited('HEAD^')==inherited('HEAD'),'all other inherited workflows exact')
    old_ci=git(repo,'show','HEAD^:.github/workflows/ci.yml')
    new_ci=raw(repo/'.github/workflows/ci.yml',LOG)
    needle=b'  push:\n  pull_request:'
    staged=b'  push:\n    branches-ignore: [validation/psrw-focused-nofile-v6-20270101]\n  pull_request:'
    need(info(old_ci)=={"bytes":43905,"sha256":"8a5e2cf9550dc39caa5bdaa1e2d15cd6ce17590b037d3d8c17399ccefba824f4"} and old_ci.count(needle)==1 and new_ci==old_ci.replace(needle,staged,1),'exact sole CI skip for no-file branch')
    for n,p in PINS.items():exact(repo/n,p,LOG)
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    fixed={k:v for k,v in expected.items() if k not in {FOLDER+'/compile.py',FOLDER+'/no_file_guard.py',FOLDER+'/static_parser.py',FOLDER+'/focused.py',WORKFLOW}}
    rows=[[p,'100644',fixed[p]] for p in sorted(fixed)]
    need(len(expected)==1501 and len(dirs)==54 and static.tree(rows)==FOCUSED_V2_TREE,'exact frozen PSRW V4 product and fixture tree')
    return head
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity')
def flags(mode,s2):
    need(type(mode) is type(s2) is int and mode in (0,1) and s2==0,'exact role macro mode')
    return ['-DTRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS=1']+(['-D'+MACRO+'=1'] if mode else [])+['-O3','-DNDEBUG','-std=c++20']
def exact_compile_defines(argv,mode,s2):
    want=[x for x in flags(mode,s2) if x.startswith('-D')]
    actual=[x for x in argv if x.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def verify_roles(m,static,records,root,s2,repo,head,work):
    expected,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    projected=dict(expected);need(projected[m.CONF['helper']]==m.HELPER_ORIGINAL['git_blob'],'exact frozen helper')
    projected[m.CONF['helper']]=m.HELPER_PROJECTED['git_blob']
    def receipt(files):
        return {'leaves':len(files),'dirs':len(dirs),'digest':sha(b''.join(('100644 '+files[p]+'\t'+p+'\0').encode() for p in sorted(files)))}
    clean,projection=receipt(expected),receipt(projected)
    a,b=records['off'],records['on']
    for mode,v in enumerate((a,b)):
        need(set(v)=={'phase','mode','s2','clean_source','source_before','source_after','projection','objects','archive','entry','binary','needed','recipes'} and type(v['mode']) is type(v['s2']) is int and v['mode']==mode and v['s2']==s2 and v['phase']=='psrw-focused-correctness' and set(v['objects'])==set(m.CORE) and canon(v['clean_source'])==canon(clean) and canon(v['source_before'])==canon(v['source_after'])==canon(projection),'exact source and role')
        need(canon(v['projection'])==canon({'path':m.CONF['helper'],**m.HELPER_PROJECTED}),'exact staged helper pin')
    same=[x for x in m.CORE if canon({k:a['objects'][x][k] for k in ('bytes','sha256')})==canon({k:b['objects'][x][k] for k in ('bytes','sha256')})]
    changed=['src/storage/scan.cpp']
    need(len(same)==20 and set(m.CORE)-set(same)==set(changed),'exact isolated PSRW changed core objects')
    need(canon(a['entry'])!=canon(b['entry']) and canon(a['archive'])!=canon(b['archive']) and canon(a['binary'])!=canon(b['binary']) and a['needed']==b['needed']==static.LIBS,'distinct helper role, exact dependency names')
    need(all(canon(a['objects'][k]['dependencies'])==canon(b['objects'][k]['dependencies']) for k in m.CORE),'same source/system dependencies')
    static.base=m;static.WORK=work
    src=work/'source';build=work/'build'
    for name,rec in records.items():
        fs=flags(rec['mode'],s2)
        def argv(p,obj):
            return [m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+fs+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
        objs=[build/(Path(p).name+'.o') for p in m.CORE]
        archive=build/'libtriplebit_core.a';entry=build/'focus.o'
        commands=[argv(p,o) for p,o in zip(m.CORE,objs)]+[[m.AR,'qc',str(archive),*[str(p) for p in objs]],[m.RANLIB,str(archive)],argv(m.CONF['helper'],entry),[m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(build/'focus'),str(archive),*m.LIBS]]
        need(canon(rec['recipes'])==canon(commands),'exact fixed 25 static producer recipes')
        role_root=root/name
        raw_archive=raw(role_root/'libtriplebit_core.a',m.MEMBER);members=static.archive(raw_archive)
        need(list(members)==[p.name for p in objs] and canon(rec['archive'])==canon(info(raw_archive)),'exact raw ar and archive pin')
        for p,o in zip(m.CORE,objs):
            x=rec['objects'][p];dep=raw(role_root/(o.name+'.d'),m.LOG)
            need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']==o.name and canon(info(members[o.name]))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,p,o.name,projected)),'exact raw object and reconstructed dependencies')
        x=rec['entry'];dep=raw(role_root/'focus.o.d',m.LOG)
        need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']=='focus.o' and canon(info(raw(role_root/'focus.o',m.MEMBER)))==canon({k:x[k] for k in ('bytes','sha256')}) and canon(x['dependencies'])==canon(static.dep_receipt(dep,m.CONF['helper'],'focus.o',projected)),'exact raw helper and projected dependency')
        static.log_commands(raw(role_root/'compiler.log',m.LOG),commands)
        binary=raw(role_root/'focus',m.MEMBER)
        need(canon(info(binary))==canon(rec['binary']),'exact raw ELF pin')
        static.checked_elf(role_root/'focus',binary,raw(role_root/'elf-headers.txt',m.LOG),raw(role_root/'elf-dynamic.txt',m.LOG))
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['mode'],s2) for x in lines),'uniform all22 exact role macros')
    return {'s2':s2,'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'both_verified_before_either_native':True}
CORE_RECEIPTS={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(x).name+'.o.d' for x in 'src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()}
NATIVE_RECEIPTS={'inherited-limits.json','actual-process-limits.txt','observed-cgroup.txt','process-group-cleanup.json','exit-status.txt','binary-after.sha256','stdout','stderr','resource.txt','receipt.json'}
def collect(path,final=False,checksums=False):
    need(stat.S_ISDIR(path.lstat().st_mode),'exact output directory')
    files={};small=large=0
    def take(q,cap,big=False,empty=False):
        nonlocal small,large
        value=raw(q,cap,empty);files[q.relative_to(path).as_posix()]=value
        if big:large+=len(value)
        else:small+=len(value)
    want={'source.json','identity.json','compiler'}
    if final:want|={'off','on','summary.json','cleanup.json'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in path.iterdir()}==want,'exact evidence root inventory')
    for p in sorted(path.iterdir()):
        if p.name=='compiler':
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}=={'off','on'},'exact compiler dirs')
            for role in p.iterdir():
                need(stat.S_ISDIR(role.lstat().st_mode) and {q.name for q in role.iterdir()}==CORE_RECEIPTS,'exact compiler evidence closure')
                for q in role.iterdir():take(q,2_000_000 if q.name.endswith(('.log','.txt','.d','.json')) else 16*1024*1024,True)
        elif p.name in ('off','on'):
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}==NATIVE_RECEIPTS,'exact native evidence closure')
            for q in p.iterdir():take(q,CAP,False,q.name=='stderr')
        else:take(p,2_000_000 if p.name=='identity.json' else CAP,p.name=='identity.json')
    need(small<=TOTAL and large<=32*1024*1024,'original bounded static and focused evidence')
    return files

def paired(receiver,s2,off,on):
    a=receiver.receive(off,0);b=receiver.receive(on,1)
    expected_on_only={f'direct.{ori}.8' for ori in range(2)}|{f'onlyon.partial.{ori}' for ori in range(2)}|{f'onlyon.shift.{ori}' for ori in range(2)}|{f'onlyon.stage.{ori}.{stage}' for ori in range(2) for stage in (2,6,12,14,15,16,17)}
    need(len(a)==58 and len(b)==78 and {x[0] for x in b}-{x[0] for x in a}==expected_on_only and [x[:2] for x in a]==[x[:2] for x in b if x[0] not in expected_on_only],'exact same semantic focused labels and answers; isolated ON diagnostics')
    return {'off':a,'on':b,'correctness_only':True,'performance_claim':False}
def validate_receipts(files,m,guard,receiver,static,out,checksums,s2,head,repo,work):
    def obj(n):return strict(files[n])
    source=obj('source.json');identity=obj('identity.json');summary=obj('summary.json');cleanup=obj('cleanup.json')
    wanted={'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'s2':s2,'provider':provider_identity(),'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[s2]},'benchmark':False}
    need(canon(source)==canon(wanted),'exact synthetic-only source and first event receipt')
    need(canon(verify_roles(m,static,{n:obj('compiler/'+n+'/role.json') for n in ('off','on')},out/'compiler',s2,repo,head,work))==canon(identity),'independent exact static role recheck')
    pids=[]
    for name,mode in (('off',0),('on',1)):
        rec=obj(name+'/receipt.json');group=obj(name+'/process-group-cleanup.json');limits=obj(name+'/inherited-limits.json')
        pids.append(group['pid'])
        need(type(group) is dict and set(group)=={'pid','body_completed','term_sent','kill_sent','initial_survivors','leader_reaped','absence_verified','status'} and type(group['pid']) is int and group['pid']>0 and group['status']=='CLEAN' and group['absence_verified'] is True and group['leader_reaped'] is True and group['body_completed'] is True and type(group['initial_survivors']) is int and group['initial_survivors']==0 and group['kill_sent'] is False and group['term_sent'] is False,'exact clean owned child group')
        need(type(limits) is dict and set(limits)=={'as','fsize'},'exact inherited limits')
        for key,want in (('as',(268435456,1073741824)),('fsize',(65536,65536))):
            x=limits[key]
            need(type(x) is dict and set(x)=={'inherited','requested'} and type(x['requested']) is list and all(type(v) is int for v in x['requested']) and x['requested']==list(want) and type(x['inherited']) is list and len(x['inherited'])==2 and all(type(v) is int and (v==-1 or v>=w) for v,w in zip(x['inherited'],want)),'exact nonraised original caps')
            soft,hard=x['inherited'];need(hard==-1 or (soft!=-1 and soft<=hard),'possible inherited soft/hard order')
        actual_limit_rows(files[name+'/actual-process-limits.txt'])
        lines=files[name+'/observed-cgroup.txt'].splitlines(keepends=True)
        need(len(lines)==4 and all(re.fullmatch(k+rb'=[0-9a-z ]+\n',v) and len(v)<=160 for k,v in zip((b'memory.max',b'memory.swap.max',b'cpu.max',b'pids.max'),lines)),'exact observed cgroup tokens')
        binary=info(files['compiler/'+name+'/focus']);stdout=files[name+'/stdout']
        need(canon(identity['roles'][name]['binary'])==canon(binary) and files[name+'/binary-after.sha256']==(binary['sha256']+'\n').encode(),'exact same-job binary pin')
        need(files[name+'/exit-status.txt']==b'0\n' and files[name+'/stderr']==b'','exact zero exit stderr')
        verified=receiver.receive(stdout,mode)
        expected_rec={'role':name,'s2':s2,'binary':binary,'stdout':info(stdout),'verification':verified,'exit':0,'max_rss_kib':guard.resource_ok(files[name+'/resource.txt']),'resource_only':True,'benchmark':False,'argv_count':0,'no_file_write':True,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'}
        need(canon(rec)==canon(expected_rec),'exact typed raw role receipt')
    need(len(set(pids))==2,'distinct recorded child groups')
    pair=paired(receiver,s2,files['off/stdout'],files['on/stdout'])
    need(canon(summary)==canon({'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':pair,'benchmark':False,'cleanup_verified':True}),'exact paired receiver summary')
    need(canon(cleanup)==canon({'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True}),'exact cleanup')
    if checksums:
        need(files['SHA256SUMS']==''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii'),'exact closed raw output checksum')
    return pair
def provider_identity():
    repo=os.environ.get('GITHUB_REPOSITORY')
    run=os.environ.get('GITHUB_RUN_ID','')
    need(repo=='oeljeklaus-you/TripleBit' and re.fullmatch('[1-9][0-9]{0,19}',run) and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_JOB')=='focused','exact provider run scope')
    return {'repository':repo,'run_id':int(run),'run_attempt':1,'job':'focused'}

def main():
    ref=os.environ.get('GITHUB_REF');pairs=[s for s,b in BRANCHES.items() if ref=='refs/heads/'+b]
    need(len(pairs)==1,'exact approved pair branch');s2=pairs[0]
    repo=Path.cwd().resolve()
    m=load_module(repo/FOLDER/'compile.py','compiler');guard=load_module(repo/FOLDER/'no_file_guard.py','guard')
    receiver=load_module(repo/FOLDER/'receive.py','receiver');static=load_module(repo/FOLDER/'static_parser.py','static_parser')
    head=fixed_git_identity(repo,s2,m,static);provider=provider_identity()
    tools(m);need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==MACRO and m.DIAG_MACRO=='TRIPLEBIT_DOMAIN_CHUNK_WORK_COUNTERS' and len(m.CORE)==len(set(m.CORE))==21,'exact compiler config')
    runner=Path(os.environ['RUNNER_TEMP']).resolve();work=runner/'psrw-focused-work';out=runner/'psrw-focused-correctness'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists(),'exact artifact path/absent private scratch')
        validate_receipts(collect(out,True,True),m,guard,receiver,static,out,True,s2,head,repo,work);return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed no-argument main and fresh private scratch')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler_root=out/'compiler';compiler_root.mkdir()
    guard.scratch_ok(repo,[work,out])
    record_json(out/'source.json',{'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'s2':s2,'provider':provider,'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[s2]},'benchmark':False})
    records={}
    for name,mode in (('off',0),('on',1)):
        target=compiler_root/name;target.mkdir()
        records[name]=m.role(repo,head,mode,s2,'psrw-focused-correctness',work,target)
        guard.scratch_ok(repo,[work,out])
    identity=verify_roles(m,static,records,compiler_root,s2,repo,head,work);record_json(out/'identity.json',identity);collect(out)
    for name in ('off','on'):
        binary=work/('focus-'+name);pin=identity['roles'][name]['binary'];binary.write_bytes(exact(compiler_root/name/'focus',pin,m.MEMBER))
        target=out/name;target.mkdir()
        guard.run_role(binary,pin,target,repo,receiver,s2,name);guard.scratch_ok(repo,[work,out])
    pair=paired(receiver,s2,raw(out/'off'/'stdout'),raw(out/'on'/'stdout'))
    tools(m);need(fixed_git_identity(repo,s2,m,static)==head and provider_identity()==provider,'exact post source/provider')
    shutil.rmtree(work);need(not work.exists(),'exact private scratch cleanup')
    record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True})
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':pair,'benchmark':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,m,guard,receiver,static,out,False,s2,head,repo,work)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),m,guard,receiver,static,out,True,s2,head,repo,work)
if __name__=='__main__':main()
