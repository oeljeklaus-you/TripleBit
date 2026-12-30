"""Pure offline build artifact/provenance oracle; supplied pins must be root-reviewed actual provider readbacks.

No native execution, file extraction, approval generation, remote access or launcher.
A PASS here is not runtime admission. Current exact candidate has no actual build pins yet.
"""
import hashlib,io,json,re,stat,zipfile

BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CANDIDATE_TREE='29ca41b82479fc7842371b7b3c33176731274c78'
BRANCH='validation/bra-prework-gamma-build-20261230'
NAME='bra_counter'
FROZEN=''
DELTA='-DTRIPLEBIT_PRIVATE_BOUNDED_REVERSE_PATH=1'
HELPER='tests/private_bra_pair/counter.cpp'
SOURCE_PINS={'tests/private_bra_pair/build_pair.py': '42972e342ec00d466bdcfc8720959dde2bc0c9d53ef272569feb94fd0553e810', 'tests/private_bra_pair/counter.cpp': 'bb61da3fa5f405e9fafc3cf7aedc06ff03cebf97dcd97230215cb9507d4eebc3', 'tests/private_bra_pair/fixture.json': '1d20a392797cedcb3142515265b826bec058b84ec3c4acd9741180d46b5f4123'}
PRODUCT_BLOBS={'src/query/algebra.cpp':'c63f8b5678f3b44babee801fd7974da54610608d'}
CORE=set('src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split())
MIB=1048576
def need(b,reason):
    if not b:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest_shape(x,n=64):return type(x) is str and re.fullmatch(r'[0-9a-f]{'+str(n)+r'}',x) is not None
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def unique(raw):
    def obj(items):
        out={}
        for k,v in items:
            need(k not in out,'duplicate key');out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=obj,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('nonfinite value')))
def fixture():
    return {'batches_per_scene': 64, 'classes': [{'api': 'select', 'expected_truth': True, 'name': 'bounded-reverse-positive-plus-star', 'queries': 65536, 'queries_per_batch': 1024, 'role': 'target', 'rows': 259, 'scene': 1}, {'api': 'select', 'expected_truth': False, 'name': 'bounded-reverse-disconnected', 'queries': 65536, 'queries_per_batch': 1024, 'role': 'target', 'rows': 515, 'scene': 2}, {'api': 'select', 'expected_truth': True, 'name': 'direct-positive', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'target', 'rows': 258, 'scene': 3}, {'api': 'select', 'expected_truth': False, 'name': 'zero-reverse-degree-known-target', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'target', 'rows': 257, 'scene': 4}, {'api': 'select', 'expected_truth': False, 'name': 'reverse-explosion-cap', 'queries': 8192, 'queries_per_batch': 128, 'role': 'control', 'rows': 546, 'scene': 5}, {'api': 'ask', 'expected_truth': True, 'name': 'early-forward-hit-ask-cap', 'queries': 8192, 'queries_per_batch': 128, 'role': 'control', 'rows': 547, 'scene': 6}, {'api': 'select', 'expected_truth': True, 'name': 'source-predicate-group-cap', 'queries': 8192, 'queries_per_batch': 128, 'role': 'control', 'rows': 267, 'scene': 7}, {'api': 'select', 'expected_truth': True, 'name': 'target-predicate-group-cap', 'queries': 8192, 'queries_per_batch': 128, 'role': 'control', 'rows': 267, 'scene': 8}, {'api': 'select', 'expected_truth': True, 'name': 'tiny-graph', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'control', 'rows': 2, 'scene': 9}, {'api': 'select', 'expected_truth': True, 'name': 'equal-endpoint-cycle', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'control', 'rows': 2, 'scene': 10}, {'api': 'select', 'expected_truth': True, 'name': 'low-source-degree-wide-graph', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'control', 'rows': 259, 'scene': 11}, {'api': 'select', 'expected_truth': False, 'name': 'reverse-degree-cap-wide', 'queries': 8192, 'queries_per_batch': 128, 'role': 'control', 'rows': 1028, 'scene': 12}, {'api': 'select', 'expected_truth': False, 'name': 'unknown-target', 'queries': 131072, 'queries_per_batch': 2048, 'role': 'control', 'rows': 257, 'scene': 13}], 'criteria': {'all_classes_each_arm_adequate': True, 'batch_p99_review_if_on_over_off_gt': 1.2, 'both_pairs': True, 'control_batch_p95_on_over_off_max': 1.05, 'control_qps_on_over_off_min': 0.95, 'control_query_p95_on_over_off_max': 1.05, 'controls': [5, 6, 7, 8, 9, 10, 11, 12, 13], 'no_ratios_if_insufficient': True, 'query_p99_on_over_off_max_all_classes': 1.05, 'query_p99_serious_diagnostic_if_on_over_off_gt': 1.2, 'target_batch_p95_on_over_off_max': 0.9, 'target_qps_on_over_off_min': 1.1, 'target_query_p95_on_over_off_max': 0.9, 'targets': [1, 2, 3, 4]}, 'group_protocol': {'all_groups_required': True, 'cleanup_reserve_s': 5, 'first_attempt_each': True, 'max_arms_total': 16, 'max_guarded_arm_seconds_total': 2880, 'max_jobs': 4, 'no_dynamic_group_selection': True, 'per_job_same_job_harmless_positive_gate': True, 'selector_after_actual_g_eof': True, 'wall_s_per_arm': 180}, 'groups': [{'classes': [1, 5, 6, 12], 'group': 1, 'max_arms': 4, 'queries_per_arm': 90112, 'selector': '--group=1', 'sequence': ['off', 'on', 'on', 'off']}, {'classes': [2, 9, 10, 11, 13], 'group': 2, 'max_arms': 4, 'queries_per_arm': 589824, 'selector': '--group=2', 'sequence': ['off', 'on', 'on', 'off']}, {'classes': [3, 7], 'group': 3, 'max_arms': 4, 'queries_per_arm': 139264, 'selector': '--group=3', 'sequence': ['off', 'on', 'on', 'off']}, {'classes': [4, 8], 'group': 4, 'max_arms': 4, 'queries_per_arm': 139264, 'selector': '--group=4', 'sequence': ['off', 'on', 'on', 'off']}], 'guard': 'b1-main-entry-grant-eof-v1', 'histogram': {'bound_total_api_ns': 180000000000, 'class_count_sum_matches_batch_totals': True, 'class_histogram_records': 2, 'encoding': 'canonical-base64-msb-first-Elias-gamma-positive-duration-delta-and-frequency', 'every_measured_call': True, 'group_output_bounds_bytes': [370272, 787744, 325236, 325236], 'max_class_vector_bytes': 1048576, 'no_chronology': True, 'per_call_unit': 'nanoseconds'}, 'kind': 'bra-fixed-thirteen-scene-four-group-lossless-frequency-v1', 'limits': {'aggregate_rss': 1073741824, 'as_hard': 1073741824, 'as_soft': 268435456, 'output_bytes': 1048576, 'wall_s': 180}, 'min_internal_ns_per_scene': 100000000, 'queries_total': 958464, 'scope': 'one caller resident graph sequential fixture, alternating fixed P*/P+ equal counts per batch, exact typed SELECT IRI bag and one ASK control, both original 64 batch-total percentiles and lossless aggregate P*/P+ all-query nearest-rank P50/P95/P99; no per-call chronological order, no HTTP/durable/concurrent claim; four independent fixed group jobs, same host within group only, no cross-group aggregate ratios'}
def exact_provider(run,jobs,artifacts,pins):
    """Only actual provider JSON readbacks, independently authenticated and pinned by root."""
    need(type(pins) is dict and set(pins)=={'head','tree','run','job','pair','artifacts','compiler_log_sha256'} and digest_shape(pins['head'],40) and pins['tree']==CANDIDATE_TREE and type(pins['run']) is int and pins['run']>0 and type(pins['job']) is int and pins['job']>0 and digest_shape(pins['pair']) and digest_shape(pins['compiler_log_sha256']),'actual exact candidate/provider pins')
    need(run['id']==pins['run'] and run['head_sha']==pins['head'] and run['head_branch']==BRANCH and run['event']=='push' and run['run_attempt']==1 and run['status']=='completed' and run['conclusion']=='success','actual first-attempt isolated build success')
    need(jobs['total_count']==len(jobs['jobs'])==1,'exact dedicated compile-only job inventory')
    j=jobs['jobs'][0]
    need(j['id']==pins['job'] and j['name']=='pair-build-only' and j['run_id']==pins['run'] and j['head_sha']==pins['head'] and j['run_attempt']==1 and j['status']=='completed' and j['conclusion']=='success','actual compiler-only job success')
    steps=j['steps']
    def step(name):
        a=[s for s in steps if s['name']==name]
        need(len(a)==1 and a[0]['status']=='completed' and a[0]['conclusion']=='success','actual completed exact workflow step');return a[0]
    step('Build no-hook exact product OFF and ON pair, never execute native')
    need(artifacts['total_count']==len(artifacts['artifacts'])==2 and set(pins['artifacts'])=={'off','on'},'exact two actual provider artifacts')
    byid={x['id']:x for x in artifacts['artifacts']};need(set(byid)=={a['id'] for a in pins['artifacts'].values()},'exact provider artifacts distinct IDs')
    for mode,a in pins['artifacts'].items():
        need(set(a)=={'id','zip_sha256','zip_size','binary_sha256','binary_size','proof_sha256','checksums_sha256'} and all(digest_shape(a[k]) for k in ('zip_sha256','binary_sha256','proof_sha256','checksums_sha256')) and type(a['id']) is int and a['id']>0 and type(a['zip_size']) is int and 0<a['zip_size']<=32*MIB and type(a['binary_size']) is int and 0<a['binary_size']<=16*MIB,'actual independently reviewed artifact and members')
        x=byid[a['id']];up=step(f'Upload exact {mode.upper()} artifact')
        need(x['name']==f'bra-prework-{mode}-{pins["head"]}' and x['size_in_bytes']==a['zip_size'] and x['digest']=='sha256:'+a['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==pins['run'] and x['workflow_run']['head_branch']==BRANCH and x['workflow_run']['head_sha']==pins['head'] and up['started_at']<=x['created_at']<=up['completed_at'],'actual run/artifact upload binding')
    return True
def validate_evidence(e,pins,log):
    fixed={'kind':'bra-fixed958464-four-group-lossless-frequency-prework-build-only-v1','product':BASE,'product_tree':BASE_TREE,'head':pins['head'],'head_tree':CANDIDATE_TREE,'source_pins':SOURCE_PINS,'exact_product_blobs':PRODUCT_BLOBS,'fixture':fixture(),'ci':{'run_id':str(pins['run']),'run_attempt':1,'job':'pair-build-only','event':'push','ref':'refs/heads/'+BRANCH},'prework_protocol':'b1-main-entry-grant-eof-v1','native_execution':False}
    need(set(e)==set(fixed)|{'compiler','compiler_version','ephemeral_cmake_fragment_sha256','pair'} and all(e[k]==v for k,v in fixed.items()),'exact product/fixture/CI build-only identity')
    fragment='\nadd_executable(bra_counter tests/private_bra_pair/counter.cpp)\ntarget_include_directories(bra_counter PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(bra_counter PRIVATE triplebit_core OpenSSL::Crypto)\n'
    need(e['ephemeral_cmake_fragment_sha256']==sha(fragment.encode()) and type(e['compiler']) is str and e['compiler'].startswith('/') and type(e['compiler_version']) is str and bool(e['compiler_version']),'fixed ephemeral target and actual compiler')
    pair=e['pair'];need(set(pair)=={'off','on'},'exact pair')
    for mode,q in pair.items():
        a=pins['artifacts'][mode]
        need(set(q)=={'binary_sha256','size','helper_object_sha256','core_sha256','core_members','compile_commands','link','source_dependencies'} and q['binary_sha256']==a['binary_sha256'] and q['size']==a['binary_size'] and digest_shape(q['helper_object_sha256']) and digest_shape(q['core_sha256']) and set(q['core_members'])==CORE and all(digest_shape(v) for v in q['core_members'].values()),'exact actual native/core/member proof')
        need(set(q['compile_commands'])>=CORE|{HELPER} and HELPER in q['source_dependencies'] and 'include/triplebit.hpp' in q['source_dependencies'] and q['source_dependencies']==sorted(set(q['source_dependencies'])),'exact core and helper source dependencies')
        for tokens in q['compile_commands'].values():
            need(type(tokens) is list and all(type(x) is str for x in tokens) and not any(x.startswith('@') for x in tokens) and [x for x in tokens if x.startswith(('-D','-U'))]==['-DNDEBUG'] and DELTA not in tokens and all(x in tokens for x in ('-O3','-std=c++20','-c','-o')),'normalized uniform compiler command')
        need(type(q['link']) is list and all(type(x) is str for x in q['link']) and DELTA not in q['link'] and q['link'].count('-o')==1,'exact normalized core link')
    o,n=pair['off'],pair['on']
    need(all(o[k]==n[k] for k in ('compile_commands','link','helper_object_sha256','source_dependencies')) and o['core_sha256']!=n['core_sha256'] and o['binary_sha256']!=n['binary_sha256'],'only intentional feature normalization, identical helper and source')
    need({f for f in CORE if o['core_members'][f]!=n['core_members'][f]}=={'src/query/algebra.cpp'},'exact same-object proof; only algebra.cpp differs')
    want={'kind':fixed['kind'],'pair_evidence_sha256':pins['pair'],'head':pins['head'],'product':BASE,'binaries':{m:pair[m]['binary_sha256'] for m in ('off','on')},'native_execution':False}
    need(log==want and sha(canon(e))==pins['pair'],'independent actual compile-only provider log and pair evidence')
    return e
def verify_pair(zips,pins,log):
    """Verify exact raw ZIPs with actual provider pins and actual compiler output; no extraction."""
    need(set(zips)=={'off','on'},'two raw ZIPs');verified=[]
    for mode,zraw in zips.items():
        a=pins['artifacts'][mode];need(type(zraw) is bytes and len(zraw)==a['zip_size'] and sha(zraw)==a['zip_sha256'],'exact bounded raw ZIP')
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            f={'bra_counter':16*MIB,'build-proof.json':MIB,'SHA256SUMS':4096};members=z.infolist()
            need(len(members)==3 and set(z.namelist())==set(f),'exact flat nonduplicated member names')
            files={}
            for i in members:
                need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=f[i.filename],'bounded regular member')
                data=z.read(i);need(len(data)==i.file_size,'exact member size');files[i.filename]=data
        binary,proof,sums=(files[n] for n in ('bra_counter','build-proof.json','SHA256SUMS'))
        need(sha(binary)==a['binary_sha256'] and len(binary)==a['binary_size'] and binary[:6]==b'\x7fELF\x02\x01' and binary[18:20]==b'>\0' and sha(proof)==a['proof_sha256'] and sha(sums)==a['checksums_sha256'],'actual x86_64 ELF and exact members')
        need(sums==f'{sha(binary)}  bra_counter\n{sha(proof)}  build-proof.json\n'.encode(),'exact checksum listing')
        m=unique(proof);need(proof==canon(m)+b'\n' and m['mode']==mode and m['pair_evidence_sha256']==pins['pair'],'canonical actual mode manifest')
        e={k:v for k,v in m.items() if k not in ('mode','pair_evidence_sha256')}
        verified.append(validate_evidence(e,pins,log))
    need(verified[0]==verified[1],'same exact canonical pair manifest')
    return verified[0]
