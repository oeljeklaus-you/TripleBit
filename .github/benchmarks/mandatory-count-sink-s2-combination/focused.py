"""Exact two separate S2-fixed MCS correctness pairs; external first-ref authority required; no performance timing."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import datetime,hashlib,importlib.util,json,os,re,resource,shutil,signal,stat,subprocess,sys,time
from pathlib import Path
FOLDER=".github/benchmarks/mandatory-count-sink-s2-combination"
BRANCHES={0:"validation/mandatory-count-sink-s2-off-combination-20270101",1:"validation/mandatory-count-sink-s2-on-combination-20270101"}
WORKFLOW=".github/workflows/mandatory-count-sink-s2-combination-correctness.yml"
PINS={"focus.cpp":{"bytes":8233,"sha256":"cd87deefaaf75bdf6eff65ad2d1007f085c570305c50040215bdf285df4e19f0"},"receive.py":{"bytes":7351,"sha256":"c5a7a128cb709588d46ca5ac7d702e99304fa1fe6cc115e70d393a3a5964a5fa"},"EXPECTED.json":{"bytes":3706,"sha256":"32e8d1349f4d22fc13d0af02eda4206524df272b6a648813fc8fe1622183555f"},"compile.py":{"bytes":10924,"sha256":"37b0ee89ed46156f8eeb243302952bf1b4990a4b0a642eb1fa8be6f5f247a7d4"},"no_file_guard.py":{"bytes":12465,"sha256":"1ad3f578b474c344715ed54f89e50ab59b6221ff5279da2bf61fdb99b87277a6"},"cross_pair.py":{"bytes":8153,"sha256":"abb64fa0b758c73b76bef8d4b02f9ef6dab2711e4e856338eee4663c05b8398a"},"PRIOR-RAW-PINS.json":{"bytes":4578,"sha256":"e663ecbb28a206f6dc6fe74b2ed64c9ddcff8c634dc730845f0b30a8aa4de2ff"}}
MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
PRODUCT='src/query/algebra.cpp'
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
def event_identity(event,head,s2):
    need(type(s2) is int and s2 in (0,1),'exact pair selector')
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'strict first created push flags')
    need(event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+BRANCHES[s2],'strict zero-before exact ref and after')
def fixed_git_identity(repo,s2):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCHES[s2] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first focused source')
    event=json.loads(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000).decode('utf-8','strict'),object_pairs_hook=no_duplicate_json)
    event_identity(event,head,s2)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={FOLDER+'/'+p for p in PINS}|{FOLDER+'/focused.py',WORKFLOW}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{'M\t'+PRODUCT} and len(paths)==len(additions)+1 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean product and closed validation sources')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'all inherited workflows exact')
    for n,pin in PINS.items():exact(repo/FOLDER/n,pin,2_000_000)
    need(git(repo,'rev-parse','HEAD:'+PRODUCT).decode().strip()=='4a44fafd4ab443d8f2afbe080c50e82d08902298' and git(repo,'rev-parse',BASE+':'+PRODUCT).decode().strip()=='75e0698d0219202fc8224f30b7c150a4bb46d258','exact clean product blobs')
    need(sha(raw(repo/PRODUCT,2_000_000))=='3100cf28354c628c831369c98f863a9b3135bba4056aa81121f2e7997142457b' and sha(git(repo,'show',BASE+':'+PRODUCT))=='ca141480b4acacb62dd041e21680b11cecbccee4606062611d5fe4b15b75ede9','exact product bytes')
    return head
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity')
def exact_compile_defines(argv,mode,s2):
    need(type(mode) is int and mode in (0,1) and type(s2) is int and s2 in (0,1),'exact role macro mode')
    want=['-D'+MACRO+'='+str(mode),'-DNDEBUG']+(['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'] if s2 else [])
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def verify_roles(m,records,root,s2):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and a['s2']==b['s2']==s2 and a['phase']==b['phase']=='s2-combination-correctness' and set(a['objects'])==set(b['objects'])==set(m.CORE) and len(m.CORE)==21,'exact role inventory')
    need(a['clean_source']==b['clean_source']==a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact unchanged clean source')
    need(a['clean_source']['leaves']==1491+len(PINS)+2 and a['clean_source']['dirs']==54,'exact source inventory')
    same=[x for x in m.CORE if all(a['objects'][x][k]==b['objects'][x][k] for k in ('bytes','sha256'))]
    need(len(same)==20 and set(m.CORE)-set(same)=={'src/query/algebra.cpp'},'only clean algebra core differs')
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper role and equal dependency names')
    stage=root.parent.parent/'mandatory-s2-combination-work'
    src=stage/'source';build=stage/'build'
    for name,rec in records.items():
        flags=['-D'+MACRO+'='+str(rec['mode'])]+(['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'] if s2 else [])+['-O3','-DNDEBUG','-std=c++20']
        def argv(p,obj):
            return [m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
        objs=[build/(Path(p).name+'.o') for p in m.CORE]
        archive=build/'libtriplebit_core.a';entry=build/'focus.o'
        expected=[argv(p,o) for p,o in zip(m.CORE,objs)]+[[m.AR,'qc',str(archive),*[str(p) for p in objs]],[m.RANLIB,str(archive)],argv(m.CONF['helper'],entry),[m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(build/'focus'),str(archive),*m.LIBS]]
        need(rec['recipes']==expected,'exact fixed static producer argv list')
        role_root=root/name
        raw_archive=role_root/'libtriplebit_core.a'
        need(m.command([m.AR,'t',raw_archive],role_root).decode('ascii').splitlines()==[p.name for p in objs],'exact archived core object order')
        for p,o in zip(m.CORE,objs):
            r=rec['objects'][p];member=m.command([m.AR,'p',raw_archive,o.name],role_root)
            need(r['file']==o.name and info(member)=={k:r[k] for k in ('bytes','sha256')} and sha(raw(role_root/(o.name+'.d'),2_000_000))==r['dependencies']['sha256'],'exact static raw archive member and dependency evidence')
        need(rec['entry']['file']=='focus.o' and sha(raw(role_root/'focus.o.d',2_000_000))==rec['entry']['dependencies']['sha256'],'exact entry dependency evidence')
        need(len(rec['recipes'])==25,'fixed 21 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==22 and all(exact_compile_defines(x,rec['mode'],s2) for x in lines),'uniform all22 exact role macros')
        for f,pin in [('libtriplebit_core.a',rec['archive']),('focus',rec['binary']),('focus.o',{k:rec['entry'][k] for k in ('bytes','sha256')})]:
            exact(root/name/f,pin,m.MEMBER)
    return {'s2':s2,'same_core':same,'changed_core':['src/query/algebra.cpp'],'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'both_verified_before_either_native':True}
CORE_RECEIPTS={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(x).name+'.o.d' for x in 'src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()}
NATIVE_RECEIPTS={'inherited-limits.json','actual-process-limits.txt','observed-cgroup.txt','process-group-cleanup.json','exit-status.txt','binary-after.sha256','stdout','stderr','resource.txt','receipt.json'}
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
def validate_receipts(files,m,guard,receiver,cross,out,checksums,s2,head):
    def obj(n):return json.loads(files[n].decode('utf-8','strict'),object_pairs_hook=no_duplicate_json)
    source=obj('source.json');identity=obj('identity.json');summary=obj('summary.json');cleanup=obj('cleanup.json')
    need(source['benchmark'] is False and source['head']==head and source['tree']==git(Path.cwd(),'rev-parse','HEAD^{tree}').decode().strip() and source['s2']==s2 and source['provider']==provider_identity() and source['parent']==BASE and source['macro']==MACRO and source['event']=={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':source['head'],'ref':'refs/heads/'+BRANCHES[s2]},'exact synthetic-only source and first event receipt')
    need(identity['both_verified_before_either_native'] is True and identity['changed_core']==['src/query/algebra.cpp'],'exact role binding')
    need(verify_roles(m,{n:obj('compiler/'+n+'/role.json') for n in ('off','on')},out/'compiler',s2)==identity,'independent exact static role recheck')
    need(source['source_pins']==PINS,'exact complete source pins')
    pids=[]
    for name,mode in (('off',0),('on',1)):
        rec=obj(name+'/receipt.json');group=obj(name+'/process-group-cleanup.json');limits=obj(name+'/inherited-limits.json')
        pids.append(group['pid'])
        need(type(group['pid']) is int and group['pid']>0 and rec['s2']==s2 and rec['role']==name,'exact pair and actual child receipt')
        exact_binary=info(files['compiler/'+name+'/focus'])
        need(identity['roles'][name]['binary']==exact_binary==rec['binary'] and files[name+'/binary-after.sha256']==(exact_binary['sha256']+'\n').encode(),'exact runtime binary pins')
        need(rec['stdout']==info(files[name+'/stdout']) and rec['exit']==0 and rec['argv_count']==0 and rec['benchmark'] is False and rec['status']=='PASS_FOCUSED_CORRECTNESS_ONLY' and rec['resource_only'] is True,'exact role receipt')
        need(files[name+'/exit-status.txt']==b'0\n' and files[name+'/stderr']==b'' and guard.resource_ok(files[name+'/resource.txt'])==rec['max_rss_kib'],'exact successful resource result')
        need(group['status']=='CLEAN' and group['absence_verified'] is True and group['leader_reaped'] is True and group['body_completed'] is True and group['initial_survivors']==0 and group['kill_sent'] is False and group['term_sent'] is False,'exact complete clean group')
        need(limits['as']['requested']==[268435456,1073741824] and limits['fsize']['requested']==[65536,65536] and re.search(rb'^Max address space +268435456 +1073741824 +bytes',files[name+'/actual-process-limits.txt'],re.M) and re.search(rb'^Max file size +65536 +65536 +bytes',files[name+'/actual-process-limits.txt'],re.M),'exact actual inherited physical caps')
        role=obj('compiler/'+name+'/role.json')
        need(role['mode']==mode and role['s2']==s2 and role['binary']==exact_binary and identity['roles'][name]['role_json']==info(files['compiler/'+name+'/role.json']),'exact compiler role receipt')
        need(rec['verification']==json.loads(json.dumps(receiver.parse(files[name+'/stdout'],s2,mode))) and rec['no_file_write'] is True,'exact full raw role verification')
    need(len(set(pids))==2,'distinct recorded child groups')
    paired=cross.paired(receiver,s2,files['off/stdout'],files['on/stdout'])
    need(summary=={'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True},'exact paired receiver summary')
    need(cleanup=={'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True},'exact cleanup')
    if checksums:
        want=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==want,'exact complete checksummed raw output')
    return paired
def provider_identity():
    repo=os.environ.get('GITHUB_REPOSITORY')
    run=os.environ.get('GITHUB_RUN_ID','')
    need(repo=='oeljeklaus-you/TripleBit' and re.fullmatch('[1-9][0-9]{0,19}',run) and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_JOB')=='focused','exact provider run scope')
    return {'repository':repo,'run_id':int(run),'run_attempt':1,'job':'focused'}
def validate_prior(prior,now):
    # Static source records are not user authorization. Root independently
    # verifies live provider, expiry, two exact reviewed first-created refs.
    need(prior['first_ref_gate_ready'] is True and prior['first_ref_authority'] is None and prior['first_ref_scope']=={'branches':list(BRANCHES.values()),'same_commit':True,'first_created_only':True,'run_attempt':1,'zero_before':True,'root_external_authority_required':True,'root_live_provider_expiry_recheck_before_each_ref':True},'exact root-external first-ref scope')
    need(prior['broad_dual_raw_sha256']==['f1d723000d94b5d45588649e429e8575f8e6ffb9922bf69959ce74d7f9c8081d','98e941696e93871ab60c138d75f2564bb21ec881e0488b38126dfd49e03b71bd'] and prior['broad_stock_proof_sha256']=='e4c7aca1425e989e0927d90aa4ad58375702abab54e5f456cd54feb3a0462d0d','exact independently audited prior proof hashes')
    need(prior['integration_hard_manifest_sha256']=='0fdb0d4ad26321a83e163652c1b9ac4154332a017e179e357889754a84f71041' and prior['integration_hard_dual_source_reviews_sha256']==['5dc03a1ba2da41e112ddfb5bbf2803806ffcb7034739443e1f7b7d277b6a35e5','abcfe7692cc5e50c2bdbce3c2eae69fcba87b6209cad611eabc2bd30e29c3bee'],'exact prior hard integration dual reviews')
    b=prior['broad_actual'];s=prior['broad_stock_provider']
    need(b['run']==53023326293 and b['job']==164181633556 and b['artifact']==18354910319 and b['archive_sha256']=='4663028fcefbabf276561628c099638c64cfb4e4da4e2ef20603c7a62f73f44a' and b['archive_bytes']==6441875 and b['members']==83 and b['raw_bytes']==19392127 and b['exact_cases']==282 and b['expired_at_verified_projection'] is False and b['provider_conclusion']=='success' and b['run_attempt']==1 and b['repository_id']==1478038091,'exact prior broad actual')
    need(s['run']==53023326329 and s['attempt']==1 and s['status']=='PASS_STOCK_ACTUAL_ALL4_FIRST_ATTEMPT' and s['all_four_exact_actual'] is True and s['inherited_workflows_equal'] is True and s['artifact_count']==0 and s['head']==b['head']=='fe16a7115c9293bb566fce2a11fb169e284c1e51' and s['tree']==b['tree']=='cef17909af24ee70219586739d470edad71edef5','exact prior actual stock and source')
    need(b['created_at']==b['updated_at']=='2026-12-31T19:16:15Z' and b['expires_at']=='2027-01-01T19:16:14Z','exact prior artifact expiry projection')
    created=datetime.datetime.fromisoformat(b['created_at'].replace('Z','+00:00'))
    expires=datetime.datetime.fromisoformat(b['expires_at'].replace('Z','+00:00'))
    need(type(now) is datetime.datetime and now.tzinfo is not None and created<=now<expires,'prior artifact unexpired at local admission')
    need(all(prior[k] is False for k in ('compiler','native','data','timing','performance_claim')),'prior source evidence no native authority')
    return True
def main():
    ref=os.environ.get('GITHUB_REF')
    pair=[s for s,b in BRANCHES.items() if ref=='refs/heads/'+b]
    need(len(pair)==1,'exact approved pair branch');s2=pair[0]
    repo=Path.cwd().resolve();head=fixed_git_identity(repo,s2);provider=provider_identity()
    m=load_module(repo/FOLDER/'compile.py','compiler');guard=load_module(repo/FOLDER/'no_file_guard.py','guard')
    receiver=load_module(repo/FOLDER/'receive.py','receiver');cross=load_module(repo/FOLDER/'cross_pair.py','cross')
    expected=json.loads(exact(repo/FOLDER/'EXPECTED.json',PINS['EXPECTED.json']),object_pairs_hook=no_duplicate_json)
    need(receiver.spec()==expected and receiver.selftest()['mutants_rejected']==11,'exact fixture and closed receiver mutations')
    prior=json.loads(exact(repo/FOLDER/'PRIOR-RAW-PINS.json',PINS['PRIOR-RAW-PINS.json']),object_pairs_hook=no_duplicate_json)
    validate_prior(prior,datetime.datetime.now(datetime.timezone.utc))
    tools(m)
    need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==MACRO and len(m.CORE)==len(set(m.CORE))==21,'exact compiler config')
    for mode in (0,1):need(exact_compile_defines(['-D'+MACRO+'='+str(mode),'-DNDEBUG']+(['-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'] if s2 else []),mode,s2),'exact actual flags')
    runner=Path(os.environ['RUNNER_TEMP']).resolve();work=runner/'mandatory-s2-combination-work';out=runner/'mandatory-s2-combination-correctness'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists(),'exact artifact path and absent private scratch')
        validate_receipts(collect(out,True,True),m,guard,receiver,cross,out,True,s2,head);return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed no-argument main and fresh private scratch')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler_root=out/'compiler';compiler_root.mkdir()
    guard.scratch_ok(repo,[work,out])
    record_json(out/'source.json',{'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'s2':s2,'provider':provider,'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[s2]},'benchmark':False})
    records={}
    for name,mode in (('off',0),('on',1)):
        target=compiler_root/name;target.mkdir()
        records[name]=m.role(repo,head,mode,s2,'s2-combination-correctness',work,target)
        guard.scratch_ok(repo,[work,out])
    identity=verify_roles(m,records,compiler_root,s2);record_json(out/'identity.json',identity);collect(out)
    for name in ('off','on'):
        binary=work/('focus-'+name);pin=identity['roles'][name]['binary'];binary.write_bytes(exact(compiler_root/name/'focus',pin,m.MEMBER))
        target=out/name;target.mkdir()
        guard.run_role(binary,pin,target,repo,receiver,s2,name)
        guard.scratch_ok(repo,[work,out])
    paired=cross.paired(receiver,s2,raw(out/'off'/'stdout'),raw(out/'on'/'stdout'))
    tools(m);need(fixed_git_identity(repo,s2)==head and provider_identity()==provider,'exact post source and provider')
    validate_prior(prior,datetime.datetime.now(datetime.timezone.utc))
    # On any failure retain private scratch; prohibit publication.
    shutil.rmtree(work);need(not work.exists(),'exact private scratch cleanup')
    record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True})
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,m,guard,receiver,cross,out,False,s2,head)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),m,guard,receiver,cross,out,True,s2,head)
if __name__=='__main__':main()
