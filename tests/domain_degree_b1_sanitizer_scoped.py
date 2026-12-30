"""Explicitly scoped no-hook maximum degree ASan/UBSan; full sanitizer not claimed."""
import hashlib,json,os,pathlib,shlex,subprocess,sys,xml.etree.ElementTree as ET
P=pathlib.Path
BASE='a1fd864f6b4b26f3551144854a48fc677251acc4'
TREE='4252d1df88204d7ca7947b2baf713e23e2042c2d'
BRANCH='validation/domain-degree-b1-sanitizer-scoped-20261230'
FILES={'.github/workflows/ci.yml','.github/workflows/domain-degree-b1-sanitizer-scoped.yml','tests/domain_degree_b1_sanitizer_scoped.py'}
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
LINUX_TESTS=set("audit_rollover avg_error_http avg_error_semantics blank_namespace_verify catalog_identity_verify checked_cursor_interior checkpoint_buffered_wal checkpoint_spill_order command_surface dataset_create_atomic disk_term_pages eager_factorized_star embedded_graph_write_admission engine exact_pair_replay explain_sdk frozen_dictionary_generations guarded_recorded_limit guarded_write_process iri_percent_lexical live_wal_verify local_recovery_report_json lubm_scale_correctness managed_contention managed_http_fixed_load managed_http_maintenance_recovery managed_http_mixed_workload managed_http_transport_accounting managed_http_wal_matched_load managed_join_degree_cache managed_recovery_rounds managed_vacuum_prepare managed_wal_selectivity managed_write_admission memory_generation_owner memory_http_worker_test memory_metrics_test memory_named_graph_test memory_predicate_subset_test memory_session_generations memory_session_protocol memory_version_switch_test overlay_estimates partial_group_counts personalized_rank personalized_rank_cli personalized_rank_http post_publish_fsync receipt_archive receipt_cold_vacuum receipt_identity_verify receipt_page receipt_policy receipt_rotation recorded_append_http recorded_append_sdk recorded_storage_reserve recorded_write_phases recorded_write_phases_collision recorded_write_phases_paged runtime_multibgp_reference sequence_zero_length_domain static_backup_verify static_copy_verify static_verify sum_error_http sum_error_semantics supply_chain_demo supply_chain_query_only swar_decode_default swar_decode_scalar update_preview_limit vacuum_verify worker_deadline domain_degree_exact domain_degree_generation_exact".split())
SANITIZER_TESTS=set("frozen_dictionary_generations memory_session_generations memory_generation_owner swar_decode_default swar_decode_scalar checked_cursor_interior exact_pair_replay eager_factorized_star engine domain_degree_exact domain_degree_generation_exact".split())
SANITIZER_TARGETS=['triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_tests','triplebit_domain_degree_test','triplebit_degree_generation_test']
def inventory():
    names=[t['name'] for t in json.loads(subprocess.check_output(['ctest','--test-dir','build','--show-only=json-v1']))['tests']]
    check(len(names)==76 and set(names)==LINUX_TESTS,'exact full 76-test inventory; sanitizer scoped only')
def verify():
    inventory()
    cases=list(ET.parse('evidence/ctest.junit.xml').getroot().iter('testcase'))
    check(len(cases)==11 and {c.attrib['name'] for c in cases}==SANITIZER_TESTS,'exact 11 scoped tests executed')
    check(all(c.attrib.get('status')=='run' and not list(c.iter('failure')) and not list(c.iter('error')) and not list(c.iter('skipped')) for c in cases),'all selected tests pass and none skipped')
    receipts={'domain_degree_exact':'domain-degree exact qualification passed (no latency assertion)','domain_degree_generation_exact':'exact degree old/new generation qualification (not timing)'}
    for c in cases:
        if c.attrib['name'] in receipts:
            check(receipts[c.attrib['name']] in ''.join(x.text or '' for x in c.iter('system-out')),'actual domain receipt '+c.attrib['name'])
    print('PASS all 11 named compatible ASan/UBSan tests; full sanitizer suite NOT claimed',flush=True)
def main():
    if sys.argv[1:]==['verify']:
        verify();return
    stack,degree,mode=sys.argv[1:]
    check(stack=='max' and degree in ('off','on') and mode=='sanitizer','exact two scoped sanitizer jobs')
    check(os.environ['GITHUB_REF']=='refs/heads/'+BRANCH and os.environ['GITHUB_RUN_ATTEMPT']=='1' and git('rev-parse','HEAD')==os.environ['GITHUB_SHA'] and git('rev-list','--parents','-n1','HEAD')==os.environ['GITHUB_SHA']+' '+BASE and git('rev-parse','HEAD^^{tree}')==TREE,'exact clean source lineage')
    check(set(git('diff-tree','--no-commit-id','--name-only','-r','HEAD').splitlines())==FILES and git('status','--porcelain')=='','exact validation-only delta')
    for p,b in {'src/query/execution.cpp':'8ff8457afb8a5f52da18783651df23c880281528','src/storage/snapshot.cpp':'fc8329302a1c93db32e651ebcd4153dcadd6b75b','src/storage/storage.cpp':'53b7a5ec5a3d52245b5b4560a3bad394d9118c8d','src/storage/graph.hpp':'597cec6b4f2e830e7920150bee26806b444e2dd9','tests/frozen_dictionary.cpp':'1f72e860398275eb287d5f201c4d1ca1fbd67fea','tests/domain_degree.cpp':'29dff10e4cd0a64cd6fb0cf35f85cdb3db1486b4'}.items():check(git('rev-parse','HEAD:'+p)==b,'exact product/fixture '+p)
    check(sha(P('CMakeLists.txt').read_bytes())=='20c26315f2a44b6fadc9309861d5e46a9eb6174f0bed181f3ea75bac0f9cb71d','exact validation-only CMake')
    check(sha(P('tests/domain_degree_generation.cpp').read_bytes())=='dece13b2520c500a2a75613abd642373da3c06e43506c8e4aa570fb8f6c4d095','exact old/new test')
    old=subprocess.check_output(['git','show','HEAD^:.github/workflows/ci.yml'])
    check(P('.github/workflows/ci.yml').read_bytes()==old.replace(b'branches-ignore: [validation/domain-degree-b1-diagnostics-fixture-fix-20261230]',('branches-ignore: [validation/domain-degree-b1-diagnostics-fixture-fix-20261230, '+BRANCH+']').encode(),1),'only stock branch-ignore append')
    for k in ('CXXFLAGS','CPPFLAGS','CFLAGS','LDFLAGS'):os.environ.pop(k,None)
    flags=STACKS[stack]+([H] if mode=='focused' else [])+([S,'-O1','-g','-fno-omit-frame-pointer'] if mode=='sanitizer' else [])
    args=['cmake','-S','.','-B','build','-DBUILD_TESTING=ON','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON','-DCMAKE_BUILD_TYPE='+('Debug' if mode=='sanitizer' else 'Release'),'-DTRIPLEBIT_DEGREE_VALIDATION_OFF='+('ON' if degree=='off' else 'OFF'),'-DCMAKE_CXX_FLAGS='+' '.join(flags)]
    if mode=='sanitizer':args+=['-DCMAKE_CXX_COMPILER=clang++','-DCMAKE_EXE_LINKER_FLAGS=-fsanitize=address,undefined']
    check(not P('build').exists(),'fresh build')
    subprocess.run(args,check=True,timeout=120)
    rows=json.loads(P('build/compile_commands.json').read_text())
    check(bool(rows),'nonempty compile database')
    for e in rows:
        argv=e.get('arguments') or shlex.split(e['command'])
        for f in (F,P1,B1,H,S):
            check(argv.count(f)==int(f in flags),'all configured TUs exact stack/hook/ASan flags')
        check(not any('WORK_COUNTERS' in x or 'DOMAIN_CHUNK' in x or 'MERGE_SKIP' in x or 'MEMORY_HPRF' in x for x in argv),'all configured TUs no unrelated query flags')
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
    subprocess.run(['cmake','--build','build','--parallel','2','--target',*SANITIZER_TARGETS],check=True,timeout=2400)
    P('evidence').mkdir()
if __name__=='__main__':main()
