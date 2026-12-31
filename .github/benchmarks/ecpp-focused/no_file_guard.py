"""Hard source-only retained no-file guard donor, exact physical function bytes.
Controller independently binds exact first-ref source, compiler artifact, no-argv helper and receiver.
"""
import hashlib, os, re, resource, signal, stat, subprocess, sys, time, json, shutil, struct
from pathlib import Path
CAP=65536
TOTAL=1024*1024
BINARY_CAP=16*1024*1024
SCRATCH_CAP=1280*1024*1024
WORK_MIN=5*1024*1024*1024
TMP_MIN=2*1024*1024*1024
def need(x,msg):
    if not x:raise ValueError(msg)

def sha(data):return hashlib.sha256(data).hexdigest()

def raw(p,cap=CAP,empty=False):
    before=p.lstat();n=before.st_size
    need(stat.S_ISREG(before.st_mode) and (0 if empty else 1)<=n<=cap,'bounded regular file')
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        opened=os.fstat(fd);need(stat.S_ISREG(opened.st_mode) and (opened.st_dev,opened.st_ino,opened.st_size)==(before.st_dev,before.st_ino,n),'same regular file')
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(n+1)
        after=os.fstat(fd);need(len(b)==n and after.st_size==n and after.st_mtime_ns==opened.st_mtime_ns,'exact stable bounded bytes');return b
    finally:os.close(fd)

def info(b):return {'bytes':len(b),'sha256':sha(b)}

def exact(p,pin,cap=CAP):
    b=raw(p,cap);need(info(b)==pin,'exact pinned raw bytes '+p.name);return b

def git(repo,*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)

def record_json(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')

def native_env(path):
    return {'PATH':'/usr/bin:/bin','LC_ALL':'C.UTF-8','LANG':'C.UTF-8','HOME':str(path),'TMPDIR':str(path)}

def limit_argv():return ['/usr/bin/prlimit','--as=268435456:1073741824','--fsize=65536:65536','--']

def cap_witness(out):
    inherited={}
    for key,kind,wanted in (('as',resource.RLIMIT_AS,(268435456,1073741824)),('fsize',resource.RLIMIT_FSIZE,(65536,65536))):
        actual=resource.getrlimit(kind)
        need(all(a==resource.RLIM_INFINITY or a>=b for a,b in zip(actual,wanted)),'never raise inherited soft/hard resource limit')
        inherited[key]={'inherited':list(actual),'requested':list(wanted)}
    record_json(out/'inherited-limits.json',inherited)
    limits=subprocess.check_output(limit_argv()+['/bin/cat','/proc/self/limits'],cwd=out,env=native_env(out),timeout=10)
    need(len(limits)<=CAP and re.search(rb'^Max address space +268435456 +1073741824 +bytes',limits,re.M) and re.search(rb'^Max file size +65536 +65536 +bytes',limits,re.M),'actual AS/fsize witness')
    (out/'actual-process-limits.txt').write_bytes(limits)
    lines=[]
    for n in ('memory.max','memory.swap.max','cpu.max','pids.max'):
        p=Path('/sys/fs/cgroup')/n
        if p.is_file():
            with p.open('rb') as f:b=f.read(129)
            need(0<len(b)<=128 and re.fullmatch(rb'[0-9a-z ]+\n',b),'bounded actual cgroup token')
        else:b=b'unavailable\n'
        lines.append(n.encode()+b'='+b)
    (out/'observed-cgroup.txt').write_bytes(b''.join(lines))

def resource_ok(data):
    txt=data.decode('utf-8','strict')
    rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): ([0-9]+)\s*$',txt,re.M)
    exits=re.findall(r'^\s*Exit status: ([0-9]+)\s*$',txt,re.M)
    need(len(rss)==len(exits)==1 and 0<int(rss[0])<=1048576 and exits==['0'],'exact positive resource/exit receipt')
    return int(rss[0])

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

def final_role_receipt(out,receipt,deadline):
    if time.monotonic()>deadline:
        receipt['status']='HOLD';receipt['error']='fixed total watchdog deadline before raw receipt'
        record_json(out/'receipt.json',receipt)
        raise ValueError('focused raw receipt deadline HOLD')
    record_json(out/'receipt.json',receipt)
    if time.monotonic()>deadline:
        receipt['status']='HOLD';receipt['error']='fixed total watchdog deadline during raw receipt'
        record_json(out/'receipt.json',receipt)
        raise ValueError('focused raw receipt deadline HOLD')


def scratch_ok(repo, roots):
    need(shutil.disk_usage(repo).free>=WORK_MIN and shutil.disk_usage("/tmp").free>=TMP_MIN,
         "fixed workspace and temporary free space")
    size=0
    for root in roots:
        need(root.is_dir() and not root.is_symlink(),"owned scratch directory")
        for p in root.rglob("*"):
            st=p.lstat()
            need(stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode),"no symlink/special scratch file")
            if stat.S_ISREG(st.st_mode):size+=st.st_size
            need(size<=SCRATCH_CAP,"original aggregate scratch cap")
    return True

def elf_info(binary):
    b=raw(binary,BINARY_CAP)
    need(b[:6]==b"\x7fELF\x02\x01" and len(b)>=64 and struct.unpack_from("<H",b,18)[0]==62 and
         struct.unpack_from("<H",b,16)[0] in (2,3), "exact Linux x86-64 ELF")
    return info(b)

def run_role(binary, pin, out, repo, verifier, s2, role):
    need(type(s2) is int and s2 in (0,1),'exact S2 role')
    need(role in ('off','on'),'exact isolated role')
    cap_witness(out)
    need(elf_info(binary)==pin,"exact same-job freshly compiled helper")
    binary.chmod(0o500)
    need(stat.S_IMODE(binary.lstat().st_mode)==0o500 and elf_info(binary)==pin,"private exact executable")
    work=out/"empty-work";work.mkdir(mode=0o700)
    argv=["/usr/bin/timeout","--signal=TERM","--kill-after=5s","175s","/usr/bin/time","-v",
          "-o",str(out/"resource.txt"),*limit_argv(),str(binary)]
    with (out/"stdout").open("xb") as stdout,(out/"stderr").open("xb") as stderr:
        started=time.monotonic()
        child=subprocess.Popen(argv,cwd=work,env=native_env(work),stdin=subprocess.DEVNULL,stdout=stdout,
                               stderr=stderr,start_new_session=True)
        body_ok=False;first_error=None
        try:body_ok=wait_body(child.pid,started+175)
        except BaseException as exc:first_error=exc
        finally:
            try:
                code,group=cleanup_group(child,body_ok,started+180)
                if first_error is not None:group["first_error"]=type(first_error).__name__+": "+str(first_error)
                record_json(out/"process-group-cleanup.json",group)
                if time.monotonic()>started+180:
                    group["status"]="HOLD";group["error"]="fixed total watchdog deadline during receipt"
                    record_json(out/"process-group-cleanup.json",group)
            except BaseException as cleanup_error:preserve_first(first_error,cleanup_error)
        if first_error is not None:raise first_error
        need(group["status"]=="CLEAN" and group["absence_verified"] and group["leader_reaped"] and code is not None,
             "focused group cleanup HOLD")
    (out/"exit-status.txt").write_text(str(code)+"\n")
    need(elf_info(binary)==pin,"exact helper bytes after execution")
    (out/"binary-after.sha256").write_text(pin["sha256"]+"\n")
    need(not list(work.iterdir()),"no-file-write role owns empty scratch after exact execution")
    work.rmdir()
    stdout=raw(out/"stdout",CAP,True);stderr=raw(out/"stderr",CAP,True)
    need(len(stdout)+len(stderr)<=CAP and code==0 and stderr==b"","exact bounded raw process exit")
    rss=resource_ok(raw(out/"resource.txt"))
    mode=int(role=='on')
    verified=verifier.receive(stdout,mode,s2)
    need(verified=={'mode':mode,'s2':s2,'cases':23+mode,'internal':3,'corrupt':5 if mode else 0,
                    'source_only_model':True,'performance_claim':False},"independent exact ECPP raw logical tuples")
    final_role_receipt(out,{"role":role,"s2":s2,"binary":pin,"stdout":info(stdout),"verification":verified,"exit":0,
                           "max_rss_kib":rss,"resource_only":True,"benchmark":False,"argv_count":0,
                           "no_file_write":True,"status":"PASS_FOCUSED_CORRECTNESS_ONLY"},started+180)
