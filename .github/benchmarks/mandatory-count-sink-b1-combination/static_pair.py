"""First-created B1-fixed matched compiler-only packet. Never runs the fixture."""
import hashlib,importlib.util,json,os,re,shlex,shutil,sys
from pathlib import Path
sys.dont_write_bytecode=True
ROOT='.github/benchmarks/mandatory-count-sink-b1-combination'
BRANCHES={0:'validation/mandatory-count-sink-b1-off-compile-only-20270101',1:'validation/mandatory-count-sink-b1-on-compile-only-20270101'}
WORKFLOW='.github/workflows/mandatory-count-sink-b1-combination-compile-only.yml'
PINS=json.loads("{\"focus.cpp\":{\"bytes\":10877,\"sha256\":\"7789d64215bf0bc19a385d5b76f3ea46e24f3b01cb9df22ab93f7f4824c8384a\"},\"receive.py\":{\"bytes\":11892,\"sha256\":\"452b60054e62b55f63516fa79dde73ed501f10f01f354df659f24617ab3e5207\"},\"EXPECTED.json\":{\"bytes\":8131,\"sha256\":\"738a06ecf08207c8db3b3e6e4645da0047c15acec02186f55bd79d3cb4168906\"},\"static_base.py\":{\"bytes\":11930,\"sha256\":\"2feff615e2c0ae1e4ba0dfa0fc3be958b6c62b2afa0b5e3622672cd822035306\"},\"PRIOR-STATIC-PINS.json\":{\"bytes\":25065,\"sha256\":\"08ff205666a18de2c2f8b4af1c7a49f3897c24519db98e22d620282405ed9519\"}}")
PROJECTION=json.loads("{\"bytes\":10800,\"sha256\":\"2510c9450dcfc7c1400363477690d44a0844ce24a27db2caf50ba6e79e38ce3f\",\"git_blob\":\"21a95a533e0613fbb02963cad9beab5d08da8e1d\"}")
SOURCE=json.loads("{\"leaves\":1492,\"dirs\":54,\"digest\":\"f08209584a3ba3c00637b3432cb72787e22f549bd795bcc14ef18eb8bd03ff97\"}")
CLEAN={'leaves':1491,'dirs':52,'digest':'ec82b988c5b3ff2d6fb8fdb83573112d304935267d00469fcacb08a29b15b533'}
PRODUCT={'bytes':181169,'sha256':'3100cf28354c628c831369c98f863a9b3135bba4056aa81121f2e7997142457b'}
LINE=b'#error "HARD HOLD: B1 x Mandatory COUNT correctness source is nonlaunchable"\n'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
WORK='/home/runner/work/_temp/mandatory-s2-combination-work'
LIBS=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {'bytes':len(b),'sha256':sha(b)}
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def strict(raw):
    def pairs(seq):
        out={}
        for k,v in seq:
            need(k not in out,'duplicate JSON key');out[k]=v
        return out
    def bad(_):raise ValueError('nonfinite JSON')
    need(type(raw) is bytes and 0<len(raw)<=2_000_000,'bounded JSON')
    return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=bad)
def event_gate(event,head,b1):
    need(type(b1) is int and b1 in BRANCHES and type(head) is str and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40,'exact head and B1')
    want={'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head,'ref':'refs/heads/'+BRANCHES[b1]}
    need(type(event) is dict and all(k in event for k in want) and canon({k:event[k] for k in want})==canon(want),'first-created exact push only')
    return want
def project(raw):
    need(pin(raw)==PINS['focus.cpp'] and raw.count(LINE)==1,'exact hard fixture and single deny line')
    b=raw.replace(LINE,b'');need(pin(b)=={k:PROJECTION[k] for k in ('bytes','sha256')},'one exact temporary compile projection');return b
def exact(m,path,p,cap=2_000_000):
    raw=m.read(path,cap);need(pin(raw)==p,'exact source bytes '+str(path));return raw
def load_base(repo):
    # Source checkout is exact, independently pinned by the workflow before Python import.
    path=repo/ROOT/'static_base.py'
    st=path.lstat();need(0<st.st_size<=2_000_000 and path.is_file() and not path.is_symlink(),'bounded base path')
    with path.open('rb') as f:raw=f.read(st.st_size+1)
    need(pin(raw)==PINS['static_base.py'],'exact base before loading')
    spec=importlib.util.spec_from_file_location('static_base',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    exact(m,path,PINS['static_base.py']);return m
def source(m,repo):
    need(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='static','exact static first attempt')
    ref=os.environ.get('GITHUB_REF');b1=next((k for k,v in BRANCHES.items() if ref=='refs/heads/'+v),None)
    head=os.environ.get('GITHUB_SHA')
    event=event_gate(strict(m.read(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000)),head,b1)
    need(m.git(repo,'rev-parse','HEAD').decode().strip()==head and m.git(repo,'show','-s','--format=%P','HEAD').decode().strip()==BASE and m.git(repo,'rev-parse','HEAD^^{tree}').decode().strip()==TREE,'exact checked-out parent')
    tree=m.git(repo,'rev-parse','HEAD^{tree}').decode().strip()
    changes=m.git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    want={'M\tsrc/query/algebra.cpp','A\t'+ROOT+'/static_pair.py','A\t'+WORKFLOW}|{'A\t'+ROOT+'/'+x for x in PINS}
    need(set(changes)==want and len(changes)==len(want) and m.git(repo,'status','--porcelain')==b'' and m.git(repo,'diff','--check','HEAD^','HEAD')==b'','closed first source scope')
    for n,p in PINS.items():exact(m,repo/ROOT/n,p)
    product=exact(m,repo/'src/query/algebra.cpp',PRODUCT)
    helper=project(exact(m,repo/ROOT/'focus.cpp',PINS['focus.cpp']))
    prior=strict(exact(m,repo/ROOT/'PRIOR-STATIC-PINS.json',PINS['PRIOR-STATIC-PINS.json']))
    run=os.environ.get('GITHUB_RUN_ID','');need(re.fullmatch('[1-9][0-9]*',run) is not None,'positive provider run')
    identity={'head':head,'tree':tree,'parent':BASE,'parent_tree':TREE,'b1':b1,'s2':1,'event':event,'run_id':int(run),'run_attempt':1,'job':'static','repository':'oeljeklaus-you/TripleBit','source_pins':PINS,'projection':PROJECTION,'prior_hash':PINS['PRIOR-STATIC-PINS.json'],'native':False,'timing':False}
    return identity,product,helper,prior
def tool_check(m):
    for p,h in {**m.TOOL_PINS,**m.LIBS}.items():
        need(sha(m.read(Path(p).resolve(strict=True)))==h,'exact tool/library '+p)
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
def recipe(m,mode,b1):
    src=WORK+'/source';build=WORK+'/build';flags=m.role_flags(mode,b1)
    def one(source,obj):
        return [m.GXX,'-I'+src+'/include','-I'+src+'/src']+flags+['-MD','-MF',obj+'.d','-c',source,'-o',obj]
    names=[build+'/'+Path(k).name+'.o' for k in m.CORE]
    a=build+'/libtriplebit_core.a';o=build+'/focus.o'
    return [one(src+'/'+k,v) for k,v in zip(m.CORE,names)]+[[m.AR,'qc',a,*names],[m.RANLIB,a],one(src+'/'+ROOT+'/focus.cpp',o),[m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',o,'-o',build+'/focus',a,*m.LIBS]]
def gate(m,out,identity,prior,checksummed):
    leaves,dirs=m.walk(out,m.MEMBER)
    static={'compiler.log','role.json','libtriplebit_core.a','focus','focus.o','focus.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(k).name+'.o.d' for k in m.CORE}
    allowed={'source.json','identity.json','cleanup.json','summary.json'}|{r+'/'+p for r in ('off','on') for p in static}
    if checksummed:allowed.add('SHA256SUMS')
    need(set(leaves)==allowed and dirs=={'off','on'} and len(leaves)==(63 if checksummed else 62) and sum(v[1] for v in leaves.values())<=32*1024*1024,'exact closed static-only output')
    files={k:m.read(v[0],2_000_000 if k.endswith(('.json','.txt','.log','.d')) or k=='SHA256SUMS' else m.MEMBER) for k,v in leaves.items()}
    need(strict(files['source.json'])==identity and strict(files['cleanup.json'])=={'work_absent':True,'native_started':False,'fixture_executed':False},'exact source and static cleanup')
    role={}
    for name,mode in (('off',0),('on',1)):
        def f(k):return files[name+'/'+k]
        r=strict(f('role.json'));role[name]=r
        need(set(r)=={'phase','mode','s2','b1','clean_source','source_before','source_after','objects','archive','entry','binary','needed','recipes'},'closed role receipt')
        need(type(r['mode']) is type(r['s2']) is type(r['b1']) is int and r['mode']==mode and r['s2']==1 and r['b1']==identity['b1'] and r['phase']=='b1-combination-compile-only','exact role flags')
        need(r['clean_source']==CLEAN and r['source_before']==r['source_after']==SOURCE,'exact clean and temp projection source')
        want=recipe(m,mode,identity['b1']);need(r['recipes']==want and f('compiler.log')==(''.join(shlex.join(q)+'\n'+diag for q,diag in zip(want,prior['s2_on_prior_core_diagnostics'][name]+['','']))).encode(),'exact 25 commands and prior core diagnostic bytes; no extra helper/link diagnostics')
        a=archive(f('libtriplebit_core.a'));need(list(a)==[Path(k).name+'.o' for k in m.CORE] and r['archive']==pin(f('libtriplebit_core.a')) and set(r['objects'])==set(m.CORE),'exact ordered raw archive')
        for k in m.CORE:
            v=r['objects'][k];n=Path(k).name+'.o';d=v['dependencies']
            need(set(v)=={'file','bytes','sha256','dependencies'} and v['file']==n and {x:v[x] for x in ('bytes','sha256')}==pin(a[n]) and set(d)=={'repo','system','sha256'} and d['sha256']==sha(f(n+'.d')),'exact raw object/depfile')
            w=prior['s2_on_prior_role_core'][name]['objects'][k]
            # B1 is a code-only private stage guard in the existing snapshot source, not an include change.
            need(w['dep_sha256']==d['sha256'] and w['dependencies_sha256']==sha(canon(d)),'exact prior raw dependency closure, both B1 settings')
            if identity['b1']==0:
                need(w['bytes']==v['bytes'] and w['sha256']==v['sha256'],'exact prior S2=1 B1-absent core object')
        if identity['b1']==0:need(r['archive']==prior['s2_on_prior_role_core'][name]['archive'],'exact prior archive')
        v=r['entry'];need(set(v)=={'file','bytes','sha256','dependencies'} and v['file']=='focus.o' and {k:v[k] for k in ('bytes','sha256')}==pin(f('focus.o')) and v['dependencies']['sha256']==sha(f('focus.o.d')) and v['dependencies']['repo'][ROOT+'/focus.cpp']==PROJECTION['git_blob'],'exact role-specific projected helper and deps')
        need(r['binary']==pin(f('focus')) and r['needed']==LIBS,'exact ELF raw and declared library inventory')
        hd=f('elf-headers.txt').decode('ascii');dyn=f('elf-dynamic.txt').decode('ascii')
        need('ELF64' in hd and 'Advanced Micro Devices X86-64' in hd and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',hd) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in hd,'exact static ELF witness')
        stacks=[x for x in hd.splitlines() if x.strip().startswith('GNU_STACK')];need(len(stacks)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stacks[0]) and not re.search(r'\((?:RPATH|RUNPATH)\)',dyn) and re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dyn)==LIBS,'exact no executable stack or RPATH')
    a,b=role['off'],role['on'];changed=[k for k in m.CORE if {x:a['objects'][k][x] for x in ('bytes','sha256')}!={x:b['objects'][k][x] for x in ('bytes','sha256')}]
    need(changed==['src/query/algebra.cpp'] and all(a['objects'][k]['dependencies']==b['objects'][k]['dependencies'] for k in m.CORE) and a['entry']['dependencies']==b['entry']['dependencies'] and a['archive']!=b['archive'] and a['entry']['sha256']!=b['entry']['sha256'] and a['binary']!=b['binary'],'exact matched MCS pair, only algebra core changes')
    result={'status':'PASS_MATCHED_COMPILER_ONLY','s2':1,'b1':identity['b1'],'changed_core':changed,'roles':{r:{'role_json':pin(files[r+'/role.json']),'archive':v['archive'],'helper':{k:v['entry'][k] for k in ('bytes','sha256')},'elf':v['binary']} for r,v in role.items()},'native':False,'timing':False,'performance_claim':False}
    need(strict(files['identity.json'])==result and strict(files['summary.json'])=={'status':'PASS_MATCHED_COMPILER_ONLY','source':pin(files['source.json']),'identity':pin(files['identity.json']),'native':False,'timing':False},'exact pair and summary bindings')
    sums=''.join(sha(v)+'  '+k+'\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode()
    if checksummed:need(files['SHA256SUMS']==sums,'exact closed member checksums')
    return sums
def pair_result(m,out,identity,records):
    a,b=records['off'],records['on'];changed=[k for k in m.CORE if {x:a['objects'][k][x] for x in ('bytes','sha256')}!={x:b['objects'][k][x] for x in ('bytes','sha256')}]
    return {'status':'PASS_MATCHED_COMPILER_ONLY','s2':1,'b1':identity['b1'],'changed_core':changed,'roles':{r:{'role_json':pin(m.read(out/r/'role.json',m.LOG)),'archive':v['archive'],'helper':{k:v['entry'][k] for k in ('bytes','sha256')},'elf':v['binary']} for r,v in records.items()},'native':False,'timing':False,'performance_claim':False}
def main():
    repo=Path.cwd().resolve();m=load_base(repo);identity,product,helper,prior=source(m,repo);tool_check(m)
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);need(str(runner)=='/home/runner/work/_temp','exact prior static build root')
    work=Path(WORK);out=runner/'mandatory-b1-combination-static'
    need(not work.exists() and not out.exists(),'fresh static-only roots')
    work.mkdir(mode=0o700);out.mkdir(mode=0o700);records={}
    for r,mode in (('off',0),('on',1)):
        target=out/r;target.mkdir();records[r]=m.role(repo,mode,identity['b1'],work,target,product,helper,PROJECTION)
    shutil.rmtree(work);need(not work.exists() and source(m,repo)[0]==identity,'static cleanup and immutable source');tool_check(m)
    def emit(n,x):(out/n).write_bytes(canon(x)+b'\n')
    emit('source.json',identity);emit('identity.json',pair_result(m,out,identity,records))
    emit('cleanup.json',{'work_absent':True,'native_started':False,'fixture_executed':False})
    emit('summary.json',{'status':'PASS_MATCHED_COMPILER_ONLY','source':pin(m.read(out/'source.json',m.LOG)),'identity':pin(m.read(out/'identity.json',m.LOG)),'native':False,'timing':False})
    (out/'SHA256SUMS').write_bytes(gate(m,out,identity,prior,False));gate(m,out,identity,prior,True)
def standalone_gate(path):
    repo=Path.cwd().resolve();m=load_base(repo);identity,_,_,prior=source(m,repo)
    need(path.resolve(strict=True)==Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/'mandatory-b1-combination-static' and not Path(WORK).exists(),'exact own static artifact and cleanup')
    gate(m,path,identity,prior,True)
if __name__=='__main__':
    if sys.argv[1:]==[]:main()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':standalone_gate(Path(sys.argv[2]))
    else:raise SystemExit(78)
