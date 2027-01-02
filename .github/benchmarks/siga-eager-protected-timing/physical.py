"""Exact read-only and protected runtime functions selected from TBC independently reviewed qualified controller. No compiler or native entry point."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex,resource,time,signal
from pathlib import Path,PurePosixPath
CAP=65536
STATIC_MEMBER=16*1024*1024
STATIC_TOTAL=32*1024*1024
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
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity '+path)
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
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
    record_json(out/'observed-cgroup.txt',actual_cgroup())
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
def actual_limit_rows(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded complete raw limit receipt')
    lines=raw[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full AS/FSIZE raw cap row')
    return True
def cgroup_receipt(raw):
    return cg_validate_witness(raw)
NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json','scratch-witness.json'}
NATIVE_TOTAL=1024*1024
RUNTIME_TOOLS=('/usr/bin/timeout','/usr/bin/time','/usr/bin/prlimit','/lib64/ld-linux-x86-64.so.2')
def bounded_read(path,cap,optional=False):
    try:
        with Path(path).open('rb') as f:b=f.read(cap+1)
    except FileNotFoundError:
        need(optional,'required host indicator unavailable '+str(path));return 'unavailable'
    need(0<len(b)<=cap,'bounded host indicator')
    return b.decode('ascii','strict')
CG_REQUIRED=('memory.max','cpu.max','pids.max')
CG_KEYS=('memory.max','memory.swap.max','cpu.max','pids.max','cpuset.cpus.effective')
CG_DEPTH=16
CG_ABSENT='absent'
def cg_path(text):
    need(isinstance(text,str) and 0<len(text)<=512 and text.startswith('/') and
         not any(ord(c)<32 or ord(c)==127 for c in text),'bounded canonical cgroup path')
    p=PurePosixPath(text)
    need(str(p)==text and '..' not in p.parts and '.' not in p.parts,'canonical cgroup path')
    return p
def cg_unescape(text):
    # Linux proc mountinfo escapes space, tab, newline and backslash.
    # Control characters in relevant paths remain unsupported, not guessed.
    out='';i=0;mapping={'040':' ','011':'\t','012':'\n','134':'\\'}
    while i<len(text):
        if text[i]=='\\':
            k=text[i+1:i+4];need(k in mapping,'known mountinfo path escape')
            out+=mapping[k];i+=4
        else:out+=text[i];i+=1
    return out
def cg_membership(text):
    rows={};v2=None
    need(isinstance(text,str) and 0<len(text.encode())<=8192 and text.endswith('\n'),'bounded raw proc membership')
    for line in text.splitlines():
        h,cs,path=line.split(':',2)
        need(re.fullmatch(r'0|[1-9][0-9]*',h) is not None and len(line)<=1024,'exact cgroup membership row')
        path=cg_path(path)
        if h=='0':
            need(cs=='' and v2 is None,'one unified membership');v2=(line,path)
        else:
            controllers=cs.split(',')
            need(all(re.fullmatch(r'[a-zA-Z0-9_=.-]+',x) is not None for x in controllers),'bounded controller names')
            for c in controllers:
                need(c not in rows,'unique controller membership');rows[c]=(line,path)
    return v2,rows
def cg_mounts(text):
    need(isinstance(text,str) and 0<len(text.encode())<=65536 and text.endswith('\n'),'bounded raw mountinfo')
    out=[]
    for line in text.splitlines():
        need(line.count(' - ')==1,'exact mountinfo separator')
        before,after=line.split(' - ',1);a=before.split(' ');b=after.split(' ')
        need(len(a)>=6 and len(b)==3,'mountinfo fields')
        if b[0] not in ('cgroup','cgroup2'):continue
        need(len(line)<=1024,'bounded relevant mountinfo row')
        root=cg_path(cg_unescape(a[3]));point=cg_path(cg_unescape(a[4]))
        # Scope only actual standard cgroup filesystem mountpoints. No guess
        # of host/container path, no unverified alternate filesystem.
        need(point==PurePosixPath('/sys/fs/cgroup') or PurePosixPath('/sys/fs/cgroup') in point.parents,'scoped cgroup mount')
        out.append((line,b[0],root,point,set(b[2].split(','))))
    need(out,'actual cgroup mountinfo entries')
    return out
def cg_choose(member,mounts,kind,controller,dir_ok):
    line,path=member;candidates=[]
    for mount in mounts:
        ml,fs,root,point,opts=mount
        if fs!=kind or (kind=='cgroup' and controller not in opts):continue
        if path!=root and root not in path.parents:continue
        leaf=point/path.relative_to(root)
        candidates.append((ml,root,point,leaf))
    need(len(candidates)==1,'one unambiguous actual cgroup mount for '+controller)
    ml,root,point,leaf=candidates[0]
    chain=[leaf]
    while chain[-1]!=point:
        need(len(chain)<CG_DEPTH and point in chain[-1].parents,'bounded cgroup ancestry')
        chain.append(chain[-1].parent)
    need(all(dir_ok(str(p)) for p in chain),'actual canonical cgroup directories')
    return {'membership':line,'mountinfo':ml,'root':str(root),'mount':str(point),'leaf':str(leaf)},chain
def cg_token(v,pattern):
    need(v is not None and isinstance(v,str) and len(v)<=128 and re.fullmatch(pattern,v) is not None,'actual cgroup field token')
    return v
def cg_uint(v,positive=False):
    need(re.fullmatch(r'0|[1-9][0-9]{0,19}',v) is not None,'canonical bounded cgroup integer')
    n=int(v);need(n<=2**64-1 and (not positive or n>0),'bounded cgroup integer');return n
def cg_values(chain,read,field,pattern):
    vals=[]
    for p in chain:
        v=read(str(p/field),128,True)
        vals.append(CG_ABSENT if v is None else cg_token(v,pattern))
    return vals
def cg_limit(vals,required):
    nums=[]
    for v in vals:
        if v==CG_ABSENT:continue
        if v!='max\n':nums.append(cg_uint(v[:-1]))
    if nums:return str(min(nums))+'\n'
    if 'max\n' in vals:return 'max\n'
    need(not required,'required actual cgroup field absent through hierarchy')
    return 'unavailable'
def cg_cpu(vals):
    data=[]
    for v in vals:
        if v==CG_ABSENT:continue
        q,p=v[:-1].split(' ');period=cg_uint(p,True)
        quota=None if q=='max' else cg_uint(q,True)
        data.append((quota,period,v))
    need(data,'required actual CPU quota absent through hierarchy')
    finite=[x for x in data if x[0] is not None]
    if not finite:return data[0][2]
    best=finite[0]
    for x in finite[1:]:
        if x[0]*best[1]<best[0]*x[1]:best=x
    return best[2]
def cg_cpuset(vals):
    for v in vals:
        if v==CG_ABSENT:continue
        prev=-1
        for item in v[:-1].split(','):
            a=item.split('-');need(len(a) in (1,2),'canonical cpuset range')
            lo=cg_uint(a[0]);hi=cg_uint(a[-1]);need(prev<lo<=hi<=2**32-1,'ordered cpuset range');prev=hi
        return v
    return 'unavailable'
def cg_discover(read,dir_ok):
    cgroup=read('/proc/self/cgroup',8192,False);mountinfo=read('/proc/self/mountinfo',65536,False)
    v2,rows=cg_membership(cgroup);mounts=cg_mounts(mountinfo)
    used=set(rows)&{'memory','cpu','pids'}
    normalized={};evidence={'scope':'visible_process_mount_root_ancestry_only','proc_membership_sha256':sha(cgroup.encode()),'proc_mountinfo_sha256':sha(mountinfo.encode()),'hierarchies':{}}
    if not used:
        need(v2 is not None,'required controllers absent or hybrid ambiguity')
        evidence['mode']='v2'
        source,chain=cg_choose(v2,mounts,'cgroup2','unified',dir_ok)
        fields={}
        for name in CG_KEYS:
            pattern=r'(?:max|[0-9]+) [0-9]+\n' if name=='cpu.max' else r'[0-9,-]+\n' if name=='cpuset.cpus.effective' else r'(?:max|[0-9]+)\n'
            fields[name]=cg_values(chain,read,name,pattern)
        for name in CG_KEYS:
            if name=='cpu.max':normalized[name]=cg_cpu(fields[name])
            elif name=='cpuset.cpus.effective':normalized[name]=cg_cpuset(fields[name])
            else:normalized[name]=cg_limit(fields[name],name in CG_REQUIRED)
        source['fields']=fields;evidence['hierarchies']['unified']=source
    else:
        # A hybrid with all three required controllers in v1 is interpretable;
        # a split required controller hierarchy is deliberately unsupported.
        need(used=={'memory','cpu','pids'},'unsupported split required controller hierarchy')
        evidence['mode']='v1'
        for ctrl in ('memory','cpu','pids'):
            source,chain=cg_choose(rows[ctrl],mounts,'cgroup',ctrl,dir_ok)
            if ctrl=='memory':
                lim=cg_values(chain,read,'memory.limit_in_bytes',r'[0-9]+\n')
                hier=cg_values(chain,read,'memory.use_hierarchy',r'[01]\n')
                need(all(v==CG_ABSENT or h=='1\n' for v,h in zip(lim,hier)),'required v1 memory hierarchy enabled')
                memsw=cg_values(chain,read,'memory.memsw.limit_in_bytes',r'[0-9]+\n')
                fields={'memory.limit_in_bytes':lim,'memory.use_hierarchy':hier,'memory.memsw.limit_in_bytes':memsw}
                normalized['memory.max']=cg_limit(lim,True)
                # v1 memsw is total memory+swap, not v2 swap-only. Retain raw
                # evidence, do not claim a normalized equivalent optional cap.
                normalized['memory.swap.max']='unavailable';source['swap_relation']='v1_total_memory_plus_swap_not_v2_swap_only'
            elif ctrl=='cpu':
                q=cg_values(chain,read,'cpu.cfs_quota_us',r'(?:-1|[0-9]+)\n');p=cg_values(chain,read,'cpu.cfs_period_us',r'[0-9]+\n')
                normalized_rows=[]
                for a,b in zip(q,p):
                    need((a==CG_ABSENT)==(b==CG_ABSENT),'paired actual v1 CPU quota/period')
                    if a==CG_ABSENT:normalized_rows.append(CG_ABSENT)
                    else:
                        cg_uint(b[:-1],True)
                        if a!='-1\n':cg_uint(a[:-1],True)
                        normalized_rows.append(('max' if a=='-1\n' else a[:-1])+' '+b)
                fields={'cpu.cfs_quota_us':q,'cpu.cfs_period_us':p}
                normalized['cpu.max']=cg_cpu(normalized_rows)
            else:
                v=cg_values(chain,read,'pids.max',r'(?:max|[0-9]+)\n')
                fields={'pids.max':v};normalized['pids.max']=cg_limit(v,True)
            source['fields']=fields;evidence['hierarchies'][ctrl]=source
        if 'cpuset' in rows and any(x[1]=='cgroup' and 'cpuset' in x[4] for x in mounts):
            source,chain=cg_choose(rows['cpuset'],mounts,'cgroup','cpuset',dir_ok)
            v=cg_values(chain,read,'cpuset.effective_cpus',r'[0-9,-]+\n')
            source['fields']={'cpuset.effective_cpus':v};evidence['hierarchies']['cpuset']=source
            normalized['cpuset.cpus.effective']=cg_cpuset(v)
        else:normalized['cpuset.cpus.effective']='unavailable'
    need(set(normalized)==set(CG_KEYS) and all(normalized[k]!='unavailable' for k in CG_REQUIRED),'required actual cgroup evidence')
    out={'normalized':normalized,'evidence':evidence}
    need(len(canon(out))<=4096,'bounded exact cgroup evidence')
    return out
def cg_read_actual(path,cap,optional):
    try:
        with Path(path).open('rb') as f:b=f.read(cap+1)
    except FileNotFoundError:
        need(optional,'required host indicator unavailable '+path);return None
    need(0<len(b)<=cap,'bounded actual cgroup field')
    return b.decode('ascii','strict')
def cg_dir_actual(path):
    p=Path(path)
    return p.is_dir() and p.resolve(strict=True)==p
def actual_cgroup():
    return cg_discover(cg_read_actual,cg_dir_actual)
def cg_validate_witness(raw):
    need(type(raw) is bytes and raw.endswith(b'\n') and len(raw)<=4097,'bounded cgroup raw witness')
    x=strict_json(raw)
    need(type(x) is dict and set(x)=={'normalized','evidence'},'exact cgroup witness schema')
    e=x['evidence']
    need(type(e) is dict and set(e)=={'scope','proc_membership_sha256','proc_mountinfo_sha256','hierarchies','mode'} and
         e['scope']=='visible_process_mount_root_ancestry_only' and e['mode'] in ('v1','v2') and
         all(type(e[k]) is str and re.fullmatch(r'[a-f0-9]{64}',e[k]) is not None for k in ('proc_membership_sha256','proc_mountinfo_sha256')),'exact cgroup raw source provenance')
    hs=e['hierarchies']
    need(type(hs) is dict and (set(hs)=={'unified'} if e['mode']=='v2' else set(hs) in ({'memory','cpu','pids'},{'memory','cpu','pids','cpuset'})),'exact required hierarchy inventory')
    memberships=[];mounts=[];values={};directories=set()
    for ctrl,h in hs.items():
        keys={'membership','mountinfo','root','mount','leaf','fields'}|({'swap_relation'} if e['mode']=='v1' and ctrl=='memory' else set())
        need(type(h) is dict and set(h)==keys and type(h['fields']) is dict,'exact raw hierarchy schema')
        need(type(h['membership']) is str and type(h['mountinfo']) is str and '\n' not in h['membership'] and '\n' not in h['mountinfo'],'bounded selected raw proc lines')
        if h['membership'] not in memberships:memberships.append(h['membership'])
        if h['mountinfo'] not in mounts:mounts.append(h['mountinfo'])
        point=cg_path(h['mount']);leaf=cg_path(h['leaf']);chain=[leaf]
        while chain[-1]!=point:
            need(len(chain)<CG_DEPTH and point in chain[-1].parents,'exact recorded ancestor closure')
            chain.append(chain[-1].parent)
        directories.update(str(p) for p in chain)
        for field,raws in h['fields'].items():
            need(type(field) is str and re.fullmatch(r'[a-z0-9_.]+',field) is not None and type(raws) is list and len(raws)==len(chain),'exact field array shape')
            for p,v in zip(chain,raws):
                need(type(v) is str and 0<len(v)<=128,'bounded recorded raw field')
                path=str(p/field);value=None if v==CG_ABSENT else v
                if path in values:need(values[path]==value,'consistent duplicate raw field')
                values[path]=value
    # Replay selected exact kernel lines and all raw ancestor tokens. Full
    # proc hashes remain independently observed source receipts, not a claim
    # they can be reconstructed from selected lines alone.
    used=set()
    def read(path,cap,optional):
        if path=='/proc/self/cgroup':return '\n'.join(memberships)+'\n'
        if path=='/proc/self/mountinfo':return '\n'.join(mounts)+'\n'
        need(path in values,'missing recorded raw field '+path);used.add(path)
        v=values[path];need(v is None or len(v.encode())<=cap,'bounded replay field');return v
    replay=cg_discover(read,lambda p:p in directories)
    need(used==set(values),'closed recorded raw field inventory')
    replay['evidence']['proc_membership_sha256']=e['proc_membership_sha256']
    replay['evidence']['proc_mountinfo_sha256']=e['proc_mountinfo_sha256']
    need(canon(replay)==canon(x),'exact normalized and raw selected hierarchy replay')
    return x
def host_state(m):
    u=os.uname();need(u.sysname=='Linux' and u.machine=='x86_64','exact Linux x86_64 host')
    cpu=bounded_read('/proc/cpuinfo',65536)
    names=sorted(set(re.findall(r'^model name\s*:\s*([^\n]+)$',cpu,re.M)))
    need(len(names)==1 and 0<len(names[0])<=256,'one actual CPU model')
    affinity=sorted(os.sched_getaffinity(0));need(0<len(affinity)<=4096,'actual CPU affinity')
    discovered=actual_cgroup()
    cg=discovered['normalized']
    clock=time.get_clock_info('monotonic')
    need(clock.monotonic and not clock.adjustable and 0<clock.resolution<=1 and clock.implementation,'actual monotonic clock')
    libs=tuple('/lib/x86_64-linux-gnu/'+x for x in EXPECTED_NEEDED)
    hashes={}
    for path in tuple(m.TOOL_PINS)+tuple(m.LIBS)+RUNTIME_TOOLS+libs:
        actual=Path(path).resolve(strict=True)
        hashes[path]={'resolved':str(actual),'sha256':sha(m.read(actual))}
    result={'kernel':u.release,'machine':u.machine,'cpu_model':names[0],'affinity':affinity,'cgroup':cg,
            'cgroup_evidence':discovered['evidence'],
            'clock':{'implementation':clock.implementation,'resolution_ns':round(clock.resolution*1e9),'monotonic':True,'adjustable':False},
            'tool_library':hashes}
    # Ten exact full host observations must remain one original 64KiB member.
    need(len(canon(result))<=6000,'bounded full host observation')
    return result
def collect_set(output,want):
    need(stat.S_ISDIR(output.lstat().st_mode),'real output')
    dirs={str(Path(p).parent) for p in want if '/' in p}
    dirs|={str(q) for p in list(dirs) for q in Path(p).parents if str(q)!='.'}
    files={};observed=set()
    for directory,children,names in os.walk(output,followlinks=False):
        for n in children:
            p=Path(directory)/n;need(stat.S_ISDIR(p.lstat().st_mode),'real output directory')
            observed.add(p.relative_to(output).as_posix())
        for n in names:
            p=Path(directory)/n;rel=p.relative_to(output).as_posix()
            need(rel in want and rel not in files,'closed raw member set')
            cap=(2_000_000 if n.endswith(('.d','.log','.txt','.json')) else STATIC_MEMBER) if rel.startswith('compiler/') else CAP
            files[rel]=raw(p,cap,n in ('stdout','stderr'))
    need(set(files)==want and observed==dirs,'exact closed raw artifact inventory')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static including identity <=32MiB')
    need(sum(len(v) for k,v in files.items() if not k.startswith('compiler/'))<=NATIVE_TOTAL,'native including all root files <=1MiB')
    return files
def scratch_snapshot(root):
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        need(stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode)==0o700 and st.st_uid==os.getuid(),'exact private cwd owner/mode')
        with os.scandir(fd) as entries:need(not any(entries),'in-memory stage must not create any scratch entry')
    finally:os.close(fd)
    return {'bytes':0,'files':0,'dirs':0,'member':0}
def scratch_fold(w,current):
    need(type(current) is dict and set(current)=={'bytes','files','dirs','member'} and all(type(v) is int and v==0 for v in current.values()),'exact zero sampled scratch')
    w['samples']+=1
    for k,v in current.items():w['max_'+k]=max(w['max_'+k],v)
def wait_body_scratch(pid,deadline,root,w):
    owned_group(pid)
    while time.monotonic()<deadline:
        scratch_fold(w,scratch_snapshot(root))
        if terminal_unreaped(pid):return time.monotonic()<=deadline
        time.sleep(min(0.02,max(0,deadline-time.monotonic())))
    return False
def validate_scratch_receipt(v):
    need(type(v) is dict and set(v)=={'fresh_empty','samples','max_bytes','max_files','max_dirs','max_member','empty_after_group','removed','aggregate_sampled_not_hard'},'closed scratch witness')
    need(v['fresh_empty'] is v['empty_after_group'] is v['removed'] is v['aggregate_sampled_not_hard'] is True,'exact private cwd custody')
    need(type(v['samples']) is int and 1<=v['samples']<=20000,'bounded scratch sampling')
    need(all(type(v['max_'+k]) is int and v['max_'+k]==0 for k in ('bytes','files','dirs','member')),'exact zero sampled scratch maxima')
def scratch_models():
    w={'samples':0,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0}
    scratch_fold(w,{'bytes':0,'files':0,'dirs':0,'member':0})
    good={**w,'fresh_empty':True,'empty_after_group':True,'removed':True,'aggregate_sampled_not_hard':True};validate_scratch_receipt(good)
    for key,value in [('max_bytes',1),('max_member',1),('max_files',1),('max_dirs',1),('samples',0),('removed',False),('aggregate_sampled_not_hard',False),('max_bytes',True)]:
        try:validate_scratch_receipt({**good,key:value})
        except ValueError:pass
        else:raise AssertionError('invalid zero scratch witness accepted')
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    root=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=100)
    scan=Mock();scan.__enter__=Mock(return_value=iter([SimpleNamespace(name='unexpected')]));scan.__exit__=Mock(return_value=False)
    with patch.object(os,'open',return_value=3),patch.object(os,'fstat',return_value=root),patch.object(os,'getuid',return_value=100),patch.object(os,'scandir',return_value=scan),patch.object(os,'close') as close:
        try:scratch_snapshot(Path('/unused'))
        except ValueError:pass
        else:raise AssertionError('unexpected scratch entry accepted')
        close.assert_called_once_with(3)
