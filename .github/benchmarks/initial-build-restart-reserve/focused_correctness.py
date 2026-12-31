"""Exact fixed synthetic correctness successor; no benchmark, corpus or native without external raw/source approval."""
import hashlib,importlib.util,json,os,re,resource,shutil,signal,stat,subprocess,sys,time
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/initial-build-restart-reserve-focused-correctness-v4-20261231\",\"adapter\":\".github/benchmarks/initial-build-restart-reserve/focused_correctness.py\",\"workflow\":\".github/workflows/initial-build-restart-reserve-focused-correctness.yml\",\"static_head\":\"62486b5f311ffa7949ca591b99b4095fc70bdf4e\",\"static_tree\":\"4622426795171431539e53a7292857d82ec0465a\",\"static_branch\":\"validation/initial-build-restart-reserve-compile-only-v2-20261231\",\"product_base\":\"c488ccf8c06819e51d739878225f368909c0ad56\",\"macro\":\"TRIPLEBIT_PRIVATE_INITIAL_BUILD_RESTART_RESERVE\",\"compiler_path\":\".github/benchmarks/initial-build-restart-reserve/compile.py\",\"helper_path\":\".github/benchmarks/initial-build-restart-reserve/focus.cpp\",\"expected_path\":\".github/benchmarks/initial-build-restart-reserve/expected.txt\",\"compiler_source\":{\"bytes\":17579,\"sha256\":\"6f1581b22aa75535c1f0376b4c72ad7924f9261b913c95cd186b3885c15df6bd\"},\"helper_source\":{\"bytes\":4884,\"sha256\":\"1dfd29f19adb3ebb36be6bbe39b858fedf15d25eb28b7056c2578b16ae91cd8b\"},\"expected_source\":{\"bytes\":684,\"sha256\":\"61768f724075ca664670f530c23ac444201a43c3667886353ddcc1aeb8fd58b7\"},\"independent_static_proof\":{\"run\":52959684508,\"sha256\":\"e3425283a6b5eeb3f2603761c2f167964317095cf445b59b18fdf651be78ae1a\",\"focused_artifact\":18327097984,\"focused_zip\":{\"bytes\":6259389,\"sha256\":\"c00c896b96c5c75c900325ba3d8b40a956e12c24987e7f2bb40a7259f879f122\"},\"static_source_manifest_sha256\":\"6daaa41a2b508eaa23f492cb779f205cd43bd02290b6ad690eecbe9c10d24001\"},\"independent_stock_proof\":{\"run\":52959684411,\"sha256\":\"4b5add48df286898eb943c201c6d348727fddd33c932148b0f52a40939c2f49e\",\"head\":\"62486b5f311ffa7949ca591b99b4095fc70bdf4e\",\"tree\":\"4622426795171431539e53a7292857d82ec0465a\",\"success_jobs\":[163969207211,163969207660,163969207670,163969207902],\"skipped_release_jobs\":[163969209844,163982072373],\"artifact_count\":0},\"roles\":{\"off\":{\"role_json\":{\"bytes\":848582,\"sha256\":\"d96c3eed449a3bdf29037b64de8d550e95fe50cef85dbf16c5e62147764ec9a6\"},\"binary\":{\"bytes\":2788552,\"sha256\":\"47fc0eb0c3ba0388b3e84f81091edcb73d7580a1ab0636d777a27e507b5b89fe\"},\"archive\":{\"bytes\":5384016,\"sha256\":\"2d766d11ab1524fdb1a9eed47aa48be0c1f85b4222e431f46ea86d6c5866fdd5\"},\"entry\":{\"bytes\":53608,\"sha256\":\"889927d338ff353072379259eb6962e04632de51fedb4251854fd78b12564533\"},\"objects\":{\"src/query/algebra.cpp\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"src/query/execution.cpp\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"src/query/explore.cpp\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"src/storage/snapshot.cpp\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"src/storage/storage.cpp\":{\"bytes\":156472,\"sha256\":\"d60b08be540bef30e1c31c86ccc331277e3af359b5d64f8b12947ac50c28acc3\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}},\"source\":{\"digest\":\"8f7126c297780b804875d9474e0c4d056fd7b7ad416578aac963391db11d2889\",\"dirs\":54,\"leaves\":1495}},\"on\":{\"role_json\":{\"bytes\":848582,\"sha256\":\"47835a0cd56276d06d7b913a827457f7ff9943e76f228bc4e67436a67906e527\"},\"binary\":{\"bytes\":2788448,\"sha256\":\"1bd4aab1de70258cc4cad401ac51a912a314362a9bcb11e9b50b84ce8c290df6\"},\"archive\":{\"bytes\":5385158,\"sha256\":\"7821942bd60b96b596c2cae824a7dd7a646d68de140c191ee4fd51eee39b9c01\"},\"entry\":{\"bytes\":53608,\"sha256\":\"889927d338ff353072379259eb6962e04632de51fedb4251854fd78b12564533\"},\"objects\":{\"src/query/algebra.cpp\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"src/query/execution.cpp\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"src/query/explore.cpp\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"src/storage/snapshot.cpp\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"src/storage/storage.cpp\":{\"bytes\":157568,\"sha256\":\"d7b75518af13ed1fe3503b2b9450fc7b44d8d45c49c8dc3649f742c0572b423c\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}},\"source\":{\"digest\":\"8f7126c297780b804875d9474e0c4d056fd7b7ad416578aac963391db11d2889\",\"dirs\":54,\"leaves\":1495}}},\"prior_focused_scope\":{\"run\":52936330604,\"head\":\"d98b6c35557ae265d64f53ca82d53ed09d747316\",\"tree\":\"dab2421e0f9c1e41b88d57a04e61b02442723b5d\",\"manifest_sha256\":\"6f60177fa99ddde710f188876563c6d58a2d8d7015c5834e82ac84568f2f85ba\",\"actual_raw_proof_sha256\":\"79b3487657136b5e28b2d04bc89d85c07e80ab8d57613215f4d655cd69a172b5\",\"workflow_sha256\":\"ef4f453e8a542492863db44bc5bc0570b3b0c2ba811e6e3c07ab12483a1ffb0e\",\"scope\":\"Synthetic direct focused correctness only, no protected real-data G+EOF protocol or performance authorization\",\"mode\":[\"off\",\"san\"]}}")
CAP=65536;TOTAL=1024*1024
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
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first focused source')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==PINS['static_head'] and git(repo,'rev-parse',PINS['static_head']+'^{tree}').decode().strip()==PINS['static_tree'],'exact static sole parent')
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in (PINS['adapter'],PINS['workflow'])} and len(paths)==2 and git(repo,'status','--porcelain')==b'','exact two validation additions')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for p in (PINS['compiler_path'],PINS['helper_path'],PINS['expected_path']):
        need(git(repo,'show','HEAD^:'+p)==raw(repo/p,16*1024*1024),'exact inherited source bytes '+p)
    return head
def load_static(repo):
    p=repo/PINS['compiler_path'];exact(p,PINS['compiler_source'],CAP)
    spec=importlib.util.spec_from_file_location('fixed_prior_static_compiler',p);need(spec is not None and spec.loader is not None,'fixed prior static compiler module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    need(m.CONF['macro']==PINS['macro'] and m.BASE==PINS['product_base'] and m.CONF['branch']==PINS['static_branch'],'exact inherited compiler config')
    for tool,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(tool).resolve(strict=True)))==h,'exact pinned compiler/library '+tool)
    return m
def verify_role(m,result,path,pins):
    # Same-job fresh compiler source receipt must match independent earlier raw artifact in full.
    exact(path/'role.json',pins['role_json'],m.LOG)
    exact(path/'focus',pins['binary'],m.MEMBER);exact(path/'entry.o',pins['entry'],m.MEMBER);exact(path/'libtriplebit_core.a',pins['archive'],m.MEMBER)
    need(result['binary']==pins['binary'] and result['archive']==pins['archive'],'exact binary/archive receipt')
    need(info(m.read(path/'entry.o'))==pins['entry'],'exact helper entry raw')
    need(result['source_before']==result['source_after']==pins['source'] and len(result['objects'])==21,'complete reviewed source/archive/member coverage')
    need({p:{'bytes':v['bytes'],'sha256':v['sha256']} for p,v in result['objects'].items()}==pins['objects'],'all exact reviewed core object identities')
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
def check_result(stdout,stderr,expected,code,resource):
    need(code==0 and stdout==expected and not stderr,'exact focused receipt and exit')
    return resource_ok(resource)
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
def run_role(binary,pin,expected,out,m,custody):
    out.mkdir();cap_witness(out)
    need(stat.S_IMODE(binary.lstat().st_mode)==0o644,'private copied static ELF mode')
    exact(binary,pin,m.MEMBER);binary.chmod(0o500)
    need(stat.S_IMODE(binary.lstat().st_mode)==0o500,'exact private execute mode')
    exact(binary,pin,m.MEMBER)
    # Eligible synthetic-only focused policy, not the protected real-corpus G+EOF protocol.
    argv=['/usr/bin/timeout','--signal=TERM','--kill-after=5s','175s','/usr/bin/time','-v','-o',str(out/'resource.txt'),*limit_argv(),str(binary)]
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        started=time.monotonic()
        child=subprocess.Popen(argv,cwd=out,env=native_env(out),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
        custody['native_started']=True
        custody['absence_verified']=False
        body_ok=False
        first_error=None
        try:body_ok=wait_body(child.pid,started+175)
        except BaseException as exc:first_error=exc
        finally:
            try:
                code,group=cleanup_group(child,body_ok,started+180)
                custody['absence_verified']=group['absence_verified']
                if first_error is not None:group['first_error']=type(first_error).__name__+': '+str(first_error)
                record_json(out/'process-group-cleanup.json',group)
                if time.monotonic()>started+180:
                    group['status']='HOLD';group['error']='fixed total watchdog deadline during receipt'
                    record_json(out/'process-group-cleanup.json',group)
            except BaseException as cleanup_error:
                preserve_first(first_error,cleanup_error)
        if first_error is not None:raise first_error
        need(group['status']=='CLEAN' and group['absence_verified'] and code is not None,'focused group cleanup HOLD')
    (out/'exit-status.txt').write_text(str(code)+'\n')
    exact(binary,pin,m.MEMBER)
    (out/'binary-after.sha256').write_text(pin['sha256']+'\n')
    rss=check_result(raw(out/'stdout',CAP,True),raw(out/'stderr',CAP,True),expected,code,raw(out/'resource.txt'))
    final_role_receipt(out,{'binary':pin,'stdout':info(expected),'exit':0,'max_rss_kib':rss,'resource_only':True,'benchmark':False,'argv_count':0,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'},started+180)
def artifact_gate(path):
    need(stat.S_ISDIR(path.lstat().st_mode),'ordinary evidence root')
    allowed={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
    top={'source.json','identity.json','cleanup.json','summary.json','SHA256SUMS'}
    files={};total=0
    for p in path.iterdir():
        st=p.lstat()
        if stat.S_ISDIR(st.st_mode):
            need(p.name in {'off','on'},'exact role directory')
            for q in p.iterdir():
                need(q.name in allowed,'exact receipt file name')
                b=raw(q,CAP,True);files[q.relative_to(path).as_posix()]=b;total+=len(b)
        else:
            need(p.name in top,'exact root receipt name')
            b=raw(p,CAP,True);files[p.name]=b;total+=len(b)
    need(total<=TOTAL and len(files)<=len(top)+2*len(allowed),'bounded focused receipts')
    return files
def group_models():
    from unittest.mock import Mock,patch
    from types import SimpleNamespace
    # Pure mock state transitions only: no signals, processes, /proc or files.
    with patch.object(os,'waitid',return_value=None):assert not terminal_unreaped(20)
    with patch.object(os,'waitid',return_value=SimpleNamespace(si_pid=20,si_code=os.CLD_EXITED)),patch.object(os,'getpgid',return_value=20),patch.object(os,'getsid',return_value=20):
        assert terminal_unreaped(20);owned_group(20)
    for bad in (SimpleNamespace(si_pid=21,si_code=os.CLD_EXITED),SimpleNamespace(si_pid=20,si_code=os.CLD_STOPPED)):
        with patch.object(os,'waitid',return_value=bad):
            try:terminal_unreaped(20)
            except ValueError:pass
            else:raise AssertionError('unowned/nonterminal waitid accepted')
    with patch.object(os,'waitid',return_value=None),patch.object(os,'getpgid',return_value=20),patch.object(os,'getsid',return_value=21):
        try:owned_group(20)
        except ValueError:pass
        else:raise AssertionError('foreign session accepted')
    cases=[
      ('normal',True,(True,set()),[],[],True,'CLEAN',True),
      ('term-survivor',True,(True,{21}),[(True,set())],[signal.SIGTERM],True,'HOLD',True),
      ('kill-survivor',True,(True,{21}),[(True,{21}),(True,set())],[signal.SIGTERM,signal.SIGKILL],True,'HOLD',True),
      ('body-timeout',False,(False,{21}),[(False,{21}),(True,set())],[signal.SIGTERM,signal.SIGKILL],True,'HOLD',True),
      ('proc-unavailable',True,(None,None),[(None,None),(None,None)],[signal.SIGTERM,signal.SIGKILL],False,'HOLD',False),
      ('possible-reused-pgid',True,(True,set()),[],[],False,'HOLD',True),
    ]
    for name,body,initial,after,signals,absent,status,reaped in cases:
        child=Mock();child.pid=20;child.wait.return_value=0
        with patch.dict(globals(),{'owned_group':Mock(),'group_state':Mock(return_value=initial),'await_group':Mock(side_effect=after),'signal_owned':Mock()}):
            with patch.object(time,'monotonic',return_value=100),patch.object(os,'killpg',side_effect=ProcessLookupError if absent else None) as signal0:
                code,receipt=cleanup_group(child,body,180)
                assert receipt['status']==status and receipt['absence_verified']==absent and receipt['leader_reaped']==reaped,name
                assert [c.args for c in globals()['signal_owned'].call_args_list]==[(20,z,180) for z in signals],name
                assert child.wait.call_count==int(reaped),name
                assert signal0.call_count==int(reaped),name
                if reaped:signal0.assert_called_once_with(20,0)
    child=Mock();child.pid=20
    with patch.dict(globals(),{'owned_group':Mock(side_effect=ValueError('unowned')),'signal_owned':Mock()}),patch.object(os,'killpg') as group:
        _,r=cleanup_group(child,True,180)
        assert not r['absence_verified'] and not r['leader_reaped'] and r['status']=='HOLD'
        globals()['signal_owned'].assert_not_called();group.assert_not_called();child.wait.assert_not_called()
    child=Mock();child.pid=20
    with patch.dict(globals(),{'owned_group':Mock(),'group_state':Mock(return_value=(False,{21})),'signal_owned':Mock()}),patch.object(time,'monotonic',return_value=180):
        _,r=cleanup_group(child,False,180)
        assert r['status']=='HOLD' and not r['absence_verified'] and not r['leader_reaped'];globals()['signal_owned'].assert_not_called()
    for limits in (((268435455,1073741824),(65536,65536)),((268435456,1073741823),(65536,65536)),((268435456,1073741824),(65535,65536)),((268435456,1073741824),(65536,65535))):
        with patch.object(resource,'getrlimit',side_effect=limits),patch.object(subprocess,'check_output') as run:
            try:cap_witness(Mock())
            except ValueError:pass
            else:raise AssertionError('inherited limit raised')
            run.assert_not_called()
    import io
    def proc_model(records,expected=None):
        names=[SimpleNamespace(name=str(p)) for p in records]
        scan=Mock();scan.__enter__=Mock(return_value=iter(names));scan.__exit__=Mock(return_value=False)
        def opener(path,*args):
            value=records[int(path.parent.name)]
            if isinstance(value,Exception):raise value
            return io.BytesIO(value)
        with patch.dict(globals(),{'owned_group':Mock()}),patch.object(os,'scandir',return_value=scan),patch.object(Path,'open',opener),patch.object(time,'monotonic',return_value=100):
            if expected is not None:assert group_members(20,180)==expected
            else:
                try:group_members(20,180)
                except (ValueError,OSError):pass
                else:raise AssertionError('unsafe group inventory accepted')
    leader=b'20 (wrapper name) Z 1 20 20 0 0\n'
    proc_model({20:leader,21:b'21 (descendant ) name) S 20 20 20 0 0\n',22:b'22 (unrelated) S 1 22 22 0 0\n',23:FileNotFoundError()}, {21})
    proc_model({20:leader,21:b'21 (invalid session) S 20 20 999 0 0\n'})
    proc_model({20:leader,21:b'21 (alternate own group) S 20 21 20 0 0\n'})
    proc_model({20:leader,21:PermissionError()})
    proc_model({21:b'21 (orphan) S 20 20 20 0 0\n'})
    proc_model({20:leader,21:b'bad stat'})
    # Positive WNOWAIT observation crossing body deadline is not body completion.
    for times,good in (([174.9,175.0],True),([174.9,175.1],False)):
        with patch.dict(globals(),{'owned_group':Mock(),'terminal_unreaped':Mock(return_value=True)}),patch.object(time,'monotonic',side_effect=times):
            assert wait_body(20,175)==good
    with patch.dict(globals(),{'owned_group':Mock()}),patch.object(time,'monotonic',return_value=179),patch.object(os,'killpg') as kill:
        signal_owned(20,signal.SIGTERM,180);kill.assert_called_once_with(20,signal.SIGTERM)
    with patch.dict(globals(),{'owned_group':Mock()}),patch.object(time,'monotonic',return_value=180),patch.object(os,'killpg') as kill:
        try:signal_owned(20,signal.SIGTERM,180)
        except ValueError:pass
        else:raise AssertionError('post-ownership deadline signal accepted')
        kill.assert_not_called()
    first=RuntimeError('first wait error');second=OSError('cleanup receipt write error')
    try:preserve_first(first,second)
    except RuntimeError as caught:assert caught is first and caught.__cause__ is second
    else:raise AssertionError('first failure masked')
    try:preserve_first(None,second)
    except OSError as caught:assert caught is second
    else:raise AssertionError('cleanup failure swallowed')
    for times,good in (([179,179.5],True),([181],False),([179,181],False)):
        writes=[]
        with patch.dict(globals(),{'record_json':Mock(side_effect=lambda p,r:writes.append(dict(r)))}),patch.object(time,'monotonic',side_effect=times):
            try:final_role_receipt(Path('/unused'),{'status':'PASS_FOCUSED_CORRECTNESS_ONLY'},180)
            except ValueError:assert not good and writes[-1]['status']=='HOLD'
            else:assert good and writes[-1]['status']=='PASS_FOCUSED_CORRECTNESS_ONLY'
    print('pure owned group eight states, waitid/session two positives/three rejects, proc inventory one positive/five rejects, inherited AS/fsize no-raise four rejects, body observation boundary one positive/one reject, post-ownership deadline one positive/one reject, first error two cases, final raw deadline one positive/two rejects; no process or native')
def selftest():
    group_models()
    res=b'Maximum resident set size (kbytes): 100\nExit status: 0\n'
    assert check_result(b'abc\n',b'',b'abc\n',0,res)==100
    for args in ((b'abc\nX',b'',b'abc\n',0,res),(b'abc\n',b'x',b'abc\n',0,res),(b'abc\n',b'',b'abc\n',1,res),(b'abc\n',b'',b'abc\n',0,res.replace(b'100',b'1048577')),(b'abc\n',b'',b'abc\n',0,res+b'Exit status: 0\n')):
        try:check_result(*args)
        except ValueError:pass
        else:raise AssertionError('invalid receipt accepted')
    print('pure focus receipt one positive/five rejects; no compiler/native')
def main():
    need(PINS['independent_static_proof'] and PINS['independent_stock_proof'] and all(PINS['roles'].get(n) for n in ('off','on')),'actual independently reviewed immutable static/stock authority required')
    repo=Path.cwd().resolve();head=fixed_git_identity(repo);m=load_static(repo)
    expected=exact(repo/PINS['expected_path'],PINS['expected_source'])
    helper=exact(repo/PINS['helper_path'],PINS['helper_source'])
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'initial-build-work-focused';static=runner/'initial-build-static-focused';out=runner/'initial-build-correctness'
    need(not any(p.exists() for p in (work,static,out)),'fresh exact private paths')
    work.mkdir(mode=0o700);static.mkdir(mode=0o700);out.mkdir(mode=0o700)
    record_json(out/'source.json',{'head':head,'static_head':PINS['static_head'],'static_tree':PINS['static_tree'],'proofs':[PINS['independent_static_proof'],PINS['independent_stock_proof']],'prior_focused_scope':PINS['prior_focused_scope'],'macro':PINS['macro'],'helper':PINS['helper_source'],'expected':PINS['expected_source'],'benchmark':False})
    custody={'absence_verified':True,'native_started':False}
    static_rebuild_complete=False
    try:
        (work/'focus.cpp').write_bytes(helper)
        result={}
        for name,mode in (('off',0),('on',1)):
            target=static/name;target.mkdir()
            result[name]=m.role(repo,PINS['static_head'],mode,'focused',work,target)
            verify_role(m,result[name],target,PINS['roles'][name])
        m.artifact_gate(static)
        static_rebuild_complete=True
        record_json(out/'identity.json',{'off':PINS['roles']['off']['binary'],'on':PINS['roles']['on']['binary'],'all_21_core_each':True,'both_verified_before_either_native':True,'same_job':True})
        for name in ('off','on'):
            run_role(static/name/'focus',PINS['roles'][name]['binary'],expected,out/name,m,custody)
        # Exact pinned compiler/library still present after the synthetic correctness operations.
        for tool,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(tool).resolve(strict=True)))==h,'exact compiler/library post identity')
    finally:
        # Only remove these freshly created private scratch roots, not repository/evidence.
        if static_rebuild_complete and custody['absence_verified']:
            try:
                for p in (work,static):
                    if p.exists():shutil.rmtree(p)
            finally:
                record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':custody['native_started'],'process_group_absence_verified':True,'work_absent':not work.exists(),'static_absent':not static.exists()})
            need(not work.exists() and not static.exists(),'exact private build/executable cleanup')
        else:
            record_json(out/'cleanup.json',{'static_rebuild_complete':static_rebuild_complete,'native_group_started':custody['native_started'],'process_group_absence_verified':custody['absence_verified'] if custody['native_started'] else None,'scratch_retained':True,'work_absent':not work.exists(),'static_absent':not static.exists()})
            if sys.exc_info()[0] is None:raise RuntimeError('static rebuild incomplete or owned process group absence unverified; scratch retained')
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','off_on_exact':True,'benchmark':False,'cleanup_verified':True})
    files=artifact_gate(out)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    artifact_gate(out)
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:selftest()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':artifact_gate(Path(sys.argv[2]))
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
