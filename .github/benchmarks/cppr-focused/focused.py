"""Matched CPPR focused correctness only. Fixed roles and source, no benchmark."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/cppr-root-v4-separate-tu-focused-20270102-v2\",\"folder\":\".github/benchmarks/cppr-focused\",\"workflow\":\".github/workflows/cppr-root-v4-separate-tu-focused.yml\",\"compiler_path\":\".github/benchmarks/cppr-focused/compile.py\",\"helper_path\":\".github/benchmarks/cppr-focused/focus.cpp\",\"receiver_path\":\".github/benchmarks/cppr-focused/receive.py\",\"adapter\":\".github/benchmarks/cppr-focused/focused.py\",\"overlay_path\":\".github/benchmarks/cppr-focused/DIAGNOSTIC-ONLY-EDITS.json\",\"macro\":\"TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE\",\"product\":[{\"path\":\"src/query/positive_path_dispatch.hpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"db55ebc9dce64ed907aaa2119751ac5327546727\",\"old_sha256\":null,\"new_sha256\":\"0813811e1617f083edd50f3c7561adc1980ee076449917fbd13c2d2b9efb4364\"},{\"path\":\"src/query/positive_path_dispatch.cpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"d7ff2a9edd0826c3a1056bc00d20318f68fbdcdf\",\"old_sha256\":null,\"new_sha256\":\"abecd8cfff073fe1a338588e2d3579970a744a250b4981b5ca3a408bf68555ee\"},{\"path\":\"src/query/execution.cpp\",\"status\":\"M\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"694cca0a781736433877bfd48286377fc1197088\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"055b13102878b99390ef10c7778a575893e812bdb9a6f99b4e9ad3a1578f4844\"},{\"path\":\"CMakeLists.txt\",\"status\":\"M\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"5ea12b1b504ce567d58d4f39988af5415c4a1dea\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"85cc090a721d219f4478741842f4d043c0e5ebc2435bfb959ce9ee86dfe79719\"},{\"path\":\"Makefile\",\"status\":\"M\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"89c755a509803303458125ae64921c59f7ed8d1e\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"007059f514857ad3b74017c05c24084e8efcae4120735cfc84af388258655f24\"}],\"hooked\":[{\"path\":\"src/query/execution.cpp\",\"blob\":\"31341b4ad6e0728a6afa36382bceb840dade5356\"},{\"path\":\"src/query/positive_path_dispatch.cpp\",\"blob\":\"b0e905e79771404cd0e5eaa7aa6a575b6271d286\"},{\"path\":\"src/query/algebra.cpp\",\"blob\":\"c7412cfe5a7199899f613a17671a085d84752429\"},{\"path\":\"src/query/query_functions.hpp\",\"blob\":\"cef63407fbcab56bc257283da31d5f56659543d5\"}],\"compiler_source\":{\"bytes\":15198,\"sha256\":\"c798a70e123d9b73a702bd4493b326429aeb3185618bf88414241c172396a777\"},\"helper_source\":{\"bytes\":16048,\"sha256\":\"95503dae977c81b9899cfca5f9f3db767f4a98517cc2feaff216a667647b9548\"},\"receiver_source\":{\"bytes\":13985,\"sha256\":\"f7241a9ba8b7a16ae68272d7b66a3f226679c954f8b14a9bf552cc2ccc431ddc\"},\"overlay_source\":{\"bytes\":9052,\"sha256\":\"08f8f9a9f21c8061deccd56536f322622282c21ed35aa203aeaa5c6447d07fde\"},\"fixture_files\":[{\"path\":\".github/benchmarks/cppr-focused/observer.hpp\",\"bytes\":2649,\"sha256\":\"3a63b2d3cb394ae422ce9cdd9d21a0fcc5d1b2366b7b54b177423b8637cfa86f\"}]}")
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
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={PINS[k] for k in ('adapter','workflow','helper_path','receiver_path','compiler_path','overlay_path')}
    additions.update(v['path'] for v in PINS['fixture_files'])
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{p['status']+'\t'+p['path'] for p in PINS['product']} and len(paths)==12 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact three modified/two added product plus seven validation changes')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for name in ('compiler','helper','receiver','overlay'):
        exact(repo/PINS[name+'_path'],PINS[name+'_source'],2_000_000)
    for spec in PINS['fixture_files']:
        exact(repo/spec['path'],{'bytes':spec['bytes'],'sha256':spec['sha256']},2_000_000)
    for product in PINS['product']:
        candidate=raw(repo/product['path'],2_000_000)
        need(sha(candidate)==product['new_sha256'],'exact clean candidate source hash')
        if product['status']=='M':
            old=git(repo,'show',BASE+':'+product['path'])
            need(sha(old)==product['old_sha256'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact modified base source')
        else:
            need(product['status']=='A' and product['old_sha256'] is None and product['old_blob'] is None and git(repo,'ls-tree',BASE,product['path'])==b'','exact absent original added path')
        need(b'TRIPLEBIT_DIAGNOSTIC_CPPR_FOCUSED' not in candidate and b'cppr_diag::' not in candidate,'test witness never in product')
        need(git(repo,'rev-parse','HEAD:'+product['path']).decode().strip()==product['new_blob'] ,'exact clean git blobs')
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
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/positive_path_dispatch.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_DIAGNOSTIC_CPPR_FOCUSED=1','-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/hook/NDEBUG defines')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need(set(changed)=={'src/query/execution.cpp','src/query/positive_path_dispatch.cpp'} and set(changed)<=allowed,'exact two ABI and new TU role delta; generic algebra identical')
    return same,changed
CPPR_EXECUTION_OFF_REPO=set(["include/triplebit.hpp","src/common/external_sort.hpp","src/query/algebra.hpp","src/query/blank_scope.hpp","src/query/constant_lookup.hpp","src/query/dataset_merge.hpp","src/query/execution.cpp","src/query/parallel/parallel_scan.hpp","src/query/parallel/query_workers.hpp","src/query/profile_clock.hpp","src/rdf/rdf_value.hpp","src/storage/dataset_blanks.hpp","src/storage/graph.hpp","src/storage/ordered_probe_test.hpp","src/storage/overlay_estimates.hpp","src/storage/recovery_test.hpp","src/storage/wal_changes.hpp","src/storage/wal_dictionary.hpp",".github/benchmarks/cppr-focused/observer.hpp"])
CPPR_DISPATCH_ON_REPO=set([".github/benchmarks/cppr-focused/observer.hpp","include/triplebit.hpp","src/common/external_sort.hpp","src/query/algebra.hpp","src/query/positive_path_dispatch.cpp","src/query/positive_path_dispatch.hpp","src/query/query_functions.hpp","src/rdf/rdf_value.hpp","src/storage/dataset_blanks.hpp","src/storage/graph.hpp","src/storage/overlay_estimates.hpp","src/storage/wal_changes.hpp","src/storage/wal_dictionary.hpp"])
CPPR_EMPTY_OFF_SYSTEM={'/usr/include/stdc-predef.h':'8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15'}
CPPR_EXECUTION_SYSTEM_SHA='685e9d9222898ccaafeaf0fddfecba15876f69370e0bf7123d1c655a4b238630'
CPPR_DISPATCH_REQUIRED_SYSTEM={"/usr/include/c++/13/array":"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d","/usr/include/c++/13/cstdint":"29bc7e260080af288db27a319732a7d6742cd98d6011c65de08e64169e35d93a","/usr/include/c++/13/exception":"bb7cef0c00ec61a398250399b30156ac21139b449082868d7abe2d4e411e94f8","/usr/include/c++/13/limits":"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df","/usr/include/c++/13/memory_resource":"9215feafea5e88c43086e80fb1b501e76bf0ade242ce1306e1eea4f6970f1790","/usr/include/c++/13/optional":"678ca1f71fcea01c8fb4291b3992c03886a10700f7e310a9890a6d0179981753","/usr/include/c++/13/set":"07a3012e161f1f98e2ea1e1c9645a31cfaf0bfe032457adeb9ab5a9f923144b6","/usr/include/c++/13/string_view":"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247","/usr/include/c++/13/vector":"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56","/usr/include/stdc-predef.h":"8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15"}
def role_dependencies(a,b):
    dispatch='src/query/positive_path_dispatch.cpp'
    private_header='src/query/positive_path_dispatch.hpp'
    execution='src/query/execution.cpp'
    for p in CORE_NAMES:
        x,y=(a['objects'][p]['dependencies'],b['objects'][p]['dependencies'])
        if p==execution:
            need(set(x['repo'])==CPPR_EXECUTION_OFF_REPO and set(y['repo'])==CPPR_EXECUTION_OFF_REPO|{private_header} and private_header not in x['repo'] and all(y['repo'][k]==v for k,v in x['repo'].items()) and x['system']==y['system'] and len(x['system'])==370 and sha(canon(x['system']))==CPPR_EXECUTION_SYSTEM_SHA,'exact conditional dispatch header and prior 370 system dependency closure')
        elif p==dispatch:
            need(set(x['repo'])=={p} and x['system']==CPPR_EMPTY_OFF_SYSTEM and set(y['repo'])==CPPR_DISPATCH_ON_REPO and y['repo'][p]==x['repo'][p] and all(y['system'].get(k)==v for k,v in CPPR_DISPATCH_REQUIRED_SYSTEM.items()),'exact empty OFF and real ON dispatch-TU direct system dependencies')
        else:
            need(canon(x)==canon(y),'exact unchanged old generic dependencies')
    need(canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']),'exact same focused helper dependencies')
    return True
def role_dependency_models():
    import copy,base64,zlib
    # Exact archived donor map, test-only and digest-checked; production gate uses only the fixed digest.
    donor=base64.b64decode(
        'eNqdvelyXEmyrfcu5+8V1TEP+i+ZyUzvAIuRhdskgAOANVyZ3l3f2pkAyWIhkejTxjoc03PHdl++VoS7x//7X//69vT4r9u7'
        '8eXbXP9qX77cj/a///Zf/8d/ueDN2j03F3t0qa25t912+Z7LKKXZtnZsfmbfXZ+9rsr/ayFWb3woq/3X//a3j376+unzuluP'
        't+Nf6/Hx7v5Tb0/rZGpY/gX/vnhb5lo9p7xbn8kU56z1K+a4Vkphb1ObLdnzbcrOLdSYqx/vmjqs8Cw9tmiCsXH7Vk0OIwW7'
        'ss+2u2hmSXnmaGc1KzTnWmnD5j3W9DOatv9uZfyP//Ev61myz/ePt8+/fcXEiDFZu+xybu9Yi8dWaDW0kqI1bk/rpneYSHx5'
        't9aKsZk1cx/DxdLyWyYeH9tffHysJuyaXa1ztNR3L6P2kt1y/HuXTcwh1+3SnsHEUtbOcc4Uap8jtJTmWx//fP/1dvD5plZj'
        'jd/FJet3nfx8uVVZGrsx10yJe5e02rTT55zG3qtFH1Jvta741uf3Nv79R3uc/2rfnu9vHp4fj9cRKm400iy1j+JCnG73zuLU'
        '5AJrn3weqxpX5qgtGz/1/lPpc/L+u9vpPWP99m6ux6fDVhvVjM5nNT4lrT1n23W07aoN09tZ4hqtN4PXWR/LitusOkLdtvtk'
        'tnvL1u2zvDfy8MbHOgiZwiMQAG6lPIzRUqUYfWmrDD9TrWHgBxYnycnOlcOq+e0Pf/ruXPuPeTxJnDWX5kt1MbuxQw8pDZ8I'
        'U0VgGTEVvKH4uoPHV5ZPPuQy3cix1RTHZWO3n+9OobLCin0bU3b3taZsV1qOX2WCo+Oww9kaPF61NqtESLbau62Z1zNdWZet'
        'ADE3z4+NXxzGiIQpn2M5TCjbBqIhWsvbt3nx+a2N2QzRGi1Ys4ke1/sgdoZlVXt/11h7XvPV7aoptbrSNibxpLZbBkL4rL3T'
        '8r4WPK/aZbavnRgLHb/vhhVNHQyI7gpr92cHz5PvamzaLCIukXLlv7bWYeKqgd/mzS0HqO2OV7TsR8tu1iKw4V1etHSE7M0r'
        'ghoFTQpAZivLWF5QDiDkCIX/xQ5q8sh1dILVjFFmZcmns7n0lION4Qpb+9vz+vP0YDH0Bh5X33qIIyXeu+e9kQwGC4gvBkc4'
        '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'
    )
    prior=strict_json(zlib.decompress(donor))
    need(len(prior)==370 and sha(canon(prior))==CPPR_EXECUTION_SYSTEM_SHA,'exact archived donor selftest map')
    dispatch='src/query/positive_path_dispatch.cpp'
    private_header='src/query/positive_path_dispatch.hpp'
    execution='src/query/execution.cpp'
    generic='src/query/algebra.cpp'
    def rec(p):return {'dependencies':{'repo':{p:'a'},'system':dict(CPPR_EMPTY_OFF_SYSTEM)}}
    a={'objects':{p:rec(p) for p in CORE_NAMES},'entry':rec(PINS['helper_path'])}
    a['objects'][execution]['dependencies']['repo']={k:'a' for k in CPPR_EXECUTION_OFF_REPO}
    a['objects'][execution]['dependencies']['system']=prior
    b=copy.deepcopy(a)
    def deps(r,p):return r['objects'][p]['dependencies']
    deps(b,execution)['repo'][private_header]='c'
    deps(b,dispatch)['repo'].update({k:'c' for k in CPPR_DISPATCH_ON_REPO-{dispatch}})
    deps(b,dispatch)['system']=dict(CPPR_DISPATCH_REQUIRED_SYSTEM)
    need(role_dependencies(a,b),'positive exact conditional role dependency model')
    mutations=[
        lambda x,y:deps(y,execution)['repo'].pop(private_header),
        lambda x,y:deps(y,execution)['repo'].update({'other.hpp':'d'}),
        lambda x,y:deps(y,execution)['repo'].update({execution:'d'}),
        lambda x,y:deps(y,execution)['system'].update({'/usr/include/stdc-predef.h':'d'}),
        lambda x,y:(deps(x,execution)['system'].clear(),deps(y,execution)['system'].clear()),
        lambda x,y:(deps(x,execution)['system'].update({'/usr/include/stdc-predef.h':'d'}),deps(y,execution)['system'].update({'/usr/include/stdc-predef.h':'d'})),
        lambda x,y:deps(y,dispatch).update({'system':dict(CPPR_EMPTY_OFF_SYSTEM)}),
        lambda x,y:deps(y,dispatch)['system'].update({'/usr/include/c++/13/vector':'d'}),
        lambda x,y:deps(x,execution)['repo'].update({private_header:'c'}),
        lambda x,y:deps(x,dispatch)['repo'].update({private_header:'c'}),
        lambda x,y:deps(y,dispatch)['repo'].pop(private_header),
        lambda x,y:deps(y,dispatch)['repo'].update({'src/query/blank_scope.hpp':'c'}),
        lambda x,y:(deps(x,dispatch)['system'].clear(),deps(y,dispatch)['system'].pop('/usr/include/stdc-predef.h')),
        lambda x,y:(deps(x,execution)['repo'].pop('src/query/blank_scope.hpp'),deps(y,execution)['repo'].pop('src/query/blank_scope.hpp')),
        lambda x,y:deps(y,dispatch)['repo'].pop('src/query/query_functions.hpp'),
        lambda x,y:deps(y,dispatch)['repo'].update({dispatch:'d'}),
        lambda x,y:deps(y,dispatch)['system'].pop('/usr/include/stdc-predef.h'),
        lambda x,y:deps(y,generic)['repo'].update({'other.hpp':'d'}),
        lambda x,y:y['entry']['dependencies']['repo'].update({'other.hpp':'d'})]
    for mutate in mutations:
        x,y=copy.deepcopy(a),copy.deepcopy(b);mutate(x,y)
        try:role_dependencies(x,y)
        except ValueError:continue
        raise AssertionError('wrong role dependency model accepted')
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==22,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact clean and hooked source')
    need(a['clean_source']['leaves']==1500 and a['clean_source']['dirs']==54,'exact source inventory')
    same,changed=role_delta(a,b)
    role_dependencies(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper role and equal dependency names')
    for name,rec in records.items():
        need(len(rec['recipes'])==26,'fixed 22 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==23 and all(exact_compile_defines(x,rec['mode']) for x in lines),'uniform all23 exact role/hook macros')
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
    need(type(receiver.CAP) is int and receiver.CAP==CAP and type(receiver.ROSTER) is list and len(receiver.ROSTER)==42 and sum(len(case[2]) for case in receiver.ROSTER)==687,'exact focused receiver roster and caps')
    need(tuple(len(receiver.synthetic_packet(mode)) for mode in (0,1))==(35734,49511),'exact pure modeled receipt sizes, not an actual native substitution')
    return receiver

def verify_receiver(receiver,raw,stderr,mode):
    need(type(stderr) is bytes and stderr==b'' and type(mode) is int and mode in (0,1),'exact stderr and role')
    result=receiver.verify_packet(raw,stderr,mode)
    need(type(result) is dict and set(result)=={'cases','raw_sha256','native_performance','scratch'} and len(result['cases'])==42 and result['native_performance'] is False and result['raw_sha256']==sha(raw),'exact typed CPPR case scope')
    return result

def paired_receiver(receiver,off,on):
    a=verify_receiver(receiver,off,b'',0);b=verify_receiver(receiver,on,b'',1)
    for x,y in zip(a['cases'],b['cases']):
        need(x['id']==y['id'] and x['rows']==y['rows'] and x['error']==y['error'] and x['nested_rows']==y['nested_rows'],'complete ordered lexical pair and same exception')
        if y['trace'][0]==0:need(x['trace']==y['trace'],'non-target path reset/edge equality')
    def sums(rows,index):return sum(x['trace'][index]+x['nested'][index] for x in rows)
    return {'focused_only':True,'benchmark':False,'cases_per_role':42,'public_rows_per_role':sum(len(x['rows']) for x in a['cases']),'observed_admitted_evaluators':sums(b['cases'],0),'observed_replay_hits':sums(b['cases'],7),'observed_replayed_targets':sums(b['cases'],8),'observed_overflows':sums(b['cases'],9),'observed_declines':sums(b['cases'],10),'observed_exception_disarms':sums(b['cases'],12),'off_path_resets':sums(a['cases'],13),'on_path_resets':sums(b['cases'],13),'off_path_edges':sums(a['cases'],14),'on_path_edges':sums(b['cases'],14),'off_sha256':sha(off),'on_sha256':sha(on),'scratch':{'off':a['scratch'],'on':b['scratch']},'abi_edges':{'off':[sum(x['routes'][j] for x in a['cases']) for j in range(8)],'on':[sum(x['routes'][j] for x in b['cases']) for j in range(8)]}}

def receiver_models(receiver):
    res=b'Maximum resident set size (kbytes): 100\nExit status: 0\n'
    packets=[receiver.synthetic_packet(mode) for mode in (0,1)]
    need(paired_receiver(receiver,*packets)['public_rows_per_role']==687,'pure exact both roles')
    for mode,wire in enumerate(packets):
        expected=lambda v:verify_receiver(receiver,v,b'',mode)
        need(check_result(wire,b'',expected,0,res)==100,'pure exact packet')
        mutations=[wire+b'x',wire[:-1],packets[1-mode],b'x'*(CAP+1),
                   wire.replace(b'CASE forward_cycle',b'CASE missing_predicate',1),
                   wire.replace(b'3c75726e3a746167303e',b'3c75726e3a746167313e',1),
                   wire.replace(b'CASE forward_cycle 9 20',b'CASE forward_cycle 8 20',1)]
        lines=wire.splitlines(keepends=True)
        for line in range(1,43):
            parts=lines[line].split(b' ',50)
            for i in list(range(5,18))+list(range(36,50)):
                mutant=list(parts);mutant[i]=str(int(mutant[i])+1).encode()
                mutations.append(b''.join(lines[:line]+[b' '.join(mutant)]+lines[line+1:]))
        mutations.extend((wire.replace(b'SCRATCH 12 4096 1',b'SCRATCH 33 4096 1'),wire.replace(b'SCRATCH 12 4096 1',b'SCRATCH 12 1048577 1'),wire.replace(b'SCRATCH 12 4096 1',b'SCRATCH 12 4096 0')))
        for v in mutations:
            need(v!=wire,'nontrivial mutant')
            try:expected(v)
            except (ValueError,UnicodeError):continue
            raise AssertionError('pure wrong CPPR raw receipt accepted')
        for bad_mode in (False,True,float(mode),2):
            try:verify_receiver(receiver,wire,b'',bad_mode)
            except ValueError:continue
            raise AssertionError('wrong typed role accepted')
        try:verify_receiver(receiver,wire,b'bad',mode)
        except ValueError:pass
        else:raise AssertionError('nonempty stderr accepted')
    # Additional causal sequence/immutable identity mutations, never score a
    # packet whose route is merely inferred from the public result rows.
    on=packets[1]
    mutants=[
        on.replace(b' |E 0,100,0,0:',b' |E 0,0,0,0:',1),
        on.replace(b' 3,0,0,0:',b' 4,0,0,0:',1),
        on.replace(b' 10,5,0,0:',b' 10,4,0,0:',1),
        on.replace(b' 12,2,0,7:3c75726e3a623e',b' 12,3,0,7:3c75726e3a623e',1),
        on.replace(b' 1,0,0,0:',b'',1),
        on.replace(b' |NE 0,501,0,0:',b' |NE 0,100,0,0:',1),
        on.replace(b' 17,1,0,0: 2,1,0,7:',b' 17,1,0,0: 5,0,0,0: 6,0,0,0: 2,1,0,7:',1)]
    for bad in mutants:
        need(bad!=on,'nontrivial route mutant')
        try:verify_receiver(receiver,bad,b'',1)
        except (ValueError,UnicodeError):continue
        raise AssertionError('mutated causal route accepted')
    lines=packets[1].splitlines(keepends=True)
    # Fallback reset evidence can vary by implementation, but the matched
    # actual pair must agree; a plausible changed standalone receipt is not a paired PASS.
    parts=lines[8].split(b' ',36);parts[18]=str(int(parts[18])+1).encode()
    altered=b''.join(lines[:8]+[b' '.join(parts)]+lines[9:])
    verify_receiver(receiver,altered,b'',1)
    try:paired_receiver(receiver,packets[0],altered)
    except ValueError:pass
    else:raise AssertionError('changed fallback pair accepted')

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
    need(i==len(raw) and symbols and len(out)==22,'closed archive')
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
    need(observed==[shlex.join(q) for q in commands] and len(observed)==26,'exact 26 recorded commands once in order')

def source_receipt(project,dirs):
    payload=b''.join(('100644 '+project[p]+'\t'+p+'\0').encode() for p in sorted(project))
    return {'leaves':len(project),'dirs':len(dirs),'digest':sha(payload)}
def static_context(repo,m,head,work,output):
    # Independent current checked-out Git identity, never derived from packet.
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    original,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(len(original)==1500 and len(dirs)==54 and all(original[p['path']]==p['new_blob'] for p in PINS['product']),'exact current clean source inventory')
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
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_DIAGNOSTIC_CPPR_FOCUSED=1','-O3','-DNDEBUG','-std=c++20']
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
    need(canon(role['recipes'])==canon(commands) and len(commands)==26,'exact independently reconstructed argv')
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
    need(type(files) is dict and set(files)==want and all(type(b) is bytes for b in files.values()),'closed exact raw 84/85 member set')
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
        need(set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='focused' and type(role['mode']) is int and role['mode']==mode and set(role['objects'])==set(CORE_NAMES) and len(role['recipes'])==26,'exact role static inventory')
        need(canon(role['binary'])==canon(exact_binary) and canon(role['archive'])==canon(archive) and canon({k:role['entry'][k] for k in ('bytes','sha256')})==canon(entry),'exact role raw binary/archive/helper pins')
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==23 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform all23 role/hook defines')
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
    need(canon(a['clean_source'])==canon(b['clean_source']) and type(a['clean_source']['leaves']) is type(a['clean_source']['dirs']) is int and a['clean_source']['leaves']==1500 and a['clean_source']['dirs']==54 and canon(a['source_before'])==canon(a['source_after'])==canon(b['source_before'])==canon(b['source_after']),'exact common clean and hooked source custody')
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
        hook='-DTRIPLEBIT_DIAGNOSTIC_CPPR_FOCUSED=1'
        mutations=[argv+[role_flag],argv+[hook],argv+['-DNDEBUG'],argv+['-DOTHER=1'],argv+['-D'+PINS['macro']+'=0'],
                   [x for x in argv if x!=hook],[x for x in argv if x!='-DNDEBUG'],
                   ['-DTRIPLEBIT_DIAGNOSTIC_CPPR_FOCUSED=0' if x==hook else x for x in argv],
                   ['-DNDEBUG=1' if x=='-DNDEBUG' else x for x in argv]]
        if mode:mutations.append([x for x in argv if x!=role_flag])
        for mutant in mutations:
            try:exact_compile_defines(mutant,mode)
            except ValueError:continue
            raise AssertionError('bad compile defines accepted')
def selftest_all(repo):
    role_dependency_models()
    selftest()
    compile_define_models(repo)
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
    work=runner/'cppr-root-v4-separate-tu-focused-work';out=runner/'cppr-root-v4-separate-tu-focused-correctness'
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
        need(out==runner/'cppr-root-v4-separate-tu-focused-correctness' and not (runner/'cppr-root-v4-separate-tu-focused-work').exists(),'exact current closed output and work absent')
        context=static_context(repo,m,head,runner/'cppr-root-v4-separate-tu-focused-work',out)
        validate_receipts(collect(out,True,True),receiver,True,context)
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
