"""Exact fixed direct compiler-only packet. Never starts any generated executable."""
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS","helper":"tests/tlbc_focused.cpp"}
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
def report_link_failure(log,start,link):
    # Failure-only provider evidence, exact appended link output, no entire
    # compiler log or environment. Preserve original exception and no upload.
    try:
        raw=read(log,LOG);prefix=(shlex.join(link)+'\n').encode()
        need(type(start) is int and 0<=start<len(raw) and raw[start:].startswith(prefix),'exact failed-link log boundary')
        output=raw[start+len(prefix):];sample=output[:4096]
        print('TLBC_LINK_FAILURE_ONLY '+json.dumps({'bytes':len(output),'captured':len(sample),'truncated':len(output)>len(sample),'text':sample.decode('utf-8','backslashreplace')},ensure_ascii=True,separators=(',',':')),flush=True)
    except (OSError,ValueError,UnicodeError):
        print('TLBC_LINK_FAILURE_ONLY unavailable under original bounded log custody',flush=True)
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
HOOK_PATCH={"bytes":3888,"sha256":"5a0b8f5e760bec1b4eef035764b0f5401021c9a114708aed37fe29b77ec9b739","git_blob":"409478e1d96d79835c6547d8435fd889a10614c4"}
OVERLAY=[{"path":"src/query/algebra.cpp","base":{"bytes":182238,"sha256":"384ab124788081cb7dcb9bb27cdefacbf336e04dac27acb4cd813ef43a1b8955","git_blob":"1940d8bfb7b509dc35c4f1c1bcd4205b2d3f27f2"},"hook":{"bytes":183324,"sha256":"9c8ade011bdb94726e09b9c2c8ead2ce17f1e97877bea7e225dea10c24549a3d","git_blob":"8578ce5c3a2e2f8746fd5c501c4912c56fdf921e"}},{"path":"include/triplebit.hpp","base":{"bytes":94024,"sha256":"6282351b63a5834eaee58c4aacf31e949b84e1d07a774e954acee59682041935","git_blob":"9356be6b7a1e97e1f7d1a83572253cb3c1820241"},"hook":{"bytes":94177,"sha256":"de36cb84f4015cc7b4372b3dfe72ad16f7dc961aac848c140b9aa6e1bdbfa299","git_blob":"85c98320afa85fa562ec93f1bc03aba783642cc8"}},{"path":"src/storage/graph.hpp","base":{"bytes":13925,"sha256":"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c","git_blob":"597cec6b4f2e830e7920150bee26806b444e2dd9"},"hook":{"bytes":14081,"sha256":"d986680577430767657b8c804352f7e47f2f5a6a3c1218450b4809a5f413c130","git_blob":"d5d4126ca59f65bc89c83f07680642f179b98ba2"}},{"path":"src/storage/storage.cpp","base":{"bytes":41272,"sha256":"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c","git_blob":"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d"},"hook":{"bytes":41576,"sha256":"0dcefa86b0777d856815860a131888ead63be446f407a3788e087de9e6cf2034","git_blob":"29d1d05b39fcaf46a409bd761aafc9e090007932"}}]
def apply_hook(raw,patch,path):
    row=next(v for v in OVERLAY if v['path']==path)
    need({**pin(raw),'git_blob':blob(raw)}==row['base'],'exact clean product source')
    need({**pin(patch),'git_blob':blob(patch)}==HOOK_PATCH,'exact diagnostic overlay pin')
    packet=json.loads(patch.decode('utf-8','strict'))
    need(type(packet) is dict and set(packet)=={'base_tree','macro','paths'} and packet['base_tree']=='61e715ac74f2768aae126402f7448b31c6a71d09' and packet['macro']=='TRIPLEBIT_TEST_TLBC_FOCUSED' and type(packet['paths']) is dict and set(packet['paths'])=={v['path'] for v in OVERLAY},'closed diagnostic overlay')
    original=raw.decode('utf-8','strict');modified=original
    edits=packet['paths'][path]
    need(type(edits) is list and len(edits)==(6 if path=='src/query/algebra.cpp' else 1) and all(type(e) is dict and set(e)=={'old','replacement'} for e in edits),'exact overlay path edits')
    for edit in edits:
        need(type(edit['old']) is type(edit['replacement']) is str and modified.count(edit['old'])==1,'unique overlay anchor')
        modified=modified.replace(edit['old'],edit['replacement'],1)
    inverse=modified
    for edit in reversed(edits):
        need(inverse.count(edit['replacement'])==1,'unique exact overlay inverse')
        inverse=inverse.replace(edit['replacement'],edit['old'],1)
    need(inverse==original,'exact inverse')
    def off_inverse(source,macro):
        output=[];stack=[];live=True
        target='#if defined('+macro+') && '+macro+' == 1'
        for line in source.splitlines(keepends=True):
            if line.rstrip('\n')==target:
                stack.append((live,True));live=False;continue
            if line.startswith('#if'):
                stack.append((live,False))
            elif line.startswith('#else') and stack and stack[-1][1]:
                live=stack[-1][0];continue
            elif line.startswith('#endif') and stack:
                parent,ours=stack.pop()
                if ours:live=parent;continue
            if live:output.append(line)
        need(not stack,'balanced exact source inverse')
        return ''.join(output)
    diag_off=off_inverse(modified,'TRIPLEBIT_TEST_TLBC_FOCUSED')
    old_source=off_inverse(diag_off,'TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS').encode('utf-8')
    expected_old={'bytes':174589,'sha256':'ca141480b4acacb62dd041e21680b11cecbccee4606062611d5fe4b15b75ede9','git_blob':'75e0698d0219202fc8224f30b7c150a4bb46d258'} if path=='src/query/algebra.cpp' else row['base']
    need(diag_off==original and {**pin(old_source),'git_blob':blob(old_source)}==expected_old,'exact diagnostic absent/zero and product absent/zero source identity')
    b=modified.encode('utf-8')
    need({**pin(b),'git_blob':blob(b)}==row['hook'],'exact diagnostic source')
    return b
def role(repo,commit,mode,phase,work,out):
    src=work/'source'; build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    clean=stage(repo,commit,src,expected,dirs)
    patch=read(src/'.github/benchmarks/tlbc-focused/DIAGNOSTIC-ONLY-EDITS.json',LOG)
    for row in OVERLAY:
        name=row['path']; product=src/name
        need(expected[name]==row['base']['git_blob'],'exact clean overlay source')
        raw=apply_hook(read(product),patch,name)
        product.write_bytes(raw);expected[name]=row['hook']['git_blob']
    before=source_check(src,expected,dirs);build.mkdir()
    need(type(mode) is int and mode in (0,1),'exact binary mode')
    flags=(['-D'+CONF['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_TLBC_FOCUSED=1','-O3','-DNDEBUG','-std=c++20']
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
