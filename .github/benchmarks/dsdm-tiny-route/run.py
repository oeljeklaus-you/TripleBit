"""Focused DSDM no-file-write correctness only. First-created exact branch; no timing or corpus."""
if not __debug__:
    raise RuntimeError("Python optimization forbidden")
import hashlib, importlib.util, json, os, re, resource, shutil, signal, stat, struct, subprocess, sys, time
from pathlib import Path
CAP=65536
TOTAL=1024*1024
BINARY_CAP=16*1024*1024
SCRATCH_CAP=1280*1024*1024
WORK_MIN=5*1024*1024*1024
TMP_MIN=2*1024*1024*1024
PARENT="c488ccf8c06819e51d739878225f368909c0ad56"
PARENT_TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
BRANCH="validation/dsdm-tiny-current-dispatch-focused-20270101"
WORKFLOW=".github/workflows/dsdm-tiny-current-dispatch-focused.yml"
CODE=".github/benchmarks/dsdm-tiny-route"
MACRO="TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE"
DIAG="TRIPLEBIT_DSDM_TINY_DISPATCH_DIAGNOSTIC"
CXX="/usr/bin/x86_64-linux-gnu-g++-13"
CMAKE_SHA="fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660"
TUS=(
    "src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp",
    "src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp",
    "src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp",
    "src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp",
    "src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp",
    "src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp",
    "src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp",
)
# Exact donor guard functions from prior successful Posting no-file focused source
# d347b03e5aa222457e48734e64025f66ed63e3ec0d5009afbd319afabb2be19a.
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

def canonical_json(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict_json(raw_bytes):
    need(type(raw_bytes) is bytes and 0<len(raw_bytes)<=TOTAL,'bounded raw JSON')
    def pairs(items):
        o={}
        for k,v in items:
            need(k not in o,'duplicate JSON key');o[k]=v
        return o
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(token):
        v=float(token);need(v==v and v not in (float('inf'),float('-inf')),'finite JSON');return v
    return json.loads(raw_bytes.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite)
def actual_limit_rows(data):
    need(type(data) is bytes and 0<len(data)<=CAP and data.endswith(b'\n'),'bounded complete actual raw limits')
    lines=data[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full kernel AS/FSIZE line')
    return True
def verify_role_output(verifier,role,stdout,stderr,exit_bytes):
    need(type(role) is int and role in (0,1) and stderr==b'' and exit_bytes==b'0\n','exact role exit and empty stderr')
    return verifier.receive(stdout,role)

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
    actual_limit_rows(limits)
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

def event_projection(event, head):
    need(type(event) is dict and event.get("created") is True and event.get("deleted") is False and
         event.get("forced") is False and event.get("before")=="0"*40 and event.get("after")==head and
         event.get("ref")=="refs/heads/"+BRANCH and event.get("repository",{}).get("full_name")=="oeljeklaus-you/TripleBit",
         "exact original trusted first-created push event")
    return {k:event[k] for k in ("ref","before","after","created","deleted","forced")} | {"repository":"oeljeklaus-you/TripleBit"}

def source_identity(repo):
    head=git(repo,"rev-parse","HEAD").decode().strip()
    need(re.fullmatch("[0-9a-f]{40}",head) is not None and head!="0"*40 and re.fullmatch("[1-9][0-9]{0,19}",os.environ.get("GITHUB_RUN_ID","")) is not None and os.environ.get("GITHUB_ACTIONS")=="true" and
         os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_SHA")==head and
         os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("GITHUB_EVENT_NAME")=="push" and
         os.environ.get("RUNNER_OS")=="Linux" and os.environ.get("GITHUB_JOB")=="focused" and
         os.environ.get("GITHUB_REPOSITORY")=="oeljeklaus-you/TripleBit", "exact scoped first focused CI identity")
    event=event_projection(strict_json(raw(Path(os.environ["GITHUB_EVENT_PATH"]),TOTAL)),head)
    need(git(repo,"show","-s","--format=%P",head).decode().strip()==PARENT and
         git(repo,"rev-parse",PARENT+"^{tree}").decode().strip()==PARENT_TREE and
         git(repo,"status","--porcelain","--untracked-files=all")==b"", "exact sole parent and clean source")
    paths=git(repo,"diff","--name-status","--no-renames",PARENT,head).decode().splitlines()
    reviewed=(repo/CODE/"reviewed-paths.txt").read_text().splitlines()
    product_m={"src/storage/graph.hpp","src/storage/storage.cpp","src/storage/snapshot.cpp"}
    expected={"M\t"+p if p in product_m else "A\t"+p for p in reviewed}
    need(set(paths)==expected and len(paths)==len(expected)==len(reviewed) and len(reviewed)==len(set(reviewed)),
         "exact reviewed source paths")
    need(git(repo,"diff","--check",PARENT,head)==b"", "exact source whitespace")
    base=git(repo,"ls-tree","-r",PARENT,".github/workflows")
    current=git(repo,"ls-tree","-r",head,".github/workflows")
    need(len(base.splitlines())==6 and base==b"".join(x+b"\n" for x in current.splitlines()
         if not x.endswith(b"\t"+WORKFLOW.encode())), "unchanged inherited workflows")
    checks={}
    for line in (repo/CODE/"reviewed-files.sha256").read_text().splitlines():
        h,p=line.split("  ",1)
        need(re.fullmatch("[0-9a-f]{64}",h) and p in reviewed and p not in checks and
             sha(raw(repo/p,16*1024*1024))==h, "exact independently reviewed source hash")
        checks[p]=h
    need(set(checks)==set(reviewed)-{CODE+"/reviewed-files.sha256",CODE+"/reviewed-paths.txt",WORKFLOW},
         "complete reviewed source hash inventory")
    cmake=raw(repo/"CMakeLists.txt",1024*1024)
    need(sha(cmake)==CMAKE_SHA and git(repo,"show",PARENT+":CMakeLists.txt")==cmake,
         "exact unmodified CMake compiler inventory")
    found=re.search(rb"add_library\(triplebit_core\s+(.*?)\n\)",cmake,re.S)
    need(found is not None and tuple(found.group(1).decode().split())==TUS and len(TUS)==21,
         "exact 21 core source inventory")
    return {"kind":"dsdm-tiny-route-source-v1","head":head,
            "tree":git(repo,"rev-parse",head+"^{tree}").decode().strip(),"parent":PARENT,"parent_tree":PARENT_TREE,
            "event":event,"run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":1,"scope":"synthetic-only no-file-write tiny outer dispatch correctness; journal separately HOLD; no timing",
            "source_sha256":checks,"paths":reviewed,"cmake_sha256":CMAKE_SHA,
            "macro":MACRO,"diagnostic_macro":DIAG,"cases":15,"native_performance":False,"callbacks_each":36}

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

def compiler_environment(work):
    return {"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","LC_ALL":"C.UTF-8","HOME":str(work),"TMPDIR":str(work)}

def elf_info(binary):
    b=raw(binary,BINARY_CAP)
    need(b[:6]==b"\x7fELF\x02\x01" and len(b)>=64 and struct.unpack_from("<H",b,18)[0]==62 and
         struct.unpack_from("<H",b,16)[0] in (2,3), "exact Linux x86-64 ELF")
    return info(b)

def compile_role(repo, build, evidence, role):
    need(role in (0,1) and type(role) is int,"exact OFF/ON role")
    build.mkdir(mode=0o700);evidence.mkdir(mode=0o700)
    compiler=Path(CXX).resolve(strict=True)
    need(compiler.is_file() and compiler.stat().st_mode&0o111,"exact fixed compiler")
    compiler_sha=sha(raw(compiler,BINARY_CAP))
    need(compiler_sha=="1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769","exact prior actual fixed compiler")
    flags=["-I"+str(repo/"include"),"-I"+str(repo/"src"),"-I"+str(repo/CODE),
           "-D"+DIAG+"=1","-D"+MACRO+"="+str(role),"-O3","-DNDEBUG","-std=c++20","-pthread"]
    commands=[];objects=[];logs=0
    def execute(argv):
        nonlocal logs
        result=subprocess.run(["/usr/bin/timeout","--signal=TERM","--kill-after=5s","180s",*argv],
                              cwd=build,env=compiler_environment(build),stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=190,check=False)
        logs+=len(result.stdout)+len(result.stderr)
        need(logs<=CAP,"bounded exact compiler output")
        commands.append({"argv":argv,"exit":result.returncode,"stdout":result.stdout.decode("utf-8","strict"),
                         "stderr":result.stderr.decode("utf-8","strict")})
        if result.returncode:
            print("compiler failure",result.returncode,argv[-1],result.stderr.decode("utf-8","replace")[-4096:],file=sys.stderr)
        need(result.returncode==0,"actual exact compiler/link success")
    for i,p in enumerate((*TUS,CODE+"/focused.cpp")):
        obj=build/(str(i).zfill(2)+".o");dep=build/(str(i).zfill(2)+".d")
        argv=[str(compiler),*flags,"-MD","-MF",str(dep),"-c",str(repo/p),"-o",str(obj)]
        execute(argv)
        d=raw(dep,CAP);(evidence/("dep-"+str(i).zfill(2)+".d")).write_bytes(d)
        objects.append({"path":p,"source":info(raw(repo/p,16*1024*1024)),"object":info(raw(obj,BINARY_CAP)),
                        "dependency":info(d),"object_name":obj.name})
    binary=build/"focused"
    execute([str(compiler),*flags,*[str(build/x["object_name"]) for x in objects],"-lpcre2-8","-lcrypto","-o",str(binary)])
    need(len(objects)==22 and len(commands)==23 and all(c["argv"].count("-D"+DIAG+"=1")==1 and
         c["argv"].count("-D"+MACRO+"="+str(role))==1 for c in commands),"uniform all21 core and helper compile/link recipes")
    proof={"kind":"dsdm-tiny-route-compiler-role-v1","role":role,"compiler":{"path":str(compiler),"sha256":compiler_sha},
           "flags":flags,"objects":objects,"commands":commands,"binary":elf_info(binary),
           "product_macro":MACRO,"diagnostic_macro":DIAG,"performance_claim":False}
    record_json(evidence/"compile.json",proof)
    raw(evidence/"compile.json",CAP)
    return binary,proof

def load_verifier(repo):
    p=repo/CODE/"receive.py"
    spec=importlib.util.spec_from_file_location("dsdm_tiny_fixed_receipt",p)
    need(spec is not None and spec.loader is not None,"exact receipt gate module")
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    need(len(m.TABLE)==15 and sum(len(v[-1]) for v in m.TABLE)==36,"exact 15-case/36-callback gate")
    need(m.receive(m.model(0),0)["callbacks"]==m.receive(m.model(1),1)["callbacks"]==36,"exact pure fixed receiver")
    return m

def run_role(binary, pin, out, repo, verifier, role):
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
        need(set(group)=={"pid","body_completed","term_sent","kill_sent","initial_survivors","leader_reaped","absence_verified","status"} and type(group["initial_survivors"]) is int and group["status"]=="CLEAN" and group["absence_verified"] and group["leader_reaped"] and code is not None,
             "focused group cleanup HOLD")
    (out/"exit-status.txt").write_text(str(code)+"\n")
    need(elf_info(binary)==pin,"exact helper bytes after execution")
    (out/"binary-after.sha256").write_text(pin["sha256"]+"\n")
    need(not list(work.iterdir()),"no-file-write role owns empty scratch after exact execution")
    work.rmdir()
    stdout=raw(out/"stdout",CAP,True);stderr=raw(out/"stderr",CAP,True)
    need(len(stdout)+len(stderr)<=CAP and code==0 and stderr==b"","exact bounded raw process exit")
    rss=resource_ok(raw(out/"resource.txt"))
    verified=verify_role_output(verifier,role,stdout,stderr,raw(out/"exit-status.txt"))
    final_role_receipt(out,{"role":role,"binary":pin,"stdout":info(stdout),"verification":verified,"exit":0,
                           "max_rss_kib":rss,"resource_only":True,"benchmark":False,"argv_count":0,
                           "no_file_write":True,"status":"PASS_FOCUSED_CORRECTNESS_ONLY"},started+180)

ROLE_FILES={"compile.json","inherited-limits.json","process-group-cleanup.json","actual-process-limits.txt",
            "observed-cgroup.txt","stdout","stderr","resource.txt","exit-status.txt","binary-after.sha256",
            "receipt.json"}|{"dep-"+str(i).zfill(2)+".d" for i in range(22)}
TOP={"source.json","summary.json","SHA256SUMS"}

def artifact_files(out, checksums):
    need(out.is_dir() and not out.is_symlink(),"owned evidence root")
    need({p.name for p in out.iterdir()}==({"off","on"}|(TOP if checksums else TOP-{"SHA256SUMS"})),
         "closed evidence root inventory")
    files={}
    for role in ("off","on"):
        d=out/role
        need(d.is_dir() and not d.is_symlink() and {p.name for p in d.iterdir()}==ROLE_FILES,
             "closed role raw evidence inventory")
        for p in d.iterdir():files[p.relative_to(out).as_posix()]=raw(p,CAP,p.name=="stderr")
    for name in TOP if checksums else TOP-{"SHA256SUMS"}:files[name]=raw(out/name,CAP)
    need(sum(map(len,files.values()))<=TOTAL,"original aggregate focused raw artifact cap")
    return files

def verify_artifact(repo,out,source,verifier):
    files=artifact_files(out,True)
    expected="".join(sha(files[n])+"  "+n+"\n" for n in sorted(set(files)-{"SHA256SUMS"})).encode()
    need(files["SHA256SUMS"]==expected and canonical_json(strict_json(files["source.json"]))==canonical_json(source),
         "exact closed source and raw artifact checksums")
    roles=[];pids=[]
    for value,label in enumerate(("off","on")):
        prefix=label+"/"
        comp=strict_json(files[prefix+"compile.json"]);receipt=strict_json(files[prefix+"receipt.json"])
        compiler=Path(CXX).resolve(strict=True);build=out.parent/"dsdm-tiny-route-build"/label
        need(build.is_dir() and not build.is_symlink(),"owned exact role compiler output")
        flags=["-I"+str(repo/"include"),"-I"+str(repo/"src"),"-I"+str(repo/CODE),
               "-D"+DIAG+"=1","-D"+MACRO+"="+str(value),"-O3","-DNDEBUG","-std=c++20","-pthread"]
        need(type(comp) is dict and set(comp)=={"kind","role","compiler","flags","objects","commands","binary",
              "product_macro","diagnostic_macro","performance_claim"} and comp["kind"]=="dsdm-tiny-route-compiler-role-v1"
             and type(comp["role"]) is int and comp["role"]==value and comp["diagnostic_macro"]==DIAG and comp["product_macro"]==MACRO and
             comp["performance_claim"] is False and comp["flags"]==flags and
             comp["compiler"]=={"path":str(compiler),"sha256":sha(raw(compiler,BINARY_CAP))} and
             [x["path"] for x in comp["objects"]]==[*TUS,CODE+"/focused.cpp"] and len(comp["commands"])==23,
             "exact actual uniform compile records")
        expected_commands=[]
        for i,obj in enumerate(comp["objects"]):
            n=str(i).zfill(2);dep=build/(n+".d");objpath=build/(n+".o")
            need(set(obj)=={"path","source","object","dependency","object_name"} and obj["object_name"]==objpath.name and
                 obj["dependency"]==info(files[prefix+"dep-"+n+".d"]) and raw(dep,CAP)==files[prefix+"dep-"+n+".d"] and
                 obj["object"]==info(raw(objpath,BINARY_CAP)) and
                 obj["source"]==info(raw(repo/obj["path"],16*1024*1024)),
                 "exact actual compiler object dependency and source closure")
            expected_commands.append([str(compiler),*flags,"-MD","-MF",str(dep),"-c",str(repo/obj["path"]),"-o",str(objpath)])
        binary=build/"focused"
        expected_commands.append([str(compiler),*flags,*[str(build/x["object_name"]) for x in comp["objects"]],
                                  "-lpcre2-8","-lcrypto","-o",str(binary)])
        need(comp["binary"]==elf_info(binary) and [c["argv"] for c in comp["commands"]]==expected_commands and
             all(set(c)=={"argv","exit","stdout","stderr"} and type(c["exit"]) is int and c["exit"]==0 and type(c["stdout"]) is str and
                 type(c["stderr"]) is str for c in comp["commands"]) and
             sum(len(c["stdout"].encode())+len(c["stderr"].encode()) for c in comp["commands"])<=CAP,
             "exact all22 compile and one link command, output, and ELF closure")
        inherited=strict_json(files[prefix+"inherited-limits.json"])
        need(set(inherited)=={"as","fsize"},"exact raw inherited limit records")
        for key,wanted in (("as",[268435456,1073741824]),("fsize",[65536,65536])):
            r=inherited[key]
            need(set(r)=={"inherited","requested"} and type(r["requested"]) is list and all(type(a) is int for a in r["requested"]) and r["requested"]==wanted and type(r["inherited"]) is list and len(r["inherited"])==2 and
                 all(type(a) is int and (a==resource.RLIM_INFINITY or a>=b) for a,b in zip(r["inherited"],wanted)),
                 "raw inherited limits never raised")
        limits=files[prefix+"actual-process-limits.txt"]
        actual_limit_rows(limits)
        cgroup=files[prefix+"observed-cgroup.txt"].splitlines()
        need(len(cgroup)==4 and all(re.fullmatch(key.encode()+rb"=[0-9a-z ]+",line)
             for key,line in zip(("memory.max","memory.swap.max","cpu.max","pids.max"),cgroup)),
             "bounded raw observed cgroup records")
        verified=verify_role_output(verifier,value,files[prefix+"stdout"],files[prefix+"stderr"],files[prefix+"exit-status.txt"])
        group=strict_json(files[prefix+"process-group-cleanup.json"])
        need(set(group)=={"pid","body_completed","term_sent","kill_sent","initial_survivors","leader_reaped","absence_verified","status"} and type(group["initial_survivors"]) is int and group["status"]=="CLEAN" and group["leader_reaped"] is True and group["absence_verified"] is True and
             group["body_completed"] is True and group["term_sent"] is False and group["kill_sent"] is False and
             group["initial_survivors"]==0 and type(group["pid"]) is int and group["pid"]>0,
             "actual clean owned process group")
        need(canonical_json(receipt)==canonical_json({"role":value,"binary":comp["binary"],"stdout":info(files[prefix+"stdout"]),
                      "verification":verified,"exit":0,"max_rss_kib":resource_ok(files[prefix+"resource.txt"]),
                      "resource_only":True,"benchmark":False,"argv_count":0,"no_file_write":True,
                      "status":"PASS_FOCUSED_CORRECTNESS_ONLY"}) and
             files[prefix+"binary-after.sha256"]==(comp["binary"]["sha256"]+"\n").encode(),
             "exact actual role result and independently verified raw gate")
        roles.append(verified);pids.append(group["pid"])
    need(len(set(pids))==2,"distinct same-job owned child groups")
    want={"kind":"DSDM_TINY_ROUTE_PASS_CORRECTNESS_ONLY","source":source["head"],"cases_each":15,"roles":roles,
          "journal_case":"HOLD_SEPARATE_FILE_WRITING_QUALIFICATION","performance_claim":False,"automatic_merge":False}
    need(canonical_json(strict_json(files["summary.json"]))==canonical_json(want),"exact overall correctness-only summary")
    return want

def main():
    need(sys.argv[1:] in ([],["--artifact-gate"]),"exact controller mode")
    repo=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
    temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    out=temp/"dsdm-tiny-route-evidence";build=temp/"dsdm-tiny-route-build"
    source=source_identity(repo);verifier=load_verifier(repo)
    if sys.argv[1:]:
        print(json.dumps(verify_artifact(repo,out,source,verifier),sort_keys=True))
        return
    need(not out.exists() and not out.is_symlink() and not build.exists() and not build.is_symlink(),
         "fresh exact owned run directories")
    out.mkdir(mode=0o700);build.mkdir(mode=0o700);record_json(out/"source.json",source)
    scratch_ok(repo,(out,build))
    compiled=[]
    for role,label in enumerate(("off","on")):
        binary,proof=compile_role(repo,build/label,out/label,role)
        scratch_ok(repo,(out,build));compiled.append((role,label,binary,proof))
    for role,label,binary,proof in compiled:
        run_role(binary,proof["binary"],out/label,repo,verifier,role)
        scratch_ok(repo,(out,build))
    need(source_identity(repo)==source,"unchanged exact source after focused execution")
    roles=[verify_role_output(verifier,v,raw(out/n/"stdout"),raw(out/n/"stderr",CAP,True),raw(out/n/"exit-status.txt")) for v,n in enumerate(("off","on"))]
    summary={"kind":"DSDM_TINY_ROUTE_PASS_CORRECTNESS_ONLY","source":source["head"],"cases_each":15,"roles":roles,
             "journal_case":"HOLD_SEPARATE_FILE_WRITING_QUALIFICATION","performance_claim":False,"automatic_merge":False}
    record_json(out/"summary.json",summary)
    files=artifact_files(out,False)
    (out/"SHA256SUMS").write_text("".join(sha(files[n])+"  "+n+"\n" for n in sorted(files)))
    verify_artifact(repo,out,source,verifier)
    print(json.dumps(summary,sort_keys=True))

if __name__=="__main__":
    main()
