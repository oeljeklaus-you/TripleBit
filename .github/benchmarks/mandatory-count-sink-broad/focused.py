"""Exact protected broad COUNT correctness only; no performance workload."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,os,re,resource,shutil,signal,stat,subprocess,sys,time
from pathlib import Path
FOLDER=".github/benchmarks/mandatory-count-sink-broad"
BRANCH="validation/mandatory-count-sink-separate-tu-v4-focused-20270102"
WORKFLOW=".github/workflows/mandatory-count-sink-separate-tu-v4-focused.yml"
PINS={"focus.cpp":{"bytes":50909,"sha256":"9a9afbe098e6c3408e8dde37c81cdd7a139a951f75f74de49e0224f335fe2c23"},"no_file_guard.py":{"bytes":12439,"sha256":"fbbbe68d2974aebe0fbc4091ab653f3cd425f9bff321fd5a5d4dd8edd46abbaa"},"EXPECTED-CASES.json":{"bytes":52042,"sha256":"9f588564ca43e3c57b56431583c51d813a8999a0178d5007fe842ae5d114f943"},"receive.py":{"bytes":15973,"sha256":"f2b3ddca2f9a03006f5ae8aba59ab6b967f03cb535a336c33a045435e2fa00b4"},"fixture_oracle.py":{"bytes":5396,"sha256":"a85192a69b08eab1df6c22a0cf6b83e428f7837b4e1f477bec7563548f99eb02"},"compile.py":{"bytes":13903,"sha256":"50b2c3052bd7e74c0663696d9272c2cc7170b04623490e2357d4befecfef5145"},"PRIOR-RAW-PINS.json":{"bytes":1305,"sha256":"0792a985e851b753b7822e18d4966049e8d9df78a5f27ab717521701a165b16f"},"observer.hpp":{"bytes":968,"sha256":"8ba91f0c4fe36484fff8fbafeee4e1d808aeb974ca4eba4680ded607d2c9780b"},"DIAGNOSTIC-ONLY-EDITS.json":{"bytes":8819,"sha256":"79558ff88baa8dc50519ab1ee42d8ae1a1b0e2b1e2819fdbebdffd013a6ce0a0"}}
MACRO='TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK'
PRODUCT_PINS=json.loads("[{\"path\":\"src/query/execution.cpp\",\"mode\":\"100644\",\"status\":\"M\",\"bytes\":64301,\"sha256\":\"4c04e919c39dde08b41a2d0de96c8c25d6d57ee7d0d093fee4e3739275b98ac9\",\"git_blob\":\"6d63ce0b31fa73c13b2f1f0aac302acdc2550387\",\"base\":{\"bytes\":63718,\"sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"git_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\"}},{\"path\":\"CMakeLists.txt\",\"mode\":\"100644\",\"status\":\"M\",\"bytes\":29682,\"sha256\":\"9be975ef8d8203ff0a85cd83b2c4494254a1e02b36b184eb8cf388875c50393d\",\"git_blob\":\"928745574f551c718cea069a6e7a19b66860138b\",\"base\":{\"bytes\":29639,\"sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"git_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\"}},{\"path\":\"src/query/mandatory_count_dispatch.hpp\",\"mode\":\"100644\",\"status\":\"A\",\"bytes\":675,\"sha256\":\"dd3da02ae62283663e71d880d87a08bc1e229d30dfe94a186aa9da90fdff9f57\",\"git_blob\":\"c1550ad09560476074c2de815f64e83205ba1bc7\",\"base\":null},{\"path\":\"src/query/mandatory_count_dispatch.cpp\",\"mode\":\"100644\",\"status\":\"A\",\"bytes\":15907,\"sha256\":\"1653b3ca190feade0487c31b8d5aea09a9d3fd951cdd6c0fa20e7ccdeb08449f\",\"git_blob\":\"1c58599601f5c151a728261d0206c540aacfe3e8\",\"base\":null}]")
HOOK_PINS=json.loads("[{\"path\":\"src/query/algebra.cpp\",\"base\":{\"bytes\":174589,\"sha256\":\"ca141480b4acacb62dd041e21680b11cecbccee4606062611d5fe4b15b75ede9\",\"git_blob\":\"75e0698d0219202fc8224f30b7c150a4bb46d258\"},\"hooked\":{\"bytes\":175218,\"sha256\":\"57b5e87c7e0e7c6cb8b086b1d79a6940c7013c5269fe3a2679c60bab0114a806\",\"git_blob\":\"a8d67224f8a3a8367ee6797cdb5adc7329d83a49\"},\"anchors\":2},{\"path\":\"src/query/mandatory_count_dispatch.cpp\",\"base\":{\"bytes\":15907,\"sha256\":\"1653b3ca190feade0487c31b8d5aea09a9d3fd951cdd6c0fa20e7ccdeb08449f\",\"git_blob\":\"1c58599601f5c151a728261d0206c540aacfe3e8\"},\"hooked\":{\"bytes\":17092,\"sha256\":\"0c2da8b8ac9f6c477bcd575e6818cbf89a313cb4facf14d1e22430b68075a2e8\",\"git_blob\":\"d58b92a45a59da7ca66f2e867059036446b020f3\"},\"anchors\":6},{\"path\":\"src/query/execution.cpp\",\"base\":{\"bytes\":64301,\"sha256\":\"4c04e919c39dde08b41a2d0de96c8c25d6d57ee7d0d093fee4e3739275b98ac9\",\"git_blob\":\"6d63ce0b31fa73c13b2f1f0aac302acdc2550387\"},\"hooked\":{\"bytes\":64769,\"sha256\":\"3ee198545d5e147f84edafa5375980d120af0dc55b9f3cad59725e9c89aaf66b\",\"git_blob\":\"915561bd5c7c306778deef0c12dab0ec13270dcc\"},\"anchors\":3},{\"path\":\"src/query/query_functions.hpp\",\"base\":{\"bytes\":3736,\"sha256\":\"89d095a38e70466ccc32e08f6d7755f714128dccf72257f70ac0fdd8b49da62a\",\"git_blob\":\"4512eb7a2bdc48332f990226dad06aa6ab627ae6\"},\"hooked\":{\"bytes\":3914,\"sha256\":\"dd9b074abbf9dbbe731ff83d20fc34d82fd5c60876d04c99bbe5c4450cf2f564\",\"git_blob\":\"83003276eaccc6ff16c57afbac2cf5bb51b74932\"},\"anchors\":1}]")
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
def event_identity(event,head):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'strict first created push flags')
    need(event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+BRANCH,'strict zero-before exact ref and after')
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first focused source')
    event=json.loads(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000).decode('utf-8','strict'),object_pairs_hook=no_duplicate_json)
    event_identity(event,head)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={FOLDER+'/'+p for p in PINS}|{FOLDER+'/focused.py',WORKFLOW}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{x['status']+'\t'+x['path'] for x in PRODUCT_PINS} and len(paths)==len(additions)+4 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean product and closed validation sources')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'all inherited workflows exact')
    for n,pin in PINS.items():exact(repo/FOLDER/n,pin,2_000_000)
    for x in PRODUCT_PINS:
        b=raw(repo/x['path'],2_000_000)
        need(info(b)=={k:x[k] for k in ('bytes','sha256')} and git(repo,'rev-parse','HEAD:'+x['path']).decode().strip()==x['git_blob'],'exact clean product bytes/blob')
        if x['status']=='M':
            old=git(repo,'show',BASE+':'+x['path'])
            need(info(old)=={k:x['base'][k] for k in ('bytes','sha256')} and git(repo,'rev-parse',BASE+':'+x['path']).decode().strip()==x['base']['git_blob'],'exact predecessor product bytes/blob')
        else:
            need(x['status']=='A' and x['base'] is None and git(repo,'ls-tree',BASE,'--',x['path'])==b'','exact predecessor absence')
    for x in HOOK_PINS:
        need(info(raw(repo/x['path'],2_000_000))=={k:x['base'][k] for k in ('bytes','sha256')} and git(repo,'rev-parse','HEAD:'+x['path']).decode().strip()==x['base']['git_blob'],'exact clean overlay source')
    return head
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity')
def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=['-D'+MACRO+'='+str(mode),'-DTRIPLEBIT_DIAGNOSTIC_MCS_ISOLATED=1','-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==3 and all(actual.count(x)==1 for x in want),'exact uniform role/NDEBUG defines')
    return True
def verify_roles(m,records,root):
    a,b=records['off'],records['on']
    need(a['mode']==0 and b['mode']==1 and a['phase']==b['phase']=='broad-correctness' and set(a['objects'])==set(b['objects'])==set(m.CORE) and len(m.CORE)==22,'exact role inventory')
    need(a['clean_source']==b['clean_source'] and a['source_before']==a['source_after']==b['source_before']==b['source_after'],'exact clean and projected diagnostic source')
    expected,dirs=m.inventory(git(Path.cwd().resolve(),'ls-tree','-r','-z','HEAD'))
    def projected_receipt(rows):
        return {'leaves':len(rows),'dirs':len(dirs),'digest':sha(b''.join(('100644 '+rows[p]+'\t'+p+'\0').encode() for p in sorted(rows)))}
    need(a['clean_source']==projected_receipt(expected),'exact live clean inventory digest')
    expected=dict(expected)
    for x in HOOK_PINS:expected[x['path']]=x['hooked']['git_blob']
    need(a['source_before']==projected_receipt(expected),'exact live temporarily hooked inventory digest')
    need(a['clean_source']['leaves']==1493+len(PINS)+2 and a['clean_source']['dirs']==54,'exact source inventory')
    same=[x for x in m.CORE if all(a['objects'][x][k]==b['objects'][x][k] for k in ('bytes','sha256'))]
    need(len(same)==20 and set(m.CORE)-set(same)=={'src/query/execution.cpp','src/query/mandatory_count_dispatch.cpp'},'only execution and dispatch core differ, diagnostic algebra same')
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct helper role and equal dependency names')
    stage=root.parent.parent/'mandatory-broad-work'
    src=stage/'source';build=stage/'build'
    for name,rec in records.items():
        flags=['-D'+MACRO+'='+str(rec['mode']),'-DTRIPLEBIT_DIAGNOSTIC_MCS_ISOLATED=1','-O3','-DNDEBUG','-std=c++20']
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
        need(len(rec['recipes'])==26,'fixed 22 core + archive + helper + link recipes')
        lines=[x for x in rec['recipes'] if '-c' in x]
        need(len(lines)==23 and all(exact_compile_defines(x,rec['mode']) for x in lines),'uniform all23 exact role macros')
        for f,pin in [('libtriplebit_core.a',rec['archive']),('focus',rec['binary']),('focus.o',{k:rec['entry'][k] for k in ('bytes','sha256')})]:
            exact(root/name/f,pin,m.MEMBER)
    return {'same_core':same,'changed_core':['src/query/execution.cpp','src/query/mandatory_count_dispatch.cpp'],'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(m.read(root/k/'role.json',m.LOG))} for k,v in records.items()},'both_verified_before_either_native':True}
CORE_RECEIPTS={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(x).name+'.o.d' for x in 'src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/mandatory_count_dispatch.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()}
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
def validate_receipts(files,m,guard,receiver,expected,out,checksums):
    def obj(n):return json.loads(files[n].decode('utf-8','strict'),object_pairs_hook=no_duplicate_json)
    source=obj('source.json');identity=obj('identity.json');summary=obj('summary.json');cleanup=obj('cleanup.json')
    need(source['benchmark'] is False and source['parent']==BASE and source['macro']==MACRO and source['event']=={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':source['head'],'ref':'refs/heads/'+BRANCH},'exact synthetic-only source and first event receipt')
    need(identity['both_verified_before_either_native'] is True and identity['changed_core']==['src/query/execution.cpp','src/query/mandatory_count_dispatch.cpp'],'exact role binding')
    need(verify_roles(m,{n:obj('compiler/'+n+'/role.json') for n in ('off','on')},out/'compiler')==identity,'independent exact static role recheck')
    need(source['source_pins']==PINS,'exact complete source pins')
    for name,mode in (('off',0),('on',1)):
        rec=obj(name+'/receipt.json');group=obj(name+'/process-group-cleanup.json');limits=obj(name+'/inherited-limits.json')
        exact_binary=info(files['compiler/'+name+'/focus'])
        need(identity['roles'][name]['binary']==exact_binary==rec['binary'] and files[name+'/binary-after.sha256']==(exact_binary['sha256']+'\n').encode(),'exact runtime binary pins')
        need(rec['stdout']==info(files[name+'/stdout']) and rec['exit']==0 and rec['argv_count']==0 and rec['benchmark'] is False and rec['status']=='PASS_FOCUSED_CORRECTNESS_ONLY' and rec['resource_only'] is True,'exact role receipt')
        need(files[name+'/exit-status.txt']==b'0\n' and files[name+'/stderr']==b'' and guard.resource_ok(files[name+'/resource.txt'])==rec['max_rss_kib'],'exact successful resource result')
        need(group['status']=='CLEAN' and group['absence_verified'] is True and group['leader_reaped'] is True and group['body_completed'] is True and group['initial_survivors']==0 and group['kill_sent'] is False and group['term_sent'] is False,'exact complete clean group')
        need(limits['as']['requested']==[268435456,1073741824] and limits['fsize']['requested']==[65536,65536] and re.search(rb'^Max address space +268435456 +1073741824 +bytes',files[name+'/actual-process-limits.txt'],re.M) and re.search(rb'^Max file size +65536 +65536 +bytes',files[name+'/actual-process-limits.txt'],re.M),'exact actual inherited physical caps')
        role=obj('compiler/'+name+'/role.json')
        need(role['mode']==mode and role['binary']==exact_binary and identity['roles'][name]['role_json']==info(files['compiler/'+name+'/role.json']),'exact compiler role receipt')
        need(rec['verification']==json.loads(json.dumps(receiver.parse(files[name+'/stdout'],expected,bool(mode)))) and rec['no_file_write'] is True,'exact full raw role verification')
    paired=receiver.verify(files['off/stdout'],files['on/stdout'],expected)
    need(summary=={'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True},'exact paired receiver summary')
    need(cleanup=={'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True},'exact cleanup')
    if checksums:
        want=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==want,'exact complete checksummed raw output')
    return paired
def main():
    repo=Path.cwd().resolve();head=fixed_git_identity(repo)
    m=load_module(repo/FOLDER/'compile.py','compiler');guard=load_module(repo/FOLDER/'no_file_guard.py','guard')
    receiver=load_module(repo/FOLDER/'receive.py','receiver');oracle=load_module(repo/FOLDER/'fixture_oracle.py','oracle')
    expected=json.loads(exact(repo/FOLDER/'EXPECTED-CASES.json',PINS['EXPECTED-CASES.json']),object_pairs_hook=no_duplicate_json)
    need(receiver.selftest(expected)==40,'closed receiver mutations')
    oracle.check(expected);tools(m)
    need(m.BASE==BASE and m.TREE==TREE and m.CONF['macro']==MACRO and len(m.CORE)==len(set(m.CORE))==22,'exact compiler config')
    for mode in (0,1):need(exact_compile_defines(['-D'+MACRO+'='+str(mode),'-DTRIPLEBIT_DIAGNOSTIC_MCS_ISOLATED=1','-DNDEBUG'],mode),'exact actual flags')
    runner=Path(os.environ['RUNNER_TEMP']).resolve();work=runner/'mandatory-broad-work';out=runner/'mandatory-broad-correctness'
    if len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':
        need(Path(sys.argv[2])==out and not work.exists(),'exact artifact path and absent private scratch')
        validate_receipts(collect(out,True,True),m,guard,receiver,expected,out,True);return
    need(sys.argv==[sys.argv[0]] and not work.exists() and not out.exists(),'fixed no-argument main and fresh private scratch')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler_root=out/'compiler';compiler_root.mkdir()
    guard.scratch_ok(repo,[work,out])
    record_json(out/'source.json',{'head':head,'parent':BASE,'tree':git(repo,'rev-parse','HEAD^{tree}').decode().strip(),'macro':MACRO,'source_pins':PINS,'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH},'benchmark':False})
    records={}
    for name,mode in (('off',0),('on',1)):
        target=compiler_root/name;target.mkdir()
        records[name]=m.role(repo,head,mode,'broad-correctness',work,target)
        guard.scratch_ok(repo,[work,out])
    identity=verify_roles(m,records,compiler_root);record_json(out/'identity.json',identity);collect(out)
    for name in ('off','on'):
        binary=work/('focus-'+name);pin=identity['roles'][name]['binary'];binary.write_bytes(exact(compiler_root/name/'focus',pin,m.MEMBER))
        target=out/name;target.mkdir()
        guard.run_role(binary,pin,target,repo,receiver,expected,name)
        guard.scratch_ok(repo,[work,out])
    paired=receiver.verify(raw(out/'off'/'stdout'),raw(out/'on'/'stdout'),expected)
    tools(m);need(fixed_git_identity(repo)==head,'exact post source')
    # On failure retain private scratch and prohibit artifact publication.
    # Successful guard already proves each native group absent.
    shutil.rmtree(work);need(not work.exists(),'exact private scratch cleanup')
    record_json(out/'cleanup.json',{'static_rebuild_complete':True,'native_group_started':True,'process_group_absence_verified':True,'work_absent':True})
    record_json(out/'summary.json',{'status':'PASS_FOCUSED_CORRECTNESS_ONLY','paired':paired,'benchmark':False,'cleanup_verified':True})
    files=collect(out,True);validate_receipts(files,m,guard,receiver,expected,out,False)
    (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
    validate_receipts(collect(out,True,True),m,guard,receiver,expected,out,True)
if __name__=='__main__':main()
