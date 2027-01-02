"""Exact fixed direct compiler-only packet. Never starts any generated executable."""
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS","helper":"tests/siga_eager_focused.cpp"}
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/siga_private.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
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
def report_link_failure(log,start,link):
    # Failure-only provider evidence, exact appended link output, no entire
    # compiler log or environment. Preserve original exception and no upload.
    try:
        raw=read(log,LOG);prefix=(shlex.join(link)+'\n').encode()
        need(type(start) is int and 0<=start<len(raw) and raw[start:].startswith(prefix),'exact failed-link log boundary')
        output=raw[start+len(prefix):];sample=output[:4096]
        print('SIGA_EAGER_LINK_FAILURE_ONLY '+json.dumps({'bytes':len(output),'captured':len(sample),'truncated':len(output)>len(sample),'text':sample.decode('utf-8','backslashreplace')},ensure_ascii=True,separators=(',',':')),flush=True)
    except (OSError,ValueError,UnicodeError):
        print('SIGA_EAGER_LINK_FAILURE_ONLY unavailable under original bounded log custody',flush=True)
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
HOOK_PATCH=json.loads("{\"bytes\":22786,\"sha256\":\"ca1a047e0834b4e9873c09e5b258069411067004f8ea41227a073056c7d752ad\",\"git_blob\":\"79dfa7f82072720ab6df0398c38d1b2de8f29e5d\"}")
OVERLAY=json.loads("[{\"path\":\"include/triplebit.hpp\",\"base\":{\"bytes\":94024,\"sha256\":\"6282351b63a5834eaee58c4aacf31e949b84e1d07a774e954acee59682041935\",\"git_blob\":\"9356be6b7a1e97e1f7d1a83572253cb3c1820241\"},\"hook\":{\"bytes\":94268,\"sha256\":\"ff0e4674171c67312bb1bb033f4af789d5f970fa82c2d5a87390ab7ef2ebc7c9\",\"git_blob\":\"66fba620574a905be0ecbc9986ca8c62ca5384eb\"},\"edits\":2},{\"path\":\"src/storage/graph.hpp\",\"base\":{\"bytes\":14799,\"sha256\":\"d187e0c068d810a8c78fc6a973a84ffe9371589b258f70e1eb1e59b329714e3b\",\"git_blob\":\"35aa2ccd9c2bd76144112eb1beee0d8e8115b778\"},\"hook\":{\"bytes\":14912,\"sha256\":\"b79beb9ebe501698d3137b76c13516ea6d549904542f87f70d1eb9758ea3d21d\",\"git_blob\":\"4d8f326cd6ec3692e7ab432681fca4734ce095b8\"},\"edits\":1},{\"path\":\"src/storage/storage.cpp\",\"base\":{\"bytes\":41272,\"sha256\":\"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c\",\"git_blob\":\"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d\"},\"hook\":{\"bytes\":42571,\"sha256\":\"e4376302e8ba1043300b7ae5d5d19eed64cb96a752931b93e2460a47aca82321\",\"git_blob\":\"074e6e654db460aa0f406592b4170d05d07c98a6\"},\"edits\":9},{\"path\":\"src/storage/snapshot.cpp\",\"base\":{\"bytes\":494934,\"sha256\":\"0b6d0a72495668197ba0af90864a8f52205bbb76fe36f88e4ffe445a76ca1da6\",\"git_blob\":\"ab92c8e7c795fd667c4e9debae8d0af823886dbc\"},\"hook\":{\"bytes\":495677,\"sha256\":\"78ddbcf33b7ce90d2055798cff4287b7f4099c78204660d7e6abab38769d8620\",\"git_blob\":\"065056a6cb956b9996f3070a99968ccc79913f43\"},\"edits\":5},{\"path\":\"src/storage/siga_private.cpp\",\"base\":{\"bytes\":23939,\"sha256\":\"ab6d8eb6cc91f809650439ba555b33a988b5eb43683d955bc1a6ce328a55e197\",\"git_blob\":\"65c1190bba17b18fcce5114c64ac78c30cd3279c\"},\"hook\":{\"bytes\":26774,\"sha256\":\"99e75b8eaaf1db5d6c2c818d2a9b3cb5ac7ce30be0413a22434f7f534305bfeb\",\"git_blob\":\"89471c6706c3f9cb19b6b3db21a174880c5f6c67\"},\"edits\":18}]")
def apply_hook(raw,patch,path):
    row=next(v for v in OVERLAY if v['path']==path)
    need({**pin(raw),'git_blob':blob(raw)}==row['base'],'exact clean SIGA product source')
    need({**pin(patch),'git_blob':blob(patch)}==HOOK_PATCH,'exact diagnostic overlay pin')
    packet=json.loads(patch.decode('utf-8','strict'))
    need(type(packet) is dict and set(packet)=={'base','macro','edits'} and packet['base']==BASE and packet['macro']=='TRIPLEBIT_TEST_SIGA_EAGER' and type(packet['edits']) is list and len(packet['edits'])==35 and all(type(e) is dict and set(e)=={'path','old','replacement'} and all(type(v) is str for v in e.values()) for e in packet['edits']),'closed stage diagnostic overlay')
    need({e['path'] for e in packet['edits']}=={v['path'] for v in OVERLAY},'exact five overlay paths')
    edits=[e for e in packet['edits'] if e['path']==path]
    need(len(edits)==row['edits'],'exact per-file overlay count')
    original=raw.decode('utf-8','strict');modified=original
    for edit in edits:
        need(modified.count(edit['old'])==1,'unique overlay anchor')
        modified=modified.replace(edit['old'],edit['replacement'],1)
    inverse=modified
    for edit in reversed(edits):
        need(inverse.count(edit['replacement'])==1,'unique exact overlay inverse')
        inverse=inverse.replace(edit['replacement'],edit['old'],1)
    need(inverse==original,'exact inverse')
    b=modified.encode('utf-8')
    need({**pin(b),'git_blob':blob(b)}==row['hook'],'exact diagnostic source')
    return b
def role(repo,commit,mode,phase,work,out):
    src=work/'source'; build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    patch=read(src/'.github/benchmarks/siga-eager-focused/DIAGNOSTIC-ONLY-EDITS.json',LOG)
    for row in OVERLAY:
        name=row['path']; product=src/name
        need(expected[name]==row['base']['git_blob'],'exact clean overlay source')
        raw=apply_hook(read(product),patch,name)
        product.write_bytes(raw);expected[name]=row['hook']['git_blob']
    before=source_check(src,expected,dirs);build.mkdir()
    need(type(mode) is int and mode in (0,1),'exact binary mode')
    flags=(['-D'+CONF['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_SIGA_EAGER=1','-O3','-DNDEBUG','-std=c++20']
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
    need(members==[p.name for p in names] and len(set(members))==22,'ordered archive members')
    for p in names:need(command([AR,'p',archive,p.name],build)==read(p),'raw member equality')
    obj=build/'focus.o';entry=compile(src/CONF['helper'],obj);exe=build/'focus'
    link=[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    link_log_start=checked_size(log.lstat(),LOG)
    try:record_compile(link,build,log,recipes)
    except subprocess.CalledProcessError:
        report_link_failure(log,link_log_start,link)
        raise
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name,'focus.o','focus.o.d','focus'},'exact compiler inventory')
    binary,head,dyn,needed=elf(exe,build)
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dyn)
    after=source_check(src,expected,dirs);need(after==before,'exact hooked source pre/post')
    result={'phase':phase,'mode':mode,'clean_source':clean,'source_before':before,'source_after':after,'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
