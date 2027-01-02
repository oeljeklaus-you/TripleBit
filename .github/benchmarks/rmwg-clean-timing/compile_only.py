"""RMWG CLEAN matched compiler-only controller. No generated binary execution."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
PRODUCT_TREE="5761b78c7bf9b390fa2e39b65024301826e6a828"
BRANCH="validation/rmwg-bounded-star-separate-tu-clean-compile-20270102"
FOLDER=".github/benchmarks/rmwg-clean-timing"
WORKFLOW=".github/workflows/rmwg-bounded-star-separate-tu-clean-compile.yml"
ADAPTER=FOLDER+"/compile_only.py"
PINS=json.loads("{\"macro\":\"TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP\",\"helper_path\":\".github/benchmarks/rmwg-clean-timing/timing_driver.cpp\",\"product\":[{\"path\":\"src/storage/graph.hpp\",\"old_blob\":\"597cec6b4f2e830e7920150bee26806b444e2dd9\",\"new_blob\":\"26662e3cdc7afc3f92c04170a1b5790934d24dd5\",\"old_sha256\":\"a30c454dc9b82301d02719a9e8a908835155853516f985628eadfea17386850c\",\"new_sha256\":\"7652b9eab5b9def7c9cfb3b8dbe799e76584eaec52a384fa15806785dc4a74ff\"},{\"path\":\"src/query/execution.cpp\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"4d5f20c00195b7426cdb92cdc966c16fa6dd4dad\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"c43789f5b67d2c9b486efe1c0c28443394d1de0dd24fff8dfead092abb583a2c\"},{\"path\":\"CMakeLists.txt\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"2e40e7529ef500e55e357ea88cfdfcd06255efc6\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"395f22baa57601086a78c6fd30b8db68e5a91976d31456491a8d044de34edc7f\"},{\"path\":\"Makefile\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"d6f5f6e13ce3dbbfbe690c2432bb0b285f6d9ebc\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"a79d294f55e33bc3752fb05b5ba282cc83651ff146439e96f74dc55df885ee0f\"}],\"product_added\":[\"src/storage/rmwg_window.cpp\",\"src/query/rmwg_root.hpp\",\"src/query/rmwg_root.cpp\"],\"added\":{\".github/benchmarks/rmwg-clean-timing/fixtures.hpp\":{\"sha256\":\"25d728e9ce01f6289c9782856c262e78092432607901dcb357d8b71ab2bb952b\",\"bytes\":5837,\"git_blob\":\"045df771693e9ba0ae7b426fb290302b0bc4d302\"},\".github/benchmarks/rmwg-clean-timing/timing_driver.cpp\":{\"sha256\":\"a21220cf287247b4863397d65f7e68f5396414f883595e1d2e26e9aeae33afc9\",\"bytes\":16057,\"git_blob\":\"f2e11faeb53b267668a9a8a27e33361a0a2741a1\"},\".github/benchmarks/rmwg-clean-timing/timing_receiver.py\":{\"sha256\":\"3d39e882d8c47a800a79610c4dd287e01d2c681d85bebbd778d9cf60d2826242\",\"bytes\":7185,\"git_blob\":\"c57bbeac244f1a6477b95bb352057cef0f6acbf1\"},\".github/benchmarks/rmwg-clean-timing/ROSTER.json\":{\"sha256\":\"a5e1d22d68aa3de52cac81e093a05827f36e8606c2d5c239aa2efc2ebf0436a0\",\"bytes\":7540,\"git_blob\":\"dcf500cd1d47774958c62018a9a5803636a82e72\"},\".github/benchmarks/rmwg-clean-timing/compile.py\":{\"sha256\":\"df59a888c6ddc1ca2427059f64f4c0fce8e358531dd3e6ee651b35bc9acf960b\",\"bytes\":13527,\"git_blob\":\"f6942e1a7ce07d0f839fb11fffe15fd48af8bda8\"},\".github/benchmarks/rmwg-clean-timing/generic_codegen_gate.py\":{\"sha256\":\"2eac3b04d89fc1d70e6e5b659440487a8851e539b715201ae1620164c1ed9907\",\"bytes\":16942,\"git_blob\":\"4ebf97bcb70e211c32d1259ffe941f5e84995057\"},\"src/storage/rmwg_window.cpp\":{\"bytes\":9395,\"sha256\":\"acb4235d8fb6689d534a4563d788ed7523ce755bc0037b1cbe72cf6417c85698\",\"git_blob\":\"8417480a43de1a56ae6e963862f342733037ece5\"},\"src/query/rmwg_root.hpp\":{\"bytes\":556,\"sha256\":\"1614a950783ed1c99b053d4f6edee16dd7c727e6bd1f0f49adb62108b6d9c678\",\"git_blob\":\"6d09c8531ec163faad66389b4781dba3735afe4a\"},\"src/query/rmwg_root.cpp\":{\"bytes\":10733,\"sha256\":\"787793ef42ffa1e1eb53e022b8be6e81d5331f32575a48401d1c305bcaf900e4\",\"git_blob\":\"34650f6769387e57545ec244fc4f27edf8334f05\"}}}")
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
    need(len(paths)==15 and set(paths)=={'A\t'+p for p in additions}|{'M\t'+x['path'] for x in PINS['product']},'exact 4 modified product + 3 added product + 8 validation additions')
    need(git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean checkout')
    before=git(repo,'ls-tree','-r','HEAD^','.github/workflows')
    after=b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode()))
    need(before==after,'exact inherited workflows')
    for path,p in PINS['added'].items():
        b=exact(repo/path,{k:p[k] for k in ('bytes','sha256')},2_000_000)
        need(git(repo,'rev-parse','HEAD:'+path).decode().strip()==p['git_blob'],'exact added Git blob')
        if path in PINS['product_added']:need(b'TRIPLEBIT_TEST_RMWG' not in b and b'rmwg_focus_hook' not in b and b'rmwg-focused/observer.hpp' not in b,'no diagnostic hook in added product')
    for x in PINS['product']:
        b=raw(repo/x['path'],2_000_000);old=git(repo,'show',BASE+':'+x['path'])
        need(sha(b)==x['new_sha256'] and sha(old)==x['old_sha256'],'exact clean product bytes')
        need(b'TRIPLEBIT_TEST_RMWG' not in b and b'rmwg_focus_hook' not in b and b'rmwg-focused/observer.hpp' not in b,'no RMWG diagnostics in product')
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
EXEC_FILE='src/query/execution.cpp'
ROOT_FILE='src/query/rmwg_root.cpp'
WINDOW_FILE='src/storage/rmwg_window.cpp'
ROOT_HEADER='src/query/rmwg_root.hpp'
EXEC_REPO={'include/triplebit.hpp','src/common/external_sort.hpp','src/query/algebra.hpp',
    'src/query/blank_scope.hpp','src/query/constant_lookup.hpp','src/query/dataset_merge.hpp',
    EXEC_FILE,'src/query/parallel/parallel_scan.hpp','src/query/parallel/query_workers.hpp',
    'src/query/profile_clock.hpp','src/rdf/rdf_value.hpp','src/storage/dataset_blanks.hpp',
    'src/storage/graph.hpp','src/storage/ordered_probe_test.hpp','src/storage/overlay_estimates.hpp',
    'src/storage/recovery_test.hpp','src/storage/wal_changes.hpp','src/storage/wal_dictionary.hpp'}
WINDOW_ON_REPO={WINDOW_FILE,'include/triplebit.hpp','src/storage/dataset_blanks.hpp',
    'src/storage/graph.hpp','src/storage/overlay_estimates.hpp','src/storage/wal_changes.hpp','src/storage/wal_dictionary.hpp'}
ROOT_ON_REPO=(WINDOW_ON_REPO-{WINDOW_FILE})|{ROOT_FILE,ROOT_HEADER}
IMPLICIT_SYSTEM={'/usr/include/stdc-predef.h':'8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15'}
EXEC_SYSTEM_SHA='685e9d9222898ccaafeaf0fddfecba15876f69370e0bf7123d1c655a4b238630'
ROOT_REQUIRED_SYSTEM={"/usr/include/c++/13/algorithm":"c55611e1e22ff59834014a94a865102fd12d3251d6f7a2eee55a0ed7bcc258a7","/usr/include/c++/13/array":"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d","/usr/include/c++/13/cstddef":"4c2d040665238342a02ce6e15549b1e3759c4f46a5c976989f1b98ed2516886c","/usr/include/c++/13/cstdint":"29bc7e260080af288db27a319732a7d6742cd98d6011c65de08e64169e35d93a","/usr/include/c++/13/limits":"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df","/usr/include/c++/13/map":"a4106bf3312db9f83943e2cd5b9a292e3f43355e2237485962a91d71e832390e","/usr/include/c++/13/memory_resource":"9215feafea5e88c43086e80fb1b501e76bf0ade242ce1306e1eea4f6970f1790","/usr/include/c++/13/optional":"678ca1f71fcea01c8fb4291b3992c03886a10700f7e310a9890a6d0179981753","/usr/include/c++/13/stdexcept":"cb5eef895abb12dea1c4e9bea24cbad86a5ec92a1f952e21f0c30da9e7a88b74","/usr/include/c++/13/stop_token":"22eff2280e653cf213ef5b7e8222c76ad2345e8c103aa8771240e4881e2483ac","/usr/include/c++/13/string_view":"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247","/usr/include/c++/13/unordered_map":"37b488b030b24c48dd1a444ff211d788275004b8a5abe110fe24082c653e031a","/usr/include/c++/13/vector":"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56"}
WINDOW_REQUIRED_SYSTEM={p:v for p,v in ROOT_REQUIRED_SYSTEM.items() if p.rsplit('/',1)[-1] in ["algorithm","stdexcept","array","cstddef","cstdint","stop_token","map","memory_resource","unordered_map"]}
def role_delta(a,b):
    same=[p for p in CORE_NAMES if all(a['objects'][p][k]==b['objects'][p][k] for k in ('bytes','sha256'))]
    changed=[p for p in CORE_NAMES if p not in same]
    allowed={p for p in CORE_NAMES if set(a['objects'][p]['dependencies']['repo']) & ({x['path'] for x in PINS['product']}|set(PINS['product_added']))}
    need({EXEC_FILE,ROOT_FILE,WINDOW_FILE}<=set(changed)<=allowed,'expected execution and two private TU changes; raw actual other dependency-local differences recorded, external gate decisive')
    return same,changed
def role_dependencies(base,a,b):
    def subset(s,t):return s.keys()<=t.keys() and all(t[k]==v for k,v in s.items())
    def deps(r,p):return r['objects'][p]['dependencies']
    for p in CORE_NAMES:
        x,y=deps(a,p),deps(b,p)
        if p==EXEC_FILE:
            old=deps(base,p)
            need(set(old['repo'])==set(x['repo'])==EXEC_REPO and set(y['repo'])==EXEC_REPO|{ROOT_HEADER} and subset(x['repo'],y['repo']) and old['system']==x['system']==y['system'] and len(x['system'])==370 and sha(canon(x['system']))==EXEC_SYSTEM_SHA and x['sha256']!=y['sha256'],'exact actual prior 370 and private root header only')
        elif p in (ROOT_FILE,WINDOW_FILE):
            repo=ROOT_ON_REPO if p==ROOT_FILE else WINDOW_ON_REPO;direct=ROOT_REQUIRED_SYSTEM if p==ROOT_FILE else WINDOW_REQUIRED_SYSTEM
            need(set(x['repo'])=={p} and set(y['repo'])==repo and subset(x['repo'],y['repo']) and x['system']==IMPLICIT_SYSTEM and subset(x['system'],y['system']) and subset(direct,y['system']) and x['sha256']!=y['sha256'],'exact empty OFF and enabled source/header dependencies, all system raw/live rebound')
        else:
            old=deps(base,p)
            need(canon(x)==canon(y) and set(old['repo'])==set(x['repo']) and old['system']==x['system'],'same ordinary dependency names and system bytes, exact role-specific source blob rebinding')
    need(canon(a['entry']['dependencies'])==canon(b['entry']['dependencies'])==canon(base['entry']['dependencies']),'exact original helper dependency receipts')
    return True

def archive(raw,count):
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
    need(i==len(raw) and symbols and len(out)==count,'closed archive')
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
    need(observed==[shlex.join(q) for q in commands] and len(observed)==len(commands),'exact 25 recorded commands once in order')

def source_receipt(project,dirs):
    payload=b''.join(('100644 '+project[p]+'\t'+p+'\0').encode() for p in sorted(project))
    return {'leaves':len(project),'dirs':len(dirs),'digest':sha(payload)}

def expected_commands(work,mode,name):
    cores=core_names(name)
    src=work/'source';build=work/'build'
    flags=(['-D'+PINS['macro']+'=1'] if mode else [])+['-O3','-DNDEBUG','-std=c++20']
    def compile_cmd(p,obj):
        return [GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(obj)+'.d','-c',str(src/p),'-o',str(obj)]
    objects=[build/(Path(p).name+'.o') for p in cores]
    archive=build/'libtriplebit_core.a';entry=build/'focus.o';exe=build/'focus'
    return [compile_cmd(p,obj) for p,obj in zip(cores,objects)]+[[AR,'qc',str(archive),*[str(x) for x in objects]],[RANLIB,str(archive)],compile_cmd(PINS['helper_path'],entry),[GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(entry),'-o',str(exe),str(archive),*LINK_LIBS]]
def static_raw_role(files,name,mode,role,context):
    cores=core_names(name)
    ctx=context['baseline'] if name=='baseline' else context['candidate']
    f=lambda k:files['compiler/'+name+'/'+k]
    need(type(role) is dict and set(role)=={'phase','mode','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'} and role['phase']==('baseline_compile_only' if name=='baseline' else 'compile_only') and type(role['mode']) is int and role['mode']==mode,'exact typed static role')
    need(canon(role['clean_source'])==canon(ctx['clean']) and canon(role['source_before'])==canon(ctx['clean']) and canon(role['source_after'])==canon(ctx['clean']),'external exact current clean source inventory')
    commands=expected_commands(context['work'],mode,name)
    need(canon(role['recipes'])==canon(commands) and len(commands)==len(cores)+4,'exact independently reconstructed argv')
    log_commands(f('compiler.log'),commands)
    ar=archive(f('libtriplebit_core.a'),len(cores));need(list(ar)==[Path(p).name+'.o' for p in cores],'exact raw archive member order')
    need(type(role['objects']) is dict and set(role['objects'])==set(cores),'exact core names')
    for owner,obj in list(role['objects'].items())+[(PINS['helper_path'],role['entry'])]:
        member='focus.o' if owner==PINS['helper_path'] else Path(owner).name+'.o'
        need(type(obj) is dict and set(obj)=={'file','bytes','sha256','dependencies'} and obj['file']==member,'exact object receipt schema')
        body=f('focus.o') if owner==PINS['helper_path'] else ar[member]
        need(body[:4]==b'\x7fELF' and canon({k:obj[k] for k in ('bytes','sha256')})==canon(info(body)),'exact typed raw member object binding')
        expected=dep_receipt(f(member+'.d'),owner,member,ctx['projected'],context['work'],context['system_read'])
        need(canon(obj['dependencies'])==canon(expected),'exact raw dependency closure and source blobs')
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')

BASE_CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
CORE_NAMES=BASE_CORE_NAMES.copy()
CORE_NAMES.insert(CORE_NAMES.index(EXEC_FILE),ROOT_FILE)
CORE_NAMES.insert(CORE_NAMES.index('src/storage/scan.cpp')+1,WINDOW_FILE)
def core_names(name):return BASE_CORE_NAMES if name=='baseline' else CORE_NAMES
def core_receipts(name):return {'compiler.log','libtriplebit_core.a','focus.o','focus.o.d','focus','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in core_names(name)}
GXX='/usr/bin/x86_64-linux-gnu-g++-13'
AR='/usr/bin/x86_64-linux-gnu-ar'
RANLIB='/usr/bin/x86_64-linux-gnu-ranlib'
LINK_LIBS=['/usr/lib/x86_64-linux-gnu/libpcre2-8.so','/usr/lib/x86_64-linux-gnu/libcrypto.so']
EXPECTED_NEEDED=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
ROOT_RECEIPTS={'source.json','identity.json','cleanup.json','summary.json'}
def static_context(repo,m,head,work,output):
    tree=git(repo,'rev-parse',head+'^{tree}').decode().strip()
    project,dirs=m.inventory(git(repo,'ls-tree','-r','-z',head))
    baseline,baseline_dirs=m.projected(repo,head,True)
    need(len(project)==1502 and len(dirs)==54 and len(baseline)==1499 and len(baseline_dirs)==54 and all(project[p['path']]==p['new_blob'] for p in PINS['product']),'exact clean inventory')
    def system_read(q):
        actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
        return str(actual),sha(m.read(actual,empty=True))
    def elf_read(name,binary,header,dynamic):
        path=output/'compiler'/name/'focus'
        need(info(m.read(path))==info(binary),'exact raw ELF before metadata replay')
        actual,hd,dyn,needed=m.elf(path,path.parent)
        need(canon(actual)==canon(info(binary)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic,'exact readelf metadata')
        return needed
    return {'head':head,'tree':tree,'candidate':{'clean':source_receipt(project,dirs),'projected':project},'baseline':{'clean':source_receipt(baseline,baseline_dirs),'projected':baseline},'work':work,'system_read':system_read,'elf_read':elf_read}
def collect(output,with_checksums):
    want=ROOT_RECEIPTS|{'compiler/'+r+'/'+n for r in ('baseline','off','on') for n in core_receipts(r)}
    if with_checksums:want.add('SHA256SUMS')
    files={};total=0
    need(stat.S_ISDIR(output.lstat().st_mode),'real output')
    for directory,dirs,names in os.walk(output,followlinks=False):
        for n in dirs:
            p=Path(directory)/n;need(stat.S_ISDIR(p.lstat().st_mode),'real output dir')
        for n in names:
            p=Path(directory)/n;rel=p.relative_to(output).as_posix()
            need(rel in want and rel not in files,'closed static output file set')
            cap=2_000_000 if n.endswith('.d') or n in ('compiler.log','role.json') else STATIC_MEMBER if rel.startswith('compiler/') else CAP
            files[rel]=raw(p,cap);total+=len(files[rel])
    need(set(files)==want and len(files)==(96 if with_checksums else 95) and total<=STATIC_TOTAL+4*CAP+CAP,'exact bounded static artifact count')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static aggregate including identity <=32 MiB')
    return files
def summary_identity(roles,files):
    base,a,b=roles['baseline'],roles['off'],roles['on']
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean roles')
    role_dependencies(base,a,b)
    named={p:{'off_same':base['objects'][p]['sha256']==a['objects'][p]['sha256'],'on_same':base['objects'][p]['sha256']==b['objects'][p]['sha256']} for p in BASE_CORE_NAMES}
    return {'same_core':same,'changed_core':changed,'baseline_named':named,'baseline_entry_same':base['entry']==a['entry'],'baseline_binary_same':base['binary']==a['binary'],'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'compiler_only':True,'generated_binary_executed':False}
def validate(files,context,identity,source,with_checksums):
    for name,mode in (('baseline',0),('off',0),('on',1)):
        role=strict_json(files['compiler/'+name+'/role.json'])
        static_raw_role(files,name,mode,role,context)
        lines=[argv for argv in role['recipes'] if '-c' in argv]
        need(len(lines)==len(core_names(name))+1 and all(exact_compile_defines(argv,mode) for argv in lines),'exact uniform clean compiler flags')
    roles={name:strict_json(files['compiler/'+name+'/role.json']) for name in ('baseline','off','on')}
    need(canon(identity)==canon(summary_identity(roles,files)) and canon(strict_json(files['identity.json']))==canon(identity),'exact raw static identity')
    need(canon(strict_json(files['source.json']))==canon(source) and source['tree']==context['tree'] and source['head']==context['head'],'exact current source binding')
    need(canon(strict_json(files['summary.json']))==canon({'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes':{'baseline':25,'off':27,'on':27},'compile_units':{'baseline':22,'off':24,'on':24},'external_codegen_gate_required':True}),'exact compile-only terminal')
    need(canon(strict_json(files['cleanup.json']))==canon({'all_three_static_complete':True,'work_absent':True,'generated_binary_executed':False}),'exact compile-only cleanup')
    if with_checksums:
        want=''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii')
        need(files['SHA256SUMS']==want,'exact complete static checksum')
def main(verify):
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'rmwg-clean-timing-work';out=runner/'rmwg-bounded-star-separate-tu-clean-compile-receipts'
    head,event=source_identity(repo)
    m=load_module(repo/FOLDER/'compile.py','rmwg_clean_compiler')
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
        for name,mode in (('baseline',0),('off',0),('on',1)):
            dest=out/'compiler'/name;dest.mkdir()
            roles[name]=m.role(repo,head,mode,'baseline_compile_only' if name=='baseline' else 'compile_only',work,dest,name=='baseline')
        need(not (work/'source').exists() and not (work/'build').exists(),'clean role staging removed')
        work.rmdir()
        partial={str(p.relative_to(out)):m.read(p,m.LOG if p.suffix=='.d' or p.name in ('compiler.log','role.json') else m.MEMBER) for p in out.rglob('*') if p.is_file()}
        identity=summary_identity(roles,partial)
        record_json(out/'source.json',source);record_json(out/'identity.json',identity)
        record_json(out/'summary.json',{'status':'PASS_CLEAN_MATCHED_COMPILER_ONLY','native':False,'performance_claim':False,'recipes':{'baseline':25,'off':27,'on':27},'compile_units':{'baseline':22,'off':24,'on':24},'external_codegen_gate_required':True})
        record_json(out/'cleanup.json',{'all_three_static_complete':True,'work_absent':True,'generated_binary_executed':False})
        files=collect(out,False);validate(files,context,identity,source,False)
        (out/'SHA256SUMS').write_bytes(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())).encode('ascii'))
        validate(collect(out,True),context,identity,source,True)
    finally:
        if work.exists():shutil.rmtree(work)
    need(not work.exists(),'no compiler work survivor')
if __name__=='__main__':
    need(sys.argv[1:] in ([],['--verify']),'fixed compile-only argv')
    main(sys.argv[1:]==['--verify'])
