"""Full Linux correctness evidence. Existing focused closed grammar remains separate;
full stock build records preserved actual direct compiler/link recipes and
named native results, not a new runtime benchmark or universal log grammar."""
import json,shlex,re,sys,hashlib,subprocess,xml.etree.ElementTree as ET
from pathlib import Path
import mdp_focused_verify as f
NAMES=["worker_deadline","memory_session_generations","memory_generation_owner","memory_session_protocol","frozen_dictionary_generations","receipt_policy","receipt_page","receipt_archive","dataset_create_atomic","receipt_rotation","receipt_cold_vacuum","managed_vacuum_prepare","natural_merge_dead_pair_exact","overlay_estimates","checked_cursor_interior","exact_pair_replay","eager_factorized_star","swar_decode_default","swar_decode_scalar","engine","managed_recovery_rounds","managed_contention","managed_write_admission","recorded_write_phases","recorded_write_phases_paged","recorded_write_phases_collision","personalized_rank","embedded_graph_write_admission","lubm_scale_correctness","recorded_storage_reserve","receipt_identity_verify","catalog_identity_verify","blank_namespace_verify","static_verify","static_backup_verify","static_copy_verify","live_wal_verify","checkpoint_buffered_wal","checkpoint_spill_order","vacuum_verify","runtime_multibgp_reference","personalized_rank_cli","personalized_rank_http","sum_error_semantics","sum_error_http","avg_error_semantics","avg_error_http","iri_percent_lexical","sequence_zero_length_domain","audit_rollover","command_surface","post_publish_fsync","update_preview_limit","guarded_recorded_limit","guarded_write_process","recorded_append_http","recorded_append_sdk","explain_sdk","supply_chain_demo","supply_chain_query_only","disk_term_pages","partial_group_counts","managed_join_degree_cache","managed_wal_selectivity","local_recovery_report_json","managed_http_transport_accounting","managed_http_mixed_workload","managed_http_fixed_load","managed_http_maintenance_recovery","managed_http_wal_matched_load","memory_http_worker_test","memory_version_switch_test","memory_named_graph_test","memory_predicate_subset_test","memory_metrics_test"]
SAN_NAMES=['natural_merge_dead_pair_exact','engine','checked_cursor_interior','exact_pair_replay','eager_factorized_star','overlay_estimates','frozen_dictionary_generations','memory_session_generations','memory_generation_owner','swar_decode_default','swar_decode_scalar']
SAN_TARGETS=['triplebit_natural_merge_dead_pair_test','triplebit_tests','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_overlay_estimates_test','triplebit_frozen_dictionary_test','triplebit_memory_session_test','triplebit_memory_generation_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test']
EXCLUDE={'triplebit_receipt_preflight_bench','triplebit_receipt_capacity_bench','triplebit_cold_receipt_bench','triplebit_managed_backup_soak','triplebit_bench','triplebit_parallel_bench','triplebit_vector_bench','triplebit_retrieval_bench','triplebit_eager_count_bench'}
target=lambda x:x.split('/')[1].split('.dir')[0]
FULL_OBJECTS=[o for o in f.OBJECTS if target(o) not in EXCLUDE]
FULL_TARGETS=sorted(set(map(target,FULL_OBJECTS))-{'triplebit_core'})
assert len(NAMES)==75 and len(SAN_NAMES)==len(SAN_TARGETS)==11 and len(FULL_OBJECTS)==54 and len(FULL_TARGETS)==30
sha=lambda b:hashlib.sha256(b).hexdigest()
def exact_ctest(out,mode):
    expected=SAN_NAMES if mode=='san' else NAMES
    assert (out/'ctest.status').read_text().split()==['0','0']
    inventory=json.loads((out/'ctest-inventory.json').read_text())['tests']
    assert [t['name'] for t in inventory]==NAMES
    x=ET.parse(out/'ctest.junit.xml').getroot()
    cases=x.findall('.//testcase')
    assert sorted(c.attrib['name'] for c in cases)==sorted(expected)
    assert x.attrib['tests']==str(len(expected)) and x.attrib['failures']=='0' and x.attrib['skipped']=='0'
    assert all(c.attrib.get('status')=='run' and not c.findall('failure') and not c.findall('error') and not c.findall('skipped') for c in cases)
    raw=(out/'last-test.log').read_text()
    starts=list(re.finditer(r'(?m)^([0-9]+)/([0-9]+) Testing: ([a-z0-9_]+)$',raw))
    assert len(starts)==len(expected) and sorted(x.group(3) for x in starts)==sorted(expected)
    endpoint=None
    for i,m in enumerate(starts):
        name=m.group(3);sec=raw[m.end():starts[i+1].start() if i+1<len(starts) else len(raw)]
        assert int(m.group(2))==75 and int(m.group(1))==NAMES.index(name)+1
        assert re.search(r'(?m)^'+re.escape(m.group(1)+'/'+m.group(2)+' Test: '+name)+r'$',sec)
        assert sec.splitlines().count('Test Passed.')==1 and '<end of output>' in sec
        if name=='natural_merge_dead_pair_exact':
            assert endpoint is None
            b=sec.index('Output:\n');e=sec.index('<end of output>');assert 'MDP' not in sec[:b]+sec[e:]
            endpoint=sec[b:e]
        else:assert 'MDP_' not in sec and 'MDP_EXACT_PASS private diagnostics no timing' not in sec
    assert endpoint is not None and 'MDP_' not in raw[:starts[0].start()]
    receipt=f.verify_native(endpoint,mode)
    assert re.search(r'100% tests passed, 0 tests failed out of '+str(len(expected)),(out/'ctest.txt').read_text())
    return {'names':sorted(expected),'mdp':receipt}
def full_expected_link(t,mode,compiler):
    if t=='triplebit_worker_deadline_test':
        assert mode in ('off','on')
        return f.expected_link(t,mode,compiler)[:-3]
    if t=='triplebit_post_publish_fsync_fault':
        assert mode in ('off','on')
        soname='libtriplebit_post_publish_fsync_fault.so'
        feature=['-D'+f.FEATURE+'=1'] if mode=='on' else []
        return [compiler,'-fPIC']+feature+['-O3','-DNDEBUG','-Wl,--dependency-file=CMakeFiles/'+t+'.dir/link.d','-shared','-Wl,-soname,'+soname,'-o',soname,'CMakeFiles/'+t+'.dir/tests/post_publish_fsync_fault.cpp.o','-ldl']
    return f.expected_link(t,mode,compiler)
def direct_build(out,mode,compiler):
    commands=json.loads((out/'compile_commands.json').read_text());recipe=f.configured(commands,mode,compiler)
    expected=FULL_OBJECTS if mode!='san' else f.CORE+[o for o in f.OBJECTS if target(o) in SAN_TARGETS]
    targets=FULL_TARGETS if mode!='san' else SAN_TARGETS
    assert len(expected)==(54 if mode!='san' else 33)
    raw=(out/'build.log').read_text().splitlines()
    assert (out/'build.status').read_text().split()==['0','0']
    # The full stock log contains many additional source diagnostics. Retain
    # the entire log; these are the actual direct compiler/binutils argv
    # witness, independently reconciled with the finite configured inventory.
    lines=[]
    for line in raw:
        if line.startswith(compiler+' '):lines.append(shlex.split(line))
    assert len(lines)==len(expected)+len(targets)
    used=[]
    for obj in expected:
        a=recipe[obj];xs=[b for b in lines if '-c' in b and b.count('-o')==1 and b[b.index('-o')+1]==obj]
        assert len(xs)==1
        b=xs[0];k=b.index('-MD')
        assert b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d'] and b[:k]+b[k+5:]==a
        used.append(b)
    for t in targets:
        a=shlex.split((out/'links'/(t+'.txt')).read_text())
        assert a==full_expected_link(t,mode,compiler),('exact full link argv',t)
        assert a[0]==compiler and '-c' not in a and a.count('-o')==1 and lines.count(a)==1
        name='libtriplebit_post_publish_fsync_fault.so' if t=='triplebit_post_publish_fsync_fault' else t
        assert a[a.index('-o')+1]==name
        assert [x for x in a if x.endswith('.o')]==[o for o in f.OBJECTS if target(o)==t]
        if t not in ('triplebit_worker_deadline_test','triplebit_post_publish_fsync_fault'):
            assert [x for x in a if x.endswith('.a')]==['libtriplebit_core.a']
        else:assert not any(x.endswith('.a') for x in a)
        assert ('-fsanitize=address,undefined' in a)==(mode=='san')
        used.append(a)
    assert sorted(used)==sorted(lines)
    ar,ran=(shlex.split(x) for x in (out/'links/triplebit_core.txt').read_text().splitlines())
    assert ar[1:]==['qc','libtriplebit_core.a']+f.CORE and ran[1:]==['libtriplebit_core.a']
    assert [ar[0],ran[0]]==(['/usr/bin/ar','/usr/bin/ranlib'] if mode=='san' else ['/usr/bin/x86_64-linux-gnu-ar','/usr/bin/x86_64-linux-gnu-ranlib'])
    assert sum(shlex.split(x)==ar for x in raw if x.startswith(ar[0]+' '))==sum(shlex.split(x)==ran for x in raw if x.startswith(ran[0]+' '))==1
    return dict(configured=63,actual_objects=len(expected),actual_links=len(targets),core=21,raw_log_sha256=sha((out/'build.log').read_bytes()))
def old_core(src,build,out,compiler,ar,ran):
    commands=json.loads((out/'compile_commands.json').read_text())
    expected_config=f.CORE+['CMakeFiles/triplebit.dir/src/cli/main.cpp.o']+[o for o in f.OBJECTS if target(o) in ('triplebit_bench','triplebit_parallel_bench','triplebit_vector_bench','triplebit_retrieval_bench','triplebit_eager_count_bench')]
    assert len(expected_config)==27 and len(commands)==27
    observed_config=[]
    core={}
    for r in commands:
        a=shlex.split(r['command']);assert a[0]==compiler and a.count('-o')==a.count('-c')==1 and '-std=c++20' in a
        obj=a[a.index('-o')+1];assert obj in expected_config and obj not in observed_config
        observed_config.append(obj)
        assert r.get('output',obj)==obj
        assert a[a.index('-c')+1]==r['file']==str(src/obj.split('.dir/',1)[1][:-2])
        assert [x for x in a if x.startswith(('-D','-U'))]==['-DNDEBUG'] and not any(x.startswith('-fsanitize=') for x in a)
        if obj in f.CORE:assert obj not in core;core[obj]=a
    assert observed_config==expected_config and list(core)==f.CORE
    raw=(out/'build.log').read_text().splitlines()
    direct=[shlex.split(x) for x in raw if x.startswith(compiler+' ')]
    assert len(direct)==21
    for obj,a in core.items():
        b=next(x for x in direct if x.count('-o')==1 and x[x.index('-o')+1]==obj)
        k=b.index('-MD');assert b[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d'] and b[:k]+b[k+5:]==a
    archive=build/'libtriplebit_core.a'
    member_list=subprocess.check_output([ar,'t',str(archive)]).decode().splitlines()
    assert member_list==[Path(x).name for x in f.CORE] and len(set(member_list))==21
    recipes=[shlex.split(x) for x in (out/'link.txt').read_text().splitlines()]
    assert recipes==[[ar,'qc','libtriplebit_core.a']+f.CORE,[ran,'libtriplebit_core.a']]
    assert all(sum(shlex.split(x)==a for x in raw if x.startswith(a[0]+' '))==1 for a in recipes)
    objs={}
    for path,name in zip(f.CORE,member_list):
        b=(build/path).read_bytes();assert b==subprocess.check_output([ar,'p',str(archive),name])
        objs[path]={'bytes':len(b),'sha256':sha(b),'member':name}
    return dict(objects=objs,archive_sha256=sha(archive.read_bytes()),core_invocations=core,archive_members=member_list,actual_archive_links=recipes)
def stock_sanitizer(out):
    log=(out/'stock-sanitizer.log').read_text().splitlines()
    assert (out/'stock-sanitizer.status').read_text().split()==['0','0']
    expected_runs=['triplebit_frozen_dictionary_test','triplebit_receipt_page_test','triplebit_vacuum_prepare','triplebit_tests','triplebit_recovery_rounds','triplebit_contention --smoke --phases','triplebit_contention --smoke --admission','triplebit_embedded_admission','triplebit_personalized_rank_test','triplebit_checked_cursor_interior_test','triplebit_exact_pair_replay_test','triplebit_eager_factorized_star_test','triplebit_swar_decode_test','triplebit_swar_decode_scalar_test','triplebit_memory_generation_test']
    runs=[]
    compiled=[]
    linked=[]
    for line in log:
        if line.startswith('/usr/bin/clang++ '):
            a=shlex.split(line)
            macros=[x for x in a if x.startswith(('-D','-U'))]
            assert macros.count('-D'+f.FEATURE+'=1')==1
            assert '-fsanitize=address,undefined' in a and '-fno-omit-frame-pointer' in a and '-std=c++20' in a and a.count('-o')==1
            dest=a[a.index('-o')+1]
            if '-c' in a:
                assert a.count('-c')==1
                suffix=dest.removeprefix('build-stock/')
                assert suffix.endswith('.o') and dest.startswith('build-stock/')
                scalar=suffix in ('tests/swar_decode_scalar.o','src/storage/storage_scalar.o')
                assert sorted(macros)==sorted(['-D'+f.FEATURE+'=1']+(['-DTRIPLEBIT_FORCE_SCALAR_ID_DECODE=1'] if scalar else []))
                src=a[a.index('-c')+1]
                assert src==('tests/swar_decode.cpp' if suffix=='tests/swar_decode_scalar.o' else 'src/storage/storage.cpp' if suffix=='src/storage/storage_scalar.o' else suffix[:-2]+'.cpp')
                compiled.append(dest)
            else:
                assert macros==['-D'+f.FEATURE+'=1']
                linked.append(dest)
        elif line.startswith('build-stock/') or line.startswith('ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 build-stock/'):
            line=line.removeprefix('ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 ')
            runs.append(line.removeprefix('build-stock/'))
    expected_objects=['build-stock/'+o.split('.dir/',1)[1][:-6]+'.o' for o in f.CORE]
    expected_objects+=['build-stock/tests/'+n+'.o' for n in ('receipt_page','vacuum_prepare','engine','managed_recovery_rounds','p2_managed_contention','embedded_graph_write_admission','personalized_rank','checked_cursor_interior','exact_pair_replay','eager_factorized_star','swar_decode','swar_decode_scalar','memory_generation','frozen_dictionary')]
    expected_objects+=['build-stock/src/storage/storage_scalar.o']
    assert len(expected_objects)==36 and sorted(compiled)==sorted(expected_objects)
    assert sorted(linked)==sorted({'build-stock/'+r.split()[0] for r in expected_runs}) and runs==expected_runs
    return {'actual_compiles':len(compiled),'actual_links':len(linked),'actual_stock_runs':runs,'no_timing':True}
def main():
    stage=sys.argv[1]
    if stage=='receipt':
        mode,compiler,out=sys.argv[2:];out=Path(out)
        result={'mode':mode,'build':direct_build(out,mode,compiler),'native':exact_ctest(out,mode)}
    elif stage=='stock':
        out=Path(sys.argv[2]);result=stock_sanitizer(out)
    elif stage=='oldcore':
        src,build,out,compiler,ar,ran=sys.argv[2:];src,build,out=map(Path,(src,build,out))
        result=old_core(src,build,out,compiler,ar,ran)
    else:raise RuntimeError('exact scope')
    (out/'result.json').write_text(json.dumps(result,sort_keys=True)+'\n')
if __name__=='__main__':main()
