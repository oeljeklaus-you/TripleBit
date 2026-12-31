"""Stage posting-run memo fixed direct compiler-only roles. No native or data."""
import hashlib,io,json,os,re,shlex,stat,struct,subprocess,sys,tarfile
from pathlib import Path
CONF={"branch":"validation/stage-posting-run-memo-matched-compile-only-20261231","folder":".github/benchmarks/stage-posting-run-memo","workflow":".github/workflows/stage-posting-run-memo-matched-compile-only.yml","macro":"TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO","product":{"src/storage/storage.cpp":{"old_blob":"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d","old_sha256":"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c","new_blob":"ee90a03525e11c12c525fa81a7a79e0e42d9c9e9","new_sha256":"af1b0e1a2808a936bd606057fd7c700e6bdbc02d3e61872f82733868b0ca0621","target_blocks":1},"src/storage/graph.hpp":{"old_blob":"597cec6b4f2e830e7920150bee26806b444e2dd9","old_sha256":"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c","new_blob":"f91b4cd4da5b37399a415a639df63c6f165b42c2","new_sha256":"8c2a137b09a1bce172664a7377febb7e7249dcc7349441e2f7225a23b65b4061","target_blocks":1},"src/storage/snapshot.cpp":{"old_blob":"fc8329302a1c93db32e651ebcd4153dcadd6b75b","old_sha256":"3aa0eb6106861dce613b93e5c7b69165634447b9966fd994439815e16be4d8ac","new_blob":"034e2c6c09b695d6581b9905d1de873164e5a084","new_sha256":"a4bb122f4d48ba75ef21936fd41e4c863ec907e71097ea8677c94cb11f7224fd","target_blocks":2}},"helper":{"repo_path":"tests/stage_posting_run_memo.cpp","sha256":"e4feba6505e5a6a2cbaa63238d787ea73325e184c84476e63cdb41d76e298f48","git_blob":"741bea43be1b1b09f78a889b3b552e5d4417fdaf"},"expected":{"repo_path":".github/benchmarks/stage-posting-run-memo/expected.txt","sha256":"f495af1c7e9e17e31b884bc0cef8fe3910b98f48e9887396ef395d4ca5eb8e57","git_blob":"f87ad24055768e796e2c8a3e399c2debe50cc1a6"},"verifier":{"repo_path":".github/benchmarks/stage-posting-run-memo/verify_focus.py","sha256":"faa3fd638f9d78cb3948a51312a6bcde04be53659660e1d231b5a58a97976ec2","git_blob":"4d95cce74b2b82ba0ff50ba61e82d36804307375"},"focused_source_manifest_sha256":"02011c8e9dbf33123e08a2a9ce067eb24b9e7e7951b121a11c4e26080e6c9702","independent_focused_source_sha256":["d6dc785fe1d34ffac6419e006b179160dd899d453e0c566a9f827154c88e3d06","e2b4dba33ff11016ca74be82e22eeaa1bbdcb3e580d6ca166c0aabf1d77d62e8"],"prior_direct_warning_artifacts":[{"file":"default","sha256":"e0209e3f3578c473b379ca7a1dfc96f25626bd34a130c15f21bb00d8f72a5f62"},{"file":"diagnostic","sha256":"d41b185a48fafb4e4371fba99c67f1795443b13beb4494701d6ca2e57ba9a079"}]}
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
        elif p==source and source==work/'focus.cpp':
            need(sha(read(p))==CONF['helper']['sha256'],'exact common helper')
        else:
            need(str(p).startswith(('/usr/include/','/usr/lib/')),'permitted ordinary system dependency')
            external[str(p)]=sha(read(p,empty=True))
    return {'paths':[str(p) for p in paths],'repo':internal,'system':external,'sha256':sha(raw)}
EXACT_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
def verify_elf_raw(raw):
    need(type(raw) is bytes and 64<=len(raw)<=MEMBER and raw[:7]==b'\x7fELF\x02\x01\x01','exact ELF64 LE header')
    h=struct.unpack_from('<HHIQQQIHHHHHH',raw,16)
    need(h[:3]==(3,62,1) and h[7]==64 and h[8]==56 and 0<h[9]<=64 and 64<=h[4]<=len(raw) and h[9]*56<=len(raw)-h[4],'bounded x86-64 PIE program headers')
    ph=[struct.unpack_from('<IIQQQQQQ',raw,h[4]+56*i) for i in range(h[9])]
    need(all(p[2]<=len(raw) and p[5]<=len(raw)-p[2] and p[5]<=p[6] for p in ph),'bounded program spans')
    stack=[p for p in ph if p[0]==0x6474e551];inter=[p for p in ph if p[0]==3]
    need(len(stack)==1 and stack[0][1]==6 and len(inter)==1 and raw[inter[0][2]:inter[0][2]+inter[0][5]]==b'/lib64/ld-linux-x86-64.so.2\0','exact NX stack and interpreter')
    need(not any(p[0]==1 and p[1]&3==3 for p in ph),'no writable executable load')
    dy=[p for p in ph if p[0]==2]
    need(len(dy)==1 and dy[0][5]>0 and dy[0][5]%16==0,'bounded dynamic segment')
    tags={}
    for off in range(dy[0][2],dy[0][2]+dy[0][5],16):
        k,v=struct.unpack_from('<qQ',raw,off);tags.setdefault(k,[]).append(v)
        if k==0:break
    need(0 in tags and 15 not in tags and 29 not in tags and len(tags.get(5,[]))==len(tags.get(10,[]))==len(tags.get(0x6ffffffb,[]))==1 and tags[0x6ffffffb][0]&0x08000000,'exact PIE dynamic flags; no search paths')
    st,n=tags[5][0],tags[10][0]
    loads=[p for p in ph if p[0]==1 and p[3]<=st and st-p[3]<=p[5] and n<=p[5]-(st-p[3])]
    need(len(loads)==1 and n>0,'bounded dynamic string table')
    p=loads[0];start=p[2]+st-p[3];table=raw[start:start+n]
    libs=[]
    for off in tags.get(1,[]):
        need(0<=off<len(table) and b'\0' in table[off:],'bounded NEEDED name')
        libs.append(table[off:].split(b'\0',1)[0].decode('ascii'))
    need(libs==EXACT_NEEDED,'exact dynamic dependency inventory')
    return {'type':3,'machine':62,'program_headers':len(ph),'stack_flags':6,'no_wx_load':True,'no_rpath':True,'needed':libs}
def elf(path,work):
    raw=read(path);proof=verify_elf_raw(raw)
    head=command([READELF,'-h','-W','-l',path],work).decode('ascii');dyn=command([READELF,'-dW',path],work).decode('ascii')
    need('ELF64' in head and 'Advanced Micro Devices X86-64' in head and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',head) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in head,'exact textual ELF64 x86-64 PIE')
    stack=[r for r in head.splitlines() if r.strip().startswith('GNU_STACK')]
    need(len(stack)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stack[0]),'non-executable textual stack')
    need(not re.search(r'\((?:RPATH|RUNPATH)\)',dyn),'no textual RPATH/RUNPATH')
    needed=re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dyn)
    need(needed==proof['needed'],'exact raw/textual dynamic agreement')
    return pin(raw),head,dyn,proof
WARNINGS={"src/sparql/sparql_update.cpp":["{SRC}/src/sparql/sparql_update.cpp:58:54: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","   58 |     std::unique_ptr<std::FILE, decltype(&std::fclose)> file_;","      |                                                      ^"],"src/query/algebra.cpp":["In file included from {SRC}/src/query/algebra.cpp:6:","{SRC}/src/common/external_sort.hpp:127:67: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","  127 |     using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;","      |                                                                   ^"],"src/query/execution.cpp":["In file included from {SRC}/src/query/dataset_merge.hpp:4,","                 from {SRC}/src/query/execution.cpp:2:","{SRC}/src/common/external_sort.hpp:127:67: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","  127 |     using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;","      |                                                                   ^"],"src/storage/wal_changes.cpp":["In file included from {SRC}/src/storage/wal_changes.cpp:2:","{SRC}/src/storage/scratch_index_file.hpp:61:54: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","   61 |     std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};","      |                                                      ^"],"src/storage/wal_dictionary.cpp":["In file included from {SRC}/src/storage/wal_dictionary.cpp:2:","{SRC}/src/storage/scratch_index_file.hpp:61:54: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","   61 |     std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};","      |                                                      ^"],"src/storage/snapshot.cpp":["In file included from {SRC}/src/storage/snapshot.cpp:5:","{SRC}/src/common/external_sort.hpp:127:67: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","  127 |     using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;","      |                                                                   ^","{SRC}/src/storage/snapshot.cpp:237:63: warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]","  237 | using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;","      |                                                               ^"],"src/cli/main.cpp":["{SRC}/src/cli/main.cpp: In function ‘void {anonymous}::maintenance_progress_line(const std::string&)’:","{SRC}/src/cli/main.cpp:1224:18: warning: ignoring return value of ‘ssize_t write(int, const void*, size_t)’ declared with attribute ‘warn_unused_result’ [-Wunused-result]"," 1224 |     (void)::write(STDERR_FILENO, line.data(), line.size());","      |           ~~~~~~~^~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~"]}

PHASES={
    'default':(('baseline','base',None),('undefined','candidate',None)),
    'zero':(('undefined','candidate',None),('off','candidate',0)),
    'matched':(('off','candidate',0),('on','candidate',1)),
}
TARGET_CHANGED={'src/storage/storage.cpp','src/storage/snapshot.cpp'}
def macro_flags(mode):
    need(mode is None or type(mode) is int and mode in (0,1),'exact absent or integer 0/1 role')
    return [] if mode is None else ['-D'+CONF['macro']+'='+str(mode)]

def project_undefined(raw):
    # Exact nested directive handling for only this private macro. Nested
    # original endpoint-delta directives remain byte-for-byte preserved.
    target=('#if defined('+CONF['macro']+') && '+CONF['macro']+' == 1\n').encode()
    out=[];depth=0;take=True;count=0
    for line in raw.splitlines(keepends=True):
        if depth==0:
            if line==target:depth=1;take=False;count+=1
            else:out.append(line)
            continue
        if re.match(rb'#(?:if|ifdef|ifndef)\b',line):
            depth+=1
            if take:out.append(line)
        elif line==b'#endif\n':
            depth-=1
            if depth==0:take=True
            elif take:out.append(line)
        elif line==b'#else\n' and depth==1:
            need(not take,'at most one target else');take=True
        elif take:out.append(line)
    need(depth==0 and CONF['macro'].encode() not in b''.join(out),'closed exact private macro projection')
    return b''.join(out),count

def compile_recipe(source,obj,include_private,work,mode):
    src=work/'source'
    return [GXX,'-I'+str(src/'include')]+(['-I'+str(src/'src')] if include_private else [])+macro_flags(mode)+['-O3','-DNDEBUG','-std=c++20','-MD','-MF',str(obj)+'.d','-c',str(source),'-o',str(obj)]

def link_recipe(obj,exe,archive):
    return [GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]

def recipes_for(work,mode):
    src=work/'source';build=work/'build'
    names=[build/(Path(n).name+'.o') for n in CORE]
    archive=build/'libtriplebit_core.a'
    rows=[compile_recipe(src/n,q,True,work,mode) for n,q in zip(CORE,names)]
    rows += [[AR,'qc',str(archive),*[str(p) for p in names]],[RANLIB,str(archive)]]
    rows += [compile_recipe(src/'src/cli/main.cpp',build/'cli.o',False,work,mode),link_recipe(build/'cli.o',build/'ordinary',archive)]
    rows += [compile_recipe(work/'focus.cpp',build/'focus.o',True,work,mode),link_recipe(build/'focus.o',build/'focus',archive)]
    need(len(rows)==27 and sum('-c' in a for a in rows)==23,'all actual21 core + CLI + focus, fixed archive/link')
    return rows

def expected_compiler_log(recipes,work):
    src=work/'source';lines=[]
    for argv in recipes:
        lines.append(shlex.join(argv))
        if argv[0]==GXX and '-c' in argv:
            source=Path(argv[argv.index('-c')+1])
            if source==work/'focus.cpp':continue
            need(source.is_relative_to(src),'exact staged compiler source')
            rel=source.relative_to(src).as_posix()
            need(rel in set(CORE)|{'src/cli/main.cpp'},'exact compiler source inventory')
            lines.extend(x.replace('{SRC}',str(src)) for x in WARNINGS.get(rel,[]))
    return ('\n'.join(lines)+'\n').encode('utf-8')

def check_compiler_log(raw,recipes,work,mode):
    need(recipes==recipes_for(work,mode),'exact prescribed direct compiler/archive/link argv')
    expected=expected_compiler_log(recipes,work)
    need(type(raw) is bytes and len(raw)<=LOG and raw==expected,'exact ordered direct raw compiler commands and closed prior actual diagnostic grammar')
    return {'commands':27,'core':21,'cli':1,'focus':1,'compile_commands':23,'archive_commands':2,'link_commands':2,
            'diagnostic_lines':sum(len(v) for v in WARNINGS.values()),'sha256':sha(raw)}

def role(repo,commit,mode,phase,work,out):
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    before=stage(repo,commit,src,expected,dirs);build.mkdir()
    need(sha(read(work/'focus.cpp'))==CONF['helper']['sha256'],'exact common source before role')
    recipes=[];log=out/'compiler.log';objects={}
    def compile(source,obj,private):
        d=Path(str(obj)+'.d')
        args=compile_recipe(source,obj,private,work,mode)
        record_compile(args,build,log,recipes)
        checked_size(obj.lstat(),MEMBER);checked_size(d.lstat(),LOG)
        deps=dependencies(d,obj,src,expected,source,work)
        return {'file':obj.name,**pin(read(obj)),'dependencies':deps}
    for p in CORE:
        q=build/(Path(p).name+'.o')
        objects[p]=compile(src/p,q,True)
    names=[build/objects[p]['file'] for p in CORE]
    archive=build/'libtriplebit_core.a'
    record_compile([AR,'qc',str(archive),*[str(p) for p in names]],build,log,recipes)
    record_compile([RANLIB,str(archive)],build,log,recipes)
    expected_files={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name}
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)==expected_files,'exact complete core object/dependency/archive inventory')
    checked_size(archive.lstat(),MEMBER)
    members=command([AR,'t',archive],build).decode('ascii').splitlines()
    need(members==[p.name for p in names] and len(set(members))==21,'ordered actual archive members')
    for p in names:need(command([AR,'p',archive,p.name],build)==read(p),'exact raw object/archive equality')
    result={'phase':phase,'mode':mode,'source_commit':commit,'source_before':before,'objects':objects,'archive':pin(read(archive))}
    for name,source,exe,private in (('cli',src/'src/cli/main.cpp',build/'ordinary',False),('focus',work/'focus.cpp',build/'focus',True)):
        obj=build/(name+'.o')
        entry=compile(source,obj,private)
        record_compile(link_recipe(obj,exe,archive),build,log,recipes)
        binary,head,dyn,elfproof=elf(exe,build)
        result[name]={'entry':entry,'binary':binary,'elf':elfproof}
        expected_files.update({obj.name,obj.name+'.d',exe.name})
        for p in (obj,Path(str(obj)+'.d'),exe):
            (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
        (out/(name+'-elf-headers.txt')).write_text(head)
        (out/(name+'-elf-dynamic.txt')).write_text(dyn)
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)==expected_files,'exact complete final core, CLI and focus objects, dependencies, archive and executables')
    for p in (archive,*[Path(str(v)+'.d') for v in names]):
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    result['recipes']=recipes
    result['actual_compiler_log']=check_compiler_log(read(log,LOG),recipes,work,mode)
    after=source_check(src,expected,dirs)
    need(after==before and sha(read(work/'focus.cpp'))==CONF['helper']['sha256'],'complete source and common helper pre/post equality')
    result['source_after']=after
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result

def closure_pair(a,b,phase):
    changed_repo=CONF['product'] if phase=='default' else {}
    pairs=[(a['objects'][p]['dependencies'],b['objects'][p]['dependencies']) for p in CORE]
    pairs += [(a[n]['entry']['dependencies'],b[n]['entry']['dependencies']) for n in ('cli','focus')]
    for left,right in pairs:
        need(left['paths']==right['paths'] and left['system']==right['system'] and left['sha256']==right['sha256'] and set(left['repo'])==set(right['repo']),'exact same raw dependency paths/system and source inventory')
        for k,v in left['repo'].items():
            if k in changed_repo:
                need(v==changed_repo[k]['old_blob'] and right['repo'][k]==changed_repo[k]['new_blob'],'exact permitted original product dependency source replacement')
            else:need(right['repo'][k]==v,'exact unchanged repository dependency blob')
    return True

def compare_roles(a,b,phase):
    need(phase in PHASES,'fixed phase')
    need(macro_flags(a['mode'])==macro_flags(PHASES[phase][0][2]) and macro_flags(b['mode'])==macro_flags(PHASES[phase][1][2]),'exact role modes')
    need(closure_pair(a,b,phase),'exact dependency closure')
    if phase!='default':need(a['source_before']==b['source_before'] and a['source_commit']==b['source_commit'],'same exact candidate role source')
    same=[p for p in CORE if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE if p not in same]
    entry_equal={n:all(a[n]['entry'][k]==b[n]['entry'][k] for k in ('bytes','sha256')) for n in ('cli','focus')}
    binary_equal={n:a[n]['binary']==b[n]['binary'] for n in ('cli','focus')}
    elf_equal=all(a[n]['elf']==b[n]['elf'] for n in ('cli','focus'))
    archive_equal=a['archive']==b['archive']
    expected=not changed and all(binary_equal.values()) and archive_equal if phase!='matched' else set(changed)==TARGET_CHANGED and not any(binary_equal.values()) and not archive_equal
    return {'phase':phase,'same_core':same,'changed_core':changed,'entry_equal':entry_equal,'archive_equal':archive_equal,
            'binary_equal':binary_equal,'elf_equal':elf_equal,'dependency_closure':True,'native':False,
            'status':'PASS_STATIC_ONLY' if expected and elf_equal and all(entry_equal.values()) else 'HOLD_RAW_CLOSURE'}

ROLE_FILES={'compiler.log','libtriplebit_core.a','cli.o','cli.o.d','ordinary','focus.o','focus.o.d','focus','cli-elf-headers.txt','cli-elf-dynamic.txt','focus-elf-headers.txt','focus-elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE}
ROOT_FILES={'comparison.json','source.json','SHA256SUMS'}
def artifact_gate(path,phase,complete=False,checksum=True):
    need(phase in PHASES and path.name=='posting-run-memo-static-'+phase,'exact fixed phase evidence path')
    leaves,dirs=walk(path,MEMBER)
    roles={x[0] for x in PHASES[phase]}
    need(dirs<=roles,'exact bounded role directories')
    allowed=ROOT_FILES|{r+'/'+n for r in roles for n in ROLE_FILES}
    need(set(leaves)<=allowed,'bounded exact known evidence paths')
    for p,(_,size,_) in leaves.items():
        need(size<=(LOG if Path(p).name.endswith(('.log','.txt','.d','.json')) or p=='SHA256SUMS' else MEMBER),'bounded evidence size')
    need(sum(v[1] for v in leaves.values())<=TOTAL and len(leaves)<=len(allowed),'bounded total evidence')
    if complete:
        want=allowed if checksum else allowed-{'SHA256SUMS'}
        need(dirs==roles and set(leaves)==want,'complete successful exact evidence inventory')
    return leaves

def main(phase):
    need(phase in PHASES,'fixed compile-only phase')
    repo=Path.cwd().resolve();head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+CONF['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first dedicated source identity')
    need(git(repo,'show','-s','--format=%P','HEAD').decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE and git(repo,'status','--porcelain')==b'','exact clean sole parent')
    old,od=inventory(git(repo,'ls-tree','-r','-z',BASE));new,nd=inventory(git(repo,'ls-tree','-r','-z',head))
    additions={CONF[k]['repo_path'] for k in ('helper','expected','verifier')}|{CONF['folder']+'/compile.py',CONF['workflow']}
    need(len(old)==1491 and len(od)==52 and len(new)==1496 and len(nd)==54 and set(new)==set(old)|additions and {p for p in old if old[p]!=new[p]}==set(CONF['product']),'exact three product replacements and five validation additions')
    need(git(repo,'ls-tree','-r',BASE,'.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r',head,'.github/workflows').splitlines() if not x.endswith(b'\t'+CONF['workflow'].encode())),'exact inherited six workflows unchanged')
    for p,pins in CONF['product'].items():
        raw=read(repo/p)
        previous=git(repo,'show',BASE+':'+p)
        need(old[p]==pins['old_blob'] and new[p]==pins['new_blob'] and sha(raw)==pins['new_sha256'] and sha(previous)==pins['old_sha256'],'exact candidate and original source pins')
        projection,count=project_undefined(raw)
        need(projection==previous and count==pins['target_blocks'],'exact inactive original source reconstruction')
    for k in ('helper','expected','verifier'):
        p=CONF[k]['repo_path']
        need(new[p]==CONF[k]['git_blob'] and sha(read(repo/p))==CONF[k]['sha256'],'exact focused source and raw expected receiver')
    need(git(repo,'diff','--check',BASE,head)==b'','exact source whitespace before any compiler')
    for p,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(p).resolve(strict=True)))==h,'exact tool/library identity '+p)
    root=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    need(root.is_absolute() and stat.S_ISDIR(root.lstat().st_mode),'exact ordinary runner temp')
    # Each phase is a distinct job. Keep identical compile paths across
    # roles AND phases; independent raw artifact review compares repeated roles.
    work=root/'posting-run-memo-static-work';out=root/('posting-run-memo-static-'+phase)
    need(not work.exists() and not out.exists(),'fresh isolated phase paths')
    work.mkdir();out.mkdir()
    (out/'source.json').write_text(json.dumps({'head':head,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'parent':BASE,'phase':phase,'macro':CONF['macro'],'changed':CONF['product'],'tool_pins':TOOL_PINS,'lib_pins':LIBS,'helper':CONF['helper'],'expected':CONF['expected'],'verifier':CONF['verifier'],'focused_source_manifest_sha256':CONF['focused_source_manifest_sha256'],'independent_focused_source_sha256':CONF['independent_focused_source_sha256'],'prior_direct_warning_artifacts':CONF['prior_direct_warning_artifacts'],'native':False},sort_keys=True)+'\n')
    (work/'focus.cpp').write_bytes(read(repo/CONF['helper']['repo_path']))
    records={}
    for name,source,mode in PHASES[phase]:
        target=out/name;target.mkdir();records[name]=role(repo,BASE if source=='base' else head,mode,phase,work,target)
    a,b=(records[x[0]] for x in PHASES[phase]);report=compare_roles(a,b,phase)
    for p,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(p).resolve(strict=True)))==h,'exact post tool/library identity '+p)
    need(sha(read(work/'focus.cpp'))==CONF['helper']['sha256'],'exact common helper post identity')
    (out/'comparison.json').write_text(json.dumps(report,sort_keys=True)+'\n')
    leaves=artifact_gate(out,phase,complete=True,checksum=False)
    (out/'SHA256SUMS').write_text(''.join(sha(read(v[0],empty=True))+'  '+p+'\n' for p,v in sorted(leaves.items())))
    artifact_gate(out,phase,complete=True)
    need(report['status']=='PASS_STATIC_ONLY','raw closure HOLD, no native')
    print('POSTING_RUN_MEMO_MATCHED_COMPILE_ONLY '+phase+' 2x21+CLI+focus; no native')

def selftest():
    a=b'100644 blob '+b'1'*40+b'\ta/b\0';ex,dirs=inventory(a);need(ex=={'a/b':'1'*40} and dirs=={'a'},'pure expected inventory')
    for bad in (a[:-1],a+a,b'100755'+a[6:],a.replace(b'a/b',b'../b'),a.replace(b'blob',b'tree')):
        try:inventory(bad)
        except ValueError:pass
        else:raise AssertionError('invalid inventory accepted')
    for mode in (None,0,1):
        w=Path('/fixed/work');rows=recipes_for(w,mode)
        raw=expected_compiler_log(rows,w)
        need(check_compiler_log(raw,rows,w,mode)['compile_commands']==23,'pure exact direct compiler recipe')
        for a in rows:
            if '-c' in a:need([v for v in a if v.startswith('-D'+CONF['macro'])]==macro_flags(mode),'uniform actual compile macro')
        for bad in (raw+b'unknown output\n',raw.replace(b' -O3 ',b' -O2 ',1),raw.replace(b'warning:',b'error:',1),raw.replace(b'In file included from',b'unknown include',1)):
            try:check_compiler_log(bad,rows,w,mode)
            except ValueError:pass
            else:raise AssertionError('invalid direct compiler log accepted')
        altered=[r[:] for r in rows];altered[0].append('-DUNREVIEWED=1')
        try:check_compiler_log(raw,altered,w,mode)
        except ValueError:pass
        else:raise AssertionError('unknown recipe accepted')
    for bad in (False,True,-1,2,'0','1'):
        try:macro_flags(bad)
        except ValueError:pass
        else:raise AssertionError('invalid macro mode accepted')
    h=('#if defined('+CONF['macro']+') && '+CONF['macro']+' == 1\n').encode()
    fixture=b'old\n'+h+b'#ifdef OTHER\nnew\n#endif\n#else\nbase\n#endif\nend\n'
    need(project_undefined(fixture)==(b'old\nbase\nend\n',1),'exact nested inactive projection')
    for bad in (fixture[:-len(b'#endif\nend\n')],h+b'new\n#else\nbase\n#else\nother\n#endif\n'):
        try:project_undefined(bad)
        except ValueError:pass
        else:raise AssertionError('invalid private projection accepted')

    from copy import deepcopy
    def fake(mode):
        dep={'paths':['/same/source/src/storage/graph.hpp'],'system':{'/usr/include/test':'sys'},'repo':{'src/storage/graph.hpp':CONF['product']['src/storage/graph.hpp']['new_blob']},'sha256':'same'}
        obj={'bytes':1,'sha256':'same','dependencies':dep}
        r={'mode':mode,'source_commit':'candidate','source_before':{'digest':'candidate'},'objects':{n:deepcopy(obj) for n in CORE},'archive':{'bytes':2,'sha256':'arc'}}
        for n in ('cli','focus'):r[n]={'entry':deepcopy(obj),'binary':{'bytes':3,'sha256':n},'elf':{'safe':True}}
        return r
    def distinct(a):
        r=deepcopy(a);r['mode']=1
        for p in TARGET_CHANGED:r['objects'][p]['sha256']='changed-'+p
        r['archive']['sha256']='changed-arc'
        for n in ('cli','focus'):r[n]['binary']['sha256']='changed-'+n
        return r
    u=fake(None);z=fake(0);on=distinct(z)
    need(compare_roles(u,z,'zero')['status']=='PASS_STATIC_ONLY' and compare_roles(z,on,'matched')['status']=='PASS_STATIC_ONLY','pure exact zero/matched role models')
    base=deepcopy(u)
    base['source_commit']='base';base['source_before']={'digest':'base'}
    for v in [base['objects'][n] for n in CORE]+[base[n]['entry'] for n in ('cli','focus')]:
        v['dependencies']['repo']['src/storage/graph.hpp']=CONF['product']['src/storage/graph.hpp']['old_blob']
    need(compare_roles(base,u,'default')['status']=='PASS_STATIC_ONLY','pure default original source change only')
    bad=deepcopy(on);bad['objects'][CORE[0]]['sha256']='foreign'
    need(compare_roles(z,bad,'matched')['status']=='HOLD_RAW_CLOSURE','unrelated core change HOLD')
    bad=deepcopy(on);bad['focus']['entry']['sha256']='foreign'
    need(compare_roles(z,bad,'matched')['status']=='HOLD_RAW_CLOSURE','changed common helper HOLD')
    bad=deepcopy(z);bad['cli']['binary']['sha256']='foreign'
    need(compare_roles(u,bad,'zero')['status']=='HOLD_RAW_CLOSURE','zero ordinary ELF change HOLD')
    bad=deepcopy(on);bad['objects'][CORE[0]]['dependencies']['system']['/usr/include/test']='other'
    try:compare_roles(z,bad,'matched')
    except ValueError:pass
    else:raise AssertionError('foreign dependency accepted')
    bad=deepcopy(on);bad['mode']=True
    try:compare_roles(z,bad,'matched')
    except ValueError:pass
    else:raise AssertionError('boolean mode accepted')
    print('pure inventory / uniform absent0/1 / exact direct log / nested projection / three-phase closure; no compiler/native')

if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:
        selftest()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        phase=sys.argv[2]
        need(phase in PHASES,'fixed gate phase')
        root=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
        artifact_gate(root/('posting-run-memo-static-'+phase),phase)
    elif len(sys.argv)==2:
        main(sys.argv[1])
    else:raise SystemExit('exact compiler-only argv required')
