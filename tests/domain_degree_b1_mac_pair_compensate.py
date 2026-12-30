"""Exact pair of missing Mac maximum-stack jobs; unchanged corrected source."""
import hashlib,json,os,pathlib,shlex,subprocess,sys,tempfile,xml.etree.ElementTree as ET
P=pathlib.Path
BASE='a1fd864f6b4b26f3551144854a48fc677251acc4'
TREE='4252d1df88204d7ca7947b2baf713e23e2042c2d'
BRANCH='validation/domain-degree-b1-mac-pair-compensate-20261230'
FILES={'.github/workflows/ci.yml','.github/workflows/domain-degree-b1-mac-pair-compensate.yml','tests/domain_degree_b1_mac_pair_compensate.py'}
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
MAC_TESTS=set("audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay frozen_dictionary_generations iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar vacuum_verify worker_deadline domain_degree_exact domain_degree_generation_exact".split())
def mac_capability():
    check(os.environ['RUNNER_OS']=='macOS','exact Mac runner')
    def command(*a):return subprocess.check_output(a).decode().strip()
    check(os.environ['RUNNER_ARCH']=='ARM64' and command('/usr/bin/uname','-m')=='arm64','prior qualified Mac ARM64')
    check(command('/usr/bin/sw_vers','-productVersion')=='26.7.3' and command('/usr/bin/sw_vers','-buildVersion')=='25G342','prior qualified Mac OS')
    check(command('/usr/bin/xcode-select','-p')=='/Applications/Xcode_26.6.app/Contents/Developer','prior qualified Xcode')
    with tempfile.TemporaryDirectory(prefix='degree-mac-capability-') as d:
        path=P(d)/'capability.cpp'
        path.write_text("""#include <stop_token>
#include <thread>
#include <type_traits>
#include <utility>
#if !defined(__apple_build_version__) || __apple_build_version__ != 21000101
#error "expected prior-qualified AppleClang build"
#endif
static_assert(__clang_major__==21 && __clang_minor__==0 && __clang_patchlevel__==0);
static_assert(std::is_same_v<decltype(std::declval<std::stop_source>().get_token()),std::stop_token>);
void capability() {
    std::stop_source source;
    std::stop_callback notify(source.get_token(), []{});
    std::jthread worker([](std::stop_token token){(void)token.stop_requested();});
    (void)source.request_stop();
}
""")
        subprocess.run(['/usr/bin/c++','-std=c++20','-fsyntax-only',str(path)],check=True,timeout=60)
    print('PASS prior-qualified macOS 26.7.3 arm64 AppleClang 21.0.0.21000101 C++20 capability',flush=True)
def inventory():
    names=[t['name'] for t in json.loads(subprocess.check_output(['ctest','--test-dir','build','--show-only=json-v1']))['tests']]
    check(len(names)==66 and set(names)==MAC_TESTS,'exact full 66 Mac CTest inventory')
def verify():
    inventory()
    cases=list(ET.parse('evidence/ctest.junit.xml').getroot().iter('testcase'))
    check(len(cases)==66 and {c.attrib['name'] for c in cases}==MAC_TESTS,'exact all 66 Mac tests executed')
    check(all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases),'all Mac tests pass and no skips')
    receipts={'domain_degree_exact':'domain-degree exact qualification passed (no latency assertion)','domain_degree_generation_exact':'exact degree old/new generation qualification (not timing)'}
    for c in cases:
        if c.attrib['name'] in receipts:
            check(receipts[c.attrib['name']] in ''.join(x.text or '' for x in c.iter('system-out')),'actual exact degree receipt '+c.attrib['name'])
    print('PASS all 66 named Mac maximum-stack degree tests (no timing)',flush=True)
def main():
    if sys.argv[1:]==['verify']:
        verify();return
    stack,degree,mode=sys.argv[1:]
    check(stack=='max' and degree in ('off','on') and mode=='full','exact two missing Mac maximum OFF/ON jobs only')
    check(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==os.environ['GITHUB_SHA']+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact clean source lineage')
    check(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact validation-only delta')
    for p,b in {'src/query/execution.cpp':'8ff8457afb8a5f52da18783651df23c880281528','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d','src/storage/graph.hpp':'597cec6b4f2e830e7920150bee26806b444e2dd9','tests/frozen_dictionary.cpp':'1f72e860398275eb287d5f201c4d1ca1fbd67fea','tests/domain_degree.cpp':'29dff10e4cd0a64cd6fb0cf35f85cdb3db1486b4'}.items():check(git('rev-parse','HEAD:'+p)==b,'exact product/fixture '+p)
    check(sha(P('CMakeLists.txt').read_bytes())=='20c26315f2a44b6fadc9309861d5e46a9eb6174f0bed181f3ea75bac0f9cb71d','exact validation-only CMake')
    check(sha(P('tests/domain_degree_generation.cpp').read_bytes())=='dece13b2520c500a2a75613abd642373da3c06e43506c8e4aa570fb8f6c4d095','exact old/new test')
    old=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml'])
    check(P('.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/domain-degree-b1-diagnostics-fixture-fix-20261230]',('branches-ignore: [validation/domain-degree-b1-diagnostics-fixture-fix-20261230, '+BRANCH+']').encode(),1),'only stock branch-ignore append')
    mac_capability()
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS','CC','CXX'):os.environ.pop(k,None)
    flags=STACKS[stack]+([H] if mode=='focused' else [])+([S,'-O1','-g','-fno-omit-frame-pointer'] if mode=='sanitizer' else [])
    args=['cmake','-S','.','-B','build','-DBUILD_TESTING=ON','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_BUILD_TYPE='+('Debug' if mode=='sanitizer' else 'Release'),'-DTRIPLEBIT_DEGREE_VALIDATION_OFF='+('ON' if degree=='off' else 'OFF'),'-DCMAKE_CXX_FLAGS='+' '.join(flags)]
    args+=['-G','Unix Makefiles','-DCMAKE_CXX_COMPILER=/usr/bin/c++']
    check(not P('build').exists(),'fresh build')
    subprocess.run(args,check=True,timeout=120)
    compilers=list(P('build/CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
    check(len(compilers)==1,'exact one actual CMake compiler')
    info=compilers[0].read_text()
    check('set(CMAKE_CXX_COMPILER "/usr/bin/c++")' in info and 'set(CMAKE_CXX_COMPILER_ID "AppleClang")' in info and 'set(CMAKE_CXX_COMPILER_VERSION "21.0.0.21000101")' in info,'exact prior-qualified AppleClang')
    rows=json.loads(P('build/compile_commands.json').read_text())
    check(bool(rows),'nonempty compile database')
    for e in rows:
        argv=e.get('arguments') or shlex.split(e['command'])
        check(argv.count('-o')==1,'exact configured TU output')
        output=argv[argv.index('-o')+1]
        # Only these known source targets do not link triplebit_core in
        # unchanged CMake and therefore do not inherit its PUBLIC D flag.
        no_core=output.startswith('CMakeFiles/triplebit_worker_deadline_test.dir/') or output.startswith('CMakeFiles/triplebit_post_publish_fsync_fault.dir/')
        if no_core:
            check(e['file'].endswith('/tests/worker_deadline.cpp') or e['file'].endswith('/tests/post_publish_fsync_fault.cpp'),'known non-core TU')
        for f in (F,P1,B1,D,H):
            name=f[2:].split('=')[0]
            variants=[a for a in argv if a=='-D'+name or a.startswith('-D'+name+'=') or a=='-U'+name]
            want=f in (F,P1,B1) or (f==D and degree=='on' and not no_core)
            check(variants==([f] if want else []),'all TUs exact max/degree/core-link/no diagnostic policy')
        check(not any('WORK_COUNTERS' in a or 'DOMAIN_CHUNK' in a or 'MERGE_SKIP' in a or 'PCM_DIAGNOSTIC' in a or 'PREDICATE_COVER' in a or 'MEMORY_HPRF' in a or 'MEMORY_C1_BLOCK' in a or 'MEMORY_SHARED_BUCKETS' in a for a in argv),'no unrelated query features')
        check(S not in argv,'no sanitizer in ordinary Mac build')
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
    inventory()
    subprocess.run(['cmake','--build','build','--parallel','2'],check=True,timeout=2400)
    P('evidence').mkdir()
if __name__=='__main__':main()
