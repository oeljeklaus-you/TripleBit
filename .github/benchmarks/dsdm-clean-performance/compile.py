"""Conditional exact same-job DSDM ON/ON compiler-only gate. No helper execution."""
if not __debug__:raise SystemExit("optimized Python prohibited")
import hashlib,io,json,os,re,shlex,stat,struct,subprocess,sys,tarfile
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

CODE='.github/benchmarks/dsdm-clean-performance'
BRANCH='validation/dsdm-tiny-on-on-matched-compile-20270101'
SNAPSHOT='src/storage/snapshot.cpp'
OLD={'bytes':494215,'sha256':'f9f3c212b5ded6596b7543dae03cbb4a3a71e5ed193ef32e06cc81d966c9b313','git_blob':'c26719c499c2b25b27e875e82bc81254622372d6'}
NEW={'bytes':494297,'sha256':'b781df09135f3dad753fc2df8f686c679817bd5c1dd805abeb8c1c9a8ccd702e','git_blob':'b094a589f6f11f46c5707581310c28a62c0a85d7'}
LINE=b'            if (next->size() < 4096) return next->apply_changes(triples, action);\n'
ANCHOR=b'            return next->apply_stage_changes(triples, action);\n'
PRODUCT={'src/storage/graph.hpp':'5949d5fc73387ff01f6ff5e1df09badc3da2e070','src/storage/storage.cpp':'169db536a92587544fa3b9a9980175ec64a35dc4',SNAPSHOT:NEW['git_blob']}
STATIC_PINS=CODE+'/PRIOR-STATIC-PINS.json'
STATIC_SHA='586d9af4a8d28efb16a4c10d5ffd725639c874bcd4d05314bfd722aefbebe8dc'
HARD_GATE=CODE+'/HARD-GATE.json'
GATE_SHA='5866070b37fb4119d3c455810249be70b865efb19baff4adb4b4e79f5c722c7d'
WORKFLOW='.github/workflows/dsdm-tiny-on-on-matched-compile.yml'
REVIEWED=CODE+'/reviewed-files.sha256'
PATHS=CODE+'/reviewed-paths.txt'
ADDS={CODE+'/'+n for n in ('performance.cpp','fixture_oracle.py','EXPECTED-FIXTURES.json','receive_performance.py','holdout.cpp','holdout_oracle.py','EXPECTED-HOLDOUTS.json','compile.py','PRIOR-STATIC-PINS.json','HARD-GATE.json','reviewed-files.sha256','reviewed-paths.txt')}|{WORKFLOW}
ROLES=('baseline','candidate')
HELPERS=('performance','holdout')
WORKNAME='dsdm-clean-performance-compiler-work'
OUTNAME='dsdm-tiny-on-on-static'
ACTUAL_A={'archive':{'bytes':5386628,'sha256':'0b10b18f984d5ded31b9208969009e302dd6c3b9c2003226b244b265da2c8470'},'binary':{'bytes':2852672,'sha256':'c93d2f934ec0c7d2237a724957186c7df8d66d575cf411aa430c74aab38952aa'},'snapshot':{'bytes':1795664,'sha256':'b2b92dd2f58bd5523d371fa34786a060a305a20ac84572aa5fbd92e41cf0b67f'}}
ACTUAL_B={'archive':{'bytes':5387164,'sha256':'b1dea50e588def1e5f9027db38554594ed5e8570cf4f54ebfcfe7ed66b7ac8f8'},'binary':{'bytes':2856768,'sha256':'0b11bcc0cab18a024e473c2f716ad5de90275a87536c6404554f6b5016528c3e'},'snapshot':{'bytes':1796200,'sha256':'3d942179e535b50b9adf475a8d691cd4c3a33a4fe5fd41f0548c0c5d48faffb5'}}
ROLE_FILES={'libtriplebit_core.a','compiler.log','role.json','performance.o','performance','performance.o.d','elf-headers.txt','elf-dynamic.txt','holdout.o','holdout','holdout.o.d','holdout-elf-headers.txt','holdout-elf-dynamic.txt'}|{Path(p).name+'.o.d' for p in CORE}
TOP={'source.json','summary.json','SHA256SUMS'}
def hard_authority():
    raise RuntimeError('HARD: actual focused and static stock/source approval, exact final workflow and root first-ref authority absent')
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
def inverse(raw):
    need(exact_src(raw,NEW) and raw.count(LINE+ANCHOR)==1 and raw.count(LINE)==1 and raw.count(ANCHOR)==1,'exact B clean snapshot unique tiny line')
    a=raw.replace(LINE+ANCHOR,ANCHOR)
    need(exact_src(a,OLD) and a.count(ANCHOR)==1 and LINE not in a and a.replace(ANCHOR,LINE+ANCHOR)==raw,'exact inverse old A and forward reconstruction')
    return a
def projection(expected,role):
    need(type(expected) is dict and role in ROLES and expected.get(SNAPSHOT)==NEW['git_blob'],'exact canonical B inventory before inverse')
    return expected|{SNAPSHOT:OLD['git_blob'] if role=='baseline' else NEW['git_blob']}
def inventory_receipt(expected,dirs):
    canon_bytes=b''.join(('100644 '+expected[p]+'\t'+p+'\0').encode() for p in sorted(expected))
    return {'leaves':len(expected),'dirs':len(dirs),'digest':sha(canon_bytes)}
def role_flags():
    return ['-D'+CONF['macro']+'=1','-O3','-DNDEBUG','-std=c++20','-pthread']
def verify_role_argv(argv):
    need([x for x in argv if x.startswith('-D')]==['-D'+CONF['macro']+'=1','-DNDEBUG'],'exact both-role ON macro inventory')
    need(not any('DSDM_FOCUSED_DIAGNOSTIC' in x or 'DSDM_TINY_DISPATCH_DIAGNOSTIC' in x or 'dual16' in x.lower() for x in argv),'no unrelated diagnostic/dual16')
def expected_recipes(work):
    src=work/'source';build=work/'build';flags=role_flags();args=[]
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
        if '-c' in a:verify_role_argv(a)
    return args
def checked_tools():
    for path,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(path).resolve(strict=True)))==h,'exact compiler/static tools/libraries')
def event_projection(event,head,branch):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('before')=='0'*40 and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+branch and type(event.get('repository')) is dict and event['repository'].get('full_name')=='oeljeklaus-you/TripleBit','exact first-created event')
    return {k:event[k] for k in ('ref','before','after','created','deleted','forced')}|{'repository':'oeljeklaus-you/TripleBit'}
def source_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='compile' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit','exact first compiler-only job')
    event=event_projection(parsed(read(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head,BRANCH)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE and git(repo,'status','--porcelain','--untracked-files=all')==b'','sole parent and exact clean checkout')
    pathset=git(repo,'diff','--name-status','--no-renames',BASE,head).decode().splitlines()
    changes={'M\t'+p for p in PRODUCT}|{'A\t'+p for p in ADDS}
    need(len(pathset)==len(changes) and set(pathset)==changes and git(repo,'diff','--check',BASE,head)==b'','exact compiler-only source path scope')
    old_w=git(repo,'ls-tree','-r',BASE,'.github/workflows');new_w=git(repo,'ls-tree','-r',head,'.github/workflows')
    need(len(old_w.splitlines())==6 and len(new_w.splitlines())==7 and old_w==b''.join(x+b'\n' for x in new_w.splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'six inherited workflows exact, one reviewed compiler workflow')
    reviewed=read(repo/PATHS,LOG).decode().splitlines();need(reviewed==sorted(set(PRODUCT)|ADDS),'exact reviewed path set')
    checks={}
    for line in read(repo/REVIEWED,LOG).decode().splitlines():
        h,p=line.split('  ',1);need(re.fullmatch('[0-9a-f]{64}',h) and p not in checks and p in reviewed and sha(read(repo/p))==h,'exact source hash');checks[p]=h
    need(set(checks)==set(reviewed)-{REVIEWED,PATHS,WORKFLOW},'closed reviewed hashes')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',head))
    need(all(expected[p]==h for p,h in PRODUCT.items()) and exact_src(read(repo/SNAPSHOT),NEW),'exact clean B product')
    for p in PRODUCT:need(b'TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC' not in read(repo/p) and b'TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC' not in read(repo/p),'no product diagnostics')
    cm=read(repo/'CMakeLists.txt');need(git(repo,'show',BASE+':CMakeLists.txt')==cm,'unchanged CMake')
    found=re.search(rb'add_library\(triplebit_core\s+(.*?)\n\)',cm,re.S)
    need(found is not None and found.group(1).decode().split()==CORE,'exact 21 core source order')
    need(sha(read(repo/STATIC_PINS,LOG))==STATIC_SHA,'exact prior actual raw compiler identities')
    gate_raw=read(repo/HARD_GATE,LOG);need(sha(gate_raw)==GATE_SHA,'exact independent prior raw and stock gate')
    hard=parsed(gate_raw)
    need(hard['status']=='EXACT_CONDITIONAL_MATCHED_COMPILER_ONLY_PENDING_EXTERNAL_ROOT_FIRST_REF' and hard['external_root_approval'] is None and hard['final_source_dual_review'] is None and hard['prior_distinct_build_jobs'] is True and hard['future_same_job_required'] is True and hard['prior_HOLD_preserved'] is True and all(hard[k] is False for k in ('native','data','timing','merge','performance_claim')),'exact separately authorized compiler-only scope')
    need(canon(hard['scope'])==canon({'roles':list(ROLES),'both_mode':1,'core_each':21,'helper_each':2,'recipes_each':27,'raw_members':71,'total_cap':TOTAL,'compiler_only':True}),'exact same-job compiler-only closure')
    need(canon(hard['first_created'])==canon({'branch':BRANCH,'event':'push','attempt':1,'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':'exact HEAD','root_review_required':True}),'exact conditional first-created authority')
    for key,run,stock,head_sha in [('focused',53039482410,53039482289,'df979942cfddf4e234dcbd125d4701b088769bb5'),('tiny_static',53040650266,53040650214,'8bb19798c190d4004ca495a45305768d4ea6cd2a'),('old_static',53022607805,53022607731,'6579572df10673e9f905abc1ad7e21cb55fb6d67')]:
        g=hard[key]
        need(type(g['run']) is int and g['run']==run and type(g['stock']['run']) is int and g['stock']['run']==stock and g['head']==head_sha and g['stock']['status']=='ACTUAL_STOCK_RAW_PASS' and len(g['raw'])==2,'exact prior actual dual raw and ordinary stock metadata')
        for pr in [*g['raw'],g['stock']['proof']]:strict_pin(pr)
    for pr in hard['source_v2']['reviews']:strict_pin(pr)
    return {'head':head,'tree':git(repo,'rev-parse',head+'^{tree}').decode().strip(),'parent':BASE,'parent_tree':TREE,'event':event,'run_id':os.environ['GITHUB_RUN_ID'],'source_sha256':checks,'paths':reviewed,'role_projections':{k:inventory_receipt(projection(expected,k),dirs) for k in ROLES},'scope':'same-job A/B both DSDM ON compiler-only, no runtime','macro':CONF['macro'],'gate_sha256':GATE_SHA}
def role(repo,head,role_name,work,out):
    need(source_identity(repo)['head']==head,'exact scoped first-push source before each compiler role')
    checked_tools()
    need(role_name in ROLES,'exact external role')
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh exact shared absolute paths')
    canonical,dirs=inventory(git(repo,'ls-tree','-r','-z',head));stage(repo,head,src,canonical,dirs)
    expected=projection(canonical,role_name)
    raw=read(src/SNAPSHOT)
    if role_name=='baseline':
        a=inverse(raw)
        (src/SNAPSHOT).write_bytes(a)
    else:need(exact_src(raw,NEW),'exact candidate source')
    before=source_check(src,expected,dirs);need(typed_equal(strict_inventory(before),strict_inventory(inventory_receipt(expected,dirs))),'exact projected full source bytes')
    build.mkdir();recipes=[];log=out/'compiler.log';objects={}
    all_recipes=expected_recipes(work)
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
        hname='elf-headers.txt' if key=='performance' else 'holdout-elf-headers.txt'
        dname='elf-dynamic.txt' if key=='performance' else 'holdout-elf-dynamic.txt'
        (out/hname).write_text(head_text);(out/dname).write_text(dyn)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{arc.name}|{n+s for n in HELPERS for s in ('.o','.o.d','')},'exact compiler inventory')
    for p in [arc,*[Path(str(v)+'.d') for v in names],*[build/(n+s) for n in HELPERS for s in ('.o','.o.d','')]]:(out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    after=source_check(src,expected,dirs);need(typed_equal(strict_inventory(after),strict_inventory(before)) and typed_equal(recipes,all_recipes),'exact same role source before/after and 27 commands')
    result={'phase':'compiler-only','role':role_name,'mode':1,'clean_source':before,'source_before':before,'source_after':after,'snapshot_blob':expected[SNAPSHOT],'objects':objects,'archive':pin(read(arc)),'entries':entries,'recipes':recipes}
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
def verify_role(root,label,work,source,prior,canonical,dirs):
    d=root/label;need(label in ROLES and stat.S_ISDIR(d.lstat().st_mode) and len(ROLE_FILES)==34 and {p.name for p in d.iterdir()}==ROLE_FILES,'exact closed static role')
    rec=parsed(read(d/'role.json',LOG))
    need(type(rec) is dict and set(rec)=={'phase','role','mode','clean_source','source_before','source_after','snapshot_blob','objects','archive','entries','recipes'} and rec['phase']=='compiler-only' and rec['role']==label and type(rec['mode']) is int and rec['mode']==1,'exact both-role ON static receipt')
    want=source['role_projections'][label];expected=projection(canonical,label)
    need(typed_equal(strict_inventory(want),strict_inventory(inventory_receipt(expected,dirs))),'independently reconstruct exact role inventory receipt')
    need(canon(strict_inventory(rec['clean_source']))==canon(strict_inventory(rec['source_before']))==canon(strict_inventory(rec['source_after']))==canon(want) and rec['snapshot_blob']==(OLD if label=='baseline' else NEW)['git_blob'],'exact inverse role source receipts')
    recipes=expected_recipes(work)
    need(typed_equal(rec['recipes'],recipes) and typed_equal(recipes[:25],prior['recipes']),'exact old helper and additional holdout recipes')
    lines=read(d/'compiler.log',LOG).decode('utf-8','strict').splitlines();wanted=[shlex.join(a) for a in recipes]
    need([x for x in lines if x in wanted]==wanted and all(lines.count(x)==1 for x in wanted),'exact ordered command log')
    # Exact raw old A/B original 25-command prefix, including warnings: new holdout logs must be a tail only.
    first_extra=wanted[25];split=lines.index(first_extra);prefix=('\n'.join(lines[:split])+'\n').encode()
    need(same_pin(pin(prefix),prior['compiler_log']),'exact same original compiler log before added holdout')
    need(type(prior) is dict and set(prior)=={'archive','binary','entry','entry_depfile','entry_dep_receipt_sha256','objects','recipes','compiler_log','needed'} and set(prior['objects'])==set(CORE),'exact prior ON receipt schema')
    need(same_pin(prior['archive'],ACTUAL_A['archive']) and same_pin(prior['binary'],ACTUAL_A['binary']) and same_pin(prior['objects'][SNAPSHOT]['object'],ACTUAL_A['snapshot']),'exact typed prior original archive, executable and snapshot')
    ac=ACTUAL_A if label=='baseline' else ACTUAL_B
    arc=read(d/'libtriplebit_core.a');raw=archive(arc)
    need(same_pin(rec['archive'],pin(arc),ac['archive']) and list(raw)==[Path(p).name+'.o' for p in CORE] and set(rec['objects'])==set(CORE),'exact archived ordered 21 core members')
    for p,v in rec['objects'].items():
        old=prior['objects'][p];name=Path(p).name+'.o'
        need(type(v) is dict and set(v)=={'file','bytes','sha256','dependencies'} and v['file']==name and v['file']==old['file'],'exact core object schema')
        need(same_pin(core_pin(v),pin(raw[name]),ac['snapshot'] if p==SNAPSHOT else old['object']),'exact prior ON core bytes and role-specific snapshot')
        deps=read(d/(name+'.d'),LOG)
        verify_depfile_receipt(deps,name,p,work,expected,v['dependencies'])
        need(same_pin(pin(deps),old['depfile']) and v['dependencies']['sha256']==sha(deps) and sha(canon(v['dependencies']))==old['old_dependencies_sha256' if label=='baseline' else 'new_dependencies_sha256'],'exact raw dependency and one role projection')
    need(set(rec['entries'])==set(HELPERS),'exact two helper records')
    for k,v in rec['entries'].items():
        need(type(v) is dict and set(v)=={'entry','binary','needed'} and type(v['entry']) is dict and set(v['entry'])=={'file','bytes','sha256','dependencies'} and v['entry']['file']==k+'.o','exact helper receipt')
        o=read(d/(k+'.o'));deps=read(d/(k+'.o.d'),LOG)
        need(same_pin(core_pin(v['entry']),pin(o)) and v['entry']['dependencies']['sha256']==sha(deps),'exact raw helper object and depfile')
        verify_depfile_receipt(deps,k+'.o',CODE+'/'+k+'.cpp',work,expected,v['entry']['dependencies'])
        exe=d/k
        pin_exe,head_text,dyn,needed=elf(exe,d)
        hname='elf-headers.txt' if k=='performance' else 'holdout-elf-headers.txt'
        dname='elf-dynamic.txt' if k=='performance' else 'holdout-elf-dynamic.txt'
        need(same_pin(pin_exe,v['binary'],raw_elf(read(exe))) and typed_equal(needed,v['needed']) and head_text.encode()==read(d/hname,LOG) and dyn.encode()==read(d/dname,LOG),'exact independent raw ELF static inspection')
        if k=='performance':
            need(same_pin(core_pin(v['entry']),prior['entry']) and same_pin(pin(deps),prior['entry_depfile']) and sha(canon(v['entry']['dependencies']))==prior['entry_dep_receipt_sha256'] and same_pin(pin_exe,ac['binary']) and typed_equal(needed,prior['needed']),'exact prior original helper and executable identity')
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
def verify_pair(root,work,source,prior,repo):
    canonical,dirs=inventory(git(repo,'ls-tree','-r','-z',source['head']))
    a,b=(verify_role(root,k,work,source,prior['roles']['on'],canonical,dirs) for k in ROLES)
    need(not typed_equal(strict_inventory(a['clean_source']),strict_inventory(b['clean_source'])) and a['snapshot_blob']!=b['snapshot_blob'] and typed_equal(a['recipes'],b['recipes']),'exact inverse source and identical recipe')
    same=[p for p in CORE if same_pin(core_pin(a['objects'][p]),core_pin(b['objects'][p]))]
    need(set(CORE)-set(same)=={SNAPSHOT} and len(same)==20,'only changed snapshot')
    for k in HELPERS:
        av,bv=a['entries'][k],b['entries'][k]
        need(typed_equal(av['entry'],bv['entry']) and read(root/'baseline'/(k+'.o'))==read(root/'candidate'/(k+'.o')) and read(root/'baseline'/(k+'.o.d'),LOG)==read(root/'candidate'/(k+'.o.d'),LOG) and not same_pin(av['binary'],bv['binary']) and typed_equal(av['needed'],bv['needed']),'exact common role-neutral helper bytes/deps and distinct linked product ELF')
    return {'status':'PASS_BOTH_ON_MATCHED_COMPILER_ONLY','roles':{name:{'source':v['clean_source'],'archive':v['archive'],'entries':v['entries'],'raw_role':pin(read(root/name/'role.json',LOG))} for name,v in zip(ROLES,(a,b))},'same_core':same,'changed_core':[SNAPSHOT],'same_helpers':list(HELPERS),'native':False,'data':False,'timing':False,'runtime_authority':False}
def verify_closed(root,work,source,prior,repo):
    f=collect(root,True)
    need(f['SHA256SUMS']==''.join(sha(f[n])+'  '+n+'\n' for n in sorted(f) if n!='SHA256SUMS').encode() and canon(parsed(f['source.json']))==canon(source),'exact full checksum/source receipt')
    summary=verify_pair(root,work,source,prior,repo);need(canon(parsed(f['summary.json']))==canon(summary),'exact closed actual matched static summary')
    return summary
def main():
    need(sys.argv[1:] in ([],['--artifact-gate']),'compiler only')
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve(strict=True);temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    source=source_identity(repo);checked_tools()
    p=read(repo/STATIC_PINS,LOG);need(sha(p)==STATIC_SHA,'exact prior pins');prior=parsed(p)
    work=temp/WORKNAME;out=temp/OUTNAME
    if sys.argv[1:]:
        need(not work.exists(),'closed compiler scratch removed')
        print(canon(verify_closed(out,work,source,prior,repo)).decode());return
    need(not work.exists() and not out.exists(),'fresh exact compiler paths')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for name in ROLES:
        (out/name).mkdir(mode=0o700);role(repo,source['head'],name,work,out/name)
    summary=verify_pair(out,work,source,prior,repo);checked_tools()
    need(typed_equal(source_identity(repo),source) and not list(work.iterdir()),'exact source and scratch closure');work.rmdir()
    (out/'source.json').write_bytes(canon(source)+b'\n');(out/'summary.json').write_bytes(canon(summary)+b'\n')
    f=collect(out,False);(out/'SHA256SUMS').write_text(''.join(sha(f[n])+'  '+n+'\n' for n in sorted(f)))
    print(canon(verify_closed(out,work,source,prior,repo)).decode())
if __name__=='__main__':main()
