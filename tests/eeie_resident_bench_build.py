"""Static artifact verification. Never execute candidate helper."""
import hashlib,json,os,re,shlex,shutil,subprocess,sys
from pathlib import Path
import eeie_focused_verify as f
import eeie_resident_bench_receipts as r
BASE='731e735348e0456054c420af715a97787540861a'
TREE='fe53012b261e22b7cf120dc58f201fe3980d741f'
QUALIFIED='f8db4a8b5ca287b6b0b38ec31d90f88a123ff47e'
QUALIFIED_TREE='f8a126ffcc648cf3af938a5943a230708fb03a06'
TARGET='triplebit_eeie_resident_bench'
HELPER='tests/eeie_resident_bench.cpp'
FEATURE='-D'+f.FEATURE+'=1'
OBJ='CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o'
PINS={"include/triplebit.hpp":"e4b41cc442c6c1fcf1a9fe2d36f087c22d4bf212","src/query/eeie_test.hpp":"3f241cb4215adbd166bfa2f1be758c52cb8c0094","src/query/execution.cpp":"854fa1b06503238a5dfdbc545dd109fd6ca97ccb","src/storage/graph.hpp":"39da06bdff6c13ba880b81d18180640d67d9c736","src/storage/storage.cpp":"6d414290cb474d84ce6c06ff569458dc419b3788","src/storage/scan.cpp":"57f1d8f80a81c98c6dbd8db47a265d57da942c16","tests/eeie_focused_verify.py":"6b5350518243feb9ccc5d21b12638eea4fb7e59b","tests/eeie_resident_focused_verify.py":"25fb845ee6209e69fabde3e2636700ce751f7061","tests/endpoint_incidence.cpp":"9d58473d672eab4677f9be4dc157b842c5c72aa9","tests/endpoint_incidence_resident.cpp":"1b3001403297a069a6f89f3563ffb2b69b634798"}
PATHS=[".github/workflows/ci.yml",".github/workflows/eeie-resident-matched-compile.yml","CMakeLists.txt","tests/eeie_resident_bench.cpp","tests/eeie_resident_bench_plan.json","tests/eeie_resident_bench_receipts.py","tests/eeie_resident_bench_build.py"]
CMAKE="    # Isolated matched compiler artifact; never enabled or run by ordinary CTest.\n    option(TRIPLEBIT_BUILD_EEIE_RESIDENT_BENCH \"Build the genuine resident matched read helper\" OFF)\n    if(TRIPLEBIT_BUILD_EEIE_RESIDENT_BENCH)\n        add_executable(triplebit_eeie_resident_bench tests/eeie_resident_bench.cpp)\n        target_link_libraries(triplebit_eeie_resident_bench PRIVATE triplebit_core)\n    endif()\n\n"
f.OBJECTS=[o for o in f.OBJECTS if 'CMakeFiles/triplebit_endpoint_incidence_test.dir/' not in o]+[OBJ]
SELECTED=f.CORE+[OBJ]
assert len(f.OBJECTS)==63 and len(SELECTED)==22
TOOLS={'/usr/bin/x86_64-linux-gnu-ar':'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac','/usr/bin/x86_64-linux-gnu-g++-13':'1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769','/usr/bin/x86_64-linux-gnu-ranlib':'0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8'}
def run(*x,cwd=None):return subprocess.check_output(x,cwd=cwd)
def sha(b):return hashlib.sha256(b).hexdigest()
def fs(p):return sha(Path(p).read_bytes())
def git(*x):return run('git',*x).decode().strip()
def dump(x):return json.dumps(x,sort_keys=True,separators=(',',':'))
def blob(b):return hashlib.sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
def source():
    head=git('rev-parse','HEAD');assert head==os.environ['GITHUB_SHA'] and os.environ['GITHUB_RUN_ATTEMPT']=='1'
    assert git('show','-s','--format=%P','HEAD')==BASE and git('rev-parse','HEAD^^{tree}')==TREE
    assert git('show','-s','--format=%P','HEAD^')==QUALIFIED and git('rev-parse','HEAD~2^{tree}')==QUALIFIED_TREE
    assert not git('status','--porcelain') and set(git('diff','--name-only','--no-renames','HEAD~2','HEAD').splitlines())==set(PATHS)
    assert set(git('diff','--name-only','--no-renames','HEAD^','HEAD').splitlines())=={'.github/workflows/ci.yml','.github/workflows/eeie-resident-matched-compile.yml','tests/eeie_resident_bench_build.py'}
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    for name,pin in PINS.items():
        raw=Path(name).read_bytes();assert blob(raw)==pin and raw==run('git','show','HEAD^:'+name)
    old=run('git','show','HEAD~2:CMakeLists.txt');new=Path('CMakeLists.txt').read_bytes()
    assert new.count(CMAKE.encode())==1 and new.replace(CMAKE.encode(),b'',1)==old
    old=run('git','show','HEAD~2:.github/workflows/ci.yml');suffix=b'validation/eeie-genuine-resident-focused-20261231]'
    mid=old.replace(suffix,suffix[:-1]+b', validation/eeie-resident-matched-compile-20261231]',1)
    assert old.count(suffix)==1 and mid==run('git','show','HEAD^:.github/workflows/ci.yml')
    suffix2=b'validation/eeie-resident-matched-compile-20261231]'
    assert mid.count(suffix2)==1 and mid.replace(suffix2,suffix2[:-1]+b', validation/eeie-resident-matched-locale-fix-20261231]',1)==Path('.github/workflows/ci.yml').read_bytes()
    helper=Path(HELPER).read_bytes();gate=helper[helper.index(b'bool prework_barrier() noexcept'):helper.index(b'void need(')]
    assert sha(gate)=='2c3a90877697936e3a2b8c3fb31a25b61c3a8982d578b8e89dbf7b33d86b1bd2' and b'int main(int argc,char** argv){\n    if(!prework_barrier())return 125;' in helper
    plan,raw=r.load_plan('tests/eeie_resident_bench_plan.json');assert sha(raw)=='bdbc7d13b220096a30a1cfcba6dd9aedf03dabec1aacca4f6ed65cd59f484db8'
    return {'head':head,'parent':BASE,'parent_tree':TREE,'qualified_parent':QUALIFIED,'qualified_tree':QUALIFIED_TREE,'prior_compile_failure_run':52865192072,'tree':git('rev-parse','HEAD^{tree}'),'changed_paths':{k:fs(k) for k in sorted(PATHS)},'product_pins':PINS,'plan_sha256':sha(raw),'runtime_executed':False}
def normalize_known_ascii_diagnostics(lines,build):
    root=str(f.Path(build).parent)
    # Only the exact known GCC diagnostic sentence, precise qualified source
    # location and ASCII quote pair differ under LC_ALL=C. Preserve full raw
    # log in artifact; no generic warning filtering or command normalization.
    locations={'src/sparql/sparql_update.cpp':'58:54','src/common/external_sort.hpp':'127:67','src/storage/scratch_index_file.hpp':'61:54','src/storage/snapshot.cpp':'237:63'}
    ascii_message="warning: ignoring attributes on template argument 'int (*)(FILE*)' [-Wignored-attributes]"
    curly_message="warning: ignoring attributes on template argument ‘int (*)(FILE*)’ [-Wignored-attributes]"
    exact={root+'/'+p+':'+loc+': '+ascii_message:root+'/'+p+':'+loc+': '+curly_message for p,loc in locations.items()}
    normalized=[exact.get(x,x) for x in lines]
    return normalized,sum(a!=b for a,b in zip(lines,normalized))
def capture(mode,out,log):
    s=source();build=Path('build').resolve(strict=True);compiler='/usr/bin/x86_64-linux-gnu-g++-13';ar='/usr/bin/x86_64-linux-gnu-ar';ran='/usr/bin/x86_64-linux-gnu-ranlib'
    assert {p:fs(p) for p in TOOLS}==TOOLS
    commands=json.loads((build/'compile_commands.json').read_text());recipe=f.configured(commands,mode,compiler)
    assert all('-O3' in a and not any(t.startswith('@') or 'WORK_COUNTERS' in t for t in a) for a in recipe.values())
    lines,n=normalize_known_ascii_diagnostics(log.read_text().splitlines(),str(build))
    actual,grammar=f.parse_build_log(lines,compiler,str(build),[TARGET],SELECTED)
    assert len(actual['driver'])==23 and len(actual['ar'])==len(actual['ranlib'])==1
    used=[]
    for obj in SELECTED:
        a=recipe[obj];xs=[z for z in actual['driver'] if z.count('-o')==1 and '-c' in z and z[z.index('-o')+1]==obj];assert len(xs)==1
        z=xs[0];i=z.index('-MD')
        assert z.count('-c')==1 and z.count('-MD')==z.count('-MT')==z.count('-MF')==1 and z[i:i+5]==['-MD','-MT',obj,'-MF',obj+'.d'] and z[:i]+z[i+5:]==a
        used.append(z)
    lp=build/'CMakeFiles'/(TARGET+'.dir')/'link.txt';link=shlex.split(lp.read_text());assert len(lp.read_text().splitlines())==1 and link==f.expected_link(TARGET,mode,compiler) and actual['driver'].count(link)==1
    used.append(link);assert sorted(used)==sorted(actual['driver'])
    ap=build/'CMakeFiles/triplebit_core.dir/link.txt';arargs,ranargs=map(shlex.split,ap.read_text().splitlines())
    assert arargs==[ar,'qc','libtriplebit_core.a']+f.CORE and ranargs==[ran,'libtriplebit_core.a'] and actual['ar']==[arargs] and actual['ranlib']==[ranargs]
    archive=build/'libtriplebit_core.a';binary=build/TARGET;helper=build/OBJ
    objs={p for p in build.rglob('*.o') if 'CompilerIdCXX' not in p.as_posix()}
    assert objs=={build/o for o in SELECTED}
    members=run(ar,'t',str(archive)).decode().splitlines();assert members==[Path(o).name for o in f.CORE] and len(set(members))==21
    hashes={}
    for o,m in zip(f.CORE,members):
        raw=(build/o).read_bytes();assert raw==run(ar,'p',str(archive),m);hashes[o]={'sha256':sha(raw),'bytes':len(raw)}
    header=run('readelf','-h',str(binary)).decode();static={k.strip():v.strip() for k,v in re.findall(r'^ +([^:\n]+):\s+([^\n]+)$',header,re.M) if k.strip() in ('Class','Data','Type','Machine')}
    assert len(static)==4 and static['Class']=='ELF64'
    libs=re.findall(r'Shared library: \[([^\]]+)\]',run('readelf','-d',str(binary)).decode());assert all(re.fullmatch(r'[A-Za-z0-9_.+-]+',x) for x in libs)
    # Same absolute source and build path on each side. No feature macro ever in helper product code.
    normalize=lambda a:[x for x in a if x!=FEATURE]
    proof={'source':s,'mode':mode,'compiler_tools_sha256':TOOLS,'compiler_version':run(compiler,'--version').decode().splitlines()[0],'configured':63,'actual_compiles':22,'actual_links':1,'archive_members':21,'complete_line_categories':grammar,'exact_ascii_warning_normalizations':n,'raw_build_log_sha256':fs(log),'normalized_commands':{o:normalize(a) for o,a in recipe.items()},'normalized_link':normalize(link),'archive_sha256':fs(archive),'archive_bytes':archive.stat().st_size,'core_objects':hashes,'helper_sha256':fs(helper),'helper_bytes':helper.stat().st_size,'binary_sha256':fs(binary),'binary_bytes':binary.stat().st_size,'static_elf':static,'needed_libraries':libs,'runtime_executed':False}
    assert 0<archive.stat().st_size<=12*1024**2 and 0<binary.stat().st_size<=4*1024**2 and 0<helper.stat().st_size<=2*1024**2
    d=out/mode;d.mkdir()
    for src,name in ((archive,'libtriplebit_core.a'),(binary,TARGET),(helper,'helper.o'),(build/'compile_commands.json','compile_commands.json'),(ap,'core-link.txt'),(lp,'helper-link.txt'),(log,'build.txt')):shutil.copyfile(src,d/name)
    os.chmod(d/TARGET,0o755)
    (d/'manifest.json').write_text(dump(proof)+'\n')
    (d/'SHA256SUMS').write_text(''.join(fs(p)+'  '+p.name+'\n' for p in sorted(d.iterdir()) if p.is_file()))
    if mode=='on':
        off=json.loads((out/'off/manifest.json').read_text())
        for k in ('source','compiler_tools_sha256','compiler_version','configured','normalized_commands','normalized_link','static_elf','needed_libraries','helper_sha256','helper_bytes'):assert off[k]==proof[k],k
        changed=[k for k,v in hashes.items() if off['core_objects'][k]!=v]
        assert changed==['CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o'] and off['binary_sha256']!=proof['binary_sha256']
        (out/'pair.json').write_text(dump({'source':s,'changed_core_objects':changed,'identical_helper_object':True,'runtime_executed':False,'off_manifest_sha256':fs(out/'off/manifest.json'),'on_manifest_sha256':fs(d/'manifest.json'),'old_off_archive_identity_claim':False})+'\n')
        assert sum(p.stat().st_size for p in out.rglob('*') if p.is_file())<=28*1024**2
if __name__=='__main__':
    mode=sys.argv[1];assert mode in ('off','on')
    capture(mode,Path(sys.argv[2]),Path(sys.argv[3]))
