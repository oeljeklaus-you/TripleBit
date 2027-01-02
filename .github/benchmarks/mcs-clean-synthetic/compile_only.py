"""MCS separate TU V4 CLEAN matched compiler-only controller. No generated binary execution."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
PRODUCT_TREE="95cbfe450aea659ae96784c89eb3c654df74f8cd"
BRANCH="validation/mcs-separate-tu-v4-clean-compile-20270102"
FOLDER=".github/benchmarks/mcs-clean-synthetic"
WORKFLOW=".github/workflows/mcs-separate-tu-v4-clean-compile.yml"
ADAPTER=FOLDER+"/compile_only.py"
PINS=json.loads("{\"macro\":\"TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK\",\"helper_path\":\".github/benchmarks/mcs-clean-synthetic/timing_driver.cpp\",\"product\":[{\"path\":\"src/query/execution.cpp\",\"status\":\"M\",\"new_blob\":\"6d63ce0b31fa73c13b2f1f0aac302acdc2550387\",\"new_sha256\":\"4c04e919c39dde08b41a2d0de96c8c25d6d57ee7d0d093fee4e3739275b98ac9\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\"},{\"path\":\"CMakeLists.txt\",\"status\":\"M\",\"new_blob\":\"928745574f551c718cea069a6e7a19b66860138b\",\"new_sha256\":\"9be975ef8d8203ff0a85cd83b2c4494254a1e02b36b184eb8cf388875c50393d\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\"},{\"path\":\"src/query/mandatory_count_dispatch.hpp\",\"status\":\"A\",\"new_blob\":\"c1550ad09560476074c2de815f64e83205ba1bc7\",\"new_sha256\":\"dd3da02ae62283663e71d880d87a08bc1e229d30dfe94a186aa9da90fdff9f57\",\"old_blob\":null,\"old_sha256\":null},{\"path\":\"src/query/mandatory_count_dispatch.cpp\",\"status\":\"A\",\"new_blob\":\"1c58599601f5c151a728261d0206c540aacfe3e8\",\"new_sha256\":\"1653b3ca190feade0487c31b8d5aea09a9d3fd951cdd6c0fa20e7ccdeb08449f\",\"old_blob\":null,\"old_sha256\":null}],\"added\":{\".github/benchmarks/mcs-clean-synthetic/fixtures.hpp\":{\"bytes\":1595,\"sha256\":\"31343d5300472984bffd65621adf5108ddea89c2d16475d37d531d73dc441d81\",\"git_blob\":\"a5500e8abb66fee1c7f14e86841bc3378493bdb2\"},\".github/benchmarks/mcs-clean-synthetic/timing_driver.cpp\":{\"bytes\":9295,\"sha256\":\"09b76c828932f3951e405f24951461e969eb7ed49016424cea2907da199ded97\",\"git_blob\":\"b21dcfbf25f9e8879a374821a8ca0702f3e821cd\"},\".github/benchmarks/mcs-clean-synthetic/timing_receiver.py\":{\"bytes\":6721,\"sha256\":\"ebe94dc9081eb25f823630968d5da4fc674c768f2ba63ae55b02198c7e4ddc4f\",\"git_blob\":\"109143f58dcc4513d213a55217ee3b74a9b8cef0\"},\".github/benchmarks/mcs-clean-synthetic/ROSTER.json\":{\"bytes\":3772,\"sha256\":\"79aaf3fb6fdfc648c4730ad56e20513ab0717ae794fe172055a75bb1a78034a0\",\"git_blob\":\"802a90a6029dcd9deda71093b8ebeaf66b5d6ebb\"},\".github/benchmarks/mcs-clean-synthetic/compile.py\":{\"bytes\":11642,\"sha256\":\"f3e6f68d6160ecfceb3bc85e419a2ce363f8ca8706eda733c4a63e7fcf8abe04\",\"git_blob\":\"05d7d27904690fd6c32ac67813db4ac1cad22cd9\"},\".github/benchmarks/mcs-clean-synthetic/qualification_receiver.py\":{\"bytes\":4071,\"sha256\":\"ace064f9f9203914b5b569ae51d6c8d48a9fb3d511e169119ade895b9802c082\",\"git_blob\":\"a484664fb2a8c699cc457ed4806d0e90e5b3bf1f\"}}}")
CAP=65536; STATIC_MEMBER=16*1024*1024; STATIC_TOTAL=32*1024*1024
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

def source_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and
         os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and
         os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and
         os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='compile_only','exact first-created compile-only provider identity')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000))
    want={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH}
    need(canon({k:event[k] for k in want})==canon(want),'actual first-created push flags')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent and parent tree')
    additions=set(PINS['added'])|{ADAPTER,WORKFLOW}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(len(paths)==12 and set(paths)=={'A\t'+p for p in additions}|{x['status']+'\t'+x['path'] for x in PINS['product']},'exact 4 clean product + 8 added files')
    need(git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean checkout')
    before=git(repo,'ls-tree','-r','HEAD^','.github/workflows')
    after=b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode()))
    need(before==after,'exact inherited workflows')
    for path,p in PINS['added'].items():
        b=exact(repo/path,{k:p[k] for k in ('bytes','sha256')},2_000_000)
        need(git(repo,'rev-parse','HEAD:'+path).decode().strip()==p['git_blob'],'exact added Git blob')
    for x in PINS['product']:
        b=raw(repo/x['path'],2_000_000)
        need(sha(b)==x['new_sha256'],'exact clean product bytes')
        if x['status']=='M':
            old=git(repo,'show',BASE+':'+x['path'])
            need(sha(old)==x['old_sha256'] and git(repo,'rev-parse',BASE+':'+x['path']).decode().strip()==x['old_blob'],'exact predecessor product bytes/blob')
        else:
            need(x['status']=='A' and x['old_blob'] is None and x['old_sha256'] is None and git(repo,'ls-tree',BASE,'--',x['path'])==b'','exact new product path absent')
        need(b'TRIPLEBIT_DIAGNOSTIC_MCS_ISOLATED' not in b and b'mcs_iso_diag' not in b and b'mandatory-count-sink-broad/observer.hpp' not in b,'no MCS diagnostics in product')
        need(git(repo,'rev-parse','HEAD:'+x['path']).decode().strip()==x['new_blob'],'exact product Git blob')
    return head,want
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity '+path)

def exact_compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1),'exact role macro mode')
    want=(['-D'+PINS['macro']+'=1'] if mode else [])+['-DNDEBUG']
    actual=[t for t in argv if t.startswith('-D')]
    need(len(actual)==len(want) and all(actual.count(x)==1 for x in want),'exact clean role/NDEBUG defines')
    return True
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    need(set(changed)=={'src/query/execution.cpp','src/query/mandatory_count_dispatch.cpp'},'exact only execution and new private dispatch object change; whole algebra object equal')
    return same,changed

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

def expected_commands(work,mode):
    src=work/'source';build=work/'build'
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-O3','-DNDEBUG','-std=c++20']
    def compile_cmd(p,obj):
        return [GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
    objects=[build/(Path(p).name+'.o') for p in CORE_NAMES]
    archive=build/'libtriplebit_core.a';entry=build/'focus.o';exe=build/'focus'
    return [compile_cmd(p,obj) for p,obj in zip(CORE_NAMES,objects)]+[[AR,'qc',str(archive),*[str(x) for x in objects]],[RANLIB,str(archive)],compile_cmd(PINS['helper_path'],entry),[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(exe),str(archive),*LINK_LIBS]]
def static_raw_role(files,name,mode,role,context):
    f=lambda k:files['compiler/'+name+'/'+k]
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']=='compile_only' and type(role['mode']) is int and role['mode']==mode,'exact typed static role')
    need(canon(role['clean_source'])==canon(context['clean']) and canon(role['source_before'])==canon(context['clean']) and canon(role['source_after'])==canon(context['clean']),'external exact current clean source inventory')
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
        if owner==PINS['helper_path']:
            fixture=FOLDER+'/fixtures.hpp'
            need(expected['repo'].get(fixture)==context['projected'][fixture],'exact compiled fixture dependency')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')

CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/mandatory_count_dispatch.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LINK_LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def static_context(repo,m,head,work,output):
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    project,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(len(project)==1501 and len(dirs)==54 and all(project[p['path']]==p['new_blob'] for p in PINS['product']),'exact clean inventory')
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(name,binary,header,dynamic):
        path=output/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact readelf metadata')
        return needed
    return {'head':head,'tree':tree,'clean':source_receipt(project,dirs),'projected':project,'work':work,'system_read':system_read,'elf_read':elf_read}
def collect(output,with_checksums):
    want=ROOT_RECEIPTS|{'compiler/'+r+'/'+n for r in ('off','on') for n in CORE_RECEIPTS}
    if with_checksums:want.add('SHA256SUMS')
    files={};total=0
    need(stat.S_ISDIR(output.lstat().st_mode),'real output')
    for directory,dirs,names in os.walk(output,followlinks=False):
        for n in dirs:
            p=Path(directory)/n;need(stat.S_ISDIR(p.lstat().st_mode),'real output dir')
        for n in names:
            p=Path(directory)/n;rel=p.relative_to(output).as_posix()
            need(rel in want and rel not in files,'closed static output file set')
            cap=(2_000_000 if n.endswith(('.d','.log','.txt','.json')) else STATIC_MEMBER) if rel.startswith('compiler/') else CAP
            files[rel]=raw(p,cap);total+=len(files[rel])
    need(set(files)==want and len(files)==(65 if with_checksums else 64) and total<=STATIC_TOTAL+4*CAP+CAP,'exact bounded static artifact count')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static aggregate including identity <=32 MiB')
    return files
def summary_identity(roles,files):
    a,b=roles['off'],roles['on']
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean roles')
    execution='src/query/execution.cpp';dispatch='src/query/mandatory_count_dispatch.cpp';header='src/query/mandatory_count_dispatch.hpp'
    d0=a['objects'][execution]['dependencies'];d1=b['objects'][execution]['dependencies']
    need(header not in d0['repo'] and set(d1['repo'])==set(d0['repo'])|{header} and all(d1['repo'][p]==v for p,v in d0['repo'].items()) and d0['system']==d1['system'],'only exact new private header dependency for execution')
    x0=a['objects'][dispatch]['dependencies'];x1=b['objects'][dispatch]['dependencies']
    required={dispatch,header,'src/query/algebra.hpp','src/query/profile_clock.hpp','src/query/parallel/parallel_scan.hpp','src/query/query_functions.hpp','src/common/external_sort.hpp','src/rdf/rdf_value.hpp'}
    need(set(x0['repo'])=={dispatch} and required<=set(x1['repo']) and x0['repo'][dispatch]==x1['repo'][dispatch] and all(x1['system'].get(p)==v for p,v in x0['system'].items()),'exact empty OFF and actual ON dispatch dependency closure')
    need(all(canon(a['objects'][p]['dependencies'])==canon(b['objects'][p]['dependencies']) for p in CORE_NAMES if p not in (execution,dispatch)) and canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']),'same remaining core and helper dependencies')
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'compiler_only':True,'generated_binary_executed':False}
def validate(files,context,identity,source,with_checksums):
    for name,mode in (('off',0),('on',1)):
        role=strict_json(files['compiler/'+name+'/role.json'])
        static_raw_role(files,name,mode,role,context)
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==23 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform all 23 clean compiler flags')
    roles={name:strict_json(files['compiler/'+name+'/role.json']) for name in ('off','on')}
    need(canon(identity)==canon(summary_identity(roles,files)) and canon(strict_json(files['identity.json']))==canon(identity),'exact raw static identity')
    need(canon(strict_json(files['source.json']))==canon(source) and source['tree']==context['tree'] and source['head']==context['head'],'exact current source binding')
    need(canon(strict_json(files['summary.json']))==canon({'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes_each':26,'compile_units_each':23}),'exact compile-only terminal')
    need(canon(strict_json(files['cleanup.json']))==canon({'both_static_complete':True,'work_absent':True,'generated_binary_executed':False}),'exact compile-only cleanup')
    if with_checksums:
        want=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==want,'exact complete static checksum')
def partial_static_budget(output,complete):
    root=output/'compiler'
    need(stat.S_ISDIR(root.lstat().st_mode) and {p.name for p in root.iterdir()}==set(complete),'exact completed compiler role directories')
    total=0;seen=set()
    for name in complete:
        d=root/name;need(stat.S_ISDIR(d.lstat().st_mode),'ordinary role directory')
        need({p.name for p in d.iterdir()}==CORE_RECEIPTS,'exact completed role members')
        for p in d.iterdir():
            st=p.lstat();cap=2_000_000 if p.name.endswith(('.d','.log','.txt','.json')) else STATIC_MEMBER
            need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=cap,'complete bounded regular compiler member')
            key=(st.st_dev,st.st_ino);need(key not in seen,'distinct complete compiler members')
            seen.add(key);need(st.st_size<=STATIC_TOTAL-total,'cumulative static cap before next role');total+=st.st_size
    return total
def main(verify):
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'mcs-clean-synthetic-work';out=runner/'mcs-separate-tu-v4-clean-compile-receipts'
    head,event=source_identity(repo)
    m=load_module(repo/FOLDER/'compile.py','mcs_separate_tu_v4_clean_compiler')
    tools(m)
    context=static_context(repo,m,head,work,out)
    source={'head':head,'parent':BASE,'tree':context['tree'],'event':event,'compiler_only':True,'native':False,'benchmark':False}
    if verify:
        need(not work.exists(),'work absent')
        files=collect(out,True)
        validate(files,context,strict_json(files['identity.json']),source,True)
        return
    need(not work.exists() and not out.exists(),'fresh exact static paths')
    work.mkdir();(out/'compiler').mkdir(parents=True)
    try:
        roles={}
        for name,mode in (('off',0),('on',1)):
            dest=out/'compiler'/name;dest.mkdir()
            roles[name]=m.role(repo,head,mode,'compile_only',work,dest)
            partial_static_budget(out,list(roles))
        need(not (work/'source').exists() and not (work/'build').exists(),'clean role staging removed')
        work.rmdir()
        partial={str(p.relative_to(out)):m.read(p,m.LOG if p.suffix=='.d' or p.name in ('compiler.log','role.json') else m.MEMBER) for p in out.rglob('*') if p.is_file()}
        identity=summary_identity(roles,partial)
        record_json(out/'source.json',source);record_json(out/'identity.json',identity)
        record_json(out/'summary.json',{'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes_each':26,'compile_units_each':23})
        record_json(out/'cleanup.json',{'both_static_complete':True,'work_absent':True,'generated_binary_executed':False})
        files=collect(out,False);validate(files,context,identity,source,False)
        (out/'SHA256SUMS').write_bytes(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())).encode('ascii'))
        validate(collect(out,True),context,identity,source,True)
    finally:
        if work.exists():shutil.rmtree(work)
    need(not work.exists(),'no compiler work survivor')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--verify']),'fixed compile-only argv')
    main(sys.argv[1:]==['--verify'])
