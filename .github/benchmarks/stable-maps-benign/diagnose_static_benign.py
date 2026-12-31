"""Exact static diagnostic only: preserve text evidence before original gate; never run/upload executable."""
import argparse,hashlib,json,os,pathlib,re,stat,struct,subprocess
import build_prework_benign as original
BRANCH='refs/heads/validation/stable-maps-benign-static-evidence-20261231'
ORIGINAL_BUILDER_SHA='8f9844afbcbc14b3743311a8b446118bec9f05e334bffb03c95c01aa83b618ba'
COMPILER_SHA='fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b'
COMPILER_VERSION='x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0'
need=original.need
sha=original.sha
read=original.read
def write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    with os.fdopen(fd,'wb') as stream:
        need(stream.write(raw)==len(raw),'exact new bounded text evidence')
    need(read(path,65536)==raw,'exact persisted evidence')
def canon(v):
    return (json.dumps(v,sort_keys=True,indent=2)+'\n').encode()
def static_gate(elf,undefined):
    # Original gate is the exact original source, not a broadened parser.
    return original.verify_static(elf,undefined)
def main():
    ci={k:os.environ.get(v) for k,v in [('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB')]}
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and ci['run_attempt']=='1' and ci['job']=='static-evidence-only' and type(ci['run_id']) is str and re.fullmatch(r'[1-9][0-9]{0,19}',ci['run_id']) and type(ci['head_sha']) is str and re.fullmatch(r'[0-9a-f]{40}',ci['head_sha']),'fresh exact static diagnostic branch')
    path=pathlib.Path(__file__).resolve(strict=True);source=path.with_name('benign_prework.cpp');prior=path.with_name('build_prework_benign.py')
    need(pathlib.Path(original.__file__).resolve(strict=True)==prior and sha(read(prior,65536))==ORIGINAL_BUILDER_SHA and sha(read(source,65536))==original.SOURCE_SHA,'exact unchanged source and original gate')
    compiler=pathlib.Path('/usr/bin/g++').resolve(strict=True);need(sha(read(compiler,32*1024**2))==COMPILER_SHA and os.access(compiler,os.X_OK),'exact previously approved compiler')
    v=subprocess.run([str(compiler),'--version'],check=True,timeout=10,capture_output=True)
    need(not v.stderr and v.stdout.decode('utf-8').splitlines()[0]==COMPILER_VERSION,'exact compiler version')
    temp=pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True);out=temp/'stable-maps-static-diagnostic-build';ev=temp/'stable-maps-static-diagnostic-text'
    need(not out.exists() and not out.is_symlink() and not ev.exists() and not ev.is_symlink(),'fresh distinct build and text evidence paths');out.mkdir(mode=0o700);ev.mkdir(mode=0o700)
    binary=out/'benign_prework'
    # Exact original compiler and flags. No helper execution.
    subprocess.run([str(compiler),*original.FLAGS,str(source),'-o',str(binary)],cwd=out,check=True,timeout=60)
    need(sha(read(source,65536))==original.SOURCE_SHA and sha(read(prior,65536))==ORIGINAL_BUILDER_SHA and sha(read(compiler,32*1024**2))==COMPILER_SHA,'unchanged compiler/gate/source')
    b=read(binary,16*1024**2);st=binary.stat()
    need(b[:6]==b'\x7fELF\x02\x01' and len(b)>=64 and struct.unpack_from('<H',b,18)[0]==62 and st.st_mode&0o111 and not st.st_mode&(stat.S_ISUID|stat.S_ISGID) and len(b)<=65536 and struct.unpack_from('<H',b,16)[0]==3,'original bounded x86-64 PIE identity gate')
    reports={}
    for name,argv in [('elf.txt',['/usr/bin/readelf','-W','-h','-l','-d']),('undefined.txt',['/usr/bin/nm','-D','-u'])]:
        tool=pathlib.Path(argv[0]).resolve(strict=True)
        v=subprocess.run([str(tool),'--version'],check=True,timeout=10,capture_output=True)
        need(not v.stderr and 0<len(v.stdout)<=4096,'exact bounded static tool identity')
        q=subprocess.run([str(tool),*argv[1:],str(binary)],check=True,timeout=10,capture_output=True)
        need(not q.stderr and 0<len(q.stdout)<=65536 and q.stdout.isascii(),'bounded exact text static report')
        write_new(ev/name,q.stdout)
        reports[name]={'sha256':sha(q.stdout),'size':len(q.stdout),'tool_sha256':sha(read(tool,32*1024**2)),'tool_version':v.stdout.decode('ascii').splitlines()[0],'argv':argv[1:]}
    meta={'kind':'stable-maps-static-diagnostic-evidence-v1','scope':'static text only; no executable authority','original_failed_run':52894054230,'original_gate_sha256':ORIGINAL_BUILDER_SHA,'source_sha256':original.SOURCE_SHA,'protocol':original.PROTOCOL,'flags':original.FLAGS,'compiler':{'sha256':COMPILER_SHA,'version':COMPILER_VERSION},'binary_observed_without_upload':{'sha256':sha(b),'size':len(b)},'reports':reports,'ci':ci,'native_executed':False,'executable_uploaded':False,'product_native_executed':False}
    write_new(ev/'evidence.json',canon(meta))
    # Preserve exact raw text and its digest before applying original strict gate.
    print('Exact undefined symbol report (static, no executable authority):',flush=True)
    print(read(ev/'undefined.txt',65536).decode('ascii'),end='',flush=True)
    result={'kind':'stable-maps-static-diagnostic-gate-v1','evidence_sha256':sha(read(ev/'evidence.json',65536)),'ci':ci,'no_executable_authority':True,'native_executed':False}
    try:
        symbols=static_gate(read(ev/'elf.txt',65536).decode('ascii'),read(ev/'undefined.txt',65536).decode('ascii'))
        result.update({'status':'ORIGINAL_GATE_PASS_TEXT_ONLY','symbols':symbols})
    except Exception as exc:
        reason=repr(exc);need(len(reason)<=4096,'bounded original gate error')
        result.update({'status':'HOLD_ORIGINAL_GATE_REJECTED','error_type':type(exc).__name__,'error':reason})
        raise
    finally:
        write_new(ev/'static-gate.json',canon(result))
        inventory=('elf.txt','undefined.txt','evidence.json','static-gate.json')
        write_new(ev/'SHA256SUMS',''.join(f'{sha(read(ev/n,65536))}  {n}\n' for n in inventory).encode())
        need({p.name for p in ev.iterdir()}==set(inventory)|{'SHA256SUMS'},'only exact five bounded diagnostic text members, no executable')
        print(json.dumps(result,sort_keys=True),flush=True)
if __name__=='__main__':main()
