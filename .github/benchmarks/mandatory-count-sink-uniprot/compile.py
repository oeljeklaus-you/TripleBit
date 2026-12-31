"""Matched compiler-only mandatory COUNT sink; first-ref external review required."""
if not __debug__:
    raise RuntimeError("optimized Python forbidden")
import hashlib,importlib.util,json,os,re,shlex,shutil,stat,subprocess,sys
from pathlib import Path
PINS=json.loads("{\"branch\":\"validation/mandatory-count-sink-uniprot-compile-only-v2-20261231\",\"parent\":\"6f609384cd3b3f972b6132eb16f86cc57f5aa775\",\"parent_tree\":\"2304a5d4f9b65b828fa2886e8bc5fddf6444acf6\",\"compiler\":{\"path\":\".github/benchmarks/mandatory-count-sink/compile.py\",\"bytes\":11428,\"sha256\":\"4d7e35251806d2e34b7993dab0b47d89c55c20ec85f596cb3edde20780b144dc\"},\"macro\":\"TRIPLEBIT_PRIVATE_MANDATORY_COUNT_SINK\",\"roles\":{\"control\":{\"algebra.cpp.o.d\":{\"bytes\":18237,\"sha256\":\"3890e6ae67d0b678aee80cec98330eba6c7f5dc12534429434f5db243cd3bb07\"},\"compiler.log\":{\"bytes\":16329,\"sha256\":\"1b8a21dabf5733a55eaa688792652225854d421c3acc413f5822c3ddf3b23106\"},\"dataset_backup.cpp.o.d\":{\"bytes\":14955,\"sha256\":\"033975f01b3e299a7fc969b9e633f46f11fb6f1eb9515b965caab660820f982f\"},\"dataset_vacuum.cpp.o.d\":{\"bytes\":16227,\"sha256\":\"f24dd8dddba2cb88bd4eaa2abecca0e67a0687c944dfbac11dd598b1f5f2bf57\"},\"digest.cpp.o.d\":{\"bytes\":12972,\"sha256\":\"35a555b50a71ec743c12d2bd9f4a97c9859b9982f72cb931a753cf257dbad4f3\"},\"elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"bc96582a0f3c9efd9c64148c525623b6d82caadb4b8c789e7526165f933814cc\"},\"elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"2d883629d2eaed63ff95774ac289f38c1309023406e15983c9079b7dc2456783\"},\"entry.o\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"entry.o.d\":{\"bytes\":19231,\"sha256\":\"c3589e3c08ed9cf71bd4bf25deb2381a1619e6397d988bf9a2ed3a22d4426ca4\"},\"execution.cpp.o.d\":{\"bytes\":17627,\"sha256\":\"d062a732a1b2f1eef1a579e55bd41eb70de55a42701cbd7e9ab5f9c92f131370\"},\"explore.cpp.o.d\":{\"bytes\":15013,\"sha256\":\"908688a5b363a9ade18a783ef11b349a6692c820c85d14519352b562eb51c46b\"},\"hybrid.cpp.o.d\":{\"bytes\":14948,\"sha256\":\"4749c6be7bef94a1765552e3e2a4fd1fc1a5d9c1ecbfce22ee579f610f3923f4\"},\"libtriplebit_core.a\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"ordinary\":{\"bytes\":3878872,\"sha256\":\"a35b59ae2a87b69b07e48f9c14f381762e1120fc13cd0d9a2953e9c4feca89c7\"},\"parallel_scan.cpp.o.d\":{\"bytes\":14852,\"sha256\":\"2414ed8afe374ae2fb6a0e70963aac857cbcc3e65c84ef316adf5f93768229a0\"},\"query_workers.cpp.o.d\":{\"bytes\":14317,\"sha256\":\"ce61366ade7f1cf79ea6ba7b34a692be2082e99d88e936f5e6e7fd543c62c201\"},\"regex.cpp.o.d\":{\"bytes\":11815,\"sha256\":\"f5dd2cce98e3e7d348e8d8f8fd84c22e430b653267008bfbdf0a6105e0c747ee\"},\"rdf_value.cpp.o.d\":{\"bytes\":14036,\"sha256\":\"331d4a4c994bd8b02457bb7194232c424efda469656968c7cb50709497378192\"},\"role.json\":{\"bytes\":859453,\"sha256\":\"273249221b2982a877a46bf084c261a8c4cf1d3111113eb0c481b4c80fbdddd9\"},\"scan.cpp.o.d\":{\"bytes\":14800,\"sha256\":\"7c9ab22c8b3d3893d21260bdf86c8ec1a61baaeb5dd8ca8cce5c6b5d6f7be99c\"},\"shacl.cpp.o.d\":{\"bytes\":15354,\"sha256\":\"841ce693e0ceaab8388c6c9f3aadafaa78c9b3a406358b8215639a1fdd509434\"},\"snapshot.cpp.o.d\":{\"bytes\":20441,\"sha256\":\"32a2ab144f421ec339d3493ab425a5f3c3e7fa3d929fb49a870d0c2891786b32\"},\"sparql_update.cpp.o.d\":{\"bytes\":15737,\"sha256\":\"1463ad47d575be30e8b50670f03f83e81d8c2027fd897a22f228df33468a7d15\"},\"storage.cpp.o.d\":{\"bytes\":16195,\"sha256\":\"c1562c8ae9706d01e0c35915c39d4f19296b9d6b56845109382dc537d109efca\"},\"syntax.cpp.o.d\":{\"bytes\":14797,\"sha256\":\"08f17fdb363831fd7658a80884127b8a687337be26592ec5af211d430891daf2\"},\"text.cpp.o.d\":{\"bytes\":16040,\"sha256\":\"e4d6a0c1b4491d187b4a47fc334398579c396d8f02790c60f7427aea2307d2c6\"},\"vector.cpp.o.d\":{\"bytes\":16320,\"sha256\":\"28de4beb98c1f082e0edfd07d493a9e63bf3c927d02a3026a01bc2c44a7a264e\"},\"wal_changes.cpp.o.d\":{\"bytes\":14084,\"sha256\":\"c103c23906882bc636a778fb769ee1a16e7967f001525c3d162b1a8256c66cf0\"},\"wal_dictionary.cpp.o.d\":{\"bytes\":14424,\"sha256\":\"7c4b2b12855d02284bb5448b0fe7c90f4ec1d11d8f1afd3fd23f890f16c0e33e\"}},\"candidate\":{\"algebra.cpp.o.d\":{\"bytes\":18237,\"sha256\":\"3890e6ae67d0b678aee80cec98330eba6c7f5dc12534429434f5db243cd3bb07\"},\"compiler.log\":{\"bytes\":16372,\"sha256\":\"5d0389c87d40b397f0de7b863847734e79acdc57ef11ad5797cd4f3df2684412\"},\"dataset_backup.cpp.o.d\":{\"bytes\":14955,\"sha256\":\"033975f01b3e299a7fc969b9e633f46f11fb6f1eb9515b965caab660820f982f\"},\"dataset_vacuum.cpp.o.d\":{\"bytes\":16227,\"sha256\":\"f24dd8dddba2cb88bd4eaa2abecca0e67a0687c944dfbac11dd598b1f5f2bf57\"},\"digest.cpp.o.d\":{\"bytes\":12972,\"sha256\":\"35a555b50a71ec743c12d2bd9f4a97c9859b9982f72cb931a753cf257dbad4f3\"},\"elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"69e182e6a9c9d84b01cb3658bf6797f69cdd28782b6bc9c11d57ecb7083603a3\"},\"elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"9c45c38ba91e8be0cd0807904ffafb666dcbe7e285d8d65c202a74f3bda5d955\"},\"entry.o\":{\"bytes\":1390272,\"sha256\":\"6205f4bef814df4d108d0fc55f5f61696e3db473836a441a900abaf2157a8ae9\"},\"entry.o.d\":{\"bytes\":19231,\"sha256\":\"c3589e3c08ed9cf71bd4bf25deb2381a1619e6397d988bf9a2ed3a22d4426ca4\"},\"execution.cpp.o.d\":{\"bytes\":17627,\"sha256\":\"d062a732a1b2f1eef1a579e55bd41eb70de55a42701cbd7e9ab5f9c92f131370\"},\"explore.cpp.o.d\":{\"bytes\":15013,\"sha256\":\"908688a5b363a9ade18a783ef11b349a6692c820c85d14519352b562eb51c46b\"},\"hybrid.cpp.o.d\":{\"bytes\":14948,\"sha256\":\"4749c6be7bef94a1765552e3e2a4fd1fc1a5d9c1ecbfce22ee579f610f3923f4\"},\"libtriplebit_core.a\":{\"bytes\":5395914,\"sha256\":\"c57852256abd67fedb28d48342eba78d51f68dc174ab2f518c375069b162f901\"},\"ordinary\":{\"bytes\":3889232,\"sha256\":\"711da97f5c2b0262e011214a7ae5b5d2eaeac6acd89a8d95e89deac7d8e200aa\"},\"parallel_scan.cpp.o.d\":{\"bytes\":14852,\"sha256\":\"2414ed8afe374ae2fb6a0e70963aac857cbcc3e65c84ef316adf5f93768229a0\"},\"query_workers.cpp.o.d\":{\"bytes\":14317,\"sha256\":\"ce61366ade7f1cf79ea6ba7b34a692be2082e99d88e936f5e6e7fd543c62c201\"},\"rdf_value.cpp.o.d\":{\"bytes\":14036,\"sha256\":\"331d4a4c994bd8b02457bb7194232c424efda469656968c7cb50709497378192\"},\"regex.cpp.o.d\":{\"bytes\":11815,\"sha256\":\"f5dd2cce98e3e7d348e8d8f8fd84c22e430b653267008bfbdf0a6105e0c747ee\"},\"role.json\":{\"bytes\":859495,\"sha256\":\"d73df4a9585c209912276e42d7251afd233b017d9430e3c7e07e19dd409baf78\"},\"scan.cpp.o.d\":{\"bytes\":14800,\"sha256\":\"7c9ab22c8b3d3893d21260bdf86c8ec1a61baaeb5dd8ca8cce5c6b5d6f7be99c\"},\"shacl.cpp.o.d\":{\"bytes\":15354,\"sha256\":\"841ce693e0ceaab8388c6c9f3aadafaa78c9b3a406358b8215639a1fdd509434\"},\"snapshot.cpp.o.d\":{\"bytes\":20441,\"sha256\":\"32a2ab144f421ec339d3493ab425a5f3c3e7fa3d929fb49a870d0c2891786b32\"},\"sparql_update.cpp.o.d\":{\"bytes\":15737,\"sha256\":\"1463ad47d575be30e8b50670f03f83e81d8c2027fd897a22f228df33468a7d15\"},\"storage.cpp.o.d\":{\"bytes\":16195,\"sha256\":\"c1562c8ae9706d01e0c35915c39d4f19296b9d6b56845109382dc537d109efca\"},\"syntax.cpp.o.d\":{\"bytes\":14797,\"sha256\":\"08f17fdb363831fd7658a80884127b8a687337be26592ec5af211d430891daf2\"},\"text.cpp.o.d\":{\"bytes\":16040,\"sha256\":\"e4d6a0c1b4491d187b4a47fc334398579c396d8f02790c60f7427aea2307d2c6\"},\"vector.cpp.o.d\":{\"bytes\":16320,\"sha256\":\"28de4beb98c1f082e0edfd07d493a9e63bf3c927d02a3026a01bc2c44a7a264e\"},\"wal_changes.cpp.o.d\":{\"bytes\":14084,\"sha256\":\"c103c23906882bc636a778fb769ee1a16e7967f001525c3d162b1a8256c66cf0\"},\"wal_dictionary.cpp.o.d\":{\"bytes\":14424,\"sha256\":\"7c4b2b12855d02284bb5448b0fe7c90f4ec1d11d8f1afd3fd23f890f16c0e33e\"}}},\"source\":{\"digest\":\"311340af9d1ccdc94262d7e89a2f3823e14f4cb298aad89033763e08cde11c8b\",\"leaves\":1496,\"dirs\":54},\"prior_focused\":{\"run\":52997485626,\"job\":164095100580,\"artifact\":18344045394,\"sha256\":\"9ffe5cbe7ca6e78cf5e24e5b7fe19a05f773e78a1abcd984e0701db19982d414\",\"calibration_raw_proof_sha256\":\"9a85c679635e0d1ecbeaefb629a19040577e8a5a156f77869c7dcb06ffe1ae26\",\"second_raw_proof\":{\"sha256\":\"310cdd3046d94dd54544660581a09d7e20714bfa5b855179a8bf9b41a193a346\",\"member_pins_sha256\":\"a588aa72655497ddce7470f7fdf5a0bb89e0ad0904c7180f8f4f9a19c7fbb2ee\"},\"current_stock\":{\"run\":52997485507,\"head\":\"6f609384cd3b3f972b6132eb16f86cc57f5aa775\",\"tree\":\"2304a5d4f9b65b828fa2886e8bc5fddf6444acf6\",\"combined_proof_sha256\":\"1113efe4756496dc0b0ad88b0a22ddfc5dd0bd83fd44f71c7f82cbc4e4422ee4\",\"original_attempt1\":{\"partial_proof_sha256\":\"69170f5d40f68642cdd28e1e3ada06fc15573431324d44d9620813eaf828dc37\",\"linux_job\":164095100850,\"sanitizer_job\":164095100862,\"container_job\":164095100901,\"mac_cancelled_job\":164095100427,\"mac_steps\":0},\"actual_attempt2\":{\"mac_job\":164120421451,\"mac_tests\":64,\"run_attempt\":2,\"conclusion\":\"success\",\"other_completed_jobs_are_original_attempt1_metadata\":true},\"combined_status\":\"PASS_STOCK_COMBINED_ATTEMPT1_AND_2_ONLY\",\"linux_tests\":74,\"sanitizer_invocations\":15,\"sanitizer_named\":11,\"container_named\":10,\"release_skipped\":true,\"artifacts\":0}},\"prior_scan_actual\":{\"run\":52993011757,\"proof_sha256\":\"099c976cb6c615a70ed70fc465387ef043f2156364ae7387a9d1baf208074367\",\"disposition\":\"HOLD\",\"prior_helper_sha256\":\"52a77198d64abff988a951a4388c71dd10cd6cd8b052aa77dac719c9006fb972\",\"prior_helper_git_blob\":\"222f948200f25e8315c089cce5064e485806cab8\"},\"prior_count\":{\"run\":52959984573,\"artifact\":18327437819,\"head\":\"7ce5406c7a1d53ed7330e9a7d0f78c8ee3d76016\",\"tree\":\"b3724ed0831a6457d016bae829b1dbe1767fb3ab\",\"current_archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"current_elf\":{\"bytes\":2840576,\"sha256\":\"71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1\"},\"stock\":{\"run\":52959984530,\"proof_sha256\":\"8de0e5889cfb895946ffc6705ecb0b62af15351ba1042bf5d19d85f2d40100bc\"},\"helper_compile_log\":{\"bytes\":409,\"sha256\":\"ab9f2860b48dc74e6e9a428eafde3cfe802f19fcb0553b8d91077738e6b992c5\"},\"helper_link_log\":{\"bytes\":365,\"sha256\":\"47337f7d5fe024f218c6b1176045796ae766608fcecf92b1e97d5e9d5c3892ed\"},\"raw_proof_sha256\":\"5e5f2985bef87987338d773cf750d817fc33fc7eb0f56a24399fff3c2ab8da78\",\"artifact_zip_sha256\":\"3f3d4098e926ab85f9d0ac51926f514896fda3047ee35634ae93a898e6d9ec42\",\"artifact_zip_bytes\":6389921},\"immutable_sources\":{\"uniprot_count_path.cpp\":{\"bytes\":31710,\"sha256\":\"96bb566705c71f9522125de610da3d4a15e68571718de37b7945cd9b04a78fb4\"},\"uniprot_static_section_witness.py\":{\"bytes\":4641,\"sha256\":\"68388ac228dc0bc1048d76b16449bced2b8f1c3ba46788e6269f6dbb3d2a69d7\"}},\"helper_deps_sha256\":\"b095a79d1d91f18b9a8afecc4cea96b5cc40511d3fe1f9833a3d31b35c9a9b17\",\"helper_raw\":{\"common.o\":{\"bytes\":131216,\"sha256\":\"b8076da7bcd4582f6ca4e0338f5611a6b72034521335e459756fe88660618e4b\"},\"common.d\":{\"bytes\":15244,\"sha256\":\"329e031407f4f54c0fb49d41ab72adf991a4e23bd6341f1c0d1c6ba4eab54375\"},\"common.su\":{\"bytes\":10020,\"sha256\":\"7a46b3500cfb8f39bcc68560fb4badfec354988a9693ab47bc21d9d5a4fb7cc3\"},\"helper-nm.txt\":{\"bytes\":3180,\"sha256\":\"5e531fe5a9f6babe7c7a688b2e9a3419f4ceda0ac447847cfd40c651e0f2b112\"},\"section.json\":{\"bytes\":18524,\"sha256\":\"d8b7893c09ebb8e9f4b35989c7c51ebb5a5ab76d235d66d59a34844af81773db\"}},\"tool_nm_sha256\":\"2d9ac0fb1f41351fcb82b6b50ed16fd1ff96cc75fca505f89691eafec3548784\",\"profile_raw\":\"_ZNK9triplebit5Store7profileERKNS_5QueryERKSt8functionIFvRKSt6vectorISt17basic_string_viewIcSt11char_traitsIcEESaIS9_EEEEmSt10stop_token\",\"needed\":[\"libpcre2-8.so.0\",\"libcrypto.so.3\",\"libstdc++.so.6\",\"libm.so.6\",\"libgcc_s.so.1\",\"libc.so.6\"],\"root_first_ref_external_review\":{\"mechanism\":\"Exact independent source review and root live provider reconciliation required before one isolated first-ref creation; first created push on exact reviewed branch, sole reviewed parent/tree and attempt1 only. No review or authority inferred from this source or static receipt.\",\"branch\":\"validation/mandatory-count-sink-uniprot-compile-only-v2-20261231\",\"event\":\"push\",\"run_attempt\":1,\"external_review_required_before_ref_creation\":true,\"created\":true,\"before\":\"0000000000000000000000000000000000000000\",\"after\":\"exact checked-out GITHUB_SHA\",\"ref\":\"refs/heads/validation/mandatory-count-sink-uniprot-compile-only-v2-20261231\"},\"workflow\":\".github/workflows/mandatory-count-sink-uniprot-compile-only.yml\",\"runtime_required_later\":{\"scope\":\"Not executed; route and profile counters must be bound by independently reviewed actual runtime receipts, not treated as compile evidence\",\"class10\":{\"roles\":[\"control\",\"candidate\"],\"route\":1,\"bgp_subplans\":0,\"bgp_rows\":0,\"count_batches\":0},\"class11\":{\"control\":{\"route\":0,\"bgp_subplans\":1,\"bgp_rows\":23811,\"count_batches\":373,\"source_derived_not_measured\":true},\"candidate\":{\"route\":2,\"bgp_subplans\":1,\"bgp_rows\":23811,\"count_batches\":0}},\"fixed_real_corpus_and_timing_unchanged\":true}}")
ROOT='.github/benchmarks/mandatory-count-sink-uniprot'
SCRIPT=ROOT+'/compile.py'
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
def exact_created_push(event,head):
    authority=PINS['root_first_ref_external_review']
    need(isinstance(event,dict) and event.get('created') is True and event.get('before')=='0'*40 and event.get('ref')=='refs/heads/'+PINS['branch'] and re.fullmatch(r'[0-9a-f]{40}',head) is not None and event.get('after')==head and head!='0'*40,'exact first-created push event/ref/before/after')
    need(authority['created'] is True and authority['before']=='0'*40 and authority['ref']==event['ref'] and authority['after']=='exact checked-out GITHUB_SHA','exact root first-ref scope pin')
def checked_created_push(head):
    path=Path(os.environ['GITHUB_EVENT_PATH'])
    st=path.lstat();need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=LOG,'bounded ordinary GitHub event record')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        a=os.fstat(fd);need(stat.S_ISREG(a.st_mode) and (a.st_dev,a.st_ino,a.st_size)==(st.st_dev,st.st_ino,st.st_size),'exact GitHub event inode')
        with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(st.st_size+1)
        b=os.fstat(fd);need(len(raw)==a.st_size and (b.st_size,b.st_mtime_ns)==(a.st_size,a.st_mtime_ns),'exact GitHub event bytes')
        exact_created_push(json.loads(raw),head)
    finally:os.close(fd)
def checked_source(repo):
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo).decode().strip()
    def git(*a):return subprocess.check_output(['git',*a],cwd=repo,timeout=90)
    need(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_REF')=='refs/heads/'+PINS['branch'] and os.environ.get('GITHUB_SHA')==head and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('RUNNER_OS')=='Linux','exact first dedicated compile-only branch')
    checked_created_push(head)
    need(git('show','-s','--format=%P','HEAD').decode().strip()==PINS['parent'] and git('rev-parse','HEAD^^{tree}').decode().strip()==PINS['parent_tree'],'exact focused mandatory COUNT candidate sole parent')
    paths=git('diff','--name-status','HEAD^','HEAD').decode().splitlines()
    expected={SCRIPT,PINS['workflow']}|{ROOT+'/'+n for n in PINS['immutable_sources']}
    need(set(paths)=={'A\t'+p for p in expected} and len(paths)==len(expected)==4 and git('status','--porcelain')==b'' and git('diff','--check','HEAD^','HEAD')==b'','exact four reviewed validation-only additions; inherited workflows and product unchanged')
    for n,v in PINS['immutable_sources'].items():source_raw(repo/ROOT/n,v)
    compiler=repo/PINS['compiler']['path']
    need(git('show','HEAD^:'+PINS['compiler']['path'])==source_raw(compiler,{k:PINS['compiler'][k] for k in ('bytes','sha256')}),'exact inherited direct compiler')
    spec=importlib.util.spec_from_file_location('prior_scan_static_compiler',compiler)
    need(spec is not None and spec.loader is not None,'exact prior compiler module')
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    need(m.BASE=='c488ccf8c06819e51d739878225f368909c0ad56' and m.CONF['macro']==PINS['macro'],'exact current mandatory COUNT sink only')
    before_tools(m)
    return m,head
def before_tools(m):
    for path,h in {**m.TOOL_PINS,**m.LIBS,'/usr/bin/x86_64-linux-gnu-nm':PINS['tool_nm_sha256']}.items():
        need(sha(m.read(Path(path).resolve(strict=True)))==h,'exact matched compiler and binutils/library bytes '+path)
def verify_role(m,r,target,role):
    p=PINS['roles'][role]
    need(set(q.name for q in target.iterdir())==set(p) and len(p)==29,'exact all prior focused raw compiler members')
    for name,want in p.items():
        exact(m,target/name,want,LOG if name.endswith(('.log','.txt','.json','.d')) else MEMBER)
    need(r['mode'] is None if role=='control' else type(r['mode']) is int and r['mode']==1,'exact private algebra mode')
    need(r['source_before']==r['source_after']==PINS['source'] and len(r['objects'])==21,'exact prior focused source and all21 archive members')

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
    f=PINS['prior_focused']; stock=f['current_stock']
    need(f['second_raw_proof'] is not None and isinstance(stock,dict),'exact dual raw focused and combined stock required')
    need(stock['run']==52997485507 and stock['head']==PINS['parent'] and stock['tree']==PINS['parent_tree'] and stock['combined_status']=='PASS_STOCK_COMBINED_ATTEMPT1_AND_2_ONLY','exact complete stock proof coordinates')
    need(stock['original_attempt1']['mac_steps']==0 and stock['actual_attempt2']['mac_job']==164120421451 and stock['actual_attempt2']['run_attempt']==2 and stock['actual_attempt2']['conclusion']=='success' and stock['actual_attempt2']['mac_tests']==64 and stock['actual_attempt2']['other_completed_jobs_are_original_attempt1_metadata'] is True,'exact missing Mac compensation; preserve original cancellation')
    need(stock['linux_tests']==74 and stock['sanitizer_invocations']==15 and stock['sanitizer_named']==11 and stock['container_named']==10 and stock['release_skipped'] is True and stock['artifacts']==0,'exact combined stock witnesses, no release')
    need(re.fullmatch(r'[0-9a-f]{64}',stock['combined_proof_sha256']) is not None,'exact public-safe stock digest pin')
    authority=PINS['root_first_ref_external_review']
    need(authority['external_review_required_before_ref_creation'] is True and authority['branch']==PINS['branch'] and authority['event']=='push' and authority['run_attempt']==1,'external first-ref review prerequisite, not a self-generated approval')

def helper_recipe(m,src,build,helper,obj,dep):
    return [m.GXX,'-O3','-DNDEBUG','-std=c++20','-fPIE','-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-fstack-usage','-I'+str(src/'include'),'-MD','-MF',str(dep),'-c',str(helper),'-o',str(obj)]
def link_recipe(m,obj,exe,archive):
    return [m.GXX,'-O3','-DNDEBUG','-pie','-Wl,-z,noexecstack',str(obj),'-o',str(exe),str(archive),*m.LIBS]
def helper_and_links(m,repo,out,work):
    src=work/'source';build=work/'build'
    need(not src.exists() and not build.exists(),'fresh original common helper paths')
    expected,dirs=m.inventory(m.git(repo,'ls-tree','-r','-z',PINS['parent']))
    before=m.stage(repo,PINS['parent'],src,expected,dirs);build.mkdir()
    need(before==PINS['source'],'exact same candidate source staging')
    hdir=work/'helper';hdir.mkdir();helper=hdir/'uniprot_count_path.cpp'
    helper.write_bytes(exact(m,repo/ROOT/'uniprot_count_path.cpp',PINS['immutable_sources']['uniprot_count_path.cpp']))
    obj=build/'common.o';dep=build/'common.d';su=build/'common.su';exe=build/'uniprot-count-path';archive=build/'libtriplebit_core.a'
    common=out/'common';common.mkdir();recipes=[]
    hcmd=helper_recipe(m,src,build,helper,obj,dep)
    m.record_compile(hcmd,build,common/'helper-build.log',recipes)
    exact(m,common/'helper-build.log',PINS['prior_count']['helper_compile_log'],LOG)
    exact(m,dep,PINS['helper_raw']['common.d'],LOG)
    obj_pin=pin(m.read(obj));need(obj_pin!=PINS['helper_raw']['common.o'],'distinct revised instrumentation object')
    stack=m.read(su,LOG);need(stack and b'\x00' not in stack,'bounded actual compiler stack-usage witness; independent raw review required')
    hd=dependencies(m,dep,obj,build,src,helper)
    nm=m.command(['/usr/bin/x86_64-linux-gnu-nm','-u','--format=posix',obj],build)
    need(0<len(nm)<=LOG,'bounded actual new common helper symbol inventory')
    need(sum(line.startswith(PINS['profile_raw'].encode()+b' U') for line in nm.splitlines())==1,'exact one unresolved public profile reference')
    section_path=repo/ROOT/'uniprot_static_section_witness.py'
    source_raw(section_path,PINS['immutable_sources'][section_path.name])
    spec=importlib.util.spec_from_file_location('exact_prior_section',section_path)
    need(spec is not None and spec.loader is not None,'exact prior pure section witness')
    section=importlib.util.module_from_spec(spec);spec.loader.exec_module(section)
    sec=json.dumps(section.verify(m.read(obj)),sort_keys=True,separators=(',',':'))+'\n'
    need(0<len(sec.encode())<=LOG,'bounded actual new raw section/relocation witness')
    for q in (obj,dep,su):(common/q.name).write_bytes(m.read(q))
    (common/'helper-nm.txt').write_bytes(nm);(common/'section.json').write_text(sec)
    (common/'helper-dependencies.json').write_text(json.dumps(hd,sort_keys=True,separators=(',',':'))+'\n')
    records={}
    for role in ('control','candidate'):
        path=out/role
        need(not archive.exists() and not exe.exists(),'fresh same-path archive and linked ELF')
        archive.write_bytes(exact(m,path/'libtriplebit_core.a',PINS['roles'][role]['libtriplebit_core.a']))
        command=link_recipe(m,obj,exe,archive);link_recipes=[]
        m.record_compile(command,build,path/'count-link.log',link_recipes)
        exact(m,path/'count-link.log',PINS['prior_count']['helper_link_log'],LOG)
        need(link_recipes==[command] and recipes==[hcmd],'exact one compile and one link per role')
        exact(m,obj,obj_pin);exact(m,archive,PINS['roles'][role]['libtriplebit_core.a'])
        result,headers,dynamic,needed=m.elf(exe,build)
        need(needed==PINS['needed'],'exact original linked dynamic library names')
        symbols=m.command(['/usr/bin/x86_64-linux-gnu-nm','--defined-only','--format=posix',exe],build)
        need(0<len(symbols)<=LOG and sum(line.startswith(PINS['profile_raw'].encode()+b' T ') for line in symbols.splitlines())==1,'bounded symbol inventory and exact one defined public profile function')
        need(result!=PINS['prior_count']['current_elf'],'distinct revised helper ELF; old control ELF equality no longer expected')
        (path/'uniprot-count-path').write_bytes(m.read(exe))
        (path/'count-elf-headers.txt').write_text(headers);(path/'count-elf-dynamic.txt').write_text(dynamic)
        records[role]={'archive':PINS['roles'][role]['libtriplebit_core.a'],'binary':result,'helper':obj_pin,'needed':needed,'link':command,'profile_defined_once':True}
        archive.unlink();exe.unlink()
    need(records['control']['binary']!=records['candidate']['binary'] and records['control']['link']==records['candidate']['link'],'distinct role ELFs exact same link recipe')
    need(m.source_check(src,expected,dirs)==before and pin(m.read(helper))==PINS['immutable_sources']['uniprot_count_path.cpp'],'full source and common helper unchanged')
    shutil.rmtree(work)
    return {'source':before,'compile':hcmd,'roles':records,'deps_sha256':PINS['helper_deps_sha256'],'previous_current_core_exact':True,'previous_current_elf_exact':False,'new_helper_schema':2,'same_helper_once':True}
def artifact_gate(m,path,complete=False):
    leaves,dirs=m.walk(path,MEMBER)
    need(dirs<= {'control','candidate','common'},'exact evidence directory scope')
    role={'compiler.log','libtriplebit_core.a','entry.o','entry.o.d','ordinary','elf-headers.txt','elf-dynamic.txt','role.json','count-link.log','uniprot-count-path','count-elf-headers.txt','count-elf-dynamic.txt'}|{Path(p).name+'.o.d' for p in m.CORE}
    common={'common.o','common.d','common.su','helper-nm.txt','section.json','helper-dependencies.json','helper-build.log'}
    allowed={'manifest.json','SHA256SUMS'}|{r+'/'+n for r in ('control','candidate') for n in role}|{'common/'+n for n in common}
    need(set(leaves)<=allowed and sum(v[1] for v in leaves.values())<=TOTAL,'bounded exact static receipt paths and aggregate cap')
    for name,v in leaves.items():need(v[1]<=(LOG if Path(name).suffix in ('.log','.json','.txt','.d','.su') or name=='SHA256SUMS' else MEMBER),'bounded static member')
    if complete:need(set(leaves)==allowed-{'SHA256SUMS'} and len(leaves)==74,'exact complete success before checksum')
    return leaves
def main():
    check_gate()
    repo=Path.cwd().resolve();m,head=checked_source(repo)
    runner=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    work=runner/'count-control-scan-work-diagnostic';helper_work=runner/'uniprot-version-compiler';out=runner/'mandatory-count-sink-uniprot-static'
    need(not any(p.exists() for p in (work,helper_work,out)),'fresh exact private compiler-only scopes')
    work.mkdir(mode=0o700);helper_work.mkdir(mode=0o700);out.mkdir(mode=0o700)
    for role,mode in (('control',None),('candidate',1)):
        target=out/role;target.mkdir()
        r=m.role(repo,PINS['parent'],mode,'diagnostic',work,target)
        verify_role(m,r,target,role)
    shutil.rmtree(work)
    helper=helper_and_links(m,repo,out,helper_work)
    before_tools(m)
    need(checked_source(repo)[1]==head,'exact unchanged compile-only source')
    result={'kind':'mandatory-count-sink-uniprot-compile-only','head':head,'parent':PINS['parent'],'pins':PINS,'helper':helper,'native':False,'real_data_used':False,'performance_claim':False}
    (out/'manifest.json').write_text(json.dumps(result,sort_keys=True,separators=(',',':'))+'\n')
    leaves=artifact_gate(m,out,True)
    (out/'SHA256SUMS').write_text(''.join(sha(m.read(v[0]))+'  '+p+'\n' for p,v in sorted(leaves.items())))
    need(len(artifact_gate(m,out))==75,'complete raw checksummed compiler-only artifact')
def standalone_gate(path):
    check_gate()
    # Load only the exact inherited compiler for bounded evidence traversal.
    repo=Path.cwd().resolve();m,_=checked_source(repo)
    leaves=artifact_gate(m,path)
    need(len(leaves)==75 and 'SHA256SUMS' in leaves,'exact success artifact inventory')
    listed=m.read(leaves['SHA256SUMS'][0],LOG)
    expected=''.join(sha(m.read(v[0]))+'  '+p+'\n' for p,v in sorted(leaves.items()) if p!='SHA256SUMS').encode()
    need(listed==expected,'exact success artifact checksum map')
def selftest():
    a,b=(PINS['roles'][n] for n in ('control','candidate'))
    need(len(a)==len(b)==29 and a['libtriplebit_core.a']==PINS['prior_count']['current_archive'] and a['entry.o']==b['entry.o'],'exact prior focused raw member map and old current default core')
    need(a['libtriplebit_core.a']!=b['libtriplebit_core.a'] and a['ordinary']!=b['ordinary'],'distinct candidate raw core/CLI from prior focused')
    check_gate()
    head='1'*40
    event={'created':True,'before':'0'*40,'ref':'refs/heads/'+PINS['branch'],'after':head}
    exact_created_push(event,head)
    for key,wrong in [('created',False),('created',1),('before','2'*40),('ref','refs/heads/main'),('after','3'*40),('after','0'*40)]:
        try:exact_created_push({**event,key:wrong},head)
        except ValueError:pass
        else:raise AssertionError('mutated first-created push admitted')
    for key in event:
        try:exact_created_push({k:v for k,v in event.items() if k!=key},head)
        except ValueError:pass
        else:raise AssertionError('missing first-created push coordinate admitted')
    stock=PINS['prior_focused']['current_stock']
    for key,wrong in [('run',0),('head','invalid'),('tree','invalid'),('combined_status','PARTIAL'),('linux_tests',0),('artifacts',1)]:
        previous=stock[key];stock[key]=wrong
        try:
            try:check_gate()
            except (ValueError,TypeError):pass
            else:raise AssertionError('mutated stock admitted')
        finally:stock[key]=previous
    print('pure exact prior raw and combined stock pin map; external first-ref required, no compiler/native')

if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    elif len(sys.argv)==3 and sys.argv[1]=='--artifact-gate':standalone_gate(Path(sys.argv[2]))
    elif len(sys.argv)==1:main()
    else:raise SystemExit('fixed compile-only argv')
