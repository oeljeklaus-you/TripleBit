"""Portable fail-closed Linux guard for independently authorized CI workloads.
This module contains the generic mechanism only. It has no command-line entry
point and is not a workload authorization or benchmark result.
"""
from __future__ import annotations
import contextlib, ctypes, dataclasses, errno, fcntl, hashlib, json, math, os, pathlib, re, resource, select, selectors, shutil, signal, stat, struct, time, zipfile
from collections import Counter

MIB=1024**2; GIB=1024**3; AS_SOFT=256*MIB; AS_HARD=GIB; RSS_MAX=GIB
WORK_MIN=5*GIB; TMP_MIN=2*GIB; SCRATCH_MAX=1280*MIB; OUTPUT_MAX=65536
FSIZE_LIMIT=(65536,65536)
DEADLINE=180.; CLEANUP_RESERVE=5.; POLL=.05
EXIT_READINESS_REVISION='pidfd-single-bounded-wait-v3'
class Hold(RuntimeError): pass

def need(ok,msg):
    if not ok: raise Hold(msg)

def sha(b):return hashlib.sha256(b).hexdigest()
def shape(s,n=64):return isinstance(s,str) and re.fullmatch(f'[0-9a-f]{{{n}}}',s) is not None

def unique_json(b):
    def hook(pairs):
        d={}
        for key,val in pairs:need(key not in d,'duplicate JSON key');d[key]=val
        return d
    return json.loads(b,object_pairs_hook=hook)

def canon(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()
def read_regular(path,limit,digest=None):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=limit,'bounded regular file')
        b=bytearray()
        while len(b)<=limit:
            piece=os.read(fd,min(65536,limit+1-len(b)))
            if not piece:break
            b.extend(piece)
        after=os.fstat(fd);need(len(b)==st.st_size and (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'stable regular bytes')
        need(digest is None or sha(b)==digest,'exact file digest')
        return bytes(b)
    finally:os.close(fd)

def tree_hash(rows):
    root={}; entries={}
    for row in rows:
        need(isinstance(row,list) and len(row)==3,'leaf row')
        name,mode,blob=row;parts=name.split('/')
        need(parts and all(x not in ('','.','..') and '\x00' not in x for x in parts) and name not in entries and mode in ('100644','100755') and shape(blob,40),'safe exact leaf')
        entries[name]=(mode,blob);d=root
        for part in parts[:-1]:d=d.setdefault(part,{});need(isinstance(d,dict),'tree collision')
        need(parts[-1] not in d,'leaf collision');d[parts[-1]]=(mode,blob)
    def visit(d):
        b=b''
        for name,v in sorted(d.items(),key=lambda kv:kv[0].encode()+ (b'/' if isinstance(kv[1],dict) else b'')):
            mode,h=('40000',visit(v)) if isinstance(v,dict) else v
            b+=mode.encode()+b' '+name.encode()+b'\0'+bytes.fromhex(h)
        return hashlib.sha1(b'tree '+str(len(b)).encode()+b'\0'+b).hexdigest()
    return visit(root),entries

@dataclasses.dataclass(frozen=True)
class Identity:
    pid:int; start:int; sid:int; pgid:int; dev:int; ino:int
@dataclasses.dataclass(frozen=True)
class Sample:
    now:float; rss:int; workspace:int; tmp:int; scratch:int; descendants:tuple[int,...]=(); proc_available:bool=True

class GateState:
    """Pure fail-closed state machine; no OS operations. Driver must supply actual observations."""
    def __init__(self,start):
        self.start=start;self.end=start+DEADLINE;self.phase='init';self.identity=None;self.granted=False;self.executed=False;self.peak=0;self.min_work=2**63;self.min_tmp=2**63;self.peak_scratch=0
    def check(self,s:Sample,cleanup=False):
        need(s.proc_available,'proc unavailable')
        need(self.start<=s.now<self.end-(0 if cleanup else CLEANUP_RESERVE),'180s overall guard/cleanup reserve')
        need(0<=s.rss<=RSS_MAX and s.workspace>=WORK_MIN and s.tmp>=TMP_MIN and 0<=s.scratch<=SCRATCH_MAX,'resource bound')
        need(not s.descendants,'unexpected owned descendant')
        self.peak=max(self.peak,s.rss);self.min_work=min(self.min_work,s.workspace);self.min_tmp=min(self.min_tmp,s.tmp);self.peak_scratch=max(self.peak_scratch,s.scratch)
    def quiet(self,values,s):
        self.check(s);need(self.phase=='init' and len(values)==5 and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=25 for v in values),'exact five quiet samples');self.phase='quiet'
    def ready(self,identity,observed,limits,expected_fds,observed_fds,pidfd_ok,s):
        self.check(s);need(self.phase=='quiet' and pidfd_ok and identity==observed and identity.pid>0 and identity.start>0 and identity.sid==identity.pgid==identity.pid and limits==(AS_SOFT,AS_HARD) and expected_fds==observed_fds,'positive preexec PIDFD/proc/limit/inode/FD')
        self.identity=identity;self.phase='ready';self.granted=True
    def exec(self,identity,limits,fd_ok,actual_exe,pidfd_ok,status_eof,s):
        self.check(s);need(self.phase=='ready' and self.granted and pidfd_ok and identity==self.identity and limits==(AS_SOFT,AS_HARD) and fd_ok and actual_exe==(identity.dev,identity.ino) and status_eof,'positive exec; EOF insufficient');self.executed=True;self.phase='executed'
    def finish(self,code,eof,receipt,remaining,reaped,s):
        self.check(s,cleanup=True);need(self.phase=='executed' and self.executed and code==0 and eof and receipt and not remaining and reaped,'exact work and positive cleanup');self.phase='pass'

# A workload must supply exact separately reviewed source, receipt, and approval checks.

def proc_bytes(path,limit=65536):
    with open(path,'rb',buffering=0) as f:
        b=f.read(limit+1)
    need(0<len(b)<=limit,'bounded proc bytes');return b

def proc_identity(pid,dev,ino):
    b=proc_bytes(f'/proc/{pid}/stat');pos=b.rfind(b')');need(pos>=0,'proc stat layout')
    f=b[pos+2:].split();need(len(f)>19,'proc stat fields')
    need(int(b.split(b' ',1)[0])==pid,'proc pid')
    return Identity(pid,int(f[19]),int(f[3]),int(f[2]),dev,ino)

def fsize_row(raw):
    # Exact B1 no-file donor full unique label, cap and units; no malformed duplicate.
    need(type(raw) is bytes and 0<len(raw)<=65536 and raw.endswith(b'\n'),'bounded complete raw FSIZE witness')
    lines=raw[:-1].split(b'\n')
    rows=[line for line in lines if re.match(rb'^[ \t]*Max[ \t]+file[ \t]+size',line)]
    need(len(rows)==1 and re.fullmatch(rb'Max file size[ \t]+65536[ \t]+65536[ \t]+bytes[ \t]*',rows[0]) is not None,'one exact full AS/FSIZE raw cap row')
    return (rows[0]+b'\n').decode('ascii')
def inherited_fsize_ok(values):
    need(type(values) in (tuple,list) and len(values)==2 and all(type(x) is int and (x==-1 or x>=65536) for x in values),'never raise inherited FSIZE')
    soft,hard=values
    need(hard==-1 or (soft!=-1 and soft<=hard),'possible inherited soft/hard FSIZE order')
    return True
def child_fsize():
    inherited=resource.getrlimit(resource.RLIMIT_FSIZE)
    inherited_fsize_ok(inherited)
    resource.setrlimit(resource.RLIMIT_FSIZE,FSIZE_LIMIT)
    need(resource.getrlimit(resource.RLIMIT_FSIZE)==FSIZE_LIMIT,'exact nonraised child FSIZE')
def proc_limits(pid):
    raw=proc_bytes(f'/proc/{pid}/limits')
    fsize_row(raw)
    rows=[s.split() for s in raw.decode('ascii').splitlines() if s.startswith('Max address space')]
    need(len(rows)==1 and len(rows[0])==6 and rows[0][-1]=='bytes','actual RLIMIT_AS fields')
    return tuple(map(int,rows[0][3:5]))

def proc_rss(pid):
    rows=[s.split() for s in proc_bytes(f'/proc/{pid}/status').decode('ascii').splitlines() if s.startswith('VmRSS:')]
    need(len(rows)==1 and len(rows[0])==3 and rows[0][2]=='kB','actual VmRSS')
    return int(rows[0][1])*1024

def proc_children(pid):
    result=set();root=pathlib.Path(f'/proc/{pid}/task')
    tasks=sorted(root.iterdir());need(tasks,'actual task inventory')
    for task in tasks:
        need(task.name.isdigit(),'task identity')
        with open(task/'children','rb',buffering=0) as f:b=f.read(65537)
        need(len(b)<=65536,'bounded child inventory');result.update(map(int,b.split()))
    return result

def proc_fds(pid):
    entries={}
    for file in pathlib.Path(f'/proc/{pid}/fd').iterdir():
        need(file.name.isdigit(),'FD numeric identity')
        st=file.stat();n=int(file.name)
        flags=[s.split() for s in proc_bytes(f'/proc/{pid}/fdinfo/{n}').decode('ascii').splitlines() if s.startswith('flags:')]
        need(len(flags)==1 and len(flags[0])==2,'actual FD flags')
        entries[n]=(st.st_dev,st.st_ino,stat.S_IFMT(st.st_mode),int(flags[0][1],8)&os.O_CLOEXEC)
    return entries

def fd_identity(fd,cloexec=None):
    st=os.fstat(fd);flags=fcntl.fcntl(fd,fcntl.F_GETFD)
    return (st.st_dev,st.st_ino,stat.S_IFMT(st.st_mode),os.O_CLOEXEC if (cloexec if cloexec is not None else flags&fcntl.FD_CLOEXEC) else 0)

def check_pidfd(pidfd,pid):
    rows=[s.split() for s in proc_bytes(f'/proc/self/fdinfo/{pidfd}').decode('ascii').splitlines() if s.startswith('Pid:')]
    need(len(rows)==1 and len(rows[0])==2 and int(rows[0][1])==pid,'live exact PIDFD identity');return True

def root_inventory(roots,lstat=os.lstat):
    paths=tuple(pathlib.Path(p).absolute() for p in roots);need(paths and len(set(paths))==len(paths),'distinct scratch roots')
    for a in paths:
        for b in paths:
            if a!=b:need(not a.is_relative_to(b) and not b.is_relative_to(a),'disjoint scratch roots')
    result={}
    for p in paths:
        st=lstat(p);need(stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode),'actual non-symlink scratch root')
        result[p]=(st.st_dev,st.st_ino)
    need(len(set(result.values()))==len(result),'distinct scratch inode identities');return result

def logical_size(roots,expected_roots=None,*,walk=os.walk,lstat=os.lstat):
    """All missing, unreadable, symlink and skipped subtrees fail closed."""
    roots=root_inventory(roots,lstat);need(expected_roots is None or roots==expected_roots,'same scratch root identities')
    total=0
    def fail(error):raise Hold('scratch traversal error: '+repr(error))
    for root,identity in roots.items():
        expected={root};visited=set()
        for path,dirs,files in walk(root,followlinks=False,onerror=fail):
            path=pathlib.Path(path);need(path in expected and path not in visited and path.is_relative_to(root),'complete bounded scratch walk')
            visited.add(path);st=lstat(path);need(stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode),'actual scratch directory')
            need(len(dirs)==len(set(dirs)) and len(files)==len(set(files)) and not set(dirs)&set(files),'unique scratch inventory')
            for name in dirs+files:
                need(name not in ('','.','..') and '/' not in name,'bounded scratch member')
                child=path/name;st=lstat(child);need(not stat.S_ISLNK(st.st_mode),'scratch symlink')
                if name in dirs:need(stat.S_ISDIR(st.st_mode),'scratch directory member');expected.add(child)
                else:
                    need(stat.S_ISREG(st.st_mode) and st.st_size>=0,'scratch regular file');total+=st.st_size;need(total<=SCRATCH_MAX,'scratch cap')
        need(visited==expected,'missing scratch subtree')
        st=lstat(root);need(stat.S_ISDIR(st.st_mode) and (st.st_dev,st.st_ino)==identity,'stable scratch root')
    return total

def live_exec_check(identity, observed, limits, expected_fds, observed_fds, actual_exe, pidfd_ok):
    need(identity==observed and limits==(AS_SOFT,AS_HARD) and expected_fds==observed_fds and actual_exe==(identity.dev,identity.ino) and pidfd_ok,'unchanged live executable/identity/limits/FD/PIDFD')

def os_error_detail(exc):
    """Retain the exact actual errno and filename, not only OSError repr."""
    if not isinstance(exc,OSError):return None
    fname=exc.filename
    return {'errno':exc.errno,'path':os.fsdecode(fname) if fname is not None else None,'type':type(exc).__name__}

def exit_race_path(exc,pid,observed,identity,phase,executed,reaped,ready,positive_exec):
    """Pure narrow admission: only the owned executable disappearing after proof."""
    detail=os_error_detail(exc)
    need(isinstance(exc,FileNotFoundError) and detail=={'errno':errno.ENOENT,'path':f'/proc/{pid}/exe','type':'FileNotFoundError'},'only exact owned /proc/PID/exe ENOENT')
    need(type(pid) is int and pid>0 and identity is not None and observed==identity and pid==identity.pid and phase=='executed' and executed is True and reaped is False and type(ready) is dict and type(positive_exec) is dict,'actual prior positive executed gate and current identity before exit')
    ident=dataclasses.asdict(identity)
    need(ready['identity']==positive_exec['identity']==ident and ready['pidfd_positive'] is True and positive_exec['pidfd_positive'] is True and positive_exec['exec_status_eof'] is True and ready['limits']==positive_exec['limits']==[AS_SOFT,AS_HARD] and positive_exec['actual_exe']==[identity.dev,identity.ino],'same proven preexec/exec identity and limits')
    return detail

def exit_pidfd_binding(raw,pid):
    need(type(raw) is bytes and 0<len(raw)<=65536,'bounded actual PIDFD fdinfo')
    rows=[s.split() for s in raw.decode('ascii').splitlines() if s.startswith('Pid:')]
    need(len(rows)==1 and len(rows[0])==2 and rows[0][1]==str(pid),'same unreaped owned PIDFD binding')
    return pid

def exit_poll_ready(pidfd,events):
    need(type(pidfd) is int and pidfd>=0 and events==[(pidfd,select.POLLIN)],'exact actual PIDFD POLLIN before wait')
    return True

def exit_poll_initial(pidfd,events):
    need(type(pidfd) is int and pidfd>=0 and (events==[] or events==[(pidfd,select.POLLIN)]),'initial PIDFD poll must be empty or exact POLLIN')
    return bool(events)

def exit_wait_budget_ms(start_elapsed):
    need(type(start_elapsed) in (int,float) and math.isfinite(start_elapsed) and 0<=start_elapsed<DEADLINE-CLEANUP_RESERVE,'readiness wait before original cleanup reserve')
    remaining_ms=math.floor((DEADLINE-CLEANUP_RESERVE-start_elapsed)*1000)
    requested=min(int(POLL*1000),remaining_ms)
    need(1<=requested<=50,'positive bounded readiness wait budget at most original 50ms interval')
    return requested

def exit_wait_interval(start_elapsed,requested_ms,elapsed):
    need(type(requested_ms) is int and requested_ms==exit_wait_budget_ms(start_elapsed) and type(elapsed) in (int,float) and math.isfinite(elapsed) and 0<elapsed<=requested_ms/1000 and start_elapsed+elapsed<DEADLINE-CLEANUP_RESERVE,'one actual bounded readiness wait and unchanged cleanup reserve')
    return True

def exit_readiness_record(x,pid):
    need(type(x['pidfd_fdinfo']) is str and type(x['pidfd_fdinfo_after_ready']) is str and x['pidfd_fdinfo_after_ready']==x['pidfd_fdinfo'],'same exact PIDFD fdinfo after readiness before waitpid')
    exit_pidfd_binding(x['pidfd_fdinfo'].encode('ascii'),pid)
    exit_pidfd_binding(x['pidfd_fdinfo_after_ready'].encode('ascii'),pid)
    def events(name):
        rows=x[name]
        need(type(rows) is list and all(type(row) is list and len(row)==2 and all(type(v) is int for v in row) for row in rows),'canonical numeric poll frames')
        return [tuple(row) for row in rows]
    initial=exit_poll_initial(x['pidfd_number'],events('pidfd_initial_poll_events'))
    exit_poll_ready(x['pidfd_number'],events('pidfd_poll_events'))
    if initial:
        need(x['pidfd_wait_reason']=='immediate-ready' and x['pidfd_fdinfo_before_wait'] is None and type(x['pidfd_wait_ms']) is int and x['pidfd_wait_ms']==0 and x['pidfd_wait_start_elapsed_s'] is None and type(x['pidfd_wait_elapsed_s']) in (int,float) and x['pidfd_wait_elapsed_s']==0,'no readiness wait for immediate POLLIN')
    else:
        need(x['pidfd_wait_reason']=='exe-enoent-before-pidfd-ready' and type(x['pidfd_fdinfo_before_wait']) is str and x['pidfd_fdinfo_before_wait']==x['pidfd_fdinfo'],'only exact prior empty poll and same PIDFD before one wait')
        exit_pidfd_binding(x['pidfd_fdinfo_before_wait'].encode('ascii'),pid)
        exit_wait_interval(x['pidfd_wait_start_elapsed_s'],x['pidfd_wait_ms'],x['pidfd_wait_elapsed_s'])
        need(x['pidfd_wait_start_elapsed_s']+x['pidfd_wait_elapsed_s']<=x['post_reap_sample']['elapsed_s'],'readiness wait finished before actual post-reap sample')
    return True

def exit_wait_zero(pid,waited,status):
    need(type(waited) is int and waited==pid and type(status) is int and status==0 and os.WIFEXITED(status) and os.WEXITSTATUS(status)==0,'exact owned waitpid normal zero exit')
    return True

def exit_race_terminal(terminal):
    """Independent logical verifier of exact new terminal evidence.

    It cannot fabricate runtime observation. Runtime admission also requires
    pinned guard source, actual positive controller return and marker readback.
    """
    need(type(terminal) is dict and 'exit_race' in terminal and 'failure_oserror' in terminal and 'cleanup_oserrors' in terminal and terminal.get('exit_readiness_revision')==EXIT_READINESS_REVISION,'new exact bounded-readiness-aware terminal revision')
    x=terminal['exit_race']
    need(terminal['failure'] is None and terminal['failure_oserror'] is None and terminal['cleanup_errors']==terminal['cleanup_oserrors']==[] and terminal['remaining_owned_children']==[] and terminal['child_reaped'] is True and terminal['exitcode']==0 and terminal['phase']=='pass','normal completion and clean exact reaping')
    if x is None:return True
    need(type(x) is dict and set(x)=={'exception','identity_before_missing','phase','pidfd_number','pidfd_fdinfo','pidfd_initial_poll_events','pidfd_wait_reason','pidfd_wait_ms','pidfd_wait_start_elapsed_s','pidfd_wait_elapsed_s','pidfd_fdinfo_before_wait','pidfd_fdinfo_after_ready','pidfd_poll_events','waited_pid','wait_status','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'},'exact complete exit race evidence schema')
    ready=terminal['positive_preexec'];exe=terminal['positive_exec'];ident=x['identity_before_missing'];i=Identity(**ident)
    d=x['exception'];need(type(d) is dict and d=={'errno':errno.ENOENT,'path':f'/proc/{i.pid}/exe','type':'FileNotFoundError'},'exact actual owned executable ENOENT record')
    exc=FileNotFoundError(d['errno'],'record verification',d['path'])
    exit_race_path(exc,i.pid,i,i,x['phase'],True,False,ready,exe)
    need(exit_readiness_record(x,i.pid) is True,'independent exact immediate or one bounded readiness wait proof')
    exit_wait_zero(i.pid,x['waited_pid'],x['wait_status'])
    need(x['remaining_owned_children']==[] and x['drained_eof']==['status','stderr','stdout'] and x['complete'] is True,'no adopted/owned descendants, complete stream EOF, completion record')
    need(x['stdout_sha256']==terminal['stdout_sha256'] and x['stderr_sha256']==terminal['stderr_sha256'] and x['status_sha256']==terminal['gate_status_sha256'] and x['stdout_bytes']==terminal['stdout_bytes'] and x['stderr_bytes']==terminal['stderr_bytes'] and type(x['stdout_bytes']) is int and type(x['stderr_bytes']) is int and 0<=x['stdout_bytes'] and 0<=x['stderr_bytes'] and x['stdout_bytes']+x['stderr_bytes']<=OUTPUT_MAX and x['status_sha256']==sha(b''),'exact capped drained streams')
    p=x['post_reap_sample'];need(type(p) is dict and set(p)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap resource sample')
    need(type(p['elapsed_s']) in (float,int) and 0<=p['elapsed_s']<DEADLINE-CLEANUP_RESERVE and p['elapsed_s']<=terminal['elapsed_s']<DEADLINE and all(type(p[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<p['rss']<=terminal['peak_aggregate_rss']<=RSS_MAX and WORK_MIN<=terminal['workspace_free_min']<=p['workspace'] and TMP_MIN<=terminal['tmp_free_min']<=p['tmp'] and 0<=p['scratch']<=terminal['scratch_peak']<=SCRATCH_MAX,'same original post-reap resource/disk/deadline limits')
    return True

def cpu_ticks():
    line=proc_bytes('/proc/stat',65536).splitlines()[0].split();need(line[0]==b'cpu' and len(line)>=9,'actual CPU ticks')
    t=list(map(int,line[1:9]));return sum(t),t[3]+t[4]

def allocator_env(base,mode,libc):
    need(mode in ('default','single-arena'),'exact allocator scope')
    need(not any(k.startswith(('MALLOC_','LD_','GLIBC_')) for k in base),'uncontrolled inherited allocator/loader')
    if mode=='single-arena':need(libc=='glibc 2.41','exact glibc runtime');return {**base,'GLIBC_TUNABLES':'glibc.malloc.arena_max=1'}
    return dict(base)

def elf_interp(fd):
    h=os.pread(fd,64,0);need(len(h)==64 and h[:6]==b'\x7fELF\x02\x01' and h[18:20]==b'>\x00','ELF64 x86-64')
    start=struct.unpack_from('<Q',h,32)[0];entsize,count=struct.unpack_from('<HH',h,54);size=os.fstat(fd).st_size
    need(entsize==56 and 0<count<=128 and start>=64 and start+count*entsize<=size,'bounded ELF headers');interps=[]
    for n in range(count):
        p=os.pread(fd,entsize,start+n*entsize);need(len(p)==entsize,'complete program header')
        if struct.unpack_from('<I',p)[0]!=3:continue
        off=struct.unpack_from('<Q',p,8)[0];length=struct.unpack_from('<Q',p,32)[0];need(0<length<=128 and off+length<=size,'bounded ELF interp')
        interps.append(os.pread(fd,length,off))
    need(interps in ([b'/lib64/ld-linux-x86-64.so.2\0'],[b'/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2\0']),'known glibc interpreter');return interps[0]

def hash_fd(fd,limit):
    st=os.fstat(fd);need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=limit,'bounded executable')
    h=hashlib.sha256();offset=0
    while offset<st.st_size:
        b=os.pread(fd,min(65536,st.st_size-offset),offset);need(b,'complete executable bytes');h.update(b);offset+=len(b)
    after=os.fstat(fd);need((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'executable immutable')
    return h.hexdigest(),st

def child_main(execfd,ack_r,status_w,stdout_w,stderr_w,stdinfd,argv,env,cwd):
    # Child writes only one READY, then blocks; status_w is CLOEXEC. Any error
    # before/after ACK reports bounded status and exits without candidate success.
    try:
        os.setsid();os.chdir(cwd);resource.setrlimit(resource.RLIMIT_AS,(AS_SOFT,AS_HARD));child_fsize()
        os.dup2(stdinfd,0,inheritable=True);os.dup2(stdout_w,1,inheritable=True);os.dup2(stderr_w,2,inheritable=True)
        keep={0,1,2,execfd,ack_r,status_w}
        for n in os.listdir('/proc/self/fd'):
            f=int(n)
            if f not in keep:
                try:os.close(f)
                except OSError as exc:
                    if exc.errno!=errno.EBADF:raise
        st=os.fstat(execfd);id=proc_identity(os.getpid(),st.st_dev,st.st_ino)
        ready=canon({'ready':True,'identity':dataclasses.asdict(id),'limits':list(resource.getrlimit(resource.RLIMIT_AS))})+b'\n'
        need(len(ready)<=1024 and os.write(status_w,ready)==len(ready),'ready frame write')
        need(os.read(ack_r,2)==b'G','exact positive parent ACK');os.close(ack_r)
        need(os.execve in os.supports_fd,'descriptor execve required');os.execve(execfd,argv,env)
    except BaseException as exc:
        try:os.write(status_w,canon({'preexec_error':type(exc).__name__,'message':str(exc)[:240]})+b'\n')
        except BaseException:pass
        os._exit(125)

class Driver:
    """Mechanism, never called by static/model tests.

    `spec` must be an independently reviewed, exact pinned workload adapter.
    It supplies verified `binary`, `binary_sha`, `binary_size`, `argv`,
    `allocator`, `artifact_roots`, `verify_provenance(mode)` and
    `verify_receipts(stdout, stderr)`. No generic command-line entry exists.
    Distinct external approval and gate-only qualification are required.
    """
    def __init__(self,workspace,root,spec):
        self.workspace=workspace;self.root=root;self.spec=spec;self.state=GateState(time.monotonic());self.pid=None;self.pidfd=None;self.reaped=False;self.code=None;self.identity=None;self.openfds=set();self.owned={};self.out=bytearray();self.err=bytearray();self.status=bytearray();self.eof=set();self.cleanup_errors=[];self.cleanup_oserrors=[];self.exit_race=None;self.sel=selectors.DefaultSelector();self.execfd=None;self.quiet_samples=[];self.ready_evidence=None;self.exec_evidence=None;self.expected_post=None;self.scratch_identities=root_inventory((*self.spec.artifact_roots,self.root))
    def fd(self,f):self.openfds.add(f);return f
    def close(self,f):
        if f in self.openfds:
            try:self.sel.unregister(f)
            except KeyError:pass
            os.close(f);self.openfds.remove(f)
    def pipe(self):return tuple(self.fd(x) for x in os.pipe2(os.O_CLOEXEC))
    def sample(self,cleanup=False):
        parent=os.getpid();children=proc_children(parent);expected=set() if self.pid is None or self.reaped else {self.pid}
        need(children==expected,'exclusive exact owned child inventory')
        rss=proc_rss(parent);desc=set()
        if expected:
            need(self.pidfd is not None and check_pidfd(self.pidfd,self.pid),'positive live child PIDFD')
            if self.identity is not None:
                observed=proc_identity(self.pid,self.identity.dev,self.identity.ino);need(observed==self.identity,'PID reuse or session change')
                if self.state.executed:
                    # Only this single volatile executable symlink can disappear
                    # on normal exit after the initial positive exec proof.
                    try:exe=os.stat(f'/proc/{self.pid}/exe')
                    except FileNotFoundError as exc:
                        return self.recover_exe_exit_race(exc,observed,cleanup)
                    live_exec_check(self.identity,observed,proc_limits(self.pid),self.expected_post,proc_fds(self.pid),(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,self.pid))
            desc=proc_children(self.pid);need(not desc,'unexpected owned descendant');rss+=proc_rss(self.pid)
        s=Sample(time.monotonic(),rss,shutil.disk_usage(self.workspace).free,shutil.disk_usage('/tmp').free,logical_size((*self.spec.artifact_roots,self.root),self.scratch_identities),tuple(sorted(desc)),True)
        self.state.check(s,cleanup);return s
    def post_reap_sample(self):
        parent=os.getpid();remaining=proc_children(parent)
        need(self.reaped and self.code==0 and not remaining,'exact empty owned/adopted child inventory after zero exit')
        s=Sample(time.monotonic(),proc_rss(parent),shutil.disk_usage(self.workspace).free,shutil.disk_usage('/tmp').free,logical_size((*self.spec.artifact_roots,self.root),self.scratch_identities),(),True)
        self.state.check(s);return s
    def recover_exe_exit_race(self,exc,observed,cleanup):
        # Record exact actual path even if the narrow recovery HOLDs. No
        # arbitrary /proc failures, no preexec/initial exec/cleanup fallback.
        need(self.exit_race is None,'only one owned exit transition')
        self.exit_race={'exception':os_error_detail(exc),'complete':False}
        need(cleanup is False,'no exit recovery during cleanup')
        exit_race_path(exc,self.pid,observed,self.identity,self.state.phase,self.state.executed,self.reaped,self.ready_evidence,self.exec_evidence)
        self.exit_race.update({'identity_before_missing':dataclasses.asdict(observed),'phase':self.state.phase})
        need(self.pidfd is not None and check_pidfd(self.pidfd,self.pid),'same live bound PIDFD before exit check')
        fdinfo=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}')
        exit_pidfd_binding(fdinfo,self.pid)
        self.exit_race.update({'pidfd_number':self.pidfd,'pidfd_fdinfo':fdinfo.decode('ascii')})
        poller=select.poll();poller.register(self.pidfd,select.POLLIN)
        initial=poller.poll(0);self.exit_race['pidfd_initial_poll_events']=[list(row) for row in initial]
        if exit_poll_initial(self.pidfd,initial):
            events=initial
            self.exit_race.update({'pidfd_wait_reason':'immediate-ready','pidfd_wait_ms':0,'pidfd_wait_start_elapsed_s':None,'pidfd_wait_elapsed_s':0.0,'pidfd_fdinfo_before_wait':None})
        else:
            # Linux may remove the exact zombie-bound executable symlink
            # immediately before pidfd becomes readable. Do not resume normal
            # monitoring or workload: one poll within the original interval,
            # with a fresh exact owner/PIDFD check and preserved cleanup reserve.
            need(check_pidfd(self.pidfd,self.pid) and proc_children(os.getpid())=={self.pid},'exact bound owner still pending before one wait')
            before_wait=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}')
            exit_pidfd_binding(before_wait,self.pid);need(before_wait==fdinfo,'unchanged exact PIDFD before one wait')
            wait_begin=time.monotonic();wait_start=wait_begin-self.state.start
            timeout=exit_wait_budget_ms(wait_start)
            need(wait_begin+timeout/1000<=self.state.end-CLEANUP_RESERVE,'absolute readiness wait inside cleanup reserve')
            self.exit_race.update({'pidfd_wait_reason':'exe-enoent-before-pidfd-ready','pidfd_wait_ms':timeout,'pidfd_wait_start_elapsed_s':wait_start,'pidfd_fdinfo_before_wait':before_wait.decode('ascii')})
            events=poller.poll(timeout)
            wait_end=time.monotonic();elapsed=wait_end-wait_begin
            self.exit_race.update({'pidfd_wait_elapsed_s':elapsed,'pidfd_poll_events':[list(row) for row in events]})
            exit_wait_interval(wait_start,timeout,elapsed);need(wait_end<self.state.end-CLEANUP_RESERVE,'actual unchanged absolute cleanup reserve')
        self.exit_race['pidfd_poll_events']=[list(row) for row in events]
        exit_poll_ready(self.pidfd,events)
        # Read the same still-unreaped PIDFD identity after positive readiness
        # and before the exact owned waitpid. A different/missing binding HOLDs.
        need(check_pidfd(self.pidfd,self.pid),'same actual bound PIDFD after readiness')
        after_ready=proc_bytes(f'/proc/self/fdinfo/{self.pidfd}')
        exit_pidfd_binding(after_ready,self.pid);need(after_ready==fdinfo,'unchanged exact PIDFD after readiness')
        self.exit_race['pidfd_fdinfo_after_ready']=after_ready.decode('ascii')
        p,status=os.waitpid(self.pid,os.WNOHANG)
        self.exit_race.update({'waited_pid':p,'wait_status':status})
        if p==self.pid:
            self.reaped=True;self.code=os.waitstatus_to_exitcode(status)
        exit_wait_zero(self.pid,p,status)
        need(self.reaped and self.code==0,'actual controller observed normal exact owner reap')
        s=self.post_reap_sample()
        while not {'stdout','stderr','status'}<=self.eof:
            self.pump();s=self.post_reap_sample()
        need(self.eof=={'stdout','stderr','status'} and not self.status and not proc_children(os.getpid()),'drain all exact capped pipes and confirm no adopted descendants')
        s=self.post_reap_sample()
        self.exit_race.update({'remaining_owned_children':[],'drained_eof':sorted(self.eof),'stdout_sha256':sha(self.out),'stderr_sha256':sha(self.err),'status_sha256':sha(self.status),'stdout_bytes':len(self.out),'stderr_bytes':len(self.err),'post_reap_sample':{'elapsed_s':s.now-self.state.start,'rss':s.rss,'workspace':s.workspace,'tmp':s.tmp,'scratch':s.scratch},'complete':True})
        return s
    def pump(self,timeout=POLL):
        for key,_ in self.sel.select(timeout):
            fd=key.fd;kind=key.data
            if kind=='pidfd':continue
            try:b=os.read(fd,65536)
            except BlockingIOError:continue
            if not b:self.eof.add(kind);self.close(fd);continue
            buf={'stdout':self.out,'stderr':self.err,'status':self.status}[kind]
            limit=4096 if kind=='status' else OUTPUT_MAX
            need(len(buf)+len(b)<=limit,'bounded capture')
            if kind!='status':need(len(self.out)+len(self.err)+len(b)<=OUTPUT_MAX,'aggregate output cap')
            buf.extend(b)
    def poll_exit(self):
        if self.pid is None or self.reaped:return self.reaped
        p,status=os.waitpid(self.pid,os.WNOHANG)
        if p==0:return False
        need(p==self.pid,'exact waitpid');self.reaped=True;self.code=os.waitstatus_to_exitcode(status);return True
    def ready_frame(self):
        need(self.status.endswith(b'\n') and self.status.count(b'\n')==1,'complete unique ready frame')
        m=unique_json(self.status);need(set(m)=={'ready','identity','limits'} and m['ready'] is True and m['limits']==[AS_SOFT,AS_HARD],'positive ready fields')
        need(set(m['identity'])=={'pid','start','sid','pgid','dev','ino'},'ready identity shape');return Identity(**m['identity'])
    def execute(self):
        # Adapter selection and authorization remain outside this mechanism.
        need(len(os.listdir('/proc/self/task'))==1 and not proc_children(os.getpid()),'single-threaded exclusive supervisor')
        need(ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0,'subreaper')
        resource.setrlimit(resource.RLIMIT_AS,(AS_HARD,AS_HARD));need(resource.getrlimit(resource.RLIMIT_AS)==(AS_HARD,AS_HARD),'supervisor AS cap')
        need(self.spec.verify_ordinary_ci() is True and self.spec.verify_runtime_approval() is True and self.spec.verify_provenance() is True,'exact ordinary CI, explicit new guard approval, and source/artifact admission')
        quiet=[]
        for _ in range(5):
            self.sample();before=cpu_ticks();t=time.monotonic();time.sleep(1);after=cpu_ticks();need(time.monotonic()-t>=1 and after[0]>before[0] and 0<=after[1]-before[1]<=after[0]-before[0],'complete one-second CPU measurement')
            quiet.append(100*(1-(after[1]-before[1])/(after[0]-before[0])))
        self.state.quiet(quiet,self.sample());self.quiet_samples=quiet
        self.execfd=self.fd(os.open(self.spec.binary,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW));h,st=hash_fd(self.execfd,16*MIB)
        need(h==self.spec.binary_sha and st.st_size==self.spec.binary_size and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID),'exact executable file/inode');elf_interp(self.execfd)
        libc=os.confstr('CS_GNU_LIBC_VERSION');env=allocator_env(os.environ,self.spec.allocator,libc)
        ack_r,ack_w=self.pipe();status_r,status_w=self.pipe();out_r,out_w=self.pipe();err_r,err_w=self.pipe();stdinfd=self.fd(os.open('/dev/null',os.O_RDONLY|os.O_CLOEXEC))
        expected_fds={0:fd_identity(stdinfd,False),1:fd_identity(out_w,False),2:fd_identity(err_w,False),ack_r:fd_identity(ack_r),status_w:fd_identity(status_w),self.execfd:fd_identity(self.execfd)}
        need(len(expected_fds)==6,'distinct expected descriptor inventory');self.sample();pid=os.fork()
        if pid==0:child_main(self.execfd,ack_r,status_w,out_w,err_w,stdinfd,self.spec.argv,env,self.root)
        self.pid=pid;self.pidfd=self.fd(os.pidfd_open(pid,0));check_pidfd(self.pidfd,pid)
        for fd in (ack_r,status_w,out_w,err_w,stdinfd):self.close(fd)
        for fd,kind in ((status_r,'status'),(out_r,'stdout'),(err_r,'stderr'),(self.pidfd,'pidfd')):
            os.set_blocking(fd,False) if kind!='pidfd' else None;self.sel.register(fd,selectors.EVENT_READ,kind)
        while b'\n' not in self.status:
            need(not self.poll_exit() and 'status' not in self.eof and not self.out and not self.err,'early EOF/exit/output before READY');self.sample();self.pump()
        identity=self.ready_frame();need(identity.pid==pid and (identity.dev,identity.ino)==(st.st_dev,st.st_ino),'ready child and executable pin');self.identity=identity
        observed=proc_identity(pid,st.st_dev,st.st_ino);fdobs=proc_fds(pid)
        limits=proc_limits(pid);self.state.ready(identity,observed,limits,expected_fds,fdobs,check_pidfd(self.pidfd,pid),self.sample())
        self.ready_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_fds,'observed_fds':fdobs,'ready_frame_sha256':sha(self.status),'pidfd_positive':True}
        again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'exact pinned executable before ACK')
        self.status.clear();need(os.write(ack_w,b'G')==1,'positive ACK sent');self.close(ack_w)
        while 'status' not in self.eof:
            need(not self.poll_exit(),'child exited before verified exec');self.sample();self.pump();need(not self.status,'exec status error')
        need(not self.poll_exit(),'early exit after exec EOF')
        exe=os.stat(f'/proc/{pid}/exe');fdobs=proc_fds(pid);expected_post={k:v for k,v in expected_fds.items() if k in (0,1,2)};self.expected_post=expected_post
        observed=proc_identity(pid,st.st_dev,st.st_ino);limits=proc_limits(pid)
        self.state.exec(observed,limits,fdobs==expected_post,(exe.st_dev,exe.st_ino),check_pidfd(self.pidfd,pid),True,self.sample())
        self.exec_evidence={'identity':dataclasses.asdict(observed),'limits':list(limits),'expected_fds':expected_post,'observed_fds':fdobs,'actual_exe':[exe.st_dev,exe.st_ino],'pidfd_positive':True,'exec_status_eof':True}
        while not self.reaped or not {'stdout','stderr'}<=self.eof:
            self.pump();self.poll_exit();self.sample()
        need(self.code==0,'native nonzero exit');again,st2=hash_fd(self.execfd,16*MIB);need(again==h and (st2.st_dev,st2.st_ino)==(st.st_dev,st.st_ino),'unchanged pinned executable after native')
        need(self.spec.verify_provenance() is True,'unchanged exact source/artifact proof')
        result=self.spec.verify_receipts(bytes(self.out),bytes(self.err));need(type(result) is dict and result.get('verified') is True,'exact receipt adapter proof')
        self.state.finish(self.code,{'stdout','stderr','status'}<=self.eof,True,proc_children(os.getpid()),self.reaped,self.sample(cleanup=True))
        return result
    def cleanup(self):
        # Do not signal unrelated names/PIDs. Until exact direct fork is reaped,
        # PID cannot be recycled. Prefer PIDFD; no group-wide blind signal.
        end=self.state.end
        if self.pid is not None and not self.reaped:
            try:
                if self.pidfd is not None:signal.pidfd_send_signal(self.pidfd,signal.SIGKILL)
                else:os.kill(self.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            except BaseException as exc:self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else [])
            while time.monotonic()<end and not self.reaped:
                try:self.poll_exit()
                except BaseException as exc:self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else []);break
                if not self.reaped:time.sleep(.02)
        # An adopted child is conclusively owned by this dedicated subreaper
        # after a verified empty baseline. Open PIDFD and snapshot identity before
        # signal; never target a PID outside direct owned child inventory.
        try:
            while time.monotonic()<end:
                remaining=proc_children(os.getpid())
                if not remaining:break
                for p in remaining:
                    if p==self.pid and not self.reaped:continue
                    fd=None
                    try:
                        fd=os.pidfd_open(p,0);check_pidfd(fd,p);need(p in proc_children(os.getpid()),'owned adopted child')
                        signal.pidfd_send_signal(fd,signal.SIGKILL)
                    except ProcessLookupError:pass
                    except BaseException as exc:self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else [])
                    finally:
                        if fd is not None:os.close(fd)
                    try:os.waitpid(p,os.WNOHANG)
                    except ChildProcessError:pass
                time.sleep(.02)
            remaining=sorted(proc_children(os.getpid()))
        except BaseException as exc:remaining=None;self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else [])
        # Preserve already buffered failure evidence where bounded capture remains possible.
        try:
            while time.monotonic()<end and self.sel.get_map() and not {'stdout','stderr','status'}<=self.eof:
                before=(len(self.out),len(self.err),len(self.status),len(self.eof));self.pump(0)
                if before==(len(self.out),len(self.err),len(self.status),len(self.eof)):break
        except BaseException as exc:self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else [])
        for f in list(self.openfds):
            try:self.close(f)
            except BaseException as exc:self.cleanup_errors.append(repr(exc));self.cleanup_oserrors.extend([os_error_detail(exc)] if isinstance(exc,OSError) else [])
        self.sel.close()
        return remaining

# Intentionally no command line or benchmark launcher. Independent review must
# still resolve adapter-specific receipt grammar, actual source/proof material,
# ordinary CI admission, and OS gate-only qualification before adding a caller.

def completion_check(deadline, now, remaining, reaped, terminal_bytes, terminal_readback, marker_bytes, marker_readback):
    need(now<deadline and not remaining and reaped and terminal_bytes==terminal_readback and marker_bytes==marker_readback,'positive completion readback/cleanup/deadline')
    return True

def write_new(path,b):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        view=memoryview(b)
        while view:
            n=os.write(fd,view);need(n>0,'complete output file write');view=view[n:]
    finally:os.close(fd)

def run_arm(workspace,output,spec,coordination_lock):
    """Strict orchestrator. Never called by model; no generic CLI.
    Caller must be a dedicated fresh process with actual external slot approval.
    `spec` is a reviewed exact adapter, never user-supplied arbitrary script.
    """
    workspace=pathlib.Path(workspace).resolve(strict=True);output=pathlib.Path(output)
    need(not output.exists() and not output.is_symlink() and output.parent.resolve(strict=True).is_relative_to(workspace),'fresh output under workspace')
    output=output.parent.resolve(strict=True)/output.name
    for d in spec.artifact_roots:
        raw=pathlib.Path(d).absolute();d=raw.resolve(strict=True);need(raw==d and d.is_relative_to(workspace) and not output.is_relative_to(d) and not d.is_relative_to(output),'disjoint artifact/output roots')
    lockpath=pathlib.Path(coordination_lock);need(lockpath.parent.resolve(strict=True).is_relative_to(workspace) and not lockpath.is_symlink(),'private coordination lock scope')
    lock=os.open(lockpath,os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
    try:
        need(stat.S_ISREG(os.fstat(lock).st_mode),'regular lock file');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        output.mkdir(mode=0o700);d=Driver(workspace,output,spec);result=None;failure=None;failure_oserror=None;remaining=None
        try:result=d.execute()
        except BaseException as e:failure=repr(e);failure_oserror=os_error_detail(e)
        finally:
            try:remaining=d.cleanup()
            except BaseException as e:d.cleanup_errors.append(repr(e));d.cleanup_oserrors.extend([os_error_detail(e)] if isinstance(e,OSError) else [])
        if failure is None and d.state.phase!='pass':failure='no positive PASS state'
        if d.cleanup_errors or remaining!=[] or (d.pid is not None and not d.reaped):failure=(failure or '')+'; owned cleanup HOLD'
        try:
            write_new(output/'native.stdout',d.out);write_new(output/'native.stderr',d.err);write_new(output/'gate-status.partial',d.status)
            now=time.monotonic();need(now<d.state.end,'180s overall guard including cleanup/capture')
            need(shutil.disk_usage(workspace).free>=WORK_MIN and shutil.disk_usage('/tmp').free>=TMP_MIN and logical_size((*spec.artifact_roots,output),d.scratch_identities)<=SCRATCH_MAX,'final disk gates')
        except BaseException as e:failure=(failure or '')+'; '+repr(e);failure_oserror=failure_oserror or os_error_detail(e)
        terminal={'kind':'new-guard-recovery-candidate-v1','original_guard_recovered':False,'scope':spec.scope,'final_event':'HOLD' if failure else 'PASS','failure':failure,'failure_oserror':failure_oserror,'exit_readiness_revision':EXIT_READINESS_REVISION,'exit_race':d.exit_race,'cleanup_oserrors':d.cleanup_oserrors,'phase':d.state.phase,'quiet_cpu_samples':d.quiet_samples,'positive_preexec':d.ready_evidence,'positive_exec':d.exec_evidence,'result':result if failure is None else None,'typed_native_failure':spec.diagnose_failure(bytes(d.out),bytes(d.err)) if failure and d.code==2 and hasattr(spec,'diagnose_failure') else None,'cleanup_errors':d.cleanup_errors,'remaining_owned_children':remaining,'child_reaped':d.reaped,'exitcode':d.code,'stdout_sha256':sha(d.out),'stderr_sha256':sha(d.err),'stdout_bytes':len(d.out),'stderr_bytes':len(d.err),'gate_status_sha256':sha(d.status),'peak_aggregate_rss':d.state.peak,'workspace_free_min':d.state.min_work,'tmp_free_min':d.state.min_tmp,'scratch_peak':d.state.peak_scratch,'elapsed_s':time.monotonic()-d.state.start}
        if failure is None:
            try:exit_race_terminal(terminal)
            except BaseException as e:
                failure=repr(e);terminal['failure']=failure;terminal['failure_oserror']=os_error_detail(e);terminal['result']=None;terminal['final_event']='HOLD'
        # PASS exists only as the actual returned result after exact marker/readback
        # and deadline. Disk marker is deliberately a *candidate*, not standalone PASS.
        # The CI controller must observe normal completion + returned result and verify files;
        # a missing return/crash/late marker is HOLD, never infer PASS from disk.
        terminal['final_event']='HOLD' if failure else 'PASS_PENDING_COMPLETION_MARKER'
        raw=canon(terminal)+b'\n';write_new(output/'terminal.json',raw)
        need(read_regular(output/'terminal.json',MIB)==raw,'terminal readback')
        if failure is None:
            need(time.monotonic()<d.state.end and not proc_children(os.getpid()) and d.reaped,'final cleanup/deadline before marker')
            marker=canon({'kind':'new-guard-completion-candidate-v1','terminal_sha256':sha(raw),'completion_candidate':True})+b'\n'
            markerpath=output/'completion.json'
            try:
                write_new(markerpath,marker);actual_raw=read_regular(output/'terminal.json',MIB);actual_marker=read_regular(markerpath,4096);remaining_now=proc_children(os.getpid());completion_check(d.state.end,time.monotonic(),remaining_now,d.reaped,raw,actual_raw,marker,actual_marker)
            except BaseException:
                # Invalidate marker, confirm absent, preserve pending terminal as HOLD.
                if markerpath.exists():markerpath.unlink()
                need(not markerpath.exists(),'completion marker invalidated');raise
            terminal['final_event']='PASS'
        return terminal
    finally:os.close(lock)
