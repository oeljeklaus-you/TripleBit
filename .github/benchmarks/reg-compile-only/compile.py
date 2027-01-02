"""Exact fixed direct compiler-only packet. Never starts any generated executable."""
import hashlib,io,json,os,re,selectors,shlex,signal,stat,subprocess,sys,tarfile,time
from pathlib import Path
CONF={"macro":"TRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP","helper":"tests/reg_focused.cpp"}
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
# Source-only compiler process-group qualification, separate from the original
# native guard. Same exact owned-group/census/cleanup functions as donor.
def terminal_unreaped(pid):
    # WNOWAIT retains the child PID and its session/group identity until final reap.
    info=os.waitid(os.P_PID,pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    need(info is None or (info.si_pid==pid and info.si_code in (os.CLD_EXITED,os.CLD_KILLED,os.CLD_DUMPED)),'exact unreaped terminal child identity')
    return info is not None

def owned_group(pid):
    terminal_unreaped(pid) # ChildProcessError if ownership has been lost.
    need(os.getpgid(pid)==pid and os.getsid(pid)==pid,'exact own unreaped session/group')

def group_members(pid,deadline):
    owned_group(pid)
    members=set();leader=False;seen=0
    with os.scandir('/proc') as processes:
        for p in processes:
            if not p.name.isascii() or not p.name.isdigit():continue
            seen+=1
            need(seen<=4096 and time.monotonic()<deadline,'bounded process-group verification')
            q=Path('/proc')/p.name/'stat'
            try:
                # Read only minimal process stat fields for group/session identity.
                with q.open('rb') as f:data=f.read(4097)
            except (FileNotFoundError,ProcessLookupError):continue
            need(0<len(data)<=4096,'bounded process stat')
            close=data.rfind(b')')
            need(close>0 and data.startswith(p.name.encode()+b' ('),'exact process stat PID')
            fields=data[close+1:].split()
            need(len(fields)>=4 and fields[2].isdigit() and fields[3].isdigit(),'exact group/session stat fields')
            # Never silently ignore a process in our session that changed groups.
            if int(fields[3])==pid:need(int(fields[2])==pid,'unexpected alternate group in owned session')
            if int(fields[2])!=pid:continue
            need(int(fields[3])==pid,'same owned session')
            if int(p.name)==pid:leader=True
            else:members.add(int(p.name))
    need(leader and time.monotonic()<deadline,'unreaped group leader still present within deadline')
    return members

def signal_owned(pid,sig,deadline):
    owned_group(pid)
    need(time.monotonic()<deadline,'fixed cleanup deadline after group ownership check')
    os.killpg(pid,sig)

def wait_body(pid,deadline):
    owned_group(pid)
    while time.monotonic()<deadline:
        if terminal_unreaped(pid):return time.monotonic()<=deadline
        time.sleep(min(0.02,max(0,deadline-time.monotonic())))
    return False

def group_state(pid,deadline):
    try:return terminal_unreaped(pid),group_members(pid,deadline)
    except (ValueError,OSError):return None,None

def group_done(st):return st[0] is True and st[1]==set()

def await_group(pid,deadline):
    while time.monotonic()<deadline:
        st=group_state(pid,deadline)
        if group_done(st):return st
        if st==(None,None):return st
        time.sleep(min(0.02,max(0,deadline-time.monotonic())))
    return None,None

def cleanup_group(child,body_ok,deadline):
    pid=child.pid
    receipt={'pid':pid,'body_completed':body_ok,'term_sent':False,'kill_sent':False,'initial_survivors':None,'leader_reaped':False,'absence_verified':False,'status':'HOLD'}
    code=None
    try:
        owned_group(pid)
        st=group_state(pid,deadline)
        if st[1] is not None:receipt['initial_survivors']=len(st[1])
        # Even a wrapper that exits 0 with surviving descendants is not a pass.
        hold=not body_ok or not group_done(st)
        if not group_done(st):
            # Both signals target only the still-owned, unreaped child session.
            need(time.monotonic()<deadline,'cleanup deadline before TERM')
            signal_owned(pid,signal.SIGTERM,deadline);receipt['term_sent']=True
            st=await_group(pid,min(deadline,time.monotonic()+2))
            if not group_done(st):
                need(time.monotonic()<deadline,'cleanup deadline before KILL')
                signal_owned(pid,signal.SIGKILL,deadline);receipt['kill_sent']=True
                st=await_group(pid,deadline)
        need(group_done(st) and time.monotonic()<deadline,'owned group members unverified at fixed deadline')
        # Only reap after positively observing the leader terminal and no other group members.
        code=child.wait(timeout=max(0,deadline-time.monotonic()));receipt['leader_reaped']=True
        try:os.killpg(pid,0)
        except ProcessLookupError:receipt['absence_verified']=True
        else:raise RuntimeError('group absence unverified after reap; no signal to possibly reused PID')
        need(time.monotonic()<=deadline,'fixed total watchdog deadline')
        if not hold:receipt['status']='CLEAN'
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        receipt['error']=type(exc).__name__+': '+str(exc)
    return code,receipt

def preserve_first(first,cleanup):
    if first is not None:raise first from cleanup
    raise cleanup

class CaptureOverflow(ValueError):
    def __init__(self,cap,observed):
        super().__init__('bounded compiler stdout capture HOLD')
        self.cap=cap;self.observed_at_least=observed
_ROLE_CUSTODY=None
_ACTIVE_ROLE=None
def command_policy(argv,work,merged):
    need(type(argv) is list and len(argv)>0 and all(type(x) is str and '\0' not in x and '\n' not in x for x in argv) and type(merged) is bool and work.is_absolute(),'exact fixed tool argv')
    executable=argv[0];tail=argv[1:]
    if not merged:
        if executable=='/usr/bin/git':
            need(tail in (['ls-tree','-r','-z',BASE],['-c','tar.umask=0022','archive','--format=tar',BASE]),'allowed fixed source Git query')
            return SOURCE
        if executable==AR:
            archive=str(work/'libtriplebit_core.a')
            need(tail==['t',archive] or (len(tail)==3 and tail[:2]==['p',archive] and tail[2] in [Path(p).name+'.o' for p in CORE]),'allowed fixed archive probe')
            return MEMBER if tail[0]=='p' else LOG
        if executable==READELF:
            target=str(work/'focus')
            need(tail in (['-h','-W','-l',target],['-dW',target]),'allowed fixed readelf probe')
            return LOG
        raise ValueError('noncompiler probe executable forbidden')
    need(_ACTIVE_ROLE in ROLES,'compiler command requires exact active role')
    objects=[str(work/(Path(p).name+'.o')) for p in CORE];archive=str(work/'libtriplebit_core.a')
    if executable==AR:
        need(tail==['qc',archive,*objects],'fixed archive creation')
    elif executable==RANLIB:
        need(tail==[archive],'fixed archive index')
    elif executable==GXX:
        link=['-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(work/'focus.o'),'-o',str(work/'focus'),archive,*LIBS]
        if tail!=link:
            src=work.parent/'source'
            accepted=[]
            for path in CORE+[CONF['helper']]:
                is_helper=path==CONF['helper'];obj=work/('focus.o' if is_helper else Path(path).name+'.o')
                for mode in (_ACTIVE_ROLE,):
                    accepted.append(['-I'+str(src/'include'),'-I'+str(src/'src'),*role_flags(mode,is_helper),'-MD','-MF',str(obj)+'.d','-c',str(src/path),'-o',str(obj)])
            need(tail in accepted,'fixed compile command and role flags')
    else:raise ValueError('compiler executable forbidden')
    return LOG
def drain_owned(read_once,wait_ready,terminal,now,sleep,deadline,cap):
    need(type(cap) is int and 0<=cap<=SOURCE,'bounded parent capture')
    out=bytearray();eof=False
    while True:
        need(now()<deadline,'fixed compiler body deadline')
        if not eof:
            data=read_once(min(65536,cap-len(out)+1))
            if data is not None:
                need(type(data) is bytes and len(data)<=min(65536,cap-len(out)+1),'bounded pipe read')
                if data:
                    if len(data)>cap-len(out):raise CaptureOverflow(cap,len(out)+len(data))
                    out.extend(data)
                else:eof=True
                # Keep draining already available bytes after leader exit.
                if data:continue
        ended=terminal()
        need(now()<deadline,'fixed deadline after terminal observation')
        if ended:
            if eof:return bytes(out)
            # The previous EAGAIN can precede the leader's last write.
            # Recheck after positive unreaped terminal observation, under
            # the same body deadline, before treating an open pipe as HOLD.
            data=read_once(min(65536,cap-len(out)+1))
            need(now()<deadline,'fixed deadline after terminal pipe recheck')
            if data is None:raise ValueError('compiler pipe writer survived leader')
            need(type(data) is bytes and len(data)<=min(65536,cap-len(out)+1),'bounded terminal pipe read')
            if not data:return bytes(out)
            if len(data)>cap-len(out):raise CaptureOverflow(cap,len(out)+len(data))
            out.extend(data)
            continue
        span=min(0.02,max(0,deadline-now()))
        if eof:sleep(span)
        else:wait_ready(span)
def owned_exec(argv,work,timeout,cap,merged):
    policy=command_policy(argv,work,merged)
    need(type(timeout) is int and timeout==(180 if merged else 120) and type(cap) is int and 0<=cap<=policy and (merged or cap==policy),'unchanged bounded tool timeout and capture policy')
    start=time.monotonic();body_deadline=start+timeout-5;deadline=start+timeout
    child=subprocess.Popen(argv,cwd=work,env=getenv(work),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT if merged else None,start_new_session=True,close_fds=True)
    first=None;body_ok=False;data=None
    try:
        owned_group(child.pid)
        fd=child.stdout.fileno();os.set_blocking(fd,False)
        with selectors.DefaultSelector() as sel:
            sel.register(fd,selectors.EVENT_READ)
            def read_once(n):
                try:return os.read(fd,n)
                except BlockingIOError:return None
            data=drain_owned(read_once,lambda span:sel.select(span),lambda:terminal_unreaped(child.pid),time.monotonic,time.sleep,body_deadline,cap)
        body_ok=True
    except BaseException as exc:first=exc
    cleanup_error=None
    try:
        code,group=cleanup_group(child,body_ok,deadline)
        if group.get('status')!='CLEAN':
            raise ValueError('compiler owned-group cleanup HOLD '+json.dumps(group,sort_keys=True,separators=(',',':')))
    except BaseException as exc:cleanup_error=exc
    try:child.stdout.close()
    except BaseException as exc:
        if cleanup_error is None:cleanup_error=exc
    if cleanup_error is not None:preserve_first(first,cleanup_error)
    if first is not None:raise first
    need(type(data) is bytes and group['leader_reaped'] is group['absence_verified'] is True,'exact completed compiler capture')
    if code!=0:raise subprocess.CalledProcessError(code,argv,output=data)
    receipt={'argv':argv,'cwd':str(work),'timeout':timeout,'capture_cap':cap,'merged':merged,'output':pin(data),'exit':code,'group':group}
    if _ROLE_CUSTODY is not None:_ROLE_CUSTODY.append(receipt)
    return data
def command(argv,work,timeout=120):
    argv=[str(x) for x in argv]
    return owned_exec(argv,work,timeout,command_policy(argv,work,False),False)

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
        cap=LOG-checked_size(log.lstat(),LOG)
        try:data=owned_exec(argv,work,180,cap,True)
        except subprocess.CalledProcessError as exc:
            need(type(exc.output) is bytes and len(exc.output)<=cap,'bounded failed compiler output')
            f.write(exc.output);f.flush()
            checked_size(log.lstat(),LOG)
            raise
        f.write(data);f.flush()
    checked_size(log.lstat(),LOG)

def report_link_failure(log,start,link):
    # Failure-only provider evidence, exact appended link output, no entire
    # compiler log or environment. Preserve original exception and no upload.
    try:
        raw=read(log,LOG);prefix=(shlex.join(link)+'\n').encode()
        need(type(start) is int and 0<=start<len(raw) and raw[start:].startswith(prefix),'exact failed-link log boundary')
        output=raw[start+len(prefix):];sample=output[:4096]
        print('REG_COMPILE_LINK_FAILURE_ONLY '+json.dumps({'bytes':len(output),'captured':len(sample),'truncated':len(output)>len(sample),'text':sample.decode('utf-8','backslashreplace')},ensure_ascii=True,separators=(',',':')),flush=True)
    except (OSError,ValueError,UnicodeError):
        print('REG_COMPILE_LINK_FAILURE_ONLY unavailable under original bounded log custody',flush=True)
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
PRODUCT_TREE='1d792e64aae236c49b2686391337e7a6109a76a8'
SOURCE_FOLDER='.github/benchmarks/reg-compile-only'
ROLES=('OLD','OFF','ON','ON_DIAG')
PRODUCT=json.loads("[{\"path\":\"src/storage/graph.hpp\",\"base\":{\"bytes\":13925,\"sha256\":\"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c\",\"git_blob\":\"597cec6b4f2e830e7920150bee26806b444e2dd9\"},\"clean\":{\"bytes\":14414,\"sha256\":\"bdf1ba4406b5d493d91a8aa0e24238da37bae8ad662eec06469ac4d0bc77edf9\",\"git_blob\":\"d620a1f2c1028a37ef9358a312678ab25d8fcf0e\"}},{\"path\":\"src/storage/storage.cpp\",\"base\":{\"bytes\":41272,\"sha256\":\"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c\",\"git_blob\":\"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d\"},\"clean\":{\"bytes\":45996,\"sha256\":\"96dc5cee7a69c568a8d430fa409492ce03b7e16cbad8a4d45dd46cac6ed59496\",\"git_blob\":\"73491a7d87ee75466b48b22d8999ada6dd871421\"}},{\"path\":\"src/query/algebra.cpp\",\"base\":{\"bytes\":174589,\"sha256\":\"ca141480b4acacb62dd041e21680b11cecbccee4606062611d5fe4b15b75ede9\",\"git_blob\":\"75e0698d0219202fc8224f30b7c150a4bb46d258\"},\"clean\":{\"bytes\":180252,\"sha256\":\"c92983e3cd813609d244ec123dc1a446632fec771f67135ce717041d7cd93bcf\",\"git_blob\":\"f409ec3a5e67cab8899a1bfcd42da5faec97a3e9\"}}]")
OVERLAY=json.loads("[{\"path\":\"src/common/external_sort.hpp\",\"base\":{\"bytes\":13627,\"sha256\":\"a8900d3e781b3e45867d40ffc807eb760e3417c5a789e0cf91dd219d34afce58\",\"git_blob\":\"f504d05e864163914be33af41cc898335381cdb6\"},\"hook\":{\"bytes\":13970,\"sha256\":\"e40afa2af7ebc0b6f5f6ec67b5afe249f2b3ec91bc45eb2eb509bdc6ae91a3ad\",\"git_blob\":\"c890ed15de74e95bb3443c80694bd3982557ea44\"},\"edits\":[[\"#pragma once\\n\",\"#pragma once\\n#include \\\"reg_test.hpp\\\"\\n\"],[\"private:\\n    void* do_allocate\",\"    std::size_t reg_test_capacity() const noexcept { return capacity_; }\\n    std::size_t reg_test_current() const noexcept { return capacity_ - remaining_; }\\nprivate:\\n    void* do_allocate\"],[\"        if (bytes > remaining_) throw BudgetExceeded();\\n\",\"        if (bytes > remaining_) { auto* reg=reg_test::active; if(reg && reg->child_budget==this) { ++reg->rejected_allocations;reg->rejected_bytes=bytes;reg->rejected_remaining=remaining_; } throw BudgetExceeded(); }\\n\"]]},{\"path\":\"src/storage/storage.cpp\",\"base\":{\"bytes\":45996,\"sha256\":\"96dc5cee7a69c568a8d430fa409492ce03b7e16cbad8a4d45dd46cac6ed59496\",\"git_blob\":\"73491a7d87ee75466b48b22d8999ada6dd871421\"},\"hook\":{\"bytes\":47095,\"sha256\":\"367aa8aeaf66440c4f8fb0805298bdc9eb18a47bb1d62bff0c90726b1a0ac8d7\",\"git_blob\":\"a48cd6d1cdba0a648db595186b9a88841d815e6f\"},\"edits\":[[\"#include \\\"sparql/syntax.hpp\\\"\\n\",\"#include \\\"sparql/syntax.hpp\\\"\\n#include \\\"reg_test.hpp\\\"\\n\"],[\"                                   EndpointRunSink sink, std::stop_token stop) const {\\n\",\"                                   EndpointRunSink sink, std::stop_token stop) const {\\n    auto* reg = reg_test::active;\\n    if(reg) reg->object_first=object_first;\\n\"],[\"    if (count < 4096 || blocks.empty() || blocks.size() > 4096) return false;\\n\",\"    if(reg) { reg->n=count; reg->blocks=blocks.size(); }\\n    if (count < 4096 || blocks.empty() || blocks.size() > 4096) { if(reg) reg->terminal=reg_test::Terminal::DeclineN; return false; }\\n\"],[\"    for (const auto& block : blocks) {\\n        check();\\n        if (total > count\",\"    reg_test::fault(reg,reg_test::Fault::Header);\\n    for (const auto& block : blocks) {\\n        check();\\n        if (total > count\"],[\"        previous = block.max_key;\\n    }\\n    if (total != count)\",\"        previous = block.max_key;\\n    }\\n    if (total != count)\"],[\"        previous = block.max_key;\\n    }\\n    if (total != count)\",\"        if(reg) { ++reg->headers; reg->header_rows=total; reg->upper=upper; }\\n        previous = block.max_key;\\n    }\\n    if (total != count)\"],[\"    if (upper > std::min<std::uint64_t>(512, count / 16)) return false;\\n\",\"    if (upper > std::min<std::uint64_t>(512, count / 16)) { if(reg) reg->terminal=reg_test::Terminal::DeclineUpper; return false; }\\n\"],[\"        check();\\n        if (!multiplicity || multiplicity > count - emitted)\",\"        reg_test::fault(reg,reg_test::Fault::Flush);\\n        check();\\n        if (!multiplicity || multiplicity > count - emitted)\"],[\"        if (!sink(context, key, multiplicity)) return false;\\n\",\"        if(reg) ++reg->flushes;\\n        if (!sink(context, key, multiplicity)) return false;\\n\"],[\"        emitted += multiplicity;\\n\",\"        emitted += multiplicity;\\n        if(reg) { const auto i=reg->accepted++; if(i>=reg->run_count.size()) std::terminate(); reg->run_key[i]=key; reg->run_count[i]=multiplicity; reg->accepted_rows=emitted; reg->emitted=emitted; }\\n\"],[\"        scanned += n;\\n\",\"        scanned += n;\\n        if(reg) reg->scanned=scanned;\\n\"],[\"            if (!add(block.min_key, block.size)) return false;\\n\",\"            if(reg_test::fault(reg,reg_test::Fault::Homogeneous)) check();\\n            if(reg) reg->homogeneous+=block.size;\\n            if (!add(block.min_key, block.size)) return false;\\n\"],[\"            const auto pair = block.decode(offset);\\n            if (!valid_id(pair.first)\",\"            if(reg && reg->accepted && reg_test::fault(reg,reg_test::Fault::MixedAfterAccepted)) check();\\n            const auto pair = block.decode(offset);\\n            if (!valid_id(pair.first)\"],[\"            if (!add(pair.first, 1)) return false;\\n\",\"            if(reg) ++reg->mixed;\\n            if (!add(pair.first, 1)) return false;\\n\"],[\"    check();\\n    if (scanned != count || emitted != count)\",\"    reg_test::fault(reg,reg_test::Fault::Complete);\\n    check();\\n    if (scanned != count || emitted != count)\"],[\"        throw std::logic_error(\\\"resident endpoint run complete invariant\\\");\\n\",\"        throw std::logic_error(\\\"resident endpoint run complete invariant\\\");\\n    if(reg) reg->terminal=reg_test::Terminal::Complete;\\n\"]]},{\"path\":\"src/query/algebra.cpp\",\"base\":{\"bytes\":180252,\"sha256\":\"c92983e3cd813609d244ec123dc1a446632fec771f67135ce717041d7cd93bcf\",\"git_blob\":\"f409ec3a5e67cab8899a1bfcd42da5faec97a3e9\"},\"hook\":{\"bytes\":181342,\"sha256\":\"4e56be6c96dee3ec0401c0c869e55b5f291c7e35396fc5be3b53c3bc993414bc\",\"git_blob\":\"b2237d1ce407aa4190d02fde2f4dd72900f951d1\"},\"edits\":[[\"#include \\\"constant_lookup.hpp\\\"\\n\",\"#include \\\"constant_lookup.hpp\\\"\\n#include \\\"reg_test.hpp\\\"\\n\"],[\"                  std::size_t workspace, Budget* parent_memory, std::size_t workers, bool operator_details) {\\n\",\"                  std::size_t workspace, Budget* parent_memory, std::size_t workers, bool operator_details) {\\n    reg_test::Claim reg_claim;\\n    auto* reg=reg_claim.trace;\\n\"],[\"        ? plan_resident_endpoint_group(graph, root, query) : std::nullopt;\\n\",\"        ? plan_resident_endpoint_group(graph, root, query) : std::nullopt;\\n    if(reg) reg->planned=resident_group.has_value();\\n\"],[\"                               std::min<std::size_t>(limit / 8, 64 * 1024) : 0, nullptr, &memory);\\n\",\"                               std::min<std::size_t>(limit / 8, 64 * 1024) : 0, reg ? &reg->peak : nullptr, &memory);\\n        struct RegBudgetScope { reg_test::Trace* reg; Budget& budget; ~RegBudgetScope() { if(reg) { reg->final_current=budget.reg_test_current(); reg->child_budget=nullptr; reg->destroyed=true; } } } reg_budget_scope{reg,id_group_memory};\\n        if(reg) {reg->group_scope=true; reg->child_budget=&id_group_memory; reg->capacity=id_group_memory.reg_test_capacity();}\\n\"],[\"                if (term.starts_with(\\\"_:\\\")) return false;\\n\",\"                auto* reg=reg_test::active;\\n                if (term.starts_with(\\\"_:\\\")) { if(reg) reg->terminal=reg_test::Terminal::Blank; return false; }\\n                if(reg && reg->accepted) reg_test::fault(reg,reg_test::Fault::Allocation);\\n\"],[\"            } catch (const BudgetExceeded&) {\\n                id_group_complete = false;\\n\",\"            } catch (const BudgetExceeded&) {\\n                id_group_complete = false;\\n                if(reg) reg->terminal=reg_test::Terminal::Budget;\\n\"],[\"            if (!id_group_complete) id_groups.clear();\\n\",\"            if (!id_group_complete) {\\n                if(reg) reg->before_clear=id_groups.size();\\n                id_groups.clear();\\n                if(reg) {reg->cleared=true;reg->clear_current=id_group_memory.reg_test_current();}\\n            }\\n\"],[\"            group_input([&](const Binding& row) {\\n                auto work = clock.measure(Phase::Group);\\n                const auto [group, inserted] = groups.try_emplace\",\"            if(reg && reg->planned) ++reg->fallback_arms;\\n            group_input([&](const Binding& row) {\\n                auto work = clock.measure(Phase::Group);\\n                const auto [group, inserted] = groups.try_emplace\"],[\"            group_input([&](const Binding& row) {\\n                auto work = clock.measure(Phase::Group);\\n                const auto [group, inserted] = groups.try_emplace(make_key(row), &memory, query.aggregates);\\n\",\"            group_input([&](const Binding& row) {\\n                auto work = clock.measure(Phase::Group);\\n                const auto [group, inserted] = groups.try_emplace(make_key(row), &memory, query.aggregates);\\n                if(reg && reg->planned) ++reg->fallback_rows;\\n\"]]}]")
HELPER_PIN=json.loads("{\"bytes\":20281,\"sha256\":\"b7fce9f8688d8b6b0d6de4faf908a2e07fb50f40222bb1b1758e4d5f2a8ea5fc\",\"git_blob\":\"2923d78bf9e9b3dfcc54a571ee47ce8dc886a0ef\"}")
HEADER_PIN=json.loads("{\"bytes\":1870,\"sha256\":\"6b31ee3b85185baff50a540ea4d455dd3d5f854dda2c4a94ed9169a0f682c520\",\"git_blob\":\"e730b69f1c2a5c8957a8af69f18be7e5df1b72cd\"}")
ORIGINAL_OVERLAY_PIN=json.loads("{\"bytes\":6287,\"sha256\":\"4baf823de145fc4f8dbfb96c52f5ff595b9fe87b73b7c9a218e39dfb85d2bfa1\",\"git_blob\":\"af5a2d88ad6e49c82f5469d0e1889abcae301ce3\"}")

def exact_pin(data,expected,msg):
    need({**pin(data),'git_blob':blob(data)}==expected,msg)
    return data
def role_flags(name,helper=False):
    need(name in ROLES and type(helper) is bool,'exact compile-only role')
    flags=[] if name=='OLD' else ['-D'+CONF['macro']+'='+('0' if name=='OFF' else '1')]
    if name=='ON_DIAG' and helper:flags+=['-DREG_FOCUSED_DIAG=1']
    return flags+['-O3','-DNDEBUG','-std=c++20']
def apply_hook(raw,row):
    exact_pin(raw,row['base'],'exact clean overlay source')
    original=raw.decode('utf-8','strict');modified=original
    for old,new in row['edits']:
        need(type(old) is type(new) is str and modified.count(old)==1,'unique overlay anchor')
        modified=modified.replace(old,new,1)
    inverse=modified
    for old,new in reversed(row['edits']):
        need(inverse.count(new)==1,'unique exact overlay inverse')
        inverse=inverse.replace(new,old,1)
    need(inverse==original,'exact overlay inverse')
    return exact_pin(modified.encode('utf-8'),row['hook'],'exact diagnostic source')
def tree_root(leaves):
    tree={}
    for path,h in leaves.items():
        need(re.fullmatch('[0-9a-f]{40}',h) is not None,'exact leaf sha')
        parts=canonical(path).parts;node=tree
        for part in parts[:-1]:
            node=node.setdefault(part,{})
            need(type(node) is dict,'distinct path ancestor')
        need(parts[-1] not in node,'unique tree member');node[parts[-1]]=h
    def encode(node):
        raw=b''
        for name,value in sorted(node.items(),key=lambda row:row[0]+('/' if type(row[1]) is dict else '')):
            if type(value) is dict:mode='40000';h=encode(value)
            else:mode='100644';h=value
            raw+=(mode+' '+name).encode('ascii')+b'\0'+bytes.fromhex(h)
        return hashlib.sha1(b'tree '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    return encode(tree)
def projected_inventory(repo,name):
    need(name in ROLES,'exact role')
    expected,dirs=inventory(git(repo,'ls-tree','-r','-z',BASE))
    need(len(expected)==1491 and len(dirs)==52 and tree_root(expected)==TREE,'exact base inventory and root')
    clean=dict(expected)
    for row in PRODUCT:
        need(clean[row['path']]==row['base']['git_blob'],'exact base source')
        if name!='OLD':clean[row['path']]=row['clean']['git_blob']
    need(tree_root(clean)==(TREE if name=='OLD' else PRODUCT_TREE),'exact clean role root')
    staged=dict(clean)
    need(CONF['helper'] not in staged and 'src/reg_test.hpp' not in staged,'test leaf absent from product')
    staged[CONF['helper']]=HELPER_PIN['git_blob']
    if name=='ON_DIAG':
        staged['src/reg_test.hpp']=HEADER_PIN['git_blob']
        for row in OVERLAY:
            need(staged[row['path']]==row['base']['git_blob'],'exact overlay base leaf')
            staged[row['path']]=row['hook']['git_blob']
    need(set(Path(v).parent.as_posix() for v in (CONF['helper'],'src/reg_test.hpp'))<=dirs,'test leaf parent dirs existing')
    return expected,clean,staged,dirs
def role(repo,head,name,work,out):
    global _ROLE_CUSTODY,_ACTIVE_ROLE
    need(name in ROLES and _ROLE_CUSTODY is None and _ACTIVE_ROLE is None,'no overlapping or unknown compiler roles')
    _ROLE_CUSTODY=[];_ACTIVE_ROLE=name
    try:return role_body(repo,head,name,work,out)
    finally:_ROLE_CUSTODY=None;_ACTIVE_ROLE=None
def role_body(repo,head,name,work,out):
    src=work/'source';build=work/'build'
    need(stat.S_ISDIR(work.lstat().st_mode) and stat.S_IMODE(work.lstat().st_mode)==0o700 and not src.exists() and not build.exists(),'fresh private role worktree/build')
    expected,clean_expected,staged_expected,dirs=projected_inventory(repo,name)
    stage(repo,BASE,src,expected,dirs)
    for row in PRODUCT:
        product=src/row['path']
        exact_pin(read(product),row['base'],'clean base source')
        if name!='OLD':
            candidate=exact_pin(read(repo/row['path']),row['clean'],'exact clean candidate checkout file')
            product.write_bytes(candidate)
    clean=source_check(src,clean_expected,dirs)
    helper=exact_pin(read(repo/SOURCE_FOLDER/'reg_focused.cpp'),HELPER_PIN,'exact compact helper')
    (src/CONF['helper']).write_bytes(helper)
    if name=='ON_DIAG':
        exact_pin(read(repo/SOURCE_FOLDER/'overlay.py'),ORIGINAL_OVERLAY_PIN,'exact inherited overlay source (never executed)')
        header=exact_pin(read(repo/SOURCE_FOLDER/'reg_test.hpp'),HEADER_PIN,'exact header')
        (src/'src/reg_test.hpp').write_bytes(header)
        for row in OVERLAY:
            product=src/row['path'];product.write_bytes(apply_hook(read(product),row))
    before=source_check(src,staged_expected,dirs);build.mkdir()
    recipes=[];log=out/'compiler.log';objects={}
    def compile(source,obj,is_helper=False):
        d=Path(str(obj)+'.d')
        args=[GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+role_flags(name,is_helper)+['-MD','-MF',str(d),'-c',str(source),'-o',str(obj)]
        record_compile(args,build,log,recipes)
        deps=dependencies(d,obj,src,staged_expected,source,work)
        return {'file':obj.name,**pin(read(obj)),'dependencies':deps}
    for p in CORE:objects[p]=compile(src/p,build/(Path(p).name+'.o'))
    names=[build/objects[p]['file'] for p in CORE]
    archive=build/'libtriplebit_core.a'
    record_compile([AR,'qc',str(archive),*[str(p) for p in names]],build,log,recipes)
    record_compile([RANLIB,str(archive)],build,log,recipes)
    members=command([AR,'t',archive],build).decode('ascii').splitlines()
    need(members==[p.name for p in names] and len(set(members))==21,'ordered archive members')
    for p in names:need(command([AR,'p',archive,p.name],build)==read(p),'raw member equality')
    obj=build/'focus.o';entry=compile(src/CONF['helper'],obj,True);exe=build/'focus'
    link=[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*LIBS]
    link_log_start=checked_size(log.lstat(),LOG)
    try:record_compile(link,build,log,recipes)
    except subprocess.CalledProcessError:
        report_link_failure(log,link_log_start,link)
        raise
    leaves,ds=walk(build,MEMBER)
    need(not ds and set(leaves)=={p.name for p in names}|{p.name+'.d' for p in names}|{archive.name,'focus.o','focus.o.d','focus'},'exact compiler inventory')
    binary,headtxt,dyn,needed=elf(exe,build)
    for p in [archive,obj,exe,*[Path(str(v)+'.d') for v in names],Path(str(obj)+'.d')]:
        (out/p.name).write_bytes(read(p,LOG if p.suffix=='.d' else MEMBER))
    (out/'elf-headers.txt').write_text(headtxt);(out/'elf-dynamic.txt').write_text(dyn)
    after=source_check(src,staged_expected,dirs);need(after==before,'exact role source pre/post')
    need(type(_ROLE_CUSTODY) is list and len(_ROLE_CUSTODY)==51,'all 51 compiler/source/probe groups closed before receipt')
    result={'command_custody':list(_ROLE_CUSTODY),'phase':'compile-only','mode':name,'clean_source':clean,'source_before':before,'source_after':after,'objects':objects,'archive':pin(read(archive)),'entry':entry,'binary':binary,'needed':needed,'recipes':recipes}
    (out/'role.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    import shutil
    shutil.rmtree(build);shutil.rmtree(src)
    return result
