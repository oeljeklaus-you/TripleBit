"""Exact clean DSDM matched compiler-only gate. Never executes generated helper."""
if not __debug__:raise SystemExit("optimized Python prohibited")
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
import clean_identity_gate
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE","helper":".github/benchmarks/dsdm-clean-performance/performance.cpp"}
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
READELF='/usr/bin/x86_64-linux-gnu-readelf'
TOOL_PINS={GXX:'1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769',AR:'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac',RANLIB:'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8',READELF:'b48f244581a13e9dc20f2a4760a3e4236e9752e251553b6b33e566809fd469c9'}
LIBS={'/usr/lib/x86_64-linux-gnu/libpcre2-8.so':'6075a70c30fd7216b9214ae50f2def0ce835092b034088ed9bd64c6a376c740f','/usr/lib/x86_64-linux-gnu/libcrypto.so':'6866ed711dab8927e1bf82bf1cd30e828bdfc34f3cc1e83b1c9eb01ce6c37d9a'}
MEMBER=16*1024*1024;TOTAL=32*1024*1024;LOG=2_000_000;SOURCE=64*1024*1024
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def checked_size(st,cap,empty=False):
    need(stat.S_ISREG(st.st_mode) and (0 if empty else 1)<=st.st_size<=cap,'bounded regular file')
    return st.st_size
def read(p,cap=MEMBER,empty=False):
    a=p.lstat();n=checked_size(a,cap,empty)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        b=os.fstat(fd)
        need(checked_size(b,cap,empty)==n and (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino),'exact regular inode')
        with os.fdopen(fd,'rb',closefd=False) as f:data=f.read(n+1)
        c=os.fstat(fd)
        need(len(data)==n and checked_size(c,cap,empty)==n and c.st_mtime_ns==b.st_mtime_ns,'exact bounded read')
        return data
    finally:os.close(fd)
def pin(data):return {'bytes':len(data),'sha256':sha(data)}
def canonical(p):
    q=Path(p)
    need(not q.is_absolute() and q.as_posix()==p and p not in ('','.','..') and '..' not in q.parts and '\\' not in p and all(32<=ord(c)<127 for c in p),'canonical source path')
    return q
def inventory(records):
    need(records.endswith(b'\0'),'terminated Git tree')
    out={};dirs=set()
    for row in records[:-1].split(b'\0'):
        m=re.fullmatch(rb'100644 blob ([0-9a-f]{40})\t([^\t\r\n\0]+)',row);need(m is not None,'regular git leaf only')
        h,p=(x.decode('ascii') for x in m.groups());q=canonical(p)
        need(p not in out,'unique source leaf');out[p]=h;dirs.update(v.as_posix() for v in q.parents if v!=Path('.'))
    return out,dirs
def walk(root,cap):
    leaves={};dirs=set()
    need(stat.S_ISDIR(root.lstat().st_mode),'real directory')
    def fail(e):raise e
    for d,children,files in os.walk(root,followlinks=False,onerror=fail):
        for n in children:
            q=Path(d)/n;p=q.relative_to(root).as_posix();canonical(p)
            need(stat.S_ISDIR(q.lstat().st_mode),'ordinary directory');dirs.add(p)
        for n in files:
            q=Path(d)/n;p=q.relative_to(root).as_posix();canonical(p)
            st=q.lstat();size=checked_size(st,cap,True);leaves[p]=(q,size,stat.S_IMODE(st.st_mode))
    return leaves,dirs
def source_check(src,expected,dirs):
    leaves,observed_dirs=walk(src,MEMBER)
    need(set(leaves)==set(expected) and observed_dirs==dirs and sum(v[1] for v in leaves.values())<=SOURCE,'complete source inventory pre-read')
    need(all(v[2]==0o644 for v in leaves.values()),'exact source modes')
    for p,(q,_,_) in leaves.items():need(blob(read(q,empty=True))==expected[p],'exact source blob '+p)
    canon=b''.join(('100644 '+expected[p]+'\t'+p+'\0').encode() for p in sorted(expected))
    return {'leaves':len(leaves),'dirs':len(dirs),'digest':sha(canon)}
def getenv(work):
    return {'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','HOME':str(work),'TMPDIR':str(work)}
def command(argv,work,timeout=120):
    need(str(argv[0]) in ('/usr/bin/git',AR,READELF),'static inspection tools only')
    return subprocess.check_output([str(x) for x in argv],cwd=work,env=getenv(work),timeout=timeout)
def git(work,*args):return command(['/usr/bin/git',*args],work)
def stage(repo,commit,src,expected,dirs):
    raw=git(repo,'-c','tar.umask=0022','archive','--format=tar',commit);need(0<len(raw)<=SOURCE,'bounded source archive')
    src.mkdir(mode=0o755)
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        members=t.getmembers();seen=set();size=0
        for m in members:
            p=m.name.rstrip('/');canonical(p);need(p not in seen,'unique archive path');seen.add(p)
            if m.isdir():need(p in dirs,'expected source dir')
            else:
                need(m.isfile() and p in expected and 0<=m.size<=MEMBER and m.mode==0o644,'expected regular source leaf')
                size+=m.size
        need(size<=SOURCE and seen==set(expected)|dirs,'exact complete archive source inventory')
        t.extractall(src,filter='data')
    return source_check(src,expected,dirs)
def record_compile(argv,work,log,recipes):
    need(argv[0] in (GXX,AR,RANLIB),'fixed compiler/archive tools only')
    recipes.append(argv)
    with log.open('ab') as f:
        f.write((shlex.join(argv)+'\n').encode());f.flush()
        subprocess.run(argv,cwd=work,env=getenv(work),stdout=f,stderr=subprocess.STDOUT,timeout=180,check=True)
    checked_size(log.lstat(),LOG)
def dependencies(dep,obj,src,expected,source,work):
    raw=read(dep,LOG);flat=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,rhs=flat.split(':',1);need(shlex.split(lhs)==[str(obj)],'exact dependency object target')
    paths=[Path(v).resolve(strict=True) for v in shlex.split(rhs)]
    need(source in paths and len(paths)==len(set(paths)),'exact source dependency and no duplicate')
    internal={};external={}
    for p in paths:
        if p.is_relative_to(src):
            n=p.relative_to(src).as_posix();h=blob(read(p,empty=True));need(expected.get(n)==h,'exact staged dependency blob');internal[n]=h
        else:
            need(str(p).startswith(('/usr/include/','/usr/lib/')),'permitted ordinary system dependency')
            external[str(p)]=sha(read(p,empty=True))
    return {'repo':internal,'system':external,'sha256':sha(raw)}
def elf(path,work):
    raw=read(path);head=command([READELF,'-h','-W','-l',path],work).decode('ascii');dyn=command([READELF,'-dW',path],work).decode('ascii')
    need('ELF64' in head and 'Advanced Micro Devices X86-64' in head and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',head) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in head,'exact ELF64 x86-64 PIE')
    stack=[r for r in head.splitlines() if r.strip().startswith('GNU_STACK')]
    need(len(stack)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stack[0]),'non-executable stack')
    need(not re.search(r'\((?:RPATH|RUNPATH)\)',dyn),'no RPATH/RUNPATH')
    needed=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dyn)
    allow={'libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'}
    need(set(needed)<=allow and len(set(needed))==len(needed) and {'libstdc++.so.6','libc.so.6'}<=set(needed),'bounded expected dependency names')
    return pin(raw),head,dyn,needed
PRODUCT={
    "src/storage/graph.hpp":"5949d5fc73387ff01f6ff5e1df09badc3da2e070",
    "src/storage/snapshot.cpp":"b094a589f6f11f46c5707581310c28a62c0a85d7",
    "src/storage/storage.cpp":"169db536a92587544fa3b9a9980175ec64a35dc4",
}
def role_flags(mode):
    need(type(mode) is int and mode in (0,1),"exact binary mode")
    return ["-D"+CONF["macro"]+"="+str(mode),"-O3","-DNDEBUG","-std=c++20","-pthread"]
def verify_role_argv(argv,mode):
    need([x for x in argv if x.startswith("-D")]==["-D"+CONF["macro"]+"="+str(mode),"-DNDEBUG"],"exact clean role macro inventory")
    need(not any("DSDM_FOCUSED_DIAGNOSTIC" in x or "DSDM_TINY_DISPATCH_DIAGNOSTIC" in x for x in argv),"no diagnostic flags")
def role(repo,commit,mode,phase,work,out):
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    for path,product_blob in PRODUCT.items():
        b=read(src/path);need(expected[path]==product_blob and blob(b)==product_blob and b"TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC" not in b and b"TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC" not in b,"exact clean product no diagnostics")
    need(not any("dsdm_focused_diagnostic" in p or "dsdm_tiny_dispatch_diagnostic" in p for p in expected),"no diagnostic helper/header")
    before=source_check(src,expected,dirs);build.mkdir()
    flags=role_flags(mode)
    recipes=[];log=out/'compiler.log';objects={}
    def compile(source,obj):
        d=Path(str(obj)+'.d')
        args=[GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(d),'-c',str(source),'-o',str(obj)]
        verify_role_argv(args,mode)
        record_compile(args,build,log,recipes)
        deps=dependencies(d,obj,src,expected,source,work)
        return {'file':obj.name,**pin(read(obj)),'dependencies':deps}
    for p in CORE:objects[p]=compile(src/p,build/(Path(p).name+'.o'))
    names=[build/objects[p]['file'] for p in CORE]
    archive=build/'libtriplebit_core.a'
    record_compile([AR,'qc',str(archive),*[str(p) for p in names]],build,log,recipes)
    record_compile([RANLIB,str(archive)],build,log,recipes)
    members=command([AR,'t',archive],build).decode('ascii').splitlines()
    need(members==[p.name for p in names] and len(set(members))==21,'ordered archive members')
    for p in names:need(command([AR,'p',archive,p.name],build)==read(p),'raw member equality')
    obj=build/'performance.o';entry=compile(src/CONF['helper'],obj);exe=build/'performance'
    link=[GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    record_compile(link,build,log,recipes)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name,'performance.o','performance.o.d','performance'},'exact compiler inventory')
    binary,head,dyn,needed=elf(exe,build)
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dyn)
    after=source_check(src,expected,dirs);need(after==before,'exact clean source pre/post')
    result={'phase':phase,'mode':mode,'clean_source':clean,'source_before':before,'source_after':after,'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result


BRANCH='validation/dsdm-tiny-current-dispatch-clean-static-20270101'
CODE='.github/benchmarks/dsdm-clean-performance'
WORKFLOW='.github/workflows/dsdm-tiny-current-dispatch-clean-static.yml'
GATE=CODE+'/SOURCE-GATE.json'
GATE_SHA='b36d8be63dfd0a933ea97377340bd448a74934be2b953e54f889114360107f84'
REVIEWED=CODE+'/reviewed-files.sha256'
PATHS=CODE+'/reviewed-paths.txt'
SOURCE_ADDS={CODE+'/'+n for n in ('fixture_oracle.py','EXPECTED-FIXTURES.json','performance.cpp','receive_performance.py','compile.py','SOURCE-GATE.json','clean_identity_gate.py','PRIOR-STATIC-PINS.json','reviewed-files.sha256','reviewed-paths.txt')}|{WORKFLOW}
ROLE_FILES={'libtriplebit_core.a','performance.o','performance','performance.o.d','elf-headers.txt','elf-dynamic.txt','compiler.log','role.json'}|{Path(p).name+'.o.d' for p in CORE}
TOP={'source.json','summary.json','SHA256SUMS'}
def unique_json(pairs):
    d={}
    for k,v in pairs:need(k not in d,'duplicate JSON field');d[k]=v
    return d
def parsed(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded strict JSON')
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(t):
        v=float(t);need(v==v and v not in (float('inf'),float('-inf')),'finite JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=unique_json,parse_constant=bad,parse_float=finite)
def event_projection(event,head):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('before')=='0'*40 and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+BRANCH and event.get('repository',{}).get('full_name')=='oeljeklaus-you/TripleBit','exact trusted first-created push')
    return {k:event[k] for k in ('ref','before','after','created','deleted','forced')}|{'repository':'oeljeklaus-you/TripleBit'}
def source_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='compile' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit','exact first compile-only job')
    event=event_projection(parsed(read(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head)
    need(git(repo,'show','-s','--format=%P','HEAD').decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE and git(repo,'status','--porcelain','--untracked-files=all')==b'','exact sole parent and clean checkout')
    paths=git(repo,'diff','--name-status','--no-renames',BASE,head).decode().splitlines()
    expected={'M\t'+p for p in PRODUCT}|{'A\t'+p for p in SOURCE_ADDS}
    need(set(paths)==expected and len(paths)==len(expected) and git(repo,'diff','--check',BASE,head)==b'','exact 3 clean product edits and 11 validation-only additions')
    base=git(repo,'ls-tree','-r',BASE,'.github/workflows');cur=git(repo,'ls-tree','-r',head,'.github/workflows')
    need(len(base.splitlines())==6 and base==b''.join(x+b'\n' for x in cur.splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'six inherited workflows unchanged')
    reviewed=read(repo/PATHS,LOG).decode().splitlines()
    need(reviewed==sorted(set(PRODUCT)|SOURCE_ADDS),'exact reviewed paths closure')
    checks={}
    for line in read(repo/REVIEWED,LOG).decode().splitlines():
        h,p=line.split('  ',1)
        need(re.fullmatch('[0-9a-f]{64}',h) and p in reviewed and p not in checks and sha(read(repo/p,MEMBER))==h,'exact reviewed source hash')
        checks[p]=h
    need(set(checks)==set(reviewed)-{REVIEWED,PATHS,WORKFLOW},'exact reviewed source hash closure')
    need(sha(read(repo/CODE/'PRIOR-STATIC-PINS.json',LOG))=='586d9af4a8d28efb16a4c10d5ffd725639c874bcd4d05314bfd722aefbebe8dc','exact prior clean static raw pins')
    rawgate=read(repo/GATE);need(sha(rawgate)==GATE_SHA,'exact gate bytes');gate=parsed(rawgate)
    need(gate['root_authority'] is None and gate['native'] is False and gate['data'] is False and gate['timing'] is False and gate['merge'] is False and gate['first_created']['root_external_review_required'] is True,'compile-only external authority gate')
    need(gate['focused_actual']['run']==53014563546 and gate['focused_actual']['independent_raw_1_sha256']=='87bb3d2407a260719d9ebe25c9ec1725a36fdf359272f3f8a0bc5e97de1124a9' and gate['focused_actual']['independent_raw_2_sha256']=='cc8b57a63e5864e23041a1b739bbd437f3e604385ee83123014b8e2b357787e9' and gate['stock']['raw_sha256']=='6317e7029e4437a76755517a31b0d9ca505f0d1d46cc804c22330416a8b94a6d','exact dual actual focused and stock hash-only receipts')
    need(gate['journal_case']=='HOLD_SEPARATE_FILE_WRITING_QUALIFICATION' and gate['prior_posting_underfloor_hold']==53006701065,'journal and prior underfloor remain HOLD')
    a=gate['anchor_parser'];need(gate['prior_v1_runtime_parser_hold']['status']=='HOLD_UNLAUNCHED_NO_PUBLIC_REF' and a['chunk_limit']==128 and a['workspace']==4194304 and a['max_conservative_charge']==778944<a['workspace'] and a['max_memory_stage_bytes']==7424<a['workspace'],'exact V1 parser HOLD and narrow V2 bound')
    for path,pin in a['source_sha256'].items():
        b=read(repo/path);need(sha(b)==pin and git(repo,'show',BASE+':'+path)==b,'exact original parser/ABI source pins')
    for path,pin in PRODUCT.items():need(blob(read(repo/path))==pin and b'TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC' not in read(repo/path) and b'TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC' not in read(repo/path),'clean product exact')
    cm=read(repo/'CMakeLists.txt');need(git(repo,'show',BASE+':CMakeLists.txt')==cm,'original CMake unchanged')
    found=re.search(rb'add_library\(triplebit_core\s+(.*?)\n\)',cm,re.S)
    need(found is not None and found.group(1).decode().split()==CORE and len(CORE)==21,'exact core inventory')
    return {'head':head,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'parent':BASE,'parent_tree':TREE,'event':event,'run_id':os.environ['GITHUB_RUN_ID'],'source_sha256':checks,'paths':reviewed,'gate_sha256':GATE_SHA,'scope':'tiny current dispatch clean matched compiler-only; no native, corpus or timing','macro':CONF['macro']}
def checked_tools():
    for path,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(path).resolve(strict=True)))==h,'exact fixed compiler/static tool/library bytes')
def verify_recipes(rec,mode,work):
    src=work/'source';build=work/'build';flags=role_flags(mode)
    expected=[]
    for p in CORE:
        obj=build/(Path(p).name+'.o')
        expected.append([GXX,'-I'+str(src/'include'),'-I'+str(src/'src'),*flags,'-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)])
    names=[build/(Path(p).name+'.o') for p in CORE];archive=build/'libtriplebit_core.a'
    expected.extend([[AR,'qc',str(archive),*[str(p) for p in names]],[RANLIB,str(archive)]])
    obj=build/'performance.o';exe=build/'performance'
    expected.append([GXX,'-I'+str(src/'include'),'-I'+str(src/'src'),*flags,'-MD','-MF',str(obj)+'.d','-c',str(src/CONF['helper']),'-o',str(obj)])
    expected.append([GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS])
    need(rec['recipes']==expected and len(expected)==25 and len([x for x in expected if '-c' in x])==22,'exact actual 21 core plus 1 helper compiler recipes, archive and link')
    for x in expected:
        if '-c' in x:verify_role_argv(x,mode)
def verify_role(root,label,mode,work):
    d=root/label
    need(stat.S_ISDIR(d.lstat().st_mode) and {p.name for p in d.iterdir()}==ROLE_FILES and len(ROLE_FILES)==29,'closed exact static role')
    rec=parsed(read(d/'role.json',LOG));need(type(rec['mode']) is int and rec['mode']==mode and rec['phase']=='compiler-only' and rec['clean_source']==rec['source_before']==rec['source_after'] and rec['clean_source']['leaves']==1502 and rec['clean_source']['dirs']==54,'exact clean role source inventory')
    verify_recipes(rec,mode,work)
    lines=read(d/'compiler.log',LOG).decode('utf-8','strict').splitlines()
    wanted=[shlex.join(x) for x in rec['recipes']]
    need([x for x in lines if x in wanted]==wanted and all(lines.count(x)==1 for x in wanted),'exact ordered compiler command log')
    arc=d/'libtriplebit_core.a';exe=d/'performance';obj=d/'performance.o'
    need(pin(read(arc))==rec['archive'] and pin(read(exe))==rec['binary'] and pin(read(obj))=={k:rec['entry'][k] for k in ('bytes','sha256')},'exact raw static artifacts')
    names=command([AR,'t',arc],d).decode().splitlines()
    need(names==[Path(p).name+'.o' for p in CORE] and set(rec['objects'])==set(CORE),'exact 21 ordered archive members')
    for path,name in zip(CORE,names):
        objpin=rec['objects'][path];need(objpin['file']==name and pin(command([AR,'p',arc,name],d))=={k:objpin[k] for k in ('bytes','sha256')},'exact raw archive member')
        need(sha(read(d/(name+'.d'),LOG))==objpin['dependencies']['sha256'],'exact raw dependency receipt')
    need(sha(read(d/'performance.o.d',LOG))==rec['entry']['dependencies']['sha256'],'exact raw helper dependency')
    e,h,dyn,needed=elf(exe,d);need(e==rec['binary'] and h.encode()==read(d/'elf-headers.txt',LOG) and dyn.encode()==read(d/'elf-dynamic.txt',LOG) and needed==rec['needed'],'exact independently reread ELF static receipts')
    return rec
def verify_pair(root,work):
    a,b=(verify_role(root,k,v,work) for k,v in (('off',0),('on',1)))
    need(a['clean_source']==b['clean_source'],'same source inventory')
    same=[p for p in CORE if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    need(len(same)==19 and set(CORE)-set(same)=={'src/storage/storage.cpp','src/storage/snapshot.cpp'},'exact 19 unchanged core object pins, two product implementation objects differ')
    need(read(root/'off'/'performance.o')==read(root/'on'/'performance.o') and a['entry']==b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'same raw clean no-hook helper, distinct product binaries only')
    for p in CORE:
        need(a['objects'][p]['dependencies']==b['objects'][p]['dependencies'],'identical exact repo/system dependencies across roles')
    return {'status':'PASS_MATCHED_COMPILER_ONLY','same_core':same,'changed_core':['src/storage/storage.cpp','src/storage/snapshot.cpp'],'same_helper':True,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'helper':{x:v['entry'][x] for x in ('bytes','sha256')},'raw_role':pin(read(root/k/'role.json',LOG))} for k,v in (('off',a),('on',b))},'native':False,'data':False,'timing':False,'runtime_authority':False}
def collect(root,with_checksums=False):
    need(stat.S_ISDIR(root.lstat().st_mode) and {x.name for x in root.iterdir()}==({'off','on','source.json','summary.json'}|({'SHA256SUMS'} if with_checksums else set())),'closed static root')
    files={}
    for label in ('off','on'):
        d=root/label;need(stat.S_ISDIR(d.lstat().st_mode) and {x.name for x in d.iterdir()}==ROLE_FILES,'closed exact role inventory')
        for p in d.iterdir():files[p.relative_to(root).as_posix()]=read(p,LOG if p.name.endswith(('.d','.txt','.log','.json')) else MEMBER)
    for name in ('source.json','summary.json')+ (('SHA256SUMS',) if with_checksums else ()):
        files[name]=read(root/name,LOG)
    need(len(files)==(61 if with_checksums else 60) and sum(map(len,files.values()))<=TOTAL,'exact 61 static leaves and bounded total')
    return files
def verify_closed(root,work,source,repo):
    files=collect(root,True)
    check=''.join(sha(files[n])+'  '+n+'\n' for n in sorted(files) if n!='SHA256SUMS').encode()
    need(files['SHA256SUMS']==check and clean_identity_gate.canon(parsed(files['source.json']))==clean_identity_gate.canon(source),'exact full checksum/source receipt')
    summary=verify_pair(root,work);need(clean_identity_gate.canon(parsed(files['summary.json']))==clean_identity_gate.canon(summary),'exact independent matched static summary')
    prior=read(repo/CODE/'PRIOR-STATIC-PINS.json',LOG)
    need(sha(prior)=='586d9af4a8d28efb16a4c10d5ffd725639c874bcd4d05314bfd722aefbebe8dc','exact prior actual static pins')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',source['head']))
    canon=b''.join(('100644 '+expected[p]+'\t'+p+'\0').encode() for p in sorted(expected))
    expected_source={'leaves':len(expected),'dirs':len(dirs),'digest':sha(canon)}
    need(clean_identity_gate.verify_packet(files,parsed(prior),expected_source,source)['status']=='PURE_OR_FUTURE_RAW_CLEAN_IDENTITY_ONLY','exact OFF prior identity and isolated ON snapshot')
    return summary
def selftest():
    import ast,symtable
    own=read(Path(__file__).resolve(),LOG).decode('utf-8','strict')
    symbols=symtable.symtable(own,'compile.py','exec')
    role_scope=next(s for s in symbols.get_children() if s.get_name()=='role')
    compile_scope=next(s for s in role_scope.get_children() if s.get_name()=='compile')
    need(role_scope.lookup('pin').is_global() and compile_scope.lookup('pin').is_global() and callable(pin),'role/nested compile use callable global receipt pin')
    tree=ast.parse(own)
    role_ast=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='role')
    product_loop=next(n for n in role_ast.body if isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and isinstance(n.iter.func,ast.Attribute) and isinstance(n.iter.func.value,ast.Name) and n.iter.func.value.id=='PRODUCT')
    nested=next(n for n in role_ast.body if isinstance(n,ast.FunctionDef) and n.name=='compile')
    need(isinstance(nested.body[-1],ast.Return),'exact nested receipt return')
    # Replay real binding and return AST without compiler, filesystem, or subprocess.
    mock=ast.parse("def mock_role():\n    for _ in PRODUCT.items(): pass\n    def receipt(): return None\n    return receipt()\n")
    outer=mock.body[0]
    loop,inner,_=outer.body
    loop.target,loop.iter=product_loop.target,product_loop.iter
    inner.body=[nested.body[-1]]
    fake=type('PureObject',(),{'name':'fake.o'})()
    scope={'PRODUCT':PRODUCT,'obj':fake,'deps':{'pure':True},'read':lambda p:b'object','pin':pin}
    exec(compile(ast.fix_missing_locations(mock),'pure-receipt-scope','exec'),scope)
    need(scope['mock_role']()=={'file':'fake.o',**pin(b'object'),'dependencies':{'pure':True}},'actual nested receipt expression callable, pure mock')
    head='1'*40;event={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH,'repository':{'full_name':'oeljeklaus-you/TripleBit'}}
    event_projection(event,head)
    for k,v in [('created',1),('created',False),('deleted',0),('forced',True),('before','1'*40),('after','2'*40),('ref','refs/heads/main'),('repository',{})]:
        try:event_projection({**event,k:v},head)
        except ValueError:continue
        raise AssertionError('bad event admitted')
    for bad in (b'{"created":true,"created":false}',b'{"nested":{"x":0,"\\u0078":1}}',b'{"x":NaN}',b'{"x":Infinity}',b'{"x":1e9999}',b'{"x":"\xff"}',b' '*LOG+b'{}'):
        try:parsed(bad)
        except ValueError:continue
        raise AssertionError('invalid JSON admitted')
    for mode in (0,1):
        flags=role_flags(mode);verify_role_argv(flags,mode)
        for bad in (flags+['-DTRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC=1'],flags+['-DTRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC=1'],flags+['-DEXTRA'],[x for x in flags if x!='-DNDEBUG']):
            try:verify_role_argv(bad,mode)
            except ValueError:continue
            raise AssertionError('bad clean flags admitted')
    need(len(ROLE_FILES)==29,'exact static inventory')
    print('PURE_SOURCE_MODELS_ONLY: 8 event and 7 strict JSON rejects, two role positives/eight macro rejects, exact callable pin lexical and mocked receipt, 61 static leaves; no compiler or native')
def main():
    need(sys.argv[1:] in ([],['--artifact-gate']),'exact compiler-only argv')
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve(strict=True);temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    source=source_identity(repo);checked_tools()
    work=temp/'dsdm-clean-performance-compiler-work';out=temp/'dsdm-clean-performance-static'
    if sys.argv[1:]:
        need(not work.exists(),'closed compiler scratch already removed')
        print(json.dumps(verify_closed(out,work,source,repo),sort_keys=True));return
    need(not work.exists() and not out.exists(),'fresh exact compiler output paths')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for key,mode in (('off',0),('on',1)):
        (out/key).mkdir(mode=0o700);role(repo,source['head'],mode,'compiler-only',work,out/key)
    summary=verify_pair(out,work);checked_tools();need(source_identity(repo)==source,'exact post source')
    need(not list(work.iterdir()),'exact compiler scratch cleanup');work.rmdir()
    (out/'source.json').write_text(json.dumps(source,sort_keys=True,separators=(',',':'))+'\n')
    (out/'summary.json').write_text(json.dumps(summary,sort_keys=True,separators=(',',':'))+'\n')
    files=collect(out);(out/'SHA256SUMS').write_text(''.join(sha(files[n])+'  '+n+'\n' for n in sorted(files)))
    print(json.dumps(verify_closed(out,work,source,repo),sort_keys=True))
if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    else:main()
