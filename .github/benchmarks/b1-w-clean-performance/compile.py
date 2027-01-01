"""B1 dual-posting W clean same-job matched compiler-only prospective final source. No helper execution."""
if not __debug__:raise SystemExit("optimized Python prohibited")
import hashlib,io,json,os,re,shlex,stat,struct,subprocess,sys,tarfile
from pathlib import Path
CONF={"S2":"TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY","MCS":"TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK","B1":"TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION","DUAL":"TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES"}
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
    hard_authority()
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

CODE='.github/benchmarks/b1-w-clean-performance'
BRANCH='validation/b1-dual-posting-w-clean-matched-compile-20270101'
SNAPSHOT='src/storage/snapshot.cpp'
PRODUCT={"src/storage/graph.hpp":{"bytes":14888,"sha256":"deaceb42b11d9edb6db05cf31be1fc2911d19a7176f44d8760f5cfe72562ec04","git_blob":"488e78671e6299ceaba91da4acb1c0681397a013"},"src/storage/storage.cpp":{"bytes":50064,"sha256":"a4ac5e96d6c650cca4d7e61733b218bf55da42d2e146dcbee112b36bdf7c06a9","git_blob":"62eb1763c8d2aa5731c4785e005d098bcf146e26"},"src/storage/snapshot.cpp":{"bytes":495023,"sha256":"52ff8435b20f5aa565b2a468439beef3509591ad39e9a4741372aea779b419d3","git_blob":"319229d17c9ee8af1057aa4f1a7c545bbfe276cf"}}
CLEAN=PRODUCT[SNAPSHOT]
EXPECTED_CHANGED=["src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/storage/storage.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp"]
HARD_GATE=CODE+'/HARD-GATE.json'
GATE_SHA='3e46ef0eab5836ccc1147daf4228822a4515c49054f58fa13b85c6be01bf37d3'
REVIEWED=CODE+'/reviewed-files.sha256'
PATHS=CODE+'/reviewed-paths.txt'
WORKFLOW='.github/workflows/b1-w-clean-matched-compile-only.yml'
ADDS={CODE+'/'+n for n in ('fixture_oracle.py','EXPECTED-FIXTURES.json','performance_common.hpp','performance_wa.cpp','performance_wb.cpp','receive_performance.py','compile.py','HARD-GATE.json','reviewed-files.sha256','reviewed-paths.txt')}|{WORKFLOW}
ROLES=('off','on')
HELPERS=('performance_wa','performance_wb')
WORKNAME='mandatory-s2-combination-work'
OUTNAME='b1-w-clean-static'
ROLE_FILES={'libtriplebit_core.a','compiler.log','role.json','performance_wa.o','performance_wa','performance_wa.o.d','performance_wa-elf-headers.txt','performance_wa-elf-dynamic.txt','performance_wb.o','performance_wb','performance_wb.o.d','performance_wb-elf-headers.txt','performance_wb-elf-dynamic.txt'}|{Path(p).name+'.o.d' for p in CORE}
TOP={'source.json','summary.json','SHA256SUMS'}
def hard_authority():
    # Root exact first-created authority is external; this local gate confines every compiler entry.
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='compile' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit','exact compiler-only entry scope')
def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def typed_equal(a,b):
    return canon(a)==canon(b)
def strict_pin(v):
    need(type(v) is dict and set(v)=={'bytes','sha256'} and type(v['bytes']) is int and 0<v['bytes']<=MEMBER and type(v['sha256']) is str and re.fullmatch('[0-9a-f]{64}',v['sha256']) is not None,'exact positive integer byte pin and lowercase SHA256')
    return v
def same_pin(*values):
    need(len(values)>=2,'pin comparison operands')
    first=strict_pin(values[0])
    return all(typed_equal(first,strict_pin(v)) for v in values[1:])
def strict_inventory(v):
    need(type(v) is dict and set(v)=={'leaves','dirs','digest'} and type(v['leaves']) is int and v['leaves']>0 and type(v['dirs']) is int and v['dirs']>0 and type(v['digest']) is str and re.fullmatch('[0-9a-f]{64}',v['digest']) is not None,'exact typed positive source inventory')
    return v
def parsed(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded strict JSON')
    def pairs(seq):
        d={}
        for k,v in seq:need(k not in d,'duplicate JSON key');d[k]=v
        return d
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(s):
        v=float(s);need(v==v and v not in (float('inf'),float('-inf')),'finite JSON');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def exact_src(raw,want):
    return type(raw) is bytes and same_pin(pin(raw),{k:want[k] for k in ('bytes','sha256')}) and blob(raw)==want['git_blob']
def projection(expected,role):
    need(type(expected) is dict and role in ROLES and all(expected.get(p)==v['git_blob'] for p,v in PRODUCT.items()),'exact same clean dual posting product')
    return expected.copy()
def inventory_receipt(expected,dirs):
    canon_bytes=b''.join(('100644 '+expected[p]+'\t'+p+'\0').encode() for p in sorted(expected))
    return {'leaves':len(expected),'dirs':len(dirs),'digest':sha(canon_bytes)}
def role_flags(role):
    need(role in ROLES,'exact B1 role')
    return ['-D'+CONF['S2']+'=1','-D'+CONF['MCS']+'=0','-D'+CONF['B1']+'=1']+(['-D'+CONF['DUAL']+'=1'] if role=='on' else [])+['-O3','-DNDEBUG','-std=c++20','-pthread']
def verify_role_argv(argv,role):
    need([x for x in argv if x.startswith('-D')]==[x for x in role_flags(role) if x.startswith('-D')],'exact fixed S2/B1 on MCS off, dual posting presence only')
def expected_recipes(work,role):
    src=work/'source';build=work/'build';flags=role_flags(role);args=[]
    for p in CORE:
        o=build/(Path(p).name+'.o')
        args.append([GXX,'-I'+str(src/'include'),'-I'+str(src/'src'),*flags,'-MD','-MF',str(o)+'.d','-c',str(src/p),'-o',str(o)])
    names=[build/(Path(p).name+'.o') for p in CORE];arc=build/'libtriplebit_core.a'
    args.extend([[AR,'qc',str(arc),*[str(p) for p in names]],[RANLIB,str(arc)]])
    for label in HELPERS:
        o=build/(label+'.o');exe=build/label
        args.append([GXX,'-I'+str(src/'include'),'-I'+str(src/'src'),*flags,'-MD','-MF',str(o)+'.d','-c',str(src/CODE/(label+'.cpp')),'-o',str(o)])
        args.append([GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(o),'-o',str(exe),str(arc),*LIBS])
    need(len(args)==27 and sum('-c' in a for a in args)==23,'exact both-helper compiler recipes')
    for a in args:
        if '-c' in a:verify_role_argv(a,role)
    return args
def checked_tools():
    for path,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(path).resolve(strict=True)))==h,'exact compiler/static tools/libraries')
def event_projection(event,head,branch):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('before')=='0'*40 and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+branch and type(event.get('repository')) is dict and event['repository'].get('full_name')=='oeljeklaus-you/TripleBit','exact first-created event')
    return {k:event[k] for k in ('ref','before','after','created','deleted','forced')}|{'repository':'oeljeklaus-you/TripleBit'}
def source_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='compile' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit','exact first compiler-only job')
    need(re.fullmatch('[1-9][0-9]*',os.environ.get('GITHUB_RUN_ID','')) and os.environ.get('RUNNER_TEMP')=='/home/runner/work/_temp','exact workflow run and absolute compiler staging root')
    event=event_projection(parsed(read(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head,BRANCH)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE and git(repo,'status','--porcelain','--untracked-files=all')==b'','sole parent and exact clean checkout')
    pathset=git(repo,'diff','--name-status','--no-renames',BASE,head).decode().splitlines()
    changes={'A\t'+p for p in ADDS}|{'M\t'+p for p in PRODUCT}
    need(len(pathset)==len(changes) and set(pathset)==changes and git(repo,'diff','--check',BASE,head)==b'','exact compiler-only source path scope and three reviewed product paths')
    old_w=git(repo,'ls-tree','-r',BASE,'.github/workflows');new_w=git(repo,'ls-tree','-r',head,'.github/workflows')
    need(old_w==b''.join(x+b'\n' for x in new_w.splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())) and len(old_w.split(b'\n'))==7 and len(new_w.split(b'\n'))==8,'six inherited workflows exact, sole added compiler-only workflow')
    raw_paths=read(repo/PATHS,LOG);need(raw_paths.endswith(b'\n'),'complete literal reviewed paths')
    reviewed=raw_paths.decode().split('\n')[:-1];need(reviewed==sorted(ADDS|set(PRODUCT)),'exact reviewed path set')
    checks={}
    raw_reviewed=read(repo/REVIEWED,LOG);need(raw_reviewed.endswith(b'\n'),'complete literal reviewed hashes')
    for line in raw_reviewed.decode().split('\n')[:-1]:
        h,p=line.split('  ',1);need(re.fullmatch('[0-9a-f]{64}',h) and p not in checks and p in reviewed and sha(read(repo/p))==h,'exact source hash');checks[p]=h
    need(set(checks)==set(reviewed)-{REVIEWED,PATHS},'closed reviewed hashes')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',head))
    need(all(exact_src(read(repo/p),v) for p,v in PRODUCT.items()),'exact clean three-path dual posting product without diagnostic hooks')
    cm=read(repo/'CMakeLists.txt');need(git(repo,'show',BASE+':CMakeLists.txt')==cm,'unchanged CMake')
    found=re.search(rb'add_library\(triplebit_core\s+(.*?)\n\)',cm,re.S)
    need(found is not None and found.group(1).decode().split()==CORE,'exact 21 core source order')
    gate_raw=read(repo/HARD_GATE,LOG);need(sha(gate_raw)==GATE_SHA,'exact independent prior raw and stock gate')
    hard=parsed(gate_raw)
    need(hard['status']=='PROSPECTIVE_FINAL_COMPILER_ONLY_SOURCE' and hard['external_root_approval'] is None and hard['final_source_dual_review'] is None and hard['current_focused_ordinary_stock'] is None and all(hard[k] is False for k in ('native','data','timing','merge','performance_claim')),'exact separately authorized compiler-only scope')
    need(canon(hard['scope'])==canon({'roles':list(ROLES),'S2':1,'MCS':0,'B1':1,'dual_off':'absent','dual_on':1,'core_each':21,'helper_each':2,'recipes_each':27,'raw_members':71,'total_cap':TOTAL,'compiler_only':True}) and canon(hard['expected_changed_core'])==canon(EXPECTED_CHANGED),'exact clean matched compiler-only closure')
    need(type(hard['prior']) is list and len(hard['prior'])==8 and all(type(x) is dict and set(x)=={'label','bytes','sha256'} and type(x['label']) is str and strict_pin({k:x[k] for k in ('bytes','sha256')}) for x in hard['prior']),'exact closed prior proof pins')
    return {'head':head,'tree':git(repo,'rev-parse',head+'^{tree}').decode().strip(),'parent':BASE,'parent_tree':TREE,'event':event,'run_id':os.environ['GITHUB_RUN_ID'],'source_sha256':checks,'paths':reviewed,'role_projections':{k:inventory_receipt(projection(expected,k),dirs) for k in ROLES},'scope':'same-job B1 dual posting OFF/ON with B1 and S2 fixed1 MCS0 compiler-only, no runtime','macros':CONF,'gate_sha256':GATE_SHA}
def role(repo,head,role_name,work,out):
    hard_authority()
    need(source_identity(repo)['head']==head,'exact scoped first-push source before each compiler role')
    checked_tools()
    need(role_name in ROLES,'exact external role')
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh exact shared absolute paths')
    canonical,dirs=inventory(git(repo,'ls-tree','-r','-z',head));stage(repo,head,src,canonical,dirs)
    expected=projection(canonical,role_name)
    need(all(exact_src(read(src/p),v) for p,v in PRODUCT.items()),'exact same clean three-path product both roles')
    before=source_check(src,expected,dirs);need(typed_equal(strict_inventory(before),strict_inventory(inventory_receipt(expected,dirs))),'exact projected full source bytes')
    build.mkdir();recipes=[];log=out/'compiler.log';objects={}
    all_recipes=expected_recipes(work,role_name)
    def compile(source,obj,argv):
        record_compile(argv,build,log,recipes)
        dep=Path(str(obj)+'.d');deps=dependencies(dep,obj,src,expected,source,work)
        return {'file':obj.name,**pin(read(obj)),'dependencies':deps}
    for i,p in enumerate(CORE):objects[p]=compile(src/p,build/(Path(p).name+'.o'),all_recipes[i])
    arc=build/'libtriplebit_core.a'
    for a in all_recipes[21:23]:record_compile(a,build,log,recipes)
    names=[build/(Path(p).name+'.o') for p in CORE]
    need(command([AR,'t',arc],build).decode('ascii').splitlines()==[p.name for p in names],'exact ordered core archive')
    for p in names:need(command([AR,'p',arc,p.name],build)==read(p),'exact raw archive member')
    entries={}
    for i,key in enumerate(HELPERS):
        obj=build/(key+'.o');exe=build/key
        entry=compile(src/CODE/(key+'.cpp'),obj,all_recipes[23+2*i])
        record_compile(all_recipes[24+2*i],build,log,recipes)
        binary,head_text,dyn,needed=elf(exe,build)
        entries[key]={'entry':entry,'binary':binary,'needed':needed}
        hname=key+'-elf-headers.txt'
        dname=key+'-elf-dynamic.txt'
        (out/hname).write_text(head_text);(out/dname).write_text(dyn)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{arc.name}|{n+s for n in HELPERS for s in ('.o','.o.d','')},'exact compiler inventory')
    for p in [arc,*[Path(str(v)+'.d') for v in names],*[build/(n+s) for n in HELPERS for s in ('.o','.o.d','')]]:(out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    after=source_check(src,expected,dirs);need(typed_equal(strict_inventory(after),strict_inventory(before)) and typed_equal(recipes,all_recipes),'exact same role source before/after and 27 commands')
    result={'phase':'compiler-only','role':role_name,'mode':int(role_name=='on'),'clean_source':before,'source_before':before,'source_after':after,'snapshot_blob':expected[SNAPSHOT],'objects':objects,'archive':pin(read(arc)),'entries':entries,'recipes':recipes}
    (out/'role.json').write_bytes(canon(result)+b'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
def archive(raw):
    need(type(raw) is bytes and 8<len(raw)<=MEMBER and raw[:8]==b'!<arch>\n','exact ar magic')
    i=8;strings=None;symbols=False;out={}
    while i<len(raw):
        need(i+60<=len(raw),'bounded ar header')
        h=raw[i:i+60];need(h[58:60]==b'`\n' and h[48:58].strip().isdigit(),'canonical ar header')
        n=int(h[48:58]);end=i+60+n;need(n>0 and end+n%2<=len(raw) and (not n%2 or raw[end:end+1]==b'\n'),'bounded ar member')
        key=h[:16].decode('ascii').strip();b=raw[i+60:end];i=end+n%2
        if key=='/':
            need(not symbols and not out and strings is None,'one first symbol table');symbols=True;continue
        if key=='//':
            need(symbols and strings is None and not out,'one long-name table');strings=b;continue
        if key.startswith('/'):
            need(strings is not None and key[1:].isdigit(),'valid long filename reference')
            a=int(key[1:]);z=strings.find(b'/\n',a)
            need(0<=a<z and (a==0 or strings[a-2:a]==b'/\n'),'bounded exact long name start');key=strings[a:z].decode('ascii')
        else:
            need(key.endswith('/'),'short ar name');key=key[:-1]
        need(key not in out and re.fullmatch('[A-Za-z0-9_]+\\.cpp\\.o',key) is not None,'unique ordinary archive object')
        out[key]=b
    need(i==len(raw) and symbols and len(out)==21,'closed archive');return out

def raw_elf(b):
    need(type(b) is bytes and 64<=len(b)<=MEMBER and b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',b,16)==(3,62),'exact bounded Linux x86-64 PIE')
    phoff=struct.unpack_from('<Q',b,32)[0];ents,num=struct.unpack_from('<HH',b,54)
    need(ents==56 and 0<num and phoff+ents*num<=len(b),'exact bounded ELF program header table')
    interp=[];stack=[];loads=[]
    for j in range(num):
        kind,flags,offset,_,_,size,_,_=struct.unpack_from('<IIQQQQQQ',b,phoff+j*56)
        need(offset+size<=len(b),'bounded ELF segment')
        if kind==3:interp.append(b[offset:offset+size])
        if kind==0x6474e551:stack.append(flags)
        if kind==1:loads.append(flags)
    need(interp==[b'/lib64/ld-linux-x86-64.so.2\0'] and stack==[6] and loads and all((v&3)!=3 for v in loads),'exact interpreter, NX and no writable-executable segment')
    return pin(b)
def core_pin(v):return strict_pin({k:v[k] for k in ('bytes','sha256')})
def verify_depfile_receipt(dep,object_name,source_path,work,expected,receipt):
    src=work/'source';build=work/'build'
    need(type(receipt) is dict and set(receipt)=={'repo','system','sha256'} and receipt['sha256']==sha(dep),'exact dependency receipt schema')
    lhs,rhs=dep.decode('utf-8','strict').replace('\\\n',' ').split(':',1)
    need(shlex.split(lhs)==[str(build/object_name)],'exact actual dependency target')
    raw_paths=shlex.split(rhs);resolved=[]
    for value in raw_paths:
        p=Path(os.path.normpath(value));need(p.is_absolute(),'exact absolute compiler dependency path')
        if p.is_relative_to(src):resolved.append(p)
        else:resolved.append(p.resolve(strict=True))
    need(src/source_path in resolved and len(set(resolved))==len(resolved),'exact source dependency and no duplicate')
    internal={};external={}
    for p in resolved:
        if p.is_relative_to(src):
            n=p.relative_to(src).as_posix();need(n in expected,'exact projected dependency path in source inventory')
            internal[n]=expected[n]
        else:
            need(str(p).startswith(('/usr/include/','/usr/lib/')),'ordinary fixed system dependency')
            external[str(p)]=sha(read(p,empty=True))
    need(canon(receipt)==canon({'repo':internal,'system':external,'sha256':sha(dep)}),'exact independent raw repo/system dependency projection')
    return True
def verify_role(root,label,work,source,canonical,dirs):
    d=root/label;need(label in ROLES and stat.S_ISDIR(d.lstat().st_mode) and len(ROLE_FILES)==34 and {p.name for p in d.iterdir()}==ROLE_FILES,'exact closed static role')
    rec=parsed(read(d/'role.json',LOG))
    need(type(rec) is dict and set(rec)=={'phase','role','mode','clean_source','source_before','source_after','snapshot_blob','objects','archive','entries','recipes'} and rec['phase']=='compiler-only' and rec['role']==label and type(rec['mode']) is int and rec['mode']==int(label=='on'),'exact B1 role static receipt')
    want=source['role_projections'][label];expected=projection(canonical,label)
    need(typed_equal(strict_inventory(want),strict_inventory(inventory_receipt(expected,dirs))),'independently reconstruct exact role inventory receipt')
    need(canon(strict_inventory(rec['clean_source']))==canon(strict_inventory(rec['source_before']))==canon(strict_inventory(rec['source_after']))==canon(want) and rec['snapshot_blob']==CLEAN['git_blob'],'exact unchanged role source receipts')
    recipes=expected_recipes(work,label)
    need(typed_equal(rec['recipes'],recipes),'exact 27 role-specific recipes')
    raw_log=read(d/'compiler.log',LOG);need(raw_log.endswith(b'\n') and b'\r' not in raw_log,'exact terminated literal LF compiler log')
    lines=raw_log.decode('utf-8','strict').split('\n')[:-1];wanted=[shlex.join(a) for a in recipes]
    need([x for x in lines if x.lstrip(' \t').startswith((GXX,AR,RANLIB))]==wanted,'exact ordered complete fixed-tool compiler command log')
    need(all(not any(ord(c)<32 and c!='\t' or ord(c) in (0x85,0x2028,0x2029) for c in x) for x in lines),'no alternate command line separators')
    arc=read(d/'libtriplebit_core.a');raw=archive(arc)
    need(same_pin(rec['archive'],pin(arc)) and list(raw)==[Path(p).name+'.o' for p in CORE] and set(rec['objects'])==set(CORE),'exact archived ordered 21 core members')
    for p,v in rec['objects'].items():
        name=Path(p).name+'.o'
        need(type(v) is dict and set(v)=={'file','bytes','sha256','dependencies'} and v['file']==name,'exact core object schema')
        need(same_pin(core_pin(v),pin(raw[name])),'exact raw archived core bytes')
        deps=read(d/(name+'.d'),LOG)
        verify_depfile_receipt(deps,name,p,work,expected,v['dependencies'])
        need(v['dependencies']['sha256']==sha(deps),'exact raw dependency')
    need(set(rec['entries'])==set(HELPERS),'exact two helper records')
    for k,v in rec['entries'].items():
        need(type(v) is dict and set(v)=={'entry','binary','needed'} and type(v['entry']) is dict and set(v['entry'])=={'file','bytes','sha256','dependencies'} and v['entry']['file']==k+'.o','exact helper receipt')
        o=read(d/(k+'.o'));deps=read(d/(k+'.o.d'),LOG)
        need(same_pin(core_pin(v['entry']),pin(o)) and v['entry']['dependencies']['sha256']==sha(deps),'exact raw helper object and depfile')
        verify_depfile_receipt(deps,k+'.o',CODE+'/'+k+'.cpp',work,expected,v['entry']['dependencies'])
        exe=d/k
        pin_exe,head_text,dyn,needed=elf(exe,d)
        hname=k+'-elf-headers.txt'
        dname=k+'-elf-dynamic.txt'
        need(same_pin(pin_exe,v['binary'],raw_elf(read(exe))) and typed_equal(needed,v['needed']) and head_text.encode()==read(d/hname,LOG) and dyn.encode()==read(d/dname,LOG),'exact independent raw ELF static inspection')
    return rec
def collect(root,checksums):
    need(stat.S_ISDIR(root.lstat().st_mode) and {p.name for p in root.iterdir()}==set(ROLES)|(TOP if checksums else TOP-{'SHA256SUMS'}),'closed static raw root')
    files={}
    for k in ROLES:
        d=root/k;need(stat.S_ISDIR(d.lstat().st_mode) and {p.name for p in d.iterdir()}==ROLE_FILES,'closed exact static role inventory')
        for p in d.iterdir():files[p.relative_to(root).as_posix()]=read(p,LOG if p.name.endswith(('.d','.txt','.log','.json')) else MEMBER)
    for n in TOP if checksums else TOP-{'SHA256SUMS'}:files[n]=read(root/n,LOG)
    need(len(files)==(71 if checksums else 70) and sum(map(len,files.values()))<=TOTAL,'exact 71 static leaves bounded original aggregate')
    return files
def verify_pair(root,work,source,repo):
    canonical,dirs=inventory(git(repo,'ls-tree','-r','-z',source['head']))
    a,b=(verify_role(root,k,work,source,canonical,dirs) for k in ROLES)
    need(typed_equal(strict_inventory(a['clean_source']),strict_inventory(b['clean_source'])) and a['snapshot_blob']==b['snapshot_blob']==CLEAN['git_blob'],'exact same source both roles')
    need(typed_equal(a['recipes'],[[x for x in y if x!='-D'+CONF['DUAL']+'=1'] for y in b['recipes']]),'only extra dual posting macro on all 23 compile recipes')
    same=[p for p in CORE if same_pin(core_pin(a['objects'][p]),core_pin(b['objects'][p]))]
    need(set(CORE)-set(same)==set(EXPECTED_CHANGED) and len(same)==14 and not same_pin(a['archive'],b['archive']),'exact seven clean Graph-dependent core changes')
    need({p for p in CORE if 'src/storage/graph.hpp' in a['objects'][p]['dependencies']['repo']}==set(EXPECTED_CHANGED) and {p for p in CORE if 'src/storage/graph.hpp' in b['objects'][p]['dependencies']['repo']}==set(EXPECTED_CHANGED),'independently closed actual Graph header dependency partition')
    for p in CORE:
        n=Path(p).name+'.o.d'
        need(typed_equal(a['objects'][p]['dependencies'],b['objects'][p]['dependencies']) and read(root/'off'/n,LOG)==read(root/'on'/n,LOG),'same raw core dependencies across roles')
    for k in HELPERS:
        av,bv=a['entries'][k],b['entries'][k]
        need(typed_equal(av['entry'],bv['entry']) and read(root/'off'/(k+'.o'))==read(root/'on'/(k+'.o')) and read(root/'off'/(k+'.o.d'),LOG)==read(root/'on'/(k+'.o.d'),LOG) and not same_pin(av['binary'],bv['binary']) and typed_equal(av['needed'],bv['needed']),'exact common role-neutral helper bytes/deps and distinct linked product ELF')
    return {'status':'PASS_B1_DUAL_POSTING_W_CLEAN_MATCHED_COMPILER_ONLY','roles':{name:{'source':v['clean_source'],'archive':v['archive'],'entries':v['entries'],'raw_role':pin(read(root/name/'role.json',LOG))} for name,v in zip(ROLES,(a,b))},'same_core':same,'changed_core':EXPECTED_CHANGED,'same_helpers':list(HELPERS),'native':False,'data':False,'timing':False,'runtime_authority':False}
def verify_closed(root,work,source,repo):
    f=collect(root,True)
    need(f['SHA256SUMS']==''.join(sha(f[n])+'  '+n+'\n' for n in sorted(f) if n!='SHA256SUMS').encode() and canon(parsed(f['source.json']))==canon(source),'exact full checksum/source receipt')
    summary=verify_pair(root,work,source,repo);need(canon(parsed(f['summary.json']))==canon(summary),'exact closed actual matched static summary')
    return summary
def main():
    hard_authority()
    need(sys.argv[1:] in ([],['--artifact-gate']),'compiler only')
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve(strict=True);temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    source=source_identity(repo);checked_tools()
    work=temp/WORKNAME;out=temp/OUTNAME
    if sys.argv[1:]:
        need(not work.exists(),'closed compiler scratch removed')
        print(canon(verify_closed(out,work,source,repo)).decode());return
    need(not work.exists() and not out.exists(),'fresh exact compiler paths')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for name in ROLES:
        (out/name).mkdir(mode=0o700);role(repo,source['head'],name,work,out/name)
    summary=verify_pair(out,work,source,repo);checked_tools()
    need(typed_equal(source_identity(repo),source) and not list(work.iterdir()),'exact source and scratch closure');work.rmdir()
    (out/'source.json').write_bytes(canon(source)+b'\n');(out/'summary.json').write_bytes(canon(summary)+b'\n')
    f=collect(out,False);(out/'SHA256SUMS').write_text(''.join(sha(f[n])+'  '+n+'\n' for n in sorted(f)))
    print(canon(verify_closed(out,work,source,repo)).decode())
if __name__=='__main__':main()
