"""Static-only compile pair proof. Does not execute the product or helper."""
import argparse,hashlib,json,re,shlex,subprocess
from pathlib import Path

CORE='src/retrieval/hybrid.cpp src/retrieval/text.cpp src/retrieval/vector.cpp src/rdf/regex.cpp src/rdf/digest.cpp src/rdf/rdf_value.cpp src/rdf/shacl.cpp src/sparql/syntax.cpp src/sparql/sparql_update.cpp src/query/algebra.cpp src/query/execution.cpp src/query/explore.cpp src/query/parallel/parallel_scan.cpp src/query/parallel/query_workers.cpp src/storage/storage.cpp src/storage/wal_changes.cpp src/storage/wal_dictionary.cpp src/storage/scan.cpp src/storage/snapshot.cpp src/storage/dataset_backup.cpp src/storage/dataset_vacuum.cpp'.split()
W='-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION=1'
MAX={'-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1','-DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1','-DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'}


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def call(*cmd):return subprocess.check_output(list(map(str,cmd)),text=True)
def mode(a):
    src,build,out=a.src,a.build,a.out
    assert (out/'build-pipestatus.txt').read_text()=='0\n0\n'
    cc=json.loads((out/'compile_commands.json').read_text());inv={}
    allowed=(MAX if a.stack=='max' else set())|({W} if a.mode=='on' else set())
    for row in cc:
        argv=row.get('arguments') or shlex.split(row['command'])
        if not row['output'].startswith('CMakeFiles/triplebit_core.dir/'):continue
        f=str(Path(row['file']).relative_to(src))
        assert f in CORE and f not in inv and argv[0]==a.compiler
        defs=[x for x in argv if x.startswith(('-DTRIPLEBIT_','-UTRIPLEBIT_'))]
        assert len(defs)==len(allowed) and set(defs)==allowed and '-O3' in argv and '-DNDEBUG' in argv
        assert not any(x.startswith('-fsanitize=') for x in argv)
        assert row['output']=='CMakeFiles/triplebit_core.dir/'+f+'.o'
        inv[f]=argv
    assert set(inv)==set(CORE) and len(inv)==21
    actual={}
    for line in (out/'build.log').read_text().splitlines():
        if not line.startswith(a.compiler+' '):continue
        argv=shlex.split(line)
        if '-c' not in argv:continue
        f=str(Path(argv[argv.index('-c')+1]).relative_to(src))
        if '-MD' in argv:argv.remove('-MD')
        for flag in ('-MT','-MF'):
            if flag in argv:
                i=argv.index(flag);del argv[i:i+2]
        assert f not in actual and argv==inv[f]
        actual[f]=argv
    assert actual==inv
    archive=build/'libtriplebit_core.a';members=call(a.ar,'t',archive).splitlines()
    assert members==[Path(f).name+'.o' for f in CORE] and len(set(members))==21
    objects={};core_dependencies={}
    (out/'deps').mkdir()
    for f,member in zip(CORE,members):
        path=build/'CMakeFiles/triplebit_core.dir'/(f+'.o');raw=path.read_bytes()
        assert raw==subprocess.check_output([a.ar,'p',str(archive),member])
        objects[f]={'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'member':member}
        dep=path.with_suffix(path.suffix+'.d');dep_bytes=dep.read_bytes()
        saved=out/'deps'/(f+'.o.d');saved.parent.mkdir(parents=True,exist_ok=True);saved.write_bytes(dep_bytes)
        flat=dep_bytes.decode('utf-8','strict').replace('\\\n',' ').splitlines()[0]
        target,inputs=flat.split(':',1)
        assert shlex.split(target)==['CMakeFiles/triplebit_core.dir/'+f+'.o']
        local=[]
        for x in shlex.split(inputs):
            q=Path(x)
            if q.is_relative_to(src):local.append(str(q.relative_to(src)))
        assert f in local and len(local)==len(set(local))
        core_dependencies[f]={'repo_inputs':sorted(local),'raw_sha256':hashlib.sha256(dep_bytes).hexdigest()}
    links=[shlex.split(line) for line in (out/'link.txt').read_text().splitlines()]
    assert len(links)==2 and Path(links[0][0]).resolve()==Path(a.ar).resolve() and Path(links[1][0]).resolve()==Path(a.ranlib).resolve()
    assert links[0][2]=='libtriplebit_core.a' and links[0][3:]==['CMakeFiles/triplebit_core.dir/'+f+'.o' for f in CORE]
    assert links[1][1:]==['libtriplebit_core.a']
    helper=build/'wri_helper.o';binary=build/'wri_timing'
    helper_compile=json.loads((out/'helper-compile.json').read_text())
    helper_link=json.loads((out/'helper-link.json').read_text())
    common=[a.compiler,'-std=c++20','-O3','-DNDEBUG','-pthread','-I'+str(src/'include')]
    assert helper_compile==common+['-MMD','-MP','-MF',str(build/'wri_helper.d'),'-c',str(src/'tests/wri_resident_timing.cpp'),'-o',str(helper)]
    assert helper_link==[a.compiler,'-pthread',str(helper),str(archive),'-lcrypto','-lpcre2-8','-o',str(binary)]
    # -MMD -MP creates one primary dependency record, then phony targets.
    deps=(build/'wri_helper.d').read_text().replace('\\\n',' ').splitlines()[0]
    target,inputs=deps.split(':',1)
    assert shlex.split(target)==[str(helper)]
    assert set(shlex.split(inputs))=={str(src/'tests/wri_resident_timing.cpp'),str(src/'include/triplebit.hpp')}
    nm=call(a.nm,'-uC',helper);(out/'helper.nm.txt').write_text(nm)
    raw_nm=call(a.nm,'-u',helper);(out/'helper.nm.raw.txt').write_text(raw_nm)
    symbols=[line.split()[-1] for line in raw_nm.splitlines() if line.split()]
    direct={'read','write'}
    assert direct<=set(symbols)
    banned=re.compile(r'^(?:open(?:64|at|at64)?|creat(?:64)?|close|fopen(?:64)?|fdopen|freopen|fclose|dup(?:2|3)?|pipe(?:2)?|socket(?:pair)?|connect|accept(?:4)?|bind|listen|fork|vfork|exec\w*|spawn\w*|system|popen|mkstemp\w*|mkdtemp|tmpfile\w*|mkdir\w*|unlink\w*|rename\w*|stat\w*|lstat\w*|fstat\w*|readlink\w*|getpid|mmap\w*|munmap|dlopen|fcntl\w*|ioctl|opendir|closedir|chmod\w*|chown\w*|truncate\w*|ftruncate\w*|pread\w*|pwrite\w*|lseek\w*|fsync|fdatasync)(?:@.*)?$')
    assert not any(banned.fullmatch(x) for x in symbols),symbols
    assert not re.search(r'std::filesystem|basic_(?:i|o)?fstream|triplebit::Store::(?:open|save|build_snapshot|edit_snapshot|update_snapshot|checkpoint|begin|backup|restore)',nm)
    for symbol in ('triplebit::Store::build(','triplebit::Store::select(','triplebit::Store::profile(','triplebit::parse_query('):
        assert symbol in nm,symbol
    # Linked core includes disk-capable code; this is only a direct helper-object
    # symbol proof. Runtime still requires the independently enforced original guard.
    dyn=call(a.readelf,'-d',binary);header=call(a.readelf,'-h',binary);prog=call(a.readelf,'-l',binary)
    (out/'elf-dynamic.txt').write_text(dyn);(out/'elf-header.txt').write_text(header);(out/'elf-program.txt').write_text(prog)
    needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dyn)
    allowed_libs={'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libgcc_s.so.1','libc.so.6','libm.so.6','libpthread.so.0'}
    assert {'libcrypto.so.3','libpcre2-8.so.0','libstdc++.so.6','libc.so.6'}<=set(needed)<=allowed_libs and len(set(needed))==len(needed)
    assert 'ELF64' in header and 'Advanced Micro Devices X86-64' in header and '/lib64/ld-linux-x86-64.so.2' in prog
    assert not re.search(r'\((?:RPATH|RUNPATH)\)',dyn)
    proof=dict(objects=objects,archive_sha256=sha(archive),members=members,core_invocations=inv,actual_core_invocations=actual,core_dependencies=core_dependencies,archive_links=links,
               helper_sha256=sha(helper),helper_bytes=helper.stat().st_size,helper_compile=helper_compile,helper_link=helper_link,
               helper_dependencies=sorted(shlex.split(inputs)),helper_undefined=symbols,helper_nm_sha256=sha(out/'helper.nm.txt'),
               binary_sha256=sha(binary),binary_bytes=binary.stat().st_size,needed=needed)
    (out/'proof.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
    print('WRI_COMPILE_ONLY_STATIC_EXACT',a.stack,a.mode,proof['archive_sha256'],proof['helper_sha256'],proof['binary_sha256'])

def compare(root):
    records={m:json.loads((root/m/'proof.json').read_text()) for m in ('old','off','on')}
    old,off,on=[records[m] for m in ('old','off','on')]
    assert old==off,'clean c488 versus WRI OFF must be byte/recipe identical'
    changed={f for f in CORE if off['objects'][f]!=on['objects'][f]}
    eligible={f for f in CORE if all('src/storage/graph.hpp' in v['core_dependencies'][f]['repo_inputs'] for v in (off,on))}
    assert 'src/storage/scan.cpp' in changed and changed<=eligible,(changed,eligible)
    for f in CORE:
        if f!='src/storage/scan.cpp':assert off['core_dependencies'][f]==on['core_dependencies'][f]
    for f in CORE:
        assert off['core_invocations'][f]==[x for x in on['core_invocations'][f] if x!=W]
    for key in ('members','archive_links','helper_sha256','helper_bytes','helper_compile','helper_link','helper_dependencies','helper_undefined','helper_nm_sha256','needed'):
        assert off[key]==on[key],key
    assert off['archive_sha256']!=on['archive_sha256'] and off['binary_sha256']!=on['binary_sha256']
    (root/'pair-proof.json').write_text(json.dumps({'old_off_core_equal':True,'changed_core':sorted(changed),'graph_header_dependent':sorted(eligible),'native_execution':False},sort_keys=True)+'\n')
    print('WRI_COMPILE_PAIR_EXACT old/off21 objects archive helper binary equal; ON changed graph-header-dependent objects',sorted(changed),'no native')

def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['mode','compare'])
    p.add_argument('--src',type=Path);p.add_argument('--build',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=['old','off','on']);p.add_argument('--stack',choices=['default','max'])
    for n in ('compiler','ar','ranlib','nm','readelf'):p.add_argument('--'+n)
    a=p.parse_args()
    if a.phase=='compare':compare(a.out)
    else:mode(a)
if __name__=='__main__':main()
