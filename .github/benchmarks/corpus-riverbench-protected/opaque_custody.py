"""SOURCE HOLD: fixed opaque scratch custody skeleton, no operational authority.
Never invoke with corpus; host/controller authority and deadline adapter absent.
"""
import os,stat,signal,errno,hashlib,time,re
STOP_REQUESTED=False
from dataclasses import dataclass
DIR="real-transport"
FILE="opaque-riverbench-digital-agenda.nt.gz"
RECEIPT="transport-receipt.json"
OWNER="opaque-owner.json"
CHUNK=65536
SIZE=435531
SHA="bdc094136837378c6ae106be57b0e324986f1373f45565e5e8e1bdef6776ce7f"
CONTROL={signal.SIGALRM,signal.SIGTERM}
class Hold(Exception):pass
def need(x,m):
    if not x:raise Hold(m)
def tick(deadline):
    need(type(deadline) is float and time.monotonic()<deadline,"DEADLINE")
    need(not STOP_REQUESTED and signal.SIGTERM not in signal.sigpending(),"TERM")
def identity(st):
    return {k:getattr(st,k) for k in ('st_dev','st_ino','st_mode','st_uid','st_gid','st_nlink','st_rdev')}
def file_identity(st):
    return {k:getattr(st,k) for k in ('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')}
def same_inode(a,b):
    return all(a[k]==b[k] for k in ('st_dev','st_ino','st_uid','st_gid','st_rdev')) and stat.S_IFMT(a['st_mode'])==stat.S_IFMT(b['st_mode'])
def regular(st,mode):
    return stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==mode and st.st_nlink==1 and st.st_uid==os.getuid()
def dir_identity(st):
    return stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode)==0o700 and st.st_uid==os.getuid() and st.st_nlink>=1
def named(state,leaf):
    return os.stat(leaf,dir_fd=state.root,follow_symlinks=False)
def check_root(state):
    held=os.fstat(state.root);current=os.stat(DIR,dir_fd=state.parent,follow_symlinks=False)
    need(dir_identity(held) and dir_identity(current) and identity(held)==identity(current)==state.dirpin,"ROOT_IDENTITY")
@dataclass
class State:
    parent:int
    root:int|None=None
    dirpin:dict|None=None
    created:bool=False
    files:dict=None
    committed:bool=False
    def __post_init__(self):
        self.files={}
def capture_root(state,deadline):
    tick(deadline)
    old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL)
    try:
        os.mkdir(DIR,0o700,dir_fd=state.parent);state.created=True
        # If any operation here fails, no unpinned root is deleted.
        d=os.open(DIR,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=state.parent);state.root=d
        st=os.fstat(d);n=os.stat(DIR,dir_fd=state.parent,follow_symlinks=False)
        need(dir_identity(st) and identity(st)==identity(n),"ROOT_CAPTURE")
        state.dirpin=identity(st)
    finally:signal.pthread_sigmask(signal.SIG_SETMASK,old)
    tick(deadline)
def capture_leaf(state,leaf,deadline):
    need(leaf in (OWNER,FILE,RECEIPT) and leaf not in state.files,"FIXED_LEAF")
    tick(deadline);check_root(state)
    old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL)
    try:
        fd=os.open(leaf,os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=state.root)
        # Save held fd immediately; identity capture failure is typed leftover, never name-only deletion.
        item={"fd":fd,"pin":None,"sealed":None};state.files[leaf]=item
        st=os.fstat(fd);n=named(state,leaf)
        need(regular(st,0o600) and identity(st)==identity(n) and st.st_size==0,"LEAF_CAPTURE")
        item["pin"]=identity(st)
    finally:signal.pthread_sigmask(signal.SIG_SETMASK,old)
    tick(deadline);return item
def write_leaf(state,leaf,payload,expected_digest,cap,deadline):
    need(type(payload) is bytes and 0<len(payload)<=cap and re.fullmatch(r'[0-9a-f]{64}',expected_digest) and hashlib.sha256(payload).hexdigest()==expected_digest,"PAYLOAD_PIN")
    item=capture_leaf(state,leaf,deadline);return write_captured(state,leaf,payload,expected_digest,cap,deadline)
def write_captured(state,leaf,payload,expected_digest,cap,deadline):
    need(type(payload) is bytes and 0<len(payload)<=cap and re.fullmatch(r"[0-9a-f]{64}",expected_digest) and hashlib.sha256(payload).hexdigest()==expected_digest,"PAYLOAD_PIN")
    item=state.files[leaf];fd=item["fd"]
    need(item["pin"] is not None and item["sealed"] is None and os.fstat(fd).st_size==0,"FRESH_CAPTURED_LEAF")
    for off in range(0,len(payload),CHUNK):
        tick(deadline);b=payload[off:off+CHUNK];need(os.write(fd,b)==len(b),"EXACT_WRITE")
    tick(deadline);os.fchmod(fd,0o400);os.fsync(fd);tick(deadline)
    st=os.fstat(fd);n=named(state,leaf)
    need(regular(st,0o400) and identity(st)==identity(n) and same_inode(item["pin"],identity(st)) and st.st_size==len(payload),"SEALED_NAMED_IDENTITY")
    old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL);rd=None
    try:
        rd=os.open(leaf,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=state.root)
        item['readback_fd']=rd
    finally:signal.pthread_sigmask(signal.SIG_SETMASK,old)
    try:
        opened=os.fstat(rd);need(file_identity(opened)==file_identity(st) and regular(opened,0o400),"READBACK_OPEN")
        h=hashlib.sha256();total=0
        while total<len(payload):
            tick(deadline);request=min(CHUNK,len(payload)-total);b=os.read(rd,request);need(len(b)==request,"EXACT_READBACK")
            total+=len(b);h.update(b)
        need(os.read(rd,1)==b"" and h.hexdigest()==expected_digest and file_identity(os.fstat(rd))==file_identity(st) and file_identity(named(state,leaf))==file_identity(st),"EXACT_READBACK_EOF")
        item["sealed"]=file_identity(st)
    finally:
        old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL)
        try:os.close(rd);item['readback_fd']=None
        finally:signal.pthread_sigmask(signal.SIG_SETMASK,old)
    tick(deadline);return item["sealed"]
def stage_payload(state,packed,deadline):
    # This is an isolated custody component only; external authority and live
    # exact controller must be implemented before actual call.
    need(type(packed) is bytes and len(packed)==SIZE,'EXACT_PACKED_SIZE')
    return write_leaf(state,FILE,packed,SHA,SIZE,deadline)
def cleanup_leaf(state,leaf):
    item=state.files[leaf];need(item['pin'] is not None,"UNPINNED_LEAF_HOLD")
    fd=item["fd"];h=os.fstat(fd);n=named(state,leaf)
    need(same_inode(item["pin"],identity(h)) and identity(h)==identity(n) and stat.S_ISREG(h.st_mode) and h.st_nlink==1,"SUBSTITUTED_LEAF_HOLD")
    os.unlink(leaf,dir_fd=state.root)
    need(os.fstat(fd).st_nlink==0,"UNLINK_WITNESS")
    try:named(state,leaf)
    except FileNotFoundError:pass
    else:raise Hold("EXACT_LEAF_NAME_REMAINS")
def abort(state,deadline):
    # Caller must install single-shot asynchronous error discipline, mask repeat
    # TERM and enter this function from already bounded cleanup ownership state.
    # No repeated async raise is allowed to bypass this step.
    old=signal.pthread_sigmask(signal.SIG_BLOCK,CONTROL);fail=[]
    try:
        if state.created:
            try:check_root(state)
            except (OSError,TypeError,Hold):fail.append("ROOT_IDENTITY_HOLD")
            if not fail:
                for leaf in reversed(tuple(state.files)):
                    if time.monotonic()>=deadline:fail.append("CLEANUP_DEADLINE_HOLD");break
                    try:cleanup_leaf(state,leaf)
                    except (OSError,TypeError,Hold):fail.append("KNOWN_LEAF_CLEANUP_HOLD:"+leaf)
                if not fail:
                    try:
                        check_root(state);need(not os.listdir(state.root),"UNKNOWN_LEAF_HOLD")
                        os.rmdir(DIR,dir_fd=state.parent)
                        need(os.fstat(state.root).st_nlink==0,"DIRECTORY_UNLINK_WITNESS")
                    except (OSError,TypeError,Hold):fail.append("ROOT_CLEANUP_HOLD")
        if time.monotonic()>=deadline:fail.append("CLEANUP_DEADLINE_HOLD")
    finally:
        try:
            for item in state.files.values():
                for key in ('readback_fd','fd'):
                    if item.get(key) is not None:
                        try:os.close(item[key])
                        except OSError:fail.append('CLOSE_HOLD:'+key) # no retry on ambiguous close
                        item[key]=None
            if state.root is not None:
                try:os.close(state.root)
                except OSError:fail.append('ROOT_CLOSE_HOLD')
                state.root=None
        finally:signal.pthread_sigmask(signal.SIG_SETMASK,old)
    if time.monotonic()>=deadline:fail.append('CLEANUP_FINAL_DEADLINE_HOLD')
    return {'clean':not fail,'failures':fail}
def download(*args,**kwargs):
    # Intentionally impossible operational entry while source adapter HOLD.
    raise Hold("RIVERBENCH_PROTECTED_HOST_AUTHORITY_NOT_IMPLEMENTED")
# No executable main, GET, existing file deletion, data or native invocation.
