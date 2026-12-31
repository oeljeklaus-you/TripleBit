"""Benign-only, exact Linux x86-64 single-process file-custody proof.
No DB, graph, engine CLI or general-purpose sandbox. Execution requires separate approval.
"""
import argparse, ctypes as C, errno, fcntl, hashlib, json, os, platform, resource, select, shutil, signal, stat, struct, tempfile, time
from pathlib import Path
MASK=(1<<64)-1
AS_SOFT=256<<20; AS_HARD=1<<30; RSS_CAP=1<<30; FS_CAP=32<<20; SCRATCH=1280<<20
STDOUT_CAP=1<<20; STDERR_CAP=1<<20; CADENCE=.050; BODY=4.; CLEANUP=5.; BATCH=720.; EXECFD=10; SEALS=0x3f
DIR=589824; RD=524288; CREATE=524481; TRUNC=524801; AT=-100
FIX=b'fixture\n'; RESULT=b'{"ok":true}\n'
DONE=lambda mode: b'TB_BENIGN_FILE_SCOPE_PASS_V1 role='+mode.encode()+b'\n'
def need(x,m):
    if not x: raise RuntimeError(m)
def signed(n):return n if n<(1<<63) else n-(1<<64)
def H(b):return hashlib.sha256(b).hexdigest()
def step(n,args,ret,tag,action='kernel',fdop=None):
    return dict(n=n,args=args,ret=ret,tag=tag,action=action,fdop=fdop)
def plan(mode):
    need(mode in ('tb','ox'),'role')
    s=[]
    def add(n,a,r,t,act='kernel',fdop=None):s.append(step(n,a,r,t,act,fdop))
    def op(d,p,f,m,r,t,act='kernel',fdop=None):add(257,[d,p,f,m],r,t,act,fdop)
    def close(f):add(3,[f],0,'close '+str(f),fdop=('close',f))
    def read(f,n,r,t):add(0,[f,None,n],r,t)
    op(AT,'input',DIR,0,3,'open input dir',fdop=('open',3,'input'))
    op(3,'payload',RD,0,4,'open immutable fixture',fdop=('open',4,'input/payload'))
    read(4,8,8,'read fixture');read(4,1,0,'fixture EOF');close(4)
    op(3,'payload',TRUNC,0,-errno.EACCES,'kernel readonly denial')
    op(3,'../other/sentinel',RD,0,-errno.EACCES,'kernel relative escape denial')
    op(AT,'result',DIR,0,4,'open result dir',fdop=('open',4,'result'))
    op(4,'escape',RD,0,-errno.EACCES,'kernel symlink target denial')
    if mode=='tb':
        add(258,[4,'.triplebit-export-A1b2C3',0o700],0,'mkdir exact stage')
        op(4,'.triplebit-export-A1b2C3',DIR,0,5,'open stage dir',fdop=('open',5,'result/.triplebit-export-A1b2C3'))
        op(5,'rdf',CREATE,0o600,6,'open exact payload',fdop=('open',6,'result/.triplebit-export-A1b2C3/rdf'))
        add(1,[6,RESULT,12],12,'write exact payload');add(91,[6,0o600],0,'chmod exact payload')
        close(6);add(264,[5,'rdf',4,'q00.json'],0,'publish exact rename')
        close(5);add(263,[4,'.triplebit-export-A1b2C3',512],0,'remove exact empty stage')
    else:
        op(4,'q00.json',CREATE,0o600,5,'direct result create',fdop=('open',5,'result/q00.json'))
        add(1,[5,RESULT,12],12,'direct result write');close(5)
    op(4,'q00.json',RD,0,5,'open final result',fdop=('open',5,'result/q00.json'))
    read(5,12,12,'read final');read(5,1,0,'final EOF');close(5)
    op(4,'q00.json',CREATE,0o600,-errno.EEXIST,'kernel duplicate final denial')
    op(4,'unexpected',CREATE,0o600,-errno.EPERM,'monitor wrong name denial','skip')
    op(3,'q00.json',CREATE,0o600,-errno.EPERM,'monitor wrong dirfd denial','skip')
    add(264,[4,'q00.json',4,'unexpected'],-errno.EPERM,'monitor wrong rename denial','skip')
    add(265,[4,'q00.json',4,'unexpected',0],-errno.EPERM,'monitor link denial','skip')
    op(AT,'tmp',DIR,0,5,'open tmp dir',fdop=('open',5,'tmp'))
    op(5,'limit',CREATE,0o600,6,'open exact cap witness',fdop=('open',6,'tmp/limit'))
    add(13,[25,(1).to_bytes(8,'little')+b'\0'*24,0,8],0,'benign SIGXFSZ ignore only')
    add(77,[6,FS_CAP+1],-errno.EFBIG,'kernel FSIZE cap+1 denial')
    add(8,[6,0,2],0,'denied truncate no growth')
    close(6);add(263,[5,'limit',0],0,'unlink exact cap witness');close(5)
    add(41,[2,1,0],-errno.EPERM,'kernel AF_INET denied')
    add(41,[1,1,0],-errno.EPERM,'kernel AF_UNIX denied')
    add(57,[],-errno.EPERM,'kernel fork denied')
    add(59,['./not-a-program',0,0],-errno.EPERM,'kernel second exec denied')
    add(160,[9,(AS_SOFT+1).to_bytes(8,'little')+AS_HARD.to_bytes(8,'little')],-errno.EPERM,'kernel AS raise denied')
    close(4);close(3)
    add(1,[1,DONE(mode),len(DONE(mode))],len(DONE(mode)),'exact terminal frame')
    add(231,[0],None,'exit group')
    return s
def validate(entry,number,arguments,read_path,read_bytes):
    need(number==entry['n'],'unexpected syscall number')
    for i,want in enumerate(entry['args']):
        actual=arguments[i]
        if want is None: continue
        if type(want) is str:need(read_path(actual)==want,'exact path/dirfd grammar')
        elif type(want) is bytes:need(read_bytes(actual,len(want))==want,'exact write/struct bytes')
        else:need(signed(actual)==want,'exact scalar/FD/flags')
def result(entry,value):
    k=signed(value)
    need(k==(-errno.ENOSYS if entry['action']=='skip' else entry['ret']),'unexpected syscall return')
    return entry['ret']
def selftest():
    passes=0;rejects=0
    for mode in ('tb','ox'):
        p=plan(mode);need(len(p)>30 and p[-1]['ret'] is None,'plan shape')
        fds={0,1,2}
        for e in p:
            mem={};a=[]
            for j,x in enumerate(e['args']):
                if isinstance(x,(str,bytes)):a.append(0x1000+j*0x100);mem[a[-1]]=x
                else:a.append((x if x is not None else 0x2000)&MASK)
            a.extend([0]*(6-len(a)))
            validate(e,e['n'],a,lambda x:mem[x],lambda x,n:mem[x]);passes+=1
            if e['ret'] is not None:
                result(e,(-errno.ENOSYS if e['action']=='skip' else e['ret'])&MASK)
                for v in [1,9]:
                    try:result(e,(e['ret']+v)&MASK)
                    except RuntimeError:rejects+=1
                    else:need(e['action']=='skip' and e['ret']+v==-errno.ENOSYS,'mutant return accepted')
            for mutate in ([e['n']+1,a],):
                try:validate(e,mutate[0],mutate[1],lambda x:mem[x],lambda x,n:mem[x])
                except RuntimeError:rejects+=1
                else:raise AssertionError('mutant syscall')
            for j,x in enumerate(e['args']):
                if x is None:continue
                aa=a.copy();mm=mem.copy()
                if type(x) is str:mm[aa[j]]=x+'X'
                elif type(x) is bytes:mm[aa[j]]=x+b'X'; mm[aa[j]]=b'X'+x[1:]
                else:aa[j]=(aa[j]+1)&MASK
                try:validate(e,e['n'],aa,lambda x:mm[x],lambda x,n:mm[x])
                except RuntimeError:rejects+=1
                else:raise AssertionError('mutant arg accepted')
            if e['fdop']:
                op,f,*_=e['fdop']
                if op=='open':need(f not in fds,'duplicate fd model');fds.add(f)
                else:need(f in fds,'unknown fd model');fds.remove(f)
        need(fds=={0,1,2},'FD model closure')
    return {'pure_ops':passes,'negative_mutants':rejects,'native':False}
LIB=C.CDLL(None,use_errno=True)
LIB.ptrace.argtypes=[C.c_uint,C.c_uint,C.c_void_p,C.c_void_p]
LIB.ptrace.restype=C.c_long
LIB.syscall.restype=C.c_long
def syscall(n,*args):
    C.set_errno(0);r=LIB.syscall(C.c_long(n),*args)
    if r==-1:raise OSError(C.get_errno(),os.strerror(C.get_errno()))
    return r
def ptrace(req,pid,addr=0,data=0,peek=False):
    C.set_errno(0);r=LIB.ptrace(req,pid,C.c_void_p(addr),C.c_void_p(data))
    if r==-1 and (not peek or C.get_errno()!=0):raise OSError(C.get_errno(),os.strerror(C.get_errno()))
    return r
class Regs(C.Structure):
    _fields_=[(n,C.c_ulonglong) for n in 'r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base ds es fs gs'.split()]
def regs(pid):
    q=Regs();ptrace(12,pid,0,C.addressof(q));return q
def setregs(pid,q):ptrace(13,pid,0,C.addressof(q))
def memory(pid,addr,n):
    need(0<addr<(1<<47) and 0<=n<=4096 and addr+n<(1<<47),'bounded child pointer')
    b=bytearray()
    for k in range(0,n,8):b.extend((ptrace(2,pid,addr+k,peek=True)&MASK).to_bytes(8,'little'))
    return bytes(b[:n])
def cstring(pid,addr):
    need(0<addr<(1<<47),'path pointer')
    b=bytearray()
    for k in range(0,1024,8):
        x=memory(pid,addr+k,8)
        if b'\0' in x:return (b+x.split(b'\0',1)[0]).decode('ascii','strict')
        b.extend(x)
    raise RuntimeError('unterminated bounded path')
def words(pid,addr,n):return [int.from_bytes(memory(pid,addr+8*i,8),'little') for i in range(n)]
class Rules(C.Structure):_fields_=[('access',C.c_uint64)]
class Beneath(C.Structure):
    _pack_=1
    _fields_=[('access',C.c_uint64),('fd',C.c_int32)]
class Filter(C.Structure):_fields_=[('code',C.c_ushort),('jt',C.c_ubyte),('jf',C.c_ubyte),('k',C.c_uint32)]
class Prog(C.Structure):_fields_=[('len',C.c_ushort),('filter',C.POINTER(Filter))]
def protection(anchors):
    need(syscall(444,C.c_void_p(),C.c_size_t(0),C.c_uint(1))>=3,'Landlock ABI3 required')
    attr=Rules((1<<15)-1); rules= syscall(444,C.byref(attr),C.c_size_t(C.sizeof(attr)),C.c_uint(0))
    # EXECUTE/READ_FILE only on exact static witness. Kernel floor read-only
    # input hierarchy; exact path monitor further narrows all operations.
    # No named filesystem EXECUTE permission. The sole anonymous sealed
    # execveat is separately exact; unsupported kernel behavior is HOLD.
    allowed=[(anchors['input'],4|8),(anchors['result'],2|4|8|16|32|128|256|8192|16384),(anchors['tmp'],2|4|8|16|32|128|256|8192|16384)]
    try:
        for fd,access in allowed:
            a=Beneath(access,fd);syscall(445,C.c_int(rules),C.c_int(1),C.byref(a),C.c_uint(0))
        syscall(157,C.c_int(38),C.c_ulong(1),C.c_ulong(0),C.c_ulong(0),C.c_ulong(0))
        syscall(446,C.c_int(rules),C.c_uint(0))
    finally:os.close(rules)
def seccomp_program():
    # Exact x86_64, kill wrong architecture. Kernel deny floor independent
    # of ptrace. Every other syscall still subject to closed trace grammar.
    deny={41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,101,160,165,166,
          248,249,250,272,288,299,302,303,304,307,308,310,311,313,321,323,425,426,427,435,438}
    a=[Filter(0x20,0,0,4),Filter(0x15,1,0,0xc000003e),Filter(0x06,0,0,0x80000000),Filter(0x20,0,0,0),Filter(0x15,0,1,0xffffffff),Filter(0x06,0,0,0x00050000|errno.ENOSYS),Filter(0x35,0,1,0x40000000),Filter(0x06,0,0,0x80000000)]
    for n in sorted(deny):a.extend((Filter(0x15,0,1,n),Filter(0x06,0,0,0x00050000|errno.EPERM)))
    # On execveat, kernel floor also constrains fd10 and AT_EMPTY_PATH.
    # seccomp_data args begin at byte16 (64-bit); reject either high half.
    a.extend([Filter(0x15,0,9,322),Filter(0x20,0,0,16),Filter(0x15,0,6,EXECFD),
              Filter(0x20,0,0,20),Filter(0x15,0,4,0),
              Filter(0x20,0,0,48),Filter(0x15,0,2,4096),
              Filter(0x20,0,0,52),Filter(0x15,1,0,0),
              Filter(0x06,0,0,0x00050000|errno.EPERM)])
    a.append(Filter(0x06,0,0,0x7fff0000));return a
def seccomp():
    a=seccomp_program();arr=(Filter*len(a))(*a);p=Prog(len(a),arr)
    syscall(157,C.c_int(22),C.c_ulong(2),C.byref(p),C.c_ulong(0),C.c_ulong(0))
def exact_limits():
    for key,target in [(resource.RLIMIT_AS,(AS_SOFT,AS_HARD)),(resource.RLIMIT_FSIZE,(FS_CAP,FS_CAP))]:
        before=resource.getrlimit(key)
        need(all(v==resource.RLIM_INFINITY or v>=t for v,t in zip(before,target)),'existing stricter cap; no raise')
        resource.setrlimit(key,target);need(resource.getrlimit(key)==target,'exact cap readback')
def status(pid):
    fields={}
    for line in Path('/proc',str(pid),'status').read_text().splitlines():
        if ':' in line:
            k,v=line.split(':',1);fields[k]=v.strip()
    values={k:int(fields[k].split()[0])*1024 for k in ('VmSize','VmRSS')}
    need(values['VmSize']<=AS_SOFT,'per-process AS')
    return fields,values
def process_start(pid):
    raw=Path('/proc',str(pid),'stat').read_text();return raw.rsplit(')',1)[1].split()[19]
def sample(pid,root,initial,charge):
    f,v=status(pid);pf,pv=status(os.getpid())
    need(process_start(pid)==initial and f['Threads']=='1' and f['TracerPid']==str(os.getpid()),'owned single-thread trace')
    need(not Path('/proc',str(pid),'task',str(pid),'children').read_text().strip(),'no spawned child')
    need(v['VmRSS']+pv['VmRSS']<=RSS_CAP,'aggregate RSS')
    lim=Path('/proc',str(pid),'limits').read_text().splitlines()
    for name,soft,hard in [('Max address space',AS_SOFT,AS_HARD),('Max file size',FS_CAP,FS_CAP)]:
        l=[x for x in lim if x.startswith(name)];need(len(l)==1 and l[0][len(name):].split()[:2]==[str(soft),str(hard)],'actual kernel limit')
    logical=allocated=0
    for p in root.rglob('*'):
        x=p.lstat();logical+=x.st_size;allocated+=x.st_blocks*512
    need(logical+allocated+charge<=SCRATCH,'aggregate scratch including sealed executable')
    need(shutil.disk_usage(root).free>=5<<30 and shutil.disk_usage('/tmp').free>=2<<30,'free reserves')
    return {'vm':v['VmSize'],'rss':v['VmRSS']+pv['VmRSS'],'scratch_charge':logical+allocated+charge}
def fingerprint(st):
    return (st.st_dev,st.st_ino,st.st_mode,st.st_nlink,st.st_uid,st.st_gid,st.st_rdev)
def same(st,other):return fingerprint(st)==fingerprint(other)
def read_fixed(fd,n):
    need(0<=n<=1<<20,'bounded held file length')
    b=bytearray()
    while len(b)<n:
        x=os.pread(fd,min(65536,n-len(b)),len(b));need(x,'short held file');b.extend(x)
    need(os.pread(fd,1,n)==b'','held file EOF')
    return bytes(b)
def sealed_exec(raw,digest):
    need(H(raw)==digest,'exact witness bytes')
    fd=os.memfd_create('uniprot-benign-witness',0x13) # CLOEXEC|ALLOW_SEALING|EXEC
    ro=None
    try:
        off=0
        while off<len(raw):
            n=os.write(fd,raw[off:]);need(n>0,'memfd write');off+=n
        os.fchmod(fd,0o500)
        fcntl.fcntl(fd,1033,SEALS) # F_ADD_SEALS
        need(fcntl.fcntl(fd,1034)==SEALS,'exact executable seals')
        ro=os.open('/proc/self/fd/'+str(fd),os.O_RDONLY|os.O_CLOEXEC)
        pin=os.fstat(fd)
        need(same(pin,os.fstat(ro)) and stat.S_ISREG(pin.st_mode) and stat.S_IMODE(pin.st_mode)==0o500 and pin.st_size==len(raw),'sealed exec identity')
        need(fcntl.fcntl(ro,fcntl.F_GETFL)&os.O_ACCMODE==os.O_RDONLY and fcntl.fcntl(ro,1034)==SEALS and read_fixed(ro,len(raw))==raw,'sealed readonly exec readback')
        return ro,pin
    except BaseException:
        if ro is not None:os.close(ro)
        raise
    finally:os.close(fd)
def anchor_dir(parent,name):
    fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=parent)
    try:need(stat.S_ISDIR(os.fstat(fd).st_mode),'held directory type');return fd
    except BaseException:os.close(fd);raise
def create_file(parent,name,data,A,pins,key):
    f=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o400,dir_fd=parent)
    try:
        created=os.fstat(f)
        need(stat.S_ISREG(created.st_mode) and created.st_nlink==1 and stat.S_IMODE(created.st_mode)==0o400,'exact newly created fixture identity')
        # Keep an independently held readonly reference while original write
        # descriptor remains open; never re-open a replaceable named path.
        ro=os.open('/proc/self/fd/'+str(f),os.O_RDONLY|os.O_CLOEXEC)
        A[key]=ro;pins[key]=os.fstat(ro)
        need(same(created,pins[key]) and same(created,os.stat(name,dir_fd=parent,follow_symlinks=False)),'initial fixture created inode')
        need(os.write(f,data)==len(data),'fixture write')
        os.fchmod(f,0o400)
        need(same(os.fstat(f),pins[key]),'fixture inode continuity')
    finally:os.close(f)
def fixture(root,basefd,A,pins):
    A['root']=anchor_dir(basefd,root.name)
    pins['root_initial']=os.fstat(A['root']);pins['root']=pins['root_initial']
    for name in ('input','other','result','tmp'):
        os.mkdir(name,0o700,dir_fd=A['root'])
        A[name]=anchor_dir(A['root'],name);pins[name]=os.fstat(A[name])
        need(same(os.stat(name,dir_fd=A['root'],follow_symlinks=False),pins[name]) and stat.S_IMODE(pins[name].st_mode)==0o700,'initial directory pin')
    create_file(A['input'],'payload',FIX,A,pins,'input/payload')
    create_file(A['other'],'sentinel',b'outside\n',A,pins,'other/sentinel')
    os.symlink('../other/sentinel','escape',dir_fd=A['result'])
    A['result/escape']=os.open('escape',os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=A['result'])
    pins['result/escape']=os.fstat(A['result/escape'])
    need(stat.S_ISLNK(pins['result/escape'].st_mode) and same(os.stat('escape',dir_fd=A['result'],follow_symlinks=False),pins['result/escape']),'initial controlled symlink pin')
    pins['root']=os.fstat(A['root']) # runtime root nlink includes four role directories
def require_cleanup_pin(current,expected,held,kind):
    need(expected is not None and held is not None,'unowned/unpinned cleanup entry')
    need(same(current,expected) and same(held,expected),'cleanup entry inode/type/mode/uid/gid/link substitution')
    need({'file':stat.S_ISREG,'dir':stat.S_ISDIR,'symlink':stat.S_ISLNK}[kind](current.st_mode),'cleanup entry wrong type')
    if kind=='file':need(current.st_nlink==1,'cleanup file hardlink')
def capture_dynamic(pid,tag,fd,A,dynamic,dynfd):
    # Runs at the exact successful syscall exit, before child CONT.
    stage='result/.triplebit-export-A1b2C3'
    if tag=='mkdir exact stage':
        key=stage;parent=A['result'];name='.triplebit-export-A1b2C3';kind='dir'
    else:
        choices={'open exact payload':(stage+'/rdf',stage,'rdf'),
                 'direct result create':('result/q00.json','result','q00.json'),
                 'open exact cap witness':('tmp/limit','tmp','limit')}
        need(tag in choices and fd is not None,'exact dynamic creation receipt')
        key,par,name=choices[tag];parent=A[par] if par in A else dynfd[par];kind='file'
    need(key not in dynamic and key not in dynfd,'duplicate dynamic creation receipt')
    held=anchor_dir(parent,name) if kind=='dir' else os.open('/proc/'+str(pid)+'/fd/'+str(fd),os.O_PATH|os.O_CLOEXEC)
    dynfd[key]=held # independent cleanup closes even if subsequent fstat fails
    actual=os.fstat(held)
    # Register captured handle and immutable identity immediately so later
    # refusals never lose the only proof; deletion still requires named match.
    dynamic[key]=actual
    named=os.stat(name,dir_fd=parent,follow_symlinks=False)
    require_cleanup_pin(named,actual,os.fstat(held),kind)
    need(stat.S_IMODE(actual.st_mode)==(0o700 if kind=='dir' else 0o600),'actual dynamic mode')
def transfer_rename(A,dynamic,dynfd):
    old='result/.triplebit-export-A1b2C3/rdf';new='result/q00.json'
    need(old in dynamic and old in dynfd and new not in dynamic and new not in dynfd,'prior staged exact inode')
    named=os.stat('q00.json',dir_fd=A['result'],follow_symlinks=False)
    require_cleanup_pin(named,dynamic[old],os.fstat(dynfd[old]),'file')
    try:os.stat('rdf',dir_fd=dynfd['result/.triplebit-export-A1b2C3'],follow_symlinks=False)
    except FileNotFoundError:pass
    else:raise RuntimeError('renamed source still present')
    dynamic[new]=dynamic[old];dynfd[new]=dynfd[old] # same held inode, close once
def anchor_check(root,basefd,A,pins,final=False):
    need(same(os.stat(root.name,dir_fd=basefd,follow_symlinks=False),pins['root']) and same(os.fstat(A['root']),pins['root']),'held root identity')
    for k,f in A.items():
        if k=='root':continue
        parent,name=k.rsplit('/',1) if '/' in k else ('root',k)
        current=os.stat(name,dir_fd=A[parent],follow_symlinks=False)
        saved=pins[k]
        # Directory nlink can change during the sole approved mkdir/rmdir.
        if k=='result' and not final:
            need((current.st_dev,current.st_ino,current.st_mode,current.st_uid,current.st_gid)==(saved.st_dev,saved.st_ino,saved.st_mode,saved.st_uid,saved.st_gid),'held result directory identity')
        else:need(same(current,saved) and same(os.fstat(f),saved),'held fixture/dir inode mode link identity')
    need(read_fixed(A['input/payload'],8)==FIX and read_fixed(A['other/sentinel'],8)==b'outside\n','held immutable fixture bytes')
    need(os.readlink('escape',dir_fd=A['result'])=='../other/sentinel','held controlled symlink')
def fdcheck(pid,root,want,pipe,A,pins,dynamic,dynfd,exec_pin=None):
    p=Path('/proc',str(pid))
    actual={int(x.name):os.readlink(x) for x in (p/'fd').iterdir()}
    expected={k:v[0] for k,v in pipe.items()}
    expected.update({k:str(root/v) for k,v in want.items()})
    if exec_pin is not None:expected[EXECFD]='/memfd:uniprot-benign-witness (deleted)'
    need(actual==expected,'exact FD inventory/dirfd pathname')
    need(same(os.stat(p/'cwd'),pins['root']),'actual held cwd inode')
    for k,v in pipe.items():need(same(os.stat(p/'fd'/str(k)),v[1]),'launch channel inode/type/mode')
    if exec_pin is not None:
        need(same(os.stat(p/'fd'/str(EXECFD)),exec_pin),'actual held executable FD inode')
        flags=Path(p/'fdinfo'/str(EXECFD)).read_text()
        fl=[x for x in flags.splitlines() if x.startswith('flags:')]
        need(len(fl)==1 and int(fl[0].split()[1],8)&(os.O_CLOEXEC|os.O_ACCMODE)==os.O_CLOEXEC,'readonly executable CLOEXEC')
    for k,v in want.items():
        s=os.stat(p/'fd'/str(k))
        if v in pins:
            q=pins[v]
            if v=='result':need((s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid)==(q.st_dev,q.st_ino,q.st_mode,q.st_uid,q.st_gid),'held result FD identity')
            else:need(same(s,q),'held FD inode/type/mode/link')
        else:
            par,name=v.rsplit('/',1)
            if par in A:q=os.stat(name,dir_fd=A[par],follow_symlinks=False)
            else:
                # Exact single known TB stage; tracked prior directory FD
                stagefd=next((i for i,x in want.items() if x==par),None)
                need(stagefd is not None and par=='result/.triplebit-export-A1b2C3','exact nested dirfd')
                q=os.stat(str(p/'fd'/str(stagefd)/name),follow_symlinks=False)
            need(same(s,q) and s.st_nlink>=1 and not stat.S_ISLNK(q.st_mode),'created FD actual file/dir identity')
            need(v in dynamic and v in dynfd and same(s,dynamic[v]) and same(os.fstat(dynfd[v]),dynamic[v]),'prior immediate held created inode continuity')
def exec_check(pid,pin,raw,digest):
    f=os.open('/proc/'+str(pid)+'/exe',os.O_RDONLY|os.O_CLOEXEC)
    try:
        need(same(os.fstat(f),pin) and fcntl.fcntl(f,1034)==SEALS and H(read_fixed(f,len(raw)))==digest,'actual mapped sealed executable identity/hash')
    finally:os.close(f)
def post(root,basefd,A,pins,dynamic,dynfd):
    anchor_check(root,basefd,A,pins,True)
    f=os.open('q00.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=A['result'])
    try:
        x=os.fstat(f);require_cleanup_pin(x,dynamic.get('result/q00.json'),os.fstat(dynfd['result/q00.json']) if 'result/q00.json' in dynfd else None,'file')
        need(stat.S_IMODE(x.st_mode)==0o600 and read_fixed(f,12)==RESULT,'exact final bytes/mode/link/prior held inode')
    finally:os.close(f)
    need({x.relative_to(root).as_posix() for x in root.rglob('*')}=={'input','other','result','tmp','input/payload','other/sentinel','result/escape','result/q00.json'},'exact final role inventory')
def child(mode,A,execro,null,rout,wout,rerr,werr):
    # Trusted setup only; no product. Stop before the sole monitored exec.
    try:
        os.fchdir(A['root']);os.umask(0o077)
        os.dup2(null,0);os.dup2(wout,1);os.dup2(werr,2)
        # First install kernel path confinement against held dirfds.
        extra=os.listdir('/proc/self/fd')
        exact_limits();protection(A)
        os.dup2(execro,EXECFD,inheritable=False)
        for x in extra:
            fd=int(x)
            if fd>2 and fd!=EXECFD:
                try:os.close(fd)
                except OSError as e:
                    if e.errno!=errno.EBADF:raise
        argv=(C.c_char_p*3)(b'benign-witness',mode.encode(),None)
        env=(C.c_char_p*3)(b'LC_ALL=C',b'TZ=UTC',None)
        ptrace(0,0);seccomp()
        pid=os.getpid();os.kill(pid,signal.SIGSTOP)
        syscall(322,C.c_int(EXECFD),C.c_char_p(b''),argv,env,C.c_int(4096))
    except BaseException:
        os._exit(111)
    os._exit(112)
def static_identity(raw):
    need(len(raw)>=64,'ELF minimum')
    e=struct.unpack_from('<16sHHIQQQIHHHHHH',raw)
    ident,typ,machine,ver,entry,phoff,shoff,flags,ehsize,phentsize,phnum,*_=e
    need(ident[:7]==b'\x7fELF\x02\x01\x01' and typ==2 and machine==62 and ver==1 and ehsize==64 and phentsize==56 and 0<phnum<64 and phoff+phnum*56<=len(raw),'fixed static ELF')
    ph=[struct.unpack_from('<IIQQQQQQ',raw,phoff+i*56) for i in range(phnum)]
    need(not any(x[0] in (2,3) for x in ph),'no interpreter/dynamic loader in benign witness')
    need(all(x[2]+x[5]<=len(raw) and x[5]<=x[6] for x in ph if x[0]==1),'bounded PT_LOAD')
    need(not any(x[0]==1 and x[1]&3==3 for x in ph),'no writable executable segment')
    need(sum(x[0]==0x6474e551 and x[1]&1==0 for x in ph)==1,'nonexecutable stack')
    need(any(x[0]==1 and x[1]&1 and x[3]<=entry<x[3]+x[6] for x in ph),'entry in executable segment')
def terminal(s):return os.WIFEXITED(s) or os.WIFSIGNALED(s)
def pidfd_ready(fd):
    if fd is None:return False
    poll=select.poll();poll.register(fd,select.POLLIN);return any(ev&select.POLLIN for _,ev in poll.poll(0))
def run_one(mode,base,basefd,execro,pin,raw,digest,batch_end):
    # Explicit separate approval required by caller before calling this.
    start=time.monotonic();deadline=min(start+BODY,batch_end-CLEANUP);cleanup_end=min(start+BODY+CLEANUP,batch_end)
    root=None;A={};pins={};dynamic={};dynfd={};first=None;pid=None;pidfd=None;waited=False;proof={};rout=wout=rerr=werr=null=None
    out=bytearray();err=bytearray();closed=set();opened=set();tick=None;terminal_status=None;cleanup_events=[]
    def body():need(time.monotonic()<deadline,'original body deadline')
    def drain():
        for fd,buf,cap in [(rout,out,STDOUT_CAP),(rerr,err,STDERR_CAP)]:
            if fd is None or fd in closed:continue
            while True:
                body()
                try:b=os.read(fd,min(65536,cap+1-len(buf)))
                except BlockingIOError:break
                if not b:closed.add(fd);break
                buf.extend(b);need(len(buf)<=cap,'bounded streams')
    def remember(s):
        nonlocal waited,terminal_status
        if terminal(s):waited=True;terminal_status=s
    def wait_event():
        while True:
            body();drain();got,s=os.waitpid(pid,os.WNOHANG)
            if got:remember(s);return s
            if tick is not None:tick()
            time.sleep(.001)
    try:
        body();root=Path(tempfile.mkdtemp(prefix='uniprot-benign-'+mode+'-',dir=base))
        fixture(root,basefd,A,pins);body()
        rout,wout=os.pipe();opened.update((rout,wout));rerr,werr=os.pipe();opened.update((rerr,werr))
        null=os.open('/dev/null',os.O_RDONLY|os.O_CLOEXEC);opened.add(null)
        pipe={0:('/dev/null',os.fstat(null)),1:(f'pipe:[{os.fstat(wout).st_ino}]',os.fstat(wout)),2:(f'pipe:[{os.fstat(werr).st_ino}]',os.fstat(werr))}
        os.set_blocking(rout,False);os.set_blocking(rerr,False)
        check=os.pidfd_open(os.getpid());os.close(check)
        body();pid=os.fork()
        if pid==0:child(mode,A,execro,null,rout,wout,rerr,werr)
        for f in (wout,werr,null):os.close(f);opened.remove(f)
        pidfd=os.pidfd_open(pid);identity=process_start(pid)
        s=wait_event();need(os.WIFSTOPPED(s) and os.WSTOPSIG(s)==signal.SIGSTOP,'actual preexec stop (terminal recorded separately)')
        ptrace(0x4200,pid,0,0x1|0x10|0x00100000)
        fds={};fdcheck(pid,root,fds,pipe,A,pins,dynamic,dynfd,pin)
        fields=Path('/proc',str(pid),'status').read_text()
        need('NoNewPrivs:\t1' in fields and 'Seccomp:\t2' in fields,'actual no-new-privs/seccomp')
        samples=[];last_sample=None
        charge=((len(raw)+4095)//4096)*4096
        def observe():
            nonlocal last_sample
            body();now=time.monotonic()
            if last_sample is not None:need(now-last_sample<=CADENCE,'observation cadence')
            anchor_check(root,basefd,A,pins);samples.append(sample(pid,root,identity,charge));last_sample=time.monotonic()
            need(last_sample-now<=CADENCE,'observation completion bound');body()
        def tick_running():
            if time.monotonic()-last_sample>=.020:observe()
        observe();tick=tick_running;p=plan(mode);i=0;pending=None;exec_seen=False;exec_entry=False;events=[];sigxfsz=0
        ptrace(24,pid)
        while True:
            s=wait_event()
            if terminal(s):
                need(waited and os.WIFEXITED(s) and os.WEXITSTATUS(s)==0 and exec_seen and i==len(p) and pending is not None and pending['n']==231,'strict terminal wait/sequence')
                break
            need(os.WIFSTOPPED(s),'unexpected wait state')
            observe()
            sig=os.WSTOPSIG(s);event=s>>16
            if sig==signal.SIGTRAP and event==4:
                need(exec_entry and not exec_seen and pending is None,'sole exact initial exec event')
                exec_check(pid,pin,raw,digest);fdcheck(pid,root,fds,pipe,A,pins,dynamic,dynfd)
                body();exec_seen=True;ptrace(24,pid);continue
            if sig==signal.SIGXFSZ and event==0:
                need(sigxfsz==0 and ((pending is not None and pending['n']==77) or (events and events[-1]=='kernel FSIZE cap+1 denial')),'unexpected SIGXFSZ')
                sigxfsz+=1;ptrace(24,pid,0,sig);continue
            need(sig==(signal.SIGTRAP|0x80) and event==0,'unexpected stop/signal')
            q=regs(pid);args=[q.rdi,q.rsi,q.rdx,q.r10,q.r8,q.r9]
            if not exec_entry:
                need(q.orig_rax==322 and args[0]==EXECFD and cstring(pid,args[1])=='' and args[4]==4096,'exact initial sealed execveat')
                av=words(pid,args[2],3);en=words(pid,args[3],3)
                need([cstring(pid,av[0]),cstring(pid,av[1]),av[2]]==['benign-witness',mode,0],'exact argv')
                need([cstring(pid,en[0]),cstring(pid,en[1]),en[2]]==['LC_ALL=C','TZ=UTC',0],'exact env')
                fdcheck(pid,root,fds,pipe,A,pins,dynamic,dynfd,pin)
                exec_entry=True;body();ptrace(24,pid);continue
            if exec_seen and not events and i==0 and pending is None and q.orig_rax==322:
                need(signed(q.rax)==0,'initial exec exit');events.append('exec');ptrace(24,pid);continue
            need(exec_seen and events and events[0]=='exec','initial exec closure')
            if pending is None:
                need(i<len(p),'unexpected extra syscall');e=p[i]
                validate(e,q.orig_rax,args,lambda a:cstring(pid,a),lambda a,n:memory(pid,a,n))
                pending=e;i+=1
                if e['action']=='skip':q.orig_rax=MASK;setregs(pid,q)
            else:
                e=pending;need(e['ret'] is not None,'exit group returned')
                need(q.orig_rax==(MASK if e['action']=='skip' else e['n']),'entry/exit identity')
                r=result(e,q.rax)
                if e['action']=='skip':q.rax=r&MASK;setregs(pid,q)
                if e['tag']=='mkdir exact stage':capture_dynamic(pid,e['tag'],None,A,dynamic,dynfd)
                if e['tag'] in ('open exact payload','direct result create','open exact cap witness'):
                    capture_dynamic(pid,e['tag'],r,A,dynamic,dynfd)
                if e['fdop']:
                    op,f,*path=e['fdop']
                    if op=='open':need(f not in fds,'FD duplicate');fds[f]=path[0]
                    else:need(f in fds,'FD close identity');del fds[f]
                if e['tag']=='publish exact rename':transfer_rename(A,dynamic,dynfd)
                # Historical captured identities survive rename/unlink and
                # remain pinned until independent cleanup. No inferred path.
                fdcheck(pid,root,fds,pipe,A,pins,dynamic,dynfd);events.append(e['tag']);pending=None
            body();ptrace(24,pid)
        drain();need(closed=={rout,rerr} and bytes(out)==DONE(mode) and not err and not fds,'quiet exact terminal streams/FD')
        need(pidfd_ready(pidfd) and not Path('/proc',str(pid)).exists(),'PIDFD terminal and owned proc absent')
        body();post(root,basefd,A,pins,dynamic,dynfd);body()
        proof={'mode':mode,'events':events,'samples':len(samples),'max_vm':max(x['vm'] for x in samples),'max_aggregate_rss':max(x['rss'] for x in samples),'max_scratch':max(x['scratch_charge'] for x in samples),'stdout_sha256':H(bytes(out)),'sigxfsz_relayed':sigxfsz,'terminal_status':terminal_status,'exec_sealed_sha256':digest,'status':'BENIGN_ONLY_PASS','native_engine':False,'timing':False}
        body()
    except BaseException as e:
        first={'type':type(e).__name__,'message':str(e)[:256],'elapsed_ms':int((time.monotonic()-start)*1000),'terminal_status':terminal_status}
    finally:
        # Preserve first error before cleanup. Every independent safe cleanup
        # action is attempted; no renewed cleanup grace or live-child rmtree.
        proof['first_error_before_cleanup']=first
        def attempt(label,action):
            before=time.monotonic();rec={'name':label,'within_deadline_before':before<cleanup_end}
            try:action();rec['ok']=True
            except BaseException as e:rec.update(ok=False,type=type(e).__name__,message=str(e)[:160])
            rec['within_deadline_after']=time.monotonic()<cleanup_end
            cleanup_events.append(rec)
        def reap_owned():
            nonlocal waited,terminal_status
            if pid is None:return
            if not waited:
                if pidfd is not None:
                    try:signal.pidfd_send_signal(pidfd,signal.SIGKILL)
                    except ProcessLookupError:pass
                else:
                    got,s=os.waitpid(pid,os.WNOHANG)
                    if got:remember(s)
                    if not waited:
                        # Cleanup only of this unreaped direct fork child.
                        try:os.kill(pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                while not waited and time.monotonic()<cleanup_end:
                    got,s=os.waitpid(pid,os.WNOHANG)
                    if got:remember(s) # ptrace stop is never terminal
                    if not waited:time.sleep(.001)
            need(waited and terminal_status is not None and terminal(terminal_status),'owned terminal reap only')
            need(not Path('/proc',str(pid)).exists(),'owned proc absent before cleanup')
            if pidfd is not None:need(pidfd_ready(pidfd),'PIDFD terminal before cleanup')
        attempt('reap_owned',reap_owned)
        safe=cleanup_events[-1]['ok'] # reap_owned proves terminal+owned proc absence
        for f in sorted(opened):attempt('close_channel_'+str(f),lambda f=f:os.close(f))
        if pidfd is not None:attempt('close_pidfd',lambda:os.close(pidfd))
        # Remove known harmless fixture leaves only, using exact held parent
        # dirfds and captured inode/type/mode/uid/gid/link identity. A named
        # object without a prior immediate creation pin is a typed leftover.
        def pinned_parent(key):
            need(safe,'no removal before owned process absence')
            table=A if key in A else dynfd
            expected=pins.get(key) if key in A else dynamic.get(key)
            need(key in table and expected is not None,'unowned/unpinned cleanup parent')
            fd=table[key];s=os.fstat(fd)
            # Known child directory removal changes directory nlink. Parent
            # identity/mode/uid/gid must remain; exact child nlink is checked.
            need(stat.S_ISDIR(s.st_mode) and (s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid)==(expected.st_dev,expected.st_ino,expected.st_mode,expected.st_uid,expected.st_gid),'held cleanup parent identity')
            if key=='root':
                named=os.stat(root.name,dir_fd=basefd,follow_symlinks=False)
                need(same(named,s),'held root name and inode')
            else:
                par,name=key.rsplit('/',1) if '/' in key else ('root',key)
                pf=pinned_parent(par);named=os.stat(name,dir_fd=pf,follow_symlinks=False)
                need(same(named,s),'held parent name and inode')
            return fd
        def unlink_known(parent,name,key,kind):
            need(safe,'no removal before owned process absence')
            if parent not in A and parent not in dynfd:return # enclosing dir is checked independently
            d=pinned_parent(parent)
            try:x=os.stat(name,dir_fd=d,follow_symlinks=False)
            except FileNotFoundError:return
            expected=pins.get(key) if key in pins else dynamic.get(key)
            held=A.get(key) if key in A else dynfd.get(key)
            require_cleanup_pin(x,expected,os.fstat(held) if held is not None else None,kind)
            os.unlink(name,dir_fd=d)
        def remove_stage_payload():
            need(safe,'no removal before owned process absence')
            if 'result' not in A:return
            result_fd=pinned_parent('result');key='result/.triplebit-export-A1b2C3'
            try:x=os.stat('.triplebit-export-A1b2C3',dir_fd=result_fd,follow_symlinks=False)
            except FileNotFoundError:return
            held=dynfd.get(key)
            require_cleanup_pin(x,dynamic.get(key),os.fstat(held) if held is not None else None,'dir')
            unlink_known(key,'rdf',key+'/rdf','file') # held stage dirfd, no name re-open
        def rmdir_known(parent,name,key):
            need(safe,'no removal before owned process absence')
            if parent not in A and parent not in dynfd:return
            d=pinned_parent(parent)
            try:x=os.stat(name,dir_fd=d,follow_symlinks=False)
            except FileNotFoundError:return
            expected=pins.get(key) if key in pins else dynamic.get(key)
            held=A.get(key) if key in A else dynfd.get(key)
            require_cleanup_pin(x,expected,os.fstat(held) if held is not None else None,'dir')
            os.rmdir(name,dir_fd=d) # exact empty pinned directory only
        attempt('remove_stage_payload',remove_stage_payload)
        attempt('remove_stage_dir',lambda:rmdir_known('result','.triplebit-export-A1b2C3','result/.triplebit-export-A1b2C3'))
        attempt('remove_final_result',lambda:unlink_known('result','q00.json','result/q00.json','file'))
        attempt('remove_cap_fixture',lambda:unlink_known('tmp','limit','tmp/limit','file'))
        attempt('remove_controlled_symlink',lambda:unlink_known('result','escape','result/escape','symlink'))
        attempt('remove_input_fixture',lambda:unlink_known('input','payload','input/payload','file'))
        attempt('remove_other_fixture',lambda:unlink_known('other','sentinel','other/sentinel','file'))
        for k in ('input','other','result','tmp'):
            attempt('remove_dir_'+k,lambda k=k:rmdir_known('root',k,k))
        def remove_owned_root():
            if root is None:return
            need(safe,'no root removal while owned process not proven absent')
            need('root' in A,'root identity unavailable; no unanchored removal')
            x=os.stat(root.name,dir_fd=basefd,follow_symlinks=False)
            require_cleanup_pin(x,pins.get('root_initial'),os.fstat(A['root']),'dir')
            os.rmdir(root.name,dir_fd=basefd)
            try:os.stat(root.name,dir_fd=basefd,follow_symlinks=False)
            except FileNotFoundError:return
            raise RuntimeError('owned root still present')
        attempt('remove_owned_root',remove_owned_root)
        seen=set()
        for k,f in list(dynfd.items())+list(A.items()):
            if f not in seen:
                seen.add(f);attempt('close_anchor_'+k,lambda f=f:os.close(f))
    proof.update(first_error=first,cleanup=cleanup_events,typed_leftovers=[{'operation':x['name'],'type':x.get('type','CleanupDeadline'),'message':x.get('message','absolute deadline')} for x in cleanup_events if x['name'].startswith('remove_') and (not x['ok'] or not x['within_deadline_before'] or not x['within_deadline_after'])],terminal_status=terminal_status,cleanup_absent=root is None or any(x['name']=='remove_owned_root' and x['ok'] for x in cleanup_events))
    if any(not x['ok'] or not x['within_deadline_before'] or not x['within_deadline_after'] for x in cleanup_events) or not proof['cleanup_absent'] or time.monotonic()>=cleanup_end:
        if first is None:proof['first_error']={'type':'CleanupHold','message':'cleanup failure or absolute deadline'}
    if proof['first_error'] is not None:proof['status']='HOLD'
    return proof
def lifecycle_selftest():
    positive=negative=0
    for status in (0,2<<8,9,15):
        need(terminal(status),'terminal status model');positive+=1
    for status in ((signal.SIGSTOP<<8)|0x7f,((signal.SIGTRAP|0x80)<<8)|0x7f,0xffff):
        need(not terminal(status),'nonterminal stop/continue model');negative+=1
    # Pure BPF interpreter: check exact default kernel floor including the
    # only initial execveat fd+flags shape, both high argument halves and x32.
    code=seccomp_program()
    def bpf(n,arch=0xc000003e,fd=EXECFD,flags=4096):
        mem={0:n,4:arch,16:fd&0xffffffff,20:(fd>>32)&0xffffffff,48:flags&0xffffffff,52:(flags>>32)&0xffffffff}
        ip=0;acc=0
        for _ in range(len(code)+1):
            z=code[ip]
            if z.code==0x20:acc=mem[z.k];ip+=1
            elif z.code==0x15:ip+=1+(z.jt if acc==z.k else z.jf)
            elif z.code==0x35:ip+=1+(z.jt if acc>=z.k else z.jf)
            elif z.code==0x06:return z.k
            else:raise AssertionError('unknown BPF instruction')
        raise AssertionError('BPF no terminal')
    for n in (0,1,257,264,322):
        need(bpf(n)==0x7fff0000,'documented allowed floor');positive+=1
    for n in (41,53,57,56,435,59,160,302,425,438):
        need(bpf(n)==0x50000|errno.EPERM,'documented deny floor');negative+=1
    for fd,flags in ((9,4096),(10,0),(10,4097),(10+(1<<32),4096),(10,4096+(1<<32))):
        need(bpf(322,fd=fd,flags=flags)==0x50000|errno.EPERM,'execveat scalar mutant');negative+=1
    need(bpf(322,arch=0x40000003)==0x80000000,'wrong architecture');negative+=1
    need(bpf(0x40000000|322)==0x80000000,'x32 escape');negative+=1
    need(bpf(0xffffffff)==0x50000|errno.ENOSYS,'ptrace skipped syscall safe kernel result');positive+=1
    # Exact cleanup pin mutants: never authorize unknown or substituted names.
    from types import SimpleNamespace
    def fake(kind):return SimpleNamespace(st_dev=7,st_ino=9,st_mode=kind|0o600,st_nlink=1,st_uid=1000,st_gid=1000,st_rdev=0)
    for kind,mode in [('file',stat.S_IFREG),('dir',stat.S_IFDIR),('symlink',stat.S_IFLNK)]:
        pin=fake(mode)
        require_cleanup_pin(pin,pin,pin,kind);positive+=1
        for field in ('st_dev','st_ino','st_mode','st_nlink','st_uid','st_gid','st_rdev'):
            for changed in ('named','held'):
                mutant=SimpleNamespace(**vars(pin));setattr(mutant,field,getattr(mutant,field)^1)
                try:require_cleanup_pin(mutant if changed=='named' else pin,pin,mutant if changed=='held' else pin,kind)
                except RuntimeError:negative+=1
                else:raise AssertionError('substituted cleanup pin accepted')
        for expected,held in ((None,pin),(pin,None),(None,None)):
            try:require_cleanup_pin(pin,expected,held,kind)
            except RuntimeError:negative+=1
            else:raise AssertionError('unrecorded cleanup pin accepted')
    return {'lifecycle_positive':positive,'lifecycle_negative':negative,'native':False}
def main():
    a=argparse.ArgumentParser();a.add_argument('--selftest',action='store_true');a.add_argument('--binary',type=Path);a.add_argument('--binary-sha256');a.add_argument('--base',type=Path);a.add_argument('--approved-benign-only',action='store_true');q=a.parse_args()
    if q.selftest:print(json.dumps({**selftest(),**lifecycle_selftest()},sort_keys=True));return
    start=time.monotonic();batch_end=start+BATCH;r=[];first=None;cleanup=[];held={};raw=None
    def gate():need(time.monotonic()<batch_end,'original batch deadline')
    try:
        gate();need(q.approved_benign_only and q.binary and q.binary_sha256 and q.base,'explicit separate benign-only approval/identity required')
        need(platform.system()=='Linux' and platform.machine()=='x86_64','exact host ABI');exact_limits();gate()
        b=q.binary;root=q.base
        need(b.is_absolute() and b.resolve()==b,'exact source binary path')
        need(root.is_absolute() and root.resolve()==root and root.is_dir(),'owned approved root path')
        bf=os.open(b,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC);held['source_binary']=bf;st=os.fstat(bf)
        need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size<=1<<20 and not st.st_mode&0o222 and same(st,os.stat(b,follow_symlinks=False)),'held source binary identity/mode')
        raw=read_fixed(bf,st.st_size);need(H(raw)==q.binary_sha256,'exact approved witness SHA');static_identity(raw)
        basefd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);held['base']=basefd
        need(os.fstat(basefd).st_uid==os.getuid() and same(os.fstat(basefd),os.stat(root,follow_symlinks=False)),'held approved root identity')
        gate();execro,pin=sealed_exec(raw,q.binary_sha256);held['sealed_exec']=execro;gate()
        for mode in ('tb','ox'):
            x=run_one(mode,root,basefd,execro,pin,raw,q.binary_sha256,batch_end);r.append(x)
            gate()
            need(same(os.fstat(bf),st) and same(os.stat(b,follow_symlinks=False),st) and H(read_fixed(bf,st.st_size))==q.binary_sha256,'post held source identity/hash')
            need(same(os.fstat(execro),pin) and fcntl.fcntl(execro,1034)==SEALS and H(read_fixed(execro,len(raw)))==q.binary_sha256,'post sealed exec identity/hash')
            gate()
            if x['first_error'] is not None:break
    except BaseException as e:
        first={'type':type(e).__name__,'message':str(e)[:256],'elapsed_ms':int((time.monotonic()-start)*1000)}
    finally:
        for name,fd in held.items():
            record={'name':name,'within_deadline_before':time.monotonic()<batch_end}
            try:os.close(fd);record['ok']=True
            except BaseException as e:record.update(ok=False,type=type(e).__name__,message=str(e)[:160])
            record['within_deadline_after']=time.monotonic()<batch_end;cleanup.append(record)
    ok=first is None and len(r)==2 and all(x['first_error'] is None and x['cleanup_absent'] for x in r) and all(c['ok'] and c['within_deadline_before'] and c['within_deadline_after'] for c in cleanup) and time.monotonic()<batch_end
    receipt={'scope':'BENIGN_SINGLE_THREAD_ONLY','results':r,'main_first_error_before_cleanup':first,'main_cleanup':cleanup,'engine_startup_authorized':False,'status':'BENIGN_ONLY_PASS' if ok else 'HOLD'}
    # No PASS after a missed deadline. Parent's bounded nonblocking receipt,
    # provider exit status and external deadline are part of actual gate.
    raw_receipt=(json.dumps(receipt,sort_keys=True)+'\n').encode();need(len(raw_receipt)<=STDOUT_CAP,'receipt bound')
    os.set_blocking(1,False);off=0
    while off<len(raw_receipt):
        gate()
        try:n=os.write(1,raw_receipt[off:off+65536])
        except BlockingIOError:time.sleep(.001);continue
        need(n>0,'receipt write');off+=n
    gate();need(ok,'benign hold')
if __name__=='__main__':main()
