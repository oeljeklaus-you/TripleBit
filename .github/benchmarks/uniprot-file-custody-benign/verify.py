#!/usr/bin/env python3
"""Compiler-only fixture evidence. Never execute the witness or supervisor."""
import ast, ctypes, hashlib, json, os, pathlib, re, resource, signal, stat, struct, subprocess, sys, time

BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
D=".github/benchmarks/uniprot-file-custody-benign"
W=".github/workflows/uniprot-file-custody-benign-compiler.yml"
BRANCH="validation/uniprot-file-custody-benign-compiler-v3-v3-20261231"
PINS={"benign.c":"aef143daccbc90450d523fa864f7d40389f6165eec1445871b4da6ccba438e6e",
      "benign.py":"12d41babf9032047b22a1754b16b7e7442a1e84f011ce220efb967789221ca05"}
CC="/usr/bin/x86_64-linux-gnu-gcc-13"
READELF="/usr/bin/x86_64-linux-gnu-readelf"
NM="/usr/bin/x86_64-linux-gnu-nm"
FLAGS=["-O2","-nostdlib","-static","-fno-pie","-no-pie","-fno-stack-protector","-fno-builtin",
       "-fno-asynchronous-unwind-tables","-fno-unwind-tables","-Wl,-z,noexecstack","-Wl,--build-id=none"]
CAP=28*1024**2

def check(ok,label):
    if not ok: raise RuntimeError(label)
def hashfile(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
def dump(p,obj):
    p.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n",encoding="utf-8")
def git(*args):
    return subprocess.check_output(["/usr/bin/git",*args],text=True).strip()
def regular(p):
    s=p.lstat();return stat.S_ISREG(s.st_mode) and s.st_nlink==1
TARGET_LIMITS=((resource.RLIMIT_AS,(256*1024**2,1024**3)),
               (resource.RLIMIT_FSIZE,(32*1024**2,32*1024**2)),
               (resource.RLIMIT_CORE,(0,0)))
def admissible_limits(get):
    for key,target in TARGET_LIMITS:
        before=get(key)
        check(all(a==resource.RLIM_INFINITY or a>=b for a,b in zip(before,target)),"existing stricter limit; no raise")
def limits():
    admissible_limits(resource.getrlimit)
    for key,target in TARGET_LIMITS:
        resource.setrlimit(key,target)
        check(resource.getrlimit(key)==target,"exact child cap readback")
def children():
    # This verifier is single-threaded and starts no unrelated child.
    p=pathlib.Path("/proc/self/task")/str(os.getpid())/"children"
    return {int(x) for x in p.read_text().split()}
def subreaper():
    libc=ctypes.CDLL(None,use_errno=True)
    p=ctypes.c_int()
    check(libc.prctl(36,1,0,0,0)==0,"set child subreaper")
    check(libc.prctl(37,ctypes.byref(p),0,0,0)==0 and p.value==1,"subreaper readback")
    check(not children(),"no preexisting children")
def group_members(pgid):
    # The leader is kept unreaped while inspecting/sending group signals,
    # so the PGID cannot be taken over by another process.
    members=set()
    for path in pathlib.Path("/proc").iterdir():
        if not path.name.isdecimal(): continue
        try:
            tail=(path/"stat").read_text().rsplit(")",1)[1].split()
        except FileNotFoundError: continue
        if int(tail[2])==pgid: members.add(int(path.name))
    return members
def terminal(pid):
    return os.waitid(os.P_PID,pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
def wait_until(pid,deadline):
    while time.monotonic()<deadline:
        state=terminal(pid)
        if state is not None: return state
        time.sleep(min(0.01,max(0,deadline-time.monotonic())))
    return None
def reap_owned(pid,deadline,kill,group_ready,leader_terminal):
    # A direct unreaped child still owns its PID/PGID. Cleanup never signals
    # an arbitrary process or a reused PID. Subreaper adopts descendants.
    if kill:
        try:
            if group_ready: os.killpg(pid,signal.SIGKILL)
            else:
                # Child is still at pre-exec gate; no children possible.
                fd=os.pidfd_open(pid,0)
                try: signal.pidfd_send_signal(fd,signal.SIGKILL,None,0)
                finally: os.close(fd)
        except ProcessLookupError: pass
    if not leader_terminal:
        leader_terminal=wait_until(pid,deadline) is not None
    check(leader_terminal,"leader not terminal within original deadline")
    check(time.monotonic()<deadline,"leader reap deadline")
    got,st=os.waitpid(pid,os.WNOHANG)
    check(got==pid and (os.WIFEXITED(st) or os.WIFSIGNALED(st)),"leader not reaped")
    rc=os.waitstatus_to_exitcode(st)
    adopted=False
    while time.monotonic()<deadline:
        owned=children()
        if not owned:
            # No direct children after all prior adopted children are reaped
            # means no remaining subprocess descendants of this subreaper.
            # Do not signal a PGID after its leader has been reaped.
            return rc,adopted
        adopted=True
        for child in sorted(owned):
            check(time.monotonic()<deadline,"adopted cleanup deadline")
            fd=os.pidfd_open(child,0)
            try:
                check(child in children(),"adopted child ownership drift")
                try: signal.pidfd_send_signal(fd,signal.SIGKILL,None,0)
                except ProcessLookupError: pass
                got,status=os.waitpid(child,os.WNOHANG)
                check(got==0 or (got==child and (os.WIFEXITED(status) or os.WIFSIGNALED(status))),"adopted wait status")
            finally: os.close(fd)
        time.sleep(min(0.01,max(0,deadline-time.monotonic())))
    raise RuntimeError("owned descendants not reaped within original deadline")
def child_exec(argv,fd,read_gate,write_gate,logdir):
    try:
        os.close(write_gate)
        # Parent establishes/reads back exact PGID before this gate opens.
        check(os.read(read_gate,1)==b"G","parent group gate")
        os.close(read_gate)
        null=os.open("/dev/null",os.O_RDONLY|os.O_CLOEXEC)
        os.dup2(null,0)
        os.close(null)
        os.dup2(fd,1);os.dup2(fd,2)
        if fd>2: os.close(fd)
        limits()
        os.execve(argv[0],argv,{"PATH":"/usr/bin:/bin","LC_ALL":"C","LANG":"C","TMPDIR":str(logdir)})
    except BaseException:
        try: os.write(2,b"COMPILER_CHILD_SETUP_OR_EXEC_HOLD\n")
        except OSError: pass
        os._exit(127)
def execute(argv,log,seconds=60):
    # Fixed compiler/binutils only. Original total sixty seconds includes
    # cleanup reserve (55 s body + final 5 s); never renew after timeout.
    check(argv[0] in (CC,READELF,NM) and seconds==60,"tool allowlist/deadline")
    check(not children(),"child residue before dispatch")
    admissible_limits(resource.getrlimit)
    start=time.monotonic(); deadline=start+seconds; body=deadline-5
    pid=None; first=None; result=None; cleanup=None; rc=None; group_ready=False
    gate_r=None;gate_w=None
    with log.open("xb") as f:
        try:
            check(time.monotonic()<body,"tool body deadline before dispatch")
            gate_r,gate_w=os.pipe2(os.O_CLOEXEC)
            pid=os.fork()
            if pid==0: child_exec(argv,f.fileno(),gate_r,gate_w,log.parent)
            os.close(gate_r);gate_r=None
            os.setpgid(pid,pid)
            check(os.getpgid(pid)==pid and pid in children(),"exact owned process group")
            group_ready=True
            check(time.monotonic()<body,"tool body deadline before gate")
            check(os.write(gate_w,b"G")==1,"child gate write")
            os.close(gate_w);gate_w=None
            # PID is known direct child; not a PID discovered by name. Do
            # not reap before group inspection or timeout-group kill.
            state=wait_until(pid,body)
            check(state is not None,"tool body timeout")
            check(state.si_pid==pid,"terminal id")
            result=state
            check(time.monotonic()<body,"tool terminal after body deadline")
            check(group_members(pid)=={pid},"lingering process-group member")
            check(children()=={pid},"unexpected adopted descendant")
            check(time.monotonic()<body,"tool inspection after body deadline")
        except BaseException as e:
            first=e
        finally:
            for gate in (gate_r,gate_w):
                if gate is not None:
                    try: os.close(gate)
                    except OSError as e:
                        if cleanup is None: cleanup=e
            if pid is not None and pid>0:
                try:
                    rc,adopted=reap_owned(pid,deadline,first is not None,group_ready,result is not None)
                    check(not adopted,"unexpected adopted descendant cleaned")
                except BaseException as e:
                    if cleanup is None: cleanup=e
            else:
                try: check(not children(),"unowned startup child residue")
                except BaseException as e:
                    if cleanup is None: cleanup=e
    # Keep first error in all HOLD receipts, including deadline/cleanup.
    if time.monotonic()>=deadline or children():
        raise RuntimeError("absolute deadline or owned residue HOLD; first="+str(first)+"; cleanup="+str(cleanup))
    if cleanup is not None: raise RuntimeError("owned cleanup HOLD; first="+str(first)+"; cleanup="+str(cleanup))
    if first is not None: raise first
    check(rc==0,"tool nonzero exit")
    check(regular(log),"log type")
    check(log.stat().st_size<=1024**2,"log size")
    receipt= {"argv":argv,"owned_pid":pid,"owned_pgid":pid,"body_deadline_s":55,"total_deadline_s":60,
            "leader_reaped":True,"adopted_cleanup":False,"children_after":0,"returncode":rc,
            "exact_child_limits":[list(target) for key,target in TARGET_LIMITS]}
    check(not children(),"child residue before tool receipt")
    check(time.monotonic()<deadline,"absolute deadline before tool receipt")
    return receipt
def readelf_static(path):
    b=path.read_bytes()
    check(64<=len(b)<1024**2,"ELF bytes")
    check(b[:16]==b"\x7fELF\x02\x01\x01\x00"+b"\x00"*8,"ELF64 little endian SysV")
    typ,machine,ver,entry,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,shstr=struct.unpack_from("<HHIQQQIHHHHHH",b,16)
    check((typ,machine,ver,flags,ehsize,phsize,shsize)==(2,62,1,0,64,56,64),"ELF executable identity")
    check(1<=phnum<=32 and 1<=shnum<=64 and shstr<shnum and phoff>=64 and shoff>=64 and phoff+phnum*56<=len(b) and shoff+shnum*64<=len(b),"ELF tables")
    pp=[]
    for i in range(phnum):
        t,f,o,v,p,fs,ms,a=struct.unpack_from("<IIQQQQQQ",b,phoff+i*56)
        check(t not in (2,3),"dynamic/interpreter program header")
        check(o+fs<=len(b) and fs<=ms,"program bounds")
        if t==1: check(f&3!=3,"writable executable load")
        pp.append((t,f,o,v,p,fs,ms,a))
    stack=[x for x in pp if x[0]==0x6474e551]
    check(len(stack)==1 and stack[0][1]==6,"one non-executable writable stack")
    check(any(t==1 and f&1 and v<=entry<v+fs for t,f,o,v,p,fs,ms,a in pp),"entry mapped in executable file bytes")
    types=[]
    for i in range(shnum):
        name,t,f,addr,off,size,link,info,align,entsize=struct.unpack_from("<IIQQQQIIQQ",b,shoff+i*64)
        check(t==8 or off+size<=len(b),"section bounds")
        check(t not in (4,6,9,11) or size==0,"no relocations/dynamic/symbol dynamic")
        types.append(t)
    check(types.count(2)==1,"one full symbol table")
    return {"entry":entry,"program_headers":phnum,"sections":shnum,"bytes":len(b),"sha256":hashfile(path)}
def main():
    check(len(sys.argv)==2,"argv")
    out=pathlib.Path(sys.argv[1]).resolve(strict=True)
    check(out.is_dir() and stat.S_IMODE(out.stat().st_mode)==0o700 and not any(out.iterdir()),"fresh evidence directory")
    reserve=5*1024**3; tmpreserve=2*1024**3
    for p,minimum in ((pathlib.Path.cwd(),reserve),(out,tmpreserve)):
        s=os.statvfs(p);check(s.f_bavail*s.f_frsize>=minimum,"free space reserve")
    check(git("rev-parse","HEAD^")==BASE,"exact parent")
    check(git("rev-parse","HEAD^"+"^{tree}")==TREE,"exact parent tree")
    check(git("rev-list","--parents","-n","1","HEAD").split()[1:]==[BASE],"single parent")
    expected={W:"A",D+"/benign.c":"A",D+"/benign.py":"A",D+"/verify.py":"A"}
    changed={}
    for row in git("diff","--name-status","--no-renames","HEAD^","HEAD").splitlines():
        status,path=row.split("\t");check(path not in changed,"duplicate path");changed[path]=status
    check(changed==expected,"exact changed paths")
    check(git("status","--porcelain","--untracked-files=all")=="","clean checkout")
    inherited={'.github/workflows/ci.yml':'400d60f38585b653ba43669643e69bf5716bd361','.github/workflows/java-sdk.yml':'9167e2a3b4fcc52b9aab5001d89428b377767623','.github/workflows/macos-package.yml':'c33958a666d0c9c430274b0f22d99f54e1f3e910','.github/workflows/s3-patents.yml':'e2e3472494acde977d0208a833eee6ee66cb5b8d','.github/workflows/s4-retrieval.yml':'49d9749e6fbcc73838f270c4d48aa62a7c78216d','.github/workflows/volatile-endpoint.yml':'7cd38d8d681b2e5dcf954777633f92493408442d'}
    check(all(git('rev-parse','HEAD:'+p)==h and git('rev-parse','HEAD^:'+p)==h for p,h in inherited.items()),'inherited workflow identity')
    source={n:hashfile(D+"/"+n) for n in PINS}
    check(source==PINS,"source SHA mismatch")
    # Parse only; no import, no exec, no witness/supervisor invocation.
    text=pathlib.Path(D+"/benign.py").read_text(encoding="utf-8")
    compile(text,"benign.py","exec",dont_inherit=True)
    ast.parse(text,filename="benign.py")
    argv=[CC,*FLAGS,D+"/benign.c","-o",str(out/"benign-witness")]
    tools={p:os.path.realpath(p) for p in (CC,READELF,NM)}
    toolhash={p:hashfile(q) for p,q in tools.items()}
    check(toolhash[READELF]=="b48f244581a13e9dc20f2a4760a3e4236e9752e251553b6b33e566809fd469c9" and toolhash[NM]=="2d9ac0fb1f41351fcb82b6b50ed16fd1ff96cc75fca505f89691eafec3548784","historical binutils exact pins")
    dump(out/"source.json",{"parent":BASE,"parent_tree":TREE,"head":git("rev-parse","HEAD"),
        "head_tree":git("rev-parse","HEAD^{tree}"),"source_sha256":source,
        "verifier_sha256":hashfile(D+"/verify.py"),"workflow_sha256":hashfile(W),
        "changed":changed,"inherited_workflows":inherited,"supervisor":"parse-only","tool_paths":tools,"tool_sha256":toolhash})
    subreaper()
    admissible_limits(resource.getrlimit)
    tool_receipts=[]
    for p,label in ((CC,"gcc"),(READELF,"readelf"),(NM,"nm")):
        tool_receipts.append(execute([p,"--version"],out/(label+".version.txt")))
    version=(out/"gcc.version.txt").read_text().splitlines()[0]
    check(version=="x86_64-linux-gnu-gcc-13 (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0","compiler version")
    dump(out/"compiler.argv.json",[CC,"-v",*argv[1:]])
    tool_receipts.append(execute([CC,"-v",*argv[1:]],out/"compile.log"))
    witness=out/"benign-witness"
    check(regular(witness),"witness regular")
    witness.chmod(0o600)  # Raw bytes retained; never invoke this file by path.
    elf=readelf_static(witness)
    tool_receipts.append(execute([READELF,"-W","-h","-l","-S","-s","-d","-r",str(witness)],out/"elf.txt"))
    tool_receipts.append(execute([NM,"-n","--defined-only",str(witness)],out/"symbols.txt"))
    tool_receipts.append(execute([NM,"-u",str(witness)],out/"undefined.txt"))
    check((out/"undefined.txt").read_bytes()==b"","undefined symbols")
    symbols={}
    for line in (out/"symbols.txt").read_text().splitlines():
        m=re.fullmatch(r"([0-9a-f]+) ([A-Za-z?]) (.+)",line)
        check(m is not None,"symbol grammar")
        if m[3] in ("_start","start_c"):
            check(m[3] not in symbols and m[2]=="T","sole code symbol "+m[3]);symbols[m[3]]=int(m[1],16)
    check(set(symbols)=={"_start","start_c"} and symbols["_start"]==elf["entry"] and symbols["start_c"]!=elf["entry"],"entry and C start symbols")
    check({p:hashfile(q) for p,q in tools.items()}==toolhash,"tool changed")
    check({n:hashfile(D+"/"+n) for n in PINS}==PINS and git("status","--porcelain","--untracked-files=all")=="","source changed")
    dump(out/"static.json",{"elf":elf,"symbols":symbols,"witness_executed":False,"supervisor_executed":False,
         "product_executed":False,"dataset":False,"kernel_scope":"UNTESTED","compiler_tool_custody":tool_receipts})
    names={"source.json","gcc.version.txt","readelf.version.txt","nm.version.txt","compiler.argv.json","compile.log","benign-witness","elf.txt","symbols.txt","undefined.txt","static.json"}
    check({p.name for p in out.iterdir()}==names,"closed evidence")
    check(all(regular(p) for p in out.iterdir()),"regular evidence")
    dump(out/"manifest.json",{p.name:{"bytes":p.stat().st_size,"sha256":hashfile(p)} for p in sorted(out.iterdir())})
    check(sum(p.stat().st_size for p in out.iterdir())+128<=CAP,"artifact bound")
    (out/"exact.txt").write_text("BENIGN_V3_STATIC_COMPILER_ONLY_V3_COMPLETE NO_WITNESS NO_SUPERVISOR NO_PRODUCT NO_DATA NO_TIMING\n")
if __name__=="__main__": main()
