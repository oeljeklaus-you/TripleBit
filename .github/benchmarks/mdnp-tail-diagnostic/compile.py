"""HARD exact MDNP diagnostic old-ON/new-ON matched compiler-only. Never executes generated helper."""
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_MEMORY_MDNP_IRI_LENGTH_FENCE","helper":".github/benchmarks/mdnp-tail-diagnostic/tail_diag.cpp"}
HELPER_PIN={"sha256":"1758381c4e95c15c21554b398dc84b258c5b7953778ee53e403451cba32f1ee3","bytes":28559,"git_blob":"ebeded6755bd89ebdd42d4a99822630bbc5c42e4"}
INVERSE_PIN={"sha256":"c11832ade29432b8f3950dbd8da057d96e2a429a9f005c28358b5f4bd2444694","bytes":13298,"git_blob":"8f6e7b58584c2e0d5825043fcc97bd4ee72f6273"}
OLD_SNAPSHOT={"bytes":501362,"sha256":"c6ff4a85bb373def3e20802cc541f5920d32797f2d87176e0a6702b267960710","git_blob":"8f33ee084c43ef2e9f5b5f16756c531f21b94e61"}
NEW_SNAPSHOT={"bytes":501849,"sha256":"474fb3305207dafda77b3fd5acc65100febcd875d9fbe19e97dc1b75dd2b02db","git_blob":"043cfa72262be87e20597261912d66c4ac5bf1af"}
SNAPSHOT_PATH='src/storage/snapshot.cpp'
PRODUCT={"src/storage/graph.hpp":{"bytes":14733,"sha256":"b1bc83250f891c7e3c4b1149077c698fd237284cc090040b80f437b378d7d3b2","git_blob":"193371c0d196cc200903835a89f7a53e1fc90297","mode":"100644"},"src/storage/storage.cpp":{"bytes":41974,"sha256":"81dee42402d2ec95362b5e6065c2d21e4f7522108a8e8454a8b46b983c68bd71","git_blob":"a59c0118e7a3ab4712ff847c588af46706cc26f3","mode":"100644"},"src/storage/snapshot.cpp":{"bytes":501849,"sha256":"474fb3305207dafda77b3fd5acc65100febcd875d9fbe19e97dc1b75dd2b02db","git_blob":"043cfa72262be87e20597261912d66c4ac5bf1af","mode":"100644"}}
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
def inverse_old_snapshot(raw,patch):
    need({**pin(raw),'git_blob':blob(raw)}==NEW_SNAPSHOT,'exact new clean source before inverse')
    need({**pin(patch),'git_blob':blob(patch)}==INVERSE_PIN,'exact inverse source packet')
    packet=json.loads(patch.decode('utf-8','strict'))
    need(type(packet) is dict and set(packet)=={'base','file','base_blob','edits'} and packet['base']=='b3bdbe327a59cea1b868ee6362cbd100626bd462' and packet['file']==SNAPSHOT_PATH and packet['base_blob']==OLD_SNAPSHOT['git_blob'] and type(packet['edits']) is list and len(packet['edits'])==3 and all(type(e) is dict and set(e)=={'old','replacement'} and type(e['old']) is type(e['replacement']) is str for e in packet['edits']),'closed exact old role inverse packet')
    new=raw.decode('utf-8','strict');old=new
    for edit in reversed(packet['edits']):
        need(old.count(edit['replacement'])==1,'exact unique inverse new anchor')
        old=old.replace(edit['replacement'],edit['old'],1)
    check=old
    for edit in packet['edits']:
        need(check.count(edit['old'])==1,'exact unique restoration old anchor')
        check=check.replace(edit['old'],edit['replacement'],1)
    need(check==new,'exact forward restoration')
    body=old.encode('utf-8')
    need({**pin(body),'git_blob':blob(body)}==OLD_SNAPSHOT,'exact actual old role source pin')
    return body
def role(repo,commit,variant,s2,phase,work,out):
    src=work/'source'; build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    for n,p in PRODUCT.items():
        need(expected[n]==p['git_blob'] and pin(read(src/n))=={k:p[k] for k in ('bytes','sha256')},'exact frozen clean product '+n)
    need(type(variant) is int and variant in (0,1) and type(s2) is int and s2==0,'exact old/new source selector, S2 absent')
    patch=read(src/'.github/benchmarks/mdnp-tail-diagnostic/EXACT-EDITS.json',LOG)
    original=read(src/SNAPSHOT_PATH)
    old=inverse_old_snapshot(original,patch)
    if variant==0:
        (src/SNAPSHOT_PATH).write_bytes(old)
        expected[SNAPSHOT_PATH]=OLD_SNAPSHOT['git_blob']
    helper=src/CONF['helper'];raw=read(helper)
    need(expected[CONF['helper']]==HELPER_PIN['git_blob'] and pin(raw)=={k:HELPER_PIN[k] for k in ('bytes','sha256')},'exact diagnostic helper')
    need(not any('MDNP-FOCUS-ONLY.patch' in p or 'mdnp-focused' in p or 'mdnp-adaptive-focused' in p or 'mdnp-length-focused' in p or 'DIAGNOSTIC-ONLY-EDITS.json' in p for p in expected),'no diagnostic header or focused helper')
    before=source_check(src,expected,dirs);build.mkdir()
    flags=['-D'+CONF['macro']+'=1','-O3','-DNDEBUG','-std=c++20','-pthread']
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
    obj=build/'tail_diag.o';entry=compile(src/CONF['helper'],obj);exe=build/'tail_diag'
    link=[GXX,'-O3','-DNDEBUG','-pthread','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    record_compile(link,build,log,recipes)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name,'tail_diag.o','tail_diag.o.d','tail_diag'},'exact compiler inventory')
    binary,head,dyn,needed=elf(exe,build)
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dyn)
    after=source_check(src,expected,dirs);need(after==before,'exact clean source pre/post')
    result={'phase':phase,'variant':variant,'on_macro':1,'s2':s2,'clean_source':clean,'source_before':before,'source_after':after,'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
