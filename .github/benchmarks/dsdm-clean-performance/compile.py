"""HARD dual16 ON-to-ON matched static selector proof. Never executes generated helper."""
if not __debug__:raise SystemExit("optimized Python prohibited")
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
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
    "src/storage/snapshot.cpp":"c26719c499c2b25b27e875e82bc81254622372d6",
    "src/storage/storage.cpp":"7fb6cb6d59bfdc03928d76282b387557680c5d76",
}
def role_flags(mode):
    need(type(mode) is int and mode == 1,"exact ON mode in both selector roles")
    return ["-D"+CONF["macro"]+"="+str(mode),"-O3","-DNDEBUG","-std=c++20","-pthread"]
def verify_role_argv(argv,mode):
    need([x for x in argv if x.startswith("-D")]==["-D"+CONF["macro"]+"="+str(mode),"-DNDEBUG"],"exact clean role macro inventory")
    need(not any("DSDM_FOCUSED_DIAGNOSTIC" in x for x in argv),"no diagnostic flags")

CODE=".github/benchmarks/dsdm-clean-performance"
BRANCH="validation/dsdm-dual16-on-on-matched-20270101"
WORKFLOW=".github/workflows/dsdm-dual16-on-on-matched.yml"
ROLES=("prior_on","adaptive_on")
MODE=1
PHASE="dual16-on-on-matched-compiler-only"
ROLE_FILES={'libtriplebit_core.a','performance.o','performance','performance.o.d','elf-headers.txt','elf-dynamic.txt','compiler.log','role.json'}|{Path(p).name+'.o.d' for p in CORE}
INSERTED=b'    // Conservative zero-storage selection only. Exact eager sorted block\n    // headers bound the number of distinct endpoint IDs in each direction.\n    // A span at most floor(N/16) is a sufficient compactness hint, not a\n    // correctness substitute. Reject scattered IDs and leave legacy intact.\n    const auto compact = [limit = before.size / 16](const Direction& direction) {\n        if (direction.blocks.empty()) return false;\n        const auto lo = std::uint64_t{direction.blocks.front().min_key};\n        const auto hi = std::uint64_t{direction.blocks.back().max_key};\n        return lo > 0 && hi >= lo && hi - lo < limit;\n    };\n    if (!compact(before.so) || !compact(before.os)) return std::nullopt;\n'
def unique_json(pairs):
    d={}
    for k,v in pairs:need(k not in d,'duplicate JSON field');d[k]=v
    return d
def parsed(raw):
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(n):
        v=float(n);need(v==v and v not in (float('inf'),float('-inf')),'finite JSON');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=unique_json,parse_constant=bad,parse_float=finite)
def role(repo,commit,variant,work,out):
    need(type(variant) is str and variant in ROLES,"fixed two explicit ON selector roles")
    mode=MODE;phase=PHASE
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    for path,product_blob in PRODUCT.items():
        b=read(src/path);need(expected[path]==product_blob and blob(b)==product_blob and b"TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC" not in b,"exact clean product no diagnostics")
    need(not any("dsdm_focused_diagnostic" in p for p in expected),"no diagnostic helper/header")
    # Baseline is staged from identical archive and only exact reviewed
    # inverse gate applied to private copy, never a repository modification.
    if variant=="prior_on":
        leaf="src/storage/storage.cpp";path=src/leaf;b=read(path)
        need(sha(b)=="2972b486be8c52190a396d60db28f59aee18840727b2695a98804362e4831ab8" and b.count(INSERTED)==1,"exact adaptive source and inverse hunk")
        old=b.replace(INSERTED,b"")
        need(sha(old)=="e92b1c7a0bf1c6f54ab716a1aa476ca9f7095bee5f10afe41a7ab3b2be0cbf46" and blob(old)=="169db536a92587544fa3b9a9980175ec64a35dc4","exact prior clean DSDM source")
        path.write_bytes(old);expected[leaf]=blob(old)
    clean=source_check(src,expected,dirs)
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
    result={'phase':phase,'variant':variant,'mode':mode,'clean_source':clean,'source_before':before,'source_after':after,'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result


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
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def system_dependency(path):
    need(str(path).startswith(('/usr/include/','/usr/lib/')),'allowed raw system dependency root')
    p=path.resolve(strict=True)
    need(str(p).startswith(('/usr/include/','/usr/lib/')),'allowed resolved system dependency root')
    return str(p),sha(read(p,empty=True))

def verify_raw_dependency(raw,obj,src,source,expected,receipt):
    # The staged source tree has been removed. Bind raw source paths directly
    # to the exact Git role inventory; system files still exist on this host.
    flat=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,rhs=flat.split(':',1)
    need(shlex.split(lhs)==[str(obj)],'exact raw dependency object target')
    paths=shlex.split(rhs)
    need(bool(paths) and len(paths)==len(set(paths)),'nonempty unique raw dependency paths')
    internal={};external={};seen=set()
    for v in paths:
        p=Path(v)
        need(p.is_absolute() and str(p)==v and '..' not in p.parts and all(32<=ord(c)<127 for c in v),'canonical absolute raw dependency path')
        if p.is_relative_to(src):
            n=p.relative_to(src).as_posix();canonical(n)
            need(n in expected and n not in internal,'exact unique tracked role source dependency')
            internal[n]=expected[n];normalized=str(src/n)
        else:
            normalized,h=system_dependency(p)
            need(normalized not in external,'exact unique resolved system dependency')
            external[normalized]=h
        need(normalized not in seen,'unique normalized dependency path')
        seen.add(normalized)
    need(source in internal,'exact source unit in raw dependency targets')
    wanted={'repo':internal,'system':external,'sha256':sha(raw)}
    need(canon(receipt)==canon(wanted),'exact raw dependency paths and role-source/system byte custody')
    return wanted

def verify_role(root,label,mode,work,expected):
    d=root/label
    need(stat.S_ISDIR(d.lstat().st_mode) and {p.name for p in d.iterdir()}==ROLE_FILES and len(ROLE_FILES)==29,'closed exact static role')
    rec=parsed(read(d/'role.json',LOG));need(type(rec['mode']) is int and type(mode) is int and rec['mode']==mode==MODE==1 and label in ROLES and rec['phase']==PHASE and rec['variant']==label and canon(rec['clean_source'])==canon(rec['source_before'])==canon(rec['source_after']),'exact clean role source inventory')
    verify_recipes(rec,mode,work)
    lines=read(d/'compiler.log',LOG).decode('utf-8','strict').splitlines()
    wanted=[shlex.join(x) for x in rec['recipes']]
    need([x for x in lines if x in wanted]==wanted and all(lines.count(x)==1 for x in wanted),'exact ordered compiler command log')
    arc=d/'libtriplebit_core.a';exe=d/'performance';obj=d/'performance.o'
    need(canon(pin(read(arc)))==canon(rec['archive']) and canon(pin(read(exe)))==canon(rec['binary']) and canon(pin(read(obj)))==canon({k:rec['entry'][k] for k in ('bytes','sha256')}),'exact raw static artifacts')
    names=command([AR,'t',arc],d).decode().splitlines()
    need(names==[Path(p).name+'.o' for p in CORE] and set(rec['objects'])==set(CORE),'exact 21 ordered archive members')
    for path,name in zip(CORE,names):
        objpin=rec['objects'][path];need(objpin['file']==name and canon(pin(command([AR,'p',arc,name],d)))==canon({k:objpin[k] for k in ('bytes','sha256')}),'exact raw archive member')
        verify_raw_dependency(read(d/(name+'.d'),LOG),work/'build'/name,work/'source',path,expected,objpin['dependencies'])
    need(rec['entry']['file']=='performance.o','exact raw helper object name')
    verify_raw_dependency(read(d/'performance.o.d',LOG),work/'build'/'performance.o',work/'source',CONF['helper'],expected,rec['entry']['dependencies'])
    e,h,dyn,needed=elf(exe,d);need(canon(e)==canon(rec['binary']) and h.encode()==read(d/'elf-headers.txt',LOG) and dyn.encode()==read(d/'elf-dynamic.txt',LOG) and needed==rec['needed'],'exact independently reread ELF static receipts')
    return rec

def verify_pair(root,work,source,repo):
    current,dirs=inventory(git(repo,"ls-tree","-r","-z",source["head"]))
    prior=dict(current);prior["src/storage/storage.cpp"]="169db536a92587544fa3b9a9980175ec64a35dc4"
    need(current["src/storage/storage.cpp"]=="7fb6cb6d59bfdc03928d76282b387557680c5d76" and len(current)==1496 and len(dirs)==54,"exact closed static source inventory")
    old,new=(verify_role(root,k,MODE,work,entries) for k,entries in zip(ROLES,(prior,current)))
    def expected_shape(entries):
        canonical=b"".join(("100644 "+entries[k]+"\t"+k+"\0").encode() for k in sorted(entries))
        return {"leaves":len(entries),"dirs":len(dirs),"digest":sha(canonical)}
    need(canon(old["clean_source"])==canon(expected_shape(prior)) and canon(new["clean_source"])==canon(expected_shape(current)),"exact one-leaf private source overlay, raw role source custody")
    need(old["recipes"]==new["recipes"] and old["needed"]==new["needed"],"both fixed ON identical recipes/dependency names")
    def dep_equivalent(a,b):
        need(a["sha256"]==b["sha256"] and a["system"]==b["system"] and set(a["repo"])==set(b["repo"]),"exact dependency order/path/system")
        for p,v in a["repo"].items():
            if p=="src/storage/storage.cpp":
                need(v=="169db536a92587544fa3b9a9980175ec64a35dc4" and b["repo"][p]=="7fb6cb6d59bfdc03928d76282b387557680c5d76","one exact intended product source difference")
            else:need(v==b["repo"][p],"unchanged dependency source")
    changed=[];equal=[]
    for p in CORE:
        a,b=old["objects"][p],new["objects"][p]
        dep_equivalent(a["dependencies"],b["dependencies"])
        pa,pb=({k:x[k] for k in ("file","bytes","sha256")} for x in (a,b))
        ra=command([AR,"p",root/ROLES[0]/"libtriplebit_core.a",pa["file"]],root/ROLES[0])
        rb=command([AR,"p",root/ROLES[1]/"libtriplebit_core.a",pb["file"]],root/ROLES[1])
        need(canon(pin(ra))==canon({k:pa[k] for k in ("bytes","sha256")}) and canon(pin(rb))==canon({k:pb[k] for k in ("bytes","sha256")}),"exact independently rebound raw archive object")
        same=ra==rb
        need(same==(canon(pa)==canon(pb)),"exact object byte and typed receipt equality")
        if p=="src/storage/storage.cpp":
            need(not same,"adaptive selector must change only storage object")
            changed.append(p)
        else:
            need(same,"all other 20 core objects exactly unchanged")
            equal.append(p)
    need(changed==["src/storage/storage.cpp"] and len(equal)==20,"exact selector-only compiled object delta")
    dep_equivalent(old["entry"]["dependencies"],new["entry"]["dependencies"])
    need(canon(old["entry"])==canon(new["entry"]) and read(root/ROLES[0]/"performance.o")==read(root/ROLES[1]/"performance.o"),"exact same helper object/source/dependency receipt")
    for leaf in ("libtriplebit_core.a","performance"):
        need(read(root/ROLES[0]/leaf)!=read(root/ROLES[1]/leaf),"distinct exact raw archive and ELF required; indistinguishable HOLD")
    need(canon(old["archive"])!=canon(new["archive"]) and canon(old["binary"])!=canon(new["binary"]),"distinct typed archive and ELF receipts")
    return {"status":"PASS_ON_ON_MATCHED_COMPILER_ONLY","mode":MODE,"roles":list(ROLES),"equal_core":20,"changed_core":changed,"same_archive":False,"same_helper":True,"same_elf":False,"native":False,"timing":False,"runtime_authority":False}

def source_identity(repo):
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="oeljeklaus-you/TripleBit" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"exact first-created runtime context")
    head=git(repo,"rev-parse","HEAD").decode().strip()
    need(head==os.environ.get("GITHUB_SHA") and re.fullmatch("[0-9a-f]{40}",head),"exact checkout head")
    e=parsed(read(Path(os.environ["GITHUB_EVENT_PATH"]),LOG))
    need(e["created"] is True and e["deleted"] is False and e["forced"] is False and e["before"]=="0"*40 and e["after"]==head and e["ref"]=="refs/heads/"+BRANCH,"exact first-created event")
    need(git(repo,"show","-s","--format=%P",head).decode().strip()==BASE and git(repo,"rev-parse",BASE+"^{tree}").decode().strip()==TREE and git(repo,"status","--porcelain")==b"" and git(repo,"diff","--check",BASE,head)==b"","exact clean parent")
    paths=(repo/CODE/"reviewed-paths.txt").read_text().splitlines()
    need(git(repo,"diff","--name-only","--no-renames",BASE,head).decode().splitlines()==paths and len(paths)==len(set(paths)),"exact closed changed paths")
    want={"M\t"+n if n.startswith("src/") else "A\t"+n for n in paths}
    need(set(git(repo,"diff","--name-status","--no-renames",BASE,head).decode().splitlines())==want,"exact modified/added path scope")
    checks={}
    for line in (repo/CODE/"reviewed-files.sha256").read_text().splitlines():
        h,n=line.split("  ",1);need(n in paths and n not in checks and sha(read(repo/n))==h,"exact source pins");checks[n]=h
    need(set(checks)==set(paths)-{CODE+"/reviewed-files.sha256",CODE+"/reviewed-paths.txt",WORKFLOW},"closed source digest inventory")
    prior=git(repo,"ls-tree","-r",BASE,".github/workflows")
    now=git(repo,"ls-tree","-r",head,".github/workflows")
    need(prior==b"".join(x+b"\n" for x in now.splitlines() if not x.endswith(b"\t"+WORKFLOW.encode())),"exact inherited workflows")
    return {"head":head,"tree":git(repo,"rev-parse",head+"^{tree}").decode().strip(),"parent":BASE,"source_pins":checks,"mode":MODE,"roles":list(ROLES),"native":False,"timing":False}
def collect_closed(out,checksums):
    top={*ROLES,"source.json","summary.json"}|({"SHA256SUMS"} if checksums else set())
    need(stat.S_ISDIR(out.lstat().st_mode) and {x.name for x in out.iterdir()}==top,"closed static output")
    files={}
    for label in ROLES:
        d=out/label
        need(stat.S_ISDIR(d.lstat().st_mode) and {x.name for x in d.iterdir()}==ROLE_FILES,"closed static role")
        for n in ROLE_FILES:files[label+"/"+n]=read(d/n,LOG if n.endswith((".d",".txt",".log",".json")) else MEMBER)
    for n in ("source.json","summary.json")+ (("SHA256SUMS",) if checksums else ()):files[n]=read(out/n,LOG)
    need(sum(map(len,files.values()))<=TOTAL,"original static raw aggregate cap")
    return files
def verify_closed(out,work,source,repo):
    files=collect_closed(out,True)
    need(files["SHA256SUMS"]=="".join(sha(v)+"  "+n+"\n" for n,v in sorted(files.items()) if n!="SHA256SUMS").encode(),"closed exact static raw checksum")
    need(canon(parsed(files["source.json"]))==canon(source),"exact observed source")
    result=verify_pair(out,work,source,repo);need(canon(parsed(files["summary.json"]))==canon(result),"exact observed raw ON-to-ON matched selector proof")
    return result
def main():
    repo=Path.cwd().resolve();source=source_identity(repo);checked_tools()
    temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True);work=temp/"dual16-on-on-matched-work";out=temp/"dual16-on-on-matched-evidence"
    if sys.argv[1:]==["--artifact-gate"]:
        need(not work.exists(),"static scratch absent")
        print(json.dumps(verify_closed(out,work,source,repo),sort_keys=True));return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),"fresh exact private scopes")
    work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for variant in ROLES:
        (out/variant).mkdir(mode=0o700);role(repo,source["head"],variant,work,out/variant)
    summary=verify_pair(out,work,source,repo);checked_tools();need(source_identity(repo)==source,"exact post source")
    need(not any(work.iterdir()),"exact clean build workspace")
    work.rmdir()
    (out/"source.json").write_bytes(json.dumps(source,sort_keys=True).encode()+b"\n")
    (out/"summary.json").write_bytes(json.dumps(summary,sort_keys=True).encode()+b"\n")
    leaves=collect_closed(out,False)
    (out/"SHA256SUMS").write_bytes("".join(sha(v)+"  "+n+"\n" for n,v in sorted(leaves.items())).encode())
    verify_closed(out,work,source,repo)
if __name__=="__main__":main()
