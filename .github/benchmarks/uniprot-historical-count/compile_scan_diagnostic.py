"""Exact current scan diagnostic compiler-only pair. Never starts a generated executable."""
import hashlib,importlib.util,json,os,re,shlex,shutil,stat,subprocess,sys
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/count-control-legacy-scan-uniprot-compile-only-20261231\",\"parent\":\"ba1c7d7fccf711f5288a2fb2e1644a5335de4ed7\",\"parent_tree\":\"5cc1d1e24c87cb13bc996e84ad4dffdc13188724\",\"compiler\":{\"path\":\".github/benchmarks/count-control-legacy-scan/compile.py\",\"bytes\":18700,\"sha256\":\"95279f88c2479c25b9b11814ecbe4e9198b339b9b898d50c277663a06953b038\"},\"roles\":{\"control\":{\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"binary\":{\"bytes\":3878872,\"sha256\":\"a35b59ae2a87b69b07e48f9c14f381762e1120fc13cd0d9a2953e9c4feca89c7\"},\"entry\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"core\":{\"algebra.cpp.o\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"dataset_backup.cpp.o\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"dataset_vacuum.cpp.o\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"digest.cpp.o\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"execution.cpp.o\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"explore.cpp.o\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"hybrid.cpp.o\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"parallel_scan.cpp.o\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"query_workers.cpp.o\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"rdf_value.cpp.o\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"regex.cpp.o\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"scan.cpp.o\":{\"bytes\":23704,\"sha256\":\"b0ee4b6747b8292ddbba4793278d14c749334e54f36bdd47106d8d1da81420a6\"},\"shacl.cpp.o\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"snapshot.cpp.o\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"sparql_update.cpp.o\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"storage.cpp.o\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"syntax.cpp.o\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"text.cpp.o\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"vector.cpp.o\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"wal_changes.cpp.o\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"wal_dictionary.cpp.o\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}},\"source\":{\"digest\":\"ca04a2641e2313bc8d83c9e52a113d922bf9455fc823fb0c06f733b628da98fc\",\"dirs\":54,\"leaves\":1493},\"role_manifest_sha256\":\"cb9420eb7b7f750168ccb2679c0ed4b2b0eed801137744bc74a7c7430a281fdd\",\"compiler_log\":{\"bytes\":16329,\"sha256\":\"1b8a21dabf5733a55eaa688792652225854d421c3acc413f5822c3ddf3b23106\"}},\"legacy\":{\"archive\":{\"bytes\":5379242,\"sha256\":\"76a29e5179fd9c7f7069ce9b1e066c6095e82159de45c9584ad70518c7ba3fcc\"},\"binary\":{\"bytes\":3878872,\"sha256\":\"5e9fb946b8f02521a39c3f61b2be4702969a0d57d79506bcb14366e2d7a1418c\"},\"entry\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"core\":{\"algebra.cpp.o\":{\"bytes\":779552,\"sha256\":\"5dcf399969ab6c4d3285036e19c7cc1925c98af1f7efc5647ddebf8e987b9234\"},\"dataset_backup.cpp.o\":{\"bytes\":52792,\"sha256\":\"883dac496e14dbaed68d0e34d46b21cc027cf0d96dc72929f29a5548786e3d19\"},\"dataset_vacuum.cpp.o\":{\"bytes\":77568,\"sha256\":\"80be2f1332813edfd0dac5aef691ec2b73a47500919cb82a106b39ad8e4ebe61\"},\"digest.cpp.o\":{\"bytes\":8136,\"sha256\":\"a253aea55b5836db2f1e146dcf4ce0d1d59e93e0c564e6d252934ec0ea77e8f5\"},\"execution.cpp.o\":{\"bytes\":313192,\"sha256\":\"09e36373b94b9a6fbba486a722f58bc47d86f277135178c193f24274d94ab99b\"},\"explore.cpp.o\":{\"bytes\":168136,\"sha256\":\"aa3556e680b70520ce09aa819582b2781f35e053409d0d4d1eed0f5cdad0517a\"},\"hybrid.cpp.o\":{\"bytes\":157928,\"sha256\":\"eeaa0e76a76650eb007bfe6fa2e4553aea62c3981a4051e995a569323ea58f0f\"},\"parallel_scan.cpp.o\":{\"bytes\":52888,\"sha256\":\"e096f34e52761419e0c0c995aebc98a14cd0cf5f8f053a82bee461f571ab6411\"},\"query_workers.cpp.o\":{\"bytes\":81208,\"sha256\":\"0d7ac8fb0ebadb161843a7077fc1389232d035d07dcff38ea9c4b9b8e1911e24\"},\"rdf_value.cpp.o\":{\"bytes\":135768,\"sha256\":\"1727550e9bf124bc4b551d2bf11933320832a30b2c2983e087c2909756e53389\"},\"regex.cpp.o\":{\"bytes\":23224,\"sha256\":\"7832b9f151dee8adfc1b2cae6718a2650a458a4a9caa552fbfbc72a6dd892c49\"},\"scan.cpp.o\":{\"bytes\":23656,\"sha256\":\"8e4bf948c7181780c0ae244721cf10e7ebb26216f80248b55f397eac0f31f30c\"},\"shacl.cpp.o\":{\"bytes\":404328,\"sha256\":\"d2e0a5bec68b3a016ce6ff9e3dbf6750046d6184e5de40c2950594f9f1de7340\"},\"snapshot.cpp.o\":{\"bytes\":1796264,\"sha256\":\"08e5c4d6f884f54bbdf944ae03fd7ee2a125cd0fa032cf51bb6926a4bf0d1c83\"},\"sparql_update.cpp.o\":{\"bytes\":78976,\"sha256\":\"67e09d523da4d1bbd799281869b557e7b028a3b2757a82594a94899ee037e5f1\"},\"storage.cpp.o\":{\"bytes\":152048,\"sha256\":\"025511d7a15f31b5f339b05766ee2fbb67f6a33b0ea783c75dadc9037ed1e2c3\"},\"syntax.cpp.o\":{\"bytes\":405680,\"sha256\":\"debe1698bc92bb60a787fdceff03bcdb2495146ca9a07124ffeda8efefc157ab\"},\"text.cpp.o\":{\"bytes\":183360,\"sha256\":\"fd981534f4f03c24d7b5c43263b8d3d3c8ceb00ec215ecd68d3248f269ffae54\"},\"vector.cpp.o\":{\"bytes\":181280,\"sha256\":\"b0e4dfb21351dae67aa96053a9bf7cc449cedce42801eeb6bb32117297aa0b6b\"},\"wal_changes.cpp.o\":{\"bytes\":61896,\"sha256\":\"947583b4fd14d6535a25ff22e071fd5b4a424d37de66a9960ad2d165efdf3878\"},\"wal_dictionary.cpp.o\":{\"bytes\":51256,\"sha256\":\"33bebe475d84fcca6d8cb08e4d5d33a85bfd0bc700300b757555fba1432db15b\"}},\"source\":{\"digest\":\"ca04a2641e2313bc8d83c9e52a113d922bf9455fc823fb0c06f733b628da98fc\",\"dirs\":54,\"leaves\":1493},\"role_manifest_sha256\":\"d7011ac2cdc9542e0ee560a6e12156334f13e982eeec2bad4f4ef6ea88c6ec4f\",\"compiler_log\":{\"bytes\":16384,\"sha256\":\"9c2a6fabb0652248b1f0f0de7369c0216291c5c96c32639663741f69a301056b\"}}},\"prior_scan_static\":{\"run\":52974931377,\"sha256\":\"c25f9ea9b48e7ca03d7df0a5c75f95e32cec6d4e3d5c14132cc362d68e22da79\"},\"prior_scan_stock\":{\"run\":52974931250,\"sha256\":\"9220d2d4c9b533df808d1b1b6057577df8d243e1851efd7e54b1020857b08df3\"},\"prior_scan_focused\":{\"run\":52980611571,\"job\":164038585650,\"head\":\"e688f1a187a662e456a08a522fb6ec30a556afec\",\"tree\":\"9585ed28beb866a7227bc8cba0d4bb0001547d9a\",\"artifact\":18336981259,\"sha256\":\"7313ba6db8c5d583eab3535ce2e849e2061d21b49a1084ddd4ac5b873e0c8cc6\"},\"prior_count\":{\"run\":52959984573,\"artifact\":18327437819,\"sha256\":\"5e5f2985bef87987338d773cf750d817fc33fc7eb0f56a24399fff3c2ab8da78\",\"head\":\"7ce5406c7a1d53ed7330e9a7d0f78c8ee3d76016\",\"tree\":\"b3724ed0831a6457d016bae829b1dbe1767fb3ab\",\"current_archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"current_elf\":{\"bytes\":2840576,\"sha256\":\"71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1\"},\"stock\":{\"run\":52959984530,\"proof_sha256\":\"8de0e5889cfb895946ffc6705ecb0b62af15351ba1042bf5d19d85f2d40100bc\"},\"helper_compile_log\":{\"bytes\":409,\"sha256\":\"ab9f2860b48dc74e6e9a428eafde3cfe802f19fcb0553b8d91077738e6b992c5\"},\"helper_link_log\":{\"bytes\":365,\"sha256\":\"47337f7d5fe024f218c6b1176045796ae766608fcecf92b1e97d5e9d5c3892ed\"}},\"immutable_sources\":{\"COMMON-SOURCE-MANIFEST.json\":{\"bytes\":26627,\"sha256\":\"c9d6c036114c545ea9b9d008615804ea738ffeb13942771e7e5e9ad1b306efb5\"},\"uniprot_count_path.cpp\":{\"bytes\":31362,\"sha256\":\"52a77198d64abff988a951a4388c71dd10cd6cd8b052aa77dac719c9006fb972\"},\"uniprot_static_section_witness.py\":{\"bytes\":4641,\"sha256\":\"68388ac228dc0bc1048d76b16449bced2b8f1c3ba46788e6269f6dbb3d2a69d7\"}},\"helper_raw\":{\"common.o\":{\"bytes\":131216,\"sha256\":\"b8076da7bcd4582f6ca4e0338f5611a6b72034521335e459756fe88660618e4b\"},\"common.d\":{\"bytes\":15244,\"sha256\":\"329e031407f4f54c0fb49d41ab72adf991a4e23bd6341f1c0d1c6ba4eab54375\"},\"common.su\":{\"bytes\":10020,\"sha256\":\"7a46b3500cfb8f39bcc68560fb4badfec354988a9693ab47bc21d9d5a4fb7cc3\"},\"helper-nm.txt\":{\"bytes\":3180,\"sha256\":\"5e531fe5a9f6babe7c7a688b2e9a3419f4ceda0ac447847cfd40c651e0f2b112\"},\"section.json\":{\"bytes\":18524,\"sha256\":\"d8b7893c09ebb8e9f4b35989c7c51ebb5a5ab76d235d66d59a34844af81773db\"}},\"helper_deps_sha256\":\"b095a79d1d91f18b9a8afecc4cea96b5cc40511d3fe1f9833a3d31b35c9a9b17\",\"tool_nm_sha256\":\"2d9ac0fb1f41351fcb82b6b50ed16fd1ff96cc75fca505f89691eafec3548784\",\"profile_raw\":\"_ZNK9triplebit5Store7profileERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"focused_stock\":{\"run\":52980611505,\"head\":\"e688f1a187a662e456a08a522fb6ec30a556afec\",\"tree\":\"9585ed28beb866a7227bc8cba0d4bb0001547d9a\",\"proof_sha256\":\"26f9ef2e7fd308bde214be6eae6b938de32bcbf86134ebec84adc3bc6dff86fc\",\"jobs\":[164038585958,164038586235,164038586262,164038586535],\"skipped\":[164038588558,164053064778],\"artifact_count\":0}}")
ROOT='.github/benchmarks/uniprot-historical-count'
SCRIPT=ROOT+'/compile_scan_diagnostic.py'
WORKFLOW='.github/workflows/count-control-legacy-scan-uniprot-compile-only.yml'
MEMBER=16*1024*1024;TOTAL=32*1024*1024;LOG=2_000_000
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def pin(data):return {'bytes':len(data),'sha256':sha(data)}
def exact(m,path,pins,cap=MEMBER):
    raw=m.read(path,cap);need(pin(raw)==pins,'exact prior raw '+str(path));return raw
def source_raw(path,wanted):
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and st.st_size==wanted['bytes'] and 0<st.st_size<=MEMBER,'bounded exact regular source')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and (a.st_dev,a.st_ino,a.st_size)==(st.st_dev,st.st_ino,st.st_size),'exact source inode')
        with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(st.st_size+1)
        b=os.fstat(fd);need(b.st_mtime_ns==a.st_mtime_ns and b.st_size==a.st_size and pin(raw)==wanted,'exact source bytes')
        return raw
    finally:os.close(fd)
def checked_source(repo):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo).decode().strip()
    def git(*a):return subprocess.check_output(['git',*a],cwd=repo,timeout=90)
    need(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux','exact first dedicated compile-only branch')
    need(git('show','-s','--format=%P','HEAD').decode().strip()==PINS['parent'] and git('rev-parse','HEAD^^{tree}').decode().strip()==PINS['parent_tree'],'exact prior scan candidate sole parent')
    paths=git('diff','--name-status','HEAD^','HEAD').decode().splitlines()
    expected={SCRIPT,WORKFLOW}|{ROOT+'/'+n for n in PINS['immutable_sources']}
    need(set(paths)=={'A\t'+p for p in expected} and len(paths)==len(expected)==5 and git('status','--porcelain')==b'' and git('diff','--check','HEAD^','HEAD')==b'','exact five additions and no product change')
    for n,v in PINS['immutable_sources'].items():source_raw(repo/ROOT/n,v)
    compiler=repo/PINS['compiler']['path']
    need(git('show','HEAD^:'+PINS['compiler']['path'])==source_raw(compiler,{k:PINS['compiler'][k] for k in ('bytes','sha256')}),'exact inherited direct compiler')
    spec=importlib.util.spec_from_file_location('prior_scan_static_compiler',compiler)
    need(spec is not None and spec.loader is not None,'exact prior compiler module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    need(m.BASE=='c488ccf8c06819e51d739878225f368909c0ad56' and m.CONF['macro']=='TRIPLEBIT_PRIVATE_COUNT_CONTROL_LEGACY_SCAN_DECODE','exact current scan diagnostic only')
    before_tools(m)
    return m,head
def before_tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS,'/usr/bin/x86_64-linux-gnu-nm':PINS['tool_nm_sha256']}.items():
        need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact matched compiler and binutils/library bytes '+path)
def verify_role(m,r,target,role):
    p=PINS['roles'][role]
    exact(m,target/'ordinary',p['binary']);exact(m,target/'entry.o',p['entry']);exact(m,target/'libtriplebit_core.a',p['archive'])
    need(sha(m.read(target/'role.json',LOG))==p['role_manifest_sha256'],'exact prior full role object/dependency/recipe receipt')
    exact(m,target/'compiler.log',p['compiler_log'],LOG)
    need(r['archive']==p['archive'] and r['binary']==p['binary'] and r['source_before']==r['source_after']==p['source'],'exact verified prior role identities')
    need({v['file']:{'bytes':v['bytes'],'sha256':v['sha256']} for v in r['objects'].values()}==p['core'] and len(r['objects'])==21,'all exact raw reviewed members')
def dependencies(m,dep,obj,build,src,helper):
    depraw=m.read(dep,LOG)
    flat=depraw.decode('utf-8').replace('\\\n',' ');lhs,rhs=flat.split(':',1)
    need((build/shlex.split(lhs)[0]).resolve()==obj,'exact dependency target')
    paths=[(build/v).resolve() for v in shlex.split(rhs)]
    need(len(paths)==len(set(paths))==354,'exact dependency path count and uniqueness')
    external=[v for v in paths if not v.is_relative_to(src) and v!=helper]
    need(len(external)==352 and all(str(v).startswith(('/usr/include/','/usr/lib/','/usr/lib/gcc/')) for v in external),'exact permitted system dependency roots')
    repo={str(v.relative_to(src)):m.blob(m.read(v)) for v in paths if v.is_relative_to(src)}
    system={str(v):sha(m.read(v)) for v in external}
    need(helper in paths and repo=={'include/triplebit.hpp':'9356be6b7a1e97e1f7d1a83572253cb3c1820241'},'exact external common helper and unchanged public header')
    result={'paths':[str(x) for x in paths],'repository':repo,'system':system,'dependency_sha256':sha(depraw)}
    need(sha(json.dumps(result,sort_keys=True,separators=(',',':')).encode())==PINS['helper_deps_sha256'],'exact raw prior public helper dependency receipt')
    return result
def check_gate():
    # No caller-supplied launch admission or mutable role pin. The external
    # root review must still approve this exact source before first ref.
    q=PINS['focused_stock']
    need(type(q) is dict and set(q)=={'run','head','tree','proof_sha256','jobs','skipped','artifact_count'} and q['run']==52980611505 and q['head']==PINS['prior_scan_focused']['head'] and q['tree']==PINS['prior_scan_focused']['tree'] and q['proof_sha256']=='26f9ef2e7fd308bde214be6eae6b938de32bcbf86134ebec84adc3bc6dff86fc' and q['jobs']==[164038585958,164038586235,164038586262,164038586535] and q['skipped']==[164038588558,164053064778] and q['artifact_count']==0,'HOLD missing exact actual focused stock')
def helper_recipe(m,src,build,helper,obj,dep):
    return [m.GXX,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-fstack-usage','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(helper),'-o',str(obj)]
def link_recipe(m,obj,exe,archive):
    return [m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*m.LIBS]
def helper_and_links(m,repo,out,work):
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh original common helper paths')
    expected,dirs=m.inventory(m.git(repo,'ls-tree','-r','-z',PINS['parent']))
    before=m.stage(repo,PINS['parent'],src,expected,dirs);build.mkdir()
    need(before==PINS['roles']['control']['source']==PINS['roles']['legacy']['source'],'exact same candidate source staging')
    hdir=work/'helper';hdir.mkdir();helper=hdir/'uniprot_count_path.cpp'
    helper.write_bytes(exact(m,repo/ROOT/'uniprot_count_path.cpp',PINS['immutable_sources']['uniprot_count_path.cpp']))
    obj=build/'common.o';dep=build/'common.d';su=build/'common.su';exe=build/'uniprot-count-path';archive=build/'libtriplebit_core.a'
    common=out/'common';common.mkdir();recipes=[]
    hcmd=helper_recipe(m,src,build,helper,obj,dep)
    m.record_compile(hcmd,build,common/'helper-build.log',recipes)
    exact(m,common/'helper-build.log',PINS['prior_count']['helper_compile_log'],LOG)
    for q in (obj,dep,su):exact(m,q,PINS['helper_raw'][q.name])
    hd=dependencies(m,dep,obj,build,src,helper)
    nm=m.command(['/usr/bin/x86_64-linux-gnu-nm','-u','--format=posix',obj],build)
    need(pin(nm)==PINS['helper_raw']['helper-nm.txt'],'exact prior raw direct helper symbol inventory')
    need(sum(line.startswith(PINS['profile_raw'].encode()+b' U') for line in nm.splitlines())==1,'exact one unresolved public profile reference')
    section_path=repo/ROOT/'uniprot_static_section_witness.py'
    source_raw(section_path,PINS['immutable_sources'][section_path.name])
    spec=importlib.util.spec_from_file_location('exact_prior_section',section_path)
    need(spec is not None and spec.loader is not None,'exact prior pure section witness')
    section=importlib.util.module_from_spec(spec);spec.loader.exec_module(section)
    sec=json.dumps(section.verify(m.read(obj)),sort_keys=True,separators=(',',':'))+'\n'
    need(pin(sec.encode())==PINS['helper_raw']['section.json'],'exact prior raw section/relocation witness')
    for q in (obj,dep,su):(common/q.name).write_bytes(m.read(q))
    (common/'helper-nm.txt').write_bytes(nm);(common/'section.json').write_text(sec)
    (common/'helper-dependencies.json').write_text(json.dumps(hd,sort_keys=True,separators=(',',':'))+'\n')
    records={}
    for role in ('control','legacy'):
        path=out/role
        need(not archive.exists() and not exe.exists(),'fresh same-path archive and linked ELF')
        archive.write_bytes(exact(m,path/'libtriplebit_core.a',PINS['roles'][role]['archive']))
        command=link_recipe(m,obj,exe,archive);link_recipes=[]
        m.record_compile(command,build,path/'count-link.log',link_recipes)
        exact(m,path/'count-link.log',PINS['prior_count']['helper_link_log'],LOG)
        need(link_recipes==[command] and recipes==[hcmd],'exact one compile and one link per role')
        exact(m,obj,PINS['helper_raw']['common.o']);exact(m,archive,PINS['roles'][role]['archive'])
        result,headers,dynamic,needed=m.elf(exe,build)
        need(needed==PINS['needed'],'exact original linked dynamic library names')
        symbols=m.command(['/usr/bin/x86_64-linux-gnu-nm','--defined-only','--format=posix',exe],build)
        need(0<len(symbols)<=LOG and sum(line.startswith(PINS['profile_raw'].encode()+b' T ') for line in symbols.splitlines())==1,'bounded symbol inventory and exact one defined public profile function')
        if role=='control':need(result==PINS['prior_count']['current_elf'],'exact prior historical current ELF, not just helper match')
        (path/'uniprot-count-path').write_bytes(m.read(exe))
        (path/'count-elf-headers.txt').write_text(headers);(path/'count-elf-dynamic.txt').write_text(dynamic)
        records[role]={'archive':PINS['roles'][role]['archive'],'binary':result,'helper':PINS['helper_raw']['common.o'],'needed':needed,'link':command,'profile_defined_once':True}
        archive.unlink();exe.unlink()
    need(records['control']['binary']!=records['legacy']['binary'] and records['control']['link']==records['legacy']['link'],'distinct role ELFs exact same link recipe')
    need(m.source_check(src,expected,dirs)==before and pin(m.read(helper))==PINS['immutable_sources']['uniprot_count_path.cpp'],'full source and common helper unchanged')
    shutil.rmtree(work)
    return {'source':before,'compile':hcmd,'roles':records,'deps_sha256':PINS['helper_deps_sha256'],'previous_current_exact':True,'same_helper_once':True}
def artifact_gate(m,path,complete=False):
    leaves,dirs=m.walk(path,MEMBER)
    need(dirs<= {'control','legacy','common'},'exact evidence directory scope')
    role={'compiler.log','libtriplebit_core.a','entry.o','entry.o.d','ordinary','elf-headers.txt','elf-dynamic.txt','role.json','count-link.log','uniprot-count-path','count-elf-headers.txt','count-elf-dynamic.txt'}|{Path(p).name+'.o.d' for p in m.CORE}
    common={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
    allowed={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in ('control','legacy') for n in role}|{'common/'+n for n in common}
    need(set(leaves)<=allowed and sum(v[1] for v in leaves.values())<=TOTAL,'bounded exact static receipt paths and aggregate cap')
    for name,v in leaves.items():need(v[1]<=(LOG if Path(name).suffix in ('.log','.json','.txt','.d','.su') or name=='SHA256SUMS' else MEMBER),'bounded static member')
    if complete:need(set(leaves)==allowed-{'SHA256SUMS'} and len(leaves)==74,'exact complete success before checksum')
    return leaves
def main():
    check_gate()
    repo=Path.cwd().resolve();m,head=checked_source(repo)
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    work=runner/'count-control-scan-work-diagnostic';helper_work=runner/'uniprot-version-compiler';out=runner/'count-control-scan-uniprot-static'
    need(not any(p.exists() for p in (work,helper_work,out)),'fresh exact private compiler-only scopes')
    work.mkdir(mode=0o700);helper_work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for role,mode in (('control',None),('legacy',1)):
        target=out/role;target.mkdir()
        r=m.role(repo,PINS['parent'],mode,'diagnostic',work,target)
        verify_role(m,r,target,role)
    shutil.rmtree(work)
    helper=helper_and_links(m,repo,out,helper_work)
    before_tools(m)
    need(checked_source(repo)[1]==head,'exact unchanged compile-only source')
    result={'kind':'count-control-scan-uniprot-compile-only','head':head,'parent':PINS['parent'],'pins':PINS,'helper':helper,'native':False,'real_data_used':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    leaves=artifact_gate(m,out,True)
    (out/'SHA256SUMS').write_text(''.join(sha(m.read(v[0]))+'  '+p+'\n' for p,v in sorted(leaves.items())))
    need(len(artifact_gate(m,out))==75,'complete raw checksummed compiler-only artifact')
def standalone_gate(path):
    # Load only the exact inherited compiler for bounded evidence traversal.
    repo=Path.cwd().resolve();m,_=checked_source(repo)
    artifact_gate(m,path)
def selftest():
    need(PINS['roles']['control']['archive']==PINS['prior_count']['current_archive'] and PINS['roles']['control']['entry']==PINS['roles']['legacy']['entry'],'exact cross-candidate prior current controls')
    a,b=(PINS['roles'][n]['core'] for n in ('control','legacy'))
    need(len(a)==len(b)==21 and {n for n in a if a[n]!=b[n]}=={'scan.cpp.o'},'exact sole scan object difference')
    need(len(PINS['helper_raw'])==5 and PINS['helper_raw']['common.o']['bytes']==131216 and PINS['prior_count']['current_elf']['bytes']==2840576,'exact previous static raw helper and current ELF')
    check_gate()
    from unittest.mock import patch
    for mutate in (None,{**PINS['focused_stock'],'proof_sha256':'0'*64},{**PINS['focused_stock'],'head':'0'*40},{**PINS['focused_stock'],'jobs':[]},{**PINS['focused_stock'],'artifact_count':1}):
        with patch.dict(PINS,{'focused_stock':mutate}):
            try:check_gate()
            except ValueError:pass
            else:raise AssertionError('invalid actual focused stock accepted')
    print('pure prior static identity and focused stock gate; no compiler/native')
if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':standalone_gate(Path(sys.argv[2]))
    elif len(sys.argv)==1:main()
    else:raise SystemExit('fixed compile-only argv')
