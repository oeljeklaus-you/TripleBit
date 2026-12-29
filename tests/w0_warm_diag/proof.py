#!/usr/bin/env python3
"""Build provenance for the Linux-only W0 warm diagnostic. Build only, no native workload."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess

TARGET = 'triplebit_w0_warm_diagnostic'
SOURCE = 'tests/w0_benchmark/warm_diagnostic.cpp'
PARENT = 'ac9dbb4140525bbd7e50972cd3349577878e1458'
W0_BASE = 'c659ad79740804313959d580304361ee31010796'
BRANCH = 'refs/heads/validation/w0-warm-attribution-cachetype-20261229'
PARENT_TREE = '1163600d5b005c2ade9a73f59a64c28fc970f78d'
SOURCE_TREE = 'f08b4b96890c1f7829bb1e5f99881559cdb0ccb4'
MACRO = '-DTRIPLEBIT_PRIVATE_W0_WARM_DIAG=1'
PREFIX = 'tests/w0_warm_diag/'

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

def source_proof(manifest_path,expected_sha):
    root=Path.cwd().resolve(strict=True)
    need(os.environ.get('RUNNER_OS')=='Linux' and os.environ.get('GITHUB_EVENT_NAME')=='push' and
         os.environ.get('GITHUB_REF')==BRANCH,'wrong branch/event')
    head=command('git','rev-parse','HEAD');need(head==os.environ.get('GITHUB_SHA'),'checkout SHA differs')
    headers=command('git','cat-file','-p','HEAD').split('\n\n',1)[0].splitlines()
    need([line.split()[1] for line in headers if line.startswith('parent ')]==[PARENT],'wrong sole parent')
    need(command('git','rev-parse',PARENT+'^{tree}')==PARENT_TREE,'wrong parent tree')
    need(command('git','status','--porcelain','--untracked-files=no')=='','dirty tracked source')
    need(sha(manifest_path)==expected_sha,'input manifest SHA differs')
    m=json.loads(manifest_path.read_text())
    need(m['parent']==PARENT and m['parent_tree']==PARENT_TREE and m['source_tree']==SOURCE_TREE and
         m['m1_base']==W0_BASE and m['w0_base']=='1d730b1a5c44a2802ef7362557faf750bbd68248','manifest identity')
    changed=set(command('git','diff','--name-only','--no-renames',PARENT,head).splitlines())
    need(changed==set(m['changed_paths']) and len(changed)==11,'unexpected candidate changed paths')
    parent=read_tree(PARENT);exact=read_tree(head);tree=command('git','rev-parse','HEAD^{tree}')
    need(len(parent)==1494 and tree_hash(parent)==PARENT_TREE and len(exact)==1501 and tree_hash(exact)==tree,'full tree inventory')
    product=dict(parent)
    need(set(m['source_paths'])=={'CMakeLists.txt','src/storage/memory_generation.hpp','src/storage/snapshot.cpp','src/storage/w0_warm_diagnostic.hpp',SOURCE},'exact diagnostic source scope')
    for n in m['source_paths']:product[n]=exact[n]
    need(len(product)==1496 and tree_hash(product)==SOURCE_TREE,'exact diagnostic product-only tree')
    need(set(m['files'])>=changed-{'.github/workflows/ci.yml',PREFIX+'inputs.json'},'changed source missing pin')
    for relative,e in m['files'].items():
        path=exact_file(root,relative)
        need(path.stat().st_size==e['size'] and sha(path)==e['sha256'] and git_blob(path)==e['blob'] and
             exact[relative]=={'mode':e['mode'],'blob':e['blob']},'source pin differs: '+relative)
    fixture=Path(os.environ['RUNNER_TEMP'])/'w0-warm-fixture'/'fixture.json'
    need(sha(fixture)=='4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb','fixture SHA differs')
    data=json.loads(fixture.read_text());writer=(root/SOURCE).read_text()
    for lane,v in data['fixture'].items():
        combined=hashlib.sha256(''.join(v['seed_request_sha256']+[e['request_sha256'] for e in v['edits']]).encode()).hexdigest()
        for digest in [v['initial_rdf_sha256'],v['warm_rdf_sha256'],v['final_rdf_sha256'],combined]:
            need(writer.count('"'+digest+'"')==1,'fixture pin differs')
        need(v['all_changed_input_bytes']==498160,'fixture byte count')
    need(len(m['core_sources'])==21 and len(set(m['core_sources']))==21,'exact core inventory')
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
    wanted=('CMAKE_CXX_COMPILER:FILEPATH=','CMAKE_CXX_COMPILER:STRING=','CMAKE_BUILD_TYPE:STRING=','CMAKE_GENERATOR:INTERNAL=')
    cache=dict(line.split('=',1) for line in (build/'CMakeCache.txt').read_text().splitlines() if line.startswith(wanted))
    need(cache.get('CMAKE_BUILD_TYPE:STRING')=='Release' and cache.get('CMAKE_GENERATOR:INTERNAL')=='Unix Makefiles', 'unexpected build configuration')
    compiler_paths=[cache[k] for k in ('CMAKE_CXX_COMPILER:FILEPATH','CMAKE_CXX_COMPILER:STRING') if k in cache]
    need(len(compiler_paths)==1,'C++ compiler cache identity')
    compiler=Path(compiler_paths[0]).resolve(strict=True)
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
    need(a['CXX_FLAGS']==b['CXX_FLAGS']==c['CXX_FLAGS']==['-O3','-DNDEBUG','-std=c++20'] and a['CXX_DEFINES']==b['CXX_DEFINES']==c['CXX_DEFINES']==[MACRO], 'unexpected compile flag/define difference')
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
    expected={SOURCE,'src/storage/memory_graph_set.hpp','src/storage/memory_generation.hpp','src/storage/memory_session.hpp','src/storage/w0_warm_diagnostic.hpp','include/triplebit.hpp'}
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

def configured(root,build,m):
    cache=(build/'CMakeCache.txt').read_text().splitlines()
    for flag in ('BUILD_TESTING:BOOL=OFF','TRIPLEBIT_INSTALL_MEMORY_EXPLORER:BOOL=OFF',
                 'TRIPLEBIT_W0_CONCURRENT_BENCHMARK:BOOL=OFF','TRIPLEBIT_W0_WARM_DIAGNOSTIC:BOOL=ON',
                 'CMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON'):
        need(flag in cache,'configuration missing '+flag)
    entries=json.loads((build/'compile_commands.json').read_text())
    excluded={'tests/benchmark.cpp','tests/parallel_matrix.cpp','tests/benchmark_vectors.cpp',
              'tests/benchmark_retrieval.cpp','tests/benchmark_eager_metadata_counts.cpp'}
    wanted=set(m['core_sources'])|{'src/cli/main.cpp',SOURCE}|excluded
    seen=set();drivers=set()
    for e in entries:
        source=Path(e['file']).resolve(strict=True).relative_to(root).as_posix()
        need(source not in seen,'duplicate configured TU');seen.add(source)
        argv=e.get('arguments') or shlex.split(e['command'])
        need(argv and not any(x.startswith('@') for x in argv),'unexpected compiler response')
        definitions=[];i=1
        while i<len(argv):
            x=argv[i];i+=1
            if x in ('-D','-U'):
                need(i<len(argv),'missing compiler definition value');x+=argv[i];i+=1
            if x.startswith(('-D','-U')):definitions.append(x)
        need(definitions==[MACRO,'-DNDEBUG'] and all(x in argv for x in ('-O3','-DNDEBUG','-std=c++20','-c','-o')), 'wrong macro/release configuration '+source)
        # -DNDEBUG is a compiler optimization definition carried by CXX_FLAGS.
        need(Path(e['directory']).resolve(strict=True).is_relative_to(build),'compile directory outside build')
        drivers.add(str(Path(argv[0]).resolve(strict=True)))
    need(seen==wanted and len(seen)==28 and len(drivers)==1,'configured TU inventory/driver')
    driver=Path(next(iter(drivers)))
    need(sha(driver)==compiler_config(build)['compiler_sha256'],'configured driver byte identity')
    actual={p.relative_to(build).as_posix() for p in build.rglob('*.o')}
    expected={'CMakeFiles/triplebit_core.dir/'+src+'.o' for src in m['core_sources']}|{
        'CMakeFiles/triplebit.dir/src/cli/main.cpp.o',f'CMakeFiles/{TARGET}.dir/{SOURCE}.o'}
    need(expected<=actual and all('/CompilerIdCXX/' in p for p in actual-expected),'built unexpected object')
    for n in m['core_sources']:
        member=Path(n).name+'.o'
        raw=subprocess.check_output(['ar','p',str(build/'libtriplebit_core.a'),member],timeout=30)
        need(hashlib.sha256(raw).hexdigest()==sha(build/('CMakeFiles/triplebit_core.dir/'+n+'.o')),'archive/member mismatch')
    return {'configured_tus':len(seen),'built_core_tus':21,'built_cli_targets':2,'macro':MACRO,'compile_driver_count':len(drivers)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--phase',required=True,choices=('before','pack'))
    p.add_argument('--input-manifest',type=Path,required=True);p.add_argument('--manifest-sha256',required=True)
    p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--diagnostic-build',type=Path,required=True)
    a=p.parse_args();need(__debug__ and not os.environ.get('PYTHONOPTIMIZE'),'unoptimized proof')
    root,m,head,tree=source_proof(a.input_manifest.resolve(strict=True),a.manifest_sha256)
    stock=(root/'build').resolve(strict=True);need(stock.is_relative_to(root),'stock build outside workspace')
    tmp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    for path in (a.checkpoint,a.output,a.diagnostic_build):
        need(path.resolve().parent==tmp,'private proof path outside RUNNER_TEMP')
    cache=(stock/'CMakeCache.txt').read_text().splitlines()
    need('TRIPLEBIT_W0_CONCURRENT_BENCHMARK:BOOL=OFF' in cache and
         'TRIPLEBIT_W0_WARM_DIAGNOSTIC:BOOL=OFF' in cache and
         not (stock/f'CMakeFiles/{TARGET}.dir').exists(),'stock options not OFF')
    stock_flags=flag_map(stock/'CMakeFiles/triplebit.dir/flags.make')
    stock_core=flag_map(stock/'CMakeFiles/triplebit_core.dir/flags.make')
    need(stock_flags['CXX_DEFINES']==stock_core['CXX_DEFINES']==[] and
         stock_flags['CXX_FLAGS']==stock_core['CXX_FLAGS']==['-O3','-DNDEBUG','-std=c++20'],'stock compiler flags')
    state=fingerprint(stock,m)
    proof_head={'head':head,'tree':tree,'manifest_sha256':a.manifest_sha256,'state':state}
    if a.phase=='before':
        need(not a.checkpoint.exists() and not a.output.exists() and not a.diagnostic_build.exists(),'private path already exists')
        with a.checkpoint.open('x') as f:json.dump(proof_head,f,sort_keys=True,indent=2);f.write('\n')
        return
    need(json.loads(a.checkpoint.read_text())==proof_head,'ordinary core/CLI/flags/tree changed')
    build=a.diagnostic_build.resolve(strict=True);need(build.parent==tmp and build!=stock,'diagnostic build not isolated')
    diag=fingerprint(build,m)
    need(diag['configuration']==state['configuration'],'diagnostic C++ compiler or config differs')
    # Prove configured macros and exact actual core archive members separately from link operands.
    db=configured(root,build,m)
    compile_proof=prove_compile(root,build,m)
    left=shlex.split((build/'CMakeFiles/triplebit.dir/link.txt').read_text())
    right=shlex.split((build/f'CMakeFiles/{TARGET}.dir/link.txt').read_text())
    try:link_count=prove_links(build,left,right)
    except BaseException:
        print(json.dumps({'cli_link':safe_tokens(left),'diagnostic_link':safe_tokens(right)},sort_keys=True),flush=True)
        raise
    binary=exact_file(build,TARGET);size=binary.stat().st_size
    need(0<size<=16*1024*1024,'artifact size')
    with binary.open('rb') as f:magic=f.read(20)
    need(magic[:6]==b'\x7fELF\x02\x01' and struct.unpack('<H',magic[18:20])[0]==62,'expected ELF64 x86-64')
    a.output.mkdir(mode=0o700);artifact=a.output/TARGET
    shutil.copyfile(binary,artifact);artifact.chmod(0o700);need(sha(artifact)==sha(binary),'artifact copy differs')
    proof={'kind':'w0-warm-attribution-build-only-v1','source':head,'tree':tree,'parent':PARENT,
           'parent_tree':PARENT_TREE,'source_tree':SOURCE_TREE,'w0_base':m['w0_base'],'m1_base':W0_BASE,
           'input_manifest_sha256':a.manifest_sha256,'diagnostic_source':m['files'][SOURCE],
           'diagnostic_header':m['files']['src/storage/w0_warm_diagnostic.hpp'],
           'm1_header':m['files']['src/storage/memory_generation.hpp'],'snapshot_source':m['files']['src/storage/snapshot.cpp'],
           'original_benchmark_source':m['files']['tests/w0_benchmark/writer.cpp'],
           'verification_source':m['files'][PREFIX+'verify_diagnostic.py'],
           'fixture_generator_source':m['files']['tests/w0_benchmark/generate_fixture.py'],
           'fixture_sha256':'4987a4f8a4d0453d38872ea2f105d2a18e8f9917ec4267ea771085f279a15cfb',
           'workers':[1,2,4],'graph_lanes':4,'rows_per_lane':8192,'warm_updates_per_lane':16,'warm_updates_total':64,
           'timed_updates':0,'retention_cap_per_lane':2,'required_rlimit_as_soft_bytes':256*1024*1024,
           'required_rlimit_as_hard_bytes':1024*1024*1024,'configuration':diag['configuration'],
           'stock_core_sha256':state['files']['libtriplebit_core.a']['sha256'],
           'diagnostic_core_sha256':diag['files']['libtriplebit_core.a']['sha256'],
           'core_archive_members':diag['archive_members'],'ordinary_core_cli_objects_flags_unchanged':True,
           'diagnostic_build_isolated':True,'compile_proof':compile_proof,'configured_scope':db,
           'common_core_link_count':link_count,'link_inputs_match_except_target_object_output_and_dependency_output':True,
           'native_workload_executed':False,'benchmark_executed':False,
           'files':{TARGET:{'sha256':sha(artifact),'size':size}}}
    with (a.output/'manifest.json').open('x') as f:json.dump(proof,f,sort_keys=True,indent=2);f.write('\n')
    with (a.output/'SHA256SUMS').open('x') as f:
        f.write(''.join(f'{sha(a.output/name)}  {name}\n' for name in (TARGET,'manifest.json')))
    need(set(p.name for p in a.output.iterdir())=={TARGET,'manifest.json','SHA256SUMS'},'artifact contents')
    print(json.dumps({k:proof[k] for k in ('source','tree','input_manifest_sha256','diagnostic_core_sha256','common_core_link_count','ordinary_core_cli_objects_flags_unchanged','native_workload_executed','benchmark_executed','files')},sort_keys=True),flush=True)
if __name__=='__main__':main()
