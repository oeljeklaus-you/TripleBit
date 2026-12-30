"""Exact current standalone product source and uniform stack correctness build."""
import hashlib,json,os,pathlib,shlex,subprocess,sys
P=pathlib.Path
BASE='7ec6ae11c8765420984849545fcb583e48eaf2eb'
TREE='e5db37c5fc22500265b313e8e14e9ae5934a705d'
BRANCH='validation/domain-degree-b1-min8-focused-20261230'
FILES={'.github/workflows/ci.yml','.github/workflows/domain-degree-b1-diagnostics.yml','CMakeLists.txt','tests/domain_degree_generation.cpp','tests/domain_degree_b1_validation.py','tests/domain_degree.cpp','src/query/execution.cpp'}
F='-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'
P1='-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'
B1='-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'
D='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_DOMAIN_DEGREE=1'
H='-DTRIPLEBIT_DOMAIN_DEGREE_WORK_COUNTERS=1'
S='-fsanitize=address,undefined'
STACKS={'default':[],'frozen':[F],'p1':[F,P1],'b1':[F,B1],'max':[F,P1,B1]}
def check(x,msg):
    if not x:raise RuntimeError(msg)
def git(*a):return subprocess.check_output(['git',*a]).decode().strip()
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    stack,degree,mode=sys.argv[1:]
    check(stack in STACKS and degree in ('off','on') and mode=='focused','exact job matrix')
    check(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==os.environ['GITHUB_SHA']+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact clean source lineage')
    check(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact three source/fixture paths plus validation-only delta')
    for p,b in {'src/query/execution.cpp':'06963bcf1fa465ce9b81013701eff180e22a3746','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d','src/storage/graph.hpp':'597cec6b4f2e830e7920150bee26806b444e2dd9','tests/frozen_dictionary.cpp':'1f72e860398275eb287d5f201c4d1ca1fbd67fea','tests/domain_degree.cpp':'e5f9ff9207bb5198c1772d069c9a060b75e5d03c'}.items():check(git('rev-parse','HEAD:'+p)==b,'exact product/fixture '+p)
    check(sha(P('CMakeLists.txt').read_bytes())=='20c26315f2a44b6fadc9309861d5e46a9eb6174f0bed181f3ea75bac0f9cb71d','exact validation-only CMake')
    check(sha(P('tests/domain_degree_generation.cpp').read_bytes())=='5f31a8023209700dcd4296c21a01d47e101a21e3765b07bd85aabae135323f34','exact old/new test')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    flags=STACKS[stack]+([H] if mode=='focused' else [])+([S,'-O1','-g','-fno-omit-frame-pointer'] if mode=='sanitizer' else [])
    args=['cmake','-S','.','-B','build','-DBUILD_TESTING=ON','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_BUILD_TYPE='+('Debug' if mode=='sanitizer' else 'Release'),'-DTRIPLEBIT_DEGREE_VALIDATION_OFF='+('ON' if degree=='off' else 'OFF'),'-DCMAKE_CXX_FLAGS='+' '.join(flags)]
    if mode=='sanitizer':args+=['-DCMAKE_CXX_COMPILER=clang++']
    check(not P('build').exists(),'fresh build')
    subprocess.run(args,check=True,timeout=120)
    rows=json.loads(P('build/compile_commands.json').read_text())
    for e in rows:
        argv=e.get('arguments') or shlex.split(e['command'])
        for f in (F,P1,B1,D,H,S):
            want=f in flags or (f==D and degree=='on')
            check(argv.count(f)==int(want),'all configured TU exact uniform policy')
        check(not any('DOMAIN_CHUNK' in x or 'PREDICATE_COVER' in x or 'MERGE_SKIP' in x for x in argv),'no unrelated query flags')
    expected={
      'src/query/execution.cpp':{'triplebit_core'},
      'src/storage/graph.hpp':set(), # header not a TU
      'src/storage/scan.cpp':{'triplebit_core'},
      'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},
      'src/storage/snapshot.cpp':{'triplebit_core'},
      'tests/domain_degree.cpp':{'triplebit_domain_degree_test'},
      'tests/domain_degree_generation.cpp':{'triplebit_degree_generation_test'},
      'tests/frozen_dictionary.cpp':{'triplebit_frozen_dictionary_test'}}
    for suffix,targets in expected.items():
        hits=[x for x in rows if x['file'].endswith('/'+suffix)]
        check(len(hits)==len(targets),'exact TU multiplicity '+suffix)
        seen=set()
        for e in hits:
            argv=e.get('arguments') or shlex.split(e['command'])
            check(argv.count('-o')==1,'exact compile output')
            out=argv[argv.index('-o')+1]
            matches=[t for t in targets if out=='CMakeFiles/'+t+'.dir/'+suffix+'.o']
            check(len(matches)==1 and matches[0] not in seen,'exact compile target')
            target=matches[0];seen.add(target)
            for f in (F,P1,B1,D,H,S):
                want=f in flags or (f==D and degree=='on')
                check(argv.count(f)==int(want),'exact uniform stack/degree/hook/sanitizer flags')
            check(('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1' in argv)==(target=='triplebit_swar_decode_scalar_test'),'exact alternate scalar target')
        check(seen==targets,'exact expected targets')
    targets=['--target','triplebit_domain_degree_test','triplebit_degree_generation_test'] if mode=='focused' else []
    subprocess.run(['cmake','--build','build','--parallel','2',*targets],check=True,timeout=2400)
if __name__=='__main__':main()
