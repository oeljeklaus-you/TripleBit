"""Synthetic exact no-op focused correctness only. Fixed roles and source, no benchmark."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/siga-eager-separate-tu-focused-20270102\",\"folder\":\".github/benchmarks/siga-eager-focused\",\"workflow\":\".github/workflows/siga-eager-separate-tu-focused.yml\",\"compiler_path\":\".github/benchmarks/siga-eager-focused/compile.py\",\"helper_path\":\"tests/siga_eager_focused.cpp\",\"receiver_path\":\".github/benchmarks/siga-eager-focused/receiver.py\",\"adapter\":\".github/benchmarks/siga-eager-focused/focused.py\",\"overlay_path\":\".github/benchmarks/siga-eager-focused/DIAGNOSTIC-ONLY-EDITS.json\",\"macro\":\"TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS\",\"product\":[{\"path\":\"src/storage/graph.hpp\",\"status\":\"M\",\"old_blob\":\"597cec6b4f2e830e7920150bee26806b444e2dd9\",\"new_blob\":\"35aa2ccd9c2bd76144112eb1beee0d8e8115b778\",\"old_sha256\":\"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c\",\"new_sha256\":\"d187e0c068d810a8c78fc6a973a84ffe9371589b258f70e1eb1e59b329714e3b\"},{\"path\":\"src/storage/snapshot.cpp\",\"status\":\"M\",\"old_blob\":\"fc8329302a1c93db32e651ebcd4153dcadd6b75b\",\"new_blob\":\"ab92c8e7c795fd667c4e9debae8d0af823886dbc\",\"old_sha256\":\"3aa0eb6106861dce613b93e5c7b69165634447b9966fd994439815e16be4d8ac\",\"new_sha256\":\"0b6d0a72495668197ba0af90864a8f52205bbb76fe36f88e4ffe445a76ca1da6\"},{\"path\":\"src/storage/memory_session.hpp\",\"status\":\"M\",\"old_blob\":\"737b1a4e8b785c4593fdc9994386dd67ab719414\",\"new_blob\":\"c970f6ef30349f09b2b1b5cfd59afefc6b50f0ce\",\"old_sha256\":\"5cdbff6e9780dbd922fadeacef0d246aaf1dd606154f8640f83bd8d45281f71a\",\"new_sha256\":\"87bba88969c104b97977da6d210028abf27d94c824f45a415c97d1aa18c72499\"},{\"path\":\"src/storage/siga_private.cpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"65c1190bba17b18fcce5114c64ac78c30cd3279c\",\"old_sha256\":null,\"new_sha256\":\"ab6d8eb6cc91f809650439ba555b33a988b5eb43683d955bc1a6ce328a55e197\"},{\"path\":\"CMakeLists.txt\",\"status\":\"M\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"3036e72eb92332561297687d1a5f507563e6ac3c\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"6dff237f5eaf4dc1bfb6925a7abe9e6f06202e7ff8149f38d814ad267f5fa71a\"},{\"path\":\"Makefile\",\"status\":\"M\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"cacf1b304c29a3412fa77ad8c8d3ee524db46ff6\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"25857d0c98f921807418bcb37128eafd22028e4f848105782a91fed8bbc30f57\"}],\"hooked\":[{\"path\":\"include/triplebit.hpp\",\"blob\":\"66fba620574a905be0ecbc9986ca8c62ca5384eb\"},{\"path\":\"src/storage/graph.hpp\",\"blob\":\"4d8f326cd6ec3692e7ab432681fca4734ce095b8\"},{\"path\":\"src/storage/storage.cpp\",\"blob\":\"074e6e654db460aa0f406592b4170d05d07c98a6\"},{\"path\":\"src/storage/snapshot.cpp\",\"blob\":\"065056a6cb956b9996f3070a99968ccc79913f43\"},{\"path\":\"src/storage/siga_private.cpp\",\"blob\":\"89471c6706c3f9cb19b6b3db21a174880c5f6c67\"}],\"compiler_source\":{\"bytes\":15588,\"sha256\":\"7c4bb5f3ad7f7d20a33d234b28c0e7dca69ac2520dcea716b16681c36249e4d6\"},\"helper_source\":{\"bytes\":53012,\"sha256\":\"14800fa613707dc7e3141387a2d3bd06af66c4b85f3acc16ca9f53df18725700\"},\"receiver_source\":{\"bytes\":47750,\"sha256\":\"55c9c7f0dbbead0180fd1bdb5b2b1c25d16efd4a1aab7c02c34efcf8d6f322a1\"},\"overlay_source\":{\"bytes\":22786,\"sha256\":\"ca1a047e0834b4e9873c09e5b258069411067004f8ea41227a073056c7d752ad\"},\"fixture_files\":[{\"path\":\"src/storage/siga_eager_test.hpp\",\"bytes\":8601,\"sha256\":\"e74cf70df68916f3d32e642ce4166ca53b9447130f1859244a9c22fc0b762a03\"}]}")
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
    need(set(paths)=={'A\t'+p for p in additions}|{p['status']+'\t'+p['path'] for p in PINS['product']} and len(paths)==13 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact five modified one added product plus seven validation additions')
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
            need(sha(old)==product['old_sha256'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact old modified product')
        else:
            need(product['status']=='A' and product['old_blob'] is product['old_sha256'] is None and not git(repo,'ls-tree','-r',BASE,'--',product['path']),'exact add-only product source')
        need(b'TRIPLEBIT_TEST_SIGA_EAGER' not in candidate and b'siga_eager_test' not in candidate,'test witness never in product')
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
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/siga_private.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_SIGA_EAGER=1','-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/hook/NDEBUG defines')
    return True

PRIOR_OWNER=json.loads("{\"src/query/algebra.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/common/external_sort.hpp\",\"src/query/algebra.cpp\",\"src/query/algebra.hpp\",\"src/query/blank_scope.hpp\",\"src/query/constant_lookup.hpp\",\"src/query/parallel/parallel_scan.hpp\",\"src/query/parallel/query_workers.hpp\",\"src/query/profile_clock.hpp\",\"src/query/query_functions.hpp\",\"src/rdf/rdf_value.hpp\",\"src/sparql/aggregate_exists.hpp\",\"src/sparql/group_key_exists.hpp\",\"src/sparql/grouped_exists.hpp\",\"src/sparql/iri_reference.hpp\",\"src/sparql/names.hpp\",\"src/sparql/triple_template.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/graph.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/recovery_test.hpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":373,\"system_sha\":\"cf43b0327fb223b6264538dba58efa0c0eac6bf90723c6de1ada93d39ba808b2\"},\"src/query/execution.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/common/external_sort.hpp\",\"src/query/algebra.hpp\",\"src/query/blank_scope.hpp\",\"src/query/constant_lookup.hpp\",\"src/query/dataset_merge.hpp\",\"src/query/execution.cpp\",\"src/query/parallel/parallel_scan.hpp\",\"src/query/parallel/query_workers.hpp\",\"src/query/profile_clock.hpp\",\"src/rdf/rdf_value.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/graph.hpp\",\"src/storage/ordered_probe_test.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/recovery_test.hpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":370,\"system_sha\":\"685e9d9222898ccaafeaf0fddfecba15876f69370e0bf7123d1c655a4b238630\"},\"src/query/explore.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/query/explore.cpp\",\"src/query/path_test.hpp\",\"src/query/rank_test.hpp\",\"src/rdf/rdf_value.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/graph.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":329,\"system_sha\":\"803d266023ce719b355a05c4f89e9b646db8ae9c5dc65f7893e5bb261aed34a6\"},\"src/query/parallel/parallel_scan.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/query/parallel/parallel_scan.cpp\",\"src/query/parallel/parallel_scan.hpp\",\"src/query/parallel/query_workers.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/graph.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":326,\"system_sha\":\"bfee0cc6dfaa1aa8fdb70c48c9dbb6178cee04fa326ace2e3d2196ef36a8342d\"},\"src/query/parallel/query_workers.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/query/parallel/query_workers.cpp\",\"src/query/parallel/query_workers.hpp\"],\"system_count\":328,\"system_sha\":\"8783efae51f3dd21adc1f3f27239e2efd444fc7a6d74ea5ba2c89cbbd84e7c42\"},\"src/rdf/digest.cpp\":{\"repo\":[\"src/rdf/digest.cpp\",\"src/rdf/rdf_value.hpp\"],\"system_count\":298,\"system_sha\":\"854b72aeff11717aca3fd9fd7f5ef62a54ecb7e9accae13deaceef206ce2c152\"},\"src/rdf/rdf_value.cpp\":{\"repo\":[\"src/rdf/rdf_value.cpp\",\"src/rdf/rdf_value.hpp\",\"src/rdf/unicode_case_data.hpp\"],\"system_count\":315,\"system_sha\":\"36b5d00ace97bd4050fdcfb126c6aea8c8127dec8b4387da7e524b9717c360bb\"},\"src/rdf/regex.cpp\":{\"repo\":[\"src/rdf/rdf_value.hpp\",\"src/rdf/regex.cpp\"],\"system_count\":266,\"system_sha\":\"8c164b2273904ef990f52903f9722a5fc2d6058433ae4fded92742c41e7906d8\"},\"src/rdf/shacl.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/rdf/rdf_value.hpp\",\"src/rdf/shacl.cpp\",\"src/storage/recovery_test.hpp\"],\"system_count\":348,\"system_sha\":\"8975de1e8d7435a8c7b4ed2330b984a70641f77862c87c1b2a91930a7f6bcc01\"},\"src/retrieval/hybrid.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"include/triplebit_search.hpp\",\"src/rdf/rdf_value.hpp\",\"src/retrieval/hybrid.cpp\",\"src/retrieval/index_file.hpp\"],\"system_count\":338,\"system_sha\":\"f775d533e72dbc7777aa4cdacb6e77507b65678512b9a891f14f7bd0d2159410\"},\"src/retrieval/text.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"include/triplebit_search.hpp\",\"src/rdf/rdf_value.hpp\",\"src/retrieval/index_file.hpp\",\"src/retrieval/text.cpp\"],\"system_count\":362,\"system_sha\":\"98be9292bf4d20b43e02ac8f0527bc48b9a378e8e291ab840b9c100e4fae4c8e\"},\"src/retrieval/vector.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"include/triplebit_search.hpp\",\"src/rdf/rdf_value.hpp\",\"src/retrieval/index_file.hpp\",\"src/retrieval/vector.cpp\"],\"system_count\":369,\"system_sha\":\"a9613691bcf514cee111565b7ff8ee40173396d8ebee85b4d04f718a2cc68067\"},\"src/sparql/sparql_update.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/query/blank_scope.hpp\",\"src/rdf/rdf_value.hpp\",\"src/sparql/sparql_update.cpp\",\"src/sparql/syntax.hpp\",\"src/sparql/triple_template.hpp\"],\"system_count\":352,\"system_sha\":\"63b8ce62ca35ea1653974e7d0485554f7816858937bcbedb314d0ec4b413f630\"},\"src/sparql/syntax.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/rdf/rdf_value.hpp\",\"src/sparql/aggregate_exists.hpp\",\"src/sparql/group_key_exists.hpp\",\"src/sparql/grouped_exists.hpp\",\"src/sparql/iri_reference.hpp\",\"src/sparql/names.hpp\",\"src/sparql/syntax.cpp\",\"src/sparql/syntax.hpp\"],\"system_count\":326,\"system_sha\":\"7a64f80cc67eb278773272c99704371240dd04ffb5e923494d03eaa64a5cda50\"},\"src/storage/dataset_backup.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/storage/dataset_backup.cpp\",\"src/storage/dataset_backup.hpp\",\"src/storage/recovery_test.hpp\"],\"system_count\":341,\"system_sha\":\"af27a1105c83b527c85eedf14eaadb9c2493d117eb93629e9b0da027522c3969\"},\"src/storage/dataset_vacuum.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/rdf/rdf_value.hpp\",\"src/retrieval/index_file.hpp\",\"src/storage/catalog_identity.hpp\",\"src/storage/dataset_vacuum.cpp\",\"src/storage/dataset_vacuum.hpp\",\"src/storage/receipt_archive.hpp\",\"src/storage/receipt_page.hpp\",\"src/storage/recovery_test.hpp\"],\"system_count\":358,\"system_sha\":\"3f7a07923bc3bb0d3f14fe498ef871ef88e56ca8eaa47729c8a8a8a52810a9b2\"},\"src/storage/scan.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/disk.hpp\",\"src/storage/graph.hpp\",\"src/storage/ordered_probe_test.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/recovery_test.hpp\",\"src/storage/scan.cpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":323,\"system_sha\":\"3ce81245108571199ec55fdd84575a0319a46e2cdfb2cf5a0b1bf4f9c31dee26\"},\"src/storage/snapshot.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/common/external_sort.hpp\",\"src/query/algebra.hpp\",\"src/rdf/rdf_value.hpp\",\"src/retrieval/index_file.hpp\",\"src/sparql/iri_reference.hpp\",\"src/sparql/syntax.hpp\",\"src/storage/catalog_identity.hpp\",\"src/storage/checkpoint_diagnostic.hpp\",\"src/storage/checkpoint_order.hpp\",\"src/storage/checksum.hpp\",\"src/storage/dataset_backup.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/dataset_vacuum.hpp\",\"src/storage/disk.hpp\",\"src/storage/graph.hpp\",\"src/storage/managed_write_probe.hpp\",\"src/storage/memory_session.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/receipt_archive.hpp\",\"src/storage/receipt_page.hpp\",\"src/storage/recovery_test.hpp\",\"src/storage/replay_term_cache.hpp\",\"src/storage/siga_eager_test.hpp\",\"src/storage/snapshot.cpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":422,\"system_sha\":\"c724720a95c4ac27ee059dbf9784c063bbf8eca095cc486321bc840bd447d83f\"},\"src/storage/storage.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/rdf/rdf_value.hpp\",\"src/sparql/syntax.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/disk.hpp\",\"src/storage/graph.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/recovery_test.hpp\",\"src/storage/siga_eager_test.hpp\",\"src/storage/storage.cpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":355,\"system_sha\":\"ad609bb5443b5a6d058fc1af230954fc65ceed6fabec3736aaba6ff9345fa020\"},\"src/storage/wal_changes.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/storage/scratch_index_file.hpp\",\"src/storage/wal_changes.cpp\",\"src/storage/wal_changes.hpp\"],\"system_count\":319,\"system_sha\":\"9376119e06076c594e5fa9b6012dafd88674637571844805fac5fc8a73f22abc\"},\"src/storage/wal_dictionary.cpp\":{\"repo\":[\"include/triplebit.hpp\",\"src/storage/scratch_index_file.hpp\",\"src/storage/wal_dictionary.cpp\",\"src/storage/wal_dictionary.hpp\"],\"system_count\":328,\"system_sha\":\"fea3490da5d55fe299cafdc8c4d003b4880a89d1a5547078866db5703309de0f\"}}")
PRIOR_ENTRY=json.loads("{\"repo\":[\"include/triplebit.hpp\",\"src/sparql/syntax.hpp\",\"src/storage/dataset_blanks.hpp\",\"src/storage/graph.hpp\",\"src/storage/memory_session.hpp\",\"src/storage/overlay_estimates.hpp\",\"src/storage/siga_eager_test.hpp\",\"src/storage/wal_changes.hpp\",\"src/storage/wal_dictionary.hpp\",\"tests/siga_eager_focused.cpp\"],\"system_count\":325,\"system_sha\":\"0ebc95ef179ced1eb3548c2c9c0933fb2a2e0fe093506dca73d0ba4966a51104\"}")
NEW_TU='src/storage/siga_private.cpp'
NEW_ON_REPO=set(["include/triplebit.hpp","src/rdf/rdf_value.hpp","src/sparql/syntax.hpp","src/storage/dataset_blanks.hpp","src/storage/disk.hpp","src/storage/graph.hpp","src/storage/memory_session.hpp","src/storage/overlay_estimates.hpp","src/storage/siga_eager_test.hpp","src/storage/siga_private.cpp","src/storage/wal_changes.hpp","src/storage/wal_dictionary.hpp"])
NEW_REQUIRED_SYSTEM=json.loads("{\"/usr/include/c++/13/algorithm\":\"c55611e1e22ff59834014a94a865102fd12d3251d6f7a2eee55a0ed7bcc258a7\",\"/usr/include/c++/13/array\":\"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d\",\"/usr/include/c++/13/istream\":\"967046c35d3bc009134bb4477778f17c393b1141dc3f50af29d734b09865eed6\",\"/usr/include/c++/13/iterator\":\"7356d5f20f1980a9fde42450d24cc5435fd7c8f581667ff400a3244b191bb3e1\",\"/usr/include/c++/13/limits\":\"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df\",\"/usr/include/c++/13/memory\":\"93943eb058c562e866e779778b3f58c311d85314cd7af857f641ffb0c01e2948\",\"/usr/include/c++/13/ostream\":\"83092f0ece9d62e45d1757034603e151684c42b26faaff356e1ab196df702460\",\"/usr/include/c++/13/stdexcept\":\"cb5eef895abb12dea1c4e9bea24cbad86a5ec92a1f952e21f0c30da9e7a88b74\",\"/usr/include/c++/13/string_view\":\"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247\",\"/usr/include/c++/13/utility\":\"b2a30facf387563d902da5fe6a54838055b7d2123185091be2e8446371f0d032\",\"/usr/include/c++/13/map\":\"a4106bf3312db9f83943e2cd5b9a292e3f43355e2237485962a91d71e832390e\",\"/usr/include/c++/13/new\":\"152cb4e978947f907e1c4138edfa8bb02d29395a0f2764803ca54ae071b7b458\",\"/usr/include/c++/13/set\":\"07a3012e161f1f98e2ea1e1c9645a31cfaf0bfe032457adeb9ab5a9f923144b6\",\"/usr/include/c++/13/stop_token\":\"22eff2280e653cf213ef5b7e8222c76ad2345e8c103aa8771240e4881e2483ac\",\"/usr/include/c++/13/string\":\"1dabfff262a0c2b5cc1718647bb5e497dac537e040b973f20613f8dec69812b6\",\"/usr/include/c++/13/vector\":\"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56\"}")
IMPLICIT_SYSTEM={'/usr/include/stdc-predef.h':'8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15'}
def role_dependencies(a,b):
    def typed(x):
        need(type(x) is dict and set(x)=={'repo','system','sha256'} and type(x['repo']) is type(x['system']) is dict and re.fullmatch('[0-9a-f]{64}',x['sha256']),'typed role dependency')
    def old_shape(x,p):
        need(set(x['repo'])==set(p['repo']) and len(x['system'])==p['system_count'] and sha(canon(x['system']))==p['system_sha'],'exact previous focused owner project/system closure')
    def subset(s,t):return s.keys()<=t.keys() and all(t[k]==v for k,v in s.items())
    old_union={}
    for owner in CORE_NAMES:
        x,y=(a['objects'][owner]['dependencies'],b['objects'][owner]['dependencies']);typed(x);typed(y)
        if owner==NEW_TU:continue
        need(canon(x)==canon(y),'exact same previous owner dependency role')
        old_shape(x,PRIOR_OWNER[owner])
        for path,pin in x['system'].items():
            need(path not in old_union or old_union[path]==pin,'exact consistent prior system union')
            old_union[path]=pin
    x,y=a['entry']['dependencies'],b['entry']['dependencies'];typed(x);typed(y)
    need(canon(x)==canon(y),'same exact helper dependencies');old_shape(x,PRIOR_ENTRY)
    for path,pin in x['system'].items():
        need(path not in old_union or old_union[path]==pin,'exact consistent helper system union')
        old_union[path]=pin
    need(len(old_union)==446,'exact previous 446 system union')
    x,y=a['objects'][NEW_TU]['dependencies'],b['objects'][NEW_TU]['dependencies']
    need(set(x['repo'])=={NEW_TU} and x['system']==IMPLICIT_SYSTEM and set(y['repo'])==NEW_ON_REPO and subset(x['repo'],y['repo']) and subset(x['system'],y['system']) and subset(NEW_REQUIRED_SYSTEM,y['system']) and subset(y['system'],old_union) and x['sha256']!=y['sha256'],'exact OFF empty and ON recursive project plus previously known live system closure')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need(set(changed)=={'src/storage/siga_private.cpp','src/storage/snapshot.cpp'} and set(changed)<=allowed,'exact private storage TU and snapshot-only core role delta')
    return same,changed
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==22,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact clean and hooked source')
    need(a['clean_source']['leaves']==1499 and a['clean_source']['dirs']==54,'exact source inventory')
    same,changed=role_delta(a,b)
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
    return load_module(repo/PINS['receiver_path'],name)
def verify_receiver(receiver,raw,stderr,mode):
    need(type(stderr) is bytes and stderr==b'' and type(mode) is int and mode in (0,1),'exact empty stderr and role')
    need(type(raw) is bytes and 0<len(raw)<=CAP,'raw member cap')
    label='ON' if mode else 'OFF'
    result=receiver.parse(raw,label)
    need(type(result) is list and len(result)==39 and sum(len(x['events']) for x in result)==69,'exact 39-case plus 14×8 eager focused witness')
    return {'cases':39,'events_per_role':69,'qualification_cases':14,'qualification_states':112,'qualification_precancels':28,'mode':label,'raw_sha256':sha(raw),'native_performance':False}
def paired_receiver(receiver,off,on):
    a=verify_receiver(receiver,off,b'',0);b=verify_receiver(receiver,on,b'',1)
    pair=receiver.pair(off,on)
    need(type(pair) is dict and set(pair)=={'cases','native_performance','rows','candidate_rows','observed_events_per_role'} and pair['cases']==39 and pair['native_performance'] is False and pair['observed_events_per_role']==69 and len(pair['rows'])==len(pair['candidate_rows'])==39,'exact paired 78 direct plus 28 fixed eager witness')
    return {'cases':39,'events_per_role':69,'qualification_cases':14,'qualification_states_per_role':112,'qualification_precancels_per_role':28,'native_performance':False,'off':a,'on':b}
def receiver_models(receiver):
    evidence=receiver.selftest()
    need(evidence=={'off_bytes':13346,'on_bytes':13313,'rejected':1555,'events':69},'exact pure modeled eager wire')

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
    need(len(original)==1499 and len(dirs)==54 and all(original[p['path']]==p['new_blob'] for p in PINS['product']),'exact current clean source inventory')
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
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_SIGA_EAGER=1','-O3','-DNDEBUG','-std=c++20']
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
    need(canon(a['clean_source'])==canon(b['clean_source']) and type(a['clean_source']['leaves']) is type(a['clean_source']['dirs']) is int and a['clean_source']['leaves']==1499 and a['clean_source']['dirs']==54 and canon(a['source_before'])==canon(a['source_after'])==canon(b['source_before'])==canon(b['source_after']),'exact common clean and hooked source custody')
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
        hook='-DTRIPLEBIT_TEST_SIGA_EAGER=1'
        mutations=[argv+[role_flag],argv+[hook],argv+['-DNDEBUG'],argv+['-DOTHER=1'],argv+['-D'+PINS['macro']+'=0'],
                   [x for x in argv if x!=hook],[x for x in argv if x!='-DNDEBUG'],
                   ['-DTRIPLEBIT_TEST_SIGA_EAGER=0' if x==hook else x for x in argv],
                   ['-DNDEBUG=1' if x=='-DNDEBUG' else x for x in argv]]
        if mode:mutations.append([x for x in argv if x!=role_flag])
        for mutant in mutations:
            try:exact_compile_defines(mutant,mode)
            except ValueError:continue
            raise AssertionError('bad compile defines accepted')
def selftest_all(repo):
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
    work=runner/'siga-eager-focused-work';out=runner/'siga-eager-focused-correctness'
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
        need(out==runner/'siga-eager-focused-correctness' and not (runner/'siga-eager-focused-work').exists(),'exact current closed output and work absent')
        context=static_context(repo,m,head,runner/'siga-eager-focused-work',out)
        validate_receipts(collect(out,True,True),receiver,True,context)
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
