"""Exact source and static-only private finite SMF qualification. No helper invocation."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess
import apc_finite_write_compile_verify as prior
BASE="58fcb521da8535b4f4db0e645e08f91d5b11c83b"
TREE="842da9643be0f8d52577104f34ef1e6a8d6d6c3a"
SCOPE="Private finite stable-maps FD3 accepted-write U/D/H timing binaries: compile/link/static proof only; no executable invocation. Original 52881674591 correctness and prior timeout/HOLD retained; harmless 52897056247 stable FD3 only. Same 128 bursts/arm, P concurrent preparation permitted, M matched serial, S ordinary sequential. Separate diagnostic binary; no performance or production claim."
PINS={"CMakeLists.txt":"5de10074d04230f5667e69267cfd10ecbf99e710","src/storage/apc_owner_reference.hpp":"9063f6159d158b232c0c37597a6eddde5981f1dd","src/storage/memory_session.hpp":"a4c2acfccea02fc98ee9384549dab4208286450b","src/storage/snapshot.cpp":"c90195389bac0e379dc1017ae22acfa3e11ee351","tests/tipf_reference.cpp":"05cf7e49f85236a32437e434ed3d4d63031afe9c","src/storage/graph.hpp":"ca2ad40373366e810a61355f9fb5a8fc46b684d9","src/storage/storage.cpp":"d554e9f8c0652c876808aa70ad4330d767750f2d","src/sparql/sparql_update.cpp":"26be0f97d3bad3974512c2dc3974b8e4bed7036d","src/storage/memory_generation.hpp":"e037c84c4589a97a40f201302a95ba5e75d90129","src/storage/scan.cpp":"276252ff9cd0266ff87ba001389fcfefb1435e4b","include/triplebit.hpp":"a895d81d6bfe0f152df867de6932a3def692a63c",".github/workflows/ci.yml":"85eacfb2c42faf0c1478fc6a195d05f808180f20","tests/apc_payload_pool_reference.hpp":"ecf08a76723480017cb34cef88161fe169dc71b4","tests/apc_payload_pool_trial.hpp":"a76f7253b84c4f99753e011cbb20fe9cd8e8acee","src/storage/apc_block_codec_reference.hpp":"80abea07540d3302e6bf29cd86135a59fb189f2a","tests/apc_block_codec_trial.hpp":"cf96c0bbb5a82c96cfd862db9946d05273428194","src/storage/apc_block_view_range.hpp":"e189e605e6d2bdd7050b2edce5c09be79957dbdc","tests/apc_block_view_trial.hpp":"177c064d3436aad0633f5127def19eb8bcff623c","tests/apc_resident_block_view_trial.hpp":"346f9926016dc4862ea6c7b696661b3fc35a5607","tests/apc_finite_write_correctness.cpp":"e04ae2bf926eac01176da5668f6a1d79b706484e","tests/apc_finite_write_trial.inc":"78ba3d1287d7a46f6e054f3754837fcb95e8d68f","tests/apc_finite_write_bench_main.hpp":"75b460d33a4f149dc67cdecb9ade69ced43e74c8","tests/apc_finite_write_official_bench.cpp":"17cdd904aedea23ba45ca1a01e0f49696e21f548","tests/apc_finite_write_diagnostic_bench.cpp":"c3af1dd9161ad97b446f440f664d0c7080dca5a0","tests/apc_finite_write_compile_verify.py":"84ab407ce77d846b034b0a5aaad5dcabd6001d1b","tests/apc_finite_stable_maps_compile_verify.py":"1a017d12bd5fcb2f4590813fe896fcb866d27be0",".github/workflows/apc-pbp-finite-stable-maps-compile.yml":"3a504fbf08ea9577a9b5329388c07063e1544235"}
CHANGED=[".github/workflows/apc-pbp-finite-stable-maps-compile-observed-symbols.yml","tests/apc_finite_stable_maps_compile_observed_symbols_verify.py"]
CORE_OBJECTS=json.loads("{\"src/query/algebra.cpp\":{\"bytes\":779280,\"member\":\"algebra.cpp.o\",\"sha256\":\"4676150e5ae2ba62b2f49e02facff2124f9ae06d252edeb92dd8b7eca17915e4\"},\"src/query/execution.cpp\":{\"bytes\":313488,\"member\":\"execution.cpp.o\",\"sha256\":\"447e65e0e027c4b1cb4ac4c02d5fed12d8f2a2bf792ccfb5a330e8d6d0f9326b\"},\"src/query/explore.cpp\":{\"bytes\":167800,\"member\":\"explore.cpp.o\",\"sha256\":\"fff879f137a22e292453a70365659a24c50c0a36234e6643b36c62f3e541319b\"},\"src/query/parallel/parallel_scan.cpp\":{\"bytes\":54400,\"member\":\"parallel_scan.cpp.o\",\"sha256\":\"b13d3d5aad037420ac377bef9108432e434f3a228143d3a8dd48bf33dab850f2\"},\"src/query/parallel/query_workers.cpp\":{\"bytes\":81208,\"member\":\"query_workers.cpp.o\",\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"src/rdf/digest.cpp\":{\"bytes\":8136,\"member\":\"digest.cpp.o\",\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"src/rdf/rdf_value.cpp\":{\"bytes\":135768,\"member\":\"rdf_value.cpp.o\",\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"src/rdf/regex.cpp\":{\"bytes\":23224,\"member\":\"regex.cpp.o\",\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"src/rdf/shacl.cpp\":{\"bytes\":404328,\"member\":\"shacl.cpp.o\",\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"src/retrieval/hybrid.cpp\":{\"bytes\":157928,\"member\":\"hybrid.cpp.o\",\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"src/retrieval/text.cpp\":{\"bytes\":183360,\"member\":\"text.cpp.o\",\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"src/retrieval/vector.cpp\":{\"bytes\":181280,\"member\":\"vector.cpp.o\",\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"src/sparql/sparql_update.cpp\":{\"bytes\":78976,\"member\":\"sparql_update.cpp.o\",\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"src/sparql/syntax.cpp\":{\"bytes\":405680,\"member\":\"syntax.cpp.o\",\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"src/storage/dataset_backup.cpp\":{\"bytes\":52792,\"member\":\"dataset_backup.cpp.o\",\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"src/storage/dataset_vacuum.cpp\":{\"bytes\":77568,\"member\":\"dataset_vacuum.cpp.o\",\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"src/storage/scan.cpp\":{\"bytes\":66440,\"member\":\"scan.cpp.o\",\"sha256\":\"85253f2895695d434cda668b1948b51f3a272fd71ce9c378897de93278b98d62\"},\"src/storage/snapshot.cpp\":{\"bytes\":2551784,\"member\":\"snapshot.cpp.o\",\"sha256\":\"fe1234791d03c11d6a8673468e4e51dd78bc520f773233e6f12a5288fa201a68\"},\"src/storage/storage.cpp\":{\"bytes\":195328,\"member\":\"storage.cpp.o\",\"sha256\":\"fde05b2f8faa440837469ba0ac7238e02ad8f6ffe7ad95873386a7b0f79a64e7\"},\"src/storage/wal_changes.cpp\":{\"bytes\":61896,\"member\":\"wal_changes.cpp.o\",\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"src/storage/wal_dictionary.cpp\":{\"bytes\":51256,\"member\":\"wal_dictionary.cpp.o\",\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}}")
SYMBOLS={"helper":{"count":129,"sha256":"43112238b4611797cbc7c125f0c5964b3d2144c04e9a7c6fda7f7bf964b902d3"},"elf":{"count":285,"sha256":"cb34d4a3bc5513530764ca66db738bd90847f40971014e2ab52e34544b2ec936"}}
TARGETS=prior.TARGET_ORDER
SHA=prior.SHA
need=prior.need
git=prior.git
def source():
    need(git('show','-s','--format=%P','HEAD').decode().strip()==BASE,'exact sole previously compiled parent')
    need(git('rev-parse','HEAD^^{tree}').decode().strip()==TREE,'exact parent tree')
    subprocess.run(['git','diff','--check','HEAD^','HEAD'],check=True)
    need(sorted(git('diff','--name-only','--no-renames','HEAD^','HEAD').decode().splitlines())==CHANGED,'exact only two new observed-symbol validation files; no product changes')
    for p,h in PINS.items():need(prior.blob(Path(p).read_bytes())==h,'exact source blob '+p)
    # Byte identity of all inherited workflows is implied by the exact change inventory.
def symbol_proof(text,which):
    rows=[line.split() for line in text.splitlines()]
    need(all(len(x)==2 and x[0] in ('U','w','v') for x in rows),'exact undefined symbol grammar '+which)
    need(len(rows)==len(set(tuple(x) for x in rows)),'unique undefined symbol '+which)
    canonical=json.dumps(sorted(rows),separators=(',',':')).encode()
    need(len(rows)==SYMBOLS[which]['count'] and SHA(canonical)==SYMBOLS[which]['sha256'],'exact old actual undefined set with sole source-derived custody delta '+which)
    return {'count':len(rows),'sha256':SHA(canonical)}
def literal_dependency_recipe(out):
    # The inherited exact recipe receiver removes the dependency block before
    # comparing configured argv. Additionally require its actual observed
    # position, immediately before -o, as in the original closed build log.
    compiler='/usr/bin/x86_64-linux-gnu-g++-13'
    actual,linked,archive=prior.recipe_evidence('on',compiler,prior.AR,prior.RANLIB,out)
    build=json.loads((out/'compile_commands.json').read_text())[0]['directory']
    parsed,grammar=prior.parse_build_log((out/'build.txt').read_text().splitlines(),compiler,build,prior.TARGET_ORDER,set(actual))
    for obj in actual:
        matches=[a for a in parsed['driver'] if a.count('-o')==1 and '-c' in a and a[a.index('-o')+1]==obj]
        need(len(matches)==1,'exact literal selected recipe '+obj)
        a=matches[0];k=a.index('-MD')
        need(k+5==a.index('-o') and a[k:k+5]==['-MD','-MT',obj,'-MF',obj+'.d'],'literal dependency block immediately before -o '+obj)
    return True
def static(out):
    need(literal_dependency_recipe(out),'actual literal dependency recipe position')
    need((out/'scope.txt').read_text()==SCOPE+'\n','exact static-only scope')
    need((out/'tools.sha256').read_text().splitlines()==[
        '1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769  /usr/bin/x86_64-linux-gnu-g++-13',
        '1353e9bdd29a7295c7226bf6c63abccce056d8cac31f112e5cdbecc3f28c2769  /usr/bin/x86_64-linux-gnu-g++-13',
        'b915d4505160f07a77be56ae2a8d50b9df4a4a8b2875c81fc00ec79470054eac  /usr/bin/x86_64-linux-gnu-ar',
        '0593498945113466892cff38f6a2b5b63357579202cc1ddcc3d230f5872200a8  /usr/bin/x86_64-linux-gnu-ranlib'],'exact prior actual Release tools')
    records=json.loads((out/'actual-build.json').read_text())
    need(records['archive_sha256']=="4ff2f0e2c6cb6f423e76a18204a0865b3cd2b9ad95528fd575db92bd9deca5a3" and records['objects']==CORE_OBJECTS,'all21 old actual core object hash/size/member and raw archive equality')
    build=Path('build'); archive=(build/'libtriplebit_core.a').read_bytes()
    need(SHA(archive)==records['archive_sha256'],'actual raw core archive')
    data={};pending={};all_text={}
    # Materialize all bounded raw text before enforcing exact symbol gates.
    for t in TARGETS:
        exe=build/t;obj=build/'CMakeFiles'/(t+'.dir')/'tests'/('apc_finite_write_'+('official' if 'official' in t else 'diagnostic')+'_bench.cpp.o')
        b=exe.read_bytes();o=obj.read_bytes();need(len(b)>0 and len(o)>0,'actual compiled binary/object')
        pending[t]=(b,o);texts={}
        for name,argv in [('elf-header',['readelf','-h',str(exe)]),('elf-program',['readelf','-lW',str(exe)]),('elf-dynamic',['readelf','-dW',str(exe)]),('helper-undefined',['nm','-u',str(obj)]),('elf-undefined',['nm','-D','-u',str(exe)])]:
            q=subprocess.check_output(argv);need(0<len(q)<=1024*1024,'bounded static text '+name);(out/(t+'.'+name+'.txt')).write_bytes(q);texts[name]=q.decode()
        all_text[t]=texts
    need(sum(q.stat().st_size for q in out.rglob('*') if q.is_file())<=28*1024*1024,'bounded text evidence')
    for t,texts in all_text.items():
        b,o=pending[t]
        h=texts['elf-header'];need('ELF64' in h and 'Advanced Micro Devices X86-64' in h and re.search(r'Type:\s+DYN',h) is not None,'actual x86-64 PIE executable')
        seg=texts['elf-program'];stk=[s for s in seg.splitlines() if 'GNU_STACK' in s];need(len(stk)==1 and ' RWE ' not in stk[0] and ' RW ' in stk[0],'actual NX stack')
        need('[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]' in seg,'exact Linux interpreter')
        dy=texts['elf-dynamic'];need('(RPATH)' not in dy and '(RUNPATH)' not in dy,'no dynamic path override')
        libs=re.findall(r'\(NEEDED\).*?\[(.*?)\]',dy)
        need(libs==['libpcre2-8.so.0','libcrypto.so.3','libstdc++.so.6','libm.so.6','libgcc_s.so.1','libc.so.6'],'exact prior actual ordered system ABI libs')
        syms={k:symbol_proof(texts[k+'-undefined'],k) for k in ('helper','elf')}
        data[t]={'bytes':len(b),'sha256':SHA(b),'object_bytes':len(o),'object_sha256':SHA(o),'libs':sorted(libs),'symbols':syms,'static_text_sha256':{n:SHA(q.encode()) for n,q in texts.items()}}
    need(len({x['sha256'] for x in data.values()})==2,'distinct official and diagnostic binary')
    prior_total=sum(q.stat().st_size for q in out.rglob('*') if q.is_file())
    payload_bytes=len(archive)+sum(len(b)+len(o) for b,o in pending.values())
    need(prior_total+payload_bytes+65536<=28*1024*1024,'preflight complete artifact cap with manifest reserve')
    # Only after all gates pass may raw compiled products be uploaded.
    artifact=out/'payload';artifact.mkdir()
    (artifact/'libtriplebit_core.a').write_bytes(archive)
    for t,(b,o) in pending.items():
        (artifact/t).write_bytes(b);(artifact/t).chmod(0o755);(artifact/(t+'.o')).write_bytes(o)
    total=sum(q.stat().st_size for q in out.rglob('*') if q.is_file())
    proof={'compile_only':True,'executable_invoked':False,'archive_sha256':SHA(archive),'archive_bytes':len(archive),'binaries':data,'total_bytes_before_manifest':total,'prior_correctness_run':52881674591,'prior_stock_owner_hold':True,'stable_maps_harmless_run':52897056247,'prior_finite_runtime_hold':True}
    (out/'static-build.json').write_text(json.dumps(proof,sort_keys=True)+'\n')
    need(sum(q.stat().st_size for q in out.rglob('*') if q.is_file())<=28*1024*1024,'complete artifact cap')
if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True);sub.add_parser('source');q=sub.add_parser('static');q.add_argument('out',type=Path);a=p.parse_args()
    if a.action=='source':source()
    else:static(a.out)
