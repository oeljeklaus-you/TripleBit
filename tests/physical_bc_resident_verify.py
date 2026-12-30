"""Independent lexical oracle and bounded diagnostic receiver. No timing."""
import argparse,collections,hashlib,json,os,pathlib,re,selectors,shlex,signal,subprocess,sys,time
P=pathlib.Path;ROOT=P.cwd().resolve()
READY=b'B1_WORKLOAD_READY_V1\n';SCOPE=b'SCOPE PHYSICAL-BC-RESIDENT-DIAGNOSTIC-V1\n'
BASE='6fc5b69ce6390855fbf33a1c2956b88a14fb9f4a';TREE='7f08e2bdca5cbf8e42587b7511fe4bfdda0de209'
COMPILER='/usr/bin/x86_64-linux-gnu-g++-13';COMPILER_SHA='1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769'
B='-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT=1';C='-DTRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER=1'
HOOK=['-DTRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT=1','-DTRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS=1']
CORE={'src/retrieval/hybrid.cpp','src/retrieval/text.cpp','src/retrieval/vector.cpp','src/rdf/regex.cpp','src/rdf/digest.cpp','src/rdf/rdf_value.cpp','src/rdf/shacl.cpp','src/sparql/syntax.cpp','src/sparql/sparql_update.cpp','src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/query/parallel/parallel_scan.cpp','src/query/parallel/query_workers.cpp','src/storage/storage.cpp','src/storage/wal_changes.cpp','src/storage/wal_dictionary.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/dataset_backup.cpp','src/storage/dataset_vacuum.cpp'}
PRODUCT={'CMakeLists.txt':'4ed103327a8d58b4f8acdda5a210b4a36ca25925','src/query/aggregate_producer_test.hpp':'c30acf33d95eaaf2ae54719081b4b8aeb1046c92','src/query/algebra.cpp':'ff211b2f0a289254dc98c41dee3e9cae16811607','src/query/basic_root_test.hpp':'e00a6feacf80ed23b3528b4e7068875f607cdd01','src/query/execution.cpp':'2e2961bc2cfc3ab51eebf3bec8c707eafbc2a6da','src/storage/ordered_probe_test.hpp':'78b0c38cf7880285c7399dedd9b90d36165b81de','tests/aggregate_producer.cpp':'f25bc08934772c092a45e71c36ecdc3e6e9be5b1','tests/physical_basic_root.cpp':'05f3275d8c5cede74c948507c263c93908d701c0','tests/physical_ordered_pair.cpp':'c69f6a2b5153e4612001d8d956d002c43a39390f','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d'}
def require(x,msg):
    if not x:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(data,h=14695981039346656037):
    for x in data:h=((h^x)*1099511628211)&((1<<64)-1)
    return h
def I(x):return '<urn:phys:'+x+'>'
def T(x,n):return I(x+f'{n:06d}')
def Q(v,b):return 'SELECT '+v+' WHERE { '+b+' }'
def pat(s,p,o):return ' '.join((s,p,o))+' . '
def integer(n):return '"'+str(n)+'"^^<http://www.w3.org/2001/XMLSchema#integer>'
PINS=[
 ('f27eff5ec9be167aed5f8fcf3500b0e2ded1688ad53db02698865b019faa18fe','3a9976c6f7eeba7898011914765c704658e480937b0094cfc212550fce6ffa18',1883597520762318010),
 ('87472b5475ac7c54fb87cc39982a667098353914508603a57a29e8ad7cad7944','67979802cfd478d79d0fc4019bb5969cc1c34d0480930850b3b6b8b4e496d3fc',15135775301970614258),
 ('f27eff5ec9be167aed5f8fcf3500b0e2ded1688ad53db02698865b019faa18fe','84e9e786ae1f5ed6249428dec83b895fa0ecf75eb5870d347fbe8fd6a7856e68',17180117430440125905),
 ('555c1ce067907dd09ecac3ef6671b15a6b306599be1e1feb730853e52f3e88d2','39b5d4bf72dcb9ad6dc5951ce0688e65692884526acfc86c1f08193a9109482d',20392799980281297)]
def fixture(cls):
    p,q=I('p'),I('q')
    if cls in (0,2):
        raw=[(T('s',i),p,T('o',i)) for i in range(16384)]
        rows=set(raw);n=len(rows);bgp=0
        if cls==0:query=Q('(COUNT(*) AS ?n) (COUNT(?absent) AS ?u)',pat('?s',p,'?o'));out=(integer(n),integer(0));prod=1;label='eager-index-count'
        else:query=Q('(COUNT(DISTINCT ?o) AS ?n)',pat('?s',p,'?o'));out=(integer(len({r[2] for r in rows})),);prod=0;label='-'
    else:
        hubs=4096 if cls==1 else 512;raw=[]
        for i in range(hubs):raw.extend([(T('h',i),p,T('a',4*i+j)) for j in range(4)]+[(T('h',i),q,T('b',3*i+j)) for j in range(3)])
        if cls==3:raw.extend([raw[0],raw[4]])
        rows=set(raw);left=collections.defaultdict(list);right=collections.defaultdict(list)
        for s,k,o in rows:(left if k==p else right)[s].append(o)
        # independent exact lexical join, not product estimates.
        joined=[(s,a,b) for s,aa in left.items() for a in aa for b in right[s]]
        n=len(joined);bgp=n if cls==3 else 0
        if cls==1:query=Q('(COUNT(*) AS ?n)',pat('?h',p,'?a')+pat('?h',q,'?b'));out=(integer(n),);prod=3;label='factorized-star-count'
        else:
            counts=collections.Counter(a for _,a,_ in joined)
            require(len(raw)==3586 and len(rows)==3584 and n==6144 and len(counts)==2048 and set(counts.values())=={3},'duplicate RDF input, exact intermediate multiplicity')
            query=Q('(COUNT(DISTINCT ?a) AS ?n)',pat('?h',p,'?a')+pat('?h',q,'?b'));out=(integer(len(counts)),);prod=0;label='-'
    data=''.join(' '.join(r)+' .\n' for r in raw).encode();qb=query.encode();bh=fnv(b''.join(t.encode()+b'\0' for t in out)+b'\xff')
    require((sha(data),sha(qb),bh)==PINS[cls],'independent predeclared fixture/hash pins')
    return [cls,len(raw),len(rows),fnv(data),fnv(qb),bh,prod,int(cls==3),bgp,n,1,1,1,8],label
def uint(x):
    require(re.fullmatch(r'0|[1-9][0-9]{0,19}',x) is not None,'canonical bounded integer')
    n=int(x);require(n<2**64,'uint64 bound');return n
def trace(line,cls,mode,producer):
    parts=line.split(' ');n=9 if cls==3 else 3
    require(parts[:4]==['TRACE',str(cls),str(mode),str(n)] and len(parts)==4+n,'exact trace frame')
    events=[x.split(',') for x in parts[4:]]
    require(events[0]==['B','0','0','0','0','0','0','0','0','0'] and events[1]==['C','0',str(producer)] and events[2]==['C','3',str(producer)],'actual outer B barrier and C selected/actual')
    if cls==3:
        require([int(e[1]) for e in events[3:]]==[1,2,6,7,8,11] and all(e[0]=='B' and len(e)==10 for e in events[3:]),'exact B nested plan sequence')
        for e in events[3:]:
            for x in e[1:]:uint(x)
        require(events[3][2:]==['0']*8 and events[4][2:]==['0']*8,'exact cost and merge observations')
        p,r,b,d=[list(map(uint,e[1:])) for e in events[5:]]
        require(p[:6]==[6,6,6,0,1,0] and p[8]==2 and p[6]<=2 and p[7]<=2,'exact natural MergeJoin plan')
        require(r==[7,6,6,0,1,0,0,0,0],'actual reservation one worker')
        require(b==[8,6,6,6,1,1,*p[6:]] and d==[11,6,6,6,1,1,*p[6:]],'bound and dispatched descriptor exactly retained')
    return events
def parse(raw):
    require(type(raw) is bytes and len(raw)<=65536 and raw.startswith(READY+SCOPE) and raw.endswith(b'\n') and raw.isascii(),'exact bounded complete diagnostic stdout')
    lines=raw.decode('ascii').split('\n');require(lines[-1]=='','EOF');lines=lines[2:-1];i=0;records=[]
    for cls in range(4):
        expected,label=fixture(cls);p=trace(lines[i],cls,0,expected[6]);o=trace(lines[i+1],cls,1,expected[6]);i+=2
        require(p==o,'same actual profiled/unprofiled nested route')
        if cls>=2:require(lines[i]==f'CANCEL {cls} 0 1','exact cancellation receipt');i+=1
        w=lines[i].split(' ');i+=1;require(w[0]=='CASE' and len(w)==27 and w[-1]==label,'exact class receipt')
        vals=list(map(uint,w[1:-1]));require(vals[:14]==expected,'actual exact lexical/graph/profile work')
        opens,rows,chunks,decoded,reads,hits,batches,peak,distinct,spill,dspill=vals[14:]
        require(reads==hits==spill==dspill==0,'actual resident scan/spill')
        if cls==0:require(opens==rows==chunks==batches==0,'metadata no physical work')
        else:require(opens>0 and rows>0,'actual nonmetadata scan')
        records.append({'class':cls,'exact':vals[:14],'physical':vals[14:],'label':label,'trace':p})
    require(lines[i:]==['DONE 4 8 4'],'exact terminal inventory')
    return records
def model():
    fixtures=[fixture(i) for i in range(4)]
    print('PASS 4 exact independent lexical oracle fixtures; new target raw3586 set3584 BGP6144 distinct2048')
    # Synthetic parser acceptance and rejection; no native invocation here.
    out=[READY.decode().strip(),SCOPE.decode().strip()]
    base='B,0,0,0,0,0,0,0,0,0'
    tail=['B,1,0,0,0,0,0,0,0,0','B,2,0,0,0,0,0,0,0,0','B,6,6,6,0,1,0,1,1,2','B,7,6,6,0,1,0,0,0,0','B,8,6,6,6,1,1,1,1,2','B,11,6,6,6,1,1,1,1,2']
    for cls,(vals,label) in enumerate(fixtures):
        events=[base,f'C,0,{vals[6]}',f'C,3,{vals[6]}']+(tail if cls==3 else [])
        out.extend([' '.join(['TRACE',str(cls),str(m),str(len(events)),*events]) for m in (0,1)])
        if cls>=2:out.append(f'CANCEL {cls} 0 1')
        physical=[0]*11 if cls==0 else [1,2,1,8,0,0,0,1,1,0,0]
        out.append(' '.join(['CASE',*map(str,vals+physical),label]))
    raw=('\n'.join([*out,'DONE 4 8 4'])+'\n').encode();require(len(parse(raw))==4,'pure parser valid')
    mutations=[raw[:-1],raw+b'extra\n',raw.replace(b'B,11,6,6,6',b'B,11,6,6,4',1),raw.replace(b'6144',b'6143',1),raw.replace(b'C,3,0',b'C,1,0',1),raw.replace(b'CANCEL 3 0 1',b'CANCEL 3 0 0'),raw.replace(b'TRACE 3 1 9',b'TRACE 3 1 8')]
    for x in mutations:
        try:parse(x)
        except (ValueError,IndexError):pass
        else:raise ValueError('invalid pure receipt admitted')
    print('PASS pure receiver model',len(mutations),'invalid receipts; no native')
    a,b=bytearray(b'a'*65530),bytearray(b'err')
    require(not preserve_slice(b,a,b'x'*10) and len(a)+len(b)==65536 and b.endswith(b'xxx'),'exact bounded partial stderr capture')
    require(not preserve_slice(a,b,b'x') and len(a)+len(b)==65536,'unchanged aggregate output cap')
    require(public_failure(ValueError('expected strict receipt'))['reason']=='expected strict receipt' and 'reason' not in public_failure(OSError(2,'missing','/private/path')),'bounded failure context, no path or environment values')
    print('PASS pure bounded capture/Failure context 3 checks; no native')
def git(*a):return subprocess.check_output(['git',*a],timeout=20).decode().strip()
def source_and_abi(bits,build):
    require(bits in ('00','01','10','11'),'fixed BC states, A absent')
    require(git('rev-parse','HEAD^')==BASE and git('rev-parse','HEAD^^{tree}')==TREE and git('status','--porcelain')=='','exact clean validation lineage')
    for path,pin in PRODUCT.items():require(git('rev-parse',BASE+':'+path)==pin and (path=='CMakeLists.txt' or git('rev-parse','HEAD:'+path)==pin),'exact immutable source pin')
    old=subprocess.check_output(['git','show',BASE+':CMakeLists.txt'],timeout=20);require((ROOT/'CMakeLists.txt').read_bytes()==old+CMAKE_APPEND.encode(),'validation-only CMake suffix')
    require(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())=={'.github/workflows/ci.yml','.github/workflows/physical-bc-resident-diagnostic.yml','CMakeLists.txt','tests/physical_bc_resident.cpp','tests/physical_bc_resident_verify.py'},'exact five validation-only paths')
    require(sha(P(COMPILER).resolve().read_bytes())==COMPILER_SHA,'exact actual compiler')
    flags=HOOK+([B] if bits[0]=='1' else [])+([C] if bits[1]=='1' else [])
    core=[];helper=0;norm={}
    for row in json.loads((build/'compile_commands.json').read_text()):
        args=row.get('arguments') or shlex.split(row['command']);p=P(row['file']).resolve().relative_to(ROOT).as_posix();obj=args[args.index('-o')+1]
        controlled=[x for x in args if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        require(sorted(controlled)==sorted(flags) and len(controlled)==len(set(controlled)) and P(args[0]).resolve()==P(COMPILER).resolve() and P(row['directory']).resolve()==build,'exact uniform BC diagnostic macros, no A or other flags')
        require(all(x in args for x in ('-O3','-DNDEBUG','-std=c++20','-c','-o')),'exact release diagnostic compile recipe')
        if obj.startswith('CMakeFiles/triplebit_core.dir/'):core.append(p)
        if obj.startswith('CMakeFiles/triplebit_physical_bc_resident.dir/'):require(p=='tests/physical_bc_resident.cpp','exact fixture TU');helper+=1
        require(obj not in norm,'unique configured object')
        norm[obj]=[x.replace(str(build),'<build>') for x in args if x not in flags]
    require(len(core)==21 and set(core)==CORE and helper==1 and len(norm)==28,'exact configured source inventory')
    return {'bits':'0'+bits,'compiler_sha256':COMPILER_SHA,'configured_tus':len(norm),'core_tus':len(core),'helper_tus':helper,'normalized_recipe':norm}
CAP=65536
def preserve_slice(dst,other,data):
    require(type(data) is bytes,'bounded capture bytes')
    remain=CAP-len(dst)-len(other)
    require(remain>=0,'bounded capture state')
    dst.extend(data[:remain])
    return len(data)<=remain
def public_failure(exc):
    # No inherited environment, command argv, credentials or arbitrary paths
    # are serialized. ValueError messages produced by require() are fixed.
    out={'type':type(exc).__name__,'errno':exc.errno if isinstance(exc,OSError) else None}
    if isinstance(exc,ValueError) and len(exc.args)==1 and type(exc.args[0]) is str and re.fullmatch(r'[A-Za-z0-9 /_.;,+():-]{1,160}',exc.args[0]):
        out['reason']=exc.args[0]
    return out
def diagnostic_run(build,output,bits):
    # Correctness receiver only. Never a protective performance qualification.
    require(bits in ('00','01','10','11'),'fixed BC states')
    state={'kind':'physical-bc-resident-diagnostic-receiver-v2','bits':'0'+bits,
           'phase':'nm','status':'HOLD','scope':'correctness only; no performance timing or benchmark gate approval',
           'marker_exact':False,'grant_written':False,'stdin_closed':False,'native_started':False,
           'native_returncode':None,'stdout_eof':False,'stderr_eof':False,'capture_truncated':False,
           'nm_returncode':None,'nm_capture_truncated':False,'cleanup_error':None,'error':None}
    out=bytearray();err=bytearray();nm_out=bytearray();nm_err=bytearray()
    child=None;sel=None
    def capture_native(key,chunk):
        if not preserve_slice(key.data,err if key.data is out else out,chunk):
            state['capture_truncated']=True
            return False
        return True
    def read_ready(key):
        chunk=os.read(key.fd,4096)
        if not chunk:
            sel.unregister(key.fileobj)
            state['stdout_eof' if key.data is out else 'stderr_eof']=True
            return True
        return capture_native(key,chunk)
    try:
        obj=build/'CMakeFiles/triplebit_physical_bc_resident.dir/tests/physical_bc_resident.cpp.o'
        try:
            nm=subprocess.run(['/usr/bin/nm','-u','-C',str(obj)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
            state['nm_returncode']=nm.returncode
            ok=preserve_slice(nm_out,nm_err,nm.stdout)
            ok=preserve_slice(nm_err,nm_out,nm.stderr) and ok
            state['nm_capture_truncated']=not ok
        except subprocess.TimeoutExpired as exc:
            ok=preserve_slice(nm_out,nm_err,exc.output or b'')
            ok=preserve_slice(nm_err,nm_out,exc.stderr or b'') and ok
            state['nm_capture_truncated']=not ok
            raise
        raw_nm=bytes(nm_out)
        require(state['nm_returncode']==0 and not nm_err and not state['nm_capture_truncated'] and 0<len(raw_nm)<=CAP and raw_nm.isascii(),'bounded actual helper object symbol list')
        forbidden=re.compile(r'filesystem::(?:__cxx11::)?(?:temp_directory_path|create_director|remove|directory_iterator|recursive_directory_iterator|file_size|symlink_status|status\()|basic_(?:if|of|f)stream|basic_filebuf|__basic_file|EVP_|(?:^|\s)(?:open|open64|openat|openat64|__open_2|__open64_2|fopen|fopen64|fclose|close|mkdir|mkdirat|rmdir|unlink|unlinkat|opendir|fdopendir|readdir|closedir|rename|renameat|mkstemp|mkdtemp|pread|pwrite|stat|stat64|fstat|fstat64|lstat|lstat64|__xstat|__fxstat|__lxstat)(?:@|$|\()',re.I)
        state['phase']='validate-symbols'
        require(not any(forbidden.search(x) for x in raw_nm.decode().splitlines()),'no direct helper filesystem/FD symbols except read/write handshake')
        state['phase']='launch'
        p=(build/'triplebit_physical_bc_resident').resolve(strict=True)
        require(p.parent==build and p.is_file() and not p.is_symlink(),'exact fixed native diagnostic target')
        env={k:v for k,v in os.environ.items() if not k.startswith(('LD_','MALLOC_','GLIBC_'))}
        child=subprocess.Popen([str(p)],cwd=build,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
        state['native_started']=True
        sel=selectors.DefaultSelector();sel.register(child.stdout,selectors.EVENT_READ,out);sel.register(child.stderr,selectors.EVENT_READ,err)
        state['phase']='awaiting-marker';end=time.monotonic()+90
        while sel.get_map():
            remaining=end-time.monotonic();require(remaining>0,'bounded correctness receiver')
            for key,_ in sel.select(remaining):
                require(read_ready(key) and not err,'bounded exact stdout, empty stderr')
                if not state['grant_written']:
                    require(READY.startswith(out),'only exact live prework marker before authorization')
                    if out==READY:
                        state['marker_exact']=True;state['phase']='grant'
                        require(child.poll() is None and child.stdin.write(b'G')==1,'actual live diagnostic grant')
                        child.stdin.flush();state['grant_written']=True
                        child.stdin.close();state['stdin_closed']=True;state['phase']='capture'
        state['phase']='normal-exit'
        state['native_returncode']=child.wait(timeout=max(0.01,end-time.monotonic()))
        require(state['grant_written'] and state['stdin_closed'] and state['stdout_eof'] and state['stderr_eof'] and state['native_returncode']==0 and not err and not state['capture_truncated'],'actual native normal exit')
        state['phase']='parse';raw=bytes(out);records=parse(raw)
        (output/'canonical.json').write_text(json.dumps(records,sort_keys=True,separators=(',',':'))+'\n')
        state['phase']='complete';state['status']='PASS'
        return records
    except BaseException as exc:
        state['error']=public_failure(exc)
        raise
    finally:
        # Fail closed on the original error. Preserve already observed bytes and
        # bounded EOF drain only after owned child has been killed/reaped.
        if child is not None:
            try:
                if child.poll() is None:os.killpg(child.pid,signal.SIGKILL)
                state['native_returncode']=child.wait(timeout=2)
                if sel is not None:
                    end=time.monotonic()+1
                    while sel.get_map() and time.monotonic()<end and not state['capture_truncated']:
                        for key,_ in sel.select(max(0,end-time.monotonic())):
                            if not read_ready(key):break
                if not child.stdin.closed:child.stdin.close()
                child.stdout.close();child.stderr.close()
            except (OSError,subprocess.TimeoutExpired,ValueError) as exc:
                state['cleanup_error']=public_failure(exc);state['status']='HOLD'
            finally:
                if sel is not None:sel.close()
        # No canonical result on HOLD, including post-parse cleanup error.
        if state['status']!='PASS':
            (output/'canonical.json').unlink(missing_ok=True)
        state.update({'stdout_bytes':len(out),'stderr_bytes':len(err),'stdout_sha256':sha(bytes(out)),'stderr_sha256':sha(bytes(err)),
                      'nm_stdout_bytes':len(nm_out),'nm_stderr_bytes':len(nm_err),'nm_stdout_sha256':sha(bytes(nm_out)),'nm_stderr_sha256':sha(bytes(nm_err))})
        (output/'raw.txt').write_bytes(out);(output/'raw.stderr').write_bytes(err)
        (output/'helper-undefined-symbols.txt').write_bytes(nm_out);(output/'helper-nm.stderr').write_bytes(nm_err)
        (output/'receiver.json').write_text(json.dumps(state,sort_keys=True,indent=2)+'\n')
        require(state['status']!='PASS' or state['cleanup_error'] is None,'actual receiver cleanup')
        if state['cleanup_error'] is not None:raise ValueError('actual receiver cleanup failure')
def main():
    a=argparse.ArgumentParser();a.add_argument('action',choices=('model','abi','run'));a.add_argument('--bits');a.add_argument('--build');a.add_argument('--out');x=a.parse_args()
    if x.action=='model':model();return
    b=P(x.build).resolve(strict=True);o=P(x.out);o.mkdir(exist_ok=True)
    if x.action=='abi':(o/'abi.json').write_text(json.dumps(source_and_abi(x.bits,b),sort_keys=True,indent=2)+'\n')
    else:
        diagnostic_run(b,o,x.bits)
        print('PASS native resident BC diagnostic exact 4 fixtures, 8 route traces, 4 cancellations, no performance timing')
CMAKE_APPEND='\n# Validation-only resident BC diagnostic; never built by default or timed.\nif(CMAKE_SYSTEM_NAME STREQUAL "Linux")\n    add_executable(triplebit_physical_bc_resident EXCLUDE_FROM_ALL tests/physical_bc_resident.cpp)\n    target_include_directories(triplebit_physical_bc_resident PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\n    target_link_libraries(triplebit_physical_bc_resident PRIVATE triplebit_core)\nendif()\n'
if __name__=='__main__':main()
