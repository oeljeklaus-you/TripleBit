"""TLBC clean matched timing controller. Same-job static gate before any native launch."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex,resource,time,signal
from pathlib import Path,PurePosixPath
if not __debug__:raise RuntimeError("optimized Python disables checks")
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
PRODUCT_TREE="02c6678c01e81f75e7d0a1a2dd1c0bf56b2b719e"
BRANCH="validation/tlbc-v5-separate-tu-terminal-focused-20270102"
FOLDER=".github/benchmarks/tlbc-clean-compile"
WORKFLOW=".github/workflows/tlbc-v5-separate-tu-terminal-focused.yml"
ADAPTER=FOLDER+"/controller.py"
PINS=json.loads("{\"macro\":\"TRIPLEBIT_PRIVATE_TERMINAL_BGP_LIVE_COLUMNS\",\"helper_path\":\".github/benchmarks/tlbc-clean-compile/clean_driver.cpp\",\"product\":[{\"path\":\"src/query/execution.cpp\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"96a34a9b1513a47cb69285e684a61346e5377af8\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"71069ee39da9281f547c79f5dfae697ee520c09158684f4497265bce34fb64a9\"},{\"path\":\"CMakeLists.txt\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"cab80cb229d695ff126cf67ff5274fbf353a5517\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"62c08fa40a0a65f6b1072b1d9d9e54ace5e7f68f197a9c0dabb8af38794480ab\"},{\"path\":\"Makefile\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"3930aa23a88b3b4cb920b3963cc6e7f80af26e20\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"e6de94a5b37d49f529474738b221b621c94ed48df24ac17e69af700e708e0592\"}],\"added\":{\".github/benchmarks/tlbc-clean-compile/fixtures.hpp\":{\"bytes\":4292,\"sha256\":\"ab706363e7fb3c9e8bcea4cf12bfe5795e0a5adfcf319ea763ff833d846e0603\",\"git_blob\":\"b76001f71bab85308c4144b64e39bceef8d42e4e\"},\".github/benchmarks/tlbc-clean-compile/legacy23.cpp\":{\"bytes\":4902,\"sha256\":\"99674b9e7b15494d1612dbb9c97adaa43b8073bb8c7cf49568c9b8629427d52a\",\"git_blob\":\"bd587f11679922b62d542cdaf5de72837703fd54\"},\".github/benchmarks/tlbc-clean-compile/legacy14.cpp\":{\"bytes\":10500,\"sha256\":\"207d48ed5231f26f3528246906bc91aafadbdd812296d2240261c49414b489c5\",\"git_blob\":\"2bb518339d75807adbf09dca8b1aadde95ed87e7\"},\".github/benchmarks/tlbc-clean-compile/timing_specs.hpp\":{\"bytes\":931,\"sha256\":\"f2f79d24ff7fdcb8d83cc4615c157fa078744033a7ba2f6c8f4aab6a10f7d441\",\"git_blob\":\"57d5160f46d1f5775390ad5e9bb1b89e665698af\"},\".github/benchmarks/tlbc-clean-compile/clean_driver.cpp\":{\"bytes\":20426,\"sha256\":\"98e11430e336f6408a0db1e0b6b2d548afb058ad9a18e523a1e53cd7fbf5cc70\",\"git_blob\":\"1a4436bab53d57bfbbdff6f96af258224dd92cff\"},\".github/benchmarks/tlbc-clean-compile/legacy23_receiver.py\":{\"bytes\":3833,\"sha256\":\"96049bf89915e120ca0b499e8fe4bc37d72af13e0c99fa15a3d36e80798bb388\",\"git_blob\":\"74c8f7b19f81b27db8a940ad20293068dabceed6\"},\".github/benchmarks/tlbc-clean-compile/legacy14_receiver.py\":{\"bytes\":8474,\"sha256\":\"e84d0161352eb13b060cec5af5eed26dbf73718df9ce6feef2e532ccb48c45ce\",\"git_blob\":\"80b853cd34af666dc00655de5f21107c80287c73\"},\".github/benchmarks/tlbc-clean-compile/WORKLOAD-DESIGN.json\":{\"bytes\":12044,\"sha256\":\"8b55062445ad36692f482af6a0fd947efb5dc731edfc3c9ccf2655a659602246\",\"git_blob\":\"2a0fc850cda2151ea6cf36123033f4772aeba473\"},\".github/benchmarks/tlbc-clean-compile/MATRIX.json\":{\"bytes\":3821,\"sha256\":\"12ccec1ddecc36dff81c63e4b3376ded8736e53f55ee8f2ef1c3b0c7d8b05749\",\"git_blob\":\"7ef14624f044a5ca01c1454749479974240638a7\"},\".github/benchmarks/tlbc-clean-compile/ROUTE-EXPECTED.json\":{\"bytes\":31410,\"sha256\":\"d48d832d1bea042b7bd088196552c5d1b8e075007d4cb1ffc9286a793d08049a\",\"git_blob\":\"e9dacc1b21d237d4133912c5f585e582ea22dd0a\"},\".github/benchmarks/tlbc-clean-compile/observer.hpp\":{\"bytes\":802,\"sha256\":\"a3f41b4797d888c1233ccd8b3bf888f7627c2daac3b3ed46d3779ab7d4d277b2\",\"git_blob\":\"466c278d8ff16f1d2620691d44439c3ec247c6d7\"},\".github/benchmarks/tlbc-clean-compile/DIAGNOSTIC-ONLY-EDITS.json\":{\"bytes\":3559,\"sha256\":\"7cb55ee52061f2f39749407ec61a774b96d75815309a4e9911d6fa5e2327c5f5\",\"git_blob\":\"1f91f0972a3ff5a0d27bdfe1d356ca516f316175\"},\".github/benchmarks/tlbc-clean-compile/receive_timing.py\":{\"bytes\":3342,\"sha256\":\"acdec1e2ea2b56814a3dfec652e64ee60f927054ac141dda88f245bb947401fb\",\"git_blob\":\"1ffdc65fa5867b66f9afb25e15a118e0b5952219\"},\".github/benchmarks/tlbc-clean-compile/compile.py\":{\"bytes\":13397,\"sha256\":\"cdcb230c959a68cff05a7a9d9f4c1807bd131c84a2cc41e7b2f310a2369fe8d6\",\"git_blob\":\"481e2024bafc311d71f6b6d693c0c7f5139aadae\"},\"src/query/tlbc_terminal.cpp\":{\"bytes\":9559,\"sha256\":\"d22f456f702216b259781d5016300945db7e2e7faa6360594441d4abf892dddb\",\"git_blob\":\"4e7b5119e392e1b611076eb473178068e37e7c70\"}}}")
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
         os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='qualify' and os.environ.get('TLBC_GROUP') is None and re.fullmatch(r'[1-9][0-9]*',os.environ.get('GITHUB_RUN_ID','')),'exact first-created compile-only provider identity')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000))
    want={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH}
    need(canon({k:event[k] for k in want})==canon(want),'actual first-created push flags')
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent and parent tree')
    additions=set(PINS['added'])|{ADAPTER,WORKFLOW}
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(len(paths)==20 and set(paths)=={'A\t'+p for p in additions}|{'M\t'+x['path'] for x in PINS['product']},'exact 3 modified and 17 added files')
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
        need(b'TRIPLEBIT_DIAGNOSTIC_TLBC' not in b and b'tlbc-clean-compile/' not in b,'no new diagnostic overlay in product')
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
    need(set(changed)=={'src/query/execution.cpp','src/query/tlbc_terminal.cpp'} and set(changed)<=allowed|{'src/query/tlbc_terminal.cpp'},'exact intended execution wrapper and new terminal object deltas')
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
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','source_restored','objects','archive','entry','binary','needed','recipes'} and role['phase']=='compile_only' and type(role['mode']) is int and role['mode']==mode,'exact typed static role')
    need(canon(role['clean_source'])==canon(context['clean']) and canon(role['source_before'])==canon(context['hooked']) and canon(role['source_after'])==canon(context['hooked']) and canon(role['source_restored'])==canon(context['clean']),'external exact current clean source inventory')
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

CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/tlbc_terminal.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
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
    need(len(project)==1508 and len(dirs)==54 and all(project[p['path']]==p['new_blob'] for p in PINS['product']),'exact clean inventory')
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(name,binary,header,dynamic):
        path=output/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact readelf metadata')
        return needed
    packet=strict_json(raw(repo/FOLDER/'DIAGNOSTIC-ONLY-EDITS.json',2_000_000))
    frozen=json.loads("{\"src/query/algebra.cpp\":[\"75e0698d0219202fc8224f30b7c150a4bb46d258\",\"3764f0fb017a76635c394bad4ffcc49ae451d578\",2],\"src/query/tlbc_terminal.cpp\":[\"4e7b5119e392e1b611076eb473178068e37e7c70\",\"54d7a08a024e687d02d92d8ede4c22cf45260adb\",6],\"src/query/query_functions.hpp\":[\"4512eb7a2bdc48332f990226dad06aa6ab627ae6\",\"d10b295e3402eb2ccad91d2162c113755dc10d44\",1]}")
    need(set(packet)=={'overlays'} and len(packet['overlays'])==3,'exact three overlay packet')
    observed={v['source']:[v['base']['git_blob'],v['hook']['git_blob'],len(v['edits'])] for v in packet['overlays']}
    need(canon(observed)==canon(frozen) and all(project[k]==v[0] for k,v in frozen.items()),'exact diagnostic-only source bindings')
    projected={**project,**{k:v[1] for k,v in frozen.items()}}
    return {'head':head,'tree':tree,'clean':source_receipt(project,dirs),'hooked':source_receipt(projected,dirs),'projected':projected,'work':work,'system_read':system_read,'elf_read':elf_read}
def summary_identity(roles,files):
    a,b=roles['off'],roles['on']
    # New V5 diagnostic-only role archives must be independently checked; historical V3 pins do not apply.
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean roles')
    need(all(canon(a['objects'][p]['dependencies'])==canon(b['objects'][p]['dependencies']) for p in CORE_NAMES),'exact same core dependencies')
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'compiler_only':True,'generated_binary_executed':False}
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

# Raw static receipt closure uses the independently reviewed B1 V3 receiver
# grammar. Same-job system and ELF witnesses are independently rebound by the
# already allowed, fixed compiler donor tools; no generated executable runs.
def cgroup_receipt(raw):
    return cg_validate_witness(raw)

NATIVE_RECEIPTS={'inherited-limits.json','process-group-cleanup.json','actual-process-limits.txt','observed-cgroup.txt','stdout','stderr','resource.txt','exit-status.txt','binary-after.sha256','receipt.json','scratch-witness.json'}
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json','host.json'}
NATIVE_ORDER=('0-off','1-on')
NATIVE_MODES=(0,1)
NATIVE_TOTAL=1024*1024
HOST_CGROUP=('memory.max','memory.swap.max','cpu.max','pids.max','cpuset.cpus.effective')
RUNTIME_TOOLS=('/usr/bin/timeout','/usr/bin/time','/usr/bin/prlimit','/lib64/ld-linux-x86-64.so.2')
def bounded_read(path,cap,optional=False):
    try:
        with Path(path).open('rb') as f:b=f.read(cap+1)
    except FileNotFoundError:
        need(optional,'required host indicator unavailable '+str(path));return 'unavailable'
    need(0<len(b)<=cap,'bounded host indicator')
    return b.decode('ascii','strict')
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
def provider_identity(head,event,context):
    return {'repository':'oeljeklaus-you/TripleBit','first_push':event,'head':head,'parent':BASE,'tree':context['tree'],
            'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':1,'job':'qualify',
            'runner_os':'Linux','runner_arch':os.environ.get('RUNNER_ARCH')}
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
            cap=2_000_000 if rel.startswith('compiler/') and (n.endswith('.d') or n in ('compiler.log','role.json')) else STATIC_MEMBER if rel.startswith('compiler/') else CAP
            files[rel]=raw(p,cap,n in ('stdout','stderr'))
    need(set(files)==want and observed==dirs,'exact closed raw artifact inventory')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static including identity <=32MiB')
    need(sum(len(v) for k,v in files.items() if not k.startswith('compiler/'))<=NATIVE_TOTAL,'native including all root files <=1MiB')
    return files
def static_files(output):
    return collect_set(output,{'compiler/'+r+'/'+n for r in ('off','on') for n in CORE_RECEIPTS}|{'identity.json'})
def verify_static(files,context):
    roles={name:strict_json(files['compiler/'+name+'/role.json']) for name in ('off','on')}
    for name,mode in (('off',0),('on',1)):
        role=roles[name];static_raw_role(files,name,mode,role,context)
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==23 and all(exact_compile_defines(argv,mode) for argv in lines),'uniform exact role compiler flags')
    ident=summary_identity(roles,files)
    need(canon(strict_json(files['identity.json']))==canon(ident),'exact raw static identity')
    return roles
def native_receipt(files,name,pin,mode,receiver,roster,host):
    f=lambda k:files['native/'+name+'/'+k]
    r=strict_json(f('receipt.json'));group=strict_json(f('process-group-cleanup.json'))
    need(type(r) is dict and set(r)=={'binary','stdout','exit','max_rss_kib','resource_only','benchmark','argv_count','status','elapsed_ns','ordinal','mode','pid','binary_inode'} and
         canon(r['binary'])==canon(pin) and canon(r['stdout'])==canon(info(f('stdout'))) and type(r['exit']) is int and r['exit']==0 and
         r['resource_only'] is False and r['benchmark'] is False and type(r['argv_count']) is int and r['argv_count']==1 and r['status']=='PASS_NATIVE_QUALIFICATION_PACKET' and
         type(r['mode']) is int and r['mode']==mode and type(r['ordinal']) is int and r['ordinal']==NATIVE_ORDER.index(name) and
         type(r['pid']) is int and r['pid']>0 and type(r['elapsed_ns']) is int and 0<r['elapsed_ns']<=175_000_000_000 and
         type(r['binary_inode']) is list and len(r['binary_inode'])==2 and all(type(x) is int and x>0 for x in r['binary_inode']),'exact native timing receipt')
    expected_group={'pid':r['pid'],'body_completed':True,'term_sent':False,'kill_sent':False,'initial_survivors':0,'leader_reaped':True,'absence_verified':True,'status':'CLEAN'}
    need(canon(group)==canon(expected_group),'exact clean owned-group custody')
    need(f('exit-status.txt')==b'0\n' and f('stderr')==b'' and f('binary-after.sha256')==(pin['sha256']+'\n').encode('ascii'),'exact native exit/stderr/hash')
    need(type(r['max_rss_kib']) is int and r['max_rss_kib']==resource_ok(f('resource.txt')),'exact native max RSS witness')
    actual_limit_rows(f('actual-process-limits.txt'))
    inherited=strict_json(f('inherited-limits.json'))
    need(type(inherited) is dict and set(inherited)=={'as','fsize'},'closed inherited limit types')
    for key,want in (('as',[268435456,1073741824]),('fsize',[65536,65536])):
        i=inherited[key]
        need(type(i) is dict and set(i)=={'inherited','requested'} and canon(i['requested'])==canon(want) and type(i['inherited']) is list and len(i['inherited'])==2 and all(type(a) is int and (a==resource.RLIM_INFINITY or a>=b) for a,b in zip(i['inherited'],want)),'inherited limit not raised')
    cg=cgroup_receipt(f('observed-cgroup.txt'))
    need(canon(cg)==canon({'normalized':host['cgroup'],'evidence':host['cgroup_evidence']}),'exact same host raw cgroup ancestry witness')
    validate_scratch_receipt(strict_json(f('scratch-witness.json')))
    parsed=receiver.qualify(f('stdout'),mode)
    return r,parsed
TOTAL=NATIVE_TOTAL
def scratch_snapshot(root):
    # Observation only: hard per-file limit is RLIMIT_FSIZE. The total is a
    # conservative sampled cap, never claimed to be a kernel aggregate limit.
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    root_stat=os.fstat(fd)
    need(stat.S_ISDIR(root_stat.st_mode) and stat.S_IMODE(root_stat.st_mode)==0o700 and root_stat.st_uid==os.getuid(),'exact private scratch owner/mode')
    total=count=dirs=largest=0
    def visit(dfd,depth):
        nonlocal total,count,dirs,largest
        need(depth<=8,'bounded scratch nesting')
        with os.scandir(dfd) as entries:
            for item in entries:
                n=item.name
                need(n not in ('.','..') and (depth>0 or n=='tlbc-clean-analyzed'),'only intended analyzed scratch child')
                try:st=os.stat(n,dir_fd=dfd,follow_symlinks=False)
                except FileNotFoundError:continue
                need(st.st_uid==root_stat.st_uid and st.st_dev==root_stat.st_dev,'same owned scratch filesystem')
                need(depth!=0 or stat.S_ISDIR(st.st_mode),'analyzed scratch top child must be directory')
                if stat.S_ISDIR(st.st_mode):
                    dirs+=1;need(dirs<=64,'bounded scratch directory count')
                    try:child=os.open(n,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=dfd)
                    except FileNotFoundError:continue
                    try:
                        opened=os.fstat(child)
                        need((opened.st_dev,opened.st_ino)==(st.st_dev,st.st_ino),'exact scratch directory identity')
                        visit(child,depth+1)
                    finally:os.close(child)
                else:
                    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<=st.st_size<=CAP,'bounded ordinary scratch member')
                    count+=1;total+=st.st_size;largest=max(largest,st.st_size)
                    need(count<=256 and total<=TOTAL,'bounded observed aggregate scratch')
    try:visit(fd,0)
    finally:os.close(fd)
    return {'bytes':total,'files':count,'dirs':dirs,'member':largest}
def scratch_fold(w,current):
    need(type(current) is dict and set(current)=={'bytes','files','dirs','member'} and all(type(v) is int and v>=0 for v in current.values()),'typed sampled scratch')
    need(current['bytes']<=TOTAL and current['files']<=256 and current['dirs']<=64 and current['member']<=CAP and current['member']<=current['bytes'],'bounded sampled scratch maxima')
    need(current['bytes']<=current['files']*current['member'] and (current['files']==0 or current['dirs']>0) and (current['files']!=0 or current['bytes']==current['member']==0) and (current['bytes']==0 or (current['member']>0 and current['files']>0)),'feasible sampled scratch counts/maxima')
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
    need(v['fresh_empty'] is v['empty_after_group'] is v['removed'] is v['aggregate_sampled_not_hard'] is True,'exact analyzed scratch custody')
    need(type(v['samples']) is int and 1<=v['samples']<=20000,'bounded scratch sampling')
    scratch_fold({'samples':0,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0},{k:v['max_'+k] for k in ('bytes','files','dirs','member')})
def scratch_models():
    w={'samples':0,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0}
    scratch_fold(w,{'bytes':1,'files':1,'dirs':1,'member':1});scratch_fold(w,{'bytes':0,'files':0,'dirs':0,'member':0})
    good={**w,'fresh_empty':True,'empty_after_group':True,'removed':True,'aggregate_sampled_not_hard':True};validate_scratch_receipt(good)
    for key,value in [('max_bytes',TOTAL+1),('max_member',CAP+1),('max_files',257),('max_dirs',65),('samples',0),('removed',False),('aggregate_sampled_not_hard',False),('max_bytes',True)]:
        try:validate_scratch_receipt({**good,key:value})
        except ValueError:pass
        else:raise AssertionError('invalid scratch witness accepted')
    zero={**good,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0}
    validate_scratch_receipt(zero)
    # Maxima are independently observed across samples: enforce only relations
    # that remain necessary across all samples. Zero-byte regular files valid.
    validate_scratch_receipt({**zero,'max_files':1,'max_dirs':1})
    for changes in ({'max_bytes':1,'max_member':1,'max_files':0,'max_dirs':0},{'max_bytes':1,'max_member':0,'max_files':1,'max_dirs':1},{'max_bytes':3,'max_member':1,'max_files':2,'max_dirs':1},{'max_bytes':0,'max_member':0,'max_files':1,'max_dirs':0}):
        try:validate_scratch_receipt({**zero,**changes})
        except ValueError:pass
        else:raise AssertionError('impossible scratch maxima accepted')
    # Mock exact immediate top-level file. No actual filesystem reads/writes.
    from types import SimpleNamespace
    from unittest.mock import Mock,patch
    root=SimpleNamespace(st_mode=stat.S_IFDIR|0o700,st_uid=100,st_dev=10,st_ino=20)
    impostor=SimpleNamespace(st_mode=stat.S_IFREG|0o600,st_uid=100,st_dev=10,st_ino=21,st_nlink=1,st_size=8)
    scan=Mock();scan.__enter__=Mock(return_value=iter([SimpleNamespace(name='tlbc-clean-analyzed')]));scan.__exit__=Mock(return_value=False)
    with patch.object(os,'open',return_value=3),patch.object(os,'fstat',return_value=root),patch.object(os,'getuid',return_value=100),patch.object(os,'scandir',return_value=scan),patch.object(os,'stat',return_value=impostor),patch.object(os,'close') as close:
        try:scratch_snapshot(Path('/unused'))
        except ValueError:pass
        else:raise AssertionError('top-level ordinary file accepted as analyzed directory')
        close.assert_called_once_with(3)
def run_timing_role(src,pin,name,mode,ordinal,out,m,receiver,roster,custody,copyroot,aggregate_deadline):
    out.mkdir();cap_witness(out)
    scratch=copyroot/('private-cwd-'+name);scratch.mkdir(mode=0o700)
    need(scratch_snapshot(scratch)=={'bytes':0,'files':0,'dirs':0,'member':0},'exact initial empty scratch')
    witness={'fresh_empty':True,'samples':0,'max_bytes':0,'max_files':0,'max_dirs':0,'max_member':0}
    need(stat.S_IMODE(src.lstat().st_mode)==0o644,'static ELF nonexecuting mode')
    exact(src,pin,m.MEMBER)
    binary=copyroot/name
    with binary.open('xb') as dest:dest.write(raw(src,m.MEMBER))
    binary.chmod(0o644);exact(binary,pin,m.MEMBER)
    snap=binary.lstat();static=src.lstat()
    need((snap.st_dev,snap.st_ino)!=(static.st_dev,static.st_ino) and snap.st_nlink==1,'distinct private role ELF')
    binary.chmod(0o500);need(stat.S_IMODE(binary.lstat().st_mode)==0o500,'private execute mode')
    exact(binary,pin,m.MEMBER)
    argv=['/usr/bin/timeout','--signal=TERM','--kill-after=5s','175s','/usr/bin/time','-v','-o',str(out/'resource.txt'),*limit_argv(),str(binary),'--qualify']
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        start_ns=time.monotonic_ns();started=start_ns/1e9
        need(start_ns+180_000_000_000<=aggregate_deadline,'aggregate qualification time available before launch')
        child=subprocess.Popen(argv,cwd=scratch,env=native_env(scratch),stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True)
        custody['native_started']=True;custody['absence_verified']=False
        body_ok=False;first_error=None;elapsed=None
        try:
            body_ok=wait_body_scratch(child.pid,started+175,scratch,witness)
            elapsed=time.monotonic_ns()-start_ns
            body_ok=body_ok and 0<elapsed<=175_000_000_000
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
            except BaseException as cleanup_error:preserve_first(first_error,cleanup_error)
        if first_error is not None:raise first_error
        need(group['status']=='CLEAN' and group['absence_verified'] and code is not None,'timing group cleanup HOLD')
    need(scratch_snapshot(scratch)=={'bytes':0,'files':0,'dirs':0,'member':0},'exact actual scratch absent after owned group')
    scratch.rmdir();need(not scratch.exists(),'exact removed private cwd')
    witness.update({'empty_after_group':True,'removed':True,'aggregate_sampled_not_hard':True})
    validate_scratch_receipt(witness);record_json(out/'scratch-witness.json',witness)
    (out/'exit-status.txt').write_text(str(code)+'\n')
    exact(src,pin,m.MEMBER);exact(binary,pin,m.MEMBER)
    after=binary.lstat();need((after.st_dev,after.st_ino,after.st_nlink)==(snap.st_dev,snap.st_ino,1),'same private ELF identity')
    (out/'binary-after.sha256').write_text(pin['sha256']+'\n')
    stdout=raw(out/'stdout',CAP,True)
    receiver.qualify(stdout,mode)
    rss=check_result(stdout,raw(out/'stderr',CAP,True),lambda b:need(b==stdout,'raw role bytes'),code,raw(out/'resource.txt'))
    receipt={'binary':pin,'stdout':info(stdout),'exit':0,'max_rss_kib':rss,'resource_only':False,'benchmark':False,'argv_count':1,
             'status':'PASS_NATIVE_QUALIFICATION_PACKET','elapsed_ns':elapsed,'ordinal':ordinal,'mode':mode,'pid':child.pid,'binary_inode':[snap.st_dev,snap.st_ino]}
    final_role_receipt(out,receipt,started+180)
    return receipt
def verify_all(files,context,receiver,roster,source,host_current,checksums):
    roles=verify_static(files,context)
    need(canon(strict_json(files['source.json']))==canon(source),'exact current source/provider receipt')
    host=strict_json(files['host.json'])
    need(type(host) is dict and set(host)=={'observations','elapsed_ns'} and type(host['observations']) is list and len(host['observations'])==6 and
         type(host['elapsed_ns']) is int and 0<host['elapsed_ns']<=360_000_000_000,'exact bounded host/qualification receipt')
    labels=['before']+[z for name in NATIVE_ORDER for z in ('before-'+name,'after-'+name)]+['after']
    need(all(canon(x)==canon({'label':label,'state':host_current}) for x,label in zip(host['observations'],labels)),'unchanged actual host evidence')
    rec=[];raws=[]
    for name,mode in zip(NATIVE_ORDER,NATIVE_MODES):
        role=('off','on')[mode]
        r,p=native_receipt(files,name,roles[role]['binary'],mode,receiver,roster,host_current)
        rec.append(r);raws.append(files['native/'+name+'/stdout'])
    need(len({tuple(r['binary_inode']) for r in rec})==2 and len({r['pid'] for r in rec})==2,'two distinct private ELF inodes and owned groups')
    need(sum(r['elapsed_ns'] for r in rec)<=min(host['elapsed_ns'],350_000_000_000),'actual two-role body within aggregate qualification wall')
    want={'status':'QUALIFICATION_COMPLETE_CORRECTNESS_ONLY','performance_claim':False,'native':True,'qualification_only':True,
          'metrics':receiver.compare_qual(*raws),'resource_max_rss_kib':[r['max_rss_kib'] for r in rec]}
    need(canon(strict_json(files['summary.json']))==canon(want),'exact independently replayed packet summary')
    need(canon(strict_json(files['cleanup.json']))==canon({'both_static_complete':True,'work_absent':True,'copyroot_absent':True,'both_groups_absent':True}),'exact cleanup record')
    if checksums:
        expected=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==expected,'exact full raw checksum')
    return want
def full_set(checksums):
    want=ROOT_RECEIPTS|{'compiler/'+r+'/'+n for r in ('off','on') for n in CORE_RECEIPTS}|{'native/'+r+'/'+n for r in NATIVE_ORDER for n in NATIVE_RECEIPTS}
    if checksums:want.add('SHA256SUMS')
    need(len(want)==(88 if checksums else 87),'exact 88 full members')
    return want
def main(verify):
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve();runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'tlbc-clean-compile-work';out=runner/'tlbc-v5-separate-tu-terminal-focused-receipts';copyroot=runner/'tlbc-v5-separate-tu-terminal-focused-private'
    head,event=source_identity(repo);m=load_module(repo/FOLDER/'compile.py','tlbc_clean_compiler')
    receiver=load_module(repo/FOLDER/'receive_timing.py','tlbc_timing_receiver')
    roster=strict_json(raw(repo/FOLDER/'MATRIX.json'));need(type(roster) is list and len(roster)==14,'exact frozen roster')
    need(canon(roster)==canon(receiver.ROSTER),'exact receiver roster parity');tools(m);context=static_context(repo,m,head,work,out)
    source=provider_identity(head,event,context);need(source['runner_arch']=='X64','expected provider architecture')
    if verify:
        need(not work.exists() and not copyroot.exists(),'no private work survivor')
        verify_all(collect_set(out,full_set(True)),context,receiver,roster,source,host_state(m),True);return
    need(not work.exists() and not out.exists() and not copyroot.exists(),'fresh compile/native paths')
    # Fail before any compiler command if the actual runner's required
    # hierarchy cannot be discovered. A compatible prior host-only runner
    # is not a substitute for this job's live evidence.
    actual_cgroup()
    work.mkdir();(out/'compiler').mkdir(parents=True)
    custody={'native_started':False,'absence_verified':True}
    try:
        roles={}
        for name,mode in (('off',0),('on',1)):
            dest=out/'compiler'/name;dest.mkdir()
            roles[name]=m.role(repo,head,mode,'compile_only',work,dest)
        need(not (work/'source').exists() and not (work/'build').exists(),'clean role staging removed')
        work.rmdir()
        partial={str(p.relative_to(out)):m.read(p,m.LOG if p.suffix=='.d' or p.name in ('compiler.log','role.json') else m.MEMBER) for p in out.rglob('*') if p.is_file()}
        identity=summary_identity(roles,partial);record_json(out/'identity.json',identity)
        roles=verify_static(static_files(out),context) # Both static roles verified before native.
        group_models();scratch_models() # Pure mock only.
        native=out/'native';native.mkdir();copyroot.mkdir();obs=[];rec=[];raws=[]
        start=time.monotonic_ns();baseline=host_state(m)
        def observe(label):
            actual=host_state(m);need(canon(actual)==canon(baseline),'same actual host evidence')
            obs.append({'label':label,'state':actual})
        observe('before')
        for i,(name,mode) in enumerate(zip(NATIVE_ORDER,NATIVE_MODES)):
            need(time.monotonic_ns()-start<360_000_000_000,'aggregate qualification watchdog')
            observe('before-'+name)
            role=('off','on')[mode]
            r=run_timing_role(out/'compiler'/role/'focus',roles[role]['binary'],name,mode,i,native/name,m,receiver,roster,custody,copyroot,start+360_000_000_000)
            rec.append(r);raws.append(raw(native/name/'stdout'));observe('after-'+name)
        observe('after');elapsed=time.monotonic_ns()-start
        need(0<elapsed<=360_000_000_000 and sum(x['elapsed_ns'] for x in rec)<=min(elapsed,350_000_000_000),'exact aggregate qualification deadline')
        need(custody['absence_verified'],'actual clean native closure');shutil.rmtree(copyroot)
        record_json(out/'source.json',source)
        record_json(out/'host.json',{'observations':obs,'elapsed_ns':elapsed})
        record_json(out/'cleanup.json',{'both_static_complete':True,'work_absent':True,'copyroot_absent':True,'both_groups_absent':True})
        record_json(out/'summary.json',{'status':'QUALIFICATION_COMPLETE_CORRECTNESS_ONLY','performance_claim':False,'native':True,'qualification_only':True,
                                       'metrics':receiver.compare_qual(*raws),'resource_max_rss_kib':[r['max_rss_kib'] for r in rec]})
        files=collect_set(out,full_set(False));verify_all(files,context,receiver,roster,source,host_state(m),False)
        (out/'SHA256SUMS').write_bytes(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())).encode('ascii'))
        verify_all(collect_set(out,full_set(True)),context,receiver,roster,source,host_state(m),True)
    finally:
        if custody['absence_verified']:
            if work.exists():shutil.rmtree(work)
            if copyroot.exists():shutil.rmtree(copyroot)
    need(not work.exists() and not copyroot.exists(),'private work absence')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--verify']),'fixed qualification controller argv')
    main(sys.argv[1:]==['--verify'])
