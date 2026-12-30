"""Full no-hook current-base correctness builds, never timing."""
import hashlib,json,os,pathlib,shlex,subprocess,sys,tempfile,xml.etree.ElementTree as ET
P=pathlib.Path
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
BRANCH='validation/mjs-nohook-full-20261230'
FILES={'.github/workflows/ci.yml','.github/workflows/mjs-nohook-full.yml','CMakeLists.txt','src/query/execution.cpp','src/storage/graph.hpp','src/storage/scan.cpp','tests/merge_skip.cpp','tests/mjs_nohook_validation.py'}
F='-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1'
P1='-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'
B1='-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'
M='-DTRIPLEBIT_EXPERIMENTAL_MEMORY_MERGE_SKIP=1'
S='-fsanitize=address,undefined'
def need(x,msg):
    if not x:raise RuntimeError(msg)
def git(*a):return subprocess.check_output(['git',*a]).decode().strip()
def sha(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()

LINUX_TESTS=set("audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay explain_sdk frozen_dictionary_generations guarded_recorded_limit guarded_write_process iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_generation_owner memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_session_generations memory_session_protocol memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http post_publish_fsync receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_append_http recorded_append_sdk recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar update_preview_limit vacuum_verify worker_deadline merge_skip_exact".split())
MAC_TESTS=set("audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay frozen_dictionary_generations iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar vacuum_verify worker_deadline merge_skip_exact".split())
SANITIZER_TESTS=set("frozen_dictionary_generations memory_session_generations memory_generation_owner swar_decode_default swar_decode_scalar checked_cursor_interior exact_pair_replay eager_factorized_star engine merge_skip_exact".split())
SANITIZER_TARGETS=['triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_tests','triplebit_merge_skip_test']
def mac_capability():
    if os.environ['RUNNER_OS']!='macOS':return
    def command(*a):return subprocess.check_output(a).decode().strip()
    need(os.environ['RUNNER_ARCH']=='ARM64' and command('/usr/bin/uname','-m')=='arm64','prior qualified Mac ARM64')
    need(command('/usr/bin/sw_vers','-productVersion')=='26.7.3' and command('/usr/bin/sw_vers','-buildVersion')=='25G342','prior qualified Mac OS')
    need(command('/usr/bin/xcode-select','-p')=='/Applications/Xcode_26.6.app/Contents/Developer','prior qualified Xcode')
    with tempfile.TemporaryDirectory(prefix='mjs-mac-capability-') as d:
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
    expected=MAC_TESTS if os.environ['RUNNER_OS']=='macOS' else LINUX_TESTS
    need(len(names)==len(expected) and set(names)==expected,'exact 75 Linux / 65 Mac CTest inventory')
    return expected
def verify_result(mode):
    want=SANITIZER_TESTS if mode=='sanitizer' else inventory()
    cases=list(ET.parse('evidence/ctest.junit.xml').getroot().iter('testcase'))
    need(len(cases)==len(want) and {c.attrib['name'] for c in cases}==want,'all exact declared tests executed')
    need(all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases),'all tests exact passed; no skips')
    out=''.join(x.text or '' for c in cases if c.attrib['name']=='merge_skip_exact' for x in c.iter('system-out'))
    need('MJS exact no-hook qualification (no timing)' in out,'actual no-hook MJS fixture receipt')
    print('PASS exact named tests',len(cases),flush=True)

def main():
    if len(sys.argv)==3 and sys.argv[1]=='verify':
        verify_result(sys.argv[2]);return
    feature,stack,mode=sys.argv[1:]
    need(feature in ('off','on') and stack in ('default','max') and mode in ('release','sanitizer') and (mode=='release' or stack=='max'),'exact job matrix')
    need(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==os.environ['GITHUB_SHA']+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact source lineage')
    need(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and not git('status','--porcelain'),'exact validation-only delta')
    for p,h in {'src/query/execution.cpp':'5d8454ac068d73459aae4552bb7da8afb5cc95e3e5954e16012460e6917b1e72','src/storage/graph.hpp':'e9dc121c684c30fcf9ff79a992a4184a2f3470b66f8c2efdd99efec0607a2a60','src/storage/scan.cpp':'ca5e67a2f33972fa79828272f453fb240be1251dbdf649b6b1ebb6ab8741047a','tests/merge_skip.cpp':'a2113d6c08971880b09f5dd94c3bab4b06319072d340f3c639b5053b2676b95e','CMakeLists.txt':'5e06d563993228c73327c0c683e6ad83ac0e8f7a98c0f3acad02e360d0461005'}.items():
        need(sha(p)==h,'exact no-hook source/fixture '+p)
    need(not P('src/storage/merge_skip_test.hpp').exists(),'no diagnostic hook header')
    mac_capability()
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS','CC','CXX'):os.environ.pop(k,None)
    flags=([F,P1,B1] if stack=='max' else [])+([M] if feature=='on' else [])+([S,'-O1','-g','-fno-omit-frame-pointer'] if mode=='sanitizer' else [])
    args=['cmake','-S','.','-B','build','-G','Unix Makefiles','-DBUILD_TESTING=ON','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_BUILD_TYPE='+('Debug' if mode=='sanitizer' else 'Release'),'-DCMAKE_CXX_FLAGS='+' '.join(flags)]
    if mode=='sanitizer':args+=['-DCMAKE_CXX_COMPILER=clang++','-DCMAKE_EXE_LINKER_FLAGS=-fsanitize=address,undefined']
    elif os.environ['RUNNER_OS']=='macOS':args+=['-DCMAKE_CXX_COMPILER=/usr/bin/c++']
    need(not P('build').exists(),'fresh build')
    subprocess.run(args,check=True,timeout=120)
    if os.environ['RUNNER_OS']=='macOS':
        files=list(P('build/CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
        need(len(files)==1,'exact one Mac compiler proof')
        info=files[0].read_text()
        need('set(CMAKE_CXX_COMPILER "/usr/bin/c++")' in info and 'set(CMAKE_CXX_COMPILER_ID "AppleClang")' in info and 'set(CMAKE_CXX_COMPILER_VERSION "21.0.0.21000101")' in info,'exact actual qualified AppleClang')
    rows=json.loads(P('build/compile_commands.json').read_text())
    need(bool(rows),'nonempty compile database')
    for e in rows:
        argv=e.get('arguments') or shlex.split(e['command'])
        for f in (F,P1,B1,M):
            name=f[2:].split('=')[0]
            variants=[a for a in argv if a=='-D'+name or a.startswith('-D'+name+'=') or a=='-U'+name]
            need(variants==([f] if f in flags else []),'all TUs exact uniform macro '+name)
        need(argv.count(S)==int(S in flags),'all TUs exact sanitizer mode')
        need(not any('WORK_COUNTERS' in a or 'DOMAIN_DEGREE' in a or 'DOMAIN_CHUNK' in a or 'MEMORY_HPRF' in a or 'MEMORY_C1_BLOCK' in a or 'MEMORY_SHARED_BUCKETS' in a for a in argv),'all TUs no diagnostics or other new algorithms')

    expected={'src/query/execution.cpp':{'triplebit_core'},'src/storage/scan.cpp':{'triplebit_core'},'src/storage/storage.cpp':{'triplebit_core','triplebit_swar_decode_scalar_test'},'src/storage/snapshot.cpp':{'triplebit_core'},'tests/merge_skip.cpp':{'triplebit_merge_skip_test'}}
    for suffix,targets in expected.items():
        hits=[x for x in rows if x['file'].endswith('/'+suffix)]
        need(len(hits)==len(targets),'exact TU multiplicity '+suffix);seen=set()
        for e in hits:
            argv=e.get('arguments') or shlex.split(e['command'])
            need(argv.count('-o')==1,'exact compile output')
            output=argv[argv.index('-o')+1];matches=[t for t in targets if output=='CMakeFiles/'+t+'.dir/'+suffix+'.o']
            need(len(matches)==1 and matches[0] not in seen,'exact compile target');target=matches[0];seen.add(target)
            for f in (F,P1,B1,M,S):need(argv.count(f)==int(f in flags),'uniform flags')
            need(not any('WORK_COUNTERS' in x or 'DOMAIN_DEGREE' in x or 'DOMAIN_CHUNK' in x for x in argv),'no diagnostic or other new query algorithms')
            need(('-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1' in argv)==(target=='triplebit_swar_decode_scalar_test'),'exact scalar alternate')
        need(seen==targets,'complete exact compile target inventory')
    inventory()
    targets=['--target',*SANITIZER_TARGETS] if mode=='sanitizer' else []
    subprocess.run(['cmake','--build','build','--parallel','2',*targets],check=True,timeout=2700)
    P('evidence').mkdir()

if __name__=='__main__':main()
