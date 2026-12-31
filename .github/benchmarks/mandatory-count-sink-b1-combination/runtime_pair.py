"""Exact B1-fixed static-ELF guarded correctness source; external first-ref scope only."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
sys.dont_write_bytecode=True
FOLDER='.github/benchmarks/mandatory-count-sink-b1-combination'
BRANCHES={0:'validation/mandatory-count-sink-b1-off-combination-20270101',1:'validation/mandatory-count-sink-b1-on-combination-20270101'}
WORKFLOW='.github/workflows/mandatory-count-sink-b1-combination-correctness.yml'
PINS=json.loads("{\"provider_acquisition.py\":{\"bytes\":14959,\"sha256\":\"37ee460553f27fb524b14f1e18ad54a3da6f9d98bf4f4f593fe624080bcd90d1\"},\"PROVIDER-AUTHORITY.json\":{\"bytes\":40789,\"sha256\":\"569188b4eb9aa99208aaffc15de0ca23169935b6980de581ddf635b576b795af\"},\"runtime-workflow.DRAFT.yml\":{\"bytes\":2690,\"sha256\":\"59af9a05d9f6dedfbc98505bc4f81f4a8b7baafb8457d2b43b9ff338eb6442f3\"},\"focus.cpp\":{\"bytes\":10877,\"sha256\":\"7789d64215bf0bc19a385d5b76f3ea46e24f3b01cb9df22ab93f7f4824c8384a\"},\"receive.py\":{\"bytes\":11892,\"sha256\":\"452b60054e62b55f63516fa79dde73ed501f10f01f354df659f24617ab3e5207\"},\"EXPECTED.json\":{\"bytes\":8131,\"sha256\":\"738a06ecf08207c8db3b3e6e4645da0047c15acec02186f55bd79d3cb4168906\"},\"no_file_guard.py\":{\"bytes\":12559,\"sha256\":\"33a07795253f3a0765f48931a50c3f7efd23a4e4d3eef953f0abc484a61a4d0c\"},\"artifact_input.py\":{\"bytes\":5732,\"sha256\":\"7a6ad269c00417104fbe30c0cf0a72bf84ac3e1eb7b5f8e73f192e9140944918\"},\"PRIOR-ACTUAL-STATIC-PINS.json\":{\"bytes\":29547,\"sha256\":\"f33321a166527e4889702689824b63637eaadb8869bc44d36cf7c9052347ef7e\"}}")
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PRODUCT='src/query/algebra.cpp'
MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
CAP=65536;TOTAL=1024*1024;STATIC_CAP=16*1024*1024;LOG=2_000_000
NATIVE={'inherited-limits.json','actual-process-limits.txt','observed-cgroup.txt','process-group-cleanup.json','exit-status.txt','binary-after.sha256','stdout','stderr','resource.txt','receipt.json'}
ROOT={'source.json','static-binding.json','cleanup.json','summary.json','SHA256SUMS'}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    need(type(raw) is bytes and 0<len(raw)<=LOG,'bounded raw event or receipt JSON')
    def pairs(items):
        out={}
        for k,v in items:
            need(k not in out,'duplicate raw JSON key');out[k]=v
        return out
    def bad(_):raise ValueError('nonfinite raw JSON')
    def finite_float(token):
        v=float(token);need(v==v and v not in (float('inf'),float('-inf')),'finite raw JSON number');return v
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad,parse_float=finite_float)
def raw(path,cap=CAP,empty=False):
    st=path.lstat();n=st.st_size
    need(stat.S_ISREG(st.st_mode) and (0 if empty else 1)<=n<=cap,'bounded regular file')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and (a.st_dev,a.st_ino,a.st_size)==(st.st_dev,st.st_ino,n),'exact regular inode')
        with os.fdopen(fd,'rb',closefd=False) as f:b=f.read(n+1)
        z=os.fstat(fd);need(len(b)==n and (z.st_size,z.st_mtime_ns)==(n,a.st_mtime_ns),'exact stable raw bytes')
        return b
    finally:os.close(fd)
def exact(path,expected,cap=CAP):
    b=raw(path,cap);need(pin(b)==expected,'exact pinned source or binary');return b
def launch_authority():
    ref=os.environ.get('GITHUB_REF');head=os.environ.get('GITHUB_SHA')
    b1=next((k for k,v in BRANCHES.items() if ref=='refs/heads/'+v),None)
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='focused' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit','exact external-root-reviewed first runtime scope')
    return event_identity(strict(raw(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head,b1)
def event_identity(event,head,b1):
    need(type(b1) is int and b1 in BRANCHES and type(head) is str and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40,'exact B1 branch/head')
    want={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[b1]}
    need(type(event) is dict and all(k in event for k in want) and canon({k:event[k] for k in want})==canon(want),'strict exact first-created event')
    return want
def prior_shape(prior):
    need(type(prior) is dict and prior['status']=='HARD_HOLD_STOCK_NULL_NO_ACQUISITION_OR_RUNTIME_AUTHORITY' and prior['ordinary_stock']=={'off':{'run':53034506468,'proof':None},'on':{'run':53034517611,'proof':None}} and prior['root_authority'] is None and prior['acquisition'] is prior['compile'] is prior['native'] is prior['timing'] is prior['performance_claim'] is False,'exact hard static prior with stock and authority null')
    need(prior['compile_source']['head']=='f1fb59a64ef3a9e3057a1818a1ec75d80c221076' and prior['compile_source']['tree']=='0b126e9e5032894c62371eaa3a075f900bf7639e' and prior['compile_source']['parent']==BASE,'exact previous matched static source')
    return True
def validate_prior(prior):
    prior_shape(prior)
    launch_authority()
def git(repo,*args):
    launch_authority()
    return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)
def source_identity(repo,b1):
    head=os.environ.get('GITHUB_SHA');ref=os.environ.get('GITHUB_REF');run=os.environ.get('GITHUB_RUN_ID','')
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_JOB')=='focused' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and ref=='refs/heads/'+BRANCHES[b1] and re.fullmatch('[1-9][0-9]{0,19}',run),'exact first runtime scope')
    event=event_identity(strict(raw(Path(os.environ['GITHUB_EVENT_PATH']),LOG)),head,b1)
    need(git(repo,'rev-parse','HEAD').decode().strip()==head and git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole clean product parent')
    tree=git(repo,'rev-parse','HEAD^{tree}').decode().strip()
    allowed={'M\t'+PRODUCT,'A\t'+FOLDER+'/runtime_pair.py','A\t'+WORKFLOW}|{'A\t'+FOLDER+'/'+k for k in PINS}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)==allowed and len(paths)==len(allowed) and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact final runtime source scope')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'all inherited workflows exact')
    for n,p in PINS.items():exact(repo/FOLDER/n,p,LOG)
    need(sha(raw(repo/PRODUCT,LOG))=='3100cf28354c628c831369c98f863a9b3135bba4056aa81121f2e7997142457b','exact unchanged clean product')
    return {'head':head,'tree':tree,'parent':BASE,'parent_tree':TREE,'s2':1,'b1':b1,'macro':MACRO,'provider':{'repository':'oeljeklaus-you/TripleBit','run_id':int(run),'run_attempt':1,'job':'focused'},'event':event,'source_pins':PINS,'benchmark':False}
def load_module(path,name):
    exact(path,PINS[path.name],LOG)
    spec=importlib.util.spec_from_file_location(name,path);need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def expected_files(checked):
    p=ROOT|{r+'/'+n for r in ('off','on') for n in NATIVE}
    return p if checked else p-{'SHA256SUMS'}
def collect(out,checked):
    need(out.is_dir() and not out.is_symlink(),'owned ordinary output root')
    files={};dirs=set()
    for p in out.rglob('*'):
        n=p.relative_to(out).as_posix();st=p.lstat()
        if stat.S_ISDIR(st.st_mode):dirs.add(n)
        else:files[n]=raw(p,CAP,n.endswith('/stderr'))
    need(dirs=={'off','on'} and set(files)==expected_files(checked) and sum(map(len,files.values()))<=TOTAL,'closed original focused-only aggregate output')
    return files
def paired(receiver,b1,off,on):
    a=receiver.parse(off,b1,0);b=receiver.parse(on,b1,1)
    need(len(a)==len(b)==264,'exact full retained pair results')
    for i,(x,y) in enumerate(zip(a,b)):
        if i%6<3:need(x[0]==y[0] and x[3:13]==y[3:13],'MCS target logical/physical parity')
        else:need(x==y,'unchanged factor and DISTINCT controls')
    return {'s2':1,'b1':b1,'count_receipts':528,'stage_receipts':20,'full_graph_bag_receipts':64,'join_bag_receipts':88,'b1_route_telemetry':False,'stdout':{'off':pin(off),'on':pin(on)},'benchmark':False,'native_authority':False}
def resource_ok(raw):
    txt=raw.decode('utf-8','strict')
    rss=re.findall(r'^\s*Maximum resident set size \(kbytes\): ([0-9]+)\s*$',txt,re.M)
    exits=re.findall(r'^\s*Exit status: ([0-9]+)\s*$',txt,re.M)
    need(len(rss)==len(exits)==1 and 0<int(rss[0])<=1048576 and exits==['0'],'exact bounded positive resource')
    return int(rss[0])
def actual_limit_rows(raw):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'bounded complete raw limit receipt')
    lines=raw[:-1].split(b'\n')
    for name,soft,hard in ((b'Max address space',b'268435456',b'1073741824'),(b'Max file size',b'65536',b'65536')):
        # Detect malformed horizontal whitespace variants too; only exact kernel labels may pass.
        label=rb'[ \t]+'.join(re.escape(word) for word in name.split())
        rows=[line for line in lines if re.match(rb'^[ \t]*'+label,line)]
        want=re.escape(name)+rb'[ \t]+'+soft+rb'[ \t]+'+hard+rb'[ \t]+bytes[ \t]*'
        need(len(rows)==1 and re.fullmatch(want,rows[0]) is not None,'one exact full AS/FSIZE raw limit row')
    return True
def validate_receipts(files,receiver,artifact,prior,b1,source,checked=True):
    need(type(files) is dict and set(files)==expected_files(checked) and all(type(v) is bytes and (0 if k.endswith('/stderr') else 1)<=len(v)<=CAP for k,v in files.items()) and sum(map(len,files.values()))<=TOTAL,'closed bounded exact receipt inventory')
    if checked:need(files['SHA256SUMS']==''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode(),'exact closed checksums')
    observed=strict(files['source.json']);need(canon(observed)==canon(source) and observed['b1']==b1 and observed['s2']==1 and observed['benchmark'] is False,'exact selected runtime source')
    need(set(observed)=={'head','tree','parent','parent_tree','s2','b1','macro','provider','event','source_pins','benchmark'} and type(observed['b1']) is type(observed['s2']) is int and observed['parent']==BASE and observed['parent_tree']==TREE and observed['macro']==MACRO and observed['source_pins']==PINS and re.fullmatch('[0-9a-f]{40}',observed['tree']),'exact source scope')
    need(canon(observed['event'])==canon(event_identity(observed['event'],observed['head'],b1)),'exact closed runtime event receipt')
    provider=observed['provider'];need(set(provider)=={'repository','run_id','run_attempt','job'} and provider['repository']=='oeljeklaus-you/TripleBit' and type(provider['run_id']) is int and provider['run_id']>0 and type(provider['run_attempt']) is int and provider['run_attempt']==1 and provider['job']=='focused','exact runtime provider coordinates')
    binding=artifact.binding_from_prior(prior,b1)
    need(canon(strict(files['static-binding.json']))==canon(binding) and provider['run_id'] not in {x['provider']['run'] for x in prior['pairs'].values()},'exact prior matched static artifact role bindings, no same-job substitution')
    need(canon(strict(files['cleanup.json']))==canon({'static_pair_verified':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True,'static_input_absent':True}),'exact static and native cleanup')
    pids=[]
    for role,mode in (('off',0),('on',1)):
        def f(k):return files[role+'/'+k]
        rec=strict(f('receipt.json'));group=strict(f('process-group-cleanup.json'));limits=strict(f('inherited-limits.json'));pids.append(group['pid'])
        need(set(group)=={'pid','body_completed','term_sent','kill_sent','initial_survivors','leader_reaped','absence_verified','status'} and type(group['pid']) is int and group['pid']>0 and group['status']=='CLEAN' and group['leader_reaped'] is True and group['absence_verified'] is True and group['body_completed'] is True and type(group['initial_survivors']) is int and group['initial_survivors']==0 and group['term_sent'] is group['kill_sent'] is False,'exact clean child group')
        need(set(rec)=={'role','s2','b1','binary','stdout','verification','exit','max_rss_kib','resource_only','benchmark','argv_count','no_file_write','status'} and rec['role']==role and type(rec['s2']) is type(rec['b1']) is int and (rec['s2'],rec['b1'])==(1,b1),'exact role and receipt schema')
        exact_binary=binding['roles'][role]
        need(type(rec['binary']) is dict and set(rec['binary'])=={'bytes','sha256'} and type(rec['binary']['bytes']) is int and canon(rec['binary'])==canon(exact_binary) and f('binary-after.sha256')==(exact_binary['sha256']+'\n').encode() and type(rec['stdout']) is dict and set(rec['stdout'])=={'bytes','sha256'} and type(rec['stdout']['bytes']) is int and canon(rec['stdout'])==canon(pin(f('stdout'))),'exact prior typed binary bytes and stdout identity')
        need(type(rec['exit']) is int and rec['exit']==0 and f('exit-status.txt')==b'0\n' and f('stderr')==b'' and type(rec['argv_count']) is int and rec['argv_count']==0 and rec['no_file_write'] is rec['resource_only'] is True and rec['benchmark'] is False and rec['status']=='PASS_FOCUSED_CORRECTNESS_ONLY','exact bounded regular stdout EOF, no argv/no file')
        need(canon(rec['verification'])==canon(receiver.parse(f('stdout'),b1,mode)) and len(f('stdout'))+len(f('stderr'))<=CAP,'exact complete raw typed receipts')
        need(type(rec['max_rss_kib']) is int and rec['max_rss_kib']==resource_ok(f('resource.txt')),'exact actual resource witness')
        need(set(limits)=={'as','fsize'} and all(set(limits[k])=={'inherited','requested'} and type(limits[k]['inherited']) is list and len(limits[k]['inherited'])==2 and type(limits[k]['requested']) is list and len(limits[k]['requested'])==2 and all(type(v) is int for v in limits[k]['requested']) and all(type(v) is int and (v==-1 or v>=want) for v,want in zip(limits[k]['inherited'],limits[k]['requested'])) for k in limits),'exact non-raised inherited limits')
        lines=f('observed-cgroup.txt').splitlines(keepends=True)
        need(len(lines)==4 and all(re.fullmatch(re.escape(n)+rb'=[0-9a-z ]+\n',line) for n,line in zip((b'memory.max',b'memory.swap.max',b'cpu.max',b'pids.max'),lines)) and all(len(x)<=160 for x in lines),'exact bounded cgroup observation tokens')
        need(canon(limits['as']['requested'])==canon([268435456,1073741824]) and canon(limits['fsize']['requested'])==canon([65536,65536]),'original AS/FSIZE requested caps')
        actual_limit_rows(f('actual-process-limits.txt'))
    need(len(set(pids))==2,'distinct same-job child groups')
    result=paired(receiver,b1,files['off/stdout'],files['on/stdout'])
    need(canon(strict(files['summary.json']))==canon({'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':result,'benchmark':False,'cleanup_verified':True}),'exact complete semantic summary')
    return result
def cross_pair(receiver,artifact,prior,pair0,pair1,source0,source1):
    need(source0['head']==source1['head'] and source0['tree']==source1['tree'] and source0['provider']['run_id']!=source1['provider']['run_id'],'exact same final source, distinct runtime provider runs')
    validate_receipts(pair0,receiver,artifact,prior,0,source0)
    validate_receipts(pair1,receiver,artifact,prior,1,source1)
    result=receiver.verify({(0,0):pair0['off/stdout'],(0,1):pair0['on/stdout'],(1,0):pair1['off/stdout'],(1,1):pair1['on/stdout']})
    need(result['count_receipts']==1056 and result['join_bag_receipts']==176 and result['graph_bag_receipts']==128 and result['stages']==40 and result['retained_generations_per_role']==11 and result['b1_route_telemetry'] is result['native_authority'] is result['benchmark'] is False,'exact four-role typed closure')
    return result
def validate_integrated_receipts(files,receiver,artifact,acquisition,authority,prior,b1,source,checked=True):
    # First bind exact actual raw 25-member receipt bytes/checksums before
    # projecting the verified static subrecord into the unchanged V2 receiver.
    need(type(files) is dict and set(files)==expected_files(checked) and all(type(v) is bytes and (0 if k.endswith('/stderr') else 1)<=len(v)<=CAP for k,v in files.items()) and sum(map(len,files.values()))<=TOTAL,'exact original bounded integrated raw receipt scope')
    if checked:need(files['SHA256SUMS']==''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode(),'exact original integrated raw checksums')
    envelope=strict(files['static-binding.json'])
    need(type(envelope) is dict and set(envelope)=={'static','acquisition'} and canon(envelope['static'])==canon(artifact.binding_from_prior(prior,b1)),'exact closed static and acquisition provenance envelope')
    acquisition.verify_receipt(envelope['acquisition'],prior,b1,authority,source)
    # No raw mutation: local verifier projection only, after actual checksum and
    # acquisition proof. All native bytes and original V2 physical closure retained.
    projected={k:v for k,v in files.items() if k!='SHA256SUMS'}
    projected['static-binding.json']=canon(envelope['static'])+b'\n'
    return validate_receipts(projected,receiver,artifact,prior,b1,source,False)
def cross_pair_integrated(receiver,artifact,acquisition,authority,prior,pair0,pair1,source0,source1):
    need(source0['head']==source1['head'] and source0['tree']==source1['tree'] and source0['provider']['run_id']!=source1['provider']['run_id'],'same final source, distinct fixed runtime providers')
    validate_integrated_receipts(pair0,receiver,artifact,acquisition,authority,prior,0,source0)
    validate_integrated_receipts(pair1,receiver,artifact,acquisition,authority,prior,1,source1)
    result=receiver.verify({(0,0):pair0['off/stdout'],(0,1):pair0['on/stdout'],(1,0):pair1['off/stdout'],(1,1):pair1['on/stdout']})
    need(result['count_receipts']==1056 and result['join_bag_receipts']==176 and result['graph_bag_receipts']==128 and result['stages']==40 and result['retained_generations_per_role']==11 and result['b1_route_telemetry'] is result['native_authority'] is result['benchmark'] is False,'exact four-role typed closure')
    return result
def run_pair():
    launch_authority()
    # Exact external root-reviewed first-ref scope; no independent native authority minted.
    ref=os.environ.get('GITHUB_REF');roles=[k for k,v in BRANCHES.items() if ref=='refs/heads/'+v];need(len(roles)==1,'exact fixed pair');b1=roles[0]
    repo=Path.cwd().resolve();source=source_identity(repo,b1)
    receiver=load_module(repo/FOLDER/'receive.py','receiver');guard=load_module(repo/FOLDER/'no_file_guard.py','guard');artifact=load_module(repo/FOLDER/'artifact_input.py','artifact')
    acquisition=load_module(repo/FOLDER/'provider_acquisition.py','acquisition');authority=strict(exact(repo/FOLDER/'PROVIDER-AUTHORITY.json',PINS['PROVIDER-AUTHORITY.json'],LOG));acquisition.authority_shape(authority)
    prior=strict(exact(repo/FOLDER/'PRIOR-ACTUAL-STATIC-PINS.json',PINS['PRIOR-ACTUAL-STATIC-PINS.json'],LOG));validate_prior(prior)
    need(receiver.spec()==strict(exact(repo/FOLDER/'EXPECTED.json',PINS['EXPECTED.json'])) and receiver.selftest()['negative_models_rejected']==24,'exact fixed typed fixture and pure receiver')
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);work=runner/'mandatory-b1-combination-work';out=runner/'mandatory-b1-combination-correctness';static_input=runner/'mandatory-b1-combination-static-input'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists() and not static_input.exists(),'exact output and scratch absent')
        return validate_integrated_receipts(collect(out,True),receiver,artifact,acquisition,authority,prior,b1,source)
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed fresh runtime roots')
    acquired=acquisition.materialize(static_input,prior,b1,authority,source)
    # Materialization of the selected exact prior ZIP only; all metadata already removed.
    need(static_input.is_dir() and not static_input.is_symlink() and {p.name for p in static_input.iterdir()}=={'prior.zip'},'one exact prior static input scope')
    p=static_input/'prior.zip';binding,binaries=artifact.receive(raw(p,STATIC_CAP),prior,b1)
    work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    guard.scratch_ok(repo,[static_input,work,out])
    def emit(name,x):(out/name).write_bytes(canon(x)+b'\n')
    emit('source.json',source)
    for role in ('off','on'):
        path=work/('focus-'+role);data=binaries[role]
        need(pin(data)==binding['roles'][role],'exact prior verified role ELF')
        with path.open('xb') as dest:dest.write(data)
        need(exact(path,binding['roles'][role],STATIC_CAP)==data,'exact copied private ELF')
    del binaries
    p.unlink();static_input.rmdir()
    need(not static_input.exists(),'exact prior static input cleaned before either native')
    acquired=acquisition.finalize_before_native(acquired,prior,b1,authority,source)
    emit('static-binding.json',{'static':binding,'acquisition':acquired})
    for role in ('off','on'):
        path=work/('focus-'+role);target=out/role;target.mkdir()
        guard.run_role(path,binding['roles'][role],target,repo,receiver,b1,role)
        guard.scratch_ok(repo,[work,out])
    result=paired(receiver,b1,raw(out/'off'/'stdout'),raw(out/'on'/'stdout'))
    need(canon(source_identity(repo,b1))==canon(source),'exact unchanged runtime source');validate_prior(prior)
    shutil.rmtree(work);need(not work.exists() and not static_input.exists(),'exact private scratch cleanup')
    emit('cleanup.json',{'static_pair_verified':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True,'static_input_absent':True})
    emit('summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':result,'benchmark':False,'cleanup_verified':True})
    files=collect(out,False);validate_integrated_receipts(files,receiver,artifact,acquisition,authority,prior,b1,source,False)
    (out/'SHA256SUMS').write_bytes(''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items())).encode())
    return validate_integrated_receipts(collect(out,True),receiver,artifact,acquisition,authority,prior,b1,source)
if __name__=='__main__':run_pair()
