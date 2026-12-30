"""Pure offline build artifact/provenance oracle; supplied pins must be root-reviewed actual provider readbacks.

No native execution, file extraction, approval generation, remote access or launcher.
A PASS here is not runtime admission. Current exact candidate has no actual build pins yet.
"""
import hashlib,io,json,re,stat,zipfile

BASE='c488ccf8c06819e51d739878225f368909c0ad56'
BASE_TREE='109d22dd74be764bb604a05f738b98ec49ecacb1'
CANDIDATE_TREE='3213625329a658b5745938bb62cfb1455a96ab2f'
BRANCH='validation/pfr-prework-long-build-20261230'
NAME='pfr_counter'
FROZEN=''
DELTA='-DTRIPLEBIT_PRIVATE_PAIR_FENCE_ROUTING=1'
HELPER='tests/private_pfr_pair/counter.cpp'
SOURCE_PINS={'tests/private_pfr_pair/build_pair.py': 'f42a0c1cc10c6a97392d11b32041b79d3c371502899d64a18978047967f8fb57', 'tests/private_pfr_pair/counter.cpp': 'a15a155020e4419487b3b277170c1cf48d8bf965e5e7751df37e2d4cea88160d', 'tests/private_pfr_pair/fixture.json': 'f717a228cadcfffeaf188895489499b6c9b1d18330e1dd7466fb23376ebe069e'}
PRODUCT_BLOBS={'src/storage/graph.hpp': '663ff7a959011818c9911385dca3743d4aa6a240', 'src/storage/scan.cpp': 'be4a45cb077a0f330a1ed4be4008d53bfd2cc430', 'src/storage/snapshot.cpp': '3654fe7bd6a645459337ebc97145d03aa29595b9', 'src/storage/storage.cpp': '6c02e918f1b7abbb1fffe0d34f1d2995eb63c028'}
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
    return {'scope': 'fixed public SELECT exact resident bag, per-class lossless duration and batch totals; compile only, future protected runtime separate', 'groups': [{'group': 1, 'classes': [1, 2, 9], 'queries': 1572864}, {'group': 2, 'classes': [3, 4, 10], 'queries': 1572864}, {'group': 3, 'classes': [5, 6, 11], 'queries': 1572864}, {'group': 4, 'classes': [7, 8, 12], 'queries': 1572864}], 'classes': [{'scene': 1, 'group': 1, 'role': 'target', 'name': 'SO-late-miss', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10241, 'output_rows': 0, 'old_chunks': 4, 'new_chunks': 0, 'old_decoded_bytes': 180, 'new_decoded_bytes': 0}, {'scene': 2, 'group': 1, 'role': 'target', 'name': 'SO-early-miss', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10241, 'output_rows': 0, 'old_chunks': 4, 'new_chunks': 1, 'old_decoded_bytes': 103, 'new_decoded_bytes': 22}, {'scene': 3, 'group': 2, 'role': 'target', 'name': 'SO-late-hit', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10242, 'output_rows': 1, 'old_chunks': 5, 'new_chunks': 1, 'old_decoded_bytes': 210, 'new_decoded_bytes': 30}, {'scene': 4, 'group': 2, 'role': 'target', 'name': 'SO-early-hit', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10242, 'output_rows': 1, 'old_chunks': 5, 'new_chunks': 1, 'old_decoded_bytes': 137, 'new_decoded_bytes': 22}, {'scene': 5, 'group': 3, 'role': 'target', 'name': 'OS-late-miss', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10241, 'output_rows': 0, 'old_chunks': 4, 'new_chunks': 0, 'old_decoded_bytes': 180, 'new_decoded_bytes': 0}, {'scene': 6, 'group': 3, 'role': 'target', 'name': 'OS-early-miss', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10241, 'output_rows': 0, 'old_chunks': 4, 'new_chunks': 1, 'old_decoded_bytes': 103, 'new_decoded_bytes': 22}, {'scene': 7, 'group': 4, 'role': 'target', 'name': 'OS-late-hit', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10242, 'output_rows': 1, 'old_chunks': 5, 'new_chunks': 1, 'old_decoded_bytes': 210, 'new_decoded_bytes': 30}, {'scene': 8, 'group': 4, 'role': 'target', 'name': 'OS-early-hit', 'queries': 393216, 'queries_per_batch': 6144, 'graph_rows': 10242, 'output_rows': 1, 'old_chunks': 5, 'new_chunks': 1, 'old_decoded_bytes': 137, 'new_decoded_bytes': 22}, {'scene': 9, 'group': 1, 'role': 'control', 'name': 'tiny-hit', 'queries': 786432, 'queries_per_batch': 12288, 'graph_rows': 4, 'output_rows': 1}, {'scene': 10, 'group': 2, 'role': 'control', 'name': 'tiny-miss', 'queries': 786432, 'queries_per_batch': 12288, 'graph_rows': 4, 'output_rows': 0}, {'scene': 11, 'group': 3, 'role': 'control', 'name': 'tiny-single-bound', 'queries': 786432, 'queries_per_batch': 12288, 'graph_rows': 4, 'output_rows': 2}, {'scene': 12, 'group': 4, 'role': 'control', 'name': 'tiny-full-scan', 'queries': 786432, 'queries_per_batch': 12288, 'graph_rows': 4, 'output_rows': 4}], 'queries_total': 6291456, 'batches': 64, 'prework': 'b1-main-entry-grant-eof-v1', 'source_parent': 'c488ccf8c06819e51d739878225f368909c0ad56', 'criteria': {'min_per_class_ns': 100000000, 'target_qps_factor': 1.1, 'target_query_p95_ratio': 0.9, 'target_batch_p95_ratio': 0.9, 'control_qps_factor': 0.95, 'control_query_p95_ratio': 1.05, 'control_batch_p95_ratio': 1.05, 'all_query_p99_max': 1.05, 'batch_p99_review': 1.2}, 'prior_hold': {'run': 52733814330, 'head': '8666f74bade7d2443671f8c84468c2bc24631f1c', 'manifest': '329b233b9a3cc4cda97a02b7e73658a23f0852e19b45d5cd48f417a9ba23e3cb', 'result': 'HOLD_INSUFFICIENT_DURATION_G1_G2_AND_CONTROL_VALIDATOR_HOLD_G3_G4', 'validator_correction_manifest': 'd3bd2cae36ca42f04fc5375ef02252bcf25749a3a01d34e5472981ffcab5b6da', 'validator_corrected_receipt_sha256': '56b5fcd0c7bbe0f4ffa88b54621c03dffe5551b571125a1a5538fa912bead614'}, 'long_scope': {'uniform_repeat_factor': 3, 'same_12_classes_and_four_groups': True, 'batches_per_class': 64, 'target_batch_queries': 6144, 'control_batch_queries': 12288, 'new_batch_total_unit_not_compared_to_first_run': True, 'same_host_per_group_ABBA_no_cross_group_aggregate': True, 'gamma_conservative_total_api_ns': 180000000000, 'max_calls_per_group_arm': 1572864, 'gamma_bits_upper_bound': 5302750, 'base64_bytes_including_padding_upper_bound': 883804, 'framing_bytes_upper_bound': 22511, 'raw_group_upper_bound_bytes': 906315, 'max_class_vector_bytes': 6291456, 'original_guard_caps_unchanged': True, 'raw_cap_slack_bytes': 142261, 'gamma_bound_method': 'exact rational proof: D*=cube_root(2*S*Q*C/e^2)<612597643/1000 certified by 41-term exp(2) lower sum; ln(2) lower bound via 25-term atanh(1/3); upper ceil(6*D_upper/ln2_lower); each class base64 4*ceil(bits_i/24); all framing integer fields bounded 20 decimal digits including every line'}}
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
        need(x['name']==f'pfr-prework-{mode}-{pins["head"]}' and x['size_in_bytes']==a['zip_size'] and x['digest']=='sha256:'+a['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==pins['run'] and x['workflow_run']['head_branch']==BRANCH and x['workflow_run']['head_sha']==pins['head'] and up['started_at']<=x['created_at']<=up['completed_at'],'actual run/artifact upload binding')
    return True
def validate_evidence(e,pins,log):
    fixed={'kind':'pfr-fixed6291456-four-group-lossless-frequency-prework-long-build-only-v1','product':BASE,'product_tree':BASE_TREE,'head':pins['head'],'head_tree':CANDIDATE_TREE,'source_pins':SOURCE_PINS,'exact_product_blobs':PRODUCT_BLOBS,'fixture':fixture(),'ci':{'run_id':str(pins['run']),'run_attempt':1,'job':'pair-build-only','event':'push','ref':'refs/heads/'+BRANCH},'prework_protocol':'b1-main-entry-grant-eof-v1','native_execution':False}
    need(set(e)==set(fixed)|{'compiler','compiler_version','ephemeral_cmake_fragment_sha256','pair','changed_core_members','eligible_header_dependencies'} and all(e[k]==v for k,v in fixed.items()),'exact product/fixture/CI build-only identity')
    fragment='\nadd_executable(pfr_counter tests/private_pfr_pair/counter.cpp)\ntarget_include_directories(pfr_counter PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(pfr_counter PRIVATE triplebit_core OpenSSL::Crypto)\n'
    need(e['ephemeral_cmake_fragment_sha256']==sha(fragment.encode()) and type(e['compiler']) is str and e['compiler'].startswith('/') and type(e['compiler_version']) is str and bool(e['compiler_version']),'fixed ephemeral target and actual compiler')
    pair=e['pair'];need(set(pair)=={'off','on'},'exact pair')
    for mode,q in pair.items():
        a=pins['artifacts'][mode]
        need(set(q)=={'binary_sha256','size','helper_object_sha256','core_sha256','core_members','compile_commands','link','source_dependencies','core_source_dependencies'} and q['binary_sha256']==a['binary_sha256'] and q['size']==a['binary_size'] and digest_shape(q['helper_object_sha256']) and digest_shape(q['core_sha256']) and set(q['core_members'])==CORE and all(digest_shape(v) for v in q['core_members'].values()),'exact actual native/core/member proof')
        need(set(q['compile_commands'])>=CORE|{HELPER} and HELPER in q['source_dependencies'] and 'include/triplebit.hpp' in q['source_dependencies'] and q['source_dependencies']==sorted(set(q['source_dependencies'])),'exact core and helper source dependencies')
        for tokens in q['compile_commands'].values():
            need(type(tokens) is list and all(type(x) is str for x in tokens) and not any(x.startswith('@') for x in tokens) and [x for x in tokens if x.startswith(('-D','-U'))]==['-DNDEBUG'] and DELTA not in tokens and all(x in tokens for x in ('-O3','-std=c++20','-c','-o')),'normalized uniform compiler command')
        need(type(q['link']) is list and all(type(x) is str for x in q['link']) and DELTA not in q['link'] and q['link'].count('-o')==1,'exact normalized core link')
    o,n=pair['off'],pair['on']
    need(all(o[k]==n[k] for k in ('compile_commands','link','helper_object_sha256','source_dependencies','core_source_dependencies')) and o['core_sha256']!=n['core_sha256'] and o['binary_sha256']!=n['binary_sha256'],'only intentional feature normalization, identical helper and source')
    changed={f for f in CORE if o['core_members'][f]!=n['core_members'][f]}
    eligible={f for f,ds in o['core_source_dependencies'].items() if 'src/storage/graph.hpp' in ds}
    need(set(o['core_source_dependencies'])==CORE and all(f in ds for f,ds in o['core_source_dependencies'].items()) and 'src/storage/graph.hpp' not in o['source_dependencies'],'exact public helper and all core dependencies')
    need(changed==set(e['changed_core_members'])=={'src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp','src/storage/storage.cpp'} and eligible==set(e['eligible_header_dependencies']) and changed<=eligible,'exact actual six changed header-dependent objects')
    want={'kind':fixed['kind'],'pair_evidence_sha256':pins['pair'],'head':pins['head'],'product':BASE,'binaries':{m:pair[m]['binary_sha256'] for m in ('off','on')},'native_execution':False}
    need(log==want and sha(canon(e))==pins['pair'],'independent actual compile-only provider log and pair evidence')
    return e
def verify_pair(zips,pins,log):
    """Verify exact raw ZIPs with actual provider pins and actual compiler output; no extraction."""
    need(set(zips)=={'off','on'},'two raw ZIPs');verified=[]
    for mode,zraw in zips.items():
        a=pins['artifacts'][mode];need(type(zraw) is bytes and len(zraw)==a['zip_size'] and sha(zraw)==a['zip_sha256'],'exact bounded raw ZIP')
        with zipfile.ZipFile(io.BytesIO(zraw)) as z:
            f={'pfr_counter':16*MIB,'build-proof.json':MIB,'SHA256SUMS':4096};members=z.infolist()
            need(len(members)==3 and set(z.namelist())==set(f),'exact flat nonduplicated member names')
            files={}
            for i in members:
                need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=f[i.filename],'bounded regular member')
                data=z.read(i);need(len(data)==i.file_size,'exact member size');files[i.filename]=data
        binary,proof,sums=(files[n] for n in ('pfr_counter','build-proof.json','SHA256SUMS'))
        need(sha(binary)==a['binary_sha256'] and len(binary)==a['binary_size'] and binary[:6]==b'\x7fELF\x02\x01' and binary[18:20]==b'>\0' and sha(proof)==a['proof_sha256'] and sha(sums)==a['checksums_sha256'],'actual x86_64 ELF and exact members')
        need(sums==f'{sha(binary)}  pfr_counter\n{sha(proof)}  build-proof.json\n'.encode(),'exact checksum listing')
        m=unique(proof);need(proof==canon(m)+b'\n' and m['mode']==mode and m['pair_evidence_sha256']==pins['pair'],'canonical actual mode manifest')
        e={k:v for k,v in m.items() if k not in ('mode','pair_evidence_sha256')}
        verified.append(validate_evidence(e,pins,log))
    need(verified[0]==verified[1],'same exact canonical pair manifest')
    return verified[0]
