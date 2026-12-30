"""Exact three-mode same-graph BUILD ONLY qualification; zero helper execution."""
import argparse,hashlib,importlib.util,json,os,shlex,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PRIOR=HERE.parent/'private_frozen_dictionary/qualify.py'
PRIOR_SHA='826d3063921efe666e488920f1848e5191e30ab67928e9ba09c7e6892636056d'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(x,m):
    if not x:raise RuntimeError(m)
need(sha(PRIOR)==PRIOR_SHA,'exact prior qualified helper source')
sp=importlib.util.spec_from_file_location('qualified_helpers',PRIOR);old=importlib.util.module_from_spec(sp);sp.loader.exec_module(old)
PARENT='2b7d35ae5c75a69d64107ce5730e1b01c3680595';PARENT_TREE='281f556cfd2f3ff4bd26fe5af823fc5fca87bb12'
FAILED='a9b081a1a4b71d9c3b949dea5653acb16e088128';FAILED_TREE='0178604db080f87beba4f232c60cee9baa260557'
ANCESTOR='96af507de625e97063c8cded22a85910e5db3c84';ANCESTOR_TREE='c8649f4472764b8b8a93b32392b693271a5ebe7b'
BASE='1c937500c0a47107cddea98dbf7bafb86a2f3a6b';BASE_TREE='05b8a6bf2f61db42254b8cb7415eeef635c61b64';FROZEN_TREE='363e798a916b328c53b4e8d3e8c2282c876233ca'
PREWORK_PARENT='23ea96504c4561413fe572e75bb7ab1cf56c7684';PREWORK_PARENT_TREE='dd0a9561757835153eae68bcc41bb49161b667a2'
COREFIX_PARENT='3a9fa2fe910a89fbf304b1b8f59d4dc1662e2c98';COREFIX_PARENT_TREE='fff4625ef968e02563d24c526a54aa9a9713a681'
BRANCH='refs/heads/validation/same-graph-prework-corefix-20261230';PREFIX='tests/private_same_graph_baseline/'
WORKFLOW='.github/workflows/same-graph-baseline-validation.yml'
FIX='same_graph_baseline.cpp';DEST='tests-private/same_graph_baseline.cpp';TARGET='triplebit_same_graph_baseline'
CHANGED={PREFIX+FIX,PREFIX+'model.py',PREFIX+'qualify.py',PREFIX+'inputs.json',WORKFLOW}
FRAGMENT='\nadd_executable(triplebit_same_graph_baseline tests-private/same_graph_baseline.cpp)\ntarget_include_directories(triplebit_same_graph_baseline PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")\ntarget_link_libraries(triplebit_same_graph_baseline PRIVATE triplebit_core)\n'
MIB=1024**2
def prove(expected):
    need(__debug__ and not os.environ.get('PYTHONOPTIMIZE'),'assertions required')
    need(sys.platform=='linux' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')==BRANCH and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_JOB')=='build-only','exact branch-only Linux CI')
    head=old.checked(['git','rev-parse','HEAD']).decode().strip();need(head==os.environ.get('GITHUB_SHA'),'checkout identity')
    for rev,parent in [('HEAD',COREFIX_PARENT),(COREFIX_PARENT,PREWORK_PARENT),(PREWORK_PARENT,FAILED),(FAILED,PARENT),(PARENT,ANCESTOR),(ANCESTOR,BASE)]:
        got=old.checked(['git','rev-list','--parents','-n','1',rev]).decode().split()
        need(got==([head,parent] if rev=='HEAD' else [rev,parent]),'sole exact validation ancestry')
    need(not old.checked(['git','status','--porcelain','--untracked-files=no']),'dirty tracked source')
    mf=HERE/'inputs.json';need(sha(mf)==expected,'exact input manifest')
    m=json.loads(mf.read_text())
    need(m['branch']==BRANCH and m['parent']==PARENT and m['parent_tree']==PARENT_TREE and m['base']==BASE and m['base_tree']==BASE_TREE and m['frozen_product_tree']==FROZEN_TREE and m['fragment']==FRAGMENT,'identity')
    for rev,t in [(COREFIX_PARENT,COREFIX_PARENT_TREE),(PREWORK_PARENT,PREWORK_PARENT_TREE),(FAILED,FAILED_TREE),(PARENT,PARENT_TREE),(ANCESTOR,ANCESTOR_TREE),(BASE,BASE_TREE)]:
        need(old.checked(['git','rev-parse',rev+'^{tree}']).decode().strip()==t,'ancestor tree')
    base=old.entries(BASE);parent=old.entries(PARENT);actual=old.entries(head)
    full=old.checked(['git','rev-parse','HEAD^{tree}']).decode().strip()
    need(len(base)==1489 and old.tree_hash(base)==BASE_TREE and old.tree_hash(parent)==PARENT_TREE and old.tree_hash(actual)==full and len(actual)==m['validation_leaves'],'exact git leaf trees')
    delta={n for n in set(parent)|set(actual) if parent.get(n)!=actual.get(n)}
    need(delta==CHANGED==set(m['changes']) and set(m['files'])==CHANGED-{PREFIX+'inputs.json',WORKFLOW},'fixture-only additions')
    need(all(n not in parent for n in CHANGED),'additive validation paths')
    prev=old.entries(FAILED)
    forward={n for n in set(prev)|set(actual) if prev.get(n)!=actual.get(n)}
    need(old.tree_hash(prev)==FAILED_TREE and m['forward_parent']==FAILED and m['forward_parent_tree']==FAILED_TREE and
         forward==set(m['forward_changes'])=={PREFIX+FIX,PREFIX+'qualify.py',PREFIX+'inputs.json',WORKFLOW},
         'exact fixture const-only correction paths')

    prior=old.entries(PREWORK_PARENT)
    exact_prework_changes={WORKFLOW,PREFIX+'inputs.json',PREFIX+'qualify.py',PREFIX+FIX}
    need(old.tree_hash(prior)==PREWORK_PARENT_TREE and len(prior)==len(actual) and
         {n for n in set(prior)|set(actual) if prior.get(n)!=actual.get(n)}==exact_prework_changes==set(m['prework_changes']) and
         m['prework_parent']==PREWORK_PARENT and m['prework_parent_tree']==PREWORK_PARENT_TREE,
         'exact four validation-only changes from previous qualified head')
    failed=old.entries(COREFIX_PARENT)
    correction={WORKFLOW,PREFIX+'inputs.json',PREFIX+'qualify.py'}
    need(old.tree_hash(failed)==COREFIX_PARENT_TREE and len(failed)==len(actual) and
         {n for n in set(failed)|set(actual) if failed.get(n)!=actual.get(n)}==correction==set(m['corefix_changes']) and
         m['corefix_parent']==COREFIX_PARENT and m['corefix_parent_tree']==COREFIX_PARENT_TREE and failed[PREFIX+FIX]==actual[PREFIX+FIX],
         'exact three-path correction; prework helper remains byte-identical')
    previous=old.checked(['git','show',PREWORK_PARENT+':'+PREFIX+FIX])
    current=(HERE/FIX).read_bytes()
    need(hashlib.sha256(previous).hexdigest()==m['original_fixture_sha256']=='900e09a712b26cb2f8107070fee74c669540b7eea72875483376d75dc9e2b4d7','exact previous full source')
    additions=(b'#include <cerrno>\n#include <unistd.h>\n', b'// Source-pinned CI-only pre-work protocol; no argument parsing, fixture,\n// graph, worker, seed or timed operation before exact G followed by EOF.\nstatic bool prework_barrier() noexcept {\n    constexpr char ready[]="SG_WORKLOAD_READY_V1\\n";\n    unsigned char grant=0,extra=0;\n    ssize_t k;\n    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);\n    if(k!=0)return false;\n    do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);\n    if(k!=static_cast<ssize_t>(sizeof ready-1))return false;\n    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);\n    if(k!=1||grant!=\'G\')return false;\n    do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);\n    return k==0;\n}\n', b'    if(!prework_barrier())return 2;\n')
    need(all(current.count(v)==1 for v in additions),'only exact prework additions')
    for addition in additions:current=current.replace(addition,b'',1)
    need(current==previous,'byte-exact prework helper inverse')
    need(m['prework_barrier']=={'protocol': 'samegraph-main-entry-grant-eof-v1', 'marker_hex': '53475f574f524b4c4f41445f52454144595f56310a', 'grant_hex': '47', 'require_eof': True},'exact lane-specific marker/grant/EOF')
    for n,p in m['files'].items():
        old.check_pin(ROOT/n,p);need(actual[n]==old.thin({n:p})[n],'physical fixture leaf')
    product={**base,**{n:parent[n] for n in old.CHANGED}}
    need(old.tree_hash(product)==FROZEN_TREE and set(m['frozen_product_files'])==old.CHANGED,'exact qualified product')
    for n,p in m['frozen_product_files'].items():
        old.check_pin(ROOT/n,p);need(parent[n]==actual[n]==old.thin({n:p})[n],'exact unchanged frozen paths')
    need(old.checked(['git','rev-parse',PARENT+':'+PRIOR.relative_to(ROOT).as_posix()]).decode().strip()==old.pin(PRIOR.read_bytes())['blob'],'prior helper exact parent leaf')
    return head,full,base,product,m
def materialize(dest,base,product,kind,m):
    old.extract_base(dest,base)
    expected=base
    if kind=='frozen':
        for n,p in m['frozen_product_files'].items():old.copy_pinned(ROOT/n,dest/n,p)
        expected=product
    need(old.thin(old.leaves(dest))==expected,'exact product source')
    c=dest/'CMakeLists.txt';b=c.read_bytes();need(old.pin(b)['blob']==base['CMakeLists.txt']['blob'],'exact base cmake')
    c.write_bytes(b+FRAGMENT.encode())
    old.copy_pinned(HERE/FIX,dest/DEST,m['files'][PREFIX+FIX])
    want={**expected,DEST:old.thin({DEST:m['files'][PREFIX+FIX]})[DEST],'CMakeLists.txt':old.thin({'CMakeLists.txt':old.pin(c.read_bytes())})['CMakeLists.txt']}
    leaves=old.leaves(dest)
    need(old.thin(leaves)==want and old.tree_hash(leaves)==m['overlay_trees'][kind],'exact fixture-only source overlay')
    return leaves
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def normalize_db(db,src):return {k:[t.replace(str(src),'<source>') for t in arr] for k,arr in db.items()}
def build_one(src,bd,kind,mode,compiler,leaves):
    old.configure(src,bd,compiler,mode)
    db=old.compile_control(src,bd,mode,compiler,DEST)
    # Build target only. NOT launching any resulting helper/fixture/benchmark.
    old.build_target(bd,TARGET)
    link=old.link_control(bd,TARGET,DEST,mode);proof=old.core_and_helper(src,bd,TARGET,DEST)
    expected_deps={DEST,'src/storage/memory_generation.hpp','src/storage/memory_session.hpp','include/triplebit.hpp'}
    need(set(proof['repo_dependencies'])==expected_deps,'exact fixture header dependency inventory')
    root=bd/'CMakeFiles'
    proof['core_objects']={n:sha(root/'triplebit_core.dir'/(n+'.o')) for n in old.CORE}
    raw=shlex.split((bd/'CMakeFiles'/(TARGET+'.dir')/'link.txt').read_text())
    hits=[t for t in raw if 'TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY' in t]
    need(hits==([old.MACRO] if mode=='on' else []),'exact macro link operand')
    proof['actual_link_tokens']=[t.replace(str(src),'<source>').replace(str(bd),'<build>') for t in raw]
    proof['normalized_link_tokens']=[t.replace(str(src),'<source>') for t in link]
    nd=normalize_db(db,src);proof['normalized_compile_sha256']=hashlib.sha256(canonical(nd)).hexdigest()
    proof['normalized_link_sha256']=hashlib.sha256(canonical(proof['normalized_link_tokens'])).hexdigest()
    proof['configured_tus']=sorted(nd);proof['source_tree']=old.tree_hash(leaves)
    need(old.leaves(src)==leaves,'source tree changed')
    return proof,nd,proof['normalized_link_tokens']
def main():
    a=argparse.ArgumentParser();a.add_argument('--input-sha',required=True);args=a.parse_args()
    head,tree,base,product,m=prove(args.input_sha)
    # Static independent shape/seed/output models only; no executable launch.
    for shape,expected in m['model_log_sha256'].items():
        raw=old.checked([sys.executable,'-B',HERE/'model.py',shape],timeout=30)
        need(hashlib.sha256(raw).hexdigest()==expected,'exact static shape model output')
    rt=Path(os.environ['RUNNER_TEMP']).resolve(strict=True);output=rt/'same-graph-prework-build';need(not output.exists(),'fresh artifact destination')
    compiler,cp=old.driver('g++')
    need(cp==m['compiler'],'exact compiler pin')
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='same-graph-baseline-',dir=rt) as d:
        w=Path(d);src_main=w/'main-source';src_frozen=w/'frozen-source'
        a=materialize(src_main,base,product,'main',m);b=materialize(src_frozen,base,product,'frozen',m)
        proofs={};dbs={};links={};bins={}
        # Parent helper's exact read-only protection, no generated source mutation.
        with old.read_only_source(src_main),old.read_only_source(src_frozen):
            for label,src,kind,mode,leaf in [
                ('main',src_main,'main','off',a),
                ('frozen-off',src_frozen,'frozen','off',b),
                ('frozen-on',src_frozen,'frozen','on',b)]:
                bd=w/(label+'-build');proof,db,link=build_one(src,bd,kind,mode,compiler,leaf)
                proofs[label]=proof;dbs[label]=db;links[label]=link;bins[label]=bd/TARGET
        need(dbs['frozen-off']==dbs['frozen-on'] and links['frozen-off']==links['frozen-on'],'same exact frozen product compiler/flags/link macro-only pair')
        need(dbs['main']==dbs['frozen-off'] and links['main']==links['frozen-off'],'same recipe (distinct product sources)')
        need(proofs['main']['source_tree']!=proofs['frozen-off']['source_tree']==proofs['frozen-on']['source_tree'],'exact distinct main and frozen paired source')
        need(len({x['helper_object_sha256'] for x in proofs.values()})==1,'identical new helper object across all modes')
        off,on=proofs['frozen-off']['core_objects'],proofs['frozen-on']['core_objects']
        prior_core=m['qualified_prior_core_objects']
        exact_old_objects={'frozen-off': {'src/query/algebra.cpp': '645d3c12726e16488b08c0d55c6b83ff4e433f62d126bafed665854a1ea7ad71', 'src/query/execution.cpp': '49c956607f50199409807abf2219ae58df5fb3c703b358e4dc8b36ed64616645', 'src/query/explore.cpp': 'd1609d88c37fe4f75e2fb4cba9906e5a7694c1a59eea21a4ac9b8a4443f2d38d', 'src/query/parallel/parallel_scan.cpp': '89b1798cbcea9071e6a99bee7a0fd639456f3033d17c0f70351ab22002c39a5d', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': 'd72764ca1b11c19a06a6e55494355db0cd2d745b9b73290d85e054912aa1fc57', 'src/storage/snapshot.cpp': 'a9b71dc210da3f6f9ef18c93c8fafe0bebcbe8c3e5faf244f559c7a808ec57f4', 'src/storage/storage.cpp': 'b9ec507a6d173f8b7468b94e04ec935b572b463e790cc059c9ee77acc6f90970', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}, 'frozen-on': {'src/query/algebra.cpp': '6ce53e915cc619f7c35262b22ff8a9a9381927f349178d2b1ae22d3aeeb89005', 'src/query/execution.cpp': 'd5ee383c879c65fe9444a98840df1e25db62de4e79877fd9b8ddd762db875c5d', 'src/query/explore.cpp': '88bfe25fc4b1e93ac39a1c805e401af6cd89666af8be07f9569025a0f86cf63d', 'src/query/parallel/parallel_scan.cpp': 'ddfa46133d8341c63dcbf0d9ccf89c6e10a6b6b2485bcc890618eb2ff179ef68', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': '7ccae4fa907ad69ae882f1a0ede5332cf48bb1467a4f73a2c620eed55ad63324', 'src/storage/snapshot.cpp': '4ecb2e987ee086d48bc7a3bb4b38fd5c61f5042968fa4ed89276ce221002c96b', 'src/storage/storage.cpp': 'a878a5bd7a32704829a8238e4d1262d8b19b8d45b6eb6d40d9483b1f04448cec', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}, 'main': {'src/query/algebra.cpp': '645d3c12726e16488b08c0d55c6b83ff4e433f62d126bafed665854a1ea7ad71', 'src/query/execution.cpp': '49c956607f50199409807abf2219ae58df5fb3c703b358e4dc8b36ed64616645', 'src/query/explore.cpp': 'd1609d88c37fe4f75e2fb4cba9906e5a7694c1a59eea21a4ac9b8a4443f2d38d', 'src/query/parallel/parallel_scan.cpp': '89b1798cbcea9071e6a99bee7a0fd639456f3033d17c0f70351ab22002c39a5d', 'src/query/parallel/query_workers.cpp': '4307384752091ea1f833622a3c8f2700e174260950ef67e7de109e9e68f391d5', 'src/rdf/digest.cpp': '3b9b01fd28ff20400e7bb140d32ced6dc87a8b88aaf9a8881385a8a66def6709', 'src/rdf/rdf_value.cpp': '1460407f55fb78a9b61d9c83d50f08801d8bb49573c41e03653cb4982c70c0e8', 'src/rdf/regex.cpp': '2867c2114f149fd8d29b4e9cb50efaaf5d5cce5c871cd3bb99709fc5fb64bc92', 'src/rdf/shacl.cpp': '11f2acc8852b179ba682805081630fbb39d4669b0d2936d2863de3892e49c551', 'src/retrieval/hybrid.cpp': '5179eaee1b2670d1a2c1af20473db46f957cba7132ceebeda10fda1adffac8c3', 'src/retrieval/text.cpp': 'f2a2eacb01d683a128f3c81f55b89030990e76dd0a28929c89fe0dbf02c70da5', 'src/retrieval/vector.cpp': '64a21848e4b86a6dcc1c020bdf38fcd17cb9c1740bd4d7ab6bc3a8196a2838fb', 'src/sparql/sparql_update.cpp': 'd86c649723c2db082461102b869a22f516c1ea7ea2ab49a3801d841ceef56260', 'src/sparql/syntax.cpp': '3d94af23add5ccf2a7a720c99698e7ea4f81d24fa28b19147215df1a38a5ed6c', 'src/storage/dataset_backup.cpp': 'e66861d6a5c249adcd30987d79bc4d176e854b87d4e2b6da902c41f17b199c9c', 'src/storage/dataset_vacuum.cpp': 'a2105a585f1ea30a0864bb43d27e9516e19a7ac90d5a190e24ba2cac7d199515', 'src/storage/scan.cpp': 'd72764ca1b11c19a06a6e55494355db0cd2d745b9b73290d85e054912aa1fc57', 'src/storage/snapshot.cpp': 'a9b71dc210da3f6f9ef18c93c8fafe0bebcbe8c3e5faf244f559c7a808ec57f4', 'src/storage/storage.cpp': 'b9ec507a6d173f8b7468b94e04ec935b572b463e790cc059c9ee77acc6f90970', 'src/storage/wal_changes.cpp': 'f5b871fa24719d7e15e1bf2b3eb6fee2db5ade40a01693d26bb183171198fb82', 'src/storage/wal_dictionary.cpp': '9cb4c6a3588dccaae4a0b1bc898987e50aaf682f88a339ba06787bc36f6f4c55'}}
        need(m['qualified_prior_core_manifest_sha256']=='22717f37e5982fe0b810714e305f2e2538355ef4d16a729a37e20b7bc1a6bbab' and prior_core==exact_old_objects and all(set(v)==set(old.CORE) for v in prior_core.values()),'exact prior qualified 21 object pins per mode')
        need({k:x['core_objects'] for k,x in proofs.items()}==prior_core,'all 63 core identities exactly match prior qualified product objects')
        need(proofs['main']['core_objects']==off and set(off)==set(on)==set(old.CORE) and sorted(n for n in off if off[n]!=on[n])==m['qualified_prior_core_changed_tus']==['src/query/algebra.cpp', 'src/query/execution.cpp', 'src/query/explore.cpp', 'src/query/parallel/parallel_scan.cpp', 'src/storage/scan.cpp', 'src/storage/snapshot.cpp', 'src/storage/storage.cpp'],'exact previously observed seven frozen macro-affected TUs')
        need(old.leaves(src_main)==a and old.leaves(src_frozen)==b and not old.checked(['git','status','--porcelain','--untracked-files=no']),'exact final source')
        output.mkdir(mode=0o700);files={}
        for label,exe in bins.items():
            data=exe.read_bytes();need(0<len(data)<=16*MIB and data[:6]==b'\x7fELF\x02\x01' and data[18:20]==b'>\0','bounded ELF64 x86-64 fixture')
            n='triplebit-same-graph-'+label;f=output/n;f.write_bytes(data);f.chmod(0o700);files[n]={'size':len(data),'sha256':sha(f)}
        proof={'kind':'same-graph-one-owner-prework-build-only-v1','prework_parent':PREWORK_PARENT,'prework_parent_tree':PREWORK_PARENT_TREE,'corefix_parent':COREFIX_PARENT,'corefix_parent_tree':COREFIX_PARENT_TREE,'qualified_prior_core_manifest_sha256':m['qualified_prior_core_manifest_sha256'],'qualified_prior_core_changed_tus':m['qualified_prior_core_changed_tus'],'original_fixture_sha256':m['original_fixture_sha256'],'prework_barrier':m['prework_barrier'],'source':head,'tree':tree,'parent':FAILED,'parent_tree':FAILED_TREE,'qualified_frozen_ancestor':PARENT,'qualified_frozen_ancestor_tree':PARENT_TREE,'base':BASE,'base_tree':BASE_TREE,'frozen_product_tree':FROZEN_TREE,'input_sha256':args.input_sha,'fixture_sha256':sha(HERE/FIX),'model_sha256':sha(HERE/'model.py'),'shapes':m['shapes'],'compiler':cp,'configured_tus':28,'built_core_tus':21,'main_product_distinct':True,'frozen_pair_same_source_macro_only':True,'same_normalized_compile_and_link_recipe':True,'modes':proofs,'files':files,'native_workload_executed':False,'performance_benchmark_executed':False,'functional_native_pass':False}
        (output/'manifest.json').write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n')
        (output/'SHA256SUMS').write_text(''.join(f'{sha(output/n)}  {n}\n' for n in [*files,'manifest.json']))
    print('PASS exact prework main/frozen OFF/ON build-only qualification; no helper execution',flush=True)
if __name__=='__main__':main()
