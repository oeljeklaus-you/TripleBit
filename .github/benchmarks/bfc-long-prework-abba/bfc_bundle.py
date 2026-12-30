"""Pure offline build artifact/provenance oracle; supplied pins must be root-reviewed actual provider readbacks.

No native execution, file extraction, approval generation, remote access or launcher.
A PASS here is not runtime admission. Current exact candidate has no actual build pins yet.
"""
import hashlib,io,json,re,stat,zipfile

BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
BASE_TREE='47d22c65cc9ac9dabc5cc8e8cc2f2e115667732d'
CANDIDATE_TREE='016bf87dce1ae4151e82bd9f88211ba8adaee133'
BRANCH='validation/bfc-prework-long-build-20261230'
NAME='bfc_long_counter'
FROZEN=''
DELTA='-DTRIPLEBIT_PRIVATE_BRIDGE_FACTORIZED_COUNT=1'
HELPER='tests/private_bfc_long/counter.cpp'
SOURCE_PINS={'tests/private_bfc_long/counter.cpp': '347a46a6930dd5fa768797e9dad753c442d14ab6b604d7af4cd29bb55f7b06be', 'tests/private_bfc_long/fixture.json': 'e468d0b4dc8d59fa757ead94d6e4eb9d73553bb681223666ef1b03a5c5644e7d', 'tests/private_bfc_long/build_pair.py': 'e465ecded7d2f18eff124c90399fd5e4840f37b409e807f5b8880e8e5dfa5fa7'}
PRODUCT_BLOBS={'src/query/algebra.cpp':'0b2dd74ead2a53d43dec62f3633dd375fa025deb'}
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
    return {'batch_latency_unit': 'original number of queries per batch per class; exactly 2.5x fixed batch count only for classes1,2,3,6; no class omitted or resampled adaptively', 'classes': [{'batches': 160, 'exact_count': 8192, 'name': 'dense-balanced', 'on_expected': 'dense', 'queries': 10240, 'rows': 4608, 'scene': 1}, {'batches': 160, 'exact_count': 1024, 'name': 'sparse-left', 'on_expected': 'sparse', 'queries': 40960, 'rows': 4356, 'scene': 2}, {'batches': 160, 'exact_count': 1024, 'name': 'sparse-right', 'on_expected': 'sparse', 'queries': 40960, 'rows': 4356, 'scene': 3}, {'batches': 64, 'exact_count': 0, 'name': 'sparse-no-overlap', 'on_expected': 'sparse', 'queries': 65536, 'rows': 4356, 'scene': 4}, {'batches': 64, 'exact_count': 4096, 'name': 'sparse-saturated-fallback', 'on_expected': 'ordinary', 'queries': 1024, 'rows': 4224, 'scene': 5}, {'batches': 160, 'exact_count': 512, 'name': 'dense-early-hot-adverse', 'on_expected': 'dense', 'queries': 10240, 'rows': 4608, 'scene': 6}, {'batches': 64, 'exact_count': 512, 'name': 'dense-late-hot-fallback', 'on_expected': 'ordinary', 'queries': 4096, 'rows': 4608, 'scene': 7}, {'batches': 64, 'exact_count': 0, 'name': 'dense-disjoint-fallback', 'on_expected': 'ordinary', 'queries': 4096, 'rows': 4608, 'scene': 8}, {'batches': 64, 'exact_count': 256, 'name': 'small-static-fallback', 'on_expected': 'ordinary', 'queries': 8192, 'rows': 320, 'scene': 9}], 'conservative_entire_body_scaled_s': 123.23750000000001, 'guard': 'b1-main-entry-grant-eof-v1', 'kind': 'bfc-fixed-public-count-nine-scene-duration-balanced-v1', 'limits': {'aggregate_rss': 1073741824, 'as_hard': 1073741824, 'as_soft': 268435456, 'output_bytes': 1048576, 'wall_s': 180}, 'min_internal_ns_per_scene': 100000000, 'prior_actual_hold_result_sha256': 'faf0da2097b61011364dd7fd52726f52d091eab4efc54102c25632af0cb072a1', 'prior_actual_hold_run': 52689157812, 'prior_max_full_body_s': 49.294211888999996, 'queries_total': 185344, 'scope': 'one resident graph per sequential scene, one public select caller, pure COUNT; 160 batches for classes1,2,3,6 and 64 others, unchanged per-class batch latency unit; not individual P95, no HTTP/durable', 'short_duration_classes_prior': [1, 2, 3, 6]}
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
        need(x['name']==f'bfc-long-prework-{mode}-{pins["head"]}' and x['size_in_bytes']==a['zip_size'] and x['digest']=='sha256:'+a['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==pins['run'] and x['workflow_run']['head_branch']==BRANCH and x['workflow_run']['head_sha']==pins['head'] and up['started_at']<=x['created_at']<=up['completed_at'],'actual run/artifact upload binding')
    return True
def validate_evidence(e,pins,log):
    fixed={'kind':'bfc-fixed185344-duration-balanced-prework-build-only-v1','product':BASE,'product_tree':BASE_TREE,'head':pins['head'],'head_tree':CANDIDATE_TREE,'source_pins':SOURCE_PINS,'exact_product_blobs':PRODUCT_BLOBS,'fixture':fixture(),'ci':{'run_id':str(pins['run']),'run_attempt':1,'job':'pair-build-only','event':'push','ref':'refs/heads/'+BRANCH},'prework_protocol':'b1-main-entry-grant-eof-v1','native_execution':False}
    need(set(e)==set(fixed)|{'compiler','compiler_version','ephemeral_cmake_fragment_sha256','pair'} and all(e[k]==v for k,v in fixed.items()),'exact product/fixture/CI build-only identity')
    fragment='\nadd_executable(bfc_long_counter tests/private_bfc_long/counter.cpp)\ntarget_include_directories(bfc_long_counter PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(bfc_long_counter PRIVATE triplebit_core OpenSSL::Crypto)\n'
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
            f={'bfc_long_counter':16*MIB,'build-proof.json':MIB,'SHA256SUMS':4096};members=z.infolist()
            need(len(members)==3 and set(z.namelist())==set(f),'exact flat nonduplicated member names')
            files={}
            for i in members:
                need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=f[i.filename],'bounded regular member')
                data=z.read(i);need(len(data)==i.file_size,'exact member size');files[i.filename]=data
        binary,proof,sums=(files[n] for n in ('bfc_long_counter','build-proof.json','SHA256SUMS'))
        need(sha(binary)==a['binary_sha256'] and len(binary)==a['binary_size'] and binary[:6]==b'\x7fELF\x02\x01' and binary[18:20]==b'>\0' and sha(proof)==a['proof_sha256'] and sha(sums)==a['checksums_sha256'],'actual x86_64 ELF and exact members')
        need(sums==f'{sha(binary)}  bfc_long_counter\n{sha(proof)}  build-proof.json\n'.encode(),'exact checksum listing')
        m=unique(proof);need(proof==canon(m)+b'\n' and m['mode']==mode and m['pair_evidence_sha256']==pins['pair'],'canonical actual mode manifest')
        e={k:v for k,v in m.items() if k not in ('mode','pair_evidence_sha256')}
        verified.append(validate_evidence(e,pins,log))
    need(verified[0]==verified[1],'same exact canonical pair manifest')
    return verified[0]
