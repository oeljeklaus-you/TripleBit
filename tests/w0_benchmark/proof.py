#!/usr/bin/env python3
"""Build provenance for exact W0+S3 short512 fixed graph benchmark validation artifact.
No benchmark execution. A closed proof failure prevents artifact upload.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess

TARGET = 'triplebit_w0_concurrent_benchmark'
SOURCE = 'tests/w0_benchmark/writer.cpp'
PARENT = '09dfcfd4510c265a139ec587827ae282507d2bc7'
ORIGINAL_PARENT = 'ac9dbb4140525bbd7e50972cd3349577878e1458'
ORIGINAL_PARENT_TREE = '1163600d5b005c2ade9a73f59a64c28fc970f78d'
SHORT_PATHS = {'.github/workflows/ci.yml','tests/w0_benchmark/writer.cpp','tests/w0_benchmark/proof.py','tests/w0_benchmark/inputs.json'}
ORIGINAL_CORE_SHA = '0e677422636ae198e3abe67167996e25cda79229e49cb45cf62aa7346d53da66'
ORIGINAL_WRITER = {'blob': '465a6c2d4058c2e1f36e368e593f4c2d013b976b', 'sha256': 'be957b8d577314e1dcb7da2dce019b86425f1bff47515bd393a1ebb3cf154a65', 'size': 8782}
SHORT_FINAL = ['0f98c90a722982a847c0f1a09fd684d9a44f9957873174e50c81d8db21e29bb7', 'f3138e86fa7f0ba5ab3e20f90488f604145692b5ead1ffc018e5b79da86c11fc', '22e419012619ee5ccf0d384a469dbac248587910f17b26496a064376c03e07ea', 'af5d3e4b3d778dc73985de8baa4846d8f04855d1ff4860d35be39e520d45c8c4']
W0_BASE = 'c659ad79740804313959d580304361ee31010796'
BRANCH = 'refs/heads/validation/w0-s3-short512-20261229'
PARENT_TREE = '6ce770ccd605b6db453943575a71ad7e38b4c3b1'
W0_PRODUCT = '1d730b1a5c44a2802ef7362557faf750bbd68248'
W0_PRODUCT_TREE = 'b903385a6c3f1c22bbc34d9df0be09ff6a9e6e65'
S3 = 'b8ddc81585c3192c654962ce5ad6ae70fe18848c'
S3_TREE = '84f18a6185266731af20301b6801e848dd02b326'
SOURCE_COMBINATION_TREE = '9e480e2255320007cc21818be9d1080cc24220c4'
PRODUCT_COMBINATION_TREE = '7e206c9383dc355915aa0c39b08903b0b7cc7591'
S3_PATHS = {'src/storage/snapshot.cpp','tests/memory_session.cpp'}
PROOF_PATHS = {'.github/workflows/ci.yml','tests/w0_benchmark/proof.py','tests/w0_benchmark/inputs.json'}
BASELINE_CONFIGURATION = {'build_type': 'Release', 'compiler_sha256': 'fd8730a05275b1f8a149b7df3e38ef67cf7a21ec817a706206955cd2929b900b', 'compiler_version': 'x86_64-linux-gnu-g++-15 (Ubuntu 15.2.0-16ubuntu1) 15.2.0', 'generator': 'Unix Makefiles'}
CORE = ['src/retrieval/hybrid.cpp', 'src/retrieval/text.cpp', 'src/retrieval/vector.cpp', 'src/rdf/regex.cpp', 'src/rdf/digest.cpp', 'src/rdf/rdf_value.cpp', 'src/rdf/shacl.cpp', 'src/sparql/syntax.cpp', 'src/sparql/sparql_update.cpp', 'src/query/algebra.cpp', 'src/query/execution.cpp', 'src/query/explore.cpp', 'src/query/parallel/parallel_scan.cpp', 'src/query/parallel/query_workers.cpp', 'src/storage/storage.cpp', 'src/storage/wal_changes.cpp', 'src/storage/wal_dictionary.cpp', 'src/storage/scan.cpp', 'src/storage/snapshot.cpp', 'src/storage/dataset_backup.cpp', 'src/storage/dataset_vacuum.cpp']
S3_PINS = {'src/storage/snapshot.cpp': {'blob': '86c282cf2ab6c5ba02bad561a8de7d562d6c5db5', 'sha256': 'df6ee82d58f7b410dd7e27cb5c59f9b3487c621ed27c36a91152e63433412b7f', 'size': 477057}, 'tests/memory_session.cpp': {'blob': 'a7bc74a8038e2dbeed0a153d824941d3dd03e09f', 'sha256': 'c8e1f365f51cce3f9ab108af3c4cf3bf4e327bef2e8420158c571946b5b6caa8', 'size': 5926}}

def need(value, why):
    if not value:
        raise RuntimeError(why)

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def command(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()

def safe_tokens(tokens):
    prefixes = [(os.environ.get('GITHUB_WORKSPACE', ''), '<workspace>'),
                (os.environ.get('RUNNER_TEMP', ''), '<runner-temp>')]
    result = []
    for token in tokens[:128]:
        for prefix, label in prefixes:
            if prefix: token = token.replace(prefix, label)
        result.append(token[:512])
    return {'count': len(tokens), 'tokens': result}

def exact_file(root, relative):
    p = (root / relative).resolve(strict=True)
    need(p.is_relative_to(root) and p.is_file(), 'expected file outside approved directory')
    return p

def git_blob(path):
    return command('git', 'hash-object', str(path))

def read_tree(commit):
    out={}
    raw=subprocess.check_output(['git','ls-tree','-rz',commit],timeout=30)
    need(len(raw)<=4*1024*1024,'bounded tree inventory')
    for entry in raw.split(b'\0'):
        if not entry:continue
        header,name=entry.split(b'\t',1);mode,kind,blob=header.decode().split()
        key=name.decode()
        need(kind=='blob' and mode in ('100644','100755') and key not in out and
             Path(key).as_posix()==key and not Path(key).is_absolute() and '..' not in Path(key).parts,'unexpected git leaf')
        out[key]={'mode':mode,'blob':blob}
    return out

def tree_hash(entries):
    root={}
    for path,e in entries.items():
        d=root;parts=path.split('/')
        for part in parts[:-1]:d=d.setdefault(part,{})
        d[parts[-1]]=(e['mode'],e['blob'])
    def go(d):
        data=b''
        for name,v in sorted(d.items(),key=lambda x:x[0]+('/' if isinstance(x[1],dict) else '')):
            mode,h=('40000',go(v)) if isinstance(v,dict) else v
            data+=mode.encode()+b' '+name.encode()+b'\0'+bytes.fromhex(h)
        return hashlib.sha1(('tree '+str(len(data))+'\0').encode()+data).hexdigest()
    return go(root)

def combination_proof(parent, exact, s3):
    # These are complete mode/blob leaf maps from actual immutable commits.
    need(len(parent)==1494 and tree_hash(parent)==ORIGINAL_PARENT_TREE,'wrong full W0 benchmark ancestor tree')
    need(len(exact)==1494,'combined head leaf count')
    need(len(s3)==1488 and tree_hash(s3)==S3_TREE,'wrong exact S3 full tree')
    need({n for n in set(parent)|set(exact) if parent.get(n)!=exact.get(n)}==S3_PATHS|PROOF_PATHS,
         'unexpected changed path or mode')
    need(all(exact[n]==s3[n]=={'mode':'100644','blob':S3_PINS[n]['blob']} for n in S3_PATHS),
         'S3 paths differ from exact S3 revision')
    source=dict(parent)
    source.update({n:exact[n] for n in S3_PATHS})
    need(tree_hash(source)==SOURCE_COMBINATION_TREE,'exact combined source tree differs')
    # Invert ONLY the original W0 benchmark instrumentation paths, then
    # recompute historical W0 product and W0+S3 product-only Git trees.
    product=dict(parent)
    for n in ('tests/w0_benchmark/writer.cpp','tests/w0_benchmark/generate_fixture.py',
              'tests/w0_benchmark/proof.py','tests/w0_benchmark/inputs.json'):
        need(n in product,'original benchmark path absent');del product[n]
    product['CMakeLists.txt']={'mode':'100644','blob':'95ca439a6fcba9806d52d8902677e62d9198cdb9'}
    product['.github/workflows/ci.yml']={'mode':'100644','blob':'b929297ea5982c8e51e6a9a039a393eb1622fd86'}
    need(len(product)==1490 and tree_hash(product)==W0_PRODUCT_TREE,'original W0 product tree differs')
    product.update({n:exact[n] for n in S3_PATHS})
    need(tree_hash(product)==PRODUCT_COMBINATION_TREE,'W0+S3 product tree differs')

def source_proof(manifest_path, expected_sha):
    root = Path.cwd().resolve(strict=True)
    need(os.environ.get('RUNNER_OS') == 'Linux' and os.environ.get('GITHUB_EVENT_NAME') == 'push' and
         os.environ.get('GITHUB_REF') == BRANCH, 'wrong validation branch or event')
    head = command('git', 'rev-parse', 'HEAD')
    need(head == os.environ.get('GITHUB_SHA'), 'checkout SHA differs')
    headers = command('git', 'cat-file', '-p', 'HEAD').split('\n\n', 1)[0].splitlines()
    need([line.split()[1] for line in headers if line.startswith('parent ')] == [PARENT], 'wrong sole parent')
    need(command('git','rev-parse',PARENT+'^{tree}')==PARENT_TREE and
         command('git','rev-parse',ORIGINAL_PARENT+'^{tree}')==ORIGINAL_PARENT_TREE and
         command('git','rev-parse',S3+'^{tree}')==S3_TREE,'wrong fetched ancestor tree')
    s3_headers=command('git','cat-file','-p',S3).split('\n\n',1)[0].splitlines()
    need([l.split()[1] for l in s3_headers if l.startswith('parent ')]==[W0_BASE],'unexpected S3 parent')
    tree=command('git','rev-parse','HEAD^{tree}')
    parent=read_tree(PARENT);exact=read_tree(head);s3=read_tree(S3);original=read_tree(ORIGINAL_PARENT)
    need(tree_hash(parent)==PARENT_TREE and len(parent)==1494 and tree_hash(exact)==tree and len(exact)==1494,'head/parent tree hash mismatch')
    combination_proof(original,parent,s3)
    need({n for n in set(parent)|set(exact) if parent.get(n)!=exact.get(n)}==SHORT_PATHS and
         all(parent[n]['mode']==exact[n]['mode']=='100644' for n in SHORT_PATHS),'benchmark-only changed tree')
    need(parent[SOURCE]['blob']==ORIGINAL_WRITER['blob'],'wrong original writer')
    changed=set(command('git','diff','--name-only','--no-renames',PARENT,head).splitlines())
    need(changed==SHORT_PATHS,'unexpected candidate path')
    need(command('git','status','--porcelain','--untracked-files=no')=='','tracked source changed')
    need(sha(manifest_path)==expected_sha,'input manifest SHA differs')
    m=json.loads(manifest_path.read_text())
    need(m['parent']==PARENT and m['parent_tree']==PARENT_TREE and m['m1_base']==W0_BASE and
         m['m1_base_tree']=='e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a' and
         m['w0_product']==W0_PRODUCT and m['w0_product_tree']==W0_PRODUCT_TREE and
         m['s3_commit']==S3 and m['s3_tree']==S3_TREE and m['source_combination_tree']==SOURCE_COMBINATION_TREE and
         m['product_combination_tree']==PRODUCT_COMBINATION_TREE and
         m['baseline_configuration']==BASELINE_CONFIGURATION and m['original_parent']==ORIGINAL_PARENT and
         m['original_parent_tree']==ORIGINAL_PARENT_TREE and m['original_core_sha256']==ORIGINAL_CORE_SHA and
         m['original_writer']==ORIGINAL_WRITER and m['short_final_rdf_sha256']==SHORT_FINAL and
         m['timed_updates']==512 and m['timed_updates_per_lane']==128 and m['retained_timed_requests_per_lane']==256 and
         m['warm_updates']==64,'wrong source or short512 scope manifest')
    fixture=Path(os.environ['RUNNER_TEMP'])/'w0-fixture'/'fixture.json'
    need(sha(fixture)=='4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb','fixture SHA differs')
    fixture_data=json.loads(fixture.read_text())
    writer_source=(root/SOURCE).read_text()
    for lane, data in fixture_data['fixture'].items():
        combined=hashlib.sha256(''.join(data['seed_request_sha256']+[e['request_sha256'] for e in data['edits']]).encode()).hexdigest()
        for digest in [data['initial_rdf_sha256'],data['warm_rdf_sha256'],data['final_rdf_sha256'],combined]:
            need(writer_source.count('"'+digest+'"')==1,'writer fixture pin differs')
        need(data['all_changed_input_bytes']==498160,'fixture byte count')
        targets={e['target'] for e in data['edits'][:144]}
        need(len(targets)==144,'distinct short prefix edits')
        h=hashlib.sha256()
        for row in range(8192):
            if row:h.update(b'\n')
            h.update(f'<urn:w0:l{lane}:s{row:05d}>\t<urn:w0:l{lane}:p00>\t<urn:w0:l{lane}:o{row+int(row in targets):05d}>'.encode())
        need(h.hexdigest()==SHORT_FINAL[int(lane)] and writer_source.count('"'+h.hexdigest()+'"')==1,'independent short final bag')
    need(m['core_sources']==CORE and len(CORE)==21 and len(set(CORE))==21,'wrong exact core source set')
    required=set(CORE)|{'CMakeLists.txt','include/triplebit.hpp','src/cli/main.cpp','src/sparql/syntax.hpp',
       'src/storage/memory_generation.hpp','src/storage/memory_graph_set.hpp','src/storage/memory_session.hpp',
       'tests/memory_generation.cpp','tests/memory_graph_set.cpp','tests/memory_session.cpp',
       'tests/w0_benchmark/generate_fixture.py','tests/w0_benchmark/proof.py',SOURCE}
    need(set(m['files'])==required,'wrong exact file pin inventory')
    need(all(m['files'][n]==S3_PINS[n] for n in S3_PATHS),'wrong S3 file pins')
    for relative,e in m['files'].items():
        path=exact_file(root,relative)
        need(not path.is_symlink() and path.stat().st_size==e['size'] and sha(path)==e['sha256'] and
             git_blob(path)==e['blob'] and exact[relative]=={'mode':'100644','blob':e['blob']},'source pin differs: '+relative)
    return root,m,head,tree

def flag_map(path):
    flags = {}
    for line in path.read_text().splitlines():
        if line.startswith(('CXX_DEFINES =','CXX_INCLUDES =','CXX_FLAGS =')):
            k,v = line.split('=',1); k=k.strip()
            need(k not in flags, 'duplicate generated flag field')
            flags[k]=shlex.split(v.strip())
    need(set(flags)=={'CXX_DEFINES','CXX_INCLUDES','CXX_FLAGS'}, 'generated flag fields missing')
    return flags

def compiler_config(build):
    wanted=('CMAKE_CXX_COMPILER:FILEPATH=','CMAKE_BUILD_TYPE:STRING=','CMAKE_GENERATOR:INTERNAL=')
    cache=dict(line.split('=',1) for line in (build/'CMakeCache.txt').read_text().splitlines() if line.startswith(wanted))
    need(cache.get('CMAKE_BUILD_TYPE:STRING')=='Release' and cache.get('CMAKE_GENERATOR:INTERNAL')=='Unix Makefiles', 'unexpected build configuration')
    compiler=Path(cache['CMAKE_CXX_COMPILER:FILEPATH']).resolve(strict=True)
    result={'compiler_sha256':sha(compiler),'compiler_version':command(str(compiler),'--version').splitlines()[0], 'build_type':'Release','generator':'Unix Makefiles'}
    need(result==BASELINE_CONFIGURATION,'compiler or Release generator differs from measured W0 artifact')
    return result

def fingerprint(build, manifest):
    # Archive, every constituent object, normal CLI and generated flags/link
    # must remain byte-identical before/after target enable/build/disable.
    core=build/'CMakeFiles/triplebit_core.dir'
    normal=build/'CMakeFiles/triplebit.dir'
    common=['libtriplebit_core.a','triplebit',str((normal/'src/cli/main.cpp.o').relative_to(build)),
            str((core/'flags.make').relative_to(build)),str((core/'link.txt').relative_to(build)),
            str((normal/'flags.make').relative_to(build)),str((normal/'link.txt').relative_to(build))]
    common += ['CMakeFiles/triplebit_core.dir/'+src+'.o' for src in manifest['core_sources']]
    # GNU ar output is read-only and verifies the actual archive member order.
    members=command('ar','t',str(build/'libtriplebit_core.a')).splitlines()
    need(members==[Path(p).name+'.o' for p in manifest['core_sources']], 'core archive object order/multiplicity differs')
    values={rel:{'sha256':sha(exact_file(build,rel)), 'size':exact_file(build,rel).stat().st_size} for rel in common}
    return {'configuration':compiler_config(build),'files':values,'archive_members':members}

def prove_compile(root, build, manifest):
    normal=build/'CMakeFiles/triplebit.dir'
    target=build/f'CMakeFiles/{TARGET}.dir'
    a=flag_map(normal/'flags.make');b=flag_map(target/'flags.make');c=flag_map(build/'CMakeFiles/triplebit_core.dir/flags.make')
    need(a['CXX_FLAGS']==b['CXX_FLAGS']==c['CXX_FLAGS']==['-O3','-DNDEBUG','-std=c++20'] and a['CXX_DEFINES']==b['CXX_DEFINES']==c['CXX_DEFINES']==[], 'unexpected compile flag/define difference from measured W0 artifact')
    def include_dirs(tokens):
        need(all(t.startswith('-I') and len(t)>2 for t in tokens),'unexpected include operand')
        return [Path(t[2:]).resolve(strict=True) for t in tokens]
    need(include_dirs(a['CXX_INCLUDES'])==[root/'include'] and include_dirs(b['CXX_INCLUDES'])==[root/'src',root/'include'] and include_dirs(c['CXX_INCLUDES'])==[root/'include',root/'src'], 'unexpected private include path/order')
    dep=target/(SOURCE+'.o.d')
    rhs=dep.read_text().replace('\\\n',' ').split(':',1)[1]
    # -MD can include system headers; repository dependencies must be exact.
    local=set()
    for token in shlex.split(rhs):
        dep_path=(build/token).resolve(strict=True)
        if dep_path.is_relative_to(root): local.add(str(dep_path.relative_to(root)))
    expected={SOURCE,'src/storage/memory_graph_set.hpp','src/storage/memory_generation.hpp','src/storage/memory_session.hpp','include/triplebit.hpp'}
    need(local==expected and local<=set(manifest['files']), 'helper repository dependency set differs: missing='+repr(sorted(expected-local))+' extra='+repr(sorted(local-expected))+' unpinned='+repr(sorted(local-set(manifest['files']))))
    return {'cxx_flags':a['CXX_FLAGS'],'cxx_defines':a['CXX_DEFINES'],'extra_private_include':'src',
            'repo_dependencies':sorted(local),'helper_object_sha256':sha(target/(SOURCE+'.o'))}

def prove_links(build,left,right):
    root=build.resolve(strict=True)
    core=exact_file(root,'libtriplebit_core.a')
    obj_marker='<expected-target-object>';out_marker='<expected-target-output>';dep_marker='-Wl,--dependency-file=<expected-target-link.d>'
    markers={obj_marker,out_marker,dep_marker}
    def existing_file(token):
        if token.startswith('-'): return None
        try:p=(root/token).resolve(strict=True)
        except (OSError,RuntimeError):return None
        return p if p.is_relative_to(root) and p.is_file() else None
    def same_file(token,expected):
        path=existing_file(token)
        return path is not None and path.samefile(expected) and sha(path)==sha(expected)
    def normalized(tokens,target,source):
        need(not markers.intersection(tokens),'unexpected proof marker')
        args=list(tokens);obj=exact_file(root,f'CMakeFiles/{target}.dir/{source}.o');binary=exact_file(root,target)
        objects=[i for i,x in enumerate(args) if existing_file(x)==obj]
        need(len(objects)==1 and args.count('-o')==1,'expected object/output count')
        output=args.index('-o')+1
        need(output<len(args) and same_file(args[output],binary) and objects[0]!=output,'wrong target output/object')
        args[objects[0]]=obj_marker;args[output]=out_marker
        dependency=f'-Wl,--dependency-file=CMakeFiles/{target}.dir/link.d'
        dep_args=[x for x in args if x.startswith('-Wl,--dependency-file=')]
        need(dep_args in ([],[dependency]),'unexpected dependency-output option')
        if dep_args:args[args.index(dependency)]=dep_marker
        count=sum(existing_file(x)==core for x in args)
        need(count==1,'exact one shared core archive required')
        return args,count
    a,ac=normalized(left,'triplebit','src/cli/main.cpp');b,bc=normalized(right,TARGET,SOURCE)
    need(ac==bc==1 and len(a)==len(b),'link operand multiplicity differs')
    for i,(x,y) in enumerate(zip(a,b)):
        if x==y:continue
        p,q=existing_file(x),existing_file(y)
        need(p is not None and q is not None and p.samefile(q) and sha(p)==sha(q),f'unmatched linker operand {i}')
    return ac

def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',required=True,choices=('before','pack','after'));p.add_argument('--input-manifest',type=Path,required=True);p.add_argument('--manifest-sha256',required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    root,m,head,tree=source_proof(a.input_manifest.resolve(strict=True),a.manifest_sha256)
    build=(root/'build').resolve(strict=True);need(build.is_relative_to(root),'build outside workspace')
    state=fingerprint(build,m)
    need(state['files']['libtriplebit_core.a']['sha256']==ORIGINAL_CORE_SHA,'core bytes drift from exact prior W0+S3 artifact')
    if a.phase=='before':
        need(not a.checkpoint.exists() and not a.output.exists(),'checkpoint/output already exists')
        a.checkpoint.write_text(json.dumps({'head':head,'tree':tree,'manifest_sha256':a.manifest_sha256,'state':state},sort_keys=True,indent=2)+'\n');return
    expected=json.loads(a.checkpoint.read_text())
    need(expected=={'head':head,'tree':tree,'manifest_sha256':a.manifest_sha256,'state':state},'existing core/CLI/object/flags/source changed')
    if a.phase=='pack':
        compile_proof=prove_compile(root,build,m)
        left=shlex.split((build/'CMakeFiles/triplebit.dir/link.txt').read_text());right=shlex.split((build/f'CMakeFiles/{TARGET}.dir/link.txt').read_text())
        try:link_count=prove_links(build,left,right)
        except BaseException:
            print(json.dumps({'normal_link':safe_tokens(left),'benchmark_link':safe_tokens(right)},sort_keys=True),flush=True)
            raise
        binary=exact_file(build,TARGET);size=binary.stat().st_size
        need(0<size<=16*1024*1024,'small artifact size bound')
        with binary.open('rb') as f:magic=f.read(20)
        need(magic[:6]==b'\x7fELF\x02\x01' and struct.unpack('<H',magic[18:20])[0]==62,'expected Linux x86_64 ELF64')
        a.output.mkdir();artifact=a.output/TARGET;shutil.copyfile(binary,artifact);artifact.chmod(0o700)
        need(sha(artifact)==sha(binary),'artifact copy differs')
        core=state['files']['libtriplebit_core.a']
        proof={'kind':'w0-fixed-four-graph-short512-benchmark-v1','source':head,'tree':tree,'parent':PARENT,'m1_base':W0_BASE,'input_manifest_sha256':a.manifest_sha256,
            'w0_product':W0_PRODUCT,'w0_product_tree':W0_PRODUCT_TREE,'s3_commit':S3,'s3_tree':S3_TREE,
            'source_combination_tree':SOURCE_COMBINATION_TREE,'product_combination_tree':PRODUCT_COMBINATION_TREE,
            's3_paths':{n:m['files'][n] for n in sorted(S3_PATHS)},'baseline_configuration':BASELINE_CONFIGURATION,
            'benchmark_source':m['files'][SOURCE], 'fixture_generator_source':m['files']['tests/w0_benchmark/generate_fixture.py'],
            'm1_header':m['files']['src/storage/memory_generation.hpp'],'m1_test':m['files']['tests/memory_generation.cpp'],
            'graph_set_header':m['files']['src/storage/memory_graph_set.hpp'],'graph_set_test':m['files']['tests/memory_graph_set.cpp'],'fixture_sha256':'4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb','workers':[1,2,4],'graph_lanes':4,'rows_per_lane':8192,'retention_cap_per_lane':2,'timed_updates':512,
            'timed_updates_per_lane':128,'retained_timed_requests_per_lane':256,'warm_updates':64,
            'original_parent':ORIGINAL_PARENT,'original_parent_tree':ORIGINAL_PARENT_TREE,
            'original_core_sha256':ORIGINAL_CORE_SHA,'original_writer':ORIGINAL_WRITER,'short_final_rdf_sha256':SHORT_FINAL,
            'configuration':state['configuration'],'core_sha256':core['sha256'],'core_size':core['size'],'core_archive_members':state['archive_members'],
            'unchanged_core_cli_objects_and_flags':True,'compile_proof':compile_proof,'common_core_link_count':link_count,'link_inputs_match_except_target_object_output_and_dependency_output':True,
            'verified_after_option_restore':False,'benchmark_executed':False,'files':{TARGET:{'sha256':sha(artifact),'size':size}}}
        (a.output/'manifest.json').write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n');return
    proof_path=a.output/'manifest.json';proof=json.loads(proof_path.read_text())
    need(proof['source']==head and proof['tree']==tree and proof['input_manifest_sha256']==a.manifest_sha256 and not proof['benchmark_executed'] and not proof['verified_after_option_restore'] and proof['s3_commit']==S3 and proof['s3_tree']==S3_TREE and proof['source_combination_tree']==SOURCE_COMBINATION_TREE and proof['product_combination_tree']==PRODUCT_COMBINATION_TREE and proof['baseline_configuration']==BASELINE_CONFIGURATION and proof['original_core_sha256']==ORIGINAL_CORE_SHA and proof['core_sha256']==ORIGINAL_CORE_SHA and proof['short_final_rdf_sha256']==SHORT_FINAL and proof['timed_updates']==512 and proof['timed_updates_per_lane']==128 and proof['retained_timed_requests_per_lane']==256 and proof['warm_updates']==64,'artifact proof identity')
    artifact=a.output/TARGET;need(sha(artifact)==proof['files'][TARGET]['sha256'] and artifact.stat().st_size==proof['files'][TARGET]['size'],'artifact changed during option restore')
    cache=(build/'CMakeCache.txt').read_text().splitlines();need('TRIPLEBIT_W0_CONCURRENT_BENCHMARK:BOOL=OFF' in cache,'benchmark option not restored OFF')
    proof['verified_after_option_restore']=True;proof_path.write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n')
    checksums=a.output/'SHA256SUMS';checksums.write_text(''.join(f'{sha(a.output/name)}  {name}\n' for name in (TARGET,'manifest.json')))
    need(set(p.name for p in a.output.iterdir())=={TARGET,'manifest.json','SHA256SUMS'},'unexpected artifact contents')
    print(json.dumps({k:proof[k] for k in ('source','tree','input_manifest_sha256','core_sha256','common_core_link_count','verified_after_option_restore','benchmark_executed','files')},sort_keys=True),flush=True)

if __name__=='__main__':main()
