"""Source provenance verifier, pure file/tree validation; no product launch."""
import hashlib,pathlib
import recovery_guard as g
BASE='1c937500c0a47107cddea98dbf7bafb86a2f3a6b'; BASE_TREE='05b8a6bf2f61db42254b8cb7415eeef635c61b64'
PRIOR='15e5c979dc1fb4e18b0238903ed5572051a0ef30'; PRIOR_TREE='d10336bf97218502930784edc752587bbcebcce3'
SOURCE='22344a4845526ac5df5c3b760c951c9aae94c392'; SOURCE_TREE='ddd826736c7d271f372c2016ff9224b412590c84'
PRODUCT='19f48e0e4adb76181facd60469aa3453671a1698'; FROZEN_TREE='363e798a916b328c53b4e8d3e8c2282c876233ca'; PAIR_SRC='d86ec2b57d21c75fdafb4c81e694a31d0aac449d'
PREFIX='tests/private_b1_block_pair/'; WORKFLOW='.github/workflows/b1-block-pair-validation.yml'
CHANGED={'src/storage/graph.hpp','src/storage/storage.cpp','src/storage/snapshot.cpp'}
DELTA={WORKFLOW,PREFIX+'inputs.json',PREFIX+'qualify.py',PREFIX+'w0_writer.cpp'}
PROOF_SHA={'lineage.json':'02caf516173a4b5ab7e152c7237d3b0e63792fc84f3ca520290bf170b8d95323','base-CMakeLists.txt':'aa0f262f684d3a4b1c7a7507f5f9868930d160101839397d640b4e3970e1fb21','workflow.yml':'a4e6406a68207dfcc7419770728649f50772cab80d8a2c132dc953a82f07123a','inputs.json':'4464e7fdd4b78b460a65c869fa820dacd65727a31951af496eeb45614d9fe36f','qualify.py':'46108ae66f7a3f0232bfe640bcae86678a81d3417d0e7bed0b3fd2680c8c5e37','w0_writer.cpp':'8ef4d47822243e5fde33d59fa36a2cc73599c6e240976b1ad449426205428009','generate_fixture.py':'ecf686f2f4399b571dbe3427af19f3d116d7993c403f67cd1d5d10a0ac0dd1d1','memory_graph_set.hpp':'00e8d8c2c75c3ad5e2f3cfb4ae6447084f99609bd892e8849c86904a480bffed'}
OLD_WRITER_SHA='ebef87b17e50e4d8e63e677bd4ce867844bbfd516ba8c176dd2b5bf701874cec'
PREWORK={'protocol':'b1-main-entry-grant-eof-v1','ready_stdout_hex':'42315f574f524b4c4f41445f52454144595f56310a','grant_stdin_hex':'47','stdin_eof_required':True,'before_fixture_graph_seed_and_threads':True,'benchmark_body_receipts':518,'timing_excludes_handshake':True}
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def rows(e):return [[n,v[0],v[1]] for n,v in e.items()]
def validate_source(source):
    source=pathlib.Path(source);g.need(source.is_dir() and not source.is_symlink() and set(PROOF_SHA)<=set(n.name for n in source.iterdir()),'exact reviewed source members present')
    l=g.unique_json(g.read_regular(source/'lineage.json',g.MIB,PROOF_SHA['lineage.json']))
    g.need(set(l)=={'kind','commits'} and l['kind']=='b1-prework-actual-source-lineage-v1' and len(l['commits'])==3,'exact three pinned lineage commits')
    specs=[(BASE,BASE_TREE,['e3ef5a175ad26ccf7055786702ad9e749aca8d8c'],1489),(PRIOR,PRIOR_TREE,[BASE],1498),(SOURCE,SOURCE_TREE,[PRIOR],1498)]
    es=[]
    for c,(commit,tree,parents,n) in zip(l['commits'],specs):
        g.need(set(c)=={'commit','tree','parents','leaves'} and (c['commit'],c['tree'],c['parents'],len(c['leaves']))==(commit,tree,parents,n),'exact actual lineage identity')
        digest,e=g.tree_hash(c['leaves']);g.need(digest==tree,'exact reconstructed actual tree');es.append(e)
    base,prior,head=es
    g.need({k for k in set(prior)|set(head) if prior.get(k)!=head.get(k)}==DELTA and all(head[k]==prior[k] for k in CHANGED),'exact four prework-only paths no product edits')
    m=g.unique_json(g.read_regular(source/'inputs.json',g.MIB,PROOF_SHA['inputs.json']))
    g.need((m['parent'],m['base_tree'],m['product_tree'],m['frozen_product_tree'],m['pair_source_tree'],m['validation_parent'],m['validation_parent_tree'],m['branch'])==(BASE,BASE_TREE,PRODUCT,FROZEN_TREE,PAIR_SRC,PRIOR,PRIOR_TREE,'validation/b1-block-pair-prework-20261230') and m['prework_barrier']==PREWORK and m['original_writer_sha256']==OLD_WRITER_SHA and set(m['validation_delta'])==DELTA,'exact new manifest lineage/prework identity')
    g.need(m['validation_leaves']==1498 and set(m['product_files'])==CHANGED and len(m['changes'])==12 and set(m['files'])==set(m['changes'])-{WORKFLOW,PREFIX+'inputs.json'} and {k for k in set(base)|set(head) if base.get(k)!=head.get(k)}==set(m['changes']),'exact cumulative changes')
    for n,v in m['files'].items():g.need(head[n]==(v['mode'],v['blob']),'exact changed source blob')
    for n,v in m['base_files'].items():g.need(base[n]==(v['mode'],v['blob']),'exact base source blob')
    for n in ('inputs.json','qualify.py','w0_writer.cpp','memory_graph_set.hpp','generate_fixture.py'):
        raw=g.read_regular(source/n,g.MIB,PROOF_SHA[n]);g.need(head[PREFIX+n]==('100644',blob(raw)),'exact actual source bytes')
    raw=g.read_regular(source/'workflow.yml',g.MIB,PROOF_SHA['workflow.yml']);g.need(head[WORKFLOW]==('100644',blob(raw)),'exact pinned action workflow')
    product={**base,**{n:head[n] for n in CHANGED}};g.need(g.tree_hash(rows(product))[0]==PRODUCT,'exact product tree')
    frozen={**product,'src/storage/snapshot.cpp':('100644','92df5793a3311e74819485cc889c22a998ca4395')};g.need(g.tree_hash(rows(frozen))[0]==FROZEN_TREE,'exact frozen tree')
    cmake=g.read_regular(source/'base-CMakeLists.txt',g.MIB,PROOF_SHA['base-CMakeLists.txt']);g.need(base['CMakeLists.txt']==('100644',blob(cmake)),'actual base CMake source')
    pair={**product,'CMakeLists.txt':('100644',blob(cmake+m['pair_fragment'].encode())),'src/storage/memory_graph_set.hpp':head[PREFIX+'memory_graph_set.hpp'],'tests/w0_benchmark/writer.cpp':head[PREFIX+'w0_writer.cpp']};g.need(g.tree_hash(rows(pair))[0]==PAIR_SRC,'exact paired helper source tree')
    return m
