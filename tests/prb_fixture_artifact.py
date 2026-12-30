"""One bounded synthetic fixture build and reopening correctness; never a benchmark."""
import hashlib,json,os,shlex,shutil,stat,struct,subprocess,sys,tempfile,zlib
from pathlib import Path
import prb_matched_verify as matched
import prb_focused_verify as prior
import prb_matched_build as old
BASE='3352e7bf6012806270663257350960eee95ae34d'
TREE='4c0dff96a01dae119c081b5b3344bb6d28794464'
PATHS={'.github/workflows/ci.yml','.github/workflows/prb-fixture-artifact.yml','CMakeLists.txt','tests/prb_fixture_artifact.cpp','tests/prb_fixture_artifact.py','tests/prb_fixture_model.json'}
MODEL=Path('tests/prb_fixture_model.json')
def need(x,m):
    if not x: raise RuntimeError(m)
def sha(x):return hashlib.sha256(x).hexdigest()
def git(*a):return subprocess.check_output(['git',*a]).decode().strip()
def dump(path,x):path.write_text(json.dumps(x,sort_keys=True,separators=(',',':'))+'\n')
def source(out):
    need(git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse','HEAD^^{tree}')==TREE,'source lineage')
    need(not git('status','--porcelain') and set(git('diff','--name-only','HEAD^','HEAD').splitlines())==PATHS,'exact scope')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    for name,pin in old.PINS.items():need(prior.blob(Path(name).read_bytes())==pin,'unchanged '+name)
    need(prior.blob(Path('src/storage/snapshot.cpp').read_bytes())=='fc8329302a1c93db32e651ebcd4153dcadd6b75b','snapshot source')
    need(sha(MODEL.read_bytes())=='0a00d2dddf011b3110611464defe11df55409bd10663c184889333fae8d1a27e','exact independent model')
    out.mkdir()
    dump(out/'source.json',{'head':git('rev-parse','HEAD'),'parent':BASE,'base_tree':TREE,'tree':git('rev-parse','HEAD^{tree}'),'paths':{p:sha(Path(p).read_bytes()) for p in sorted(PATHS)},'prior_hold':matched.PRIOR_HOLD,'timing':False})
def abi(stack,mode,build,out):
    expected=(prior.STACK if stack=='max' else set())|({old.FEATURE} if mode=='on' else set())
    rows=json.loads((build/'compile_commands.json').read_text());core=set();scalar=set();found=set()
    driver=str(Path('/usr/bin/c++').resolve())
    for r in rows:
        a=prior.args(r);name=str(Path(r['file']).relative_to(Path.cwd()))
        target=next((x for x in a if 'CMakeFiles/' in x and x.endswith('.o')),None)
        need(target and (name,target) not in found and a[0]==driver,'unique configured compiler recipe');found.add((name,target))
        defs=[x for x in a if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        alt='CMakeFiles/triplebit_swar_decode_scalar_test.dir/' in target
        allowed=expected|({'-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'} if alt else set())
        need(len(defs)==len(allowed) and set(defs)==allowed and '-O3' in a and '-DNDEBUG' in a,'uniform flags '+name)
        need(('-std=c++20' in a or '-std=gnu++20' in a) if name!='tests/post_publish_fsync_fault.cpp' else target=='CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o' and not any(x.startswith('-std=') for x in a) and a.count('-fPIC')==1 and a.count('-Dtriplebit_post_publish_fsync_fault_EXPORTS')==1,'exact language/PIC '+name)
        if alt:scalar.add(name)
        if 'CMakeFiles/triplebit_core.dir/' in target:core.add(name)
    need(len(rows)==63 and core==set(prior.CORE) and scalar=={'src/storage/storage.cpp','tests/swar_decode.cpp'},'exact configured ABI inventory')
    need(sum(n=='tests/prb_fixture_artifact.cpp' for n,t in found)==1 and not any(n in {'tests/prb_matched.cpp','tests/prb_matched_bench.cpp','tests/prepared_resident_bgp.cpp'} for n,t in found),'only new helper')
    link=shlex.split((build/'CMakeFiles/triplebit_prb_fixture_artifact.dir/link.txt').read_text())
    defs=[x for x in link if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
    need(link[0]==driver and 'libtriplebit_core.a' in link and len(defs)==len(expected) and set(defs)==expected,'exact link')
    dump(out/f'{mode}-abi.json',{'mode':mode,'stack':stack,'core':sorted(core),'scalar':sorted(scalar),'tu_count':len(rows),'driver':driver,'macros':sorted(expected),'link':link})
def crc(b):return len(b)>=4 and zlib.crc32(b[:-4])==int.from_bytes(b[-4:],'little')
def inventory(root,model,readonly):
    fixtures=model['fixtures'];names={v[k] for v in fixtures.values() for k in ('snapshot','statistics')}
    need(len(names)==30 and {p.name for p in root.iterdir()}==names,'only exact 30 files, no WAL or extras')
    out={};raw={}
    for name in sorted(names):
        p=root/name;a=p.lstat();cap=65536 if name.endswith('.stats') else 262144
        need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==os.getuid() and 0<a.st_size<=cap,'regular owned size '+name)
        if readonly:need(stat.S_IMODE(a.st_mode)==0o400,'readonly file mode')
        fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        try:
            b=os.fstat(fd);need((a.st_dev,a.st_ino,a.st_size,a.st_mode)==(b.st_dev,b.st_ino,b.st_size,b.st_mode),'exact open identity')
            with os.fdopen(os.dup(fd),'rb') as stream:data=stream.read(cap+1)
            need(len(data)==a.st_size and (lambda c:(c.st_dev,c.st_ino,c.st_size,c.st_mode,c.st_mtime_ns,c.st_ctime_ns)==(b.st_dev,b.st_ino,b.st_size,b.st_mode,b.st_mtime_ns,b.st_ctime_ns))(os.fstat(fd)),'bounded stable read')
        finally:os.close(fd)
        raw[name]=data;out[name]={'sha256':sha(data),'bytes':len(data),'device':a.st_dev,'inode':a.st_ino,'mode':oct(stat.S_IMODE(a.st_mode)),'links':a.st_nlink}
    need(sum(x['bytes'] for x in out.values())<=4915200 and len({(x['device'],x['inode']) for x in out.values()})==30,'total cap and unique inode')
    ids={}
    for name,v in fixtures.items():
        b=raw[v['snapshot']];s=raw[v['statistics']]
        need(b[:10]==b'TRIPLEBIT\x05' and len(b)>=10+28+124 and crc(b[10:38]),'v5 identity record')
        hi,lo,ver=struct.unpack('<QQQ',b[10:34]);need((hi or lo) and ver==1,'fresh v5 identity')
        footer=b[-124:-8];need(b[-8:]==b'TBDISK04' and len(footer)==116 and crc(footer),'footer')
        base_end,rows=struct.unpack_from('<QQ',footer);need(38<base_end<=len(b)-124 and rows==v['triples'] and crc(b[:base_end]),'base payload checksum/cardinality')
        need(s.startswith(b'TBSTATS1') and crc(s),'stats checksum')
        generation=f'v5-{hi}-{lo}-{ver}'.encode();need(len(generation)<128 and s[8]==len(generation) and s[9:9+len(generation)]==generation,'exact stats generation')
        offset=9+len(generation);wal,count=struct.unpack_from('<QQ',s,offset)
        need(wal==0 and count==v['predicate_count'] and len(s)==offset+16+36*count+4,'no WAL and exact stats count/record bytes')
        ids[name]=generation.decode()
    need(len(set(ids.values()))==15,'unique snapshot identities')
    return {'files':out,'identities':ids,'total_bytes':sum(x['bytes'] for x in out.values()),'zero_wal_all':True}
def frames(log,mode,phase,model):
    lines=log.splitlines();need(lines.count('PRB_FIXTURE_CORRECTNESS '+phase+' PASS')==1,'complete native terminal')
    fixtures={};stats={};scenes={}
    for line in lines:
        a=line.split(' ')
        if a[0]=='PRB_FIXTURE':
            _,name,raw,rows,n=a;need(name not in fixtures and name in model['fixtures'],'fixture name')
            v=model['fixtures'][name];b=bytes.fromhex(raw);need(sha(b)==v['input_sha256'] and len(b)==v['input_bytes'] and int(rows)==v['triples'] and int(n)==v['predicate_count'],'independent lexical input')
            fixtures[name]=v['input_sha256']
        elif a[0]=='PRB_STATS':
            _,name,p,r,sd,sp,od,op=a;p=bytes.fromhex(p).decode()
            k=(name,p);need(k not in stats,'unique stats')
            v={'rows':int(r),'subjects':{'distinct':int(sd),'peak':int(sp)},'objects':{'distinct':int(od),'peak':int(op)}}
            need(v==model['fixtures'][name]['expected_endpoint_statistics'][p],'exact endpoint stats');stats[k]=v
        elif a[0]=='PRB_MATCH':
            _,name,route,n,raw,pre=a;need(name not in scenes,'unique scene')
            rows=matched.decode(raw);expected=matched.oracle()[name]
            need(len(rows)==int(n) and sorted(rows)==sorted(expected),'lexical oracle '+name)
            if name in matched.CONTROLS:need(pre=='UNSUPPORTED' and route=='-1','unsupported control')
            else:need((matched.decode(pre)==rows) if mode=='on' else pre=='OFF','exact prepared ordered')
            scenes[name]={'route':int(route),'rows':len(rows),'ordered_sha256':sha(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()),'bag_sha256':sha(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode())}
        else:need(line=='PRB_FIXTURE_CORRECTNESS '+phase+' PASS','unexpected native line')
    need(set(fixtures)==set(model['fixtures']) and set(stats)=={(n,p) for n,v in model['fixtures'].items() for p in v['expected_endpoint_statistics']},'complete 15 fixture and stats inventory')
    need(scenes=={v['name']:{k:v[k] for k in ('route','rows','ordered_sha256','bag_sha256')} for v in model['scenes']},'all 40 exact prior routes and ordered/bag hashes')
    return {'fixtures':fixtures,'statistics_records':len(stats),'scenes':scenes,'phase':phase,'mode':mode,'timing':False}
def run(stack,off,on,out):
    model=json.loads(MODEL.read_bytes());need((model['fixture_count'],model['file_count'],model['lexical_triples_total'])==(15,30,188),'model inventory')
    parent=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    work=Path(tempfile.mkdtemp(prefix='prb-fixture-owned-',dir=parent));root=work/'fixtures';tmp=work/'tmp';root.mkdir(mode=0o700);tmp.mkdir(mode=0o700)
    try:
        env=dict(os.environ,TMPDIR=str(tmp),TMP=str(tmp),TEMP=str(tmp),LC_ALL='C')
        caps=['prlimit','--as=268435456:1073741824','--fsize=262144:262144','--']
        limits=subprocess.check_output(caps+['/bin/cat','/proc/self/limits'],env=env)
        (out/'actual-process-limits.txt').write_bytes(limits)
        need(b'268435456' in limits and b'1073741824' in limits and b'262144' in limits,'actual limits')
        proofs=[]
        for mode,phase,exe in [('off','create',off),('off','verify',off),('on','verify',on)]:
            label=mode+'-'+phase
            log=out/(label+'.native.txt')
            # Bounded file output, not timing evidence; no retry.
            with log.open('wb') as sink:
                p=subprocess.run(['timeout','--signal=TERM','--kill-after=5s','175s',*caps,str(exe.resolve(strict=True)),phase,str(root)],stdout=sink,stderr=subprocess.STDOUT,env=env)
            dump(out/(label+'.exit.json'),{'returncode':p.returncode})
            need(p.returncode==0 and log.stat().st_size<=262144,'actual bounded native exit '+label)
            proof=frames(log.read_text(),mode,phase,model);proofs.append(proof);dump(out/(label+'.receipt.json'),proof)
            need(not any(tmp.iterdir()),'no residual scratch files')
            if phase=='create':
                initial=inventory(root,model,False)
                for f in root.iterdir():f.chmod(0o400)
                root.chmod(0o500);frozen=inventory(root,model,True)
                need({n:x['sha256'] for n,x in initial['files'].items()}=={n:x['sha256'] for n,x in frozen['files'].items()},'freeze exact bytes')
                dump(out/'fixture-inventory.json',frozen)
            else:need(inventory(root,model,True)==frozen,'same actual immutable file identities and bytes after reopen')
        # Copy only the verified 30 regular bytes for artifact transport, not a readonly mount proof.
        artifact=out/'fixtures';artifact.mkdir(mode=0o700)
        for name in frozen['files']:
            target=artifact/name;shutil.copyfile(root/name,target);target.chmod(0o400)
        copied=inventory(artifact,model,True)
        need({n:x['sha256'] for n,x in copied['files'].items()}=={n:x['sha256'] for n,x in frozen['files'].items()},'artifact copied exact')
        dump(out/'transport-inventory.json',copied)
    finally:
        if root.exists():root.chmod(0o700)
        shutil.rmtree(work)
        need(not work.exists(),'owned staging cleanup')
        dump(out/'cleanup.json',{'owned_staging_absent':True,'transport_files_are_not_mount_or_guard_proof':True})
    dump(out/'result.json',{'stack':stack,'all_three_exact_receipts':True,'prior_hold':matched.PRIOR_HOLD,'timing':False,'guard_clearance':False,'scope':'distinct synthetic fixture artifact correctness only'})
if __name__=='__main__':
    action=sys.argv[1]
    if action=='source':source(Path(sys.argv[2]))
    elif action=='abi':abi(sys.argv[2],sys.argv[3],Path(sys.argv[4]),Path(sys.argv[5]))
    elif action=='run':run(sys.argv[2],Path(sys.argv[3]),Path(sys.argv[4]),Path(sys.argv[5]))
    else:raise RuntimeError('action')
