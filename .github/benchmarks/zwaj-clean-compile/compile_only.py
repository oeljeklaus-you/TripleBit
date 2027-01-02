"""ZWAJ CLEAN matched compiler-only controller. No generated binary execution."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
PRODUCT_TREE="fa4682602e09562fd3695e8cca9afe776bff2d4e"
BRANCH="validation/zwaj-lazy-dual-entry-clean-static-20270102"
FOLDER=".github/benchmarks/zwaj-clean-compile"
WORKFLOW=".github/workflows/zwaj-clean-compile.yml"
ADAPTER=FOLDER+"/compile_only.py"
PINS=json.loads("{\"macro\":\"TRIPLEBIT_PRIVATE_ZWAJ_SINGLETON_GROUP\",\"helper_path\":\".github/benchmarks/zwaj-clean-compile/clean_driver.cpp\",\"product\":[{\"path\":\"src/query/execution.cpp\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"a9de0c624e51330748999b01340e363379aaea1e\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"5ffdca1774586f0dadd549cbd15d90c200d0e9603f1f6c204c5437c677b869ea\"}],\"added\":{\".github/benchmarks/zwaj-clean-compile/fixtures.hpp\":{\"bytes\":10144,\"sha256\":\"5bf22cb596279e74ab7a4965c4a70e1fd3dd663628c177b905a8b2d2d59c9524\",\"git_blob\":\"0bc1bda26be74e086f27f64a9dd2724a76bf81e5\"},\".github/benchmarks/zwaj-clean-compile/clean_driver.cpp\":{\"bytes\":9861,\"sha256\":\"8b6f03b9e2e667ab8b2a8a6a3f876ea805cffef787e37c4ad120da51dbed5adc\",\"git_blob\":\"abad7cee08a337ecaac2ab05dd5ee897649d9bca\"},\".github/benchmarks/zwaj-clean-compile/compile.py\":{\"bytes\":11600,\"sha256\":\"a1d4ed20de95def72cf46c278fa5aa86cf214d178ed31da6745223634879b52d\",\"git_blob\":\"dd6f504b54702d349ca0b8e96726bd81f4c2ce82\"},\".github/benchmarks/zwaj-clean-compile/WORKLOAD-DESIGN.json\":{\"bytes\":15800,\"sha256\":\"1ae167a08a6f08cfa69ad792e0d200aef1d130d2baec63b776bd4af6d224289c\",\"git_blob\":\"9b83b4b382c6209bf69a77fd9ea4ea94f03c3858\"},\".github/benchmarks/zwaj-clean-compile/receive_timing.py\":{\"bytes\":11837,\"sha256\":\"c0a8d1fdf50f076f8f7e3560f93f07bd5d942ef8a5a15adcfcf8be14447cf0f8\",\"git_blob\":\"e1243725336e365dd36c633d2f99fe1d1201e52c\"},\".github/benchmarks/zwaj-clean-compile/MATRIX.json\":{\"bytes\":3645,\"sha256\":\"f667a072c35516d280feabc79f9e4cac6ddaeaf51255dea6d1ec81f4e3e1fe4a\",\"git_blob\":\"030ab4799cdb78dee3b692cd586cf2787166d3b9\"}}}")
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
    need(len(paths)==9 and set(paths)=={'A\t'+p for p in additions}|{'M\t'+x['path'] for x in PINS['product']},'exact 1 clean product + 8 added files')
    need(git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean checkout')
    before=git(repo,'ls-tree','-r','HEAD^','.github/workflows')
    after=b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode()))
    need(before==after,'exact inherited workflows')
    for path,p in PINS['added'].items():
        b=exact(repo/path,{k:p[k] for k in ('bytes','sha256')},2_000_000)
        need(git(repo,'rev-parse','HEAD:'+path).decode().strip()==p['git_blob'],'exact added Git blob')
    for x in PINS['product']:
        b=raw(repo/x['path'],2_000_000);old=git(repo,'show',BASE+':'+x['path'])
        need(sha(b)==x['new_sha256'] and sha(old)==x['old_sha256'],'exact clean product bytes')
        need(b'TRIPLEBIT_TEST_ZWAJ_SINGLETON' not in b and b'zwaj_test.hpp' not in b and b'zwaj_test::' not in b,'no ZWAJ diagnostics in product')
        need(git(repo,'rev-parse','HEAD:'+x['path']).decode().strip()==x['new_blob'] and git(repo,'rev-parse',BASE+':'+x['path']).decode().strip()==x['old_blob'],'exact product Git blobs')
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
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & {x['path'] for x in PINS['product']}}
    need(set(changed)=={'src/query/execution.cpp'} and set(changed)<=allowed,'exact only execution.cpp object changes in dependency-local role delta')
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
        if owner==PINS['helper_path']:
            fixture=FOLDER+'/fixtures.hpp'
            need(expected['repo'].get(fixture)==context['projected'][fixture],'exact compiled fixture dependency')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')

CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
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
    need(len(project)==1499 and len(dirs)==54 and all(project[p['path']]==p['new_blob'] for p in PINS['product']),'exact clean inventory')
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
    need(set(files)==want and len(files)==(63 if with_checksums else 62) and total<=STATIC_TOTAL+4*CAP+CAP,'exact bounded static artifact count')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static aggregate including identity <=32 MiB')
    return files
# Prior actual clean compiler-only 53255622066 core exact; only helper entry/ELF newly qualify.
PRIOR_CORE={"off":"619786a764659415a74f03f30c146f2733ef6e489a0a760d75296db0b837a556","on":"f79c7d368fe71c928fa4e74cd9d893ea7003315a24583e9e255ae3e8210e7b63"}
def prior_core_identity(name,role):
    need(sha(canon({k:role[k] for k in ('objects','archive')}))==PRIOR_CORE[name],'exact prior actual clean core archive/objects/dependencies')
def summary_identity(roles,files):
    for name,role in roles.items():prior_core_identity(name,role)
    a,b=roles['off'],roles['on']
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean roles')
    need(all(canon(a['objects'][p]['dependencies'])==canon(b['objects'][p]['dependencies']) for p in CORE_NAMES) and canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']),'exact same core and helper dependencies')
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'compiler_only':True,'generated_binary_executed':False}
def validate(files,context,identity,source,with_checksums):
    for name,mode in (('off',0),('on',1)):
        role=strict_json(files['compiler/'+name+'/role.json'])
        static_raw_role(files,name,mode,role,context)
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==22 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform all 22 clean compiler flags')
    roles={name:strict_json(files['compiler/'+name+'/role.json']) for name in ('off','on')}
    need(canon(identity)==canon(summary_identity(roles,files)) and canon(strict_json(files['identity.json']))==canon(identity),'exact raw static identity')
    need(canon(strict_json(files['source.json']))==canon(source) and source['tree']==context['tree'] and source['head']==context['head'],'exact current source binding')
    need(canon(strict_json(files['summary.json']))==canon({'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes_each':25,'compile_units_each':22}),'exact compile-only terminal')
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
    work=runner/'zwaj-clean-compile-work';out=runner/'zwaj-clean-compile-receipts'
    head,event=source_identity(repo)
    m=load_module(repo/FOLDER/'compile.py','zwaj_clean_compiler')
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
        record_json(out/'summary.json',{'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes_each':25,'compile_units_each':22})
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
