"""Pure exact RiverBench CURRENT static identity only; no runtime authority."""
import io,zipfile,json,hashlib,stat,re
PINS=json.loads("{\"compiler_run\":52992609036,\"job\":164078739782,\"head\":\"f3c2013534443b2e687f06d8e19e3155566ba3cc\",\"tree\":\"2b736caba3d927d84ab0779c311ae495a9bc04b6\",\"parent\":\"c488ccf8c06819e51d739878225f368909c0ad56\",\"artifact\":18340669762,\"zip\":{\"bytes\":3311008,\"sha256\":\"8b7adaebd96fd7568745c0238c7f00eeb3a4b3a1cbe3eadb38a26862f6b6afee\"},\"raw_total\":10308722,\"member_count\":37,\"proofs\":[\"27627c21046d001799e815eefd3caef18ddb6bcd81bbd53127e1dc4125669beb\",\"0fc2e1940eb23385bb1a12d856a85a3ded0c6115095cb66576b50f03427aea76\"],\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"helper\":{\"bytes\":180216,\"sha256\":\"66286ee0421dfbbcef2f23aca13b93c223ea6a93ac50bf289c543d188630d53b\"},\"binary\":{\"bytes\":2892696,\"sha256\":\"b5cc4e93b3af97821415947d76f20bd3a2a08d0d9e5801a747db27c2cc14586c\"},\"members\":{\"SHA256SUMS\":{\"bytes\":3328,\"sha256\":\"de7a13a494df3797173d3a0ff436de081f2cc9cdc75b61a59cd48cefdd7d17ff\"},\"current/common.d\":{\"bytes\":15238,\"sha256\":\"408f0d2d6b6088fd40e89bb4c36be9c42a18d25145be488cd53311cda52ef979\"},\"current/common.o\":{\"bytes\":180216,\"sha256\":\"66286ee0421dfbbcef2f23aca13b93c223ea6a93ac50bf289c543d188630d53b\"},\"current/common.su\":{\"bytes\":11314,\"sha256\":\"0e11a917d8bf5ad92356f6f048f94f902c88082690da81a537f946d9ed578ae4\"},\"current/compile_commands.json\":{\"bytes\":15697,\"sha256\":\"ad26634b82c09276bfc120a7be68d78d640f6d3c8b79466b52a78c84af2cea73\"},\"current/compiler.log\":{\"bytes\":18251,\"sha256\":\"01d4e42eac54784ef8e251499867e8948a63c8e2adf4cba0342ca46ef11ae567\"},\"current/configure.log\":{\"bytes\":650,\"sha256\":\"95d2bbfdc286b7073d4b4840ce2602422b8d921612338197401d0c7d823f023f\"},\"current/dep-algebra.cpp.o.d\":{\"bytes\":17982,\"sha256\":\"9ff801f4f404c66893584f24d559fb330ff9532752d3d560734b4b90ebc863ca\"},\"current/dep-dataset_backup.cpp.o.d\":{\"bytes\":14892,\"sha256\":\"bcabd79c356a8f8605248f098eef3126b73d9990789621cd1bfaf7ac2b398058\"},\"current/dep-dataset_vacuum.cpp.o.d\":{\"bytes\":16114,\"sha256\":\"3ae25fe0712bc6a734b22362b1d5c9dd618460b18932ad511445dffc26350c88\"},\"current/dep-digest.cpp.o.d\":{\"bytes\":12925,\"sha256\":\"c8c83be8656a61e5ff2d61ea96ed34a03fbfb677ec6a75a3f790f027362acd3c\"},\"current/dep-execution.cpp.o.d\":{\"bytes\":17422,\"sha256\":\"067da70b599efaa1fdf6a571acea1566ade375e1c81523740fc8ef288c76bd62\"},\"current/dep-explore.cpp.o.d\":{\"bytes\":14888,\"sha256\":\"9e9051c661f812da9db8be8866d80038b4c45ab612dec53b5acaede3e9aebfba\"},\"current/dep-hybrid.cpp.o.d\":{\"bytes\":14877,\"sha256\":\"25f3422cc198a9c0286a629dd02f66de970c696276d545ebdd3de82e3971238c\"},\"current/dep-parallel_scan.cpp.o.d\":{\"bytes\":14746,\"sha256\":\"a919031e239b0a9b356e8403fccc6433c363df27c3c7387e5d8bd434b5780f3a\"},\"current/dep-query_workers.cpp.o.d\":{\"bytes\":14271,\"sha256\":\"5c658d79b79b63aab88cffde499327aff972c2f04da7cb7bbd08a2ff3bf9b45a\"},\"current/dep-rdf_value.cpp.o.d\":{\"bytes\":13979,\"sha256\":\"6e8cb77dfcce63be8d2a317b10d05d38f9bfd5eec8a051f117ef96dda9cd364f\"},\"current/dep-regex.cpp.o.d\":{\"bytes\":11768,\"sha256\":\"e62938a18f5befa07c1b02dafe07dca690598dfb4d6885dd98b84ce99be48dbb\"},\"current/dep-scan.cpp.o.d\":{\"bytes\":14677,\"sha256\":\"50353d38e6a46b24b37aa9c2555e5a6b72796c1a9fcf5bc4c8fa038852fe693f\"},\"current/dep-shacl.cpp.o.d\":{\"bytes\":15287,\"sha256\":\"c9d6c1121d02dca383790b9aaa2b4e96a8f82f2e78442ee39b8c437125b38819\"},\"current/dep-snapshot.cpp.o.d\":{\"bytes\":20158,\"sha256\":\"2ff434c2eadf84c32c348ef5932f858b61f9c3778d20b79c81ca359c3441e257\"},\"current/dep-sparql_update.cpp.o.d\":{\"bytes\":15653,\"sha256\":\"151a29d7c1af888629d7cbb31b47ba38bf09cf76d1d5667a1144b09abd0e827e\"},\"current/dep-storage.cpp.o.d\":{\"bytes\":16062,\"sha256\":\"e737f33236fd9542e43e9f820c737fb4d1294e91395d25466dac6c8d0b44b6de\"},\"current/dep-syntax.cpp.o.d\":{\"bytes\":14683,\"sha256\":\"8fd96557a492a0b8368ba937af0c9edf961e0be34a256ea7966d6fe4ab58d4c4\"},\"current/dep-text.cpp.o.d\":{\"bytes\":15969,\"sha256\":\"efb4a25b3cefcb26aa7c95f3dead46b03c5eb4c643feb9977bef35e6a7569c7e\"},\"current/dep-vector.cpp.o.d\":{\"bytes\":16249,\"sha256\":\"6bb4975a0d9f6ccc17e3f9a94fa0e5690dd4ea19a4cc7a76a404f821c348baf8\"},\"current/dep-wal_changes.cpp.o.d\":{\"bytes\":14021,\"sha256\":\"f59eb9433185882913f361c4806037812f42b8d2b0f6f1fc384ff90e72044b33\"},\"current/dep-wal_dictionary.cpp.o.d\":{\"bytes\":14361,\"sha256\":\"bd808de196f3c963111f038ea3233a6d950174ffbb894fcc1a6e2265e705848e\"},\"current/elf-dynamic.txt\":{\"bytes\":1826,\"sha256\":\"513e94dff8bece0b8330b823849864a61cab4d2247bef654e291711cce85a7cd\"},\"current/elf-headers.txt\":{\"bytes\":3080,\"sha256\":\"90935ae17cc0667438551d363e7bddaff4d617e7cc407f1defa8d5b64aad700a\"},\"current/helper-build.log\":{\"bytes\":771,\"sha256\":\"a756ac6ea155f80e7093ffee08f6512731224e3c9ec3064fb79d530925d04904\"},\"current/helper-nm.txt\":{\"bytes\":2996,\"sha256\":\"d0e56dd60a81d954e2c62e2cd3b09cf453fd202f95271e4dd33666718f904474\"},\"current/libtriplebit_core.a\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"current/link.txt\":{\"bytes\":1311,\"sha256\":\"cc8f3885f7f8c65d17cf3139a07e7a0843b5db72510b695bc8b6be122235a6e8\"},\"current/riverbench-typed-read\":{\"bytes\":2892696,\"sha256\":\"b5cc4e93b3af97821415947d76f20bd3a2a08d0d9e5801a747db27c2cc14586c\"},\"current/section.json\":{\"bytes\":18147,\"sha256\":\"7881d7bbd4b2811f5526b9a019be3484098c013845efbcc89df50a7281d18858\"},\"manifest.json\":{\"bytes\":1442927,\"sha256\":\"8fb9e3e7ba7748b1907f8dceeb4f7e5a2d366b6fa1a974dc24b53d0457d94d24\"}}}")
MEMBER_CAP=16*1024*1024
TOTAL_CAP=32*1024*1024
LOG_CAP=2_000_000
LOGS={'configure.log','compiler.log','helper-build.log'}
class Hold(Exception):pass
def need(x,m):
    if not x:raise Hold(m)
def info(b):return {'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
def parse(b):
    def unique(rows):
        d={}
        for k,v in rows:
            need(k not in d,'DUPLICATE_JSON');d[k]=v
        return d
    return json.loads(b,object_pairs_hook=unique)
def check_prior(rcc,ordinary):
    need(type(rcc) is bytes and type(ordinary) is bytes and [info(rcc)['sha256'],info(ordinary)['sha256']]==PINS['proofs'],'exact independently reviewed actual proof bytes')
    x=parse(rcc);y=parse(ordinary)
    need(x['run']==PINS['compiler_run'] and x['job']==PINS['job'] and x['head']==PINS['head'] and x['tree']==PINS['tree'] and x['parent']==PINS['parent'] and x['actual']['members']==PINS['members'] and x['actual']['archive']==PINS['archive'] and x['actual']['helper']==PINS['helper'] and x['actual']['binary']==PINS['binary'] and x['actual']['all21_prior_independent_raw_current_pins_exact'] is True,'exact first independent actual source/member/binary proof')
    need(y['status']=='PASS_STATIC_ONLY' and y['run']['id']==PINS['compiler_run'] and y['run']['head']==PINS['head'] and y['artifact']['id']==PINS['artifact'] and y['zip']['sha256']==PINS['zip']['sha256'] and y['zip']['bytes']==PINS['zip']['bytes'] and y['zip']['crc'] is True and y['zip']['unique_members']==PINS['member_count'] and y['zip']['raw_bytes']==PINS['raw_total'] and y['raw']['binary']==PINS['binary'] and y['raw']['helper']==PINS['helper'] and y['raw']['all_raw_verified'] is True,'exact second independent current actual proof')
    return x,y
def select_current_static(raw,rcc,ordinary):
    x,y=check_prior(rcc,ordinary)
    need(type(raw) is bytes and len(raw)<=TOTAL_CAP and info(raw)==PINS['zip'],'exact original provider ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist();names=[i.filename for i in entries]
        need(len(entries)==len(set(names))==PINS['member_count'] and set(names)==set(PINS['members']),'closed actual static inventory')
        total=0;files={}
        for i in entries:
            name=i.filename;cap=LOG_CAP if name.rsplit('/',1)[-1] in LOGS else MEMBER_CAP
            need(not i.is_dir() and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and 0<i.file_size<=cap and i.file_size==PINS['members'][name]['bytes'],'bounded exact regular static member')
            total+=i.file_size;need(total<=TOTAL_CAP,'total raw cap before read')
            b=z.read(i);need(info(b)==PINS['members'][name],'exact static raw member identity');files[name]=b
        need(total==PINS['raw_total'] and z.testzip() is None,'exact static raw size and CRC')
    checks=''.join(info(files[n])['sha256']+'  '+n+'\n' for n in sorted(files) if n!='SHA256SUMS').encode()
    need(files['SHA256SUMS']==checks,'exact canonical 36 checksum rows')
    m=parse(files['manifest.json']);cur=m['current']
    need(m['kind']=='riverbench-typed-baseline-compile-only' and m['head']==PINS['head'] and m['tree']==PINS['tree'] and m['native_executed'] is False and m['real_data_used'] is False and m['performance_claim'] is False and m['prior_same_source_raw_archive_equality'] is True,'exact current producer manifest')
    need(cur['commit']==PINS['parent'] and len(cur['core_objects'])==21 and len(cur['configured_recipes'])==27 and cur['archive']==PINS['archive'] and cur['helper']==PINS['helper'] and cur['binary']==PINS['binary'],'exact current role static recipe and archive')
    bin=files['current/riverbench-typed-read'];need(info(bin)==PINS['binary'],'exact selected CURRENT binary')
    return {'kind':'riverbench-typed-static-current-identity-v1','role':'riverbench-current','wire_mode':0,'source_commit':PINS['parent'],'compile_head':PINS['head'],'compile_tree':PINS['tree'],'artifact_id':PINS['artifact'],'artifact_sha256':PINS['zip']['sha256'],'binary_sha256':PINS['binary']['sha256'],'binary_bytes':PINS['binary']['bytes'],'binary':bin,'identity_only':True,'guard_admission':False}
# Exact independent actual stock-only proof; never equivalent to active runtime authority.
CURRENT_STOCK_PROOF={"bytes":14137,"sha256":"2747745ea5e3502221d62d2ff41ad8acce1f6f04e22c1db76ec7b3bd91a2369e","run":52992609065,"head":PINS["head"],"tree":PINS["tree"]}
def check_stock(raw):
    need(type(raw) is bytes and info(raw)=={k:CURRENT_STOCK_PROOF[k] for k in ("bytes","sha256")},"exact immutable independent stock proof")
    z=parse(raw)
    need(z["status"]=="PASS_STOCK_ONLY" and z["run_id"]==CURRENT_STOCK_PROOF["run"] and z["head"]==PINS["head"] and z["tree"]==PINS["tree"] and z["parent"]==PINS["parent"] and z["provider_run"]=={"event":"push","attempt":1,"conclusion":"success"} and z["artifacts"]=={"total_count":0,"artifacts":[]},"exact current source inherited stock proof")
    jobs={j["id"]:j for j in z["provider_jobs"]}
    expected={164078739202:"success",164078739641:"success",164078739712:"success",164078739908:"success",164078741906:"skipped",164091980489:"skipped"}
    need(len(jobs)==len(expected)==6 and {k:v["conclusion"] for k,v in jobs.items()}==expected and all(j["run_id"]==CURRENT_STOCK_PROOF["run"] and j["head_sha"]==PINS["head"] for j in jobs.values()),"exact inherited stock job identity")
    need(all(jobs[k]["step_count"]==0 for k in (164078741906,164091980489)),"release and publish never executed")
    rawjobs={j["id"]:j for j in z["jobs"]}
    need(set(rawjobs)=={164078739202,164078739641,164078739712,164078739908} and len(rawjobs[164078739641]["ctest_names"])==64 and len(rawjobs[164078739908]["ctest_names"])==74 and len(rawjobs[164078739712]["invocations"])==15 and len(rawjobs[164078739712]["witnesses"])==11 and len(rawjobs[164078739202]["witnesses"])==10 and all(j["raw_error_lines"]==[] for j in rawjobs.values()),"exact actual ordinary named proof")
    return CURRENT_STOCK_PROOF.copy()

ACTIVE_PROVIDER=None
EXTERNAL_ROOT_AUTHORITY=None
def runtime_authority(*args,**kwargs):
    raise Hold('RIVERBENCH_RUNTIME_AUTHORITY_NOT_IMPLEMENTED')
