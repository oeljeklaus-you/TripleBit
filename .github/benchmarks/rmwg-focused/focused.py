"""Synthetic exact no-op focused correctness only. Fixed roles and source, no benchmark."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/rmwg-bounded-star-separate-tu-focused-v3-20270102\",\"folder\":\".github/benchmarks/rmwg-focused\",\"workflow\":\".github/workflows/rmwg-bounded-star-separate-tu-focused.yml\",\"compiler_path\":\".github/benchmarks/rmwg-focused/compile.py\",\"helper_path\":\".github/benchmarks/rmwg-focused/focus.cpp\",\"receiver_path\":\".github/benchmarks/rmwg-focused/receive.py\",\"adapter\":\".github/benchmarks/rmwg-focused/focused.py\",\"overlay_path\":\".github/benchmarks/rmwg-focused/DIAGNOSTIC-ONLY-EDITS.json\",\"macro\":\"TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP\",\"product\":[{\"path\":\"src/storage/graph.hpp\",\"status\":\"M\",\"old_blob\":\"597cec6b4f2e830e7920150bee26806b444e2dd9\",\"new_blob\":\"26662e3cdc7afc3f92c04170a1b5790934d24dd5\",\"old_sha256\":\"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c\",\"new_sha256\":\"7652b9eab5b9def7c9cfb3b8dbe799e76584eaec52a384fa15806785dc4a74ff\"},{\"path\":\"src/storage/rmwg_window.cpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"8417480a43de1a56ae6e963862f342733037ece5\",\"old_sha256\":null,\"new_sha256\":\"acb4235d8fb6689d534a4563d788ed7523ce755bc0037b1cbe72cf6417c85698\"},{\"path\":\"src/query/rmwg_root.hpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"6d09c8531ec163faad66389b4781dba3735afe4a\",\"old_sha256\":null,\"new_sha256\":\"1614a950783ed1c99b053d4f6edee16dd7c727e6bd1f0f49adb62108b6d9c678\"},{\"path\":\"src/query/execution.cpp\",\"status\":\"M\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"4d5f20c00195b7426cdb92cdc966c16fa6dd4dad\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"c43789f5b67d2c9b486efe1c0c28443394d1de0dd24fff8dfead092abb583a2c\"},{\"path\":\"CMakeLists.txt\",\"status\":\"M\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"2e40e7529ef500e55e357ea88cfdfcd06255efc6\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"395f22baa57601086a78c6fd30b8db68e5a91976d31456491a8d044de34edc7f\"},{\"path\":\"Makefile\",\"status\":\"M\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"d6f5f6e13ce3dbbfbe690c2432bb0b285f6d9ebc\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"a79d294f55e33bc3752fb05b5ba282cc83651ff146439e96f74dc55df885ee0f\"},{\"path\":\"src/query/rmwg_root.cpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"34650f6769387e57545ec244fc4f27edf8334f05\",\"old_sha256\":null,\"new_sha256\":\"787793ef42ffa1e1eb53e022b8be6e81d5331f32575a48401d1c305bcaf900e4\"}],\"hooked\":[{\"path\":\"src/storage/scan.cpp\",\"blob\":\"c5f79e2a0c59899802f0f48bc83b8d85950e3fb2\"},{\"path\":\"src/query/execution.cpp\",\"blob\":\"e664b2684c8205489236bc084b6156e24e344e35\"},{\"path\":\"src/storage/storage.cpp\",\"blob\":\"fc8f4a6490905262aa4050b4a9c9a222c5c8043c\"},{\"path\":\"src/storage/rmwg_window.cpp\",\"blob\":\"361b1950fe622aa2d4187d9a0e288aa46aae8e9b\"},{\"path\":\"src/query/rmwg_root.cpp\",\"blob\":\"d66ae8f213e6812a14c722abed7234b55cef6f0f\"}],\"compiler_source\":{\"sha256\":\"f30c242f29a383e83bda04a5e10a4223a07b6ec79137871159e19e6de5ce32b9\",\"bytes\":15377},\"helper_source\":{\"sha256\":\"c540e97969abdead75d7bc031d6e97392392b6593016d6ba7d65ffd6cc42d726\",\"bytes\":21462},\"receiver_source\":{\"sha256\":\"ef68e45e3905844907152f50d9ad48c6f20935d5665464adbb7b19a073b256d3\",\"bytes\":7530},\"overlay_source\":{\"sha256\":\"a6ce965ebe4ac875de06625c4d3526bf2bfd5f9047d2039aaaaa5ef5fd5d0614\",\"bytes\":11650},\"fixture_files\":[{\"path\":\".github/benchmarks/rmwg-focused/fixtures.hpp\",\"sha256\":\"c56bbac108278e17cc5486f44b932edf64026a8ea1c9dab073be9ee6ba4e940d\",\"bytes\":10680},{\"path\":\".github/benchmarks/rmwg-focused/observer.hpp\",\"sha256\":\"70194ceffe623521bf817da9a5ddef0a3304858be6e6c71fdc96744972bb0aae\",\"bytes\":7049},{\"path\":\".github/benchmarks/rmwg-focused/receipt_oracle.py\",\"sha256\":\"777b7e963037f5908652950a8e4c01433d71f61e1b5b716658b927851b6aa62e\",\"bytes\":22465},{\"path\":\".github/benchmarks/rmwg-focused/RECEIPT-EXPECTED.json\",\"sha256\":\"945fb23f4557317c13afe89a101b969f4dee1379bb54f69aec88d64b2133a05d\",\"bytes\":56922},{\"path\":\".github/benchmarks/rmwg-focused/receiver_pure_test.py\",\"sha256\":\"9dc1ac21749387b910569684693425c1105d1fe630d52c8531a8c59814ccd3f6\",\"bytes\":3645}],\"cert_path\":\".github/benchmarks/rmwg-focused/RECEIPT-EXPECTED.json\",\"cert_source\":{\"sha256\":\"945fb23f4557317c13afe89a101b969f4dee1379bb54f69aec88d64b2133a05d\",\"bytes\":56922},\"oracle_path\":\".github/benchmarks/rmwg-focused/receipt_oracle.py\",\"oracle_source\":{\"sha256\":\"777b7e963037f5908652950a8e4c01433d71f61e1b5b716658b927851b6aa62e\",\"bytes\":22465},\"clean_storage\":{\"path\":\"src/storage/storage.cpp\",\"bytes\":41272,\"sha256\":\"9bb4b3986080a9176af5838309e03a7299c0ddeafccaddb26612fc39f3138a5c\",\"blob\":\"53b7a5ec5a3d52245b5b4560a3bad394d9118c8d\"},\"clean_scan\":{\"path\":\"src/storage/scan.cpp\",\"bytes\":19305,\"sha256\":\"30c6b14e14dc68b1b9fe585d3a7cd5261d7836b285ee6dfa28ee7edef0d84316\",\"blob\":\"57f1d8f80a81c98c6dbd8db47a265d57da942c16\"}}")
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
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
def no_duplicate_json(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,'duplicate JSON key');out[k]=v
    return out
def strict_json(raw):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,'bounded raw JSON')
    def bad(_):raise ValueError('nonfinite JSON')
    def finite(v):
        x=float(v);need(math.isfinite(x),'finite JSON number');return x
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=no_duplicate_json,parse_constant=bad,parse_float=finite)
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def event_identity(event,head):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'strict first created push flags')
    need(event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+PINS['branch'],'strict zero-before exact ref and after')
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='focused','exact first focused source')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000))
    event_identity(event,head)
    need(type(event.get('repository')) is dict and event['repository'].get('full_name')=='oeljeklaus-you/TripleBit','actual first-created event repository')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={PINS[k] for k in ('adapter','workflow','helper_path','receiver_path','compiler_path','overlay_path')}
    additions.update(v['path'] for v in PINS['fixture_files'])
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{p['status']+'\t'+p['path'] for p in PINS['product']} and len(paths)==18 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact 4 modified product + 3 added product + 11 validation additions')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for name in ('compiler','helper','receiver','overlay'):
        exact(repo/PINS[name+'_path'],PINS[name+'_source'],2_000_000)
    for spec in PINS['fixture_files']:
        exact(repo/spec['path'],{'bytes':spec['bytes'],'sha256':spec['sha256']},2_000_000)
    for product in PINS['product']:
        candidate=raw(repo/product['path'],2_000_000)
        need(sha(candidate)==product['new_sha256'],'exact clean product source hash')
        if product['status']=='M':
            old=git(repo,'show',BASE+':'+product['path'])
            need(sha(old)==product['old_sha256'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact old clean source')
        else:need(product['status']=='A' and product['old_blob'] is product['old_sha256'] is None,'exact added clean source')
        need(b'TRIPLEBIT_TEST_RMWG' not in candidate and b'rmwg_focus_hook' not in candidate and b'rmwg-focused/observer.hpp' not in candidate,'test witness never in product')
        need(git(repo,'rev-parse','HEAD:'+product['path']).decode().strip()==product['new_blob'],'exact clean git blob')
    for storage in (PINS['clean_storage'],PINS['clean_scan']):
        exact(repo/storage['path'],{k:storage[k] for k in ('bytes','sha256')},2_000_000)
        need(git(repo,'rev-parse','HEAD:'+storage['path']).decode().strip()==storage['blob'] and git(repo,'rev-parse',BASE+':'+storage['path']).decode().strip()==storage['blob'],'unchanged tracked storage/scan source; diagnostic overlay only')
    return head
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity '+path)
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
    need(code==0 and not stderr,'exact focused exit and empty stderr')
    expected(stdout) # Exact role-specific receiver; paired verification follows.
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
    actual=raw(out/'stdout',CAP,True)
    rss=check_result(actual,raw(out/'stderr',CAP,True),expected,code,raw(out/'resource.txt'))
    final_role_receipt(out,{'binary':pin,'stdout':info(actual),'exit':0,'max_rss_kib':rss,'resource_only':True,'benchmark':False,'argv_count':0,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'},started+180)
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
    def expected(v):need(v==b'abc\n','exact raw')
    assert check_result(b'abc\n',b'',expected,0,res)==100
    for args in ((b'abc\nX',b'',expected,0,res),(b'abc\n',b'x',expected,0,res),(b'abc\n',b'',expected,1,res),(b'abc\n',b'',expected,0,res.replace(b'100',b'1048577')),(b'abc\n',b'',expected,0,res+b'Exit status: 0\n')):
        try:check_result(*args)
        except ValueError:pass
        else:raise AssertionError('invalid receipt accepted')
    print('pure role receipt one positive/five rejects; no compiler/native')
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/rmwg_root.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/rmwg_window.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_RMWG=1','-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/hook/NDEBUG defines')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need({'src/query/execution.cpp','src/query/rmwg_root.cpp','src/storage/rmwg_window.cpp'}<=set(changed)<=allowed,'exact dependency-local role delta; execution and two new TUs mandatory')
    return same,changed
EXEC_FILE='src/query/execution.cpp'
ROOT_FILE='src/query/rmwg_root.cpp'
WINDOW_FILE='src/storage/rmwg_window.cpp'
ROOT_HEADER='src/query/rmwg_root.hpp'
OBSERVER='.github/benchmarks/rmwg-focused/observer.hpp'
EXEC_OFF_REPO={'include/triplebit.hpp','src/common/external_sort.hpp','src/query/algebra.hpp',
    'src/query/blank_scope.hpp','src/query/constant_lookup.hpp','src/query/dataset_merge.hpp',
    EXEC_FILE,'src/query/parallel/parallel_scan.hpp','src/query/parallel/query_workers.hpp',
    'src/query/profile_clock.hpp','src/rdf/rdf_value.hpp','src/storage/dataset_blanks.hpp',
    'src/storage/graph.hpp','src/storage/ordered_probe_test.hpp','src/storage/overlay_estimates.hpp',
    'src/storage/recovery_test.hpp','src/storage/wal_changes.hpp','src/storage/wal_dictionary.hpp',OBSERVER}
WINDOW_ON_REPO={WINDOW_FILE,OBSERVER,'include/triplebit.hpp','src/storage/dataset_blanks.hpp',
    'src/storage/graph.hpp','src/storage/overlay_estimates.hpp','src/storage/wal_changes.hpp','src/storage/wal_dictionary.hpp'}
ROOT_ON_REPO=(WINDOW_ON_REPO-{WINDOW_FILE})|{ROOT_FILE,ROOT_HEADER}
IMPLICIT_SYSTEM={'/usr/include/stdc-predef.h':'8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15'}
EXEC_SYSTEM_SHA='685e9d9222898ccaafeaf0fddfecba15876f69370e0bf7123d1c655a4b238630'
ROOT_REQUIRED_SYSTEM={"/usr/include/c++/13/algorithm":"c55611e1e22ff59834014a94a865102fd12d3251d6f7a2eee55a0ed7bcc258a7","/usr/include/c++/13/array":"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d","/usr/include/c++/13/cstddef":"4c2d040665238342a02ce6e15549b1e3759c4f46a5c976989f1b98ed2516886c","/usr/include/c++/13/cstdint":"29bc7e260080af288db27a319732a7d6742cd98d6011c65de08e64169e35d93a","/usr/include/c++/13/limits":"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df","/usr/include/c++/13/map":"a4106bf3312db9f83943e2cd5b9a292e3f43355e2237485962a91d71e832390e","/usr/include/c++/13/memory_resource":"9215feafea5e88c43086e80fb1b501e76bf0ade242ce1306e1eea4f6970f1790","/usr/include/c++/13/optional":"678ca1f71fcea01c8fb4291b3992c03886a10700f7e310a9890a6d0179981753","/usr/include/c++/13/stdexcept":"cb5eef895abb12dea1c4e9bea24cbad86a5ec92a1f952e21f0c30da9e7a88b74","/usr/include/c++/13/stop_token":"22eff2280e653cf213ef5b7e8222c76ad2345e8c103aa8771240e4881e2483ac","/usr/include/c++/13/string_view":"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247","/usr/include/c++/13/unordered_map":"37b488b030b24c48dd1a444ff211d788275004b8a5abe110fe24082c653e031a","/usr/include/c++/13/vector":"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56"}
WINDOW_REQUIRED_SYSTEM={p:v for p,v in ROOT_REQUIRED_SYSTEM.items() if p.rsplit('/',1)[-1] in ["algorithm","stdexcept","array","cstddef","cstdint","stop_token","map","memory_resource","unordered_map"]}
def role_dependencies(a,b):
    def subset(s,t):return s.keys()<=t.keys() and all(t[k]==v for k,v in s.items())
    def shape(x):need(type(x) is dict and set(x)=={'repo','system','sha256'} and type(x['repo']) is dict and type(x['system']) is dict and re.fullmatch('[0-9a-f]{64}',x['sha256']) is not None,'typed dependency record')
    for p in CORE_NAMES:
        x,y=(a['objects'][p]['dependencies'],b['objects'][p]['dependencies']);shape(x);shape(y)
        if p==EXEC_FILE:
            need(set(x['repo'])==EXEC_OFF_REPO and set(y['repo'])==EXEC_OFF_REPO|{ROOT_HEADER} and subset(x['repo'],y['repo']) and x['system']==y['system'] and len(x['system'])==370 and sha(canon(x['system']))==EXEC_SYSTEM_SHA and subset(IMPLICIT_SYSTEM,x['system']) and x['sha256']!=y['sha256'],'exact private root header dependency only')
        elif p in (ROOT_FILE,WINDOW_FILE):
            required=ROOT_ON_REPO if p==ROOT_FILE else WINDOW_ON_REPO
            direct=ROOT_REQUIRED_SYSTEM if p==ROOT_FILE else WINDOW_REQUIRED_SYSTEM
            need(set(x['repo'])=={p} and set(y['repo'])==required and subset(x['repo'],y['repo']) and x['system']==IMPLICIT_SYSTEM and subset(x['system'],y['system']) and subset(direct,y['system']) and x['sha256']!=y['sha256'],'exact empty OFF and complete ON project dependencies; independently rebound system additions')
        else:need(canon(x)==canon(y),'exact unchanged old generic dependency')
    need(canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']),'exact same focused helper dependencies')
    return True
def dependency_delta_models():
    from copy import deepcopy
    def d(repo,system,raw):return {'repo':{p:'a'*40 for p in repo},'system':dict(system),'sha256':raw*64}
    a={'objects':{p:{'dependencies':d({p},IMPLICIT_SYSTEM,'1')} for p in CORE_NAMES},'entry':{'dependencies':d({PINS['helper_path']},IMPLICIT_SYSTEM,'1')}}
    actual_model={"/usr/include/alloca.h":"2430efb7a25b526aedff1f1e3b78c88a1aef5a3d73b2bdb9e92bda45930348ea","/usr/include/asm-generic/errno-base.h":"2c148e92b8318deeb767fabd60822113e575ee664ff09a1873aed8f7a495793c","/usr/include/asm-generic/errno.h":"fb7b5a504015f3a9074c641e7371b250d867d751d90e4a22a8ac17fced3d50af","/usr/include/c++/13/algorithm":"c55611e1e22ff59834014a94a865102fd12d3251d6f7a2eee55a0ed7bcc258a7","/usr/include/c++/13/array":"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d","/usr/include/c++/13/atomic":"0990103f82613f9d103e2e950d1f6bfa085ff86ead1d3776cffea5346ba99e5d","/usr/include/c++/13/backward/auto_ptr.h":"498c8c6d89bc8245d2fbb32596242a8637ce9028dc9a703de66468bdd187b2f6","/usr/include/c++/13/backward/binders.h":"ac90cb28dae666efddaf9caf2914d31d85ecaba07fa1358e5f0e9c49f1b360f2","/usr/include/c++/13/bit":"2599e0359c2438b323032e67c006ead65538ae8c3d6994c1021611761de74e97","/usr/include/c++/13/bits/algorithmfwd.h":"5d978a3892572cf4b466c36b7ab9e98c568e2c839f434f9e363478d2c75a965c","/usr/include/c++/13/bits/align.h":"fe4e5bf008fb399671e6e208f7d90bed7c21943c4aef49fa18a9bb197bddd28e","/usr/include/c++/13/bits/alloc_traits.h":"7a2d3f82de7048f14bcc511ce917eef4aacda00745173bf51d2bbcee5c1e8cbb","/usr/include/c++/13/bits/allocated_ptr.h":"9089928af3f8187afa77935c1ff6e339886391e0f39ba6b4bbfab0c836b0af52","/usr/include/c++/13/bits/allocator.h":"47d51d016ffb3032679032199c05e946ff6c3e24fffbc10a73ca72d9850afe98","/usr/include/c++/13/bits/atomic_base.h":"0624264bd6a8e01d7c74d8fc484845b09a28a9cb5340cc8d92d3d2178b674154","/usr/include/c++/13/bits/atomic_futex.h":"454baee693ab45c6697b3f14a3dc398b7a425d2a7402a75b4fbc67ae45ceb670","/usr/include/c++/13/bits/atomic_lockfree_defines.h":"51fc5cdbeaf43efb89ea181d8ef4fbd1ed5c5fe733aaa4f50687668770a12c09","/usr/include/c++/13/bits/atomic_timed_wait.h":"d1e0fe1def715844c336bfa1e52b1e89583a6164a6a16864b779fa7d44579662","/usr/include/c++/13/bits/atomic_wait.h":"498b830e1f43263317932463a018eb350535624098c2d3d2ecf19fc40689c9a5","/usr/include/c++/13/bits/basic_ios.h":"e29573e9c677801d747f730d543869d18283708819e7e7db60bee739c860f108","/usr/include/c++/13/bits/basic_ios.tcc":"397651308050e0bf9085fd8277e89c861a6027be051330cb77bf11800dcd9788","/usr/include/c++/13/bits/basic_string.h":"a59d74827107619a8b6c78dd8aef60a19d87154ae483f6b8546f10841800a12b","/usr/include/c++/13/bits/basic_string.tcc":"f98bb3939ab623912042fb4226d21cec2b0e79c2d1b0e43bbdb12d1dc99f46c1","/usr/include/c++/13/bits/char_traits.h":"4dac880f8267dec487ab510edd2cf183db48af456e7320dbe390940eb7eab5ee","/usr/include/c++/13/bits/charconv.h":"86f5920d373ebdaa70662ab329c560aefda4262830c9f2d218aaf7dea481a754","/usr/include/c++/13/bits/chrono.h":"b089fb4acacadb61685fa7b154a3641429f462a6dcb09d54fc9bc924cf9df747","/usr/include/c++/13/bits/chrono_io.h":"31027a579b956d8fac11a61e1856a0f7ede8866f62e9a6c8df0af5769f642854","/usr/include/c++/13/bits/codecvt.h":"8621afd3bcd276ff8de6812903d1251c72cde0ba61ffc0833c63f1872f5bcdd5","/usr/include/c++/13/bits/concept_check.h":"c482dc71726b9e43301072aa91dcb9cf656a60e1e95c3a0771b203bfa6e92a1d","/usr/include/c++/13/bits/cpp_type_traits.h":"aca4b7c48ea5aeff76ab166e2c0b1e1cc722ba83f575370d353022bc5f018d2c","/usr/include/c++/13/bits/cxxabi_forced.h":"52d2feedf36e87533fd533afe3be556cb327768942b3bc7452c8fd48ebc9a30e","/usr/include/c++/13/bits/cxxabi_init_exception.h":"f8bd572b346acfb0d8015db0ecb097e16c664c0e808717f6c50afa93c41db0ab","/usr/include/c++/13/bits/deque.tcc":"8d571d0361d5de4d439ca33b618235833ee6044e7fbd9f518feb829210154247","/usr/include/c++/13/bits/enable_special_members.h":"070d9ec45cf21a271ad4f753bfedbb905c01f3467e09e80c4f2db4c5aa46938c","/usr/include/c++/13/bits/erase_if.h":"614f5acdd5003a7d57098a0378a85ebba28b90ff935c3f832b21543e4b77a94f","/usr/include/c++/13/bits/exception.h":"0c791fb8982c963ad9a966f6cdb02116733cb56b242b62a7290a2d5ff54a2290","/usr/include/c++/13/bits/exception_defines.h":"0beed39250847d70b5f69a21aad761f634472338578d84b221d16b510197f8da","/usr/include/c++/13/bits/exception_ptr.h":"2ee455bed4944f3560ee4e6e40804462e95543dc7505c51444bfa198fbdee9c8","/usr/include/c++/13/bits/fs_dir.h":"4ee42f26b2e1781338174b4ff0d7753151f4023537c4cb8fd483fa43ed58bfbf","/usr/include/c++/13/bits/fs_fwd.h":"45108207356911b17bd22fe492fc9b8b31122b764111e015a7cc1fa7f86f3925","/usr/include/c++/13/bits/fs_ops.h":"7b2e058fda1d6e7089f5e27a4eb6a12b56e9c4bbd37b2ca8250e76746751b461","/usr/include/c++/13/bits/fs_path.h":"ddd530bf08bf84ee6496891ba7fb6221f4f0e2fef81fa45643df611de2a89e21","/usr/include/c++/13/bits/functexcept.h":"8737dd16b0c905da8d84449e44a260be8b0076ad933260c4b2756aab9eee41b0","/usr/include/c++/13/bits/functional_hash.h":"ecbde834cd89e70c9dc58b386539afcb8481dcf302efcdb2a35b553b1b5a57a2","/usr/include/c++/13/bits/hash_bytes.h":"2d67eacaf1c34dad0d25475dac84128f2d3b45ab3260bb0e9973b2d1949d7e59","/usr/include/c++/13/bits/hashtable.h":"31822462261338f25382cdcb94f609bb78fbb4f2743212fe74fbebdc784ff67d","/usr/include/c++/13/bits/hashtable_policy.h":"c0fcc494a20e6474d2f096c3cef0b63fec6391ff88b688b2b41e1715a131c9e7","/usr/include/c++/13/bits/invoke.h":"c2fc914108709d352e7e5d504760cea5f9352e2ed44aed6c23e5ff31933d2721","/usr/include/c++/13/bits/ios_base.h":"4b5fbf004bfa04fe2d8ebdb16796975df2b1c5039f271786a7f8ef2e99ca3d9d","/usr/include/c++/13/bits/istream.tcc":"4b10ee4bb4ddaae6c9b129766aeda32d5c4fc99411b856db1dd5ab4cb2de94fc","/usr/include/c++/13/bits/iterator_concepts.h":"7defb2b1b5d4684951c61f28952ed32f855d1b1a84b628fcb8c68eab350f6b7a","/usr/include/c++/13/bits/locale_classes.h":"46e59255a87546994480b1f959008942100f396833e12f89571ec400dd031509","/usr/include/c++/13/bits/locale_classes.tcc":"c16e2982b583c20dd8b7c1aa7e3f12af4b17c541c18df48ccb4b937b4889dc29","/usr/include/c++/13/bits/locale_conv.h":"c8ae7ad66dda48135699eca8c738c4972355ec95185d2b509929478d4d4f1fe5","/usr/include/c++/13/bits/locale_facets.h":"ca196a186db14760a8f131f6ff257fb3bf4f247e2d7542772b6f17a68e45caa2","/usr/include/c++/13/bits/locale_facets.tcc":"9ba29fa5b08f571ff4bfbee8acd35e3f71cf4647b2f6fd02712e5d11119f30fb","/usr/include/c++/13/bits/locale_facets_nonio.h":"16ffbd8fad0e4edff9d952050e59b444f4f63b66d61e830dd43bf4ee18fb5263","/usr/include/c++/13/bits/locale_facets_nonio.tcc":"2d320ef18846a038f4335f307155580f2a71fdd99253da9cca324728dc64569e","/usr/include/c++/13/bits/localefwd.h":"85ac9864845a5851e751da31c97e180973b336428c17ccc568c23b1b1ad25dce","/usr/include/c++/13/bits/max_size_type.h":"ae327080298019150e52d1fb5ff5dfbc7675d791e78ea4a1121da5b701238ae2","/usr/include/c++/13/bits/memory_resource.h":"bf1c4f30ccdbe2b5439278d9ca718c2f3abe47b4c0a25306a046a8d4587cc573","/usr/include/c++/13/bits/memoryfwd.h":"050db8ce90833b34cc5b5d52aeb92fedea2676c29d1bcb7fa2518d28ad1ab896","/usr/include/c++/13/bits/move.h":"5e41f80bc11328a0d38f80dfefc2a2347a44c1a2e28da99e64cdaf3dceb5ccbc","/usr/include/c++/13/bits/nested_exception.h":"ebdd3adf033f4a80580b6919e61ac910dc65a51dbb5e0d97df37bab39502c11b","/usr/include/c++/13/bits/new_allocator.h":"22a5a1f0100d4d5fb900e1dddac9fc4e18470374e2b4e88430baea699c6fe583","/usr/include/c++/13/bits/node_handle.h":"21b73b3867bb38f0c4db4c4575c553590b506a5aae653e9b31d1843197237d29","/usr/include/c++/13/bits/ostream.tcc":"e415e3f82bfbbcbd5c4499e64751f04f4c2881b45383d0dd45c16a496b15adbc","/usr/include/c++/13/bits/ostream_insert.h":"2492a479eb7779fab8ecb917d4770b7ce079d836da0753e007213e70b4218018","/usr/include/c++/13/bits/parse_numbers.h":"f592f8899f8ffb464e17cc54c8601dc6b3da9b4b033e2982d6d3a66285ddbb42","/usr/include/c++/13/bits/postypes.h":"8bdcef3f458662b001fdaf6c4e3b2194754015bf8003b6b662d3868c9f5089ac","/usr/include/c++/13/bits/predefined_ops.h":"ce9d56d558600432c950b79b126a4ae02b0b5cbf6b1b738db594f10465f25302","/usr/include/c++/13/bits/ptr_traits.h":"3a855fd07de6317f11d95ce3f9c873ae3ea4675867236b5b065502db20fac292","/usr/include/c++/13/bits/quoted_string.h":"bd9c1850f1db5b155d49692af30c47bb1e6b0aa401a62736cec869dec3f50296","/usr/include/c++/13/bits/range_access.h":"3f9bdb37ae323c2121a985b37ddb1a4eb39ce68d076971f3dafb8180dad8c78a","/usr/include/c++/13/bits/ranges_algo.h":"997c7717ee702f664bbf7bccb0f4fce2339756b1435050f333cebc772c06997d","/usr/include/c++/13/bits/ranges_algobase.h":"f9be8079fe5ef35e672bf2d111e9dcf8fd8b1c6b99384c04e1c1ef56cdc63ecb","/usr/include/c++/13/bits/ranges_base.h":"6fa20a79998526846390872932f9575ac37f7fdfa366fb4c77457212d23ede70","/usr/include/c++/13/bits/ranges_cmp.h":"53b197b1720ba21ce55b472b80cf0dd09e17cffa3bcc9a38de40b845c8eca6fb","/usr/include/c++/13/bits/ranges_uninitialized.h":"1e7a21f3531b507bac84f9886044d6cb90a55047d890c3ee63c3016576a167c6","/usr/include/c++/13/bits/ranges_util.h":"2d244c1f43fa198dd0d99c2a88f26a69f1be26b73812a2954ca5839128b3bd73","/usr/include/c++/13/bits/refwrap.h":"b94631f9e320dd8fb0b108ccb2b5f319837aa0f4f3196e13e65f4b3ccc7a93ad","/usr/include/c++/13/bits/requires_hosted.h":"e3a41079a079eb22fe7e9b45271ab5e8e2a051b3fff4cd4e971ecdc2ab874fe2","/usr/include/c++/13/bits/semaphore_base.h":"674a5a2e25579277f9037eb2e39cbe505f195eb367a0b07fe445b33eb44949f8","/usr/include/c++/13/bits/shared_ptr.h":"d0a48c15949c20b3be927e07147032efc60841f84c75d4a5519a784fb1cfe7ed","/usr/include/c++/13/bits/shared_ptr_atomic.h":"d3809ec09a8429a18e33b59ec34f7d3304193b5cfb0aa01a697f6bc53c2dd1b1","/usr/include/c++/13/bits/shared_ptr_base.h":"e54d404d50842656ad03236a166f8bdf0fdd6badd17708e1a9b1911fce33612f","/usr/include/c++/13/bits/specfun.h":"ec8e5d7df4d390e8de6cc020b4b59a48a68e260d23077ec6bf658acff33e9fd2","/usr/include/c++/13/bits/sstream.tcc":"372b22d2c3315d29b045797a869653f450108294537069ed8b87614135da7fe4","/usr/include/c++/13/bits/std_abs.h":"862b7044b3c936d7c9972193d76d3764affa50835a5cf68eaaedada04c4a670e","/usr/include/c++/13/bits/std_function.h":"0b99d5c168b1ca1c5eff54844f9b1c22ce6a01e9de06215bbbb5f048c11776c8","/usr/include/c++/13/bits/std_mutex.h":"cd2d17cd550c8e6e6bf0132e28b459e928242738968dcd41e71d74aa3d3aa915","/usr/include/c++/13/bits/std_thread.h":"bfaeaa41bf061e826c96cbee7ee3c453250918b7c3e7cc96b01693ee31751233","/usr/include/c++/13/bits/stl_algo.h":"5d171b391df65fc178718d793f121c997942d0bdc4e713110bba08464c81b6bc","/usr/include/c++/13/bits/stl_algobase.h":"0228624bb5e66b6d9692394acc9ddaf1d495d988f956531e497733c872958035","/usr/include/c++/13/bits/stl_bvector.h":"9bfc29847b0f50a60fec29651186c00e22cfeecac35c88334c10f1ae351c3285","/usr/include/c++/13/bits/stl_construct.h":"65d0fff8a35f851444573b2a7b895b66c39c3fff4c843f73055ab038410a96b6","/usr/include/c++/13/bits/stl_deque.h":"8191c299f1fcd112a439a4e6142f4b640ea665452ed3fc40d791b7a6719661bd","/usr/include/c++/13/bits/stl_function.h":"da5e4fffb13e1c7a9d3f018647b99f0e1771ccb9cc4477188207794b3c283b77","/usr/include/c++/13/bits/stl_heap.h":"c9dec118983f11abe6da7adbb66c47a7efcffabfd320134cb12cc6f509d54026","/usr/include/c++/13/bits/stl_iterator.h":"b40c5a887791e766992f2b4c486601576d5a342bd6620164f6aa42d6a3b6db69","/usr/include/c++/13/bits/stl_iterator_base_funcs.h":"43ef13ea7e6996965f052e2a83ada901e681b9be20186ddcc712ddf8535ca9af","/usr/include/c++/13/bits/stl_iterator_base_types.h":"c300f547e6be683c4eccfcbe2d15088d73241b7aa7450ebf93d87152fd40b7b3","/usr/include/c++/13/bits/stl_map.h":"553d4e864e7831b370106d9d39be735f658aefb1cabf44f508aa15647617ca6a","/usr/include/c++/13/bits/stl_multimap.h":"480e57f041692f75f0fb29606293ad32761d8bff78c0e43ee78d5370c9414668","/usr/include/c++/13/bits/stl_pair.h":"549ed4357bfb06d2c3df3ef66b6ffda6435fc82a58995e9fb73b1bfe2236df65","/usr/include/c++/13/bits/stl_raw_storage_iter.h":"28b75fbc13850befb76791d877de38fd02dffaf786a90103eef3e3bbcca21afb","/usr/include/c++/13/bits/stl_relops.h":"3459194e0d9a274da027371b88062f1692e836508d4d62ee4d2a6bb1e3b5b2d8","/usr/include/c++/13/bits/stl_tempbuf.h":"1cf7f17c807588b0a0c7e48471af7a79ecd72721ba43423febf718ba147c3192","/usr/include/c++/13/bits/stl_tree.h":"49834e17dde9e812299fb6bd54601ab48dd0cb3732687560ab6c97d18576ac91","/usr/include/c++/13/bits/stl_uninitialized.h":"521477c85630a35b51851bda766bec0363196a33c6fa56b56f02d42fa26d9987","/usr/include/c++/13/bits/stl_vector.h":"c4d4d95e5f60ea1b349e1a7568edef381621c38b430826e2d669ffeb2a2eb1b7","/usr/include/c++/13/bits/stream_iterator.h":"b90a6371936a6b210e302122d3ac2d5170fe577af5044a80900a8f5271c6a405","/usr/include/c++/13/bits/streambuf.tcc":"3408f6d65191ff54cefca762f2a4932d72a0e25d7aab556f2ddaabd4bd07ab17","/usr/include/c++/13/bits/streambuf_iterator.h":"1b20252887ebac43f9ce07b5a8b08a82c65d677518015623e1f40711044b4694","/usr/include/c++/13/bits/string_view.tcc":"6a086b2a0d5199557f41e69de29fdfea2d8ee69575710887bb7899224a61951e","/usr/include/c++/13/bits/stringfwd.h":"783bac9b37794475a9614cdacc684c1c17f9d65b581dd5f578c0edd6a0386d97","/usr/include/c++/13/bits/this_thread_sleep.h":"6e358b68aa94b59f0950c8207ce8f603607c66b059c1c9b66e7f99a35f344d22","/usr/include/c++/13/bits/uniform_int_dist.h":"990d90ec87bb46d3974a321ea6e0d17bf7381dfebbf5eda14633861cc7a95364","/usr/include/c++/13/bits/unique_lock.h":"61f8b63b527baf8358c13781a55dd4e527e0daa906e097452a8fbac456c7c2d0","/usr/include/c++/13/bits/unique_ptr.h":"b95283030184d40730743eb0d9e7febd1a716ee9124b7a7082fd42dd4f3de5f7","/usr/include/c++/13/bits/unordered_map.h":"54390344023f5ae7edd3c2d831cc7ccb06f2a8b454e4bd9f9f938541917eaeac","/usr/include/c++/13/bits/unordered_set.h":"546e15d55bdb2153ffc4c9d29e5b4eb560bb0a1c6118f76b8814c8ba0b47ef76","/usr/include/c++/13/bits/uses_allocator.h":"59d42763303fca4ab502d6a7ca9f4553f82ba9aa9e45649d36201b63f375792e","/usr/include/c++/13/bits/uses_allocator_args.h":"cee41d1544296bf26743281b9dddedb10a1881585d81bde4ea2de0178b7faf23","/usr/include/c++/13/bits/utility.h":"39a240d2c8a3c2c0af74b9732bb9e78e71995d8a9ba457756aba40d5d7c76302","/usr/include/c++/13/bits/vector.tcc":"0e85373cebbdf670db23f7b930f6c040f1ddbc7f5d7390d20ad07382a50a4061","/usr/include/c++/13/cctype":"0fcfe6d98ffd2e812c4c3e69d15395c6b43a2fa58b63165e5ebad10c184ec920","/usr/include/c++/13/cerrno":"0035e0a2b22311c103dab8de140d3ebb25c9be26f20d016b671e28374a4559f4","/usr/include/c++/13/charconv":"55a40f127d0e34452ac0026c217fa5c38f0b228b1f1ea4bcf1bd83c5b8977c50","/usr/include/c++/13/chrono":"1ed0312765f6adc710112f5401731e25135fa0c4e509091d605c8d654b401459","/usr/include/c++/13/climits":"b51f1f3df6bc47118bcebf7d5235a51decea2e3980bf6c3ccc0c5bbfb9262c6a","/usr/include/c++/13/clocale":"b8ff5147ef8bba5f80b8fd73b93f1ad873b29ce3b800f13ce0b2574800d7ce7e","/usr/include/c++/13/cmath":"0f34f6dc8e8171e8b30dbd4b7975575b1b14a86fc5a7a490f74e85f2b5f3a696","/usr/include/c++/13/codecvt":"a87c945ae43630ea6d3ec0f8cf471a8b2d0a9e8acca51936a649742e3ca78652","/usr/include/c++/13/compare":"8bfb48b5168f5607f7745596e0968ae18a4efd1df519b61ee90923e6e1ab5b6c","/usr/include/c++/13/concepts":"3919944036f427446c6f832e3b27717c7f78265a48711b8befb170b944789b1f","/usr/include/c++/13/condition_variable":"fae647944e574a13957bf887047198b9357a8dd51d880e160b533c217f976e96","/usr/include/c++/13/cstddef":"4c2d040665238342a02ce6e15549b1e3759c4f46a5c976989f1b98ed2516886c","/usr/include/c++/13/cstdint":"29bc7e260080af288db27a319732a7d6742cd98d6011c65de08e64169e35d93a","/usr/include/c++/13/cstdio":"7b26c5d04a103ca4493626d749125e002f0a54e4e769d287c3c008ef144f5e2a","/usr/include/c++/13/cstdlib":"3338473bc142183408b9f0b6fe3cdb2a611b6027d135adb25104ec33d7fe8350","/usr/include/c++/13/cstring":"37a389aa06074a628c0b862d6a373fa02587ffcff1b3cc47b3efe9ae7ebc313a","/usr/include/c++/13/ctime":"0329d6d71e8b3e3ebfe20256f116c20f57d28697955d81706e9f474692023ddb","/usr/include/c++/13/cwchar":"bbe0ba628cd1be90b5c00a1cd88aea5a532b98c1b76d13df6a7cb02d2db8ad40","/usr/include/c++/13/cwctype":"2fdf1b4f3413746b4c7b0f1ce32caee8081ae1edf0d63efff43782e8f98ab7ca","/usr/include/c++/13/debug/assertions.h":"4422e7248a5f0f69e119cd5e4075716e8adb3114fb2102bea1d845260e5a3f14","/usr/include/c++/13/debug/debug.h":"ec1c0515a071a56a025a845430b2dfe1e3163f3b19c2b6b5f3123bdbb0211af5","/usr/include/c++/13/deque":"ba2a47e82816001686b2510fc05adaf18fe349db4a14369edc0323dc0f803132","/usr/include/c++/13/exception":"bb7cef0c00ec61a398250399b30156ac21139b449082868d7abe2d4e411e94f8","/usr/include/c++/13/ext/aligned_buffer.h":"28a35f93d8d10c3869168160e94f0f5ff22e26856fcdb934ff85904e1d9b3fa1","/usr/include/c++/13/ext/alloc_traits.h":"d2c187a6cc377eb69d7770a57da75485e8083dc39646316aa8b44a04033bc100","/usr/include/c++/13/ext/atomicity.h":"3926da804db0a4d0606ded13a2f806948a75ae10169d2a20878a5c477ddf9be7","/usr/include/c++/13/ext/concurrence.h":"f867bb2fae364e35b67bed0b54e5e3c817b73d303b2a6b045556204cfb099a2c","/usr/include/c++/13/ext/numeric_traits.h":"7fb3e4ee921605bf4cc0664dbe685b8c070856a82a4b1a9f62e086fad1a7d696","/usr/include/c++/13/ext/string_conversions.h":"bc366bcaac0547eed1fa4e598ada405066ffc6188244cf08dcaa7d169de8e78e","/usr/include/c++/13/ext/type_traits.h":"84181bd6479cbc8f9eef38cbad051f2daebfaab62759ba6cdbdb10354cde68d0","/usr/include/c++/13/filesystem":"e0f51e10523237854bd7e84134e3b8c2304e2e192311b1f5cb85a09ac894549b","/usr/include/c++/13/format":"b6439480910c5ca0245b18cf10cb43cc31671f15de8bd8b565d9ef61b0b77800","/usr/include/c++/13/functional":"1ea7a51c37afd118ff6d87b2b8848f1c3eeabb68d0e1e993ef951732cff3dfb3","/usr/include/c++/13/future":"9dd34dd311806a1a5fcb4d453e7d7c88f71d093907483b2da5d0c8f493ac919b","/usr/include/c++/13/initializer_list":"7f3c23b9a1875142ea72631dfeb49dfef2edf6dc3850105e939394651010720a","/usr/include/c++/13/iomanip":"e87c18225842344bd9865608d69dfc05a5deb4f1873723babfe3ad3275b8c3cb","/usr/include/c++/13/ios":"273c53caebfbddc3ad57f244378c5bfaf075f9cab24990a5c42bab20fccfb16b","/usr/include/c++/13/iosfwd":"d20e611e54fd58c564f9dd7ea191bcc2ae4c4a59f7a298c36b447baba51cac76","/usr/include/c++/13/istream":"967046c35d3bc009134bb4477778f17c393b1141dc3f50af29d734b09865eed6","/usr/include/c++/13/iterator":"7356d5f20f1980a9fde42450d24cc5435fd7c8f581667ff400a3244b191bb3e1","/usr/include/c++/13/limits":"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df","/usr/include/c++/13/locale":"82b1f66bb7bb74c85087bda1fe898b4cbfbd7d597b0e29f4d4b4bbbf154f7ece","/usr/include/c++/13/map":"a4106bf3312db9f83943e2cd5b9a292e3f43355e2237485962a91d71e832390e","/usr/include/c++/13/memory":"93943eb058c562e866e779778b3f58c311d85314cd7af857f641ffb0c01e2948","/usr/include/c++/13/memory_resource":"9215feafea5e88c43086e80fb1b501e76bf0ade242ce1306e1eea4f6970f1790","/usr/include/c++/13/mutex":"6ab5e4ab4efa4ec3c14cf80c1fd14e2783f8cd1e419b24e676f47195be403a94","/usr/include/c++/13/new":"152cb4e978947f907e1c4138edfa8bb02d29395a0f2764803ca54ae071b7b458","/usr/include/c++/13/numbers":"23f704825f8e9bbfa93012fa1858d8aedd7318f1844b352e296978dea63b9531","/usr/include/c++/13/optional":"678ca1f71fcea01c8fb4291b3992c03886a10700f7e310a9890a6d0179981753","/usr/include/c++/13/ostream":"83092f0ece9d62e45d1757034603e151684c42b26faaff356e1ab196df702460","/usr/include/c++/13/pstl/execution_defs.h":"5f2e5cd4ec85851d89fc86d6ed5eb7ac6e21787c618dfb98b06a658acc386aa1","/usr/include/c++/13/pstl/glue_algorithm_defs.h":"05c261ea18b13fce6614145253c45b289c9060945e562ab12c6f22bd08b50d31","/usr/include/c++/13/pstl/glue_memory_defs.h":"31264720b1b859db15c2f829218ff9052cf61f2ca536ee59092d8ef05fe7e4f5","/usr/include/c++/13/pstl/pstl_config.h":"b39dc1b30164702dc8a2e5ad3a0ee4ef1f69cbc12891ed3d033d1b4fb6ce483f","/usr/include/c++/13/ratio":"ebac406fe80ce434797af3d40dcd09bfa17698316828998d4ce3e7628697c101","/usr/include/c++/13/semaphore":"d427c1f9cdbf94ebce4cc93f160de4cd472f5b0241eb1a26c26b0abc5d8730ea","/usr/include/c++/13/shared_mutex":"851ec857c76270fc3bcc70ef42233413187835175047728f40f7ae7cd08159e6","/usr/include/c++/13/span":"dacc6b688aabae6b41ed64014d108950b8912a9027045621679c95b24bb0b7b8","/usr/include/c++/13/sstream":"496f88a9879644b68eb846225162ce40a8a4436ac25a06bc2cab626bb2c8f509","/usr/include/c++/13/stdexcept":"cb5eef895abb12dea1c4e9bea24cbad86a5ec92a1f952e21f0c30da9e7a88b74","/usr/include/c++/13/stop_token":"22eff2280e653cf213ef5b7e8222c76ad2345e8c103aa8771240e4881e2483ac","/usr/include/c++/13/streambuf":"1274e0d5eb1a1c08ec8d10106841305949c7262fffca99e8e676b7acdd59b998","/usr/include/c++/13/string":"1dabfff262a0c2b5cc1718647bb5e497dac537e040b973f20613f8dec69812b6","/usr/include/c++/13/string_view":"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247","/usr/include/c++/13/system_error":"3ee78cba9465aa3799909fff9f9924d8c65f4ced8f714500dc2d40b01d0d4197","/usr/include/c++/13/tr1/bessel_function.tcc":"e535afda2f70d4941adc3c82e906c7c7b3b3bef3eb9d8ab34b1868acf8e6de2f","/usr/include/c++/13/tr1/beta_function.tcc":"4a48423f9db81c7f238bb0d2bbfd9320ce80ec219e44050733d3b2f57d1fa117","/usr/include/c++/13/tr1/ell_integral.tcc":"181b4b298ef7477bf2512b644f22a2e3a38ccc8b351fdee47f950deaf673122f","/usr/include/c++/13/tr1/exp_integral.tcc":"c96a14becbd472f32ce08a37f56e3f4e24d63bc883997d0df7bdaf3482948a68","/usr/include/c++/13/tr1/gamma.tcc":"d3442fe05b9d4fb7867f1c3203b876ea2f6fbaf0c63071a3b5d61b4fde266c32","/usr/include/c++/13/tr1/hypergeometric.tcc":"e57b2091dbc5c28e3e9d210f1a460c276a5b1a3d5906661649efefdffe455679","/usr/include/c++/13/tr1/legendre_function.tcc":"c4546a415c12485e60aa86a85a8f3ec363439314f4e1b9b341395169636925f9","/usr/include/c++/13/tr1/modified_bessel_func.tcc":"975f674faa0a228eccc97954fb78086875aadb5a8c956c0fab22e6dd171d5cb5","/usr/include/c++/13/tr1/poly_hermite.tcc":"08c29d74d781f95da49edcfbf0c94c397ba243600e5dfd0f5ecf92dd8ba12421","/usr/include/c++/13/tr1/poly_laguerre.tcc":"b62e95222583ae301a92fe3945477c0e1a74c641b8325a180c7618d87c87d9ee","/usr/include/c++/13/tr1/riemann_zeta.tcc":"34edff14ea95fa1724e229eda5c21421274377f2e7bacb38559ba4d43708f5c5","/usr/include/c++/13/tr1/special_function_util.h":"5214556e496da68d6e1e41b1f15fe6927689e0a5ae29eb161406a579aee55140","/usr/include/c++/13/tuple":"0c113c42c60ae4ea9f3936b7735a52a596a81f9546e158a3575ae8090f5a1856","/usr/include/c++/13/type_traits":"f443f62df7a4c8d33342730cec658e80d84dea86165519e36276094871ef9b5a","/usr/include/c++/13/typeinfo":"1d704593dbac18015231b88f8224fa98a35d2fa3da590fbf9f53bc522eaa5b82","/usr/include/c++/13/unordered_map":"37b488b030b24c48dd1a444ff211d788275004b8a5abe110fe24082c653e031a","/usr/include/c++/13/unordered_set":"4df9bd0d6c266385962036b3ab1093da815d43f6a5130704d8d9d9b132a83338","/usr/include/c++/13/utility":"b2a30facf387563d902da5fe6a54838055b7d2123185091be2e8446371f0d032","/usr/include/c++/13/variant":"54a86d7aa1b0942ea4ab2c782ffe180dfa958738726e17583b1f1ebe74b13117","/usr/include/c++/13/vector":"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56","/usr/include/ctype.h":"12ffdd86c923b56f82de6e184c76c64caeba7b75c3916ec61cff1fa36a3d8d32","/usr/include/endian.h":"f6f74f790f21a27aa4ec1007c3f3235babcadeba07cc8a379478b0dfd2e128f8","/usr/include/errno.h":"4e540151a30b70bb8490f8d7e530972d7e448e7e76a2732c9cc26cb25d56c761","/usr/include/fcntl.h":"0a8ec5ef69559544b9da26b7d5ebee07f4ee43baa3cc9e9f35f8a33d4f157676","/usr/include/features-time64.h":"345acb98767d04277e413c4951fbb199b0500be23d43cddf17c6cd9fb319a8da","/usr/include/features.h":"940d486d050fc87420d8ffc008e17f31ffb04467534ad1b039ed25abc52382f9","/usr/include/libintl.h":"472baf23190900441258b512bc0f65a5b7d81975fa27c7653de4d5865a314c91","/usr/include/limits.h":"1d445b989a1c583a9c55264776bb5c425fa03658de004275fbfdc720383bb085","/usr/include/linux/close_range.h":"54f02dee64fba028529c5265273d23a96629f3217d6abc31574ef7cce5a63f70","/usr/include/linux/errno.h":"a47fb2f49bce0546a1e88805cec954338abb1b2ac87de042166e8e3a74b23261","/usr/include/linux/falloc.h":"8a8d8ddea75349dea5aa214a0beaa8acdf45e0004e3670d758bd37c5fc06f8eb","/usr/include/linux/limits.h":"567dbb4893d20bb986996f0a8b8f774b02ca6cb7df8e4b642895eade7e7ffcd9","/usr/include/locale.h":"7c9943e0bbc70204fd4e09d254fda54b769270f6e17b3ac3829af5f87140e4c8","/usr/include/math.h":"9d4c8fb59d888255c41cbd29fe98bce22721c9610f252f621f0b1ce1afebe59e","/usr/include/pthread.h":"26eb5331384b27347c5d60d466c82e4fbbf91d920383ecddc479b29fd98dc22b","/usr/include/sched.h":"7a22b2f60b4140563dc6613a398a4030f53a30042c3cc9390aaf2e0aedd2f861","/usr/include/semaphore.h":"e2ebf541d24b932317d8add40fe92f3c572b4f0f7e9ee1b5c81217619e4fa8ca","/usr/include/stdc-predef.h":"8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15","/usr/include/stdint.h":"c26c51b07feadd45ca25e9c95e393b6783d580ab318a567c119828191a80bbed","/usr/include/stdio.h":"b4f6709d12c8493e2a42f740845abe2994deb27fc78fb85fcaa6e27228a87d62","/usr/include/stdlib.h":"21500d5cb6062df47d6507baef6111cc951ceece4e2df26289a420fcf05ebec4","/usr/include/string.h":"c64819b091b17d7fcf14a10da129793f2499879eacb1b361610cbec5162fc24b","/usr/include/strings.h":"70b41dc65c2239cb814b5f5caa8b068b3854daedf8d6e1c0a05299cf57247536","/usr/include/syscall.h":"b7bd8aa55ec85e943bb746706a569f5a455594c4e493bbbe8cf32149545de9e4","/usr/include/time.h":"dba6d309d4b1ca0006342a7a1e08cfc6cb0a210610ff5ad1577d232ddaa10431","/usr/include/unistd.h":"b7c94e0f780fccf2fffd9b2888e698f5519a75be6113e97141b1c5a082433381","/usr/include/wchar.h":"8b3fc0b3857d76bfc8423bb97723d5af6919b31fff9b17d8c8fc120f63143865","/usr/include/wctype.h":"9ae8c4c9ea7aa89862b4c60edd069ccb04aa81023dfee97ea1dd3150cf10f250","/usr/include/x86_64-linux-gnu/asm/errno.h":"4ee384515a4325315992e61dd957f0fa91f3858fe7c079de59f56edded51de86","/usr/include/x86_64-linux-gnu/asm/unistd.h":"a83776c3b064c9d1f04ea0a8228e20eef166508c6c13cd75afbabd3237acc445","/usr/include/x86_64-linux-gnu/asm/unistd_64.h":"e34e39ab6237ba98b63d03e677f80c780c7416b9374b747f46c474d1920809fe","/usr/include/x86_64-linux-gnu/bits/atomic_wide_counter.h":"ed3a79c28629d75907ef498b30f8db2b6a433d7a49be3a752bad01007599b976","/usr/include/x86_64-linux-gnu/bits/byteswap.h":"3c1abaa571e19f9b3148b46d0fe2a764a3254d9163a398d71006d6b839e5ab84","/usr/include/x86_64-linux-gnu/bits/confname.h":"873794f4472ddcc7b95e69ac923897decc10bb731223c4fadb7bab0d86cf8804","/usr/include/x86_64-linux-gnu/bits/cpu-set.h":"99270c57646f3410998ca958496e64c40648be3f429134d00ed8a2f3e7bbeadb","/usr/include/x86_64-linux-gnu/bits/endian.h":"0add7af26d2f4529d28506f0af6506ef687e507e4eddc946171d3e6805e9b9fe","/usr/include/x86_64-linux-gnu/bits/endianness.h":"659a7060004eda113671a38852c4d1e9cb97a35932bcd1d8540f98c09c180747","/usr/include/x86_64-linux-gnu/bits/environments.h":"a11ec37187827c2f57d8227f8455d1ce29ee7ce22604db0a5e20f29fb3905b97","/usr/include/x86_64-linux-gnu/bits/errno.h":"5484af7e4dec9029686f27eb08f5f33208a3e03e66574aee9ab9d377599783db","/usr/include/x86_64-linux-gnu/bits/fcntl-linux.h":"8d50bc7737bcc76f42b1f406244acb287bcf0463d180b6b0566d27d1f23b3e98","/usr/include/x86_64-linux-gnu/bits/fcntl.h":"dd4dfce9d1624326b478f1ad3405b15f637f1419d8b04c88fe83556753285a73","/usr/include/x86_64-linux-gnu/bits/fcntl2.h":"d58813b1dd96737b565353ea71b0bab60813c4a70129770392fc016302646a80","/usr/include/x86_64-linux-gnu/bits/floatn-common.h":"b31050f2b142f1b5bedfa97158b1baa06575dd0d12dde4531b3815b57069e3da","/usr/include/x86_64-linux-gnu/bits/floatn.h":"273e3eac154e0fd777b8e7c6edd9cd64af69a0d215370da12243d5b22378c2dc","/usr/include/x86_64-linux-gnu/bits/flt-eval-method.h":"61b9223ce4641088a5c7e5c00c99c5337f27184e0399dc6eaeb6f964f575fc01","/usr/include/x86_64-linux-gnu/bits/fp-fast.h":"fdfbdd785f66fbfb1c09cff9be1268eba9e380333741f6fa2818f3c3cb87fa29","/usr/include/x86_64-linux-gnu/bits/fp-logb.h":"712626c5021725ef9619d3fa39f67069f2f49029b19454b69d68444b3bb74794","/usr/include/x86_64-linux-gnu/bits/getopt_core.h":"16640bdef5ecba29e7a79f21878a24dea4455e996a0bfd0c211b0adea60a6c92","/usr/include/x86_64-linux-gnu/bits/getopt_posix.h":"a2ad1205e94a340a1ae72e939b2f3d4d1ff5de75d9bebe5cf17e546ed6d91256","/usr/include/x86_64-linux-gnu/bits/iscanonical.h":"03e912c18a01d00126a6d011dfd72042eeb3736ea8af5b79c0ff7742261b0da3","/usr/include/x86_64-linux-gnu/bits/libc-header-start.h":"e86638082f9ce98c82e3022018fa5be175473445c824fe17bd32bf9668582368","/usr/include/x86_64-linux-gnu/bits/libm-simd-decl-stubs.h":"b00b3abd4ea49834f00c91f6f81b645a0b306a13f20ca0f8f4f2c7cc54809c61","/usr/include/x86_64-linux-gnu/bits/local_lim.h":"9dbebbc341950944353717d158b08c28e1be355e59301854a92e46cfb097367f","/usr/include/x86_64-linux-gnu/bits/locale.h":"753e715e1df1b965f2137a89959779011b943153f1a6d4a88501f1b30d317e93","/usr/include/x86_64-linux-gnu/bits/long-double.h":"40367287cd437d78a05313f6ec52cb0f0a711e1b6711fdcc3699bf2bf28e810f","/usr/include/x86_64-linux-gnu/bits/math-vector.h":"2e61d60a40caeb9aae5842dfec8d674239b81c0477d2212a5afe801e4be7bf24","/usr/include/x86_64-linux-gnu/bits/mathcalls-helper-functions.h":"929a6ea9df8f8201c7a4bad2e1860fe7d839c84e4d72b91d49c29eb7af840f4f","/usr/include/x86_64-linux-gnu/bits/mathcalls-narrow.h":"f82bd580c084609fa3dbc8d87a4127661fd49a582f57c95225110a6051270fa1","/usr/include/x86_64-linux-gnu/bits/mathcalls.h":"9c334a3ae196c1d619c46433e45e0a1266784f9cf7cd23461f1910c0f2d742dc","/usr/include/x86_64-linux-gnu/bits/posix1_lim.h":"575a32660c776ce2247e533615bee1ff0de20287b943d8368a382fdfb377b7c3","/usr/include/x86_64-linux-gnu/bits/posix2_lim.h":"3dfd0c5a46dde7b70e5b1bbe9eb8cb890a76b2cb6d1996e264dea40ccaf6bad8","/usr/include/x86_64-linux-gnu/bits/posix_opt.h":"3cbbbf49bd3a49fe120b420eec6183803b17d7cb04f840c929455063f6ab7499","/usr/include/x86_64-linux-gnu/bits/pthread_stack_min-dynamic.h":"e919a98133620696ca672d6d7f62ba24ef819ab85673e953ac7487b1f38faccc","/usr/include/x86_64-linux-gnu/bits/pthreadtypes-arch.h":"adf5a36ccf71cf7252c97627b133285f53d3d66b499838bb717845dcd8d93571","/usr/include/x86_64-linux-gnu/bits/pthreadtypes.h":"c47d28c26504ebda1e15d82b9ae74d288c9d68e757c7f37456dc39b131131035","/usr/include/x86_64-linux-gnu/bits/sched.h":"043d2683a24e16399bcfca1423ef0090151172dfe761af4464f0a9c8d6844a07","/usr/include/x86_64-linux-gnu/bits/select-decl.h":"7abad9cff45a26b298eab3b740977ece93eb6e0f5b4dc2aa22d2b6cd1a8ee066","/usr/include/x86_64-linux-gnu/bits/select.h":"e046dd5c0b229550a439556bd2ca018b9652325ba7e8d6ac5c3ca9b014448e1e","/usr/include/x86_64-linux-gnu/bits/select2.h":"b8b26d025598e1477d7a4ed292df32a799c49f3fd6152dbd79f2f462a6d24a57","/usr/include/x86_64-linux-gnu/bits/semaphore.h":"e95172023e9584664228b5324b448d5793881c60e14a6588581f8207916233c9","/usr/include/x86_64-linux-gnu/bits/setjmp.h":"5fde1724c630063303aa2aae694e758c012616f94910907e909a99d0e15a58d5","/usr/include/x86_64-linux-gnu/bits/stat.h":"94cb3b45d5826d7d5ce6d81e9eb8b053dedd43dd9cde5b074e47c3a28d47bd8d","/usr/include/x86_64-linux-gnu/bits/stdint-intn.h":"94286e42e4970304da5cbef69de6695c84132ff8fbd4b6d72d29aeb7406dc5ff","/usr/include/x86_64-linux-gnu/bits/stdint-least.h":"5bf66871bfc18ae6d22c91d03e392c1a4cc5969ca74c5fa31b7510703a496844","/usr/include/x86_64-linux-gnu/bits/stdint-uintn.h":"aeee224a19434556ef4a9a4afad553736789274656ca12463122300b557ce78c","/usr/include/x86_64-linux-gnu/bits/stdio.h":"bb9b0feccc1b326b8aee69fd00059b715947fee86b8638e27d07710f2c2895df","/usr/include/x86_64-linux-gnu/bits/stdio2-decl.h":"c3acb8208277348f1e7df5b44ca92a253947041a6c79e5a04db9d5ffa96327db","/usr/include/x86_64-linux-gnu/bits/stdio2.h":"e553964cc1a45a330dc65224bae4e81299a6c4662985926f80151b4ea902cbf6","/usr/include/x86_64-linux-gnu/bits/stdio_lim.h":"509fc0d1fba9f06fe85d61b6b9c0b2208c8fe8e63af55fcfdd7e4ad5eabe6927","/usr/include/x86_64-linux-gnu/bits/stdlib-bsearch.h":"4c5e9e9b5f53c543ef6c8c933232e8a9aae0c2a93ef57d178c4edce76fd53531","/usr/include/x86_64-linux-gnu/bits/stdlib-float.h":"ba3d25100d93a324122c4c8121759c689607656aedf0efa148f0bfe8826c9794","/usr/include/x86_64-linux-gnu/bits/stdlib.h":"1b70f2c7745d3ed2f4dff21b6d8afb8f9618441ca5c57ec3420d6173de500f8a","/usr/include/x86_64-linux-gnu/bits/string_fortified.h":"0cfa3c530938891615ab64ab5dfb72ebd8d02077d29d4410774b8a8ceff628fb","/usr/include/x86_64-linux-gnu/bits/strings_fortified.h":"26836e33fbedd8672b087a148df3035b5d52a6a9fd05d486ab6f3a457700fc3e","/usr/include/x86_64-linux-gnu/bits/struct_mutex.h":"ec8b2058d4ac8e98ebaf6bdcb078000dd4df92b584e2ce6ae79546fb4219cde2","/usr/include/x86_64-linux-gnu/bits/struct_rwlock.h":"4b55d768919e8183816e4cdf910f62c7ac5313e70e370b287157e503bd2c26d1","/usr/include/x86_64-linux-gnu/bits/struct_stat.h":"00b3b33c165454470de0f21b324867ec6e9b43e34f5d503121adf021cad8202e","/usr/include/x86_64-linux-gnu/bits/syscall.h":"0294b3635ca2b42446d90f7daa2077607ce38f0a626ea0156f8ddedb00934cb4","/usr/include/x86_64-linux-gnu/bits/thread-shared-types.h":"21f6f60e8a28e6e0166f0b3685d939774b553a27d1f221559f2d8176b8fb2358","/usr/include/x86_64-linux-gnu/bits/time.h":"458eb529d0a451d27dfa294b6da982be2f1300f46884da2fa9bee5ad8efc7063","/usr/include/x86_64-linux-gnu/bits/time64.h":"2be9170ce3621ea6062f10edef68bbc2db09bb454ec4397534263dd37b8f1f6a","/usr/include/x86_64-linux-gnu/bits/timesize.h":"8b686ad5fec2c4d6f759a6594d7c216337774d059623677547b7e182cc5269ae","/usr/include/x86_64-linux-gnu/bits/timex.h":"1a214847fbda711b4a14f211961593fcb2f5879b16f2f7115b2069dcca83acd3","/usr/include/x86_64-linux-gnu/bits/types.h":"371847ed3adab1c19db392034f6a22407d321b1dc5f2440563f4b0b8b6c5386b","/usr/include/x86_64-linux-gnu/bits/types/FILE.h":"37515f78be386f2edad4746f2947c928f480728c56d9a94e25302ebbdaef3c96","/usr/include/x86_64-linux-gnu/bits/types/__FILE.h":"26c909942e8a6bc82725e9c402f393aed9e32d94190257ddf71e1b5f819b4e5e","/usr/include/x86_64-linux-gnu/bits/types/__fpos64_t.h":"8afae3abf006beb39fd9d4d4bae38745cdf08a91e6217ddf25833c8d4b04751b","/usr/include/x86_64-linux-gnu/bits/types/__fpos_t.h":"603e58ab31ed75b7e0ab09a2ca94e99955f7fbc63310466321ce27c906227eb4","/usr/include/x86_64-linux-gnu/bits/types/__locale_t.h":"0edc68d4ae8fd45f8127c6a8fe6936b6312f2835951a3157e51ad8b5dbcb46ad","/usr/include/x86_64-linux-gnu/bits/types/__mbstate_t.h":"c561df72d5b987ccbd022059fdb1bcb6899c3e94b403997a0576ef3e1afb0f94","/usr/include/x86_64-linux-gnu/bits/types/__sigset_t.h":"05291a7d38bb1d0da1ed01c09fe85fa2b1f4d5bc708e06bb930efec672db08d5","/usr/include/x86_64-linux-gnu/bits/types/clock_t.h":"81e60e8a8d99b28bc723c14b156d7f7fc8ff663d98a857a3f5aea90431f577e3","/usr/include/x86_64-linux-gnu/bits/types/clockid_t.h":"dcd64d184855b245e5c7acf21910a0aaca590f1faf094e400da5d30551d11eb0","/usr/include/x86_64-linux-gnu/bits/types/cookie_io_functions_t.h":"aa4c25db20daf845f5d3e57d8aeba4011419c4ed1881992b73229a3f66a5c5c4","/usr/include/x86_64-linux-gnu/bits/types/error_t.h":"f8fcd12a0bf9a17df83fd497c7d8e60e85e1594103642de1d6d7dbb5478ac9a0","/usr/include/x86_64-linux-gnu/bits/types/locale_t.h":"1f98dd4e58defd8d3a8b5f7e20d59f6cf1b728bbfb4102578234b822db8e6853","/usr/include/x86_64-linux-gnu/bits/types/mbstate_t.h":"c0608830973c4e1a71219e477b470b7ed77b211dc870410776ec13a1b7bb759a","/usr/include/x86_64-linux-gnu/bits/types/sigset_t.h":"3db5ded9d98a694e8c7196a06690b2e816ec6bb82689940d281f6504533f37e1","/usr/include/x86_64-linux-gnu/bits/types/struct_FILE.h":"79ad5bbe87e2be78d83990f8e28e0b20163e7ee03b733dc7cbea4eed94b8314f","/usr/include/x86_64-linux-gnu/bits/types/struct___jmp_buf_tag.h":"e54be99f52cb6e0b8ffacb2a91db83b8129863381f45c952582faf30a7fce6c5","/usr/include/x86_64-linux-gnu/bits/types/struct_iovec.h":"a78a5793a7cfa80ddd258a6cee637385e67b2b230500a24c1ded4060d604fe37","/usr/include/x86_64-linux-gnu/bits/types/struct_itimerspec.h":"d6299fbc46fc57e7d14635cd5cf69125710ed021ab7305586c84644a03a39f8e","/usr/include/x86_64-linux-gnu/bits/types/struct_sched_param.h":"737a8707aef29fbf80889e4a4411aff93d66dfe46b89b5d25fbc79c1f383fbdc","/usr/include/x86_64-linux-gnu/bits/types/struct_timespec.h":"8e7e964087b9c7638be2b5fb0fa01ceab43e4af8393b805b54ac2bd8642a1b98","/usr/include/x86_64-linux-gnu/bits/types/struct_timeval.h":"d2fbcbcb4cc072a11380c826e3c8d58ca08df21e8a2436a3fd9a64ad8b4acd0c","/usr/include/x86_64-linux-gnu/bits/types/struct_tm.h":"e7bdda3f42eb0633850ed150fef0a0cf6193cbba8fa740e7505925424a595566","/usr/include/x86_64-linux-gnu/bits/types/time_t.h":"721a557cff3ed308c69719a44ba8f7cd9536f6c602fb8f1b1eea8ed6749ee37d","/usr/include/x86_64-linux-gnu/bits/types/timer_t.h":"d96a2452da0d933941273d11d1048ea525f033306892835b0a7a0999b13853aa","/usr/include/x86_64-linux-gnu/bits/types/wint_t.h":"7321a39e4baa04e5d730bfe4e52d00ce82f2ae62dbd8292a4a6a3073b6ae3593","/usr/include/x86_64-linux-gnu/bits/typesizes.h":"047ee5ab17a95364c4b0f14c3eb0750e84e457c408f9a65a6c225ece585e0c14","/usr/include/x86_64-linux-gnu/bits/uintn-identity.h":"f67180898ee0ea2b0d521d38d06eb80f9a28b931399ad37ffcec2c9bcbd24f37","/usr/include/x86_64-linux-gnu/bits/uio_lim.h":"2f157ab18180169d3ab9af0710daaf17386eb248c7eb48a944348e66c45d40bf","/usr/include/x86_64-linux-gnu/bits/unistd-decl.h":"012f7472dc39ca52b30cc9f6ad6e6c0f06f5591c07880061b32cc86cee622f5b","/usr/include/x86_64-linux-gnu/bits/unistd.h":"dd205e3ecb4183cf169ea1ee85233e968c50e3fc332f25bc71d5876dc822fde7","/usr/include/x86_64-linux-gnu/bits/unistd_ext.h":"cbc2c3c1c89817f865595773d14f6554f88ce8a6a6cae99f2791c0d00a2ca60a","/usr/include/x86_64-linux-gnu/bits/waitflags.h":"c1f4b1268f7ed37c33b42020ae59934d7c8073f9fef0740312cc80cdf40b08b8","/usr/include/x86_64-linux-gnu/bits/waitstatus.h":"16aa0bd73a56cbb6cbc18095bd7a665bf9795196d056b0ec307b049f3871186c","/usr/include/x86_64-linux-gnu/bits/wchar.h":"893fa450527ce645f17922788097d5fe331e2a53012bab4e724d8a1f63e21aa2","/usr/include/x86_64-linux-gnu/bits/wchar2-decl.h":"6ad27ddc21bb1cc01eaf7ffcc7375feaef119977831375436ff3183a297174cf","/usr/include/x86_64-linux-gnu/bits/wchar2.h":"8a5fdd43cb94342ed56632dce01be24f5037197f0d0f6d8641b3f7d3b6784b6e","/usr/include/x86_64-linux-gnu/bits/wctype-wchar.h":"a52c65766f5bab399a0bc7bdab67722480a8bec7929a6c56c4db340b57957b21","/usr/include/x86_64-linux-gnu/bits/wordsize.h":"716d8459074e2a082d65a28192b32eddbfd7587348372395b1c283a723ae4c18","/usr/include/x86_64-linux-gnu/bits/xopen_lim.h":"720cc9c5c2f81802882996bd20be16d6ddf0a19c95021fd6f82f190f44065cd0","/usr/include/x86_64-linux-gnu/c++/13/bits/atomic_word.h":"5602902f40b8a29b27197bc932ee28a401e0d608d8f67846ed3cad93b8bfbd23","/usr/include/x86_64-linux-gnu/c++/13/bits/c++allocator.h":"61e860f9303025fcfeaca7aa50280c86a3ca43ba6dfb2b6f6723796fe2bd6bb8","/usr/include/x86_64-linux-gnu/c++/13/bits/c++config.h":"335e3585a6d6626cc9c9264c8c19716eb827cbcbc777516b0ce5ba1840a59f1c","/usr/include/x86_64-linux-gnu/c++/13/bits/c++locale.h":"acc1accf9961ca3c5068906a6ae7ba968c670b645f40f89b7c91d80ff2619f6b","/usr/include/x86_64-linux-gnu/c++/13/bits/cpu_defines.h":"2884694f736fb96f68ac674fe26c8a64f05897f8793b5e923277ab963aad6011","/usr/include/x86_64-linux-gnu/c++/13/bits/ctype_base.h":"78245568a716888ee54caf318a658287615a761181af3d751ef51a0edfc515be","/usr/include/x86_64-linux-gnu/c++/13/bits/ctype_inline.h":"200de62c590dc53774d403e3387813b5b973772e94515d838c9a211ea15b0c88","/usr/include/x86_64-linux-gnu/c++/13/bits/error_constants.h":"07834e80a2df28b7b75298c0080a481a0a333754924847dd07d361fdbacb7eee","/usr/include/x86_64-linux-gnu/c++/13/bits/gthr-default.h":"0d0a79d0511f008ca7a2919aaf209b70376d0ac7271960d6cb7d045b8e15257e","/usr/include/x86_64-linux-gnu/c++/13/bits/gthr.h":"11957a5dbf1f71b7349be3a79d8021c6fd7e0c464a28ed8eb7713cc47f41cb1a","/usr/include/x86_64-linux-gnu/c++/13/bits/messages_members.h":"d215c35bacc2ebb24af39ffc9949d292e4631795deb8b37d01ead597938019ca","/usr/include/x86_64-linux-gnu/c++/13/bits/os_defines.h":"5f1ff1dc1f84d0f263f8e68708814bf3bfa504a610ef56e288ab8ddcd9a425e7","/usr/include/x86_64-linux-gnu/c++/13/bits/time_members.h":"a36a9244a13405791988dcfa60898aec233c349e7e122f01c4d7bc1c9cf0efae","/usr/include/x86_64-linux-gnu/gnu/stubs-64.h":"0b6ab3e2ed3ba79b30fe6ba81a68fc41f57965b8d56662763633431b703c9289","/usr/include/x86_64-linux-gnu/gnu/stubs.h":"ef444295a0a9e8f5c40918399a00cc91ba0bd79774110cdf6e652baa6cfadb2e","/usr/include/x86_64-linux-gnu/sys/cdefs.h":"173afb522c6877dda3be1c93742c2061cd6e748ce395d2b3ae833fb49bfbfc4f","/usr/include/x86_64-linux-gnu/sys/select.h":"0cb0fc7af2948c2b02d01268796af8a5992985ee593866e70fd1c08e9c844ebc","/usr/include/x86_64-linux-gnu/sys/single_threaded.h":"8734473bd5a6f39abd074bc2db10501f9cb1b8b31ce8ede1e4f59536eae831aa","/usr/include/x86_64-linux-gnu/sys/syscall.h":"62dc068fa3bdf214937e26c9e77f92de798f69803b826ca7eaef5d0f3fe742aa","/usr/include/x86_64-linux-gnu/sys/time.h":"a7468e1dd82ea8a895893496a7679fc9e5da726745333b01943401884d84162b","/usr/include/x86_64-linux-gnu/sys/types.h":"049fc3ed84e810730a0b56e2084f9c190f7fbb582de6b55d7aa416dc41b17cd3","/usr/lib/gcc/x86_64-linux-gnu/13/include/limits.h":"1c6beac959e966424f81278b354d035bf354c735bb6cffa35ef2c42f6c899ff8","/usr/lib/gcc/x86_64-linux-gnu/13/include/stdarg.h":"5a443943e67d7bab17203591b4ccb508757587d9b955ee883a053d755ed09321","/usr/lib/gcc/x86_64-linux-gnu/13/include/stddef.h":"9efc696d6c7eb8bb1831b149c6a92f88a775809cd63e4007312b617915f81188","/usr/lib/gcc/x86_64-linux-gnu/13/include/stdint.h":"86a7914ab7d6a18465a6fb9a7b54f945cad604fdbf3ca0d10e4e0254e0037911","/usr/lib/gcc/x86_64-linux-gnu/13/include/syslimits.h":"22dd0ab81baadd5a8d455b445855f341d419c7b0267beca235de00b7ec78e529"}
    need(len(actual_model)==370 and sha(canon(actual_model))==EXEC_SYSTEM_SHA,'exact actual donor system map model')
    a['objects'][EXEC_FILE]['dependencies']=d(EXEC_OFF_REPO,actual_model,'2')
    b=deepcopy(a)
    b['objects'][EXEC_FILE]['dependencies']['repo'][ROOT_HEADER]='a'*40
    b['objects'][EXEC_FILE]['dependencies']['sha256']='3'*64
    for p,repo in ((ROOT_FILE,ROOT_ON_REPO),(WINDOW_FILE,WINDOW_ON_REPO)):
        b['objects'][p]['dependencies']=d(repo,{**IMPLICIT_SYSTEM,**(ROOT_REQUIRED_SYSTEM if p==ROOT_FILE else WINDOW_REQUIRED_SYSTEM),'/usr/include/mock2':'c'*64},'4')
    need(role_dependencies(a,b),'exact positive dependency role model')
    defects=[('new_off_extra',p) for p in (ROOT_FILE,WINDOW_FILE)]+[(k,p) for p in (ROOT_FILE,WINDOW_FILE) for k in ('new_on_missing','new_on_extra','new_owner','new_implicit','new_raw_equal','new_off_system','new_direct_missing','new_direct_wrong')]
    defects +=[(k,EXEC_FILE) for k in ('exec_off_missing','exec_on_missing','exec_extra','exec_system','exec_both_system_wrong','exec_both_system_missing','exec_raw_equal')]+[('other','src/query/algebra.cpp'),('helper',EXEC_FILE)]
    for kind,p in defects:
        x,y=deepcopy(a),deepcopy(b);r=x['objects'][p]['dependencies'];t=y['objects'][p]['dependencies']
        if kind=='new_off_extra':r['repo'][OBSERVER]='a'*40
        elif kind=='new_on_missing':t['repo'].pop(OBSERVER)
        elif kind=='new_on_extra':t['repo']['src/query/alien.hpp']='a'*40
        elif kind=='new_owner':t['repo'][p]='b'*40
        elif kind=='new_implicit':t['system']['/usr/include/stdc-predef.h']='f'*64
        elif kind=='new_raw_equal':t['sha256']=r['sha256']
        elif kind=='new_off_system':r['system']['/usr/include/mock3']='d'*64
        elif kind=='new_direct_missing':t['system'].pop('/usr/include/c++/13/algorithm')
        elif kind=='new_direct_wrong':t['system']['/usr/include/c++/13/algorithm']='f'*64
        elif kind=='exec_off_missing':r['repo'].pop(OBSERVER)
        elif kind=='exec_on_missing':t['repo'].pop(ROOT_HEADER)
        elif kind=='exec_extra':t['repo']['src/query/alien.hpp']='a'*40
        elif kind=='exec_system':t['system']['/usr/include/c++/13/algorithm']='c'*64
        elif kind=='exec_both_system_wrong':r['system']['/usr/include/c++/13/algorithm']=t['system']['/usr/include/c++/13/algorithm']='c'*64
        elif kind=='exec_both_system_missing':r['system'].pop('/usr/include/c++/13/algorithm');t['system'].pop('/usr/include/c++/13/algorithm')
        elif kind=='exec_raw_equal':t['sha256']=r['sha256']
        elif kind=='other':t['sha256']='f'*64
        else:y['entry']['dependencies']['sha256']='f'*64
        try:role_dependencies(x,y)
        except ValueError:continue
        raise AssertionError('accepted malformed dependency '+kind)
    print('exact narrow dependency role model 1 positive/27 rejects; no compiler/native')
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==23,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact clean and hooked source')
    need(a['clean_source']['leaves']==1505 and a['clean_source']['dirs']==54,'exact source inventory')
    same,changed=role_delta(a,b)
    role_dependencies(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper role and equal dependency names')
    for name,rec in records.items():
        need(len(rec['recipes'])==27,'fixed 23 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==24 and all(exact_compile_defines(x,rec['mode']) for x in lines),'uniform all24 exact role/hook macros')
        for f,pin in [('libtriplebit_core.a',rec['archive']),('focus',rec['binary']),('focus.o',{k:rec['entry'][k] for k in ('bytes','sha256')})]:
            exact(root/name/f,pin,m.MEMBER)
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'both_verified_before_either_native':True}
def collect(path,final=False,checksums=False):
    need(stat.S_ISDIR(path.lstat().st_mode),'exact output directory')
    files={};small=large=0
    def take(q,cap,big=False,empty=False):
        nonlocal small,large
        value=raw(q,cap,empty);files[q.relative_to(path).as_posix()]=value
        if big:large+=len(value)
        else:small+=len(value)
    want={'source.json','identity.json','compiler'}
    if final:want|={'off','on','summary.json','cleanup.json'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in path.iterdir()}==want,'exact evidence root inventory')
    for p in sorted(path.iterdir()):
        if p.name=='compiler':
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}=={'off','on'},'exact compiler dirs')
            for role in p.iterdir():
                need(stat.S_ISDIR(role.lstat().st_mode) and {q.name for q in role.iterdir()}==CORE_RECEIPTS,'exact compiler evidence closure')
                for q in role.iterdir():take(q,2_000_000 if q.name.endswith(('.log','.txt','.d','.json')) else 16*1024*1024,True)
        elif p.name in ('off','on'):
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}==NATIVE_RECEIPTS,'exact native evidence closure')
            for q in p.iterdir():take(q,CAP,False,q.name=='stderr')
        else:take(p,2_000_000 if p.name=='identity.json' else CAP,p.name=='identity.json')
    need(small<=TOTAL and large<=32*1024*1024,'original bounded static and focused evidence')
    return files
def load_receiver(repo,name):
    receiver=load_module(repo/PINS['receiver_path'],name)
    packed=strict_json(exact(repo/PINS['cert_path'],PINS['cert_source'],CAP))
    exact(repo/PINS['oracle_path'],PINS['oracle_source'],CAP)
    oracle=load_module(repo/PINS['oracle_path'],'exact_rmwg_receipt_oracle')
    full=oracle.expected_receipts()
    need(type(full) is dict and set(full)=={'off','on'} and all(type(v) is dict and set(v)==set(receiver.ORDER) and len(v)==77 for v in full.values()) and canon(packed)==canon(oracle.compact_certificate(full)),'exact independent compact source certificate expands full 77 role cases; original source cap unchanged')
    receiver.CERT=full
    return receiver
def verify_receiver(receiver,raw,stderr,mode):
    need(type(stderr) is bytes and stderr==b'' and type(mode) is int and mode in (0,1),'exact stderr and role')
    label='on' if mode else 'off'
    records=receiver.parse(label,raw,receiver.CERT[label])
    need(type(records) is dict and tuple(records)==receiver.ORDER and len(records)==77,'exact ordered 77 focused records')
    invokes=sum(v['status']!='not_applicable' for v in records.values())
    need(invokes==(77 if mode else 74),'exact ON-only three injected call sites, OFF typed N/A')
    return {'cases':77,'mode':label,'invoked_records':invokes,'raw_sha256':sha(raw),'performance_claim':False}
def paired_receiver(receiver,off,on):
    a=verify_receiver(receiver,off,b'',0);b=verify_receiver(receiver,on,b'',1)
    need(receiver.compare(receiver.parse('off',off,receiver.CERT['off']),receiver.parse('on',on,receiver.CERT['on'])) is True,'exact paired semantic and ordinary controls')
    return {'off':a,'on':b,'focused_only':True,'performance_claim':False}
def model_receipt(receiver,label):
    need(label in ('off','on'),'exact model role')
    csv=lambda x:','.join(map(str,x))
    matrix=lambda x:';'.join(csv(row) for row in x)
    lines=['RMWG_START '+label]
    for case in receiver.ORDER:
        x=receiver.CERT[label][case]
        lines.append('\t'.join(['RMWG_CASE',case,x.get('status','ok'),str(x['count']),x['fingerprint'],str(x['plan']),csv(x['route']),csv(x['counters']),matrix(x['roles']),matrix(x['witnesses']),csv(x['root_meta']),csv(x['root_bucket_counts']),matrix(x['root_inputs']),matrix(x['root_headers'])]))
    lines.append('RMWG_TERMINAL 77')
    return ('\n'.join(lines)+'\n').encode('ascii')
def receiver_models(receiver):
    res=b'Maximum resident set size (kbytes): 100\nExit status: 0\n'
    off,on=(model_receipt(receiver,label) for label in ('off','on'))
    assert paired_receiver(receiver,off,on)['on']['invoked_records']==77
    def mutate(raw,case,field,value):
        lines=raw.decode('ascii').split('\n');i=receiver.ORDER.index(case)+1
        values=lines[i].split('\t');values[field]=value;lines[i]='\t'.join(values)
        return '\n'.join(lines).encode('ascii')
    for mode,raw in ((0,off),(1,on)):
        label='on' if mode else 'off'
        assert verify_receiver(receiver,raw,b'',mode)['cases']==77
        lines=raw.split(b'\n')
        need(len(lines)==80 and lines[-1]==b'' and all(len(row.split(b'\t'))==14 for row in lines[1:-2]),'77 exact TSV records and header/terminal with literal LF')
        expected=lambda value:verify_receiver(receiver,value,b'',mode)
        assert check_result(raw,b'',expected,0,res)==100
        bad=[b'RMWG_TERMINAL 77\n',raw+b'x',raw[:-1],on if mode==0 else off,raw.replace(b'RMWG_TERMINAL 77',b'RMWG_TERMINAL 76')]
        bad.extend(raw.replace(b'\n',sep,1) for sep in (b'\r',b'\r\n',b'\v',b'\f',b'\x1c',b'\x1d',b'\x1e',b'\xc2\x85',b'\xe2\x80\xa8',b'\xe2\x80\xa9'))
        for case in receiver.ORDER:
            x=receiver.CERT[label][case]
            route=x['route'][:];route[2]=3 if route[2]!=3 else 6
            bad.append(mutate(raw,case,6,','.join(map(str,route))))
            route=x['route'][:];route[6]=1-route[6]
            bad.append(mutate(raw,case,6,','.join(map(str,route))))
            for j in (13,14,15,16):
                route=x['route'][:];route[j]=2 if j==13 else (1-route[j] if j==15 else route[j]+1)
                bad.append(mutate(raw,case,6,','.join(map(str,route))))
            bad.append(mutate(raw,case,5,str(4 if x['plan']!=4 else 6)))
            if x.get('control'):
                for j in (0,15,16):
                    metrics=x['counters'][:];metrics[j]+=1
                    bad.append(mutate(raw,case,7,','.join(map(str,metrics))))
        for v in bad:
            try:check_result(v,b'',expected,0,res)
            except (ValueError,UnicodeError):continue
            raise AssertionError('malformed or wrong-scope raw accepted')
        for wrong in (False,True,float(mode),2):
            try:verify_receiver(receiver,raw,b'',wrong)
            except ValueError:continue
            raise AssertionError('wrong typed role')
def actual_limit_rows(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded complete raw limit receipt')
    lines=raw[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full AS/FSIZE raw cap row')
    return True

# Raw static receipt closure uses the independently reviewed B1 V3 receiver
# grammar. Same-job system and ELF witnesses are independently rebound by the
# already allowed, fixed compiler donor tools; no generated executable runs.
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LINK_LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
def archive(raw):
    need(type(raw) is bytes and 8<len(raw)<=16*1024*1024 and raw[:8]==b'!<arch>\n','exact ar')
    i=8;strings=None;symbols=False;out={}
    while i<len(raw):
        need(i+60<=len(raw),'bounded ar header')
        h=raw[i:i+60];need(h[58:60]==b'`\n' and h[48:58].strip().isdigit(),'canonical ar header')
        n=int(h[48:58]);end=i+60+n;need(n>0 and end+n%2<=len(raw) and (not n%2 or raw[end:end+1]==b'\n'),'bounded ar member')
        key=h[:16].decode('ascii').strip();b=raw[i+60:end];i=end+n%2
        if key=='/':need(not symbols and not out and strings is None,'one symbol table first');symbols=True;continue
        if key=='//':need(symbols and strings is None and not out,'one long-name table');strings=b;continue
        if key.startswith('/'):
            need(strings is not None and key[1:].isdigit(),'valid long-name reference');a=int(key[1:]);z=strings.find(b'/\n',a);need(0<=a<z and (a==0 or strings[a-2:a]==b'/\n'),'bounded long-name start');key=strings[a:z].decode('ascii')
        else:
            need(key.endswith('/'),'short ar name');key=key[:-1]
        need(key not in out and re.fullmatch('[A-Za-z0-9_]+\\.cpp\\.o',key) is not None,'unique ordinary archive object')
        out[key]=b
    need(i==len(raw) and symbols and len(out)==23,'closed archive')
    return out
def dep_receipt(raw,owner,obj,projected,work,system_read):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000 and raw.endswith(b'\n'),'exact bounded dependency bytes')
    text=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,sep,rhs=text.partition(':');need(sep==':' and shlex.split(lhs)==[str(work/'build'/obj)],'exact owning dependency target')
    src=work/'source';names=shlex.split(rhs)
    need(names and all(p.startswith('/') for p in names),'absolute dependency paths')
    repo={};system={};seen=set()
    for name in names:
        need(name.startswith((str(src)+'/', '/usr/include/', '/usr/lib/')),'exact raw dependency root')
        q=Path(os.path.normpath(name))
        if q.is_relative_to(src):
            p=q.relative_to(src).as_posix();need(p in projected and p not in repo,'unique exact projected repo dependency')
            repo[p]=projected[p];key=str(q)
        else:
            need(str(q).startswith(('/usr/include/','/usr/lib/')),'ordinary lexical system dependency')
            key,digest=system_read(q)
            need(key.startswith(('/usr/include/','/usr/lib/')) and key not in system and re.fullmatch('[0-9a-f]{64}',digest),'unique exact live system dependency')
            system[key]=digest
        need(key not in seen,'unique resolved dependency');seen.add(key)
    need(owner in repo,'exact mandatory source dependency')
    return {'repo':repo,'system':system,'sha256':sha(raw)}
def log_commands(raw,commands):
    need(type(raw) is bytes and 0<len(raw)<=2_000_000 and raw.endswith(b'\n'),'exact bounded complete compiler log')
    lines=raw.decode('utf-8','strict').splitlines()
    starts=tuple(p+' ' for p in (GXX,AR,RANLIB))
    observed=[line for line in lines if line.startswith(starts)]
    need(observed==[shlex.join(q) for q in commands] and len(observed)==27,'exact 27 recorded commands once in order')

def source_receipt(project,dirs):
    payload=b''.join(('100644 '+project[p]+'\t'+p+'\0').encode() for p in sorted(project))
    return {'leaves':len(project),'dirs':len(dirs),'digest':sha(payload)}
def static_context(repo,m,head,work,output):
    # Independent current checked-out Git identity, never derived from packet.
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    original,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(len(original)==1505 and len(dirs)==54 and all(original[p['path']]==p['new_blob'] for p in PINS['product']),'exact current clean source inventory')
    projected=dict(original)
    for row in PINS['hooked']:projected[row['path']]=row['blob']
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(name,binary,header,dynamic):
        path=output/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF file before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact fixed readelf metadata for raw binary')
        return needed
    return {'head':head,'tree':tree,'clean':source_receipt(original,dirs),'hooked':source_receipt(projected,dirs),'projected':projected,'work':work,'system_read':system_read,'elf_read':elf_read}
def expected_commands(work,mode):
    src=work/'source';build=work/'build'
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_RMWG=1','-O3','-DNDEBUG','-std=c++20']
    def compile_cmd(p,obj):
        return [GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
    objects=[build/(Path(p).name+'.o') for p in CORE_NAMES]
    archive=build/'libtriplebit_core.a';entry=build/'focus.o';exe=build/'focus'
    return [compile_cmd(p,obj) for p,obj in zip(CORE_NAMES,objects)]+[[AR,'qc',str(archive),*[str(x) for x in objects]],[RANLIB,str(archive)],compile_cmd(PINS['helper_path'],entry),[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(exe),str(archive),*LINK_LIBS]]
def static_raw_role(files,name,mode,role,context):
    f=lambda k:files['compiler/'+name+'/'+k]
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='focused' and type(role['mode']) is int and role['mode']==mode,'exact typed static role')
    need(canon(role['clean_source'])==canon(context['clean']) and canon(role['source_before'])==canon(context['hooked']) and canon(role['source_after'])==canon(context['hooked']),'external exact current clean and hooked source inventory')
    commands=expected_commands(context['work'],mode)
    need(canon(role['recipes'])==canon(commands) and len(commands)==27,'exact independently reconstructed argv')
    log_commands(f('compiler.log'),commands)
    ar=archive(f('libtriplebit_core.a'));need(list(ar)==[Path(p).name+'.o' for p in CORE_NAMES],'exact raw archive member order')
    need(type(role['objects']) is dict and set(role['objects'])==set(CORE_NAMES),'exact core names')
    for owner,obj in list(role['objects'].items())+[(PINS['helper_path'],role['entry'])]:
        member='focus.o' if owner==PINS['helper_path'] else Path(owner).name+'.o'
        need(type(obj) is dict and set(obj)=={'file','bytes','sha256','dependencies'} and obj['file']==member,'exact object receipt schema')
        body=f('focus.o') if owner==PINS['helper_path'] else ar[member]
        need(body[:4]==b'\x7fELF' and canon({k:obj[k] for k in ('bytes','sha256')})==canon(info(body)),'exact typed raw member object binding')
        expected=dep_receipt(f(member+'.d'),owner,member,context['projected'],context['work'],context['system_read'])
        need(canon(obj['dependencies'])==canon(expected),'exact raw dependency closure and source blobs')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')
def cgroup_receipt(raw):
    need(type(raw) is bytes and raw.endswith(b'\n') and len(raw)<=4*160,'bounded cgroup witness')
    lines=raw.splitlines(keepends=True)
    names=('memory.max','memory.swap.max','cpu.max','pids.max')
    need(len(lines)==len(names),'exact cgroup witness line count')
    for name,line in zip(names,lines):
        prefix=name.encode()+b'='
        need(line.startswith(prefix),'exact ordered cgroup field')
        value=line[len(prefix):]
        need(0<len(value)<=128,'bounded cgroup value')
        if value==b'unavailable\n':continue
        pattern=rb'(?:max|[0-9]+) [0-9]+\n' if name=='cpu.max' else rb'(?:max|[0-9]+)\n'
        need(re.fullmatch(pattern,value) is not None,'valid original cgroup token shape')
def validate_receipts(files,receiver,checksums,context):
    want=ROOT_RECEIPTS|{r+'/'+n for r in ('off','on') for n in NATIVE_RECEIPTS}|{'compiler/'+r+'/'+n for r in ('off','on') for n in CORE_RECEIPTS}
    if checksums:want.add('SHA256SUMS')
    need(type(files) is dict and set(files)==want and all(type(b) is bytes for b in files.values()),'closed exact raw 86/87 member set')
    def obj(n):return strict_json(files[n])
    source=obj('source.json');identity=obj('identity.json');summary=obj('summary.json');cleanup=obj('cleanup.json')
    need(set(source)=={'head','parent','tree','macro','helper','receiver','event','benchmark'} and type(source['head']) is type(source['tree']) is str and all(re.fullmatch('[0-9a-f]{40}',source[k]) and source[k]!='0'*40 for k in ('head','tree')) and source['benchmark'] is False and source['parent']==BASE and source['macro']==PINS['macro'] and canon(source['helper'])==canon(PINS['helper_source']) and canon(source['receiver'])==canon(PINS['receiver_source']),'exact synthetic-only source')
    need(source['head']==context['head'] and source['tree']==context['tree'],'independent expected current source head/tree')
    event_identity(source['event'],source['head'])
    need(canon(source['event'])==canon({'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':source['head'],'ref':'refs/heads/'+PINS['branch']}),'closed exact first-created event')
    roles={r:obj('compiler/'+r+'/role.json') for r in ('off','on')};a,b=roles['off'],roles['on'];pids=[]
    for name,mode in (('off',0),('on',1)):
        rec=obj(name+'/receipt.json');group=obj(name+'/process-group-cleanup.json');limits=obj(name+'/inherited-limits.json');role=roles[name]
        static_raw_role(files,name,mode,role,context)
        exact_binary=info(files['compiler/'+name+'/focus']);archive=info(files['compiler/'+name+'/libtriplebit_core.a']);entry=info(files['compiler/'+name+'/focus.o'])
        need(set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='focused' and type(role['mode']) is int and role['mode']==mode and set(role['objects'])==set(CORE_NAMES) and len(role['recipes'])==27,'exact role static inventory')
        need(canon(role['binary'])==canon(exact_binary) and canon(role['archive'])==canon(archive) and canon({k:role['entry'][k] for k in ('bytes','sha256')})==canon(entry),'exact role raw binary/archive/helper pins')
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==24 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform all24 role/hook defines')
        need(files[name+'/binary-after.sha256']==(exact_binary['sha256']+'\n').encode(),'exact runtime binary after')
        wanted={'binary':exact_binary,'stdout':info(files[name+'/stdout']),'exit':0,'max_rss_kib':resource_ok(files[name+'/resource.txt']),'resource_only':True,'benchmark':False,'argv_count':0,'status':'PASS_FOCUSED_CORRECTNESS_ONLY'}
        need(canon(rec)==canon(wanted) and files[name+'/exit-status.txt']==b'0\n' and files[name+'/stderr']==b'','exact typed focused receipt and zero exit')
        need(set(group)=={'pid','body_completed','term_sent','kill_sent','initial_survivors','leader_reaped','absence_verified','status'} and type(group['pid']) is int and group['pid']>0 and type(group['initial_survivors']) is int and group['initial_survivors']==0 and group['body_completed'] is group['leader_reaped'] is group['absence_verified'] is True and group['term_sent'] is group['kill_sent'] is False and group['status']=='CLEAN','exact owned process group cleanup')
        pids.append(group['pid'])
        need(set(limits)=={'as','fsize'},'closed inherited physical cap record')
        for key,cap in (('as',[268435456,1073741824]),('fsize',[65536,65536])):
            v=limits[key];need(set(v)=={'inherited','requested'} and canon(v['requested'])==canon(cap) and type(v['inherited']) is list and len(v['inherited'])==2 and all(type(x) is int and (x==-1 or x>=y) for x,y in zip(v['inherited'],cap)),'exact typed nonraised inherited limit')
            soft,hard=v['inherited'];need(hard==-1 or (soft!=-1 and soft<=hard),'possible inherited soft/hard order')
        actual_limit_rows(files[name+'/actual-process-limits.txt'])
        cgroup_receipt(files[name+'/observed-cgroup.txt'])
        verify_receiver(receiver,files[name+'/stdout'],files[name+'/stderr'],mode)
    need(len(set(pids))==2,'distinct clean focused group identities')
    role_dependencies(a,b)
    need(canon(a['clean_source'])==canon(b['clean_source']) and type(a['clean_source']['leaves']) is type(a['clean_source']['dirs']) is int and a['clean_source']['leaves']==1505 and a['clean_source']['dirs']==54 and canon(a['source_before'])==canon(a['source_after'])==canon(b['source_before'])==canon(b['source_after']),'exact common clean and hooked source custody')
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper/static roles')
    wanted_identity={'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'both_verified_before_either_native':True}
    need(canon(identity)==canon(wanted_identity),'exact typed static role binding')
    paired=paired_receiver(receiver,files['off/stdout'],files['on/stdout'])
    need(canon(summary)==canon({'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True}),'exact paired receiver summary')
    need(canon(cleanup)==canon({'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True}),'exact typed cleanup')
    if checksums:
        want=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==want,'exact complete checksummed raw output')
    return paired
def compile_define_models(repo):
    # Pure source expression extraction. Evaluate only the two pinned fixed
    # assignment expressions; no compiler, child, native, staging or file writes.
    import ast
    compiler=repo/PINS['compiler_path']
    source=exact(compiler,PINS['compiler_source'],2_000_000)
    module=ast.parse(source)
    role=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=='role')
    nested=next(n for n in role.body if isinstance(n,ast.FunctionDef) and n.name=='compile')
    def assignment(nodes,name):
        matches=[n.value for n in nodes if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name]
        need(len(matches)==1,'one exact source assignment')
        return matches[0]
    def model(node,env):
        # Closed interpreter for literal assignments from the hash-pinned source.
        if isinstance(node,ast.Constant):
            need(type(node.value) in (str,int),'literal argv value');return node.value
        if isinstance(node,ast.Name):
            need(node.id in env,'known argv variable');return env[node.id]
        if isinstance(node,ast.List):return [model(n,env) for n in node.elts]
        if isinstance(node,ast.IfExp):
            need(isinstance(node.test,ast.Name) and node.test.id=='mode' and type(env.get('mode')) is int and env['mode'] in (0,1),'exact fixed binary conditional')
            return model(node.body if env['mode'] else node.orelse,env)
        if isinstance(node,ast.Subscript):return model(node.value,env)[model(node.slice,env)]
        if isinstance(node,ast.BinOp):
            l,r=model(node.left,env),model(node.right,env)
            if isinstance(node.op,ast.Add):
                need(type(l) is type(r) and type(l) in (str,list),'exact argv concatenation');return l+r
            if isinstance(node.op,ast.Div):
                need(isinstance(l,Path) and type(r) is str,'exact fixed model path');return l/r
        if isinstance(node,ast.Call):
            need(isinstance(node.func,ast.Name) and node.func.id=='str' and len(node.args)==1 and not node.keywords,'only fixed str conversion');return str(model(node.args[0],env))
        raise ValueError('unsupported argv source expression')
    conf={'macro':PINS['macro'],'helper':PINS['helper_path']}
    fake_src=Path('/unused/source');fake_build=Path('/unused/build')
    for mode in (0,1):
        flags=model(assignment(role.body,'flags'),{'CONF':conf,'mode':mode})
        for name in CORE_NAMES+[conf['helper']]:
            obj=fake_build/(Path(name).name+'.o')
            argv=model(assignment(nested.body,'args'),{'GXX':'/usr/bin/x86_64-linux-gnu-g++-13','src':fake_src,'flags':flags,'source':fake_src/name,'obj':obj,'d':Path(str(obj)+'.d')})
            need(exact_compile_defines(argv,mode),'actual pinned compile argv model')
        role_flag='-D'+PINS['macro']+'=1'
        hook='-DTRIPLEBIT_TEST_RMWG=1'
        mutations=[argv+[role_flag],argv+[hook],argv+['-DNDEBUG'],argv+['-DOTHER=1'],argv+['-D'+PINS['macro']+'=0'],
                   [x for x in argv if x!=hook],[x for x in argv if x!='-DNDEBUG'],
                   ['-DTRIPLEBIT_TEST_RMWG=0' if x==hook else x for x in argv],
                   ['-DNDEBUG=1' if x=='-DNDEBUG' else x for x in argv]]
        if mode:mutations.append([x for x in argv if x!=role_flag])
        for mutant in mutations:
            try:exact_compile_defines(mutant,mode)
            except ValueError:continue
            raise AssertionError('bad compile defines accepted')
def selftest_all(repo):
    selftest()
    compile_define_models(repo)
    dependency_delta_models()
    receiver=load_receiver(repo,'exact_receiver_models')
    receiver_models(receiver)
    for malformed in (b'{"x":1e999}',b'{"x":-1e999}',b'{"x":NaN}',b'{"x":Infinity}',b'{"x":{"a":1,"a":2}}',b'{"x":"\xff"}'):
        try:strict_json(malformed)
        except (ValueError,UnicodeError):pass
        else:raise AssertionError('malformed event JSON accepted')
    head='a'*40
    good={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+PINS['branch']}
    event_identity(good,head)
    for k,v in [('created',1),('created',False),('deleted',0),('forced',True),('before','b'*40),('after','b'*40),('ref','refs/heads/main')]:
        try:event_identity({**good,k:v},head)
        except ValueError:continue
        raise AssertionError('bad push accepted')
    try:json.loads('{"created":true,"created":false}',object_pairs_hook=no_duplicate_json)
    except ValueError:pass
    else:raise AssertionError('duplicate JSON accepted')
def main():
    repo=Path.cwd().resolve();head=fixed_git_identity(repo)
    m=load_module(repo/PINS['compiler_path'],'exact_matched_compiler')
    need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==PINS['macro'] and m.CORE==CORE_NAMES,'exact compiler config')
    tools(m)
    receiver=load_receiver(repo,'exact_receiver')
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'rmwg-focused-work';out=runner/'rmwg-focused-correctness'
    need(not work.exists() and not out.exists(),'fresh private paths')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler_root=out/'compiler';compiler_root.mkdir()
    record_json(out/'source.json',{'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':PINS['macro'],'helper':PINS['helper_source'],'receiver':PINS['receiver_source'],'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+PINS['branch']},'benchmark':False})
    custody={'absence_verified':True,'native_started':False};static_complete=False
    try:
        records={}
        for name,mode in (('off',0),('on',1)):
            target=compiler_root/name;target.mkdir()
            records[name]=m.role(repo,head,mode,'focused',work,target)
        identity=verify_roles(m,records,compiler_root)
        record_json(out/'identity.json',identity);files=collect(out)
        context=static_context(repo,m,head,work,out)
        for name,mode in (('off',0),('on',1)):
            static_raw_role(files,name,mode,strict_json(files['compiler/'+name+'/role.json']),context)
        role_dependencies(records['off'],records['on'])
        static_complete=True
        for name in ('off','on'):
            binary=identity['roles'][name]['binary'];staged=work/('focus-'+name)
            staged.write_bytes(exact(compiler_root/name/'focus',binary,m.MEMBER))
            need(stat.S_IMODE(staged.lstat().st_mode)==0o644,'exact copied binary mode')
            run_role(staged,binary,lambda b,mode=0 if name=='off' else 1:verify_receiver(receiver,b,b'',mode),out/name,m,custody)
        paired=paired_receiver(receiver,raw(out/'off'/'stdout'),raw(out/'on'/'stdout'))
        tools(m);need(fixed_git_identity(repo)==head,'exact post source')
    finally:
        if static_complete and custody['absence_verified']:
            try:
                if work.exists():shutil.rmtree(work)
            finally:record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':custody['native_started'],'process_group_absence_verified':True,'work_absent':not work.exists()})
            need(not work.exists(),'exact private cleanup')
        else:
            record_json(out/'cleanup.json',{'static_rebuild_complete':static_complete,'native_group_started':custody['native_started'],'process_group_absence_verified':custody['absence_verified'] if custody['native_started'] else None,'scratch_retained':True,'work_absent':not work.exists()})
            if sys.exc_info()[0] is None:raise RuntimeError('static incomplete or absence unverified; scratch retained')
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,receiver,False,context)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),receiver,True,context)
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:selftest_all(Path.cwd().resolve())
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        repo=Path.cwd().resolve();head=fixed_git_identity(repo)
        m=load_module(repo/PINS['compiler_path'],'exact_matched_compiler');tools(m)
        receiver=load_receiver(repo,'exact_receiver')
        runner=Path(os.environ['RUNNER_TEMP']).resolve();out=Path(sys.argv[2])
        need(out==runner/'rmwg-focused-correctness' and not (runner/'rmwg-focused-work').exists(),'exact current closed output and work absent')
        context=static_context(repo,m,head,runner/'rmwg-focused-work',out)
        validate_receipts(collect(out,True,True),receiver,True,context)
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
