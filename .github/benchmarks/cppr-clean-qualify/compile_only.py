"""CPPR CLEAN matched compiler-only controller. No generated binary execution."""
import hashlib,importlib.util,json,math,os,re,shutil,stat,subprocess,sys,shlex
from pathlib import Path
if not __debug__:raise RuntimeError("optimized Python disables checks")
BASE="c488ccf8c06819e51d739878225f368909c0ad56"
TREE="109d22dd74be764bb604a05f738b98ec49ecacb1"
PRODUCT_TREE="e55f16503a7bdb25c9ec17565936a8a02c617697"
BRANCH="validation/cppr-root-v4-separate-tu-clean-compile-20270102"
FOLDER=".github/benchmarks/cppr-clean-qualify"
WORKFLOW=".github/workflows/cppr-root-v4-separate-tu-clean-compile.yml"
ADAPTER=FOLDER+"/compile_only.py"
PINS=json.loads("{\"macro\":\"TRIPLEBIT_PRIVATE_RESIDENT_POSITIVE_PATH_REUSE\",\"helper_path\":\".github/benchmarks/cppr-clean-qualify/timing_driver.cpp\",\"product\":[{\"path\":\"src/query/positive_path_dispatch.hpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"db55ebc9dce64ed907aaa2119751ac5327546727\",\"old_sha256\":null,\"new_sha256\":\"0813811e1617f083edd50f3c7561adc1980ee076449917fbd13c2d2b9efb4364\"},{\"path\":\"src/query/positive_path_dispatch.cpp\",\"status\":\"A\",\"old_blob\":null,\"new_blob\":\"d7ff2a9edd0826c3a1056bc00d20318f68fbdcdf\",\"old_sha256\":null,\"new_sha256\":\"abecd8cfff073fe1a338588e2d3579970a744a250b4981b5ca3a408bf68555ee\"},{\"path\":\"src/query/execution.cpp\",\"status\":\"M\",\"old_blob\":\"d76b593df4deebecb5caa67c85e2342be7d588b1\",\"new_blob\":\"694cca0a781736433877bfd48286377fc1197088\",\"old_sha256\":\"2a02dd7da857bc534b2ab5138ed6e2d24e36f85d98447837a34ab05c54273fe8\",\"new_sha256\":\"055b13102878b99390ef10c7778a575893e812bdb9a6f99b4e9ad3a1578f4844\"},{\"path\":\"CMakeLists.txt\",\"status\":\"M\",\"old_blob\":\"34ee19e6802b36a2e9751f0716960ce46bd51ab9\",\"new_blob\":\"5ea12b1b504ce567d58d4f39988af5415c4a1dea\",\"old_sha256\":\"fca6522becbb487c1e1ea61102d03b3e972bd469c295b68dcff12654d98fa660\",\"new_sha256\":\"85cc090a721d219f4478741842f4d043c0e5ebc2435bfb959ce9ee86dfe79719\"},{\"path\":\"Makefile\",\"status\":\"M\",\"old_blob\":\"9cb93b692eba07601417ad96d8c69cdb70fa46ba\",\"new_blob\":\"89c755a509803303458125ae64921c59f7ed8d1e\",\"old_sha256\":\"8f41d1867a8c8eb1ab78ae2fe31b4f0cf10c1e747d66271a170227e629308729\",\"new_sha256\":\"007059f514857ad3b74017c05c24084e8efcae4120735cfc84af388258655f24\"}],\"added\":{\".github/benchmarks/cppr-clean-qualify/fixtures.hpp\":{\"bytes\":1076,\"sha256\":\"ebcdb9f37f12b61b928b0fa100feefe15e64c57e05172f847c6be40c349b0ecc\",\"git_blob\":\"6705227fcd4c612cbe6ab2d0296d91f59914c9f4\"},\".github/benchmarks/cppr-clean-qualify/timing_driver.cpp\":{\"bytes\":9353,\"sha256\":\"eac9ca3f844ae5a7a9df80ae17a8b75382dc38d83da467c5cad5a6ca0c73277a\",\"git_blob\":\"ead5e3b05ec454c6e700521a60bf8a82842079d6\"},\".github/benchmarks/cppr-clean-qualify/timing_receiver.py\":{\"bytes\":7504,\"sha256\":\"f0e04c74a9a5a49caa0a3645892bfd042a6db9ea192b3a28a7bf25bdf49ccb90\",\"git_blob\":\"a798425864e040b26f07a955b21e763945a7097b\"},\".github/benchmarks/cppr-clean-qualify/ROSTER.json\":{\"bytes\":3811,\"sha256\":\"dde9f7146060d9e79c3c90519188bebaebeb75e47081c7b024120b49468e7f66\",\"git_blob\":\"f359173154f219f27e08e20408e49f047c68de28\"},\".github/benchmarks/cppr-clean-qualify/compile.py\":{\"bytes\":11649,\"sha256\":\"1f2291723c389e14f46514de517ee45ef61b1213f8681bee0a2f40f0cbad369e\",\"git_blob\":\"927927f91ea9256b7d4c385be3ba0a04d4625a36\"},\".github/benchmarks/cppr-clean-qualify/generic_codegen_gate.py\":{\"bytes\":19839,\"sha256\":\"c4998135a4a98002b6c0bbb46250d607483256b47f98a2f4dd792c631b8906da\",\"git_blob\":\"54313243709061059a4a099abce8094c7c287a7b\"}}}")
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
    need(len(paths)==13 and set(paths)=={'A\t'+p for p in additions}|{x['status']+'\t'+x['path'] for x in PINS['product']},'exact five clean product files and eight validation additions')
    need(git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact clean checkout')
    before=git(repo,'ls-tree','-r','HEAD^','.github/workflows')
    after=b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode()))
    need(before==after,'exact inherited workflows')
    for path,p in PINS['added'].items():
        b=exact(repo/path,{k:p[k] for k in ('bytes','sha256')},2_000_000)
        need(git(repo,'rev-parse','HEAD:'+path).decode().strip()==p['git_blob'],'exact added Git blob')
    for x in PINS['product']:
        b=raw(repo/x['path'],2_000_000)
        need(sha(b)==x['new_sha256'] and git(repo,'rev-parse','HEAD:'+x['path']).decode().strip()==x['new_blob'],'exact clean product bytes and Git blob')
        need(b'TRIPLEBIT_TEST_CPPR' not in b and b'cppr_focus_hook' not in b and b'cppr-focused/observer.hpp' not in b,'no CPPR diagnostics in product')
        if x['status']=='M':
            old=git(repo,'show',BASE+':'+x['path'])
            need(sha(old)==x['old_sha256'] and git(repo,'rev-parse',BASE+':'+x['path']).decode().strip()==x['old_blob'],'exact original product bytes')
        else:
            need(x['status']=='A' and x['old_blob'] is x['old_sha256'] is None and git(repo,'ls-tree','-r',BASE,x['path'])==b'','exact new product absence in base')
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
    need(set(changed)=={'src/query/execution.cpp','src/query/positive_path_dispatch.cpp'} and set(changed)<=allowed,'only exact dispatcher and execution seam objects differ')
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
    need(canon(role['archive'])==canon(info(f('libtriplebit_core.a'))) and canon(role['binary'])==canon(info(f('focus'))),'typed whole archive and ELF pins')
    needed=context['elf_read'](name,f('focus'),f('elf-headers.txt'),f('elf-dynamic.txt'))
    need(canon(needed)==canon(role['needed'])==canon(EXPECTED_NEEDED),'exact raw ELF witnesses and fixed dependency names')

CORE_NAMES=["src/retrieval/hybrid.cpp","src/retrieval/text.cpp","src/retrieval/vector.cpp","src/rdf/regex.cpp","src/rdf/digest.cpp","src/rdf/rdf_value.cpp","src/rdf/shacl.cpp","src/sparql/syntax.cpp","src/sparql/sparql_update.cpp","src/query/algebra.cpp","src/query/positive_path_dispatch.cpp","src/query/execution.cpp","src/query/explore.cpp","src/query/parallel/parallel_scan.cpp","src/query/parallel/query_workers.cpp","src/storage/storage.cpp","src/storage/wal_changes.cpp","src/storage/wal_dictionary.cpp","src/storage/scan.cpp","src/storage/snapshot.cpp","src/storage/dataset_backup.cpp","src/storage/dataset_vacuum.cpp"]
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
            cap=2_000_000 if n.endswith('.d') or n in ('compiler.log','role.json') else STATIC_MEMBER if rel.startswith('compiler/') else CAP
            files[rel]=raw(p,cap);total+=len(files[rel])
    need(set(files)==want and len(files)==(65 if with_checksums else 64) and total<=STATIC_TOTAL+4*CAP+CAP,'exact bounded static artifact count')
    need(sum(len(v) for k,v in files.items() if k.startswith('compiler/') or k=='identity.json')<=STATIC_TOTAL,'static aggregate including identity <=32 MiB')
    return files
CPPR_EXECUTION_OFF_REPO=set(["include/triplebit.hpp","src/common/external_sort.hpp","src/query/algebra.hpp","src/query/blank_scope.hpp","src/query/constant_lookup.hpp","src/query/dataset_merge.hpp","src/query/execution.cpp","src/query/parallel/parallel_scan.hpp","src/query/parallel/query_workers.hpp","src/query/profile_clock.hpp","src/rdf/rdf_value.hpp","src/storage/dataset_blanks.hpp","src/storage/graph.hpp","src/storage/ordered_probe_test.hpp","src/storage/overlay_estimates.hpp","src/storage/recovery_test.hpp","src/storage/wal_changes.hpp","src/storage/wal_dictionary.hpp"])
CPPR_DISPATCH_ON_REPO=set(["include/triplebit.hpp","src/common/external_sort.hpp","src/query/algebra.hpp","src/query/positive_path_dispatch.cpp","src/query/positive_path_dispatch.hpp","src/query/query_functions.hpp","src/rdf/rdf_value.hpp","src/storage/dataset_blanks.hpp","src/storage/graph.hpp","src/storage/overlay_estimates.hpp","src/storage/wal_changes.hpp","src/storage/wal_dictionary.hpp"])
CPPR_EMPTY_OFF_SYSTEM={'/usr/include/stdc-predef.h':'8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15'}
CPPR_EXECUTION_SYSTEM_SHA='685e9d9222898ccaafeaf0fddfecba15876f69370e0bf7123d1c655a4b238630'
CPPR_DISPATCH_REQUIRED_SYSTEM={"/usr/include/c++/13/array":"5904f97299dca6bfb8c9b872e2cc227057479f26fd40588ef75dd649bdc4a66d","/usr/include/c++/13/cstdint":"29bc7e260080af288db27a319732a7d6742cd98d6011c65de08e64169e35d93a","/usr/include/c++/13/exception":"bb7cef0c00ec61a398250399b30156ac21139b449082868d7abe2d4e411e94f8","/usr/include/c++/13/limits":"29bee03003ab73d6e08886250178edf9d2782bab3b2a7f74b3ce7c8fa75f74df","/usr/include/c++/13/memory_resource":"9215feafea5e88c43086e80fb1b501e76bf0ade242ce1306e1eea4f6970f1790","/usr/include/c++/13/optional":"678ca1f71fcea01c8fb4291b3992c03886a10700f7e310a9890a6d0179981753","/usr/include/c++/13/set":"07a3012e161f1f98e2ea1e1c9645a31cfaf0bfe032457adeb9ab5a9f923144b6","/usr/include/c++/13/string_view":"7ddd5dc3e24a863c12e0c0e40ad9145c0a17096ef260ccefa98f262a7a8ac247","/usr/include/c++/13/vector":"d38b6ba392ac0b484edff90a8df2e01a4c25f010539a103eefdecd0a22d90e56","/usr/include/stdc-predef.h":"8db4f65e62cade8ae4d9b77960ee6aee093255acc1b637e3fb37d79179733b15"}
def role_dependencies(a,b):
    dispatch='src/query/positive_path_dispatch.cpp'
    private_header='src/query/positive_path_dispatch.hpp'
    execution='src/query/execution.cpp'
    for p in CORE_NAMES:
        x,y=(a['objects'][p]['dependencies'],b['objects'][p]['dependencies'])
        if p==execution:
            need(set(x['repo'])==CPPR_EXECUTION_OFF_REPO and set(y['repo'])==CPPR_EXECUTION_OFF_REPO|{private_header} and private_header not in x['repo'] and all(y['repo'][k]==v for k,v in x['repo'].items()) and x['system']==y['system'] and len(x['system'])==370 and sha(canon(x['system']))==CPPR_EXECUTION_SYSTEM_SHA,'exact conditional dispatch header and prior 370 system dependency closure')
        elif p==dispatch:
            need(set(x['repo'])=={p} and x['system']==CPPR_EMPTY_OFF_SYSTEM and set(y['repo'])==CPPR_DISPATCH_ON_REPO and y['repo'][p]==x['repo'][p] and all(y['system'].get(k)==v for k,v in CPPR_DISPATCH_REQUIRED_SYSTEM.items()),'exact empty OFF and real ON dispatch-TU direct system dependencies')
        else:
            need(canon(x)==canon(y),'exact unchanged old generic dependencies')
    need(canon(a['entry']['dependencies'])==canon(b['entry']['dependencies']),'exact same clean helper dependencies')
    return True

OLD_OFF=json.loads("{\"objects\":{\"src/query/algebra.cpp\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"src/query/execution.cpp\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"src/query/explore.cpp\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"src/storage/snapshot.cpp\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"src/storage/storage.cpp\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}},\"entry\":{\"bytes\":125640,\"sha256\":\"a76d3c1c10c923900f3826059ac9d99814dc9ba129384da68b5444b03b57a5b8\"},\"binary\":{\"bytes\":2829392,\"sha256\":\"8bb7cfcb28bfa32185d415803b814e80aecd06c9676e7c9856f6d39304567724\"},\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"}}")
def baseline_identity(role):
    objs={p:{k:role['objects'][p][k] for k in ('bytes','sha256')} for p in OLD_OFF['objects']}
    entry={k:role['entry'][k] for k in ('bytes','sha256')}
    diff=[p for p in OLD_OFF['objects'] if canon(objs[p])!=canon(OLD_OFF['objects'][p])]
    return {'old_core_equal':not diff,'changed_old_core':diff,'old_entry_equal':canon(entry)==canon(OLD_OFF['entry']),'old_linked_elf_equal':canon(role['binary'])==canon(OLD_OFF['binary']),'fallback':'genuine c488 third baseline required if any old object, entry or linked ELF differs'}
def summary_identity(roles,files):
    a,b=roles['off'],roles['on']
    same,changed=role_delta(a,b)
    need(a['entry']!=b['entry'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean roles')
    role_dependencies(a,b)
    return {'same_core':same,'changed_core':changed,'roles':{k:{'archive':v['archive'],'binary':v['binary'],'role_json':info(files['compiler/'+k+'/role.json'])} for k,v in roles.items()},'compiler_only':True,'generated_binary_executed':False,'prior_off':baseline_identity(a),'generic_codegen_gate':'EXTERNAL_REQUIRED_NO_NATIVE_AUTHORITY'}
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
def main(verify):
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    work=runner/'cppr-clean-qualify-work';out=runner/'cppr-root-v3-relocated-clean-compile-receipts'
    head,event=source_identity(repo)
    m=load_module(repo/FOLDER/'compile.py','cppr_clean_compiler')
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
