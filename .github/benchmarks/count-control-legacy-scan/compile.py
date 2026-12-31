"""Exact fixed direct compiler-only packet. Never starts any generated executable."""
import hashlib,io,json,os,re,shlex,stat,subprocess,sys,tarfile
from pathlib import Path
CONF={"branch":"validation/count-control-legacy-scan-compile-only-20261231","folder":".github/benchmarks/count-control-legacy-scan","workflow":".github/workflows/count-control-legacy-scan-compile-only.yml","macro":"TRIPLEBIT_PRIVATE_COUNT_CONTROL_LEGACY_SCAN_DECODE","product":{"src/storage/scan.cpp":{"old_blob":"57f1d8f80a81c98c6dbd8db47a265d57da942c16","new_blob":"2b117179e9a458fd255bbb2b4f8ebe4c20e4097d","new_sha256":"fe4e48bc6c2f381fc51c595afa6d8f32f479cc93385216fadda975bd063981c2","undefined_sha256":"30c6b14e14dc68b1b9fe585d3a7cd5261d7836b285ee6dfa28ee7edef0d84316","defined_sha256":"6b256cf4fe056f8e2f5699fd81feeed8578b44e93aef16a2b07ea7cadf5c611b","defined_blob":"29c3ad89e70a281c46f164fd6f188effd79d7277"}}}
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
def role(repo,commit,mode,phase,work,out):
    src=work/'source';build=work/'build';need(not src.exists() and not build.exists(),'fresh identical role paths')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',commit))
    before=stage(repo,commit,src,expected,dirs);build.mkdir()
    flags=['-O3','-DNDEBUG','-std=c++20']
    need(mode is None or type(mode) is int and mode==1,'only undefined or defined diagnostic mode')
    recipes=[];log=out/'compiler.log';objects={}
    def compile(source,obj,include_private):
        d=Path(str(obj)+'.d')
        macro=scan_macro(mode,source==src/'src/storage/scan.cpp')
        args=[GXX,'-I'+str(src/'include')]+(['-I'+str(src/'src')] if include_private else [])+macro+flags+['-MD','-MF',str(d),'-c',str(source),'-o',str(obj)]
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
    leaves,ds=walk(build,MEMBER);need(not ds and set(leaves)==expected_files,'exact complete core object/dependency/archive inventory')
    checked_size(archive.lstat(),MEMBER)
    members=command([AR,'t',archive],build).decode('ascii').splitlines()
    need(members==[p.name for p in names] and len(set(members))==21,'ordered actual archive members')
    for p in names:need(command([AR,'p',archive,p.name],build)==read(p),'exact raw object/archive equality')
    result={'phase':phase,'mode':mode,'source_before':before,'objects':objects,'archive':pin(read(archive))}
    obj=build/'entry.o'
    entry=compile(src/'src/cli/main.cpp',obj,False);exe=build/'ordinary'
    link=[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    record_compile(link,build,log,recipes)
    leaves,ds=walk(build,MEMBER);need(not ds and set(leaves)==expected_files|{'entry.o','entry.o.d',exe.name},'exact complete final object/dependency/archive/executable inventory')
    result['entry']=entry;result['binary'],head,dyn,result['needed']=elf(exe,build)
    # Evidence archive contains all raw core object bytes; copy entry object, ELF and exact .d receipts.
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dyn)
    result['recipes']=recipes
    after=source_check(src,expected,dirs);need(after==before,'complete source pre/post equality')
    result['source_after']=after
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    # Remove only private known staging dirs within fixed runner temp. Do not invoke any product/helper.
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
def artifact_gate(path):
    leaves,dirs=walk(path,MEMBER)
    need(dirs<=({'baseline','undefined'} if path.name.endswith('-default') else {'control','legacy'}),'exact bounded role directories')
    allowed={'compiler.log','libtriplebit_core.a','entry.o','entry.o.d','ordinary','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE}
    for p,(_,size,_) in leaves.items():
        q=Path(p)
        if len(q.parts)==1:need(p in {'comparison.json','SHA256SUMS','source.json'},'bounded root evidence path')
        else:need(len(q.parts)==2 and q.parent.as_posix() in dirs and q.name in allowed,'bounded role evidence path')
        need(size<=(LOG if q.name.endswith(('.log','.txt','.d','.json')) else MEMBER),'bounded evidence size')
    need(sum(v[1] for v in leaves.values())<=TOTAL and len(leaves)<=100,'bounded total evidence')
    return leaves
def scan_macro(mode,is_scan):
    need(mode is None or type(mode) is int and mode==1,'only absent or exact defined diagnostic macro')
    need(type(is_scan) is bool,'exact scan translation unit disposition')
    return ['-D'+CONF['macro']+'=1'] if mode==1 and is_scan else []
def project_scan(raw):
    word=CONF['macro'].encode()
    pattern=rb'#ifdef '+word+rb'\n([^\x00]*?)\n#else\n([^\x00]*?)\n#endif'
    matches=list(re.finditer(pattern,raw))
    need(len(matches)==2 and raw.count(b'#ifdef '+word+b'\n')==2,'exact two private diagnostic blocks')
    undefined=re.sub(pattern,lambda m:m.group(2),raw)
    defined=re.sub(pattern,lambda m:m.group(1),raw)
    need(word not in undefined and word not in defined,'no remaining diagnostic directive or caller')
    return undefined,defined
def selftest():
    a=b'100644 blob '+b'1'*40+b'\ta/b\0';ex,dirs=inventory(a);need(ex=={'a/b':'1'*40} and dirs=={'a'},'pure expected inventory')
    for bad in (a[:-1],a+a,b'100755'+a[6:],a.replace(b'a/b',b'../b'),a.replace(b'blob',b'tree')):
        try:inventory(bad)
        except ValueError:pass
        else:raise AssertionError('invalid inventory accepted')
    word=CONF['macro'].encode();p=b'#ifdef '+word+b'\nold\n#else\ncur\n#endif\n'
    need(project_scan(p+p)==(b'cur\ncur\n',b'old\nold\n'),'pure exact two-block inverse')
    for bad in (p,p+p+p,p.replace(b'#else',b'#elif xxx')+p):
        try:project_scan(bad)
        except ValueError:pass
        else:raise AssertionError('invalid diagnostic projection accepted')
    need(scan_macro(None,True)==scan_macro(None,False)==scan_macro(1,False)==[] and scan_macro(1,True)==['-D'+CONF['macro']+'=1'],'only private scan TU defined')
    for bad in (0,False,True,2,'1'):
        try:scan_macro(bad,True)
        except ValueError:pass
        else:raise AssertionError('invalid diagnostic mode accepted')
    print('pure inventory and exact source/macro pass; no compiler/native')
def main(phase):
    need(phase in ('default','diagnostic'),'fixed compile-only phase')
    repo=Path.cwd().resolve();head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+CONF['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first dedicated source identity')
    need(git(repo,'show','-s','--format=%P','HEAD').decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE and git(repo,'status','--porcelain')==b'','exact clean sole parent')
    old,od=inventory(git(repo,'ls-tree','-r','-z',BASE));new,nd=inventory(git(repo,'ls-tree','-r','-z',head))
    script=CONF['folder']+'/compile.py'
    additions={script,CONF['workflow']}
    need(len(old)==1491 and set(new)==set(old)|additions and {p for p in old if old[p]!=new[p]}==set(CONF['product']),'exact one scan replacement and two validation additions')
    for p,pins in CONF['product'].items():need(old[p]==pins['old_blob'] and new[p]==pins['new_blob'] and sha(read(repo/p))==pins['new_sha256'],'exact candidate product pins')
    scan=read(repo/'src/storage/scan.cpp');base=git(repo,'show',BASE+':src/storage/scan.cpp')
    pins=CONF['product']['src/storage/scan.cpp']
    undo,legacy=project_scan(scan)
    need(undo==base and sha(undo)==pins['undefined_sha256'] and sha(legacy)==pins['defined_sha256'] and blob(legacy)==pins['defined_blob'],'exact original undefined and exact two-hunk legacy source')
    need(git(repo,'diff','--check',BASE,head)==b'','exact parent diff whitespace before any compiler')
    for p,h in {**TOOL_PINS,**LIBS}.items():need(sha(read(Path(p).resolve(strict=True)))==h,'exact tool/library identity '+p)
    root=Path(os.environ['RUNNER_TEMP']).resolve();work=root/('count-control-scan-work-'+phase);out=root/('count-control-scan-static-'+phase)
    need(not work.exists() and not out.exists(),'fresh isolated phase paths');work.mkdir();out.mkdir()
    (out/'source.json').write_text(json.dumps({'head':head,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'parent':BASE,'phase':phase,'macro':CONF['macro'],'changed':CONF['product'],'tool_pins':TOOL_PINS,'lib_pins':LIBS},sort_keys=True)+'\n')
    specs=[('baseline',BASE,None),('undefined',head,None)] if phase=='default' else [('control',head,None),('legacy',head,1)]
    records={}
    for name,commit,mode in specs:
        target=out/name;target.mkdir();records[name]=role(repo,commit,mode,phase,work,target)
    a,b=(records[x[0]] for x in specs)
    same=[p for p in CORE if (a['objects'][p]['sha256'],a['objects'][p]['bytes'])==(b['objects'][p]['sha256'],b['objects'][p]['bytes'])]
    entry_equal=(a['entry']['sha256'],a['entry']['bytes'])==(b['entry']['sha256'],b['entry']['bytes'])
    archive_equal=a['archive']==b['archive'];binary_equal=a['binary']==b['binary'];needed_equal=a['needed']==b['needed']
    report={'phase':phase,'same_core':same,'changed_core':[p for p in CORE if p not in same],'entry_equal':entry_equal,'archive_equal':archive_equal,'binary_equal':binary_equal,'needed_equal':needed_equal,'native':False,'status':'PASS_STATIC_ONLY' if (needed_equal and (len(same)==21 and entry_equal and archive_equal and binary_equal if phase=='default' else len(same)==20 and 'src/storage/scan.cpp' not in same and entry_equal and not archive_equal and not binary_equal)) else 'HOLD_RAW_CLOSURE'}
    (out/'comparison.json').write_text(json.dumps(report,sort_keys=True)+'\n')
    leaves=artifact_gate(out)
    (out/'SHA256SUMS').write_text(''.join(sha(read(v[0],empty=True))+'  '+p+'\n' for p,v in sorted(leaves.items())))
    artifact_gate(out)
    need(report['status']=='PASS_STATIC_ONLY','raw closure HOLD, no native')
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:selftest()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':artifact_gate(Path(sys.argv[2]))
    elif len(sys.argv)==2:main(sys.argv[1])
    else:raise SystemExit('exact compile-only argv required')
