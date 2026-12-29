#!/usr/bin/env python3
"""Build provenance checker for the Linux-only W0 fixed graph benchmark validation artifact.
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
PARENT = '1d730b1a5c44a2802ef7362557faf750bbd68248'
W0_BASE = 'c659ad79740804313959d580304361ee31010796'
BRANCH = 'refs/heads/validation/w0-concurrent-benchmark-deps-20261229'

def need(value, why):
    if not value:
        raise RuntimeError(why)

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def command(*args):
    return subprocess.check_output(args, text=True).strip()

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

def source_proof(manifest_path, expected_sha):
    root = Path.cwd().resolve(strict=True)
    need(os.environ.get('RUNNER_OS') == 'Linux' and os.environ.get('GITHUB_EVENT_NAME') == 'push' and
         os.environ.get('GITHUB_REF') == BRANCH, 'wrong validation branch or event')
    head = command('git', 'rev-parse', 'HEAD')
    need(head == os.environ.get('GITHUB_SHA'), 'checkout SHA differs')
    # Read raw commit headers; checkout may be shallow (parent object not local).
    headers = command('git', 'cat-file', '-p', 'HEAD').split('\n\n', 1)[0].splitlines()
    need([line.split()[1] for line in headers if line.startswith('parent ')] == [PARENT], 'wrong sole parent')
    need(command('git','rev-parse',PARENT+'^{tree}') == 'b903385a6c3f1c22bbc34d9df0be09ff6a9e6e65', 'wrong fetched W0 parent tree')
    changed=set(command('git','diff','--name-only','--no-renames',PARENT,head).splitlines())
    need(changed=={'CMakeLists.txt','.github/workflows/ci.yml','tests/w0_benchmark/writer.cpp','tests/w0_benchmark/generate_fixture.py','tests/w0_benchmark/proof.py','tests/w0_benchmark/inputs.json'}, 'unexpected candidate path')
    need(command('git', 'status', '--porcelain', '--untracked-files=no') == '', 'tracked source changed')
    need(sha(manifest_path) == expected_sha, 'input manifest SHA differs')
    manifest = json.loads(manifest_path.read_text())
    need(manifest['parent'] == PARENT and manifest['parent_tree'] == 'b903385a6c3f1c22bbc34d9df0be09ff6a9e6e65' and manifest['m1_base']==W0_BASE and manifest['m1_base_tree']=='e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a', 'wrong source parent manifest')
    fixture=Path(os.environ['RUNNER_TEMP'])/'w0-fixture'/'fixture.json'
    need(sha(fixture)=='4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb','fixture SHA differs')
    fixture_data=json.loads(fixture.read_text())
    writer_source=(root/SOURCE).read_text()
    for lane, data in fixture_data['fixture'].items():
        combined=hashlib.sha256(''.join(data['seed_request_sha256']+[e['request_sha256'] for e in data['edits']]).encode()).hexdigest()
        for digest in [data['initial_rdf_sha256'],data['warm_rdf_sha256'],data['final_rdf_sha256'],combined]:
            need(writer_source.count('"'+digest+'"')==1,'writer fixture pin differs')
        need(data['all_changed_input_bytes']==498160,'fixture byte count')
    need(len(manifest['core_sources']) == 21 and len(set(manifest['core_sources'])) == 21, 'wrong exact core source set')
    for relative,e in manifest['files'].items():
        path = exact_file(root, relative)
        need(path.stat().st_size == e['size'] and sha(path) == e['sha256'] and git_blob(path) == e['blob'], 'source pin differs: '+relative)
    return root, manifest, head, command('git', 'rev-parse', 'HEAD^{tree}')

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
    return {'compiler_sha256':sha(compiler),'compiler_version':command(str(compiler),'--version').splitlines()[0], 'build_type':'Release','generator':'Unix Makefiles'}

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
    need(a['CXX_FLAGS']==b['CXX_FLAGS']==c['CXX_FLAGS'] and a['CXX_DEFINES']==b['CXX_DEFINES'], 'unexpected compile flag/define difference')
    def include_dirs(tokens):
        need(all(t.startswith('-I') and len(t)>2 for t in tokens),'unexpected include operand')
        return [Path(t[2:]).resolve(strict=True) for t in tokens]
    need(include_dirs(a['CXX_INCLUDES'])==[root/'include'] and include_dirs(b['CXX_INCLUDES'])==[root/'src',root/'include'], 'unexpected private include path/order')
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
        proof={'kind':'w0-fixed-four-graph-concurrent-benchmark-v1','source':head,'tree':tree,'parent':PARENT,'m1_base':W0_BASE,'input_manifest_sha256':a.manifest_sha256,
            'benchmark_source':m['files'][SOURCE], 'fixture_generator_source':m['files']['tests/w0_benchmark/generate_fixture.py'],
            'm1_header':m['files']['src/storage/memory_generation.hpp'],'m1_test':m['files']['tests/memory_generation.cpp'],
            'graph_set_header':m['files']['src/storage/memory_graph_set.hpp'],'graph_set_test':m['files']['tests/memory_graph_set.cpp'],'fixture_sha256':'4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb','workers':[1,2,4],'graph_lanes':4,'rows_per_lane':8192,'retention_cap_per_lane':2,'timed_updates':1024,
            'configuration':state['configuration'],'core_sha256':core['sha256'],'core_size':core['size'],'core_archive_members':state['archive_members'],
            'unchanged_core_cli_objects_and_flags':True,'compile_proof':compile_proof,'common_core_link_count':link_count,'link_inputs_match_except_target_object_output_and_dependency_output':True,
            'verified_after_option_restore':False,'benchmark_executed':False,'files':{TARGET:{'sha256':sha(artifact),'size':size}}}
        (a.output/'manifest.json').write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n');return
    proof_path=a.output/'manifest.json';proof=json.loads(proof_path.read_text())
    need(proof['source']==head and proof['tree']==tree and proof['input_manifest_sha256']==a.manifest_sha256 and not proof['benchmark_executed'] and not proof['verified_after_option_restore'],'artifact proof identity')
    artifact=a.output/TARGET;need(sha(artifact)==proof['files'][TARGET]['sha256'] and artifact.stat().st_size==proof['files'][TARGET]['size'],'artifact changed during option restore')
    cache=(build/'CMakeCache.txt').read_text().splitlines();need('TRIPLEBIT_W0_CONCURRENT_BENCHMARK:BOOL=OFF' in cache,'benchmark option not restored OFF')
    proof['verified_after_option_restore']=True;proof_path.write_text(json.dumps(proof,sort_keys=True,indent=2)+'\n')
    checksums=a.output/'SHA256SUMS';checksums.write_text(''.join(f'{sha(a.output/name)}  {name}\n' for name in (TARGET,'manifest.json')))
    need(set(p.name for p in a.output.iterdir())=={TARGET,'manifest.json','SHA256SUMS'},'unexpected artifact contents')
    print(json.dumps({k:proof[k] for k in ('source','tree','input_manifest_sha256','core_sha256','common_core_link_count','verified_after_option_restore','benchmark_executed','files')},sort_keys=True),flush=True)

if __name__=='__main__':main()
