"""Guarded B1 W/R matched diagnostic compiler-only controller; no helper execution."""
import hashlib,json,os,re,shutil,sys,shlex
from pathlib import Path
sys.dont_write_bytecode=True
import static_base as base
import controller as ctrl
ROOT=ctrl.CODE
WORK=Path('/home/runner/work/_temp/mandatory-s2-combination-work')
OUT=Path('/home/runner/work/_temp/b1-phase-static')
BRANCHES={p:'validation/b1-phase-'+p+'-compile-only-v3-20270101' for p in ('W','R')}
WORKFLOW='.github/workflows/b1-phase-diagnostic-compile-only.yml'
PINS=json.loads("{\"src/storage/snapshot.cpp\":{\"bytes\":498344,\"sha256\":\"a6a963c8e1007d3fcaa21ef989f02e982b2d4ef80776ebab08255df693693ccf\",\"git_blob\":\"55912c462592eec3e5abc68ebd0fac39da6e0e17\",\"status\":\"M\"},\"src/query/algebra.cpp\":{\"bytes\":181169,\"sha256\":\"3100cf28354c628c831369c98f863a9b3135bba4056aa81121f2e7997142457b\",\"git_blob\":\"4a44fafd4ab443d8f2afbe080c50e82d08902298\",\"status\":\"M\"},\"src/storage/b1_phase_diagnostic.hpp\":{\"bytes\":1404,\"sha256\":\"85ebb23777f5791969ffc3213a52682595a6dd54ee5194ff9acfe71d2b4f287f\",\"git_blob\":\"974877b9fa5f341a5dd8b8a4417f830492b80e0a\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/diagnostic_common.hpp\":{\"bytes\":9453,\"sha256\":\"c1e1380c337dec5425da0f770925730d8e8b87adfe5bb416ba92a41bd1f0dd57\",\"git_blob\":\"473de90a18972fc0e8e1f23756c6f0a998c108dd\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/qualify_w.cpp\":{\"bytes\":1963,\"sha256\":\"a70cf5abed3aad50688e53cae2272691639ce7aae145009239ca1b70f4dbb628\",\"git_blob\":\"3151a7fdedb052ab1f3a6afb99ee15189cd493e4\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/qualify_r.cpp\":{\"bytes\":3028,\"sha256\":\"076c48bdd4a679cd0a46fa43bdff2a6ba86a09440048d1ed44860ba55007a7c3\",\"git_blob\":\"0c2f4df2853285cc41e1e7b3cab463f8c2e4a5a8\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/rank_oracle.py\":{\"bytes\":11892,\"sha256\":\"452b60054e62b55f63516fa79dde73ed501f10f01f354df659f24617ab3e5207\",\"git_blob\":\"8026178d6d77e5dbdf9f822cf80d1e1f546bee81\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/phase_receive.py\":{\"bytes\":7290,\"sha256\":\"8f08a9ad670e16f3890b7099ba3bd909086d1ca0ea82c2524b9f9b9558801dc6\",\"git_blob\":\"a7de9dfa7f93fe983076b8aed1fa7ad7384c5712\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/controller.py\":{\"bytes\":13498,\"sha256\":\"96640304ca2c7f0685170bc606cf77f8361e53e8c28c3491544237d0f52b5e7a\",\"git_blob\":\"748700048a4e702674c20921bdc8751e6f787030\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/EXPECTED-PURE.json\":{\"bytes\":11815,\"sha256\":\"55966fdc47ed644fe6d132d33abb45980cc06000a0c5855aa7af45ba2df3f88b\",\"git_blob\":\"1998f2c0dafa6c3d8ae239d587f54b75064b47fb\",\"status\":\"A\"},\".github/benchmarks/b1-phase-diagnostic/no_file_guard.py\":{\"bytes\":12580,\"sha256\":\"81b9772f73bf1b40777f21f8099297621079a2873bd4b041b0715c817753e768\",\"git_blob\":\"5bffcbde6b952fc4a228d56538a4e35f18a0fe18\",\"status\":\"A\"}}")
PROJECTION=json.loads("{\"W\":{\"bytes\":1904,\"sha256\":\"2d62865530f121f3eaebbdd03a1761dcbae3f180313d1215e21385a239042b2d\",\"git_blob\":\"f5d56771721aad2e54478b477bc24e8fb3580738\"},\"R\":{\"bytes\":2969,\"sha256\":\"26d05dcc160ccbd818617f59800b42bef560c2d1f1262c0e6b4c16ea3592763d\",\"git_blob\":\"1e967e8da6b01918d399bc02e6ee97ff815ec1ca\"}}")
BASE_PIN={'bytes':11930,'sha256':'2feff615e2c0ae1e4ba0dfa0fc3be958b6c62b2afa0b5e3622672cd822035306'}
LIBS=['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6']
def need(v,m):ctrl.need(v,m)
def emit(path,obj):path.write_bytes(ctrl.canon(obj)+b'\n')
def source(repo):
    env=os.environ
    need(env.get('GITHUB_EVENT_NAME')=='push' and env.get('GITHUB_RUN_ATTEMPT')=='1' and env.get('GITHUB_JOB')=='compile' and env.get('RUNNER_OS')=='Linux' and env.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and env.get('RUNNER_TEMP')=='/home/runner/work/_temp','exact first compiler environment')
    phase=next((p for p,v in BRANCHES.items() if env.get('GITHUB_REF')=='refs/heads/'+v),None);head=env.get('GITHUB_SHA');run=env.get('GITHUB_RUN_ID','')
    need(phase in BRANCHES and type(head) is str and re.fullmatch('[0-9a-f]{40}',head) and head!='0'*40 and re.fullmatch('[1-9][0-9]*',run),'exact compiler identity')
    e=ctrl.strict(base.read(Path(env['GITHUB_EVENT_PATH']),base.LOG));wanted={'ref':'refs/heads/'+BRANCHES[phase],'created':True,'deleted':False,'forced':False,'before':'0'*40,'after':head}
    need(type(e) is dict and all(k in e for k in wanted) and ctrl.canon({k:e[k] for k in wanted})==ctrl.canon(wanted) and type(e.get('repository')) is dict and e['repository'].get('full_name')=='oeljeklaus-you/TripleBit','strict bounded first-created event')
    need(base.git(repo,'rev-parse','HEAD').decode().strip()==head and base.git(repo,'show','-s','--format=%P','HEAD').decode().strip()==ctrl.PARENT and base.git(repo,'rev-parse','HEAD^^{tree}').decode().strip()==ctrl.PARENT_TREE,'exact parent/source')
    tree=base.git(repo,'rev-parse','HEAD^{tree}').decode().strip()
    changes=base.git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    want={v['status']+'\t'+p for p,v in PINS.items()}|{'A\t'+ROOT+'/static_base.py','A\t'+ROOT+'/static_compile.py','A\t'+WORKFLOW}
    need(len(changes)==len(want) and set(changes)==want and base.git(repo,'status','--porcelain')==b'' and base.git(repo,'diff','--check','HEAD^','HEAD')==b'','closed source changes and whitespace')
    for k,p in PINS.items():
        raw=base.read(repo/k,base.LOG);need(ctrl.pin(raw)=={x:p[x] for x in ('bytes','sha256')} and base.blob(raw)==p['git_blob'],'exact V2 source '+k)
    need(ctrl.pin(base.read(repo/ROOT/'static_base.py',base.LOG))==BASE_PIN,'exact reviewed static donor')
    for p,h in {**base.TOOL_PINS,**base.LIBS}.items():need(base.sha(base.read(Path(p).resolve(strict=True)))==h,'exact static tool')
    return {'phase':phase,'head':head,'tree':tree,'parent':ctrl.PARENT,'parent_tree':ctrl.PARENT_TREE,'event':wanted,'source_sha256':ctrl.sha(ctrl.canon(PINS)),'provider':{'repository':'oeljeklaus-you/TripleBit','run_id':int(run),'run_attempt':1,'job':'compile'},'native':False,'timing':False}
def projected(raw,phase):
    line=('#error "HARD HOLD: B1 phase diagnostic '+phase+' is nonlaunchable"\n').encode()
    need(raw.count(line)==1,'exact single hard deny only in temporary selected helper')
    b=raw.replace(line,b'');need({**ctrl.pin(b),'git_blob':base.blob(b)}==PROJECTION[phase],'exact fixed temporary projection');return b
def role(repo,identity,r,out):
    phase=identity['phase'];src=WORK/'source';build=WORK/'build'
    need(not src.exists() and not build.exists(),'fresh exact identical absolute source/build path')
    expected,dirs=base.inventory(base.git(repo,'ls-tree','-r','-z',identity['head']))
    clean=base.stage(repo,identity['head'],src,expected,dirs)
    helper=ROOT+'/qualify_'+phase.lower()+'.cpp'
    raw=base.read(src/helper,base.LOG);b=projected(raw,phase)
    (src/helper).write_bytes(b);expected[helper]=base.blob(b)
    before=base.source_check(src,expected,dirs);build.mkdir()
    commands=ctrl.compiler_plan(phase,r,str(src),str(build));recipes=[];log=out/'compiler.log'
    for command in commands:base.record_compile(command,build,log,recipes)
    need(recipes==commands,'exact commands')
    objs=[build/(Path(p).name+'.o') for p in ctrl.CORE];archive=build/'libtriplebit_core.a';helper_obj=build/'focused.o';exe=build/'focused'
    names=[p.name for p in objs]
    need(base.command([base.AR,'t',archive],build).decode('ascii').splitlines()==names,'exact archive order')
    for obj in objs:need(base.command([base.AR,'p',archive,obj.name],build)==base.read(obj),'exact raw member equality')
    leaves,ds=base.walk(build,base.MEMBER)
    need(not ds and set(leaves)==set(names)|{n+'.d' for n in names}|{'libtriplebit_core.a','focused.o','focused.o.d','focused'},'closed static build inventory')
    allobjs={}
    for name,obj in zip(ctrl.CORE+[helper],objs+[helper_obj]):
        dep=Path(str(obj)+'.d');allobjs[name]={'file':obj.name,**ctrl.pin(base.read(obj)),'dependencies':base.dependencies(dep,obj,src,expected,src/name,WORK)}
        (out/dep.name).write_bytes(base.read(dep,base.LOG))
    binary,head,dynamic,needed=base.elf(exe,build);need(needed==LIBS,'exact dynamic library order')
    for p in (archive,helper_obj,exe):(out/p.name).write_bytes(base.read(p))
    (out/'elf-headers.txt').write_text(head);(out/'elf-dynamic.txt').write_text(dynamic)
    after=base.source_check(src,expected,dirs);need(after==before,'exact projected source immutable')
    rec={'phase':phase,'role':r,'flags':ctrl.flags(phase,r),'clean':clean,'source_before':before,'source_after':after,'projection':{'path':helper,**ctrl.pin(b),'git_blob':base.blob(b)},'objects':allobjs,'archive':ctrl.pin(base.read(archive)),'elf':binary,'needed':needed,'commands':commands,'native':False}
    emit(out/'role.json',rec);shutil.rmtree(src);shutil.rmtree(build)
    return rec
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
def source_inventories(repo,identity):
    # Reconstruct from Git independently after the staged compiler tree is destroyed.
    original,dirs=base.inventory(base.git(repo,'ls-tree','-r','-z',identity['head']))
    helper=ROOT+'/qualify_'+identity['phase'].lower()+'.cpp'
    need(original.get(helper)==PINS[helper]['git_blob'],'exact original helper blob')
    projected=dict(original);projected[helper]=PROJECTION[identity['phase']]['git_blob']
    def receipt(files):
        payload=b''.join(('100644 '+files[p]+'\t'+p+'\0').encode() for p in sorted(files))
        return {'leaves':len(files),'dirs':len(dirs),'digest':ctrl.sha(payload)}
    return projected,receipt(original),receipt(projected)
def dep_receipt(raw,owner,obj,projected,system_read=None):
    need(type(raw) is bytes and 0<len(raw)<=base.LOG and raw.endswith(b'\n'),'exact bounded dependency bytes')
    text=raw.decode('utf-8','strict').replace('\\\n',' ')
    lhs,sep,rhs=text.partition(':');need(sep==':' and shlex.split(lhs)==[str(WORK/'build'/obj)],'exact owning dependency target')
    src=WORK/'source';names=shlex.split(rhs)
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
            if system_read is None:
                actual=q.resolve(strict=True);need(str(actual).startswith(('/usr/include/','/usr/lib/')),'ordinary resolved system dependency')
                key=str(actual);digest=base.sha(base.read(actual,empty=True))
            else:
                key,digest=system_read(q)
            need(key.startswith(('/usr/include/','/usr/lib/')) and key not in system and re.fullmatch('[0-9a-f]{64}',digest),'unique exact live system dependency')
            system[key]=digest
        need(key not in seen,'unique resolved dependency');seen.add(key)
    need(owner in repo,'exact mandatory source dependency')
    return {'repo':repo,'system':system,'sha256':ctrl.sha(raw)}
def log_commands(raw,commands):
    need(type(raw) is bytes and 0<len(raw)<=base.LOG and raw.endswith(b'\n'),'exact bounded complete compiler log')
    lines=raw.decode('utf-8','strict').splitlines()
    starts=tuple(p+' ' for p in (base.GXX,base.AR,base.RANLIB))
    observed=[line for line in lines if line.startswith(starts)]
    need(observed==[shlex.join(q) for q in commands] and len(observed)==25,'exact 25 recorded commands once in order')
def checked_elf(path,raw,header,dynamic):
    # Never execute generated code: fixed donor's readelf command allowlist only.
    actual,hd,dyn,needed=base.elf(path,path.parent)
    need(ctrl.canon(actual)==ctrl.canon(ctrl.pin(raw)) and hd.encode('ascii')==header and dyn.encode('ascii')==dynamic and needed==LIBS,'raw ELF and exact independent fixed readelf metadata')
    return actual
def gate(out,identity,checksummed,repo=None):
    if repo is None:repo=Path.cwd().resolve()
    projected,clean,projection=source_inventories(repo,identity)
    phase=identity['phase'];roles=ctrl.roles(phase);names={ctrl.label(r) for r in roles}
    leaves,dirs=base.walk(out,base.MEMBER)
    local={'compiler.log','role.json','libtriplebit_core.a','focused','focused.o','focused.o.d','elf-headers.txt','elf-dynamic.txt'}|{Path(p).name+'.o.d' for p in ctrl.CORE}
    expected={'source.json','identity.json','cleanup.json','summary.json'}|{n+'/'+p for n in names for p in local}
    if checksummed:expected.add('SHA256SUMS')
    need(set(leaves)==expected and dirs==names and sum(v[1] for v in leaves.values())<=base.TOTAL,'closed exact static packet')
    files={k:base.read(v[0],base.LOG if k.endswith(('.json','.txt','.log','.d')) or k=='SHA256SUMS' else base.MEMBER) for k,v in leaves.items()}
    need(ctrl.canon(ctrl.strict(files['source.json']))==ctrl.canon(identity) and ctrl.canon(ctrl.strict(files['cleanup.json']))==ctrl.canon({'work_absent':True,'native_started':False,'fixture_executed':False}),'exact source and cleanup')
    binding={};records={}
    for r in roles:
        n=ctrl.label(r);f=lambda k:files[n+'/'+k];v=ctrl.strict(f('role.json'));records[n]=v
        need(type(v['role']) is int and v['role']==r and v['phase']==phase and v['native'] is False and v['flags']==ctrl.flags(phase,r) and v['commands']==ctrl.compiler_plan(phase,r,str(WORK/'source'),str(WORK/'build')) and ctrl.canon(v['clean'])==ctrl.canon(clean) and ctrl.canon(v['source_before'])==ctrl.canon(projection) and ctrl.canon(v['source_after'])==ctrl.canon(projection),'exact compiler role and independently reconstructed source')
        need(set(v)=={'phase','role','flags','clean','source_before','source_after','projection','objects','archive','elf','needed','commands','native'},'closed exact static role receipt')
        ar=archive(f('libtriplebit_core.a'));need(list(ar)==[Path(p).name+'.o' for p in ctrl.CORE],'exact raw archive member names')
        need(ctrl.canon(v['archive'])==ctrl.canon(ctrl.pin(f('libtriplebit_core.a'))) and ctrl.canon(v['elf'])==ctrl.canon(ctrl.pin(f('focused'))) and v['needed']==LIBS,'raw archive and ELF pins')
        helper=ROOT+'/qualify_'+phase.lower()+'.cpp';need(set(v['objects'])==set(ctrl.CORE)|{helper},'exact 22 object receipts')
        for k,x in v['objects'].items():
            name='focused.o' if k==helper else Path(k).name+'.o'
            need(set(x)=={'file','bytes','sha256','dependencies'} and x['file']==name and ctrl.canon(x['dependencies'])==ctrl.canon(dep_receipt(f(name+'.d'),k,name,projected)),'exact independently reconstructed raw dependency')
            if k!=helper:need(ctrl.canon({j:x[j] for j in ('bytes','sha256')})==ctrl.canon(ctrl.pin(ar[name])),'exact raw core object')
        need(ctrl.canon(v['projection'])==ctrl.canon({'path':helper,**PROJECTION[phase]}) and v['objects'][helper]['dependencies']['repo'][helper]==v['projection']['git_blob'],'exact projected helper dependency')
        need(ctrl.canon({k:v['objects'][helper][k] for k in ('bytes','sha256')})==ctrl.canon(ctrl.pin(f('focused.o'))),'exact raw helper object')
        log_commands(f('compiler.log'),v['commands'])
        checked_elf(out/n/'focused',f('focused'),f('elf-headers.txt'),f('elf-dynamic.txt'))
        hd=f('elf-headers.txt').decode('ascii');dyn=f('elf-dynamic.txt').decode('ascii')
        need('ELF64' in hd and 'Advanced Micro Devices X86-64' in hd and re.search(r'Type:\s+DYN \(Position-Independent Executable file\)',hd) and '[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in hd,'exact ELF witness')
        stack=[x for x in hd.splitlines() if x.strip().startswith('GNU_STACK')]
        need(len(stack)==1 and re.search(r'\sRW\s+0x[0-9a-f]+\s*$',stack[0]) and not re.search(r'\((?:RPATH|RUNPATH)\)',dyn) and re.findall(r'\(NEEDED\)\s+Shared library: \[([^\]]+)\]',dyn)==LIBS,'exact ELF stack and dependencies')
        binding[n]={'role':r,'elf':v['elf'],'src':str(WORK/'source'),'build':str(WORK/'build'),'commands':v['commands'],'static_receipt_sha256':ctrl.sha(f('role.json'))}
    if phase=='W':
        a,b=records['off'],records['on']
        changed=[k for k in ctrl.CORE if {j:a['objects'][k][j] for j in ('bytes','sha256')}!={j:b['objects'][k][j] for j in ('bytes','sha256')}]
        need(changed==['src/storage/snapshot.cpp'] and a['archive']!=b['archive'] and a['elf']!=b['elf'] and all(a['objects'][k]['dependencies']==b['objects'][k]['dependencies'] for k in ctrl.CORE),'expected isolated B1 snapshot object delta and same dependencies')
    result={'phase':phase,'roles':binding,'status':'PASS_STATIC_COMPILER_ONLY','native':False,'timing':False}
    need(ctrl.canon(ctrl.strict(files['identity.json']))==ctrl.canon(result) and ctrl.canon(ctrl.strict(files['summary.json']))==ctrl.canon({'status':'PASS_STATIC_COMPILER_ONLY','source':ctrl.pin(files['source.json']),'identity':ctrl.pin(files['identity.json']),'native':False,'timing':False}),'exact static summary')
    sums=''.join(ctrl.sha(v)+'  '+k+'\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode()
    if checksummed:need(files['SHA256SUMS']==sums,'exact raw static sums')
    return sums
def main():
    repo=Path.cwd().resolve();identity=source(repo)
    if sys.argv[1:]==['--artifact-gate']:
        need(not WORK.exists(),'exact stage absent');gate(OUT,identity,True);return
    need(sys.argv[1:]==[] and not WORK.exists() and not OUT.exists(),'fresh compiler-only output')
    WORK.mkdir(mode=0o700);OUT.mkdir(mode=0o700);results={}
    for r in ctrl.roles(identity['phase']):
        n=ctrl.label(r);target=OUT/n;target.mkdir();v=role(repo,identity,r,target)
        results[n]={'role':r,'elf':v['elf'],'src':str(WORK/'source'),'build':str(WORK/'build'),'commands':v['commands'],'static_receipt_sha256':ctrl.sha(base.read(target/'role.json',base.LOG))}
    WORK.rmdir();need(not WORK.exists() and source(repo)==identity,'exact source and cleanup')
    emit(OUT/'source.json',identity);emit(OUT/'identity.json',{'phase':identity['phase'],'roles':results,'status':'PASS_STATIC_COMPILER_ONLY','native':False,'timing':False})
    emit(OUT/'cleanup.json',{'work_absent':True,'native_started':False,'fixture_executed':False})
    emit(OUT/'summary.json',{'status':'PASS_STATIC_COMPILER_ONLY','source':ctrl.pin(base.read(OUT/'source.json',base.LOG)),'identity':ctrl.pin(base.read(OUT/'identity.json',base.LOG)),'native':False,'timing':False})
    (OUT/'SHA256SUMS').write_bytes(gate(OUT,identity,False));gate(OUT,identity,True)
if __name__=='__main__':main()
