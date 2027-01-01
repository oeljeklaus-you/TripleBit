"""Synthetic exact no-op focused correctness only. Fixed roles and source, no benchmark."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/wpr-seed-score-focused-v4-construct-template-20270102\",\"folder\":\".github/benchmarks/seed-score-focused\",\"workflow\":\".github/workflows/wpr-seed-score-focused.yml\",\"compiler_path\":\".github/benchmarks/seed-score-focused/compile.py\",\"helper_path\":\".github/benchmarks/seed-score-focused/focus.cpp\",\"receiver_path\":\".github/benchmarks/seed-score-focused/receive.py\",\"adapter\":\".github/benchmarks/seed-score-focused/focused.py\",\"overlay_path\":\".github/benchmarks/seed-score-focused/DIAGNOSTIC-ONLY-EDITS.json\",\"macro\":\"TRIPLEBIT_EXPERIMENT_SEED_SCORE_ONLY\",\"product\":[{\"path\":\"src/query/execution.cpp\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"f49ea9babf82cbeb994de286d8156906861c1d75\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"6a60bc305a91c1974e536fd510de898ed618a58771021aef7b068f48e6afd0ca\"}],\"hooked\":[{\"path\":\"src/query/execution.cpp\",\"blob\":\"664ca847e1d962ed75169e7dc63d158c355a51cf\"},{\"path\":\"include/triplebit.hpp\",\"blob\":\"4dedc0d694677932234e4cf3ecd182a111ccaf55\"},{\"path\":\"src/storage/graph.hpp\",\"blob\":\"76d382a959f7247cc5e9529248fd164fe8df4554\"}],\"compiler_source\":{\"bytes\":14831,\"sha256\":\"93703ee949f5ab203a318bf23aab47e48434a4558a286f9bb7e54b26503cc5c3\"},\"helper_source\":{\"bytes\":13312,\"sha256\":\"a7df738c9f211d6ac6a8de8baeab744f51a9779977a729e95c8db2bf0eeb913e\"},\"receiver_source\":{\"bytes\":7407,\"sha256\":\"eb2943ea99be75389b0debad4528145678ea1843a47f650fe664b7b8fb326c0a\"},\"overlay_source\":{\"bytes\":6103,\"sha256\":\"0f2d86909bdfeb7dfdbe9fcc60171f04fadd1892aa3a5f6914b51dc37638a660\"},\"fixture_files\":[{\"path\":\".github/benchmarks/seed-score-focused/EXPECTED-CASES.json\",\"bytes\":22348,\"sha256\":\"77d50bea9ae4f7902c46299108d3e4deccd04d2f00fdbedcaae3eeb2ea9d8e44\"}],\"cert_path\":\".github/benchmarks/seed-score-focused/EXPECTED-CASES.json\",\"cert_source\":{\"bytes\":22348,\"sha256\":\"77d50bea9ae4f7902c46299108d3e4deccd04d2f00fdbedcaae3eeb2ea9d8e44\"}}")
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
    need(set(paths)=={'A\t'+p for p in additions}|{'M\t'+p['path'] for p in PINS['product']} and len(paths)==8 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact one product plus seven validation changes')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for name in ('compiler','helper','receiver','overlay'):
        exact(repo/PINS[name+'_path'],PINS[name+'_source'],2_000_000)
    for spec in PINS['fixture_files']:
        exact(repo/spec['path'],{'bytes':spec['bytes'],'sha256':spec['sha256']},2_000_000)
    for product in PINS['product']:
        candidate=raw(repo/product['path'],2_000_000)
        old=git(repo,'show',BASE+':'+product['path'])
        need(sha(candidate)==product['new_sha256'] and sha(old)==product['old_sha256'],'exact clean product source hashes')
        need(b'TRIPLEBIT_TEST_SEED_SCORE_ONLY' not in candidate and b'seed_score_focus_reset' not in candidate and b'seed_focus.' not in candidate,'test witness never in product')
        need(git(repo,'rev-parse','HEAD:'+product['path']).decode().strip()==product['new_blob'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact clean git blobs')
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
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json'}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_SEED_SCORE_ONLY=1','-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/hook/NDEBUG defines')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need(set(changed)=={'src/query/execution.cpp'} and set(changed)<=allowed,'exact execution-only core role delta')
    return same,changed
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==21,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact clean and hooked source')
    need(a['clean_source']['leaves']==1498 and a['clean_source']['dirs']==54,'exact source inventory')
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper role and equal dependency names')
    for name,rec in records.items():
        need(len(rec['recipes'])==25,'fixed 21 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['mode']) for x in lines),'uniform all22 exact role/hook macros')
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
    receiver.CERT=exact(repo/PINS['cert_path'],PINS['cert_source'],CAP)
    return receiver
def verify_receiver(receiver,raw,stderr,mode):
    need(type(stderr) is bytes and stderr==b'' and type(mode) is int and mode in (0,1),'exact stderr and role')
    result=receiver.parse(raw,receiver.CERT,'on' if mode else 'off')
    need(type(result) is dict and set(result)=={'cases','mode','raw_sha256','performance_claim','observed'} and type(result['cases']) is int and result['cases']==49 and result['mode']==('on' if mode else 'off') and result['performance_claim'] is False and result['raw_sha256']==sha(raw),'exact typed 49-case focused no-file receipt')
    return result
def paired_receiver(receiver,off,on):
    return receiver.paired(verify_receiver(receiver,off,b'',0),verify_receiver(receiver,on,b'',1))
def receiver_models(receiver):
    # Mock packets exercise only pure receiver schema; no native execution.
    res=b'Maximum resident set size (kbytes): 100\nExit status: 0\n'
    def mock(mode):
        label='on' if mode else 'off'
        rows=['SS_START '+label]
        for c in receiver.certificate(receiver.CERT):
            ex=c['exact'] or {}
            joined=ex.get('joined',0)
            removed=c['removed'] if mode else 0
            calls=ex.get('calls',0)
            hub=ex.get('hub',0);stats=ex.get('stats',0)
            if c['no_stats']:calls=0 if mode else 1;hub=stats=1
            count=[calls,ex.get('validation',0),ex.get('topology',0),joined,joined-removed,removed,hub,stats,c['scope'] if mode else 0]
            event=''
            if ex:
                a=c['pair']
                pair=('0,1,1,0x1p+0,0x1p+1,'+('0' if c['name']=='chain2' else '-') if joined else '-,-,-,-,-,-') if not a else f"{a['first']},{a['second']},{a['slot']},0x{a['rows']:x}p+0,0x{a['cost']:x}p+0,-"
                seed=(0 if joined else c['k']) if not a else a['first']
                event=f"P,{c['k']},{ex['strategy']},1,{pair},{seed},0,0,0;"
                if a:event+=f"R,{a['first']};"
            if c['no_stats']:event='P,16,5,1,-,-,-,-,-,-,16,0,0,0;R,0;'
            rows.append('\t'.join(['SS_CASE',c['name'],c['status'],','.join(map(str,count))+'|'+event,str(len(c['rows'])),receiver.wire(c['rows'])]))
        return ('\n'.join(rows+['SS_TERMINAL 49',''])).encode('ascii')
    original_roster=receiver.certificate(receiver.CERT)
    assert len(original_roster)==49 and original_roster[43]['name']=='construct' and original_roster[43]['rows']==[['<urn:ss:v:0>','<urn:ss:p:0>','<urn:ss:v:2>']]
    assert original_roster[48]=={'name':'construct_unbound_template','k':16,'status':'ok','rows':[],'scope':0,'removed':0,'exact':None,'pair':None,'no_stats':False}
    mocks=[mock(mode) for mode in (0,1)]
    assert paired_receiver(receiver,*mocks)['focused_only']
    for mode,raw in enumerate(mocks):
        expected=lambda v:verify_receiver(receiver,v,b'',mode)
        assert check_result(raw,b'',expected,0,res)==100
        lines=raw.splitlines(keepends=True)
        bad=[raw+b'x',raw[:-1],mocks[1-mode],raw.replace(b'SS_TERMINAL 49',b'SS_TERMINAL 48'),raw.replace(b'SS_CASE\tchain16',b'SS_CASE\tchain15',1)]
        fields=lines[1].split(b'\t');mut=fields.copy();mut[3]=b'0,0,0,0,0,0,0,0,0|';bad.append(lines[0]+b'\t'.join(mut)+b''.join(lines[2:]))
        bad.extend(raw.replace(b'\n',sep,1) for sep in (b'\r',b'\r\n',b'\v',b'\f',b'\x1c',b'\x1d',b'\x1e',b'\xc2\x85',b'\xe2\x80\xa8',b'\xe2\x80\xa9'))
        for v in bad:
            try:check_result(v,b'',expected,0,res)
            except ValueError:continue
            raise AssertionError('malformed or wrong-scope raw accepted')
        # First mismatch is still a hard failure and reports only validated synthetic metadata.
        for case_name in ('chain16','identity0','construct','construct_unbound_template'):
            index=next(i for i,line in enumerate(lines) if line.startswith(('SS_CASE\t'+case_name+'\t').encode('ascii')))
            fields=lines[index].rstrip(b'\n').split(b'\t')
            good_count=int(fields[4]);fields[4]=str(good_count+1).encode('ascii')
            altered=lines.copy();altered[index]=b'\t'.join(fields)+b'\n';packet=b''.join(altered)
            expected_error=f"exact row count | mode={'on' if mode else 'off'} case={case_name} expected={good_count} observed={good_count+1} raw_bytes={len(packet)} raw_sha256={sha(packet)}"
            try:check_result(packet,b'',expected,0,res)
            except receiver.RowCountMismatch as exc:assert str(exc)==expected_error
            else:raise AssertionError('wrong exact row count accepted')
        for wrong in (False,True,float(mode),2):
            try:verify_receiver(receiver,raw,b'',wrong)
            except ValueError:continue
            raise AssertionError('wrong typed role')
    # Native 80-bit hex neighbors are distinct even when rounded binary64 agrees.
    from fractions import Fraction
    assert receiver.uint('0')==0 and receiver.uint('18446744073709551615')==(1<<64)-1
    for value in ('18446744073709551616','99999999999999999999','100000000000000000000','01','+1','-1','1.0','',False,None):
        try:receiver.uint(value)
        except ValueError:continue
        raise AssertionError('noncanonical or overflowing uint accepted')
    expected_hex={'0x0p+0':Fraction(0),'0x8p-3':Fraction(1),'0xap-2':Fraction(5,2),
        '0x1.000000000000001p+0':Fraction((1<<60)+1,1<<60),
        '0xf.fffffffffffffffp+16380':Fraction(((1<<64)-1)<<16320,1),
        '0x0.000000000000001p-16385':Fraction(1,1<<16445)}
    for value,want in expected_hex.items():assert receiver.number(value)==want
    for value in ('-0x0p+0','-0x1p+0','0X1p+0','0x01p+0','0x1.0p+0','0x1.p+0','0x1p0','0x1p+00','0x1p-0',
                  '0x0p-3','0x1p+16384','0x1p-16446','0xfp+16383','0x1.0000000000000001p+0','0x1.1p-16445','nan','inf','0x1p+999999','0x1p+1x','',False,None):
        try:receiver.number(value)
        except ValueError:continue
        raise AssertionError('noncanonical, overflowing, underflowing or invalid hex accepted')
    for role,raw in enumerate(mocks):
        expected=lambda v:verify_receiver(receiver,v,b'',role)
        lines=raw.splitlines(keepends=True); fields=lines[1].rstrip(b'\n').split(b'\t')
        c,e=fields[3].split(b'|',1)
        # The first planner event's exact rows/cost are 1/2; use the same
        # false neighbors in both roles, not a mere cross-role mismatch.
        es=e.split(b';'); p=es[0].split(b',')
        assert p[7:9]==[b'0x1p+0',b'0x2p+0']
        for idx,new in ((7,b'0x1.000000000000001p+0'),(8,b'0x2.000000000000001p+0'),(13,b'18446744073709551616'),(13,b'99999999999999999999')):
            m=p.copy();m[idx]=new
            events=es.copy();events[0]=b','.join(m)
            line=fields.copy();line[3]=c+b'|'+b';'.join(events)
            bad=lines.copy();bad[1]=b'\t'.join(line)+b'\n'
            try:expected(b''.join(bad))
            except ValueError:continue
            raise AssertionError('same wrong native score or unsigned wire accepted')
        # These are non-pinned generic pair controls; parity alone would
        # accept the same impossible seed / cost / route in both roles.
        for name,idx,new in ((b'dense_decoy16',10,b'1'),(b'dense_decoy16',8,b'0x0p+0'),
                             (b'dense_decoy16',9,b'1'),(b'dense_decoy16',4,b'32'),
                             (b'chain2',9,b'1')):
            key=next(j for j,line in enumerate(lines) if line.startswith(b'SS_CASE\t'+name+b'\t'))
            field=lines[key].rstrip(b'\n').split(b'\t');c,e=field[3].split(b'|',1)
            es=e.split(b';');p=es[0].split(b',');p[idx]=new;es[0]=b','.join(p)
            field[3]=c+b'|'+b';'.join(es);bad=lines.copy();bad[key]=b'\t'.join(field)+b'\n'
            try:expected(b''.join(bad))
            except ValueError:continue
            raise AssertionError('same impossible generic pair or K2 route accepted')
        bad=raw.replace(b'P,16,5,1,-,-,-,-,-,-,16,0,0,0;R,0;',b'P,16,5,1,-,-,-,-,-,-,16,0,0,0;R,1;',1)
        assert bad!=raw
        try:expected(bad)
        except ValueError:pass
        else:raise AssertionError('wrong no-stats root accepted')
    # A legitimate order permutation preserves this role's exact row bag but must fail cross-role.
    lines=mocks[1].splitlines(keepends=True)
    idx=next(i for i,line in enumerate(lines) if line.startswith(b'SS_CASE\tmultitrack16\t'))
    fields=lines[idx].rstrip(b'\n').split(b'\t'); rows=re.findall(rb'\[[0-9a-f,]*\]',fields[5]);assert len(rows)==2 and rows[0]!=rows[1]
    fields[5]=b''.join(reversed(rows));lines[idx]=b'\t'.join(fields)+b'\n';permuted=b''.join(lines)
    assert verify_receiver(receiver,permuted,b'',1)['cases']==49
    try:paired_receiver(receiver,mocks[0],permuted)
    except ValueError:pass
    else:raise AssertionError('valid row bag with different callback order accepted')
    # Each mutant is individually valid except for the pair's exact shared trace.
    a,b=[verify_receiver(receiver,v,b'',i) for i,v in enumerate(mocks)]
    import copy
    for field,value in [('events','P,2,5,1,-,-,-,-,-,-,2,0,0,0;'),('rows_wire','[]')]:
        mutant=copy.deepcopy(b);mutant['observed'][0][field]=value
        try:receiver.paired(a,mutant)
        except ValueError:continue
        raise AssertionError('cross-role mismatch accepted')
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
    need(i==len(raw) and symbols and len(out)==21,'closed archive')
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
    need(observed==[shlex.join(q) for q in commands] and len(observed)==25,'exact 25 recorded commands once in order')

def source_receipt(project,dirs):
    payload=b''.join(('100644 '+project[p]+'\t'+p+'\0').encode() for p in sorted(project))
    return {'leaves':len(project),'dirs':len(dirs),'digest':sha(payload)}
def static_context(repo,m,head,work,output):
    # Independent current checked-out Git identity, never derived from packet.
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    original,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(len(original)==1498 and len(dirs)==54 and all(original[p['path']]==p['new_blob'] for p in PINS['product']),'exact current clean source inventory')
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
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DTRIPLEBIT_TEST_SEED_SCORE_ONLY=1','-O3','-DNDEBUG','-std=c++20']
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
    need(canon(role['recipes'])==canon(commands) and len(commands)==25,'exact independently reconstructed argv')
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
    need(type(files) is dict and set(files)==want and all(type(b) is bytes for b in files.values()),'closed exact raw 82/83 member set')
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
        need(set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='focused' and type(role['mode']) is int and role['mode']==mode and set(role['objects'])==set(CORE_NAMES) and len(role['recipes'])==25,'exact role static inventory')
        need(canon(role['binary'])==canon(exact_binary) and canon(role['archive'])==canon(archive) and canon({k:role['entry'][k] for k in ('bytes','sha256')})==canon(entry),'exact role raw binary/archive/helper pins')
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==22 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform all22 role/hook defines')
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
    need(all(canon(a['objects'][p]['dependencies'])==canon(b['objects'][p]['dependencies']) for p in CORE_NAMES),'exact same core dependency receipts')
    need(canon(a['clean_source'])==canon(b['clean_source']) and type(a['clean_source']['leaves']) is type(a['clean_source']['dirs']) is int and a['clean_source']['leaves']==1498 and a['clean_source']['dirs']==54 and canon(a['source_before'])==canon(a['source_after'])==canon(b['source_before'])==canon(b['source_after']),'exact common clean and hooked source custody')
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
        hook='-DTRIPLEBIT_TEST_SEED_SCORE_ONLY=1'
        mutations=[argv+[role_flag],argv+[hook],argv+['-DNDEBUG'],argv+['-DOTHER=1'],argv+['-D'+PINS['macro']+'=0'],
                   [x for x in argv if x!=hook],[x for x in argv if x!='-DNDEBUG'],
                   ['-DTRIPLEBIT_TEST_SEED_SCORE_ONLY=0' if x==hook else x for x in argv],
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
    work=runner/'seed-score-focused-work';out=runner/'seed-score-focused-correctness'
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
        need(all(canon(records['off']['objects'][p]['dependencies'])==canon(records['on']['objects'][p]['dependencies']) for p in CORE_NAMES),'exact same core dependency receipts')
        static_complete=True
        for name in ('off','on'):
            binary=identity['roles'][name]['binary'];staged=work/('focus-'+name)
            staged.write_bytes(exact(compiler_root/name/'focus',binary,m.MEMBER))
            need(stat.S_IMODE(staged.lstat().st_mode)==0o644,'exact copied binary mode')
            try:
                run_role(staged,binary,lambda b,mode=0 if name=='off' else 1:verify_receiver(receiver,b,b'',mode),out/name,m,custody)
            except receiver.RowCountMismatch as exc:
                # Child group already closed. Preserve the first exact packet mismatch
                # in the CI log before private scratch cleanup; never dump row bytes.
                try:print(str(exc),file=sys.stderr,flush=True)
                except OSError:pass # Retain the original failure if the log transport closes.
                raise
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
        need(out==runner/'seed-score-focused-correctness' and not (runner/'seed-score-focused-work').exists(),'exact current closed output and work absent')
        context=static_context(repo,m,head,runner/'seed-score-focused-work',out)
        validate_receipts(collect(out,True,True),receiver,True,context)
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed focused argv')
