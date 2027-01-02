"""Compile-only finite REG preflight. No product/native/helper invocation even on PASS."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex
from pathlib import Path
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
PRODUCT_TREE='1d792e64aae236c49b2686391337e7a6109a76a8'
CAP=65536;TOTAL=1024*1024
COMPILER_MEMBER=16*1024*1024;COMPILER_TOTAL=32*1024*1024
ROLES=('OLD','OFF','ON','ON_DIAG')
PINS=json.loads("{\"branch\":\"validation/reg-sink-compile-only-20270102\",\"folder\":\".github/benchmarks/reg-compile-only\",\"workflow\":\".github/workflows/reg-sink-compile-only.yml\",\"compiler_path\":\".github/benchmarks/reg-compile-only/compile.py\",\"adapter\":\".github/benchmarks/reg-compile-only/preflight.py\",\"inputs\":[{\"path\":\".github/benchmarks/reg-compile-only/reg_focused.cpp\",\"bytes\":20281,\"sha256\":\"b7fce9f8688d8b6b0d6de4faf908a2e07fb50f40222bb1b1758e4d5f2a8ea5fc\",\"git_blob\":\"2923d78bf9e9b3dfcc54a571ee47ce8dc886a0ef\"},{\"path\":\".github/benchmarks/reg-compile-only/receiver.py\",\"bytes\":9426,\"sha256\":\"6238d850103d52faffa51e7bfeb2fdf90b583ed2953faf9edff6cc26dcae1b4e\",\"git_blob\":\"5356817092354d52fb1a981d7434a5816949e741\"},{\"path\":\".github/benchmarks/reg-compile-only/reg_test.hpp\",\"bytes\":1870,\"sha256\":\"6b31ee3b85185baff50a540ea4d455dd3d5f854dda2c4a94ed9169a0f682c520\",\"git_blob\":\"e730b69f1c2a5c8957a8af69f18be7e5df1b72cd\"},{\"path\":\".github/benchmarks/reg-compile-only/overlay.py\",\"bytes\":6287,\"sha256\":\"4baf823de145fc4f8dbfb96c52f5ff595b9fe87b73b7c9a218e39dfb85d2bfa1\",\"git_blob\":\"af5a2d88ad6e49c82f5469d0e1889abcae301ce3\"},{\"path\":\".github/benchmarks/reg-compile-only/INVENTORY.json\",\"bytes\":31815,\"sha256\":\"803f922165100b2141410a2d822288dd4b036b69ed1b6ea242299736d29207df\",\"git_blob\":\"15e8e91aa6fb9fb518ad49fa4815a318addd0a63\"},{\"path\":\".github/benchmarks/reg-compile-only/RECIPE.md\",\"bytes\":2295,\"sha256\":\"75f4b848701a0d9e0e5ebaabfe46b800c07f1d5f62fec1a1f36a955749b7d660\",\"git_blob\":\"e39e60b07b48cda3726af0c2a4803daf3a1178c0\"},{\"path\":\".github/benchmarks/reg-compile-only/EXPECTED-MODEL.json\",\"bytes\":23668,\"sha256\":\"77c793cdc623b2968155525f9f7aaf9cf54904e95d37476f3a6d3651db1e1549\",\"git_blob\":\"535b59aaf6eb1f2a07c86cc4434777b53f7e70c9\"},{\"path\":\".github/benchmarks/reg-compile-only/compile.py\",\"bytes\":37564,\"sha256\":\"b54973ad8559f2df8ab45c41f1e54248b6e263fb5aeb479077113f82a06a65e2\",\"git_blob\":\"b654e6a1f7a60bc29f1d77ed3b407bb9e4044c6e\"}]}")
CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_RECEIPTS={'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE_NAMES}
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LINK_LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
ROOT_RECEIPTS={'source.json','identity.json','summary.json','cleanup.json'}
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
def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact tool/library identity '+path)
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

def fixed_git_identity(repo,m):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    tree=git(repo,'rev-parse','HEAD^{tree}').decode().strip()
    need(all(re.fullmatch('[0-9a-f]{40}',v) and v!='0'*40 for v in (head,tree)) and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='preflight','exact first compile-only source')
    run=os.environ.get('GITHUB_RUN_ID','');need(re.fullmatch('[1-9][0-9]{0,19}',run),'actual numeric provider run')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000));event_identity(event,head)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    added={PINS['adapter'],PINS['workflow']}|{r['path'] for r in PINS['inputs']}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(len(paths)==len(added)+3 and set(paths)=={'A\t'+p for p in added}|{'M\t'+r['path'] for r in m.PRODUCT} and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact closed source diff')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for r in PINS['inputs']:
        m.exact_pin(raw(repo/r['path'],2_000_000),{k:r[k] for k in ('bytes','sha256','git_blob')},'exact pinned input')
        need(git(repo,'rev-parse','HEAD:'+r['path']).decode().strip()==r['git_blob'],'exact Git input blob')
    for r in m.PRODUCT:
        m.exact_pin(raw(repo/r['path'],2_000_000),r['clean'],'exact candidate product')
        m.exact_pin(git(repo,'show',BASE+':'+r['path']),r['base'],'exact old product')
        need(git(repo,'rev-parse','HEAD:'+r['path']).decode().strip()==r['clean']['git_blob'],'exact product Git leaf')
    before,clean,_,dirs=m.projected_inventory(repo,'ON')
    need(m.tree_root(before)==TREE and m.tree_root(clean)==PRODUCT_TREE,'exact product-only tree independent of new workflow')
    original,orig_dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    need(set(original)==set(clean)|added and all(original[p]==v for p,v in clean.items()) and m.tree_root(original)==tree,'exact full provider candidate Git inventory')
    return {'head':head,'tree':tree,'parent':BASE,'product_tree':PRODUCT_TREE,'run':run,'attempt':1,'job':'preflight','repository':'oeljeklaus-you/TripleBit','event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+PINS['branch']},'compile_only':True,'native_authorized':False,'correctness':False,'benchmark':False}
def expected_commands(work,name):
    src=work/'source';build=work/'build'
    need(name in ROLES,'exact role')
    def flags(helper=False):
        v=[] if name=='OLD' else ['-DTRIPLEBIT_PRIVATE_RESIDENT_ENDPOINT_RUN_GROUP='+('0' if name=='OFF' else '1')]
        return v+(['-DREG_FOCUSED_DIAG=1'] if name=='ON_DIAG' and helper else [])+['-O3','-DNDEBUG','-std=c++20']
    def compile_cmd(p,obj,helper=False):
        return [GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags(helper)+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
    objects=[build/(Path(p).name+'.o') for p in CORE_NAMES]
    archive=build/'libtriplebit_core.a';entry=build/'focus.o';exe=build/'focus'
    return [compile_cmd(p,obj) for p,obj in zip(CORE_NAMES,objects)]+[[AR,'qc',str(archive),*[str(x) for x in objects]],[RANLIB,str(archive)],compile_cmd('tests/reg_focused.cpp',entry,True),[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(exe),str(archive),*LINK_LIBS]]
def static_context(repo,m,name,work,out):
    base,clean,projected,dirs=m.projected_inventory(repo,name)
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(role,binary,header,dynamic):
        need(name==role,'exact role raw ELF')
        path=out/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact fixed readelf metadata')
        return needed
    return {'clean':source_receipt(clean,dirs),'hooked':source_receipt(projected,dirs),'projected':projected,'work':work/name,'repo':repo,'base_tree_raw':b''.join(('100644 blob '+base[p]+'\t'+p+'\0').encode('ascii') for p in sorted(base)),'system_read':system_read,'elf_read':elf_read}
def expected_custody_commands(context,name):
    work=context['work'];repo=context['repo'];build=work/'build'
    recipes=expected_commands(work,name)
    archive=str(build/'libtriplebit_core.a')
    members=[Path(p).name+'.o' for p in CORE_NAMES]
    return [
        (['/usr/bin/git','ls-tree','-r','-z',BASE],str(repo),False,64*1024*1024,'source_tree'),
        (['/usr/bin/git','-c','tar.umask=0022','archive','--format=tar',BASE],str(repo),False,64*1024*1024,'source_archive'),
        *[(a,str(build),True,None,'compiler') for a in recipes[:23]],
        ([AR,'t',archive],str(build),False,2_000_000,'archive_table'),
        *[([AR,'p',archive,p],str(build),False,COMPILER_MEMBER,p) for p in members],
        *[(a,str(build),True,None,'compiler') for a in recipes[23:]],
        (['/usr/bin/x86_64-linux-gnu-readelf','-h','-W','-l',str(build/'focus')],str(build),False,2_000_000,'elf-headers.txt'),
        (['/usr/bin/x86_64-linux-gnu-readelf','-dW',str(build/'focus')],str(build),False,2_000_000,'elf-dynamic.txt'),
    ]
def clean_owned_receipt(group):
    need(type(group) is dict and set(group)=={'pid','body_completed','term_sent','kill_sent','initial_survivors','leader_reaped','absence_verified','status'} and type(group['pid']) is int and group['pid']>0 and type(group['initial_survivors']) is int and group['initial_survivors']==0 and group['body_completed'] is group['leader_reaped'] is group['absence_verified'] is True and group['term_sent'] is group['kill_sent'] is False and group['status']=='CLEAN','exact owned unreaped group and post-reap absence')
def validate_custody(role,name,context,log,ar,header,dynamic):
    records=role['command_custody'];expected=expected_custody_commands(context,name)
    need(type(records) is list and len(records)==len(expected)==51,'exact 51 closed command groups')
    raw_values={**ar,'source_tree':context['base_tree_raw'],'archive_table':(''.join(p+'\n' for p in ar)).encode('ascii'),'elf-headers.txt':header,'elf-dynamic.txt':dynamic}
    offset=0;compiler=0
    for rec,(argv,cwd,merged,cap,kind) in zip(records,expected):
        need(type(rec) is dict and set(rec)=={'argv','cwd','timeout','capture_cap','merged','output','exit','group'} and rec['argv']==argv and rec['cwd']==cwd and rec['merged'] is merged and type(rec['timeout']) is int and rec['timeout']==(180 if merged else 120) and type(rec['exit']) is int and rec['exit']==0,'exact per-command custody identity')
        clean_owned_receipt(rec['group'])
        value=rec['output']
        need(type(value) is dict and set(value)=={'bytes','sha256'} and type(value['bytes']) is int and value['bytes']>=0 and re.fullmatch('[0-9a-f]{64}',value['sha256']),'exact command capture digest')
        if merged:
            prefix=(shlex.join(argv)+'\n').encode();need(log[offset:offset+len(prefix)]==prefix,'exact compiler log prefix')
            offset+=len(prefix);cap=2_000_000-offset;need(cap>=0 and value['bytes']<=cap and offset+value['bytes']<=len(log),'bounded exact compiler log span')
            need(info(log[offset:offset+value['bytes']])==value,'exact merged output log bytes')
            offset+=value['bytes'];compiler+=1
        elif kind in raw_values:
            need(info(raw_values[kind])==value,'exact retained or reconstructed probe bytes')
        else:
            # The source archive is consumed and validated by the original
            # donor's exact complete leaf/tree inventory; its captured hash is
            # a receipt, not a second retained raw archive.
            need(kind=='source_archive' and value['bytes']>0,'bounded source archive observation')
        need(type(rec['capture_cap']) is int and rec['capture_cap']==cap and value['bytes']<=cap,'unchanged bounded command capture policy')
    need(compiler==25 and offset==len(log),'complete no-unowned-byte compiler log coverage')

def static_raw_role(files,name,role,context):
    f=lambda k:files['compiler/'+name+'/'+k]
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes','command_custody'} and role['phase']=='compile-only' and role['mode']==name,'exact typed static role')
    need(canon(role['clean_source'])==canon(context['clean']) and canon(role['source_before'])==canon(context['hooked']) and canon(role['source_after'])==canon(context['hooked']),'exact role clean and staged source')
    commands=expected_commands(context['work'],name)
    need(canon(role['recipes'])==canon(commands) and len(commands)==25,'exact independent argv')
    log_commands(f('compiler.log'),commands)
    ar=archive(f('libtriplebit_core.a'));need(list(ar)==[Path(p).name+'.o' for p in CORE_NAMES],'exact raw archive order')
    need(type(role['objects']) is dict and set(role['objects'])==set(CORE_NAMES),'exact core names')
    helper='tests/reg_focused.cpp'
    for owner,obj in list(role['objects'].items())+[(helper,role['entry'])]:
        member='focus.o' if owner==helper else Path(owner).name+'.o'
        need(type(obj) is dict and set(obj)=={'file','bytes','sha256','dependencies'} and obj['file']==member,'exact object receipt schema')
        body=f('focus.o') if owner==helper else ar[member]
        need(body[:4]==b'\x7fELF' and canon({k:obj[k] for k in ('bytes','sha256')})==canon(info(body)),'raw member object binding')
        expected=dep_receipt(f(member+'.d'),owner,member,context['projected'],context['work'],context['system_read'])
        need(canon(obj['dependencies'])==canon(expected),'exact dependency closure and source blobs')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'whole archive and ELF pins')
    validate_custody(role,name,context,f('compiler.log'),ar,f('elf-headers.txt'),f('elf-dynamic.txt'))
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF and fixed dependency names')
class Overflow(ValueError):
    def __init__(self,path,observed,prior,cap,kind):
        super().__init__('fixed cumulative static receipt cap HOLD')
        self.evidence={'kind':kind,'path':path,'observed_bytes':observed,'preceding_bytes':prior,'cap':cap}
def add_size(prior,path,size,cap=COMPILER_MEMBER):
    need(type(prior) is int and 0<=prior<=COMPILER_TOTAL and type(size) is int and size>0,'exact nonnegative accounted bytes')
    if size>cap:raise Overflow(path,size,prior,cap,'member')
    if size>COMPILER_TOTAL-prior:raise Overflow(path,size,prior,COMPILER_TOTAL,'aggregate')
    return prior+size
def identity_bytes(records):
    need(type(records) is dict and set(records)==set(ROLES[:len(records)]),'exact bound role prefix')
    # All raw role receipts already contain exact integer lengths. Fixed-width
    # digest bindings reserve the exact one identity member length even before
    # any compiler role, without predicting any compiler size.
    binding={}
    for name in ROLES:
        if name not in records:binding[name]={k:'0'*64 for k in ('archive_sha256','binary_sha256','entry_sha256','role_json_sha256')}
        else:
            v=records[name];binding[name]=v
            need(set(v)=={'archive_sha256','binary_sha256','entry_sha256','role_json_sha256'} and all(re.fullmatch('[0-9a-f]{64}',h) and h!='0'*64 for h in v.values()),'exact role digest binding')
    return canon({'kind':'REG_COMPILE_ONLY_4_CUMULATIVE','roles':binding,'native_authorized':False,'correctness':False,'benchmark':False})+b'\n'
def role_binding(files,name):
    f=lambda k:files['compiler/'+name+'/'+k]
    return {k:sha(f(path)) for k,path in [('archive_sha256','libtriplebit_core.a'),('binary_sha256','focus'),('entry_sha256','focus.o'),('role_json_sha256','role.json')]}
def snapshot_role(path):
    st=path.lstat();need(stat.S_ISDIR(st.st_mode),'ordinary evidence dir')
    return (st.st_dev,st.st_ino,st.st_mode,st.st_mtime_ns,st.st_ctime_ns)
def file_meta(path):
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size>0,'private regular nonempty evidence')
    return (st.st_dev,st.st_ino,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def collect_compiler(out,names):
    need(type(names) is tuple and names==ROLES[:len(names)],'closed role prefix')
    root=out/'compiler';root_before=snapshot_role(root)
    need({p.name for p in root.iterdir()}==set(names),'exact compiler prefix directory closure')
    files={};seen=set();total=add_size(0,'identity.json',len(identity_bytes({})))
    dirs={};meta={}
    for role in names:
        d=root/role;dirs[d]=snapshot_role(d);need(dirs[d][:2] not in seen,'distinct evidence dir');seen.add(dirs[d][:2])
        need({p.name for p in d.iterdir()}==CORE_RECEIPTS,'exact compiler evidence member closure')
        for n in sorted(CORE_RECEIPTS):
            q=d/n;k=q.relative_to(out).as_posix();a=file_meta(q)
            need(a[:2] not in seen,'distinct physical evidence identity');seen.add(a[:2]);meta[q]=a
            limit=2_000_000 if n.endswith(('.log','.txt','.d','.json')) else COMPILER_MEMBER
            total=add_size(total,k,a[4],limit)
            data=raw(q,limit);need(len(data)==a[4] and file_meta(q)==a,'exact quiescent raw metadata')
            files[k]=data
    need(snapshot_role(root)==root_before and all(snapshot_role(v)==a for v,a in dirs.items()) and all(file_meta(v)==a for v,a in meta.items()),'whole static prefix recheck')
    return files,total
def validate_prefix(repo,m,out,work,names):
    files,total=collect_compiler(out,names)
    records={}
    for name in names:
        role=strict_json(files['compiler/'+name+'/role.json'])
        static_raw_role(files,name,role,static_context(repo,m,name,work,out))
        records[name]=role_binding(files,name)
    check,total2=collect_compiler(out,names)
    need(check==files and total2==total,'exact unchanged static prefix before next role')
    return files,total,records
def final_collect(repo,m,out,work,source,checksums):
    want=ROOT_RECEIPTS|{'compiler'}|({'SHA256SUMS'} if checksums else set())
    need(stat.S_ISDIR(out.lstat().st_mode) and {p.name for p in out.iterdir()}==want,'closed final evidence root')
    files,total,records=validate_prefix(repo,m,out,work,ROLES)
    small=0
    for n in sorted(want-{'compiler'}):
        q=out/n;a=file_meta(q);b=raw(q,2_000_000 if n=='identity.json' else CAP)
        need(file_meta(q)==a and len(b)==a[4],'exact final raw metadata');files[n]=b
        if n!='identity.json':small+=len(b)
    need(small<=TOTAL,'unchanged separate small receipt cap')
    need(files['identity.json']==identity_bytes(records) and len(files['identity.json'])==len(identity_bytes({})),'exact one reserved identity, no repetition')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')==total<=COMPILER_TOTAL,'exact cumulative static total')
    need(strict_json(files['source.json'])==source and strict_json(files['cleanup.json'])=={'compile_only':True,'native_started':False,'work_absent':True} and not work.exists(),'exact closed source and cleanup state')
    need(strict_json(files['summary.json'])=={'status':'PASS_COMPILE_ONLY_PREFLIGHT','native_authorized':False,'correctness':False,'benchmark':False,'roles':list(ROLES),'compiler_bytes':total},'exact compile-only success summary')
    if checksums:
        expected=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==expected,'complete raw checksum closure')
    return files
def setup():
    repo=Path.cwd().resolve()
    spec=next(r for r in PINS['inputs'] if r['path']==PINS['compiler_path'])
    exact(repo/PINS['compiler_path'],{k:spec[k] for k in ('bytes','sha256')},2_000_000)
    m=load_module(repo/PINS['compiler_path'],'reg_exact_compile_only')
    need(m.BASE==BASE and m.TREE==TREE and m.PRODUCT_TREE==PRODUCT_TREE and list(m.ROLES)==list(ROLES) and m.CORE==CORE_NAMES and m.MEMBER==COMPILER_MEMBER and m.TOTAL==COMPILER_TOTAL,'exact donor compiler configuration')
    source=fixed_git_identity(repo,m);tools(m)
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    return repo,m,source,runner/'reg-compile-only-work',runner/'reg-compile-only-evidence'
def failure_line(exc,name,m):
    # No failure artifact or guessed bytes: only bounded typed metadata to job
    # log. A failure before completed member metadata explicitly says unavailable.
    rec={'status':'HOLD_COMPILE_ONLY','role':name,'error_type':type(exc).__name__,'observed':exc.evidence if isinstance(exc,Overflow) else ({'kind':'compiler_capture','cap':exc.cap,'observed_at_least':exc.observed_at_least} if isinstance(exc,m.CaptureOverflow) else None),'native_started':False}
    return 'REG_COMPILE_PREFLIGHT_FAILURE_ONLY '+json.dumps(rec,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def main():
    repo,m,source,work,out=setup();need(not work.exists() and not out.exists(),'fresh private roots')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);compiler=out/'compiler';compiler.mkdir(mode=0o700)
    record_json(out/'source.json',source)
    role=None
    try:
        for i,role in enumerate(ROLES):
            validate_prefix(repo,m,out,work,ROLES[:i])
            w=work/role;w.mkdir(mode=0o700);target=compiler/role;target.mkdir(mode=0o700)
            m.role(repo,source['head'],role,w,target)
            files,total,records=validate_prefix(repo,m,out,work,ROLES[:i+1])
        need(set(records)==set(ROLES),'exact all four role compiler receipts')
        (out/'identity.json').write_bytes(identity_bytes(records))
        tools(m);need(fixed_git_identity(repo,m)==source,'exact post source')
        need(all(not list((work/name).iterdir()) for name in ROLES),'exact compiler role scratch absent')
        shutil.rmtree(work);need(not work.exists(),'exact complete work cleanup')
        record_json(out/'cleanup.json',{'compile_only':True,'native_started':False,'work_absent':True})
        record_json(out/'summary.json',{'status':'PASS_COMPILE_ONLY_PREFLIGHT','native_authorized':False,'correctness':False,'benchmark':False,'roles':list(ROLES),'compiler_bytes':total})
        files=final_collect(repo,m,out,work,source,False)
        (out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())))
        final_collect(repo,m,out,work,source,True)
    except BaseException as exc:
        try:print(failure_line(exc,role,m),file=sys.stderr,flush=True)
        except OSError:pass
        raise
def artifact_gate():
    repo,m,source,work,out=setup()
    final_collect(repo,m,out,work,source,True)
if __name__=='__main__':
    if sys.argv==[sys.argv[0]]:main()
    elif sys.argv==[sys.argv[0],'--artifact-gate']:artifact_gate()
    else:raise SystemExit('fixed compile-only argv')
