"""Exact clean matched compiler-only CI. No product or helper executable is started."""
if not __debug__:raise RuntimeError('optimized Python disables required model assertions')
import hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
BASE='05251c98d8967d5db6cbcad6f75426ea8000b855'
TREE='8767902f02dc367844d6c7e9c523a1a2671775cd'
BRANCH='validation/private-exact-noop-clean-matched-compile-20270101'
FOLDER='.github/benchmarks/private-exact-noop-perf'
WORKFLOW='.github/workflows/private-exact-noop-clean-matched-compile.yml'
PRODUCT='src/storage/snapshot.cpp'
PRODUCT_BLOB='c7d0b9f8990c8e1fb7b6cf7fa124b61f83ca5ef4'
PRODUCT_SHA='1e4851fd5e4bb4733a05fa42819055c8a72151bce39d6358225c5e96779fb165'
MACRO='TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP'
PINS={'compile.py':{'bytes':11561,'sha256':'3d05cd3e77252d6b88d3e987612b714d50b335d0a580f3a2193bd3464637f851'},'owner_perf.cpp':{'bytes':20625,'sha256':'255c82aa6c914635f1486fe4511ceb92d2d8142a59692db990b470a7fc64c120'},'SOURCE-GATE.json':{'bytes':1861,'sha256':'2192b4f3201b275321ddf3b7f2eee2c317a45be47b1ad4a6fd1bb7849507cb31'}}
CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
ROLE_FILES={'compiler.log','libtriplebit_core.a','owner_perf.o','owner_perf.o.d','owner_perf','elf-headers.txt','elf-dynamic.txt','role.json'}|{Path(p).name+'.o.d' for p in CORE}
CAP=65536;STATIC_TOTAL=32*1024*1024;SMALL_TOTAL=1024*1024;MEMBER=16*1024*1024;LOG=2_000_000

def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def info(b):return {'bytes':len(b),'sha256':sha(b)}
def raw(p,cap=CAP):
    a=p.lstat();n=a.st_size
    need(stat.S_ISREG(a.st_mode) and 0<n<=cap,'bounded regular file')
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        b=os.fstat(fd);need(stat.S_ISREG(b.st_mode) and (a.st_dev,a.st_ino,n)==(b.st_dev,b.st_ino,b.st_size),'exact read inode')
        with os.fdopen(fd,'rb',closefd=False) as f:v=f.read(n+1)
        c=os.fstat(fd);need(len(v)==n and (b.st_size,b.st_mtime_ns,b.st_ctime_ns)==(c.st_size,c.st_mtime_ns,c.st_ctime_ns),'exact stable bounded read');return v
    finally:os.close(fd)
def exact(p,pin,cap=CAP):
    b=raw(p,cap);need(info(b)==pin,'exact bytes '+p.name);return b
def json_unique(b):
    def unique(pairs):
        out={}
        for k,v in pairs:need(k not in out,'duplicate JSON key');out[k]=v
        return out
    return json.loads(b,object_pairs_hook=unique)
def git(repo,*args):return subprocess.check_output(['/usr/bin/git',*args],cwd=repo,timeout=90)
def write(p,x):p.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
def event_identity(event,head):
    need(type(event) is dict and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'exact first-created booleans')
    need(event.get('before')=='0'*40 and event.get('after')==head and event.get('ref')=='refs/heads/'+BRANCH,'exact first-created ref before/after')
def source_gate(repo):
    x=json_unique(exact(repo/FOLDER/'SOURCE-GATE.json',PINS['SOURCE-GATE.json']))
    need(x['kind']=='private-exact-noop-clean-matched-compile-only-source-gate-v1' and x['parent']==BASE and x['parent_tree']==TREE and x['clean_product_blob']==PRODUCT_BLOB and x['clean_product_sha256']==PRODUCT_SHA and x['native_authority'] is None and x['native_executed'] is False and x['data_acquired'] is False and x['timing_executed'] is False and x['performance_claim'] is False,'exact compile-only authority projection')
    need(x['actual_inherited_stock']['run']==53014754309 and x['actual_inherited_stock']['all_required_actual_success'] is True and x['actual_inherited_stock']['artifact_count']==0 and x['actual_inherited_stock']['release_skipped'] is True and x['actual_focused_correctness']['diagnostic_only'] is True and x['clean_helper']['hook'] is False and x['clean_helper']['sha256']==PINS['owner_perf.cpp']['sha256'],'exact actual stock/focused prior and clean helper pins')
    return x
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+BRANCH and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux','exact first created compiler-only CI')
    e=json_unique(raw(Path(os.environ['GITHUB_EVENT_PATH']),LOG));event_identity(e,head)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole actual focused parent')
    additions={FOLDER+'/'+n for n in (*PINS,'compile_pair.py')}|{WORKFLOW}
    diff=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(len(diff)==5 and set(diff)=={'A\t'+p for p in additions} and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact five compiler-only additions')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+WORKFLOW.encode())),'all prior workflows unchanged')
    prod=raw(repo/PRODUCT,LOG)
    need(sha(prod)==PRODUCT_SHA and git(repo,'rev-parse','HEAD:'+PRODUCT).decode().strip()==PRODUCT_BLOB and git(repo,'show',BASE+':'+PRODUCT)==prod and b'TRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP_TEST_HOOK' not in prod and b'exact_noop_route_witness' not in prod,'exact clean product, unchanged from actual focused parent')
    for n,pin in PINS.items():exact(repo/FOLDER/n,pin,LOG)
    source_gate(repo)
    return head

def load_compiler(repo):
    spec=importlib.util.spec_from_file_location('exact_clean_compiler',repo/FOLDER/'compile.py');need(spec is not None and spec.loader is not None,'exact compiler-only module')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    need(module.BASE==BASE and module.TREE==TREE and module.CORE==CORE and module.CONF['macro']==MACRO and module.CONF['helper_sha256']==PINS['owner_perf.cpp']['sha256'] and module.COMPILE_AUTHORITY is None,'exact compiler config, initially no authority')
    return module

def tools(m):
    for path,pin in {**m.TOOL_PINS,**m.LIBS}.items():need(sha(m.read(Path(path).resolve(strict=True)))==pin,'exact tool/library identity '+path)
def compile_defines(argv,mode):
    need(type(mode) is int and mode in (0,1) and type(argv) is list and all(type(x) is str for x in argv),'exact compiler argv and numeric role')
    required=['-D'+MACRO+'='+str(mode),'-DNDEBUG'];actual=[x for x in argv if x.startswith('-D')]
    need(len(actual)==2 and all(actual.count(x)==1 for x in required),'exact two clean defines, no test hook')
    return True

def role_checks(records):
    a,b=records['off'],records['on'];need(a['mode']==0 and b['mode']==1 and len(a['objects'])==len(b['objects'])==21,'exact role inventory')
    need(set(a['objects'])==set(b['objects'])==set(CORE),'exact 21 core paths')
    need(a['clean_source']==a['source_before']==a['source_after']==b['clean_source']==b['source_before']==b['source_after'] and a['clean_source']['leaves']==1501 and a['clean_source']['dirs']==55,'exact clean same source no overlay')
    same=[x for x in CORE if all(a['objects'][x][k]==b['objects'][x][k] for k in ('bytes','sha256'))]
    need(len(same)==20 and set(CORE)-set(same)=={'src/storage/snapshot.cpp'},'sole snapshot core changes')
    need(a['entry']['sha256']!=b['entry']['sha256'] and a['archive']!=b['archive'] and a['binary']!=b['binary'] and a['needed']==b['needed'],'distinct clean helper roles and same ELF dependencies')
    for mode,name in enumerate(('off','on')):
        r=records[name];need(r['phase']=='compile-only' and len(r['recipes'])==25,'fixed compile/archive/link recipe count')
        lines=[x for x in r['recipes'] if '-c' in x]
        need(len(lines)==22 and all(compile_defines(x,mode) for x in lines),'all22 uniform clean compiler TUs')
        expected=CORE+[FOLDER+'/owner_perf.cpp'];roots=[]
        for argv,name in zip(lines,expected):
            need(argv.count('-c')==1 and argv.index('-c')+1<len(argv),'exact compilation source operand')
            source=Path(argv[argv.index('-c')+1]);parts=Path(name).parts
            need(source.is_absolute() and tuple(source.parts[-len(parts):])==parts,'exact ordered repo source path')
            roots.append(source.parts[:-len(parts)])
        need(len(set(roots))==1,'single staged source root per role')
    old_flag='-D'+MACRO+'=0';new_flag='-D'+MACRO+'=1'
    need([[new_flag if t==old_flag else t for t in argv] for argv in a['recipes']]==b['recipes'],'all25 recipes identical except role macro')
    return same

def collect(out,checksums=False):
    need(stat.S_ISDIR(out.lstat().st_mode),'ordinary static evidence root')
    want={'source.json','identity.json','summary.json','cleanup.json','off','on'}
    if checksums:want.add('SHA256SUMS')
    need({p.name for p in out.iterdir()}==want,'exact static artifact closure')
    files={};static=small=0
    for p in out.iterdir():
        if p.name in ('off','on'):
            need(stat.S_ISDIR(p.lstat().st_mode) and {q.name for q in p.iterdir()}==ROLE_FILES,'exact static role files')
            for q in p.iterdir():
                b=raw(q,LOG if q.name.endswith(('.txt','.log','.d','.json')) else MEMBER);files[q.relative_to(out).as_posix()]=b;static+=len(b)
        else:
            b=raw(p,CAP);files[p.name]=b;small+=len(b)
    need(static<=STATIC_TOTAL and small<=SMALL_TOTAL,'unchanged raw evidence caps')
    return files

def artifact_verify(files,checksums):
    def obj(n):return json_unique(files[n])
    source=obj('source.json');identity=obj('identity.json');summary=obj('summary.json');cleanup=obj('cleanup.json')
    need(source['parent']==BASE and source['parent_tree']==TREE and source['product_blob']==PRODUCT_BLOB and source['source_gate']==PINS['SOURCE-GATE.json'] and source['helper']==PINS['owner_perf.cpp'] and source['native_executed'] is False,'exact source receipt')
    event_identity(source['event'],source['head'])
    records={n:obj(n+'/role.json') for n in ('off','on')};same=role_checks(records)
    expected={'same_core':same,'changed_core':['src/storage/snapshot.cpp'],'roles':{n:{'archive':r['archive'],'entry':{k:r['entry'][k] for k in ('bytes','sha256')},'binary':r['binary'],'role_json':info(files[n+'/role.json'])} for n,r in records.items()},'native_executed':False}
    need(identity==expected,'exact compiler identity summary')
    for n,r in records.items():
        for f,pin in [('libtriplebit_core.a',r['archive']),('owner_perf',r['binary']),('owner_perf.o',{k:r['entry'][k] for k in ('bytes','sha256')})]:need(info(files[n+'/'+f])==pin,'exact raw archive/object/ELF identity')
    need(summary=={'status':'PASS_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True} and cleanup=={'work_absent':True,'native_executed':False},'closed compiler-only terminal and cleanup')
    if checksums:need(files['SHA256SUMS']==''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items()) if p!='SHA256SUMS').encode('ascii'),'complete exact raw checksums')
    return identity

def selftest(repo):
    # Model only: exact closed source AST expressions and strict event cases.
    import ast
    source=exact(repo/FOLDER/'compile.py',PINS['compile.py'],LOG);a=ast.parse(source)
    role=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=='role');nested=next(n for n in role.body if isinstance(n,ast.FunctionDef) and n.name=='compile')
    def assignment(nodes,name):
        found=[n.value for n in nodes if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id==name];need(len(found)==1,'single fixed expression');return found[0]
    def model(n,e):
        if isinstance(n,ast.Constant):need(type(n.value) in (str,int),'literal value');return n.value
        if isinstance(n,ast.Name):need(n.id in e,'known variable');return e[n.id]
        if isinstance(n,ast.List):return [model(x,e) for x in n.elts]
        if isinstance(n,ast.Subscript):return model(n.value,e)[model(n.slice,e)]
        if isinstance(n,ast.BinOp):
            l,r=model(n.left,e),model(n.right,e)
            if isinstance(n.op,ast.Add):need(type(l) is type(r) and type(l) in (str,list),'exact append');return l+r
            if isinstance(n.op,ast.Div):need(isinstance(l,Path) and type(r) is str,'exact path');return l/r
        if isinstance(n,ast.Call):need(isinstance(n.func,ast.Name) and n.func.id=='str' and len(n.args)==1 and not n.keywords,'fixed str only');return str(model(n.args[0],e))
        raise ValueError('unsupported fixed argv expression')
    conf=ast.literal_eval(assignment(a.body,'CONF'));src=Path('/unused/source');build=Path('/unused/build')
    for mode in (0,1):
        flags=model(assignment(role.body,'flags'),{'CONF':conf,'mode':mode})
        for name in CORE+[conf['helper']]:
            obj=build/(Path(name).name+'.o');argv=model(assignment(nested.body,'args'),{'GXX':'/usr/bin/x86_64-linux-gnu-g++-13','src':src,'flags':flags,'source':src/name,'obj':obj,'d':Path(str(obj)+'.d')});need(compile_defines(argv,mode),'actual source-generated argv')
        role_flag='-D'+MACRO+'='+str(mode)
        mutants=(argv+[role_flag],argv+['-DNDEBUG'],argv+['-DOTHER=1'],argv+['-DTRIPLEBIT_PRIVATE_MEMORY_EXACT_NOOP_TEST_HOOK=1'],[x for x in argv if x!=role_flag],[x for x in argv if x!='-DNDEBUG'],['-D'+MACRO+'='+str(1-mode) if x==role_flag else x for x in argv],['-DNDEBUG=1' if x=='-DNDEBUG' else x for x in argv])
        for x in mutants:
            try:compile_defines(x,mode)
            except ValueError:continue
            raise AssertionError('invalid clean compile defines')
    head='a'*40;good={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH};event_identity(good,head)
    for k,v in [('created',1),('created',False),('deleted',0),('forced',True),('before','b'*40),('after','b'*40),('ref','refs/heads/main')]:
        try:event_identity({**good,k:v},head)
        except ValueError:continue
        raise AssertionError('bad push accepted')
    try:json_unique(b'{"created":true,"created":false}')
    except ValueError:pass
    else:raise AssertionError('duplicate JSON accepted')
    source_gate(repo)
    print('pure 44 exact clean argv, 16 define rejects, one event plus eight rejects; no compiler/native')

def main():
    repo=Path.cwd().resolve();head=fixed_git_identity(repo);m=load_compiler(repo);tools(m)
    tree=git(repo,'rev-parse','HEAD^{tree}').decode().strip();need(re.fullmatch(r'[0-9a-f]{40}',tree),'exact actual source tree')
    m.COMPILE_AUTHORITY={'head':head,'tree':tree,'compile_only':True}
    base=Path(os.environ['RUNNER_TEMP']).resolve();work=base/'private-exact-noop-clean-compile-work';out=base/'private-exact-noop-clean-compile'
    need(not work.exists() and not out.exists(),'fresh private compiler paths');work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    write(out/'source.json',{'head':head,'tree':tree,'parent':BASE,'parent_tree':TREE,'product_blob':PRODUCT_BLOB,'source_gate':PINS['SOURCE-GATE.json'],'helper':PINS['owner_perf.cpp'],'event':{'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCH},'native_executed':False})
    complete=False
    try:
        records={}
        for name,mode in (('off',0),('on',1)):
            target=out/name;target.mkdir();records[name]=m.role(repo,head,mode,'compile-only',work,target)
        same=role_checks(records);tools(m);need(fixed_git_identity(repo)==head,'exact source post compilation')
        for n,r in records.items():
            for f,pin in [('libtriplebit_core.a',r['archive']),('owner_perf',r['binary']),('owner_perf.o',{k:r['entry'][k] for k in ('bytes','sha256')})]:exact(out/n/f,pin,MEMBER)
        write(out/'identity.json',{'same_core':same,'changed_core':['src/storage/snapshot.cpp'],'roles':{n:{'archive':r['archive'],'entry':{k:r['entry'][k] for k in ('bytes','sha256')},'binary':r['binary'],'role_json':info(raw(out/n/'role.json',LOG))} for n,r in records.items()},'native_executed':False});complete=True
    finally:
        m.COMPILE_AUTHORITY=None
        if complete:
            shutil.rmtree(work);need(not work.exists(),'complete owned compiler scratch cleanup');write(out/'cleanup.json',{'work_absent':True,'native_executed':False})
        else:write(out/'cleanup.json',{'work_absent':False,'scratch_retained':True,'native_executed':False})
    write(out/'summary.json',{'status':'PASS_MATCHED_COMPILER_ONLY','native_executed':False,'data_acquired':False,'timing_executed':False,'performance_claim':False,'cleanup_verified':True})
    files=collect(out);artifact_verify(files,False);(out/'SHA256SUMS').write_text(''.join(sha(b)+'  '+p+'\n' for p,b in sorted(files.items())));artifact_verify(collect(out,True),True)
if __name__=='__main__':
    if sys.argv==[sys.argv[0],'--selftest']:selftest(Path.cwd().resolve())
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':artifact_verify(collect(Path(sys.argv[2]),True),True)
    elif sys.argv==[sys.argv[0]]:main()
    else:raise SystemExit('fixed compiler-only argv')
