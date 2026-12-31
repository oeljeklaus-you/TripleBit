"""Exact fixed harmless provider verification; no native/helper execution."""
import argparse,io,json,pathlib,stat,zipfile,time,os,sys,subprocess
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
CODE=pathlib.Path(__file__).resolve(strict=True).parent
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
BUILD_RUN=52864721573
BUILD_JOB=163654878799
BUILD_ART=18287654316
BUILD_HEAD='4463f56a570ab106ae520f6b9e0f9a6ee292976b'
BUILD_TREE='7249c12c7586cd8521c0ec4edcb129c49edf694d'
BUILD_PARENT='7d995ca5df0b918d73bda3c7a24cb40173f3ba80'
BUILD_BRANCH='validation/corpus-real-dc-build-only-20261231'
BUILD_ZIP_SHA='1d2dc50fe19ced6484c6e0a81cf54279a199233ab4294d875c6e4237be825ce7'
BUILD_ZIP_SIZE=17452
BUILD_CREATED='2026-12-30T23:46:33Z'
BUILD_EXPIRES='2026-12-31T23:46:33Z'
KERNEL_CREATED='2026-12-30T04:46:14Z'
KERNEL_EXPIRES='2027-01-06T04:46:14Z'
BUILD_PROOF_SHA='813496c0965343ec10aca0359a1a67232caf2e681dfe3cbdfa1a98a20581d584'
STATIC_SHA='9c46cf49a4ff67dfe4c2d0da8c122fbcaba17179359121cc1733da1117e4f451'
SOURCE_SHA='e1f6db967c363c9bb39e5aabd0dc6be0f345058dcb8fe7a6f06b8315a933e1a4'
BIN_SHA='9dc3c7ee9e6826eeef4507fc3eea3a5129f14da02e5244bf96c796130baa97c1'
BIN_SIZE=16936
V5={'run':52845902271,'job':163591025628,'artifact':18280043462,'head':'2d593c1d79a131822a63bd524b9bb52d1c9de60b','zip_bytes':44832,'zip_sha256':'db12d1084a6025327680cce8ddd86b49cb01b8fe8b88f40d572f05c2ef2b0b80','created_at':'2026-12-30T21:43:23Z','expires_at':'2027-01-06T21:43:21Z'}
NEG={'run':52849914511,'job':163604678367,'artifact':18281991021,'head':'25b136ec4e6616d3bdb337e9a538095e725d250e','zip_bytes':79987,'zip_sha256':'39f26839fbbaa8ba6f65f97a29fab74be31a928f34e9bb988f9a3d213f4c4218','created_at':'2026-12-30T22:08:58Z','expires_at':'2027-01-06T22:08:57Z'}
OLD36={'run':52833910953,'job':163550337940,'artifact':18276130269,'head':'b6bde4b93a44e63a6d73fbebb42442b18043d72c','zip_bytes':11841,'zip_sha256':'3ab7b04e3c12c09f0778a002920397abf5321a3eb9bf5a0cac9dfc526fca89dc','created_at':'2026-12-30T20:29:41Z','expires_at':'2026-12-31T20:29:41Z'}
OLD_SOURCE='dd9528556d04fe7cfb0d16d1b3fb59203281dae4ab810f469e958d83dc9aa543'
NEG_SOURCE='7aa0195aab71b65978ec2b40bb057cba76eace2ba8321f21cf1f584503f12cdd'
TINY_SOURCE='bc22dc2eced0333eb3d8f7331e20a982807a8dbe4541f3b7858f8c02e9b65ce9'
TINY_STATIC={'run':52859526045,'job':163637198357,'artifact':18285676400,'head':'bf8f10040ee1f75654bf7f616bdd1efbb9cc2a62','zip_bytes':12681,'zip_sha256':'9843d10281a08fb0aa2bf71fda7fbb0aeb9e545661bc4a9818f5eca02dc4de7e','created_at':'2026-12-30T23:11:41Z','expires_at':'2026-12-31T23:11:40Z'}
TINY_ACTUAL={'run':52863259243,'job':163649888712,'artifact':18286977143,'head':'7d995ca5df0b918d73bda3c7a24cb40173f3ba80','zip_bytes':178982,'zip_sha256':'d5b42130c330ede3a59e4514d65ed1d2bb2b13819d799b4e58e9299790dacfad','created_at':'2026-12-30T23:37:03Z','expires_at':'2027-01-06T23:37:01Z'}
OLD_REAL={'run':52854133552,'job':163618931039,'artifact':18283573154,'head':'87773c71a8edceba5a478de343dd0f89312df61c','zip_bytes':17125,'zip_sha256':'88179c3fa34b7469dfafa85d953300c1dcaf9af1ce771031ecdf278fafbedd37','created_at':'2026-12-30T22:35:27Z','expires_at':'2026-12-31T22:35:26Z'}

REAL_SOURCE='088e44d42f3bdbd3cda098ca3feedd19c0699c700000b79094168e2c7e912ff1'
REAL_ACTUAL={'run': 52869528257, 'job': 163671163891, 'artifact': 18289697908, 'head': '4ea1e5f86477bce9062018011803721bf2f9792d', 'zip_bytes': 387770, 'zip_sha256': '56b7255bf423dee47098ac70e7b6e2ebad9cbc3b67b2ba733970e96870e9ad2f', 'created_at': '2026-12-31T00:21:49Z', 'expires_at': '2027-01-07T00:21:47Z'}
DB_STATIC={'run': 52879497974, 'job': 163704455465, 'artifact': 18294164442, 'head': '52cd9effd5deb1bef35dc5138ebb90c3692b598e', 'zip_bytes': 2809104, 'zip_sha256': 'cb4fa32eb7a5ed420d09ddcff1dce6c256fcaef6ad48b4b03c257283c0abbec7', 'created_at': '2026-12-31T01:34:38Z', 'expires_at': '2027-01-01T01:34:36Z'}
DB_ZIP_SHA=DB_STATIC['zip_sha256'];DB_ZIP_CAP=32*g.MIB;DB_MEMBER_CAP=16*g.MIB
DB_BIN_SHA='efb057ecb16b90a382493a3bf8363115b1e48c26ff7612c30abc508406790d7b'
DB_BIN_SIZE=2834608
DB_PROOF_SHA='2d9ec40b450f74e8fb5cbdeb2207a33466877092729d1f90a7b633d0204d2d3e'
REAL_PROOF_SHA='6adb9526cefc78e53ca31339b25c417d99932d30e183855862915564d803139e'
FULL_SOURCE_META_SHA='d42fbed6512a9ef9c611f9d50e4f0eb7999ec84a75e67aa52a5bc120f418e532'
def full_source_pin():
    return g.unique_json(g.read_regular(CODE/'FULL-SOURCE-META.json',g.MIB,FULL_SOURCE_META_SHA))
def verify_full_meta(m):
    pin=full_source_pin();r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    keys=set(pin['run']);run={k:r[k] for k in keys}
    g.need(j['total_count']==len(j['jobs'])==3 and a['total_count']==len(a['artifacts'])==3,'actual full analyzed source sole three jobs and artifacts')
    jobs=[{**{k:x[k] for k in ('id','run_id','head_sha','name','status','conclusion')},'steps':[{k:v[k] for k in ('name','status','conclusion')} for v in x['steps']]} for x in j['jobs']]
    arts=[{**{k:x[k] for k in ('id','name','size_in_bytes','digest','expired','created_at','expires_at')},'workflow_run':{k:x['workflow_run'][k] for k in ('id','head_sha','head_branch')}} for x in a['artifacts']]
    commit={'sha':c['sha'],'tree':c['tree']['sha'],'parents':[p['sha'] for p in c['parents']]}
    g.need(run==pin['run'] and sorted(jobs,key=lambda x:x['id'])==sorted(pin['jobs'],key=lambda x:x['id']) and sorted(arts,key=lambda x:x['id'])==sorted(pin['artifacts'],key=lambda x:x['id']) and commit==pin['commit'] and all(x['expired'] is False for x in arts),'actual exact full source three successful jobs and raw artifact metadata; prior independent full qualification')
    return {'head':commit['sha'],'tree':commit['tree'],'run':run['id'],'jobs':sorted(x['id'] for x in jobs),'artifacts':sorted(x['id'] for x in arts),'pin_sha256':FULL_SOURCE_META_SHA}
def expected_full_source():
    x=full_source_pin();return {'head':x['commit']['sha'],'tree':x['commit']['tree'],'run':x['run']['id'],'jobs':sorted(j['id'] for j in x['jobs']),'artifacts':sorted(a['id'] for a in x['artifacts']),'pin_sha256':FULL_SOURCE_META_SHA}
def verify_new_meta(m,kind):
    pin=REAL_ACTUAL if kind=='real_actual' else DB_STATIC
    r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    if kind=='real_actual':
        workflow,path,branch,tree,parent,name=475047046,'.github/workflows/corpus-real-dc-qualify.yml','validation/corpus-real-dc-qualify-v3-20261231','e47e690abc8fbf86088d2e715fa3b1f6b535b3b5','4463f56a570ab106ae520f6b9e0f9a6ee292976b','corpus-input-benign-qualify'
        artname='fixed-real-dc-qualification-'+pin['head']+'-'+str(pin['run'])
        steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact separate reviewed source','Authenticate exactly nine live harmless artifacts','One fixed official conditional opaque HTTPS transfer only','Prepare exact original isolated Linux image','Original harmless gate then one fixed real-size D/C byte witness','Remove opaque corpus transport even on HOLD','Preserve independent harmless real-size D/C evidence including HOLD','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
    else:
        g.need(kind=='db_static','exact static product metadata lane')
        workflow,path,branch,tree,parent,name=475071027,'.github/workflows/uniprot-fixed-db-build-only.yml','validation/uniprot-fixed-db-off-build-only-20261231','2c3fe2eb24be6ad20b12da13b234bc8c0e06407f','31f0396dec210999e364791f17ea14d15220bd72','compile'
        artname='uniprot-fixed-db-off-build-only-'+pin['head']
        steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Exact source and pure fixed lexical and ordinal models; compile only','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
    g.need(r['id']==pin['run'] and r['workflow_id']==workflow and r['path']==path and r['head_sha']==pin['head'] and r['head_branch']==branch and r['run_attempt']==1 and r['event']=='push' and r['status']=='completed' and r['conclusion']=='success','exact previous byte or compiler-only actual run')
    g.need(j['total_count']==len(j['jobs'])==1,'sole exact actual job')
    j=j['jobs'][0];g.need(j['id']==pin['job'] and j['run_id']==pin['run'] and j['head_sha']==pin['head'] and j['name']==name and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==steps and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'exact actual job and all steps')
    g.need(a['total_count']==len(a['artifacts'])==1,'sole actual artifact');a=a['artifacts'][0]
    g.need(a['id']==pin['artifact'] and a['name']==artname and a['size_in_bytes']==pin['zip_bytes'] and a['digest']=='sha256:'+pin['zip_sha256'] and a['expired'] is False and a['created_at']==pin['created_at'] and a['expires_at']==pin['expires_at'] and a['workflow_run']['id']==pin['run'] and a['workflow_run']['head_sha']==pin['head'] and a['workflow_run']['head_branch']==branch,'exact previous artifact size/digest/live metadata')
    g.need(c['sha']==pin['head'] and c['tree']['sha']==tree and [v['sha'] for v in c['parents']]==[parent],'exact prior source lineage')
    return pin
def verify_db_zip(raw):
    # Separate existing product static archive envelope, not a larger harmless
    # or raw result cap. The independent actual static audit pins every member.
    g.need(type(raw) is bytes and len(raw)==DB_STATIC['zip_bytes']<=DB_ZIP_CAP and g.sha(raw)==DB_ZIP_SHA,'exact authenticated static product archive')
    proof=g.unique_json(g.read_regular(CODE/'DB-STATIC-PROOF.json',g.MIB,DB_PROOF_SHA))
    g.need(proof['artifact']==DB_STATIC['artifact'] and proof['head']==DB_STATIC['head'] and proof['run']==DB_STATIC['run'] and proof['job']==DB_STATIC['job'] and proof['zip_sha256']==DB_ZIP_SHA and proof['zip_bytes']==len(raw) and proof['build_mode']=='ordinary-no-statistics' and proof['same_prior_analyzed_core_archive'] is True and proof['actual_compile_pass'] is True and proof['actual_db_correctness'] is False and proof['actual_no_data_native_timing'] is True and proof['performance_claim'] is False,'exact independent prior static-only proof')
    names=set(proof['members']);g.need(len(names)==14,'exact actual static member count')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();g.need(len(infos)==len(names)==14 and set(z.namelist())==names and sum(i.file_size for i in infos)<=DB_ZIP_CAP and z.testzip() is None,'bounded exact static product member inventory/CRC')
        files={}
        for i in infos:
            g.need(pathlib.PurePosixPath(i.filename).name==i.filename and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=DB_MEMBER_CAP,'exact bounded flat static member')
            b=z.read(i);g.need(proof['members'][i.filename]=={'bytes':len(b),'sha256':g.sha(b)} and len(b)==i.file_size,'exact member digest/size');files[i.filename]=b
    g.need(files['SHA256SUMS']==''.join(g.sha(files[n])+'  '+n+'\n' for n in sorted(names-{'SHA256SUMS'})).encode(),'exact raw member checksums')
    m=g.unique_json(files['manifest.json']);g.need(g.sha(files['manifest.json'])==proof['manifest_sha256'] and m['kind']=='fixed-uniprot-db-off-compile-only-v1' and m['build_mode']=='ordinary-no-statistics' and m['source_sha256']==proof['source_sha256'] and m['head']==proof['head'] and m['tree']==proof['tree'] and m['parent']==proof['parent'] and m['parent_tree']==proof['parent_tree'] and all(m[k] is False for k in ('native_executed','real_data_used','performance_claim')),'exact actual static source proof')
    for n in ('uniprot_fixed_db.cpp','uniprot_fixed_db_receipts.py'):
        g.need(g.sha(g.read_regular(CODE/n,g.MIB))==m['source_sha256']['tests/'+n],'exact pinned DB helper and independent binary receiver source')
    g.need(len(files['uniprot-fixed-db'])==DB_BIN_SIZE and g.sha(files['uniprot-fixed-db'])==DB_BIN_SHA and m['binary']==proof['binary']=={'bytes':DB_BIN_SIZE,'sha256':DB_BIN_SHA} and proof['actual_core_commands']==21 and proof['configured_exact']==27 and proof['public_api_symbols']==['public-parse-query','public-store:build','public-store:select','public-store:size'] and m['archive']==proof['archive'] and proof['archive']['sha256']=='d1492d20f912d0c09b33342405685318d2e1f4783e458bbb2846cb1a147e54c9','exact verified actual DB ELF and source inventory')
    return files
def real_python(script,raw):
    a,b=prior_dirs();c=pathlib.Path('/bench-dc') if CODE==pathlib.Path('/bench-db') else CODE.parent/'corpus-dc-tiny-qualify'
    d=pathlib.Path('/bench-real') if CODE==pathlib.Path('/bench-db') else CODE.parent/'corpus-real-dc-qualify'
    g.need(d.resolve(strict=True)==d and not d.is_symlink(),'canonical old real V3 source')
    if CODE==pathlib.Path('/bench-db'):g.need(bool(os.statvfs(d).f_flag&os.ST_RDONLY),'actual read-only old real V3 source')
    for line in g.read_regular(d/'reviewed-files.sha256',g.MIB,REAL_SOURCE).decode('ascii').splitlines():
        h,n=line.split('  ');g.need(g.shape(h) and pathlib.PurePath(n).name==n,'flat V3 source pins');g.read_regular(d/n,g.MIB,h)
    env={'PATH':'/usr/bin:/bin','PYTHONPATH':os.pathsep.join(map(str,(d,c,a,b))),'LC_ALL':'C','PYTHONNOUSERSITE':'1'}
    q=subprocess.run([sys.executable,'-B','-c',script],cwd=d,env=env,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
    g.need(q.returncode==0 and q.stderr==b'' and len(q.stdout)<=g.MIB,'bounded actual old real pure verifier normal return')
    return g.unique_json(q.stdout)
def verify_real_actual(raw):
    g.need(len(raw)==REAL_ACTUAL['zip_bytes'] and g.sha(raw)==REAL_ACTUAL['zip_sha256'],'exact prior actual real-size byte witness ZIP')
    proof=g.unique_json(g.read_regular(CODE/'REAL-DC-ACTUAL-PROOF.json',g.MIB,REAL_PROOF_SHA))
    g.need(proof['actual_positive'] is True and proof['fixed_real_size_byte_witness'] is True and proof['real_corpus_database_qualified'] is False and proof['product_native_executed'] is False and proof['artifact']==REAL_ACTUAL['artifact'] and proof['zip_sha256']==REAL_ACTUAL['zip_sha256'],'prior byte capability never DB')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(proof['members'])==64 and set(z.namelist())==set(proof['members']) and z.testzip() is None,'exact actual prior real-size raw inventory')
        for i in z.infolist():
            g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.file_size<=g.MIB and proof['members'][i.filename]=={'bytes':i.file_size,'sha256':g.sha(z.read(i))},'exact prior real-size raw member proof')
    ci={'head_sha':REAL_ACTUAL['head'],'run_id':str(REAL_ACTUAL['run']),'run_attempt':'1','job':'corpus-input-benign-qualify'}
    r=real_python("import sys,json,offline_verify as p; print(json.dumps(p.verify(sys.stdin.buffer.read(),"+repr(REAL_ACTUAL['zip_sha256'])+","+repr(ci)+")))",raw)
    g.need(r['actual_positive'] is True and r['ci']==ci and r['fixed_real_size_byte_witness'] is True and r['real_corpus_database_qualified'] is False and r['performance_claim'] is False,'independently reverified prior byte-only actual raw')
    return r
def kernel_pins():
    return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def verify_kernel_qualification(path):
    return verify_kernel_qualification_bytes(g.read_regular(pathlib.Path(path),g.MIB,kernel_pins()['zip_sha256']))
def verify_kernel_qualification_bytes(raw):
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    g.need(type(raw) is bytes and g.sha(raw)==q['zip_sha256'],'exact prior immutable kernel ZIP digest')
    g.need(len(raw)==q['zip_size'] and q['ptrace_revision']==kernel_oracle.REVISION and q['kernel_exit_stop_observed'] is True and q['compact_proof_sha256']==KERNEL_SUMMARY_SHA,'exact prior actual direct kernel-stop qualification pin')
    g.need(summary['artifact_id']==q['artifact'] and summary['zip_sha256']==q['zip_sha256'] and summary['zip_bytes']==q['zip_size'] and summary['kernel_exit_stop_observed'] is True and summary['normal_return_log_matches'] is True,'independent prior actual raw audit')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected)==11 and set(z.namelist())==set(expected)==set(summary['members']),'exact bounded prior qualification archive')
        for i in z.infolist():
            m=expected[i.filename];sm=summary['members'][i.filename]
            g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size']==sm['bytes'] and g.sha(z.read(i))==m['sha256']==sm['sha256'],'independent exact prior raw qualification member')
        pref='prework-benign-bounded/'
        ob=z.read(pref+'prework-probe-observed.json');g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual prior independent normal return bytes')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'kernel-exit-stop-benign','run_attempt':'1','run_id':str(q['run'])}
        g.need(v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==summary['ci']==ci and v['ptrace_revision']==kernel_oracle.REVISION and v['kernel_exit_stop_observed'] is True and v['ptrace_evidence_sha256']==summary['ptrace_evidence_sha256'],'actual direct prior harmless kernel stop')
        g.need(v['base_guard_sha256']=='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0' and v['prework_guard_sha256']=='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb' and v['launcher_sha256']=='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1' and v['observer_sha256']=='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f','exact prior kernel guard/launcher/observer')
        n=pref+'prework-probe-run1/';t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial')
        vr=z.read(n+'probe-verification.json');vrx=g.unique_json(vr)
        g.need(g.sha(t)==v['terminal_sha256'] and g.sha(marker)==v['completion_candidate_sha256'] and g.sha(vr)==v['verification_sha256']==v['stdout_sha256'] and v['stderr_sha256']==g.sha(b'') and v['approval_sha256']==g.sha(z.read(pref+'prework-probe-proof/approval.json')) and v['attempt_sha256']==g.sha(z.read(pref+'prework-probe-proof/attempt-once.json')),'exact prior raw proof pins')
        g.need(vrx['final_event']=='PREWORK_PROBE_PASS' and vrx['product_native_executed'] is False and vrx['product_ci_pass'] is False and vrx['performance_claim'] is False and vrx['kernel_exit_stop_observed'] is True,'prior harmless result, not product timing')
        g.need(stdout==h.PREWORK_READY+b'B1_PREWORK_BENIGN_PASS_V1\n' and stderr==status==b'' and d['fd_exit_race'] is None and d['exit_race'] is None and g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')]))==v['ptrace_evidence_sha256'],'exact prior direct kernel proof, old race paths null')
        g.need(h.validate_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,v['elapsed_s'])==d and kernel_oracle.verify(d,stdout,stderr,status) is True,'independently verify actual prior harmless direct stop/receipt/CONT/reap')
    return True
def evaluate_all(stage,moment):
    proof=live.evaluate(stage,moment)
    groups=[{'id':BUILD_ART,'created':BUILD_CREATED,'expires':BUILD_EXPIRES},{'id':18210983345,'created':KERNEL_CREATED,'expires':KERNEL_EXPIRES}]+[{'id':q['artifact'],'created':q['created_at'],'expires':q['expires_at']} for q in (OLD36,V5,NEG,TINY_STATIC,TINY_ACTUAL,OLD_REAL,REAL_ACTUAL,DB_STATIC)]
    groups += [{'id':a['id'],'created':a['created_at'],'expires':a['expires_at']} for a in full_source_pin()['artifacts']]
    for x in groups:
        g.need(live.epoch_ns(x['created'])<=moment<live.epoch_ns(x['expires']) and live.epoch_ns(x['expires'])-moment>=live.HEADROOM[stage]*10**9,'all actual pinned artifacts live')
    return {'earliest':proof,'later_artifacts':groups}
def all_live(stage):return evaluate_all(stage,time.time_ns())
def verify_build_zip(raw):
    g.need(len(raw)==BUILD_ZIP_SIZE and g.sha(raw)==BUILD_ZIP_SHA,'exact tiny D/C compiler ZIP')
    summary=g.unique_json(g.read_regular(CODE/'REAL-DC-STATIC-PROOF.json',g.MIB,STATIC_SHA))
    members=set(summary['artifact_files'])|{'SHA256SUMS','build-proof.json'}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();g.need(len(infos)==len(members)==12 and set(z.namelist())==members and z.testzip() is None,'exact tiny ZIP inventory and CRC')
        files={}
        for i in infos:
            g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=65536,'bounded regular flat member')
            files[i.filename]=z.read(i)
    p=g.unique_json(files['build-proof.json'])
    g.need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in sorted(members-{'SHA256SUMS'})).encode() and g.sha(files['build-proof.json'])==BUILD_PROOF_SHA and p['source_sha256']==SOURCE_SHA==g.sha(g.read_regular(CODE/'real_dc_input.cpp',g.MIB)) and p['ci']=={'head_sha':BUILD_HEAD,'job':'corpus-real-dc-build-only','run_attempt':'1','run_id':str(BUILD_RUN)},'actual exact reviewed compiler source and all raw members')
    g.need(all(p[k] is False for k in ('native_executed','product_native_executed','benchmark_executed','capability_qualified','real_corpus_used')) and p['needed']==['libc.so.6'] and p['elf_interp']=='/lib64/ld-linux-x86-64.so.2' and p['static_stack_frames']==[384,48,65888,240] and p['static_stack_frame_sum_bytes']==66560 and summary['elf_nx_pie_libc_only'] is True and summary['actual_symbols_exact'] is True,'exact actual static-only ELF proof')
    g.need(summary['artifact_id']==BUILD_ART and summary['zip_sha256']==BUILD_ZIP_SHA and summary['artifact_proof_sha256']==BUILD_PROOF_SHA and p['artifact_files']==summary['artifact_files']=={n:{'size':len(files[n]),'sha256':g.sha(files[n])} for n in members-{'SHA256SUMS','build-proof.json'}} and p['artifact_files']['real_dc_input']=={'size':BIN_SIZE,'sha256':BIN_SHA},'exact all raw compiler member digests')
    return files
def prior_dirs():
    if CODE==pathlib.Path('/bench-db'):
        a,b=pathlib.Path('/bench-code'),pathlib.Path('/bench-negative')
    else:
        a,b=CODE.parent/'corpus-input-benign-qualify',CODE.parent/'corpus-wrong-final-grant'
    for d,hsh in ((a,OLD_SOURCE),(b,NEG_SOURCE)):
        g.need(d.resolve(strict=True)==d and not d.is_symlink(),'exact prior canonical source path')
        if CODE==pathlib.Path('/bench-db'):g.need(bool(os.statvfs(d).f_flag&os.ST_RDONLY),'actual readonly prior source mount')
        raw=g.read_regular(d/'reviewed-files.sha256',g.MIB,hsh)
        for line in raw.decode('ascii').splitlines():
            h,n=line.split('  ');g.need(g.shape(h) and pathlib.PurePath(n).name==n,'flat prior source pin');g.read_regular(d/n,g.MIB,h)
    return a,b
def prior_python(script,raw=None):
    a,b=prior_dirs()
    env={'PATH':'/usr/bin:/bin','PYTHONPATH':str(a)+os.pathsep+str(b),'LC_ALL':'C','PYTHONNOUSERSITE':'1'}
    env.update({k:os.environ[k] for k in ('GITHUB_ACTIONS','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT','GITHUB_SHA','GITHUB_JOB','GITHUB_REF') if k in os.environ})
    q=subprocess.run([sys.executable,'-B','-c',script],cwd=a,env=env,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
    g.need(q.returncode==0 and q.stderr==b'' and len(q.stdout)<=g.MIB,'bounded actual pure prior source verifier normal return')
    return g.unique_json(q.stdout)
def tiny_python(script,raw):
    a,b=prior_dirs();c=pathlib.Path('/bench-dc') if CODE==pathlib.Path('/bench-db') else CODE.parent/'corpus-dc-tiny-qualify'
    g.need(c.resolve(strict=True)==c and not c.is_symlink(),'canonical actual tiny V2 source')
    if CODE==pathlib.Path('/bench-db'):g.need(bool(os.statvfs(c).f_flag&os.ST_RDONLY),'actual readonly tiny source mount')
    pins=g.read_regular(c/'reviewed-files.sha256',g.MIB,TINY_SOURCE)
    for line in pins.decode('ascii').splitlines():
        h,n=line.split('  ');g.need(g.shape(h) and pathlib.PurePath(n).name==n,'exact flat tiny V2 source');g.read_regular(c/n,g.MIB,h)
    env={'PATH':'/usr/bin:/bin','PYTHONPATH':os.pathsep.join(map(str,(c,a,b))),'LC_ALL':'C','PYTHONNOUSERSITE':'1'}
    q=subprocess.run([sys.executable,'-B','-c',script],cwd=c,env=env,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=False)
    g.need(q.returncode==0 and q.stderr==b'' and len(q.stdout)<=g.MIB,'bounded actual original tiny pure verifier normal return')
    return g.unique_json(q.stdout)
def meta_extra(m,kind):
    if kind=='tiny_static':
        x=tiny_python("import json,sys,corpus_provider as p; print(json.dumps(p.verify_meta(json.load(sys.stdin),'build')))",g.canon(m))
        g.need(x==TINY_STATIC,'actual exact tiny static metadata');return x
    pin=TINY_ACTUAL if kind=='tiny_actual' else OLD_REAL
    r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    if kind=='tiny_actual':
        workflow,path,branch,parent,tree,name=475014148,'.github/workflows/corpus-dc-tiny-qualify.yml','validation/corpus-dc-tiny-qualify-20261231','bf8f10040ee1f75654bf7f616bdd1efbb9cc2a62','2a4a315c0acebe0f59860a05b8061475317c3d0c','corpus-input-benign-qualify'
        artname=f"fixed-tiny-dc-qualification-{pin['head']}-{pin['run']}"
        steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact separate reviewed source','Authenticate exactly six live harmless artifacts','Prepare exact original isolated Linux image','Original harmless gate then fixed prefork refusals and one tiny D/C positive','Preserve independent harmless D/C evidence including HOLD','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
    else:
        workflow,path,branch,parent,tree,name=474962247,'.github/workflows/corpus-real-size-benign-build-only.yml','validation/corpus-real-size-benign-fortify-build-only-20261231','474a12812e661269176ede209fcf6b328f27e5c2','9c2fa4fb3be2da791d13cd9a1a684358eef8c6ef','corpus-real-size-build-only'
        artname=f"corpus-real-size-benign-build-only-{pin['head']}"
        steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact source and compiler-only scope','Upload exact static witness only','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
    g.need(r['id']==pin['run'] and r['workflow_id']==workflow and r['path']==path and r['head_sha']==pin['head'] and r['head_branch']==branch and r['run_attempt']==1 and r['event']=='push' and r['status']=='completed' and r['conclusion']=='success','actual exact prior extra provider run')
    g.need(j['total_count']==len(j['jobs'])==1,'sole exact prior extra job')
    j=j['jobs'][0];g.need(j['id']==pin['job'] and j['run_id']==pin['run'] and j['head_sha']==pin['head'] and j['name']==name and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==steps and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'exact prior extra job steps')
    g.need(a['total_count']==len(a['artifacts'])==1,'sole actual prior extra artifact');a=a['artifacts'][0]
    g.need(a['id']==pin['artifact'] and a['name']==artname and a['size_in_bytes']==pin['zip_bytes'] and a['digest']=='sha256:'+pin['zip_sha256'] and a['expired'] is False and a['created_at']==pin['created_at'] and a['expires_at']==pin['expires_at'] and a['workflow_run']['id']==pin['run'] and a['workflow_run']['head_sha']==pin['head'] and a['workflow_run']['head_branch']==branch,'exact prior extra metadata')
    g.need(c['sha']==pin['head'] and c['tree']['sha']==tree and [v['sha'] for v in c['parents']]==[parent],'exact prior extra source')
    return pin
def verify_old_real(raw):
    summary=g.unique_json(g.read_regular(CODE/'OLD-REAL-STATIC-PROOF.json',g.MIB,'105b13f661856c030386d4e5511e1cadeaf421cdf7387cb93c892e79d25d5dfc'))
    members=set(summary['artifact_files'])|{'SHA256SUMS','build-proof.json'}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(members)==12 and set(z.namelist())==members and z.testzip() is None,'exact old real static CRC and inventory')
        files={}
        for i in z.infolist():
            g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=65536,'bounded old real static regular flat member')
            files[i.filename]=z.read(i)
    g.need(g.sha(files['build-proof.json'])==summary['artifact_proof_sha256'] and summary['artifact_files']=={n:{'sha256':g.sha(files[n]),'size':len(files[n])} for n in members-{'SHA256SUMS','build-proof.json'}} and summary['elf_nx_pie_libc_only'] is True and summary['actual_symbols_exact'] is True and summary['capability_qualified'] is False,'exact prior independently audited real-size static bytes')
    return {'member_count':12,'static_proof_sha256':g.sha(files['build-proof.json'])}
def prior_meta(m,kind):
    # Old source's own exact metadata validation for 36B compile and prior V5.
    if kind in ('old36','v5'):
        script="import sys,json,corpus_provider as p,negative_provider as n; x=json.load(sys.stdin); print(json.dumps("+("p.verify_meta(x,'build')" if kind=='old36' else "n.verify_meta(x)")+"))"
        result=prior_python(script,g.canon(m))
        pin=OLD36 if kind=='old36' else V5
        g.need(all(result[k]==v for k,v in pin.items()),'exact prior metadata compact pin')
        return pin
    r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    g.need(r['id']==NEG['run'] and r['workflow_id']==474946585 and r['path']=='.github/workflows/corpus-input-benign-wrong-final-grant.yml' and r['head_sha']==NEG['head'] and r['head_branch']=='validation/corpus-input-benign-wrong-final-grant-20261231' and r['run_attempt']==1 and r['event']=='push' and r['status']=='completed' and r['conclusion']=='success','actual prior wrong-G run')
    g.need(j['total_count']==len(j['jobs'])==1 and j['jobs'][0]['id']==NEG['job'],'exact prior wrong-G job inventory')
    j=j['jobs'][0];g.need(j['run_id']==NEG['run'] and j['head_sha']==NEG['head'] and j['name']=='corpus-input-benign-qualify' and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact reviewed standalone source scope','Authenticate exactly four live harmless provider artifacts','Prepare exact existing isolated Linux image','Original harmless gate then one fixed synthetic wrong final grant witness','Preserve independent harmless wrong grant evidence including HOLD','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual prior wrong-G exact job and steps')
    g.need(a['total_count']==len(a['artifacts'])==1,'sole prior artifact');a=a['artifacts'][0]
    g.need(a['id']==NEG['artifact'] and a['name']==f"fixed-synthetic-corpus-negative-{NEG['head']}-{NEG['run']}" and a['size_in_bytes']==NEG['zip_bytes'] and a['digest']=='sha256:'+NEG['zip_sha256'] and a['expired'] is False and a['created_at']==NEG['created_at'] and a['expires_at']==NEG['expires_at'] and a['workflow_run']['id']==NEG['run'] and a['workflow_run']['head_sha']==NEG['head'] and a['workflow_run']['head_branch']==r['head_branch'],'exact prior wrong-G artifact metadata')
    g.need(c['sha']==NEG['head'] and c['tree']['sha']=='a0da7dd61a9135e5004e4655eea4bb2500a59a13' and [v['sha'] for v in c['parents']]==[V5['head']],'exact actual prior wrong-G source')
    return NEG
def verify_original_build(raw):
    g.need(len(raw)==3872 and g.sha(raw)=='301eb0a05aaf29b11a2de477bf1f3d8dc55cdb11f71f06a5fe8ab244c8ba2a13','exact original compiled raw ZIP')
    pins={'benign_prework':('c34fcbb31861303a09025bc2ec8411770c0a17e610ac7970d3e6f824ec70f445',16352),'build-proof.json':('7a8a524cb9fcb2898f7fa0243246dd2792be89d6bf4b7d9ef0f21989ccef16ef',834),'SHA256SUMS':('a7118090e149306d4adc760044810568331f5ffaa2e23d85e007c2c29b7ffbd2',164)}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==3 and set(z.namelist())==set(pins) and z.testzip() is None,'exact original raw ZIP inventory')
        for i in z.infolist():g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and (g.sha(z.read(i)),i.file_size)==pins[i.filename],'exact original raw member')
    return True
def prior_raw(raws):
    results={}
    for kind,pin in (('old36',OLD36),('v5',V5),('negative',NEG)):
        raw=raws[kind];g.need(len(raw)==pin['zip_bytes'] and g.sha(raw)==pin['zip_sha256'],'exact prior raw ZIP')
        if kind=='old36':
            script="import sys,json,corpus_provider as p; print(json.dumps({'member_count':len(p.verify_build_zip(sys.stdin.buffer.read()))}))"
        elif kind=='v5':
            script="import sys,json,offline_verify as p; print(json.dumps(p.verify(sys.stdin.buffer.read(),"+repr(pin['zip_sha256'])+","+repr({'head_sha':pin['head'],'run_id':str(pin['run']),'run_attempt':'1','job':'corpus-input-benign-qualify'})+")))"
        else:
            script="import sys,json,negative_offline as p; print(json.dumps(p.verify(sys.stdin.buffer.read(),"+repr(pin['zip_sha256'])+","+repr({'head_sha':pin['head'],'run_id':str(pin['run']),'run_attempt':'1','job':'corpus-input-benign-qualify'})+")))"
        r=prior_python(script,raw)
        if kind=='old36':g.need(r=={'member_count':11},'old actual static members')
        elif kind=='v5':g.need(r['actual_positive'] is True and r['actual_prefork_refusals']==3 and r['negative_handshake_qualified'] is False and r['real_corpus_access_qualified'] is False,'prior actual V5 fixed positive')
        else:g.need(r['actual_fixed_wrong_final_grant_refused'] is True and r['actual_native_exitcode']==2 and r['valid_G_written'] is False and r['negative_handshake_qualified'] is False and r['real_corpus_access_qualified'] is False,'prior exact fixed wrong-G negative only')
        results[kind]=r
    for kind,pin in (('tiny_static',TINY_STATIC),('tiny_actual',TINY_ACTUAL),('old_real',OLD_REAL)):
        raw=raws[kind];g.need(len(raw)==pin['zip_bytes'] and g.sha(raw)==pin['zip_sha256'],'exact extra prior raw ZIP')
        if kind=='tiny_static':r=tiny_python("import sys,json,corpus_provider as p; print(json.dumps({'member_count':len(p.verify_build_zip(sys.stdin.buffer.read()))}))",raw);g.need(r=={'member_count':12},'actual tiny static raw')
        elif kind=='tiny_actual':
            script="import sys,json,offline_verify as p; print(json.dumps(p.verify(sys.stdin.buffer.read(),"+repr(pin['zip_sha256'])+","+repr({'head_sha':pin['head'],'run_id':str(pin['run']),'run_attempt':'1','job':'corpus-input-benign-qualify'})+")))"
            r=tiny_python(script,raw)
            g.need(r['actual_positive'] is True and r['actual_prefork_refusals']==3 and r['negative_handshake_qualified'] is False and r['real_corpus_access_qualified'] is False,'prior actual tiny only')
        else:r=verify_old_real(raw)
        results[kind]=r
    results['real_actual']=verify_real_actual(raws['real_actual'])
    return results
def verify_meta(m,kind):
    if kind in ('real_actual','db_static'):return verify_new_meta(m,kind)
    if kind in ('tiny_static','tiny_actual','old_real'):return meta_extra(m,kind)
    if kind in ('old36','v5','negative'):return prior_meta(m,kind)
    if kind=='build':
        rid,jid,head,branch,tree,parent,artifact,zsha,zsize,created,expires,name,workflow=BUILD_RUN,BUILD_JOB,BUILD_HEAD,BUILD_BRANCH,BUILD_TREE,BUILD_PARENT,BUILD_ART,BUILD_ZIP_SHA,BUILD_ZIP_SIZE,BUILD_CREATED,BUILD_EXPIRES,'corpus-real-dc-build-only',475021819
        expected_steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact source and compiler-only scope','Upload exact static witness only','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
        artname='corpus-real-dc-build-only-'+head
    else:
        q=kernel_pins();rid,jid,head,branch,tree,parent,artifact,zsha,zsize,created,expires,name=q['run'],q['job'],q['head_sha'],'validation/kernel-exit-stop-benign-20261230',q['tree'],q['parent'],q['artifact'],q['zip_sha256'],q['zip_size'],KERNEL_CREATED,KERNEL_EXPIRES,'kernel-exit-stop-benign'
        # Exact permissioned source/job identity plus named steps and prior raw kernel proof.
        workflow=473896720
        expected_steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact reviewed separate source branch','Authenticate exact harmless compiler-only artifact; no execution','Prepare exact pinned isolated Linux image','One harmless kernel-exit-stop gate; no product or privilege change','Preserve independent harmless gate evidence including HOLD','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
        artname='kernel-exit-stop-benign-qualification-'+head+'-'+str(rid)
    run,jobs,arts,commit=[m[n] for n in ('run','jobs','artifacts','commit')]
    g.need(run['id']==rid and (workflow is None or run['workflow_id']==workflow) and run['head_sha']==head and run['head_branch']==branch and run['event']=='push' and run['run_attempt']==1 and run['status']=='completed' and run['conclusion']=='success','exact actual prior first provider run')
    g.need(jobs['total_count']==len(jobs['jobs'])==1,'exact prior sole job')
    j=jobs['jobs'][0];g.need(j['id']==jid and j['run_id']==rid and j['head_sha']==head and j['name']==name and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==expected_steps and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'exact actual prior job/step inventory')
    g.need(arts['total_count']==len(arts['artifacts'])==1,'sole prior provider artifact');x=arts['artifacts'][0]
    g.need(x['id']==artifact and x['name']==artname and x['size_in_bytes']==zsize and x['digest']=='sha256:'+zsha and x['expired'] is False and x['created_at']==created and x['expires_at']==expires and x['workflow_run']['id']==rid and x['workflow_run']['head_sha']==head and x['workflow_run']['head_branch']==branch,'exact live prior artifact metadata')
    g.need(commit['sha']==head and commit['tree']['sha']==tree and [v['sha'] for v in commit['parents']]==[parent],'exact prior source tree and parent')
    return {'run':rid,'job':jid,'artifact':artifact,'head':head,'zip_sha256':zsha,'zip_bytes':zsize,'created_at':created,'expires_at':expires}
def expected_compact():
    q=kernel_pins()
    return {'old36':OLD36,'v5':V5,'negative':NEG,'tiny_static':TINY_STATIC,'tiny_actual':TINY_ACTUAL,'old_real':OLD_REAL,'real_actual':REAL_ACTUAL,'db_static':DB_STATIC,
      'build':{'run':BUILD_RUN,'job':BUILD_JOB,'artifact':BUILD_ART,'head':BUILD_HEAD,'zip_sha256':BUILD_ZIP_SHA,'zip_bytes':BUILD_ZIP_SIZE,'created_at':BUILD_CREATED,'expires_at':BUILD_EXPIRES},
      'kernel':{'run':q['run'],'job':q['job'],'artifact':q['artifact'],'head':q['head_sha'],'zip_sha256':q['zip_sha256'],'zip_bytes':q['zip_size'],'created_at':KERNEL_CREATED,'expires_at':KERNEL_EXPIRES}}
def verify_compact_proof(raw):
    x=g.unique_json(raw)
    g.need(raw==g.canon(x)+b'\n' and type(x) is dict and set(x)=={'kind','provider','expiry_before','expiry_after','new_native_executed','real_corpus_used','prior_actual','full_source'} and x['kind']=='fixed-uniprot-db-off-qualification-provider-v1' and x['provider']==expected_compact() and x['full_source']==expected_full_source() and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact canonical complete compact actual provider identity/digests/size/timestamps/schema')
    before=x['expiry_before']['earliest']['observed_utc_epoch_ns'];after=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',before) and x['expiry_after']==evaluate_all('batch',after) and before<=after,'exact provider fixed batch UTC through complete validation')
    return x
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--metadata',required=True);p.add_argument('--build-zip',required=True);p.add_argument('--kernel-zip',required=True);p.add_argument('--old36-zip',required=True);p.add_argument('--v5-zip',required=True);p.add_argument('--negative-zip',required=True);p.add_argument('--tiny-static-zip',required=True);p.add_argument('--tiny-actual-zip',required=True);p.add_argument('--old-real-zip',required=True);p.add_argument('--real-actual-zip',required=True);p.add_argument('--db-static-zip',required=True);a=p.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);before=all_live('batch')
    m={k:{n:g.unique_json(g.read_regular(meta/f'{k}-{n}.json',g.MIB)) for n in ('run','jobs','artifacts','commit')} for k in ('build','kernel','old36','v5','negative','tiny_static','tiny_actual','old_real','real_actual','db_static')}
    prov={k:verify_meta(m[k],k) for k in m}
    full=verify_full_meta({n:g.unique_json(g.read_regular(meta/f'full_source-{n}.json',g.MIB)) for n in ('run','jobs','artifacts','commit')})
    kr=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB);g.need(verify_kernel_qualification(a.kernel_zip),'prior actual old kernel-stop qualification')
    new=g.read_regular(pathlib.Path(a.build_zip),g.MIB,BUILD_ZIP_SHA);files=verify_build_zip(new)
    out=w/'real-dc-input';g.need(not out.exists() and not out.is_symlink(),'fresh fixed synthetic artifact input');out.mkdir(mode=0o700)
    for n,b in {**files,'artifact.zip':new}.items():
        f=out/n;g.write_new(f,b);f.chmod(0o500 if n=='real_dc_input' else 0o400)
    g.write_new(w/'kernel-qualification.zip',kr);(w/'kernel-qualification.zip').chmod(0o400)
    g.need(verify_kernel_qualification(w/'kernel-qualification.zip'),'retained exact original harmless raw proof')
    raws={k:g.read_regular(pathlib.Path(getattr(a,k+'_zip')),g.MIB) for k in ('old36','v5','negative','tiny_static','tiny_actual','old_real','real_actual')}
    prior=prior_raw(raws)
    root=w/'real-dc-prior';g.need(not root.exists() and not root.is_symlink(),'fresh exact prior raw workspace');root.mkdir(mode=0o700)
    for k,b in raws.items():g.write_new(root/(k+'.zip'),b);(root/(k+'.zip')).chmod(0o400)
    db_raw=g.read_regular(pathlib.Path(a.db_static_zip),DB_ZIP_CAP,DB_ZIP_SHA);db_files=verify_db_zip(db_raw)
    dbout=w/'fixed-db-input';g.need(not dbout.exists() and not dbout.is_symlink(),'fresh exact DB static input');dbout.mkdir(mode=0o700)
    for n,b in {'uniprot-fixed-db':db_files['uniprot-fixed-db'],'artifact.zip':db_raw}.items():
        f=dbout/n;g.write_new(f,b);f.chmod(0o500 if n=='uniprot-fixed-db' else 0o400)
    rec={'kind':'fixed-uniprot-db-off-qualification-provider-v1','provider':prov,'full_source':full,'expiry_before':before,'expiry_after':all_live('batch'),'new_native_executed':False,'real_corpus_used':False,'prior_actual':prior}
    b=g.canon(rec)+b'\n';g.need(verify_compact_proof(b)==rec,'exact complete compact provider proof');g.write_new(w/'corpus-provider.json',b);(w/'corpus-provider.json').chmod(0o400);g.need(g.read_regular(w/'corpus-provider.json',g.MIB)==b,'exact immutable provider evidence');print(g.sha(b))
if __name__=='__main__':main()
