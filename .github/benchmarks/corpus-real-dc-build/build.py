"""Fixed real-size cooperative D/C sealed corpus witness, compiler/static proof only.
No helper execution, product code, data acquisition, actual corpus or descriptor probe.
"""
from __future__ import annotations
import hashlib,json,os,pathlib,re,stat,struct,subprocess
D=pathlib.Path(__file__).resolve(strict=True).parent
SOURCE_SHA='e1f6db967c363c9bb39e5aabd0dc6be0f345058dcb8fe7a6f06b8315a933e1a4'
V5_PROOF='e4315a6df811782d4a4792a542f6cafbe5df8857e0c1af55b98da155d452bf37'
NEGATIVE_PROOF='036efe20cc56c1e77ed0a2b945cdaeec22142f5ffb31a7549fd90bcee15f3ba8'
TRANSPORT_PINS='9afeffc062bf6486080a195a4ecc31a5d2743a8ed63416d57345dfbb3c6f82b9'
TINY_DC_STATIC='06df8fd0458dc308030d5124913ff3bd3f5c53288a4162d457ba1bc8869e8fb1'
TINY_DC_ACTUAL='9fb5f9bb4721b7c0b605806de18dcfe7f17e52b18ab73fbe62bece18746a44ce'
REAL_STATIC='105b13f661856c030386d4e5511e1cadeaf421cdf7387cb93c892e79d25d5dfc'
PROTOCOL='sealed-memfd-real-size-fixed-r-d-c-close-g-eof-v1'
BASE='7d995ca5df0b918d73bda3c7a24cb40173f3ba80'
BRANCH='refs/heads/validation/corpus-real-dc-build-only-20261231'
FLAGS=['-O2','-std=c++20','-Wall','-Wextra','-Werror','-fno-lto','-fno-exceptions','-fno-rtti','-fPIE','-fstack-usage','-Wstack-usage=131072','-Wframe-larger-than=131072']
LINK=['-fno-lto','-pie','-Wl,--as-needed','-Wl,-z,noexecstack']
MIB=1024*1024
EXPECTED_TOOLS={'as': {'sha256': '47d12c68eeb3eaec0d3f64a1621ac78aac45cca34fe25acf05687535111277e3', 'size': 826608}, 'cc1plus': {'sha256': 'bbc9134550f57727ce9751e2629844f4ec532d10ec6ac9973124e24a9e16d388', 'size': 39974016}, 'collect2': {'sha256': '587940f4c645c0db8228c235a6121f1605d55ab6dfe3b016cc309a1b182b56a0', 'size': 475008}, 'compiler': {'sha256': 'fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b', 'size': 1309400}, 'ld': {'sha256': 'a3c0f23d411b268e79022a1601a070a9e4734f51f9fdc87e481d767705faff37', 'size': 1894568}, 'nm': {'sha256': 'dcff0833163565369df70c02d2c6f90f16795da819c5b50783c2982b3873c644', 'size': 48712}, 'readelf': {'sha256': 'e8d39917de83c420a1ae34bd61dcbcc57249cb006b1151ea907387e4124a372c', 'size': 822408}}
EXPECTED_VERSION='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0'
ALLOWED={'read','write','close','lseek','lseek64','fcntl','fcntl64','fstat','fstat64','nanosleep','__errno_location','memcmp','memset','memcpy','__memcpy_chk','__stack_chk_fail','__libc_start_main','__cxa_finalize','_ITM_deregisterTMCloneTable','_ITM_registerTMCloneTable','__gmon_start__','_GLOBAL_OFFSET_TABLE_'}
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
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and ci['run_attempt']=='1' and ci['job']=='corpus-real-dc-build-only' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'fresh exact first-attempt build-only job')
    source=D/'real_dc_input.cpp';need(sha(read(source,65536))==SOURCE_SHA and {p.name for p in D.iterdir()}=={'real_dc_input.cpp','build.py','PLAN.md'},'exact compiler-only source inventory, no corpus data')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);out=temp/'corpus-real-dc-build';need(not out.exists() and not out.is_symlink(),'fresh build output');out.mkdir(mode=0o700)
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
    need(target.strip()==b'x86_64-linux-gnu' and toolproof==EXPECTED_TOOLS and version.decode().splitlines()[0]==EXPECTED_VERSION,'exact prior actual compiler/tool identity, no substitute')
    obj=out/'real_dc_input.o';binary=out/'real_dc_input'
    compile_argv=[str(c),*FLAGS,'-c',str(source),'-o',str(obj)]
    link_argv=[str(c),*LINK,str(obj),'-o',str(binary)]
    # Only compile/link fixed source; artifact never appears as executable argv.
    command(compile_argv,out,65536,60);command(link_argv,out,65536,60)
    b=read(binary,16*MIB);ob=read(obj,16*MIB);elf(b,{3});elf(ob,{1})
    usage=read(out/'real_dc_input.su',65536);rows=[]
    for line in usage.decode('utf-8',errors='strict').splitlines():
        fields=line.split('\t');need(len(fields)==3 and fields[0].startswith(str(source)+':') and fields[1].isdigit() and fields[2]=='static','strict compiler static stack-usage row')
        rows.append(int(fields[1]))
    need(bool(rows) and 0<sum(rows)<=131072,'conservative static frame sum within fixed 128KiB bound; no dynamic stack')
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
    need(interp==['/lib64/ld-linux-x86-64.so.2'] and needed==['libc.so.6'] and len(re.findall(r'^\s*GNU_STACK.*\sRW\s+0x[0-9a-fA-F]+\s*$',h,re.M))==1 and '(RPATH)' not in dyn and '(RUNPATH)' not in dyn,'exact standard loader/libc only and no runtime path override')
    need(sha(read(source,65536))==SOURCE_SHA and all(descriptor(toolpaths[n],128*MIB)==toolproof[n] for n in toolpaths),'source and actual tools unchanged')
    witnesses={'object-undefined.txt':nm_obj,'binary-undefined.txt':nm_bin,'elf-header.txt':headers,'elf-dynamic.txt':dynamic,'elf-versions.txt':versions,'object-sections-relocs.txt':sections,'compiler-version.txt':version}
    for name,raw in witnesses.items():seal_output(out/name,raw)
    proof={'kind':'corpus-real-dc-build-only-v1','ci':ci,'parent':BASE,'source_sha256':SOURCE_SHA,'prior_fixed36_positive_proof_sha256':V5_PROOF,'prior_fixed36_negative_proof_sha256':NEGATIVE_PROOF,'source_only_data_transport_pins_sha256':TRANSPORT_PINS,'prior_tiny_dc_static_proof_sha256':TINY_DC_STATIC,'prior_tiny_dc_actual_proof_sha256':TINY_DC_ACTUAL,'prior_real_size_static_proof_sha256':REAL_STATIC,'protocol':PROTOCOL,'payload_bytes':14470954,'payload_lf':98643,'payload_sha256':'8d3572ccb85c21ba5916ec224b9717c1cff08f43876ebd441c74d106be93e01b','chunk_bytes':65536,'digest_implementation':'self-contained-FIPS180-4','static_stack_frame_sum_bytes':sum(rows),'static_stack_frames':rows,'corpus_data_in_build':False,'compiler_flags':FLAGS,'link_flags':LINK,'compile_recipe':['compiler',*FLAGS,'-c','SOURCE','-o','OBJECT'],'link_recipe':['compiler',*LINK,'OBJECT','-o','BINARY'],'toolchain':toolproof,'target':target.decode().strip(),'compiler_version_first_line':version.decode().splitlines()[0],'object_undefined':obj_symbols,'binary_undefined':bin_symbols,'elf_interp':interp[0],'needed':needed,'artifact_files':{name:descriptor(out/name,16*MIB) for name in ['real_dc_input','real_dc_input.o','real_dc_input.su',*witnesses]},'native_executed':False,'product_native_executed':False,'benchmark_executed':False,'capability_qualified':False,'real_corpus_used':False}
    pr=(json.dumps(proof,sort_keys=True,indent=2)+'\n').encode()
    seal_output(out/'build-proof.json',pr)
    inventory=sorted([*proof['artifact_files'],'build-proof.json'])
    sums=''.join(f'{sha(read(out/n,16*MIB))}  {n}\n' for n in inventory).encode()
    seal_output(out/'SHA256SUMS',sums)
    need({p.name for p in out.iterdir()}==set(inventory)|{'SHA256SUMS'},'exact build-only artifact inventory')
    print(json.dumps(proof,sort_keys=True),flush=True)
if __name__=='__main__':main()
