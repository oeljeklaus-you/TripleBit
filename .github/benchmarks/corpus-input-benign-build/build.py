"""Fixed synthetic 36-byte harmless source, compiler/static witness only.
No helper execution, no product native code, no actual dataset/descriptor probe.
"""
from __future__ import annotations
import hashlib,json,os,pathlib,re,stat,struct,subprocess
D=pathlib.Path(__file__).resolve(strict=True).parent
SOURCE_SHA='d088dbb28ce54b24e1bb10e8601939356002275c816d3061ecfa1cbfac51160d'
V2_SHA='7f3f64ee37a5d8876f29de3f10393a243d34e49e33f9d4d5f9ce748a2e4b9a1a'
PROTOCOL='sealed-memfd-synthetic-r-close-g-eof-v1'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BRANCH='refs/heads/validation/corpus-input-benign-build-only-20261231'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto','-fno-exceptions','-fno-rtti','-fPIE']
LINK=['-fno-lto','-pie','-Wl,--as-needed','-Wl,-z,noexecstack']
MIB=1024*1024
ALLOWED={'read','write','close','lseek','lseek64','fcntl','fcntl64','fstat','fstat64','nanosleep','__errno_location','memcmp','memset','memcpy','__stack_chk_fail','__libc_start_main','__cxa_finalize','_ITM_deregisterTMCloneTable','_ITM_registerTMCloneTable','__gmon_start__','_GLOBAL_OFFSET_TABLE_'}
REQUIRED=[{'read'},{'write'},{'close'},{'lseek','lseek64'},{'fcntl','fcntl64'},{'fstat','fstat64'},{'nanosleep'},{'__errno_location'}]
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno());need(stat.S_ISREG(a.st_mode) and 0<a.st_size<=limit,'bounded regular source/tool/artifact')
        b=f.read(limit+1);z=os.fstat(f.fileno());need(len(b)==a.st_size and all(getattr(a,k)==getattr(z,k) for k in ('st_size','st_dev','st_ino','st_mtime_ns','st_ctime_ns')),'stable exact bytes')
        return b
def descriptor(p,limit):
    b=read(p,limit);return {'size':len(b),'sha256':sha(b)}
def seal_output(p,b):
    need(not p.exists() and not p.is_symlink(),'fresh exact output')
    with p.open('xb') as f:f.write(b)
    need(read(p,MIB)==b,'exact output readback')
def command(argv,cwd,limit=65536,seconds=20):
    # Fixed compiler/static tool argv only; never an artifact as argv[0].
    r=subprocess.run(argv,cwd=cwd,timeout=seconds,check=True,capture_output=True)
    need(not r.stderr and len(r.stdout)<=limit,'bounded static tool output, zero stderr')
    return r.stdout
def ident_tool(path):
    p=pathlib.Path(path).resolve(strict=True);need(p.is_absolute() and os.access(p,os.X_OK),'actual fixed build tool executable')
    return p,descriptor(p,128*MIB)
def symbols(raw):
    found=set()
    for line in raw.decode('ascii').splitlines():
        q=line.split();need(len(q)==2 and q[0] in ('U','w','v'),'strict undefined nm record')
        name=q[1].split('@',1)[0];need(name in ALLOWED,'unapproved direct external symbol '+name);found.add(name)
    need(all(found&group for group in REQUIRED),'all fixed helper direct POSIX operations present')
    return sorted(found)
def elf(raw,types):
    need(len(raw)>=64 and raw[:7]==b'\x7fELF\x02\x01\x01' and struct.unpack_from('<H',raw,16)[0] in types and struct.unpack_from('<H',raw,18)[0]==62 and struct.unpack_from('<I',raw,20)[0]==1,'actual little-endian x86_64 ELF type')
def main():
    ci={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and ci['run_attempt']=='1' and ci['job']=='corpus-benign-build-only' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'fresh exact first-attempt build-only job')
    source=D/'benign_input.cpp';need(sha(read(source,65536))==SOURCE_SHA,'exact reviewed 36-byte harmless source')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);out=temp/'corpus-benign-build';need(not out.exists() and not out.is_symlink(),'fresh build output');out.mkdir(mode=0o700)
    toolpaths={};toolproof={}
    for name,path in [('compiler','/usr/bin/g++'),('readelf','/usr/bin/readelf'),('nm','/usr/bin/nm')]:
        exe,b=ident_tool(path);toolpaths[name]=exe;toolproof[name]=b
    c=toolpaths['compiler'];nm=toolpaths['nm'];reade=toolpaths['readelf']
    for name in ('cc1plus','collect2','as','ld'):
        raw=command([str(c),'-print-prog-name='+name],out,4096)
        txt=raw.decode('ascii').strip();need(txt and '\n' not in txt and '\x00' not in txt,'exact gcc subtool lookup')
        # GCC may return an unqualified fixed as or ld on this runner.
        exe=pathlib.Path(txt) if txt.startswith('/') else pathlib.Path('/usr/bin')/name
        need(txt.startswith('/') or txt==name,'no arbitrary subtool path')
        toolpaths[name],toolproof[name]=ident_tool(exe)
    version=command([str(c),'--version'],out,4096)
    target=command([str(c),'-dumpmachine'],out,128)
    need(target.strip()==b'x86_64-linux-gnu','exact compiler target')
    obj=out/'benign_input.o';binary=out/'benign_input'
    compile_argv=[str(c),*FLAGS,'-c',str(source),'-o',str(obj)]
    link_argv=[str(c),*LINK,str(obj),'-o',str(binary)]
    # Only compile/link fixed source; artifact never appears as executable argv.
    command(compile_argv,out,65536,60);command(link_argv,out,65536,60)
    b=read(binary,16*MIB);ob=read(obj,16*MIB);elf(b,{3});elf(ob,{1})
    bs=binary.stat();need(bs.st_mode&0o111 and not bs.st_mode&(stat.S_ISUID|stat.S_ISGID),'nonprivileged fixed helper ELF')
    nm_obj=command([str(nm),'-u',str(obj)],out);nm_bin=command([str(nm),'-D','-u',str(binary)],out)
    obj_symbols=symbols(nm_obj);bin_symbols=symbols(nm_bin)
    headers=command([str(reade),'-W','-h','-l',str(binary)],out)
    dynamic=command([str(reade),'-W','-d',str(binary)],out)
    versions=command([str(reade),'-W','-V',str(binary)],out)
    sections=command([str(reade),'-W','-S','-r',str(obj)],out)
    h=headers.decode('ascii');dyn=dynamic.decode('ascii')
    interp=re.findall(r'Requesting program interpreter: ([^\]]+)\]',h)
    needed=re.findall(r'\(NEEDED\).*?Shared library: \[([^\]]+)\]',dyn)
    need(interp==['/lib64/ld-linux-x86-64.so.2'] and needed==['libc.so.6'] and '(RPATH)' not in dyn and '(RUNPATH)' not in dyn,'exact standard loader/libc only and no runtime path override')
    need(sha(read(source,65536))==SOURCE_SHA and all(descriptor(toolpaths[n],128*MIB)==toolproof[n] for n in toolpaths),'source and actual tools unchanged')
    witnesses={'object-undefined.txt':nm_obj,'binary-undefined.txt':nm_bin,'elf-header.txt':headers,'elf-dynamic.txt':dynamic,'elf-versions.txt':versions,'object-sections-relocs.txt':sections,'compiler-version.txt':version}
    for name,raw in witnesses.items():seal_output(out/name,raw)
    proof={'kind':'corpus-input-synthetic-benign-build-only-v1','ci':ci,'parent':BASE,'source_sha256':SOURCE_SHA,'source_only_integration_manifest_sha256':V2_SHA,'protocol':PROTOCOL,'payload_bytes':36,'payload_sha256':'e5a79daca165c47a7815a7e6d9e644d65d45c6193a8b7525cbfbf9684eb13704','compiler_flags':FLAGS,'link_flags':LINK,'compile_recipe':['compiler',*FLAGS,'-c','SOURCE','-o','OBJECT'],'link_recipe':['compiler',*LINK,'OBJECT','-o','BINARY'],'toolchain':toolproof,'target':target.decode().strip(),'compiler_version_first_line':version.decode().splitlines()[0],'object_undefined':obj_symbols,'binary_undefined':bin_symbols,'elf_interp':interp[0],'needed':needed,'artifact_files':{name:descriptor(out/name,16*MIB) for name in ['benign_input','benign_input.o',*witnesses]},'native_executed':False,'product_native_executed':False,'benchmark_executed':False,'capability_qualified':False,'real_corpus_used':False}
    pr=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode()
    seal_output(out/'build-proof.json',pr)
    inventory=sorted([*proof['artifact_files'],'build-proof.json'])
    sums=''.join(f'{sha(read(out/n,16*MIB))}  {n}\n' for n in inventory).encode()
    seal_output(out/'SHA256SUMS',sums)
    need({p.name for p in out.iterdir()}==set(inventory)|{'SHA256SUMS'},'exact build-only artifact inventory')
    print(json.dumps(proof,sort_keys=True),flush=True)
if __name__=='__main__':main()
