"""Same-graph exact artifact/receipt adapter for portable Linux CI.
No CLI or standalone launcher. Actual, separately observed same-job benign
probe and exact CI/build/source/receipt qualification are required.
"""
import hashlib, importlib.util, io, json, math, os, pathlib, re, stat, sys, zipfile
import recovery_guard as g
import prework_guard as h
G_SHA=os.environ.get('TRIPLEBIT_CI_GUARD_SHA256','')
need=g.need
PREWORK_GUARD_SHA='82c7f8d3b600af71a1602979b5a6ea21b6e3ecaba4941ccadefd4560063315fa'
need(g.sha(pathlib.Path(h.__file__).read_bytes())==PREWORK_GUARD_SHA and h.PREWORK_PROTOCOL=='samegraph-main-entry-grant-eof-v1','exact fixed SG-only prework guard')
# Exact actual new build and ordinary CI artifact pins independently verified; branch execution still requires parent reviewed source scope.
ACTUAL_NEW_PROVIDER_PINS_VERIFIED=True
need(ACTUAL_NEW_PROVIDER_PINS_VERIFIED,'HOLD: actual ordinary CI not yet green or reviewed runtime approval absent')
need(g.shape(G_SHA) and g.sha(pathlib.Path(g.__file__).read_bytes())==G_SHA,'exact independently pinned portable guard')
ORDINARY_SHA='fd474419817e5b416ed8c2fc7f389bdbd61d9513d244f8f629309975d7298173'
DIAG_ALLOCATOR='single-arena'
DIAG_SCHEDULE='above-control-off,on;above-grid-n4-off,on;then-n8-off,on-only-after-both-n4-pass'
DIAG_SCOPE='samegraph above-shape same-256MiB single-arena feasibility diagnostic; controls then N4 both then N8 both; no timing comparison'
S='56d857a00d673b7aa3d4e8cd7f0aaa4a89d561fb';T='3a80f96e1a6064f2f223bc318471ef66af1eab33'
COREFIX_PARENT='3a9fa2fe910a89fbf304b1b8f59d4dc1662e2c98';COREFIX_PARENT_TREE='fff4625ef968e02563d24c526a54aa9a9713a681'
PREWORK_PARENT='23ea96504c4561413fe572e75bb7ab1cf56c7684';PREWORK_PARENT_TREE='dd0a9561757835153eae68bcc41bb49161b667a2'
P='a9b081a1a4b71d9c3b949dea5653acb16e088128';PT='0178604db080f87beba4f232c60cee9baa260557'
F='2b7d35ae5c75a69d64107ce5730e1b01c3680595';FT='281f556cfd2f3ff4bd26fe5af823fc5fca87bb12'
ST='96af507de625e97063c8cded22a85910e5db3c84';STT='c8649f4472764b8b8a93b32392b693271a5ebe7b'
B='1c937500c0a47107cddea98dbf7bafb86a2f3a6b';BT='05b8a6bf2f61db42254b8cb7415eeef635c61b64';PRODUCT='363e798a916b328c53b4e8d3e8c2282c876233ca'
PREFIX='tests/private_same_graph_baseline/';WORKFLOW='.github/workflows/same-graph-baseline-validation.yml';FIX=PREFIX+'same_graph_baseline.cpp';HELPER='tests-private/same_graph_baseline.cpp';TARGET='triplebit_same_graph_baseline'
LINEAGE_SHA='ba02ddac117017e14214103094bcf73a30c162369dcced2a160b25668fe36606'
SRC={
 'same_graph_baseline.cpp':('1a05c796bf65e59602c2319d90ba67138a71fa8b', 'f8848f46cc9c6bf6e1b44dcdd24f527bbc273b720dc2e120c9d539fb48ca1cec'),
 'model.py':('bb7aa68bc72fb49a19593bbda959292a03d8d92e','cdf59dcad7000e001e2abcf1a0267e60a2eaa0a7d0ed23ad28fb7da67e9065b5'),
 'inputs.json':('f93f9034e53945d28f7d9d1c3ead579c48d08bcf', '3d92c515d79d83623ced09c0e03ed7a15f90c630dbdd0c00d709b50968e8f703'),
 'qualify.py':('a711cc35cb941ac17e622fa6c09e7e7146bb1ae8', '4d347f50b78427a322c973e019d5459d5f5742fe10debcb14c836ff94bbd7f0e'),
 'same-graph-baseline-validation.yml':('150db101acf0c781111fc8b2c48323ac6fc61283', '6730e1ace3751dc33f7cc250f5afaa49ca3100074304d9c5fbe2706d0b996cb2'),
 'base-CMakeLists.txt':('a4f39904d18b6440218ca878c61f675043ad375c','aa0f262f684d3a4b1c7a7507f5f9868930d160101839397d640b4e3970e1fb21')}
OVERLAY={'frozen': '916c3d333c16ff98183c0624fe4ebbacae893893', 'main': 'ef5ca25e84a3a92bbd61bef927a2f70b4d3fcfa5'}
MACRO='-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1';CDIGEST='f5eda589b58c6ce004514773a1467e3937d53b45eacf85394d0fcc6a42349b5a'
CORE="""src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp
src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp
src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp
src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp
src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp""".split()
TUS=sorted(set(CORE)|{'tests/benchmark.cpp','tests/parallel_matrix.cpp','tests/benchmark_vectors.cpp','tests/benchmark_retrieval.cpp','tests/benchmark_eager_metadata_counts.cpp','src/cli/main.cpp',HELPER})
MODES={'main':'triplebit-same-graph-main','frozen-off':'triplebit-same-graph-frozen-off','frozen-on':'triplebit-same-graph-frozen-on'}
BASE_BINARY={'sha256': '748ba7d3c0d1553e460ed623a759dbfac96108cbd04790dedc289b7d3af918f7', 'size': 3065928}
BINARIES={'triplebit-same-graph-frozen-off': {'sha256': '748ba7d3c0d1553e460ed623a759dbfac96108cbd04790dedc289b7d3af918f7', 'size': 3065928}, 'triplebit-same-graph-frozen-on': {'sha256': '5605f9f5eee7ec7a1172848e97f38ad301f3cead8becdaebf147187ccfcce5fc', 'size': 3072360}, 'triplebit-same-graph-main': {'sha256': '748ba7d3c0d1553e460ed623a759dbfac96108cbd04790dedc289b7d3af918f7', 'size': 3065928}}
MANIFEST_SHA='c78aeff8fba730c78fa52ba21ecf486365019890e9812947cc20f12687d2eb50';SUMS_SHA='fec492bf89115bda5d39cc57015817d3c606f41bffff61062a135aa649b38ad8'
ZIP_SHA='eb97b232cc795a0bda91fbe62466cc8a6520e9636939a99611a413d170266753';ZIP_SIZE=3782259
ART_ID=18205748548;ART_NAME='same-graph-one-owner-prework-corefix-build-'+S
DEDICATED_RUN=52668169318;DEDICATED_JOB=162992653416;ORDINARY_RUN=52668169312
JOBS={'build (ubuntu-latest)': 162992653858, 'build (macos-latest)': 162992653761, 'container': 162992654061, 'sanitizer': 162992653500};RELEASE=162992656385

def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def rows(d):return [[n,m,b] for n,(m,b) in d.items()]
def validate_source(root):
    source=root/'source';p=g.unique_json(g.read_regular(root/'lineage.json',g.MIB,LINEAGE_SHA))
    expected=[(B,BT,'e3ef5a175ad26ccf7055786702ad9e749aca8d8c',1489,1489),(ST,STT,B,1498,12),(F,FT,ST,1498,4),(P,PT,F,1503,5),(PREWORK_PARENT,PREWORK_PARENT_TREE,P,1503,4),(COREFIX_PARENT,COREFIX_PARENT_TREE,PREWORK_PARENT,1503,4),(S,T,COREFIX_PARENT,1503,3)]
    need(set(p)=={'kind','commits'} and p['kind']=='samegraph-prework-actual-cumulative-tree-proof-v1' and len(p['commits'])==7,'exact acquired lineage inventory')
    trees={};cur={}
    for c,(commit,t,parent,count,delta_count) in zip(p['commits'],expected):
        need(set(c)=={'commit','tree','parents','count','changes','deletions'} and c['commit']==commit and c['tree']==t and c['parents']==[parent] and c['count']==count and len(c['changes'])==delta_count and c['deletions']==[],'exact remote tree lineage')
        changed={}
        for row in c['changes']:
            need(isinstance(row,list) and len(row)==3 and row[0] not in changed and row[1] in ('100644','100755') and g.shape(row[2],40),'exact change leaf')
            n,m,b=row;need(cur.get(n)!=(m,b),'actual distinct delta');changed[n]=(m,b)
        cur={**cur,**changed};h,e=g.tree_hash(rows(cur))
        need(h==t and len(e)==count,'reconstructed authenticated tree SHA/count')
        trees[commit]=cur
    base,stage,frozen,prev,previous_head,failed_head,head=[trees[k] for k in (B,ST,F,P,PREWORK_PARENT,COREFIX_PARENT,S)]
    def delta(a,b):return {k for k in set(a)|set(b) if a.get(k)!=b.get(k)}
    five={WORKFLOW,PREFIX+'inputs.json',PREFIX+'model.py',PREFIX+'qualify.py',FIX};four=five-{PREFIX+'model.py'}
    need(delta(stage,frozen)=={'.github/workflows/frozen-dictionary-validation.yml','tests/private_frozen_dictionary/inputs.json','tests/private_frozen_dictionary/qualify.py','tests/private_frozen_dictionary/model_test.py'},'qualified frozen correction only')
    need(delta(frozen,prev)==five and all(n not in frozen for n in five) and delta(prev,previous_head)==four and delta(previous_head,failed_head)==four and delta(failed_head,head)==four-{FIX} and failed_head[FIX]==head[FIX] and delta(frozen,head)==five,'exact baseline fixture-only additions and correction')
    for name,(git,sha) in SRC.items():
        raw=g.read_regular(source/name,g.MIB,sha);need(blob(raw)==git,'exact source source blob')
        if name=='base-CMakeLists.txt':need(base['CMakeLists.txt']==('100644',git),'base CMake leaf')
        else:need(head[WORKFLOW if name.endswith('.yml') else PREFIX+name]==('100644',git),'actual corrected source leaf '+name)
    m=g.unique_json(g.read_regular(source/'inputs.json',g.MIB,SRC['inputs.json'][1]))
    need(m['base']==B and m['base_tree']==BT and m['parent']==F and m['parent_tree']==FT and m['forward_parent']==P and m['forward_parent_tree']==PT and m['validation_leaves']==1503 and m['branch']=='refs/heads/validation/same-graph-prework-corefix-20261230' and m['prework_parent']==PREWORK_PARENT and m['prework_parent_tree']==PREWORK_PARENT_TREE and m['corefix_parent']==COREFIX_PARENT and m['corefix_parent_tree']==COREFIX_PARENT_TREE and set(m['corefix_changes'])==four-{FIX},'exact manifest lineage')
    need(set(m['prework_changes'])==four and m['original_fixture_sha256']=='900e09a712b26cb2f8107070fee74c669540b7eea72875483376d75dc9e2b4d7' and m['prework_barrier']=={'grant_hex': '47', 'marker_hex': '53475f574f524b4c4f41445f52454144595f56310a', 'protocol': 'samegraph-main-entry-grant-eof-v1', 'require_eof': True},'exact prework protocol source manifest')
    need(set(m['changes'])==five and set(m['forward_changes'])==four and set(m['files'])==five-{WORKFLOW,PREFIX+'inputs.json'},'exact fixture-only path scope')
    for n,v in m['files'].items():need(head[n]==(v['mode'],v['blob']),'manifest exact physical leaf')
    product_paths={'src/storage/graph.hpp','src/storage/storage.cpp','src/storage/snapshot.cpp'}
    need(set(m['frozen_product_files'])==product_paths and all(head[n]==frozen[n]==(v['mode'],v['blob']) for n,v in m['frozen_product_files'].items()),'qualified frozen product exact')
    product={**base,**{n:frozen[n] for n in product_paths}}
    need(g.tree_hash(rows(product))[0]==m['frozen_product_tree']==PRODUCT,'exact frozen product-only tree')
    cm=g.read_regular(source/'base-CMakeLists.txt',g.MIB,SRC['base-CMakeLists.txt'][1])
    overlay={'CMakeLists.txt':('100644',blob(cm+m['fragment'].encode())),HELPER:head[FIX]}
    need({'main':g.tree_hash(rows(base|overlay))[0],'frozen':g.tree_hash(rows(product|overlay))[0]}==m['overlay_trees']==OVERLAY,'exact same fixture and distinct source overlays')
    return m
def load_model(root,shape):
    need(shape in ('below','above'),'exact shape')
    p=root/'source/model.py';raw=g.read_regular(p,g.MIB,SRC['model.py'][1]);old=sys.argv
    # Execute only the exact authenticated pure Python fixture model functions,
    # not its __main__ path and never the compiled native helper.
    m=type(sys)('pinned_samegraph_static_model');m.__file__=str(p)
    try:
        sys.argv=[str(p),shape];exec(compile(raw,str(p),'exec'),m.__dict__)
    finally:sys.argv=old
    return m
def fixture_check(m,inp,shape):
    s=inp['shapes'][shape]
    need(m.SEED==s['rows'] and m.SLOTS==s['dictionary_slots_model'] and m.SEEDS==s['seeds'] and max(map(len,m.seed))==s['seed_max_bytes'] and max(m.charge(x,m.rows[i*64:(i+1)*64]) for i,x in enumerate(m.seed))==s['max_parser_charge_model'],'exact independent shape and parser charge')
    need(g.sha('\n'.join('\t'.join(r) for r in m.rows).encode())==s['seed_order_sha256'] and m.oracle([])==s['full_rdf_sha256'] and (m.SLOTS>=16384)==s['frozen_admitted_model'],'exact initial RDF, order and threshold model')
def check_artifact(directory,inp):
    need(directory.is_dir() and not directory.is_symlink() and {x.name for x in directory.iterdir()}=={'artifact.zip','manifest.json','SHA256SUMS',*BINARIES},'exact artifact inventory')
    files={n:g.read_regular(directory/n,16*g.MIB,v['sha256']) for n,v in BINARIES.items()}
    need(all(len(files[n])==v['size'] and files[n][:6]==b'\x7fELF\x02\x01' and files[n][18:20]==b'>\0' for n,v in BINARIES.items()) and files[MODES['main']]==files[MODES['frozen-off']],'actual exact x86_64 binaries; main and OFF bytes identical')
    files['manifest.json']=g.read_regular(directory/'manifest.json',g.MIB,MANIFEST_SHA);files['SHA256SUMS']=g.read_regular(directory/'SHA256SUMS',4096,SUMS_SHA)
    zraw=g.read_regular(directory/'artifact.zip',32*g.MIB,ZIP_SHA);need(len(zraw)==ZIP_SIZE,'exact provider ZIP size')
    with zipfile.ZipFile(io.BytesIO(zraw)) as z:
        need(len(z.infolist())==5 and set(z.namelist())==set(files),'exact five flat ZIP members')
        for i in z.infolist():need(not i.is_dir() and not i.flag_bits&1 and not stat.S_ISLNK(i.external_attr>>16) and 0<i.file_size<=16*g.MIB and i.file_size==len(files[i.filename]) and z.read(i)==files[i.filename],'safe exact ZIP bytes')
    expected_sums={f'{g.sha(files[n])}  {n}' for n in files if n!='SHA256SUMS'}
    lines=files['SHA256SUMS'].decode('ascii').splitlines();need(len(lines)==4 and set(lines)==expected_sums and files['SHA256SUMS'].endswith(b'\n'),'exact checksums')
    m=g.unique_json(files['manifest.json'])
    req={'kind':'same-graph-one-owner-prework-build-only-v1','prework_parent':PREWORK_PARENT,'prework_parent_tree':PREWORK_PARENT_TREE,'corefix_parent':COREFIX_PARENT,'corefix_parent_tree':COREFIX_PARENT_TREE,'qualified_prior_core_manifest_sha256':inp['qualified_prior_core_manifest_sha256'],'qualified_prior_core_changed_tus':inp['qualified_prior_core_changed_tus'],'original_fixture_sha256':inp['original_fixture_sha256'],'prework_barrier':inp['prework_barrier'],'source':S,'tree':T,'parent':P,'parent_tree':PT,'qualified_frozen_ancestor':F,'qualified_frozen_ancestor_tree':FT,'base':B,'base_tree':BT,'frozen_product_tree':PRODUCT,'input_sha256':SRC['inputs.json'][1],'fixture_sha256':SRC['same_graph_baseline.cpp'][1],'model_sha256':SRC['model.py'][1],'shapes':inp['shapes'],'compiler':inp['compiler'],'configured_tus':28,'built_core_tus':21,'main_product_distinct':True,'frozen_pair_same_source_macro_only':True,'same_normalized_compile_and_link_recipe':True,'native_workload_executed':False,'performance_benchmark_executed':False,'functional_native_pass':False}
    need(set(m)==set(req)|{'modes','files'} and all(type(m[k])==type(v) and m[k]==v for k,v in req.items()),'exact actual build-only manifest')
    need(m['files']==BINARIES and set(m['modes'])==set(MODES),'actual modes/binary pins')
    normalized=[]
    for mode,x in m['modes'].items():
        need(set(x)=={'core_sha256','core_members','helper_object_sha256','repo_dependencies','core_objects','actual_link_tokens','normalized_link_tokens','normalized_compile_sha256','normalized_link_sha256','configured_tus','source_tree'},'exact core/fixture proof')
        need(x['source_tree']==OVERLAY['main' if mode=='main' else 'frozen'] and x['configured_tus']==TUS and len(TUS)==28,'exact mode source/TUs')
        need(x['core_members']==[pathlib.Path(n).name+'.o' for n in CORE] and set(x['core_objects'])==set(CORE) and all(g.shape(h) for h in x['core_objects'].values()) and all(g.shape(x[k]) for k in ('core_sha256','helper_object_sha256','normalized_compile_sha256','normalized_link_sha256')),'exact 21 core object identities')
        need(set(x['repo_dependencies'])=={HELPER,'src/storage/memory_generation.hpp','src/storage/memory_session.hpp','include/triplebit.hpp'},'exact helper dependencies')
        ts=x['actual_link_tokens'];hits=[t for t in ts if 'TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY' in t];need(hits==([MACRO] if mode=='frozen-on' else []),'exact macro-only link mode')
        obj='CMakeFiles/'+TARGET+'.dir/'+HELPER+'.o';need(ts[0]=='/usr/bin/g++' and ts.count(obj)==1 and [t for t in ts if t.endswith('.o')]==[obj] and ts.count('libtriplebit_core.a')==1 and ts.count('-o')==1 and ts[ts.index('-o')+1]==TARGET and all(t in ts for t in ('-O3','-DNDEBUG')),'exact linked object/archive/driver')
        nt=[t for t in ts if t!=MACRO];need(nt==x['normalized_link_tokens'] and g.sha(g.canon(nt))==x['normalized_link_sha256'] and x['normalized_compile_sha256']==CDIGEST,'exact normalized build proof')
        normalized.append((x['normalized_compile_sha256'],x['normalized_link_sha256'],nt))
    need(normalized[0]==normalized[1]==normalized[2],'same recipe; distinguish source-distinct main and same-source frozen pair')
    need({x['helper_object_sha256'] for x in m['modes'].values()}=={'f0c24c890464daa2c45b60608bf933f33909a0edf5fea9444984f7b58ac4f038'},'exact actual reviewed new helper object')
    off,on=m['modes']['frozen-off']['core_objects'],m['modes']['frozen-on']['core_objects']
    need(inp['qualified_prior_core_manifest_sha256']=='22717f37e5982fe0b810714e305f2e2538355ef4d16a729a37e20b7bc1a6bbab' and inp['qualified_prior_core_objects']=={'frozen-off': {'src/query/algebra.cpp': '645d3c12726e16488b08c0d55c6b83ff4e433f62d126bafed665854a1ea7ad71', 'src/query/execution.cpp': '49c956607f50199409807abf2219ae58df5fb3c703b358e4dc8b36ed64616645', 'src/query/explore.cpp': 'd1609d88c37fe4f75e2fb4cba9906e5a7694c1a59eea21a4ac9b8a4443f2d38d', 'src/query/parallel/parallel_scan.cpp': '89b1798cbcea9071e6a99bee7a0fd639456f3033d17c0f70351ab22002c39a5d', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': 'd72764ca1b11c19a06a6e55494355db0cd2d745b9b73290d85e054912aa1fc57', 'src/storage/snapshot.cpp': 'a9b71dc210da3f6f9ef18c93c8fafe0bebcbe8c3e5faf244f559c7a808ec57f4', 'src/storage/storage.cpp': 'b9ec507a6d173f8b7468b94e04ec935b572b463e790cc059c9ee77acc6f90970', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}, 'frozen-on': {'src/query/algebra.cpp': '6ce53e915cc619f7c35262b22ff8a9a9381927f349178d2b1ae22d3aeeb89005', 'src/query/execution.cpp': 'd5ee383c879c65fe9444a98840df1e25db62de4e79877fd9b8ddd762db875c5d', 'src/query/explore.cpp': '88bfe25fc4b1e93ac39a1c805e401af6cd89666af8be07f9569025a0f86cf63d', 'src/query/parallel/parallel_scan.cpp': 'ddfa46133d8341c63dcbf0d9ccf89c6e10a6b6b2485bcc890618eb2ff179ef68', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': '7ccae4fa907ad69ae882f1a0ede5332cf48bb1467a4f73a2c620eed55ad63324', 'src/storage/snapshot.cpp': '4ecb2e987ee086d48bc7a3bb4b38fd5c61f5042968fa4ed89276ce221002c96b', 'src/storage/storage.cpp': 'a878a5bd7a32704829a8238e4d1262d8b19b8d45b6eb6d40d9483b1f04448cec', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}, 'main': {'src/query/algebra.cpp': '645d3c12726e16488b08c0d55c6b83ff4e433f62d126bafed665854a1ea7ad71', 'src/query/execution.cpp': '49c956607f50199409807abf2219ae58df5fb3c703b358e4dc8b36ed64616645', 'src/query/explore.cpp': 'd1609d88c37fe4f75e2fb4cba9906e5a7694c1a59eea21a4ac9b8a4443f2d38d', 'src/query/parallel/parallel_scan.cpp': '89b1798cbcea9071e6a99bee7a0fd639456f3033d17c0f70351ab22002c39a5d', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': 'd72764ca1b11c19a06a6e55494355db0cd2d745b9b73290d85e054912aa1fc57', 'src/storage/snapshot.cpp': 'a9b71dc210da3f6f9ef18c93c8fafe0bebcbe8c3e5faf244f559c7a808ec57f4', 'src/storage/storage.cpp': 'b9ec507a6d173f8b7468b94e04ec935b572b463e790cc059c9ee77acc6f90970', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}} and {k:x['core_objects'] for k,x in m['modes'].items()}==inp['qualified_prior_core_objects'] and m['modes']['main']['core_objects']==off and sorted(k for k in off if off[k]!=on[k])==inp['qualified_prior_core_changed_tus']==['src/query/algebra.cpp', 'src/query/execution.cpp', 'src/query/explore.cpp', 'src/query/parallel/parallel_scan.cpp', 'src/storage/scan.cpp', 'src/storage/snapshot.cpp', 'src/storage/storage.cpp'],'all exact prior 63 core object identities and seven macro affected TUs')
    return m
def number(s,maximum=2**63-1):
    need(type(s) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',s) is not None,'canonical numeric receipt')
    v=int(s);need(v<=maximum,'bounded numeric receipt');return v
def canonical_lines(stdout,stderr):
    need(not stderr and 0<len(stdout)<=g.OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,'bounded canonical stdout, empty stderr')
    ls=stdout.decode('ascii').splitlines()
    need(all(l and l==l.strip() and '  ' not in l for l in ls),'canonical receipt separators')
    for l in ls:
        for x in l.split(' '):
            if x[0].isdigit() or x[0] in '+-':number(x)
    return ls

def controls(m,stdout,stderr=b''):
    ls=canonical_lines(stdout,stderr);need(len(ls)==7,'exact control receipt inventory')
    expected=[('retention_busy',m.SEEDS+2),('writer_busy',m.SEEDS+2),('stale',m.SEEDS+1),('cancelled',m.SEEDS+2),('input_busy',1),('triple_busy',1)]
    raw=[]
    for l,(kind,rev) in zip(ls,expected):
        x=l.split(' ');need(len(x)==4 and x[:3]==['CONTROL',kind,str(rev)] and number(x[3])>0,'exact actual typed control/version')
        raw.append({'kind':kind,'expected_revision':rev,'api_ns':number(x[3])})
    need(ls[-1]=='PASS CONTROLS retention writer_busy stale cancelled staged_abort input_budget triple_budget old/new exact','exact native control proof')
    return {'verified':True,'control_outcomes':[k for k,_ in expected],'control_receipts':raw,'performance_claim_allowed':False}

def grid(m,n,stdout,stderr=b''):
    ls=canonical_lines(stdout,stderr);need(n in (1,2,4,8) and len(ls)==514,'exact 512 offered + GRID/PASS')
    need(all(l.startswith('OFFER ') for l in ls[:512]) and ls[512].startswith('GRID ') and ls[513].startswith('PASS GRID '),'exact ordered receipt inventory')
    r=m.verify_grid('\n'.join(ls),n)
    samples=[number(l.split(' ')[6]) for l in ls[:512]];wall=r['raw_wall_ns']
    need(0<wall<int(g.DEADLINE*1e9) and min(samples)>0 and max(samples)<=wall and sum(samples)<=n*wall and all(sum(samples[j::n])<=wall for j in range(n)),'exact wall-time accounting')
    rows=[]
    for l in ls[:512]:
        x=l.split(' ');rows.append({'id':number(x[2]),'scope':number(x[3]),'expected_revision':number(x[4]),'status':x[5],'api_ns':number(x[6]),'receipt':list(map(number,x[7:])) if len(x)==11 else None})
    r.update(verified=True,offered_per_s=512e9/wall,accepted_per_s=r['counts']['accepted']*1e9/wall,raw_attempts=rows)
    return r

def equal_work(m,n,stdout,ids,stderr=b''):
    need(n in (1,2,4,8) and len(ids)==512//n and len(set(ids))==len(ids) and all(type(i) is int and 0<=i<512 for i in ids),'exact accepted ID script')
    ls=canonical_lines(stdout,stderr);need(len(ls)==len(ids)+1,'exact serial replay receipt inventory')
    samples=[];rows=[]
    for r,(i,l) in enumerate(zip(ids,ls)):
        x=l.split(' ');need(len(x)==11 and x[0]=='OFFER' and list(map(number,x[1:5]))==[1,i,i%8,m.SEEDS+r] and x[5]=='accepted' and number(x[6])>0,'exact serial ordered accepted receipt')
        need(list(map(number,x[7:]))==[m.SEEDS+r,m.SEEDS+r+1,1,1],'exact accepted version/ACK')
        samples.append(number(x[6]));rows.append({'id':i,'scope':i%8,'expected_revision':m.SEEDS+r,'status':'accepted','api_ns':samples[-1],'receipt':list(map(number,x[7:]))})
    x=ls[-1].split(' ');need(len(x)==3 and x[0]=='EQUAL_WORK' and number(x[1])==len(ids),'native exact serial oracle marker')
    wall=number(x[2]);need(0<wall<int(g.DEADLINE*1e9) and sum(samples)<=wall,'serial wall accounting')
    return {'verified':True,'accepted_ids':list(ids),'accepted':len(ids),'expected_final_bag_sha256':m.oracle(ids),'all_successful_api':m.stats(samples),'wall_ns':wall,'accepted_per_s':len(ids)*1e9/wall,'raw_attempts':rows,'performance_claim_allowed':False}
def typed_grid_failure(stdout,stderr,m,n):
    """Optional root-side diagnostic only. A partial/error log can NEVER PASS.
    Actual fixture returns 1 on HOLD; recovery driver may not call this helper.
    """
    try:
        need(n in (1,2,4,8) and len(stdout)<=g.OUTPUT_MAX and 0<len(stderr)<=g.OUTPUT_MAX and stderr.startswith(b'HOLD ') and stderr.endswith(b'\n') and stderr.count(b'\n')==1,'exact typed fixture HOLD')
        ls=stdout.decode('ascii').splitlines();need(0<len(ls)<=513,'bounded partial frame count')
        counts={};ids=[];receipts=0
        for i,l in enumerate(ls):
            x=l.split(' ')
            if i==512:
                need(len(x)==5 and x[0]=='GRID' and list(map(number,x[1:3]))==[n,512] and number(x[4])>0,'exact partial GRID header')
                need(number(x[3])==counts.get('accepted',0),'accepted partial denominator');continue
            need(len(x) in (7,11) and x[0]=='OFFER' and list(map(number,x[1:4]))==[n,i,i%8] and number(x[4])>=m.SEEDS and number(x[6])>0,'canonical partial offer')
            status=x[5];need(status in ('accepted','writer_busy','stale','retention_busy','input_busy','triple_busy','cancelled','oom','other','none'),'exact source outcome')
            counts[status]=counts.get(status,0)+1
            if status=='accepted':need(len(x)==11 and list(map(number,x[7:]))==[number(x[4]),number(x[4])+1,1,1],'typed partial accepted receipt');ids.append(i);receipts+=1
            else:need(len(x)==7,'no refusal receipt')
        return {'partial_only':True,'exact_work':False,'recorded_offers':min(len(ls),512),'status_counts':counts,'accepted_ids':ids,'typed_receipts':receipts,'native_error':stderr.decode('ascii').strip()}
    except (ValueError,UnicodeError,g.Hold):return None

def verify_reviewed_plan():
    import benign_probe as bp
    code=pathlib.Path(__file__).resolve().parent
    digest=os.environ.get('TRIPLEBIT_CI_SG_REVIEWED_PLAN_SHA256','')
    need(g.shape(digest) and os.statvfs(code).f_flag&os.ST_RDONLY,'externally reviewed immutable samegraph plan source')
    raw=g.read_regular(code/'reviewed-plan.json',g.MIB,digest);x=g.unique_json(raw)
    req={'kind':'samegraph-prework-corefix-runtime-reviewed-plan-v1','authorization_ref':'independent-linux-ci-samegraph-prework-corefix-n4-n8-v1','source':S,'tree':T,'artifact':{'artifact_id':ART_ID,'zip_sha256':ZIP_SHA,'zip_size':ZIP_SIZE,'manifest_sha256':MANIFEST_SHA,'checksums_sha256':SUMS_SHA},'dedicated_run_id':DEDICATED_RUN,'dedicated_job_id':DEDICATED_JOB,'ordinary_run_id':ORDINARY_RUN,'ordinary_ci_verified':True,'ordinary_sha256':ORDINARY_SHA,'same_job_sg_standalone_required':True,'prior_harmless_gate':{'run_id':52668475350,'job_id':162993665462,'artifact_id':18206681837,'zip_sha256':'fe541946acfcedba7a626922527bff5fe429612f0f5a60f0a22b114c7580ded3','observed_sha256':'72b010c29f7cefa97ce8ceeb6511c44b4b2ebbb59736e737553bffd67ced24ec'},'benign_build_artifact':18205038239,'protocol':h.PREWORK_PROTOCOL,'allocator':DIAG_ALLOCATOR,'schedule':['above-controls-n1-frozen-off','above-controls-n1-frozen-on','above-grid-n4-frozen-off','above-grid-n4-frozen-on','above-grid-n8-frozen-off-after-both-N4-pass','above-grid-n8-frozen-on-after-both-N4-pass'],'synthetic_only':True,'no_main_release':True,'native_authorized':True,'comparison_allowed':False,'limits':bp.LIMITS,'first_attempt_only':True,'scope':DIAG_SCOPE}
    need(x==req,'exact independently reviewed immutable actual six-arm conditional plan')
    return digest

def verify_ordinary_pin(path,digest):
    need(digest==ORDINARY_SHA,'exact independently acquired actual CI proof SHA')
    x=g.unique_json(g.read_regular(path,g.MIB,digest))
    expected={'kind':'samegraph-actual-ordinary-ci-green-v1','run_id':ORDINARY_RUN,'attempt':1,'head':S,'tree':T,'branch':'validation/same-graph-prework-corefix-20261230','event':'push','conclusion':'success','dedicated_run_id':DEDICATED_RUN,'dedicated_jobs':{'build-only':{'id':DEDICATED_JOB,'conclusion':'success'}},'artifact':{'id':ART_ID,'name':ART_NAME,'zip_size':ZIP_SIZE,'zip_sha256':ZIP_SHA,'manifest_sha256':MANIFEST_SHA,'checksums_sha256':SUMS_SHA}}
    need(set(x)==set(expected)|{'jobs'} and all(x[k]==v for k,v in expected.items()),'exact observed ordinary and dedicated identity/artifact')
    jobs=x['jobs'];need(all(jobs.get(k)=={'id':v,'conclusion':'success'} for k,v in JOBS.items()) and jobs.get('release-artifacts')=={'id':RELEASE,'conclusion':'skipped'} and jobs.get('publish-release')=={'id':163003470586,'conclusion':'skipped'} and set(jobs)==set(JOBS)|{'release-artifacts','publish-release'},'actual all four applicable ordinary jobs terminal success')
    return x

def verify_exit_race_terminal(disk):
    # Explicit v3 evidence: old recovered terminals lack bounded-wait fields and must not
    # be admitted. A regular normal exit is allowed only with explicit null;
    # a recovered proc-exe disappearance requires the exact guarded evidence.
    need(type(disk) is dict and disk.get('exit_readiness_revision')=='pidfd-single-bounded-wait-v3' and 'exit_race' in disk and 'failure_oserror' in disk and 'cleanup_oserrors' in disk,'explicit current v3 terminal exit/error evidence')
    need(disk['failure_oserror'] is None and disk['cleanup_oserrors']==[],'no OS failure/cleanup error on successful terminal')
    need(disk.get('failure') is None and disk.get('phase')=='pass' and type(disk.get('exitcode')) is int and disk['exitcode']==0 and disk.get('child_reaped') is True and disk.get('remaining_owned_children')==[] and disk.get('cleanup_errors')==[],'actual successful terminal and exact cleanup')
    need(0<disk['elapsed_s']<g.DEADLINE and 0<disk['peak_aggregate_rss']<=g.RSS_MAX and disk['workspace_free_min']>=g.WORK_MIN and disk['tmp_free_min']>=g.TMP_MIN and 0<=disk['scratch_peak']<=g.SCRATCH_MAX,'exact final unchanged resource caps and deadline')
    need(g.exit_race_terminal(disk) is True,'strict current guard normal-exit-race proof')
    race=disk['exit_race']
    if race is not None:
        expected={'exception','identity_before_missing','phase','pidfd_number','pidfd_fdinfo','pidfd_poll_events','pidfd_initial_poll_events','pidfd_wait_reason','pidfd_wait_ms','pidfd_wait_start_elapsed_s','pidfd_wait_elapsed_s','pidfd_fdinfo_before_wait','pidfd_fdinfo_after_ready','waited_pid','wait_status','remaining_owned_children','drained_eof','stdout_sha256','stderr_sha256','status_sha256','stdout_bytes','stderr_bytes','post_reap_sample','complete'}
        need(type(race) is dict and set(race)==expected and race['complete'] is True and race['identity_before_missing']==disk['positive_exec']['identity']==disk['positive_preexec']['identity'],'actual complete race proof bound to previously proven exec identity')
        ident=race['identity_before_missing'];pid=ident['pid'];fd=race['pidfd_number']
        need(type(pid) is int and pid>0 and type(fd) is int and fd>=0 and race['phase']=='executed' and race['exception']=={'errno':2,'path':f'/proc/{pid}/exe','type':'FileNotFoundError'},'exact post-positive-exec exe ENOENT on owned pid')
        need(disk['positive_exec']['pidfd_positive'] is True and disk['positive_exec']['exec_status_eof'] is True and disk['positive_preexec']['pidfd_positive'] is True,'positive earlier PIDFD and exec proof still required')
        fdinfo=race['pidfd_fdinfo'];need(type(fdinfo) is str and 0<len(fdinfo.encode('ascii'))<=65536,'bounded actual pidfd fdinfo')
        pid_rows=[x.split() for x in fdinfo.splitlines() if x.startswith('Pid:')]
        need(pid_rows==[['Pid:',str(pid)]] and race['pidfd_poll_events']==[[fd,1]] and all(type(v) is int for v in race['pidfd_poll_events'][0]),'same readable PIDFD identity, exact POLLIN event')
        # No relaxation of live PIDFD checks. Only the terminal owned-exe ENOENT
        # path may record either already-ready or one bounded <=50 ms wait,
        # retaining the same raw fdinfo before/after; no workload resumes.
        initial=race['pidfd_initial_poll_events'];reason=race['pidfd_wait_reason'];ms=race['pidfd_wait_ms'];start=race['pidfd_wait_start_elapsed_s'];spent=race['pidfd_wait_elapsed_s']
        need(type(initial) is list and initial in ([],[[fd,1]]) and all(type(row) is list and all(type(v) is int for v in row) for row in initial) and race['pidfd_fdinfo_after_ready']==fdinfo and type(ms) is int and type(spent) in (int,float) and math.isfinite(spent),'exact initial/final same-PIDFD readiness proof')
        if initial==[[fd,1]]:
            need(reason=='immediate-ready' and ms==0 and start is None and spent==0 and race['pidfd_fdinfo_before_wait'] is None,'exact immediate-ready zero-wait path')
        else:
            need(reason=='exe-enoent-before-pidfd-ready' and race['pidfd_fdinfo_before_wait']==fdinfo and type(start) in (int,float) and math.isfinite(start) and 0<=start<g.DEADLINE-g.CLEANUP_RESERVE,'exact single bounded-wait precondition within resource deadline')
            need(ms==min(50,math.floor((g.DEADLINE-g.CLEANUP_RESERVE-start)*1000)) and 1<=ms<=50 and 0<spent<=ms/1000 and start+spent<g.DEADLINE-g.CLEANUP_RESERVE,'exact one <=50 ms PIDFD readiness wait, never consumes cleanup reserve')

        need(type(race['waited_pid']) is int and race['waited_pid']==pid and type(race['wait_status']) is int and race['wait_status']==0 and race['remaining_owned_children']==[] and race['drained_eof']==['status','stderr','stdout'],'exact same child waitpid zero, no owned descendants, complete output EOF')
        need(race['stdout_sha256']==disk['stdout_sha256'] and race['stderr_sha256']==disk['stderr_sha256'] and race['status_sha256']==disk['gate_status_sha256']==g.sha(b'') and race['stdout_bytes']==disk['stdout_bytes'] and race['stderr_bytes']==disk['stderr_bytes'] and all(type(race[k]) is int and race[k]>=0 for k in ('stdout_bytes','stderr_bytes')) and race['stdout_bytes']+race['stderr_bytes']<=g.OUTPUT_MAX,'exact drained output hashes and byte counts bound to terminal')
        ps=race['post_reap_sample'];need(type(ps) is dict and set(ps)=={'elapsed_s','rss','workspace','tmp','scratch'},'exact post-reap sample inventory')
        need(type(ps['elapsed_s']) in (float,int) and math.isfinite(ps['elapsed_s']) and 0<=ps['elapsed_s']<g.DEADLINE-g.CLEANUP_RESERVE and ps['elapsed_s']<=disk['elapsed_s']<g.DEADLINE and all(type(ps[k]) is int for k in ('rss','workspace','tmp','scratch')) and 0<ps['rss']<=disk['peak_aggregate_rss']<=g.RSS_MAX and ps['workspace']>=disk['workspace_free_min']>=g.WORK_MIN and ps['tmp']>=disk['tmp_free_min']>=g.TMP_MIN and 0<=ps['scratch']<=disk['scratch_peak']<=g.SCRATCH_MAX,'exact post-reap resource check and reserve retained')
        need(start is None or start+spent<=ps['elapsed_s'],'bounded wait ends before actual post-reap sample')
    return True

def body_only(raw,stderr=b''):
    need(type(raw) is bytes and type(stderr) is bytes and raw.startswith(h.PREWORK_READY) and raw.count(h.PREWORK_READY)==1 and 0<len(raw)-len(h.PREWORK_READY) and len(raw)+len(stderr)<=g.OUTPUT_MAX,'exact one SG marker and bounded native body')
    return raw[len(h.PREWORK_READY):]

def empty_capture(path):
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        b=os.fstat(fd);need(stat.S_ISREG(b.st_mode) and b.st_size==0 and os.read(fd,1)==b'','exact empty capture')
        c=os.fstat(fd);need((b.st_dev,b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns)==(c.st_dev,c.st_ino,c.st_size,c.st_mtime_ns,c.st_ctime_ns),'stable capture')
    finally:os.close(fd)
    return b''

def prior_arm(path,attestation,attestation_sha,mode,shape,kind,n,ordinary_sha,approval_sha):
    # The replacement guard's disk marker is deliberately NOT standalone PASS.
    # Require independently saved actual root observation of normal run_arm
    # returned PASS and exact marker/terminal/receipt readback. No made-up PASS.
    need(g.shape(attestation_sha),'root authenticated prior completion attestation SHA')
    a=g.unique_json(g.read_regular(attestation,g.MIB,attestation_sha))
    need(set(a)=={'kind','returned_pass_observed','terminal_sha256','completion_sha256','stdout_sha256','stderr_sha256','source','mode','shape','workload','n','ordinary_sha256','approval_sha256','allocator','diagnostic_schedule'} and a['kind']=='samegraph-prework-single-arena-ci-observed-completion-v1' and a['returned_pass_observed'] is True and a['source']==S and a['mode']==mode and a['shape']==shape and a['workload']==kind and a['n']==n and a['ordinary_sha256']==ordinary_sha and a['approval_sha256']==approval_sha and a['allocator']==DIAG_ALLOCATOR and a['diagnostic_schedule']==DIAG_SCHEDULE,'exact distinct single-arena CI completion attestation')
    t=g.unique_json(g.read_regular(path/'terminal.json',g.MIB,a['terminal_sha256']));marker=g.unique_json(g.read_regular(path/'completion.json',4096,a['completion_sha256']))
    need(marker=={'kind':'new-guard-completion-candidate-v1','terminal_sha256':a['terminal_sha256'],'completion_candidate':True},'exact candidate marker')
    need(t['kind']=='new-guard-recovery-candidate-v1' and t['original_guard_recovered'] is False and t['final_event']=='PASS_PENDING_COMPLETION_MARKER' and t['phase']=='pass' and t['failure'] is None and t['exitcode']==0 and t['child_reaped'] is True and t['remaining_owned_children']==[] and t['cleanup_errors']==[] and t['positive_preexec'] and t['positive_exec'] and len(t['quiet_cpu_samples'])==5 and all(0<=v<=25 for v in t['quiet_cpu_samples']) and t['elapsed_s']<g.DEADLINE,'exact positive prior arm gate evidence')
    need(verify_exit_race_terminal(t),'explicit exact normal-exit proof for prior control or accepted-work anchor')
    raw=g.read_regular(path/'native.stdout',g.OUTPUT_MAX,a['stdout_sha256'])
    # Empty stderr is expected; read_regular rejects zero bytes by design.
    ep=path/'native.stderr';fd=os.open(ep,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);need(stat.S_ISREG(st.st_mode) and st.st_size==0 and os.read(fd,1)==b'','exact empty regular stderr')
        after=os.fstat(fd);need((st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'stable empty stderr')
    finally:os.close(fd)
    need(h.prework_terminal(t,raw,b'',empty_capture(path/'gate-status.partial')) is True,'independent complete prior SG live prework grant proof')
    need(a['stderr_sha256']==g.sha(b'') and t['stdout_sha256']==a['stdout_sha256'] and t['stderr_sha256']==a['stderr_sha256'],'exact raw receipt hashes')
    need(t['result']['verified'] is True and t['result']['source']==S and t['result']['tree']==T and t['result']['manifest_sha256']==MANIFEST_SHA and t['result']['mode']==mode and t['result']['shape']==shape and t['result']['kind']==kind and t['result']['n']==n and t['result']['ordinary_sha256']==ordinary_sha and t['result']['approval_sha256']==approval_sha and t['result']['stdout_sha256']==a['stdout_sha256'] and t['result']['stderr_sha256']==a['stderr_sha256'] and t['result']['allocator']==DIAG_ALLOCATOR and t['result']['diagnostic_schedule']==DIAG_SCHEDULE,'exact verified prior result context')
    body=body_only(raw);need(t['result']['body_sha256']==g.sha(body) and t['result']['prework_marker_sha256']==g.sha(h.PREWORK_READY),'exact raw/body marker binding')
    return body,t['result']

class Adapter:
    prework_protocol=h.PREWORK_PROTOCOL
    """No automatic launcher. Root explicitly reviews this adapter and actual
    gate qualification, supplies exact ordinary/approval pins, and controls
    one sequential arm. Actual root completion attestations required for data
    treated as prior positive evidence.
    """
    def __init__(self,mode,shape,kind,n,directory,source_root,ordinary_pin,ordinary_sha,approval_pin,approval_sha,control=None,anchor=None,probe_workspace=None,additional_roots=()):
        need(mode in ('frozen-off','frozen-on') and shape=='above' and kind in ('controls','grid'),'exact separate above-shape single-arena diagnostic only')
        need((kind=='controls' and n==1 and control is None and anchor is None) or (kind=='grid' and n in (4,8) and control is not None and anchor is None),'exact separate N4/N8 diagnostic and fresh same-mode controls')
        self.mode=mode;self.shape=shape;self.kind=kind;self.n=n;self.directory=pathlib.Path(directory);self.source_root=pathlib.Path(source_root)
        self.ordinary_pin=pathlib.Path(ordinary_pin);self.ordinary_sha=ordinary_sha;self.approval_pin=pathlib.Path(approval_pin);self.approval_sha=approval_sha
        self.control=control;self.anchor=anchor;self.model=None;self.accepted_ids=None
        need(probe_workspace is not None,'actual same-job probe workspace required')
        self.probe_workspace=pathlib.Path(probe_workspace)
        self.binary=self.directory/MODES[mode];self.binary_sha=BINARIES[MODES[mode]]['sha256'];self.binary_size=BINARIES[MODES[mode]]['size']
        self.allocator=DIAG_ALLOCATOR
        extra=tuple(pathlib.Path(x) for x in additional_roots)
        need(len(set(extra))==len(extra),'distinct prior arm scratch roots')
        proof=tuple(self.probe_workspace/n for n in ('prework-probe-proof','prework-probe-run1','prework-benign-input'))
        core=(self.directory,self.source_root,*proof,*tuple(pathlib.Path(x[0]) for x in (control,anchor) if x is not None))
        need(len(set(core))==len(core),'distinct proof/scratch roots')
        self.artifact_roots=(*core,*tuple(p for p in extra if p not in core))
        self.scope=f'samegraph single-arena above diagnostic {mode} {kind} n={n}; no throughput comparison or real parallel write claim'
        self.argv=[str(self.binary),shape,'controls' if kind=='controls' else str(n) if kind=='grid' else 'equal-work']
    def verify_ordinary_ci(self):
        verify_ordinary_pin(self.ordinary_pin,self.ordinary_sha);return True
    def verify_runtime_approval(self):
        need(g.shape(self.approval_sha),'root-authenticated actual gate approval SHA')
        p=g.unique_json(g.read_regular(self.approval_pin,g.MIB,self.approval_sha))
        from samegraph_ci_probe_verify import verify_probe
        expected={'kind':'samegraph-prework-single-arena-ci-reviewed-observation-v1','guard_sha256':G_SHA,'prework_guard_sha256':PREWORK_GUARD_SHA,'plan_sha256':verify_reviewed_plan(),'adapter_sha256':os.environ.get('TRIPLEBIT_CI_SAMEGRAPH_ADAPTER_SHA256',''),'runner_sha256':os.environ.get('TRIPLEBIT_CI_SAMEGRAPH_RUNNER_SHA256',''),'parent_observer_sha256':os.environ.get('TRIPLEBIT_CI_SAMEGRAPH_PARENT_OBSERVER_SHA256',''),'ordinary_sha256':self.ordinary_sha,'manifest_sha256':MANIFEST_SHA,'scope':DIAG_SCOPE,'allocator':DIAG_ALLOCATOR,'diagnostic_schedule':DIAG_SCHEDULE}
        need(g.shape(expected['adapter_sha256']) and g.sha(pathlib.Path(__file__).read_bytes())==expected['adapter_sha256'],'exact independently pinned CI adapter')
        code=pathlib.Path(__file__).resolve().parent
        need(g.shape(expected['runner_sha256']) and g.shape(expected['parent_observer_sha256']),'exact independently pinned diagnostic schedule and parent observer')
        g.read_regular(code/'samegraph_ci_runner.py',g.MIB,expected['runner_sha256'])
        g.read_regular(code/'samegraph_parent_observer.py',g.MIB,expected['parent_observer_sha256'])

        observed=verify_probe(self.probe_workspace)
        expected.update(prework_probe_observation_sha256=observed['prework_observation_sha256'],prework_probe_terminal_sha256=observed['prework_terminal_sha256'],prework_probe_completion_sha256=observed['prework_completion_sha256'],prework_probe_evidence_sha256=observed['prework_evidence_sha256'],ci=observed['ci'])
        need(p==expected,'exact actual separately observed same-job benign qualification and reviewed CI pins')
        return True
    def verify_provenance(self):
        inp=validate_source(self.source_root);check_artifact(self.directory,inp)
        m=load_model(self.source_root,self.shape);fixture_check(m,inp,self.shape);self.model=m
        if self.control is not None:
            path,attestation,sha=self.control
            raw,r=prior_arm(pathlib.Path(path),pathlib.Path(attestation),sha,self.mode,self.shape,'controls',1,self.ordinary_sha,self.approval_sha)
            actual=controls(m,raw);need(actual['control_outcomes']==r['control_outcomes'] and actual['control_receipts']==r['control_receipts'],'exact prior mandatory typed controls')
        if self.anchor is not None:
            path,attestation,sha=self.anchor
            raw,r=prior_arm(pathlib.Path(path),pathlib.Path(attestation),sha,'frozen-off',self.shape,'grid',self.n,self.ordinary_sha,self.approval_sha)
            actual=grid(m,self.n,raw);ids=actual['accepted_ids']
            need(ids==r['accepted_ids'] and actual['expected_final_bag_sha256']==r['expected_final_bag_sha256'],'exact predetermined first OFF accepted script')
            if self.accepted_ids is not None:need(ids==self.accepted_ids,'unchanged replay anchor')
            self.accepted_ids=ids;self.argv=[str(self.binary),self.shape,'equal-work',*map(str,ids)]
        return True
    def verify_receipts(self,stdout,stderr):
        need(self.model is not None,'exact fixture pre-provenance')
        body=body_only(stdout,stderr)
        if self.kind=='controls':r=controls(self.model,body,stderr)
        elif self.kind=='grid':r=grid(self.model,self.n,body,stderr)
        else:need(self.accepted_ids is not None,'exact prior accepted script');r=equal_work(self.model,self.n,body,self.accepted_ids,stderr)
        r.update(body_sha256=g.sha(body),prework_marker_sha256=g.sha(h.PREWORK_READY),source=S,tree=T,manifest_sha256=MANIFEST_SHA,mode=self.mode,shape=self.shape,kind=self.kind,n=self.n,ordinary_sha256=self.ordinary_sha,approval_sha256=self.approval_sha,stdout_sha256=g.sha(stdout),stderr_sha256=g.sha(stderr),allocator=DIAG_ALLOCATOR,diagnostic_schedule=DIAG_SCHEDULE)
        return r
    def diagnose_failure(self,stdout,stderr):
        return typed_grid_failure(body_only(stdout,stderr),stderr,self.model,self.n) if self.model is not None and self.kind=='grid' and stdout.startswith(h.PREWORK_READY) and stdout.count(h.PREWORK_READY)==1 and len(stdout)>len(h.PREWORK_READY) and len(stdout)+len(stderr)<=g.OUTPUT_MAX else None
# Intentionally no __main__, native launch, or locally generated approval.
