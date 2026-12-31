"""HARD ECPP diagnostic pair compiler donor projection; no actual authority."""
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_MEMORY_EXACT_CHANGED_POSTINGS","helper":".github/benchmarks/ecpp-focused/focused.cpp"}
DIAGNOSTIC="TRIPLEBIT_ECPP_FOCUSED_DIAGNOSTIC"
HELPER_ORIGINAL={"bytes":17195,"sha256":"7f4ec505061e02b34fd772046d15e3a5bdc3b4f0714378ca26cd11f8baf4e8d9","git_blob":"0dc4ed2d02d9731f0ed02aa5feac090b0dbced7a"}
HELPER_PROJECTED={"bytes":17205,"sha256":"5231a91d9a52bdf1261f26de47d3afc4a8b5e76b78b9cc77e651856b509b8e02","git_blob":"9084a8aa399c8435a26f2a86bd385fe5ebfd5c54"}
PRODUCT={"src/storage/graph.hpp":{"bytes":14734,"sha256":"553d4e4e83b106a1e315007b839cb62d3be879a1ad6a101e1ea798d5d43177be","git_blob":"904c77ce62234e2b5bf6f3d420c594dbf10e719f","mode":"100644"},"src/storage/storage.cpp":{"bytes":50769,"sha256":"639af1b576d147b06d53ab312ae24fe065328f15c8ba4abc8e9489da4d8915d9","git_blob":"d0c1f2998eb9a39a9d60eb7191f343be8f9ea4d0","mode":"100644"},"src/storage/snapshot.cpp":{"bytes":499388,"sha256":"ba5d7eac728a75c4a2655cfc63af66dfaafa7be86f041acd723da7efa026fe04","git_blob":"7ce437e6dfccc1859253936cfd5566309d44f922","mode":"100644"}}
DIAGNOSTIC_PIN={"path":"src/storage/ecpp_diagnostic.hpp","status":"A","bytes":1078,"sha256":"95823ca67baa0df8763dbc2e9647e6dc4b246cd677624ed981eed8c92a92b9a5","git_blob":"051e30814c3ccd3209fa27b3b51c326e4a966b38","mode":"100644","note":"files/ecpp_diagnostic.hpp"}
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
def role(repo,commit,mode,s2,phase,work,out):
    src=work/'source'; build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    for n,p in PRODUCT.items():
        need(expected[n]==p['git_blob'] and pin(read(src/n))=={k:p[k] for k in ('bytes','sha256')},'exact frozen diagnostic product '+n)
    d=DIAGNOSTIC_PIN;need(expected[d['path']]==d['git_blob'] and pin(read(src/d['path']))=={k:d[k] for k in ('bytes','sha256')},'exact validation-only diagnostic header')
    helper=src/CONF['helper'];raw=read(helper);need(expected[CONF['helper']]==HELPER_ORIGINAL['git_blob'] and pin(raw)=={k:HELPER_ORIGINAL[k] for k in ('bytes','sha256')},'exact frozen hard helper')
    old=b'#error "HARD HOLD: ECPP focused source is nonlaunchable"\n'
    new=b'// Exact focused helper staging projection, separately authorized.\n'
    need(raw.count(old)==1,'exact single hard helper staging marker')
    projected=raw.replace(old,new,1)
    need(pin(projected)=={k:HELPER_PROJECTED[k] for k in ('bytes','sha256')} and blob(projected)==HELPER_PROJECTED['git_blob'],'exact independently reviewed staged helper projection')
    helper.write_bytes(projected)
    expected=dict(expected);expected[CONF['helper']]=HELPER_PROJECTED['git_blob']
    before=source_check(src,expected,dirs);build.mkdir()
    need(type(mode) is int and mode in (0,1) and type(s2) is int and s2 in (0,1),'exact binary mode and fixed S2 presence')
    flags=(['-D'+CONF['macro']+'=1'] if mode else [])+['-D'+DIAGNOSTIC+'=1']+(['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'] if s2 else [])+['-O3','-DNDEBUG','-std=c++20']
    recipes=[];log=out/'compiler.log';objects={}
    def compile(source,obj):
        d=Path(str(obj)+'.d')
        args=[GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(d),'-c',str(source),'-o',str(obj)]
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
    obj=build/'focus.o';entry=compile(src/CONF['helper'],obj);exe=build/'focus'
    link=[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    record_compile(link,build,log,recipes)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name,'focus.o','focus.o.d','focus'},'exact compiler inventory')
    binary,head,dyn,needed=elf(exe,build)
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dyn)
    after=source_check(src,expected,dirs);need(after==before,'exact clean source pre/post')
    result={'phase':phase,'mode':mode,'s2':s2,'clean_source':clean,'source_before':before,'source_after':after,'projection':{'path':CONF['helper'],**HELPER_PROJECTED},'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
