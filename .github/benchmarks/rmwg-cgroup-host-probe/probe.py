#!/usr/bin/env python3
"""RMWG provider cgroup discovery only. No compile or product invocation."""
import hashlib,json,os,re,stat,subprocess,sys
from pathlib import Path,PurePosixPath
if not __debug__:raise RuntimeError('optimized Python disables checks')
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/rmwg-cgroup-host-probe-20270102'
SCRIPT='.github/benchmarks/rmwg-cgroup-host-probe/probe.py'
WORKFLOW='.github/workflows/rmwg-cgroup-host-probe.yml'
CAP=65536;TOTAL=1048576
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict_json(b):
    def pairs(xs):
        out={}
        for k,v in xs:need(k not in out,'duplicate JSON key');out[k]=v
        return out
    def bad(x):raise ValueError('nonfinite JSON')
    return json.loads(b.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad)
def exact_json(p,x):
    b=canon(x)+b'\n';need(0<len(b)<=CAP,'bounded output JSON')
    with p.open('xb') as f:f.write(b)
def bounded(p,cap=CAP):
    st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=cap,'bounded regular raw receipt')
    with p.open('rb') as f:b=f.read(cap+1)
    after=p.lstat()
    need(len(b)==st.st_size and (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns),'stable raw receipt')
    return b
def git(repo,*args):
    return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)
def provider(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) is not None and os.environ.get('GITHUB_SHA')==head and
         os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and
         os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and
         os.environ.get('GITHUB_JOB')=='probe' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('RUNNER_ARCH')=='X64' and
         re.fullmatch(r'[1-9][0-9]*',os.environ.get('GITHUB_RUN_ID','')) is not None,'actual first-created provider identity')
    event=strict_json(bounded(Path(os.environ['GITHUB_EVENT_PATH']),2000000))
    wanted={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH}
    need(canon({k:event[k] for k in wanted})==canon(wanted),'actual first-created push')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and
         git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==BASE_TREE,'exact sole base parent/tree')
    need(set(git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines())=={'A\t'+SCRIPT,'A\t'+WORKFLOW} and
         git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact host-only source scope')
    u=os.uname();need(u.sysname=='Linux' and u.machine=='x86_64','actual Linux x86_64 host')
    affinity=sorted(os.sched_getaffinity(0));need(0<len(affinity)<=4096,'actual host affinity')
    return {'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'first_push':wanted,
            'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':1,'job':'probe','runner_os':'Linux','runner_arch':'X64',
            'kernel':u.release,'machine':u.machine,'affinity':affinity,'compiler':False,'product_native':False,'timing':False}
# Prospective strictly bounded cgroup resolver. No product execution.
# Caller provides exact read/dir functions for pure replay.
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

def read_proc(path,cap):
    with Path(path).open('rb') as f:b=f.read(cap+1)
    need(0<len(b)<=cap,'bounded actual proc file '+path)
    b.decode('ascii','strict')
    return b
def observed_result(cgroup,mountinfo,events=None):
    replay=events is not None
    if not replay:events=[]
    pos=0
    fixed={'/proc/self/cgroup':cgroup.decode('ascii'),'/proc/self/mountinfo':mountinfo.decode('ascii')}
    def next_event(expect):
        nonlocal pos
        need(pos<len(events),'missing exact recorded observation')
        x=events[pos];pos+=1
        need(type(x) is dict and all(x.get(k)==v and type(x.get(k)) is type(v) for k,v in expect.items()),'exact recorded operation')
        return x
    def read(path,cap,optional):
        if path in fixed:return fixed[path]
        key={'kind':'field','path':path,'cap':cap,'optional':optional}
        if replay:
            x=next_event(key)
            need(set(x)==set(key)|{'value'} or set(x)==set(key)|{'error'},'exact field receipt schema')
            if 'error' in x:raise ValueError('actual cgroup read error '+path+' '+x['error'])
            value=x['value'];need(value is None or type(value) is str,'typed raw field');return value
        try:value=cg_read_actual(path,cap,optional)
        except Exception as exc:
            error=type(exc).__name__;events.append(dict(key,error=error))
            raise ValueError('actual cgroup read error '+path+' '+error)
        events.append(dict(key,value=value));return value
    def directory(path):
        key={'kind':'directory','path':path}
        if replay:
            x=next_event(key)
            need(set(x)==set(key)|{'exists'} or set(x)==set(key)|{'error'},'exact directory receipt schema')
            if 'error' in x:raise ValueError('actual cgroup dir error '+path+' '+x['error'])
            need(type(x['exists']) is bool,'typed directory result');return x['exists']
        try:exists=cg_dir_actual(path)
        except Exception as exc:
            error=type(exc).__name__;events.append(dict(key,error=error))
            raise ValueError('actual cgroup dir error '+path+' '+error)
        events.append(dict(key,exists=exists));return exists
    try:
        result={'status':'PASS_REQUIRED_CGROUP_DISCOVERY','discovered':cg_discover(read,directory)}
    except Exception as exc:
        err=str(exc)
        need(len(err.encode())<=1024,'bounded discovery blocker')
        result={'status':'HOLD_REQUIRED_CGROUP_DISCOVERY','error_type':type(exc).__name__,'error':err}
    if replay:need(pos==len(events),'no unconsumed recorded observation')
    need(len(events)<=256 and len(canon(events))<CAP,'bounded exact observation events')
    return result,events
def capture(out):
    out.mkdir()
    cg=read_proc('/proc/self/cgroup',8192);mi=read_proc('/proc/self/mountinfo',CAP)
    (out/'proc-self-cgroup.txt').write_bytes(cg);(out/'proc-self-mountinfo.txt').write_bytes(mi)
    result,events=observed_result(cg,mi)
    exact_json(out/'observations.json',events);exact_json(out/'result.json',result)
    return cg,mi,events,result
SUBFILES={'proc-self-cgroup.txt','proc-self-mountinfo.txt','observations.json','result.json'}
ALL={'provider.json','verdict.json','SHA256SUMS'}|{n+'/'+f for n in ('first','second') for f in SUBFILES}
def verdict(first,second):
    stable=first==second
    compatible=stable and first[3]['status']=='PASS_REQUIRED_CGROUP_DISCOVERY'
    return {'status':'PASS_HOST_ONLY_REQUIRED_CGROUP' if compatible else 'HOLD_HOST_ONLY_REQUIRED_CGROUP',
            'stable_exact_observations':stable,'first_status':first[3]['status'],'second_status':second[3]['status'],
            'compiler':False,'product_native':False,'timing':False}
def collect(out,checksums):
    want=ALL if checksums else ALL-{'SHA256SUMS'}
    need(stat.S_ISDIR(out.lstat().st_mode),'real evidence directory')
    got={};dirs=set()
    for directory,names,files in os.walk(out,followlinks=False):
        for n in names:
            p=Path(directory)/n;need(stat.S_ISDIR(p.lstat().st_mode),'real subdirectory')
            dirs.add(p.relative_to(out).as_posix())
        for n in files:
            p=Path(directory)/n;key=p.relative_to(out).as_posix()
            need(key in want and key not in got,'closed raw member')
            got[key]=bounded(p,8192 if n=='proc-self-cgroup.txt' else CAP)
    need(set(got)==want and dirs=={'first','second'} and sum(map(len,got.values()))<=TOTAL,'closed bounded complete host-only artifact')
    return got
def verify(files,identity,checksums):
    need(canon(strict_json(files['provider.json']))==canon(identity),'same exact provider identity')
    results=[]
    for arm in ('first','second'):
        f=lambda n:files[arm+'/'+n]
        cg=f('proc-self-cgroup.txt');mi=f('proc-self-mountinfo.txt')
        events=strict_json(f('observations.json'));need(type(events) is list,'recorded operations')
        result,rep=observed_result(cg,mi,events)
        need(canon(result)==canon(strict_json(f('result.json'))) and rep==events,'exact offline raw evidence replay')
        results.append((cg,mi,events,result))
    wanted=verdict(*results)
    need(canon(wanted)==canon(strict_json(files['verdict.json'])),'exact raw compatible/hold verdict')
    if checksums:
        sums=''.join(sha(b)+'  '+k+'\n' for k,b in sorted(files.items()) if k!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==sums,'complete exact raw checksums')
    return wanted
def main(mode):
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve(strict=True)
    out=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'rmwg-cgroup-host-probe-receipts'
    identity=provider(repo)
    if mode!='capture':
        v=verify(collect(out,True),identity,True)
        if mode=='require':need(v['status']=='PASS_HOST_ONLY_REQUIRED_CGROUP','required actual cgroup discovery HOLD')
        return
    need(not out.exists(),'fresh exact evidence path');out.mkdir()
    exact_json(out/'provider.json',identity)
    a=capture(out/'first');b=capture(out/'second')
    exact_json(out/'verdict.json',verdict(a,b))
    files=collect(out,False);verify(files,identity,False)
    (out/'SHA256SUMS').write_bytes(''.join(sha(x)+'  '+k+'\n' for k,x in sorted(files.items())).encode('ascii'))
    verify(collect(out,True),identity,True)
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--verify'],['--require-pass']),'fixed host-only argv')
    main('capture' if len(sys.argv)==1 else 'verify' if sys.argv[1]=='--verify' else 'require')
