"""Exact first ON+diagnostic snapshot compile-only failure diagnostic; never link or native."""
if not __debug__:raise RuntimeError("optimized Python disables required guard assertions")
import hashlib,importlib.util,json,math,os,re,resource,shutil,signal,stat,subprocess,sys,time,shlex
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/tbc-isolated-coalescer-on-snapshot-compile-diagnostic-typed-v2-20270102\",\"folder\":\".github/benchmarks/tbc-transaction-bucket-focused\",\"workflow\":\".github/workflows/tbc-isolated-coalescer-on-snapshot-compile-diagnostic-typed-v2.yml\",\"compiler_path\":\".github/benchmarks/tbc-transaction-bucket-focused/compile.py\",\"helper_path\":\".github/benchmarks/tbc-transaction-bucket-focused/focus.cpp\",\"receiver_path\":\".github/benchmarks/tbc-transaction-bucket-focused/receive.py\",\"adapter\":\".github/benchmarks/tbc-transaction-bucket-focused/focused.py\",\"overlay_path\":\".github/benchmarks/tbc-transaction-bucket-focused/DIAGNOSTIC-ONLY-EDITS.json\",\"macro\":\"TRIPLEBIT_PRIVATE_MEMORY_TRANSACTION_BUCKET_COALESCE\",\"product\":[{\"path\":\"src/storage/snapshot.cpp\",\"old_blob\":\"fc8329302a1c93db32e651ebcd4153dcadd6b75b\",\"new_blob\":\"656b135786172ad94905169736af44fb9ddf2409\",\"old_sha256\":\"3aa0eb6106861dce613b93e5c7b69165634447b9966fd994439815e16be4d8ac\",\"new_sha256\":\"f9694220998da9e991baa033a536dbaf314d82f4b9d4d5b3f5f6e01314cb72ad\"}],\"hooked\":[{\"path\":\"src/storage/snapshot.cpp\",\"blob\":\"647ccc74f818f73ccad33c17b7f989517e2ad443\"},{\"path\":\"src/storage/storage.cpp\",\"blob\":\"fdef31227ce2388c61f62a33cf2ed78f6bcff539\"},{\"path\":\"src/storage/graph.hpp\",\"blob\":\"590dc45a248407c720c54a3ad9c4e886c04a2f35\"},{\"path\":\"include/triplebit.hpp\",\"blob\":\"79b12e4456e78d1bd51c97976f371f69d62e1663\"},{\"path\":\"src/storage/tbc_diag.hpp\",\"blob\":\"d4deeab825175f2bd5e899faec53a090a8798ad2\"}],\"compiler_source\":{\"bytes\":16567,\"sha256\":\"7a74043b2e46cca04dc19eace254b3448bd099b3fe4e5a25272215afcfd318c8\"},\"helper_source\":{\"bytes\":12156,\"sha256\":\"bc4686eb7368169505e57e25fa450e7891ffc104840fb22f4083e557e414909b\"},\"receiver_source\":{\"bytes\":1370,\"sha256\":\"d5ab129f620cf930f30634a422211c7c9cda418ae7f471f1b89b5c0bf7f70bb0\"},\"overlay_source\":{\"bytes\":9672,\"sha256\":\"dd417d133328d542d057bd3dfe2bf814b69d48b448827d6e8e8fe709bc78aa0d\"},\"fixture_files\":[{\"path\":\".github/benchmarks/tbc-transaction-bucket-focused/tbc_diag.hpp\",\"bytes\":5494,\"sha256\":\"5dacf9e2ae586f2e96cd0233a933ee36983ba459bef574e63e4f59ab00c0723d\"},{\"path\":\".github/benchmarks/tbc-transaction-bucket-focused/EXPECTED-OFF.txt\",\"bytes\":1548,\"sha256\":\"1e67760ea0197ef455d89f02a3f134462891754040b671115f004c7fa4a5ca82\"},{\"path\":\".github/benchmarks/tbc-transaction-bucket-focused/EXPECTED-ON.txt\",\"bytes\":1546,\"sha256\":\"003958b55d7cf710c11dc4da94ed1c9bc7f4ce28c0b95d7e8800eeeb51647213\"}],\"expected_paths\":[\".github/benchmarks/tbc-transaction-bucket-focused/EXPECTED-OFF.txt\",\".github/benchmarks/tbc-transaction-bucket-focused/EXPECTED-ON.txt\"],\"expected_sources\":[{\"bytes\":1548,\"sha256\":\"1e67760ea0197ef455d89f02a3f134462891754040b671115f004c7fa4a5ca82\"},{\"bytes\":1546,\"sha256\":\"003958b55d7cf710c11dc4da94ed1c9bc7f4ce28c0b95d7e8800eeeb51647213\"}]}")
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CAP=65536;TOTAL=1024*1024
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
def fixed_git_identity(repo):
    head=git(repo,'rev-parse','HEAD').decode().strip()
    need(re.fullmatch(r'[0-9a-f]{40}',head) and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_REPOSITORY')=='oeljeklaus-you/TripleBit' and os.environ.get('GITHUB_JOB')=='compile_failure_diagnostic','exact first diagnostic source')
    event=strict_json(raw(Path(os.environ['GITHUB_EVENT_PATH']),2_000_000))
    event_identity(event,head)
    need(git(repo,'show','-s','--format=%P',head).decode().strip()==BASE and git(repo,'rev-parse',BASE+'^{tree}').decode().strip()==TREE,'exact sole parent')
    additions={PINS[k] for k in ('adapter','workflow','helper_path','receiver_path','compiler_path','overlay_path')}
    additions.update(v['path'] for v in PINS['fixture_files'])
    paths=git(repo,'diff','--name-status','HEAD^','HEAD').decode().splitlines()
    need(set(paths)=={'A\t'+p for p in additions}|{'M\t'+p['path'] for p in PINS['product']} and len(paths)==10 and git(repo,'status','--porcelain')==b'' and git(repo,'diff','--check','HEAD^','HEAD')==b'','exact one product plus nine validation changes')
    need(git(repo,'ls-tree','-r','HEAD^','.github/workflows')==b''.join(x+b'\n' for x in git(repo,'ls-tree','-r','HEAD','.github/workflows').splitlines() if not x.endswith(b'\t'+PINS['workflow'].encode())),'all inherited workflows exact')
    for name in ('compiler','helper','receiver','overlay'):
        exact(repo/PINS[name+'_path'],PINS[name+'_source'],2_000_000)
    for spec in PINS['fixture_files']:
        exact(repo/spec['path'],{'bytes':spec['bytes'],'sha256':spec['sha256']},2_000_000)
    for product in PINS['product']:
        candidate=raw(repo/product['path'],2_000_000)
        old=git(repo,'show',BASE+':'+product['path'])
        need(sha(candidate)==product['new_sha256'] and sha(old)==product['old_sha256'],'exact clean product source hashes')
        need(b'TRIPLEBIT_DIAGNOSTIC_TBC_FOCUS' not in candidate and b'TbcDiagnostic' not in candidate and b'tbc_diag.hpp' not in candidate,'test witness never in product')
        need(git(repo,'rev-parse','HEAD:'+product['path']).decode().strip()==product['new_blob'] and git(repo,'rev-parse',BASE+':'+product['path']).decode().strip()==product['old_blob'],'exact clean git blobs')
    return head

def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    need(spec is not None and spec.loader is not None,'exact source module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def output_receipt(m,log,argv):
    # This was missing in the original failed provider job. No environment or
    # credentials are read. Preserve exact bounded compiler output, not guesses.
    import base64
    data=m.read(log,m.LOG)
    prefix=(shlex.join(argv)+'\n').encode()
    need(data.startswith(prefix),'exact single compiler log prefix')
    body=data[len(prefix):]
    cap=16384
    first=body[:cap];tail=body[max(cap,len(body)-cap):] if len(body)>cap else b''
    return {'bytes':len(body),'sha256':sha(body),'first_base64':base64.b64encode(first).decode('ascii'),
            'last_base64':base64.b64encode(tail).decode('ascii'),'captured_bytes':len(first)+len(tail),
            'complete':len(first)+len(tail)==len(body)}
def main():
    need(sys.argv[1:]==[],'exact zero diagnostic arguments')
    repo=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    runner=Path(os.environ['RUNNER_TEMP']).resolve()
    head=fixed_git_identity(repo)
    m=load_module(repo/PINS['compiler_path'],'tbc_exact_focused_compiler_source')
    for path,digest in {**m.TOOL_PINS,**m.LIBS}.items():
        need(sha(m.read(Path(path).resolve(strict=True)))==digest,'exact original compiler tool/library '+path)
    work=runner/'tbc-transaction-bucket-focused-work'
    need(not work.exists(),'fresh exact original work path')
    src=work/'source';build=work/'build';log=work/'compiler.log';work.mkdir()
    primary=None;cleanup_error=None;receipt={'status':'INCOMPLETE','head':head,'tree':git(repo,'rev-parse',head+'^{tree}').decode().strip(),
        'native':False,'link':False,'performance_claim':False,'prior_failed_job':164945792103}
    initialized=False
    try:
        expected,dirs=m.inventory(m.git(repo,'ls-tree','-r','-z',head))
        clean=m.stage(repo,head,src,expected,dirs)
        patch=m.read(src/PINS['overlay_path'],m.LOG)
        original_expected=dict(expected);originals={}
        for row in m.OVERLAY:
            name=row['path'];product=src/name
            need(expected[name]==row['base']['git_blob'],'exact clean overlay source')
            original=m.read(product);originals[name]=original
            raw_hook=m.apply_hook(original,patch,name);product.write_bytes(raw_hook);expected[name]=row['hook']['git_blob']
        hdr=m.read(src/m.HEADER_TRACKED)
        need({**m.pin(hdr),'git_blob':m.blob(hdr)}==m.HEADER and expected[m.HEADER_TRACKED]==m.HEADER['git_blob'] and m.HEADER_STAGED not in expected and not (src/m.HEADER_STAGED).exists(),'exact dedicated staged diagnostic header')
        (src/m.HEADER_STAGED).write_bytes(hdr);expected[m.HEADER_STAGED]=m.HEADER['git_blob']
        before=m.source_check(src,expected,dirs);initialized=True;build.mkdir()
        receipt['clean_source']=clean;receipt['source_before']=before
        obj=build/'snapshot.cpp.o';dep=Path(str(obj)+'.d')
        flags=['-D'+m.CONF['macro']+'=1','-DTRIPLEBIT_DIAGNOSTIC_TBC_FOCUS=1','-O3','-DNDEBUG','-std=c++20']
        argv=[m.GXX,'-I'+str(src/'include'),'-I'+str(src/'src')]+flags+['-MD','-MF',str(dep),'-c',str(src/'src/storage/snapshot.cpp'),'-o',str(obj)]
        recipes=[];receipt['argv']=argv
        try:
            m.record_compile(argv,build,log,recipes)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired,ValueError,OSError) as e:
            primary=e
            receipt['status']='EXACT_SINGLE_ON_SNAPSHOT_COMPILER_COMMAND_FAILED_NO_LINK_NO_NATIVE'
            receipt['compile_error_type']=type(e).__name__
            receipt['compile_exit']=e.returncode if isinstance(e,subprocess.CalledProcessError) else None
        else:
            receipt['status']='EXACT_SINGLE_ON_SNAPSHOT_COMPILE_SUCCEEDED_NO_LINK_NO_NATIVE'
            receipt['compile_exit']=0
            try:
                raw_obj=m.read(obj);need(raw_obj[:4]==b'\x7fELF','exact compiled object only')
                receipt['object']=m.pin(raw_obj)
                dep_proof=m.dependencies(dep,obj,src,expected,src/'src/storage/snapshot.cpp',work)
                receipt['dependencies_sha256']=sha(canon(dep_proof))
            except (ValueError,OSError) as e:
                primary=e
                receipt['status']='COMPILE_SUCCEEDED_STATIC_WITNESS_FAILED_NO_LINK_NO_NATIVE'
                receipt['static_error_type']=type(e).__name__
        need(recipes==[argv],'exact one original compiler command')
        receipt['recipes']=recipes
        try:receipt['compiler_output']=output_receipt(m,log,argv)
        except (ValueError,OSError) as e:
            receipt['compiler_output']={'status':'UNAVAILABLE_OR_EXCEEDS_ORIGINAL_LOG_CAP','error_type':type(e).__name__}
            if primary is None:primary=e
    except Exception as e:
        if primary is None:primary=e
    finally:
        if initialized:
            try:
                after=m.source_check(src,expected,dirs);need(after==before,'exact hooked source after single compile')
                receipt['source_after']=after
                for row in m.OVERLAY:
                    name=row['path'];product=src/name
                    need({**m.pin(m.read(product)),'git_blob':m.blob(m.read(product))}==row['hook'],'exact hook before restoration')
                    product.write_bytes(originals[name])
                need(m.read(src/m.HEADER_STAGED)==hdr,'exact staged header before removal')
                (src/m.HEADER_STAGED).unlink()
                clean_after=m.source_check(src,original_expected,dirs);need(clean_after==clean,'exact clean inverse restoration')
                receipt['clean_after']=clean_after
            except Exception as e:cleanup_error=e
        try:shutil.rmtree(work);need(not work.exists(),'closed original private work')
        except Exception as e:
            if cleanup_error is None:cleanup_error=e
        receipt['work_absent']=not work.exists()
        receipt['cleanup_error_type']=None if cleanup_error is None else type(cleanup_error).__name__
        line='TBC_EXACT_SINGLE_COMPILE_DIAGNOSTIC '+json.dumps(receipt,sort_keys=True,separators=(',',':'))
        need(len(line.encode('ascii'))<=65536,'bounded diagnostic receipt')
        print(line,flush=True)
    if primary is not None:raise primary
    if cleanup_error is not None:raise cleanup_error
if __name__=='__main__':main()
