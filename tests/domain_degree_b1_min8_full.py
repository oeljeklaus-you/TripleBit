"""Full portable min8 no-hook correctness and explicitly scoped compatible ASan/UBSan."""
import hashlib,json,os,pathlib,shlex,subprocess,sys,tempfile,xml.etree.ElementTree as ET
P=pathlib.Path
BASE='ee2700f250891a7801bc9cf6fc8d3579d6addf28'
TREE='dc4e0a7f8a6fa5cd263039bcefa57f91eeaa1c07'
BRANCH='validation/domain-degree-b1-min8-mac-default-off-capacity-20261230'
FILES={'.github/workflows/ci.yml','.github/workflows/domain-degree-b1-min8-full.yml','tests/domain_degree_b1_min8_full.py'}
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
LINUX_TESTS=set("audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay explain_sdk frozen_dictionary_generations guarded_recorded_limit guarded_write_process iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_generation_owner memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_session_generations memory_session_protocol memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http post_publish_fsync receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_append_http recorded_append_sdk recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar update_preview_limit vacuum_verify worker_deadline domain_degree_exact domain_degree_generation_exact".split())
SANITIZER_TESTS=set("frozen_dictionary_generations memory_session_generations memory_generation_owner swar_decode_default swar_decode_scalar checked_cursor_interior exact_pair_replay eager_factorized_star engine domain_degree_exact domain_degree_generation_exact".split())
SANITIZER_TARGETS=['triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_tests','triplebit_domain_degree_test','triplebit_degree_generation_test']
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
    want=MAC_TESTS if os.environ['RUNNER_OS']=='macOS' else LINUX_TESTS
    names=[t['name'] for t in json.loads(subprocess.check_output(['ctest','--test-dir','build','--show-only=json-v1']))['tests']]
    check(len(names)==len(want) and set(names)==want,'exact full named portable CTest inventory')
    return want
def verify(mode):
    all_names=inventory()
    names=SANITIZER_TESTS if mode=='sanitizer' else all_names
    cases=list(ET.parse('evidence/ctest.junit.xml').getroot().iter('testcase'))
    check(len(cases)==len(names) and {c.attrib['name'] for c in cases}==names,'exact named required tests executed')
    check(all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases),'all required tests pass and no skips')
    receipts={'domain_degree_exact':'domain-degree exact qualification passed (no latency assertion)','domain_degree_generation_exact':'exact degree old/new generation qualification (not timing)'}
    for c in cases:
        if c.attrib['name'] in receipts:
            check(receipts[c.attrib['name']] in ''.join(x.text or '' for x in c.iter('system-out')),'actual exact degree receipt '+c.attrib['name'])
    print('PASS all '+str(len(names))+' named '+('scoped compatible ASan/UBSan (NOT full sanitizer)' if mode=='sanitizer' else 'full ordinary')+' min8 tests (no timing)',flush=True)
def main():
    if len(sys.argv)==3 and sys.argv[1]=='verify' and sys.argv[2] in ('full','sanitizer'):
        verify(sys.argv[2]);return
    stack,degree,mode=sys.argv[1:]
    check(stack in ('default','max') and degree in ('off','on') and mode in ('full','sanitizer') and (mode=='full' or stack=='max' and os.environ['RUNNER_OS']=='Linux'),'exact portable default/max plus scoped maximum sanitizer modes')
    check(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==os.environ['GITHUB_SHA']+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact clean source lineage')
    check(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact validation-only delta')
    for p,b in {'src/query/execution.cpp':'06963bcf1fa465ce9b81013701eff180e22a3746','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d','src/storage/graph.hpp':'597cec6b4f2e830e7920150bee26806b444e2dd9','tests/frozen_dictionary.cpp':'1f72e860398275eb287d5f201c4d1ca1fbd67fea','tests/domain_degree.cpp':'3734ae204a2441c2349783b60ae9db386693077f'}.items():check(git('rev-parse','HEAD:'+p)==b,'exact product/fixture '+p)
    check(sha(P('CMakeLists.txt').read_bytes())=='20c26315f2a44b6fadc9309861d5e46a9eb6174f0bed181f3ea75bac0f9cb71d','exact validation-only CMake')
    check(sha(P('tests/domain_degree_generation.cpp').read_bytes())=='5f31a8023209700dcd4296c21a01d47e101a21e3765b07bd85aabae135323f34','exact old/new test')
    old=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml'])
    check(P('.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/domain-degree-b1-min8-focused-fixturefix-20261230]',('branches-ignore: [validation/domain-degree-b1-min8-focused-fixturefix-20261230, '+BRANCH+']').encode(),1),'only stock branch-ignore append')
    mac_runner=os.environ['RUNNER_OS']=='macOS'
    if mac_runner:mac_capability()
    else:check(os.environ['RUNNER_OS']=='Linux','exact supported runner')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS','CC','CXX'):os.environ.pop(k,None)
    flags=STACKS[stack]+([S,'-O1','-g','-fno-omit-frame-pointer'] if mode=='sanitizer' else [])
    args=['cmake','-S','.','-B','build','-G','Unix Makefiles','-DBUILD_TESTING=ON','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_BUILD_TYPE='+('Debug' if mode=='sanitizer' else 'Release'),'-DTRIPLEBIT_DEGREE_VALIDATION_OFF='+('ON' if degree=='off' else 'OFF'),'-DCMAKE_CXX_FLAGS='+' '.join(flags)]
    args+=['-DCMAKE_CXX_COMPILER='+('clang++' if mode=='sanitizer' else '/usr/bin/c++')]
    if mode=='sanitizer':args+=['-DCMAKE_EXE_LINKER_FLAGS=-fsanitize=address,undefined']
    check(not P('build').exists(),'fresh build')
    subprocess.run(args,check=True,timeout=120)
    compilers=list(P('build/CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
    check(len(compilers)==1,'exact one actual CMake compiler')
    info=compilers[0].read_text()
    if mac_runner:
        check('set(CMAKE_CXX_COMPILER "/usr/bin/c++")' in info and 'set(CMAKE_CXX_COMPILER_ID "AppleClang")' in info and 'set(CMAKE_CXX_COMPILER_VERSION "21.0.0.21000101")' in info,'exact prior-qualified AppleClang')
    elif mode=='sanitizer':
        check('set(CMAKE_CXX_COMPILER_ID "Clang")' in info and 'set(CMAKE_CXX_COMPILER_VERSION "21.1.8")' in info,'exact prior-qualified sanitizer compiler')
    else:
        check('set(CMAKE_CXX_COMPILER_ID "GNU")' in info and 'set(CMAKE_CXX_COMPILER_VERSION "15.2.0")' in info,'exact prior-qualified Linux compiler')
    rows=json.loads(P('build/compile_commands.json').read_text())
    check(bool(rows),'nonempty compile database')
    standalone={'tests/worker_deadline.cpp':'CMakeFiles/triplebit_worker_deadline_test.dir/tests/worker_deadline.cpp.o'}
    if not mac_runner:standalone['tests/post_publish_fsync_fault.cpp']='CMakeFiles/triplebit_post_publish_fsync_fault.dir/tests/post_publish_fsync_fault.cpp.o'
    seen_standalone=set()
    for e in rows:
        argv=e.get('arguments') or shlex.split(e['command'])
        check(argv.count('-o')==1,'exact configured TU output')
        output=argv[argv.index('-o')+1]
        isolated=[n for n in standalone if e['file'].endswith('/'+n)]
        check(len(isolated)<=1,'exact standalone classification')
        if isolated:
            n=isolated[0]
            check(output==standalone[n] and n not in seen_standalone,'exact standalone target and uniqueness')
            seen_standalone.add(n)
        for f in (F,P1,B1,D,H):
            name=f[2:].split('=')[0]
            variants=[a for a in argv if a=='-D'+name or a.startswith('-D'+name+'=') or a=='-U'+name]
            want=f in flags or (f==D and degree=='on' and not isolated)
            check(variants==([f] if want else []),('all TUs exact stack/degree/no-hook policy',e['file'],output,f))
        check(argv.count(S)==int(mode=='sanitizer'),'exact sanitizer policy all TUs')
        check(not any('WORK_COUNTERS' in a or 'DOMAIN_CHUNK' in a or 'MERGE_SKIP' in a or 'PCM_DIAGNOSTIC' in a or 'PREDICATE_COVER' in a or 'MEMORY_HPRF' in a or 'MEMORY_C1_BLOCK' in a or 'MEMORY_SHARED_BUCKETS' in a for a in argv),'no unrelated query features')
    check(seen_standalone==set(standalone),'exact complete platform standalone inventory')
    inventory()
    targets=['--target',*SANITIZER_TARGETS] if mode=='sanitizer' else []
    subprocess.run(['cmake','--build','build','--parallel','2',*targets],check=True,timeout=2400)
    P('evidence').mkdir()
if __name__=='__main__':main()
