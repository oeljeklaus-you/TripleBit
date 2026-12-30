"""Exact fixed harmless provider verification; no native/helper execution."""
import argparse,io,json,pathlib,stat,zipfile,time,os,sys,subprocess
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
CODE=pathlib.Path(__file__).resolve(strict=True).parent
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
BUILD_RUN=52859526045
BUILD_JOB=163637198357
BUILD_ART=18285676400
BUILD_HEAD='bf8f10040ee1f75654bf7f616bdd1efbb9cc2a62'
BUILD_TREE='c44dcde9f3f5ace2c0484d1d7ac39e8e6f89eae4'
BUILD_PARENT='87773c71a8edceba5a478de343dd0f89312df61c'
BUILD_BRANCH='validation/corpus-dc-tiny-build-only-20261231'
BUILD_ZIP_SHA='9843d10281a08fb0aa2bf71fda7fbb0aeb9e545661bc4a9818f5eca02dc4de7e'
BUILD_ZIP_SIZE=12681
BUILD_CREATED='2026-12-30T23:11:41Z'
BUILD_EXPIRES='2026-12-31T23:11:40Z'
KERNEL_CREATED='2026-12-30T04:46:14Z'
KERNEL_EXPIRES='2027-01-06T04:46:14Z'
BUILD_PROOF_SHA='c9b949aef8895fcc87c0311e466bb726e18e5edb01beeeeef9f269f52b140960'
STATIC_SHA='06df8fd0458dc308030d5124913ff3bd3f5c53288a4162d457ba1bc8869e8fb1'
SOURCE_SHA='030f01b5e82d68117f2d904a255dcd05acaa1ed1bbb9126133414241442cfcb8'
BIN_SHA='a9756542e2b5bd0e70d2c6f11bc068a0f3a7c6c3192634d07306e8439a23d163'
BIN_SIZE=16680
V5={'run':52845902271,'job':163591025628,'artifact':18280043462,'head':'2d593c1d79a131822a63bd524b9bb52d1c9de60b','zip_bytes':44832,'zip_sha256':'db12d1084a6025327680cce8ddd86b49cb01b8fe8b88f40d572f05c2ef2b0b80','created_at':'2026-12-30T21:43:23Z','expires_at':'2027-01-06T21:43:21Z'}
NEG={'run':52849914511,'job':163604678367,'artifact':18281991021,'head':'25b136ec4e6616d3bdb337e9a538095e725d250e','zip_bytes':79987,'zip_sha256':'39f26839fbbaa8ba6f65f97a29fab74be31a928f34e9bb988f9a3d213f4c4218','created_at':'2026-12-30T22:08:58Z','expires_at':'2027-01-06T22:08:57Z'}
OLD36={'run':52833910953,'job':163550337940,'artifact':18276130269,'head':'b6bde4b93a44e63a6d73fbebb42442b18043d72c','zip_bytes':11841,'zip_sha256':'3ab7b04e3c12c09f0778a002920397abf5321a3eb9bf5a0cac9dfc526fca89dc','created_at':'2026-12-30T20:29:41Z','expires_at':'2026-12-31T20:29:41Z'}
OLD_SOURCE='dd9528556d04fe7cfb0d16d1b3fb59203281dae4ab810f469e958d83dc9aa543'
NEG_SOURCE='7aa0195aab71b65978ec2b40bb057cba76eace2ba8321f21cf1f584503f12cdd'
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
    groups=[{'id':BUILD_ART,'created':BUILD_CREATED,'expires':BUILD_EXPIRES},{'id':18210983345,'created':KERNEL_CREATED,'expires':KERNEL_EXPIRES}]+[{'id':q['artifact'],'created':q['created_at'],'expires':q['expires_at']} for q in (OLD36,V5,NEG)]
    for x in groups:
        g.need(live.epoch_ns(x['created'])<=moment<live.epoch_ns(x['expires']) and live.epoch_ns(x['expires'])-moment>=live.HEADROOM[stage]*10**9,'all actual pinned artifacts live')
    return {'earliest':proof,'later_artifacts':groups}
def all_live(stage):return evaluate_all(stage,time.time_ns())
def verify_build_zip(raw):
    g.need(len(raw)==BUILD_ZIP_SIZE and g.sha(raw)==BUILD_ZIP_SHA,'exact tiny D/C compiler ZIP')
    summary=g.unique_json(g.read_regular(CODE/'DC-STATIC-PROOF.json',g.MIB,STATIC_SHA))
    members=set(summary['artifact_files'])|{'SHA256SUMS','build-proof.json'}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();g.need(len(infos)==len(members)==12 and set(z.namelist())==members and z.testzip() is None,'exact tiny ZIP inventory and CRC')
        files={}
        for i in infos:
            g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<i.file_size<=65536,'bounded regular flat member')
            files[i.filename]=z.read(i)
    p=g.unique_json(files['build-proof.json'])
    g.need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in sorted(members-{'SHA256SUMS'})).encode() and g.sha(files['build-proof.json'])==BUILD_PROOF_SHA and p['source_sha256']==SOURCE_SHA==g.sha(g.read_regular(CODE/'dc_tiny_input.cpp',g.MIB)) and p['ci']=={'head_sha':BUILD_HEAD,'job':'corpus-dc-tiny-build-only','run_attempt':'1','run_id':str(BUILD_RUN)},'actual exact reviewed compiler source and all raw members')
    g.need(all(p[k] is False for k in ('native_executed','product_native_executed','benchmark_executed','capability_qualified','real_corpus_used')) and p['needed']==['libc.so.6'] and p['elf_interp']=='/lib64/ld-linux-x86-64.so.2' and p['static_stack_frames']==[48,240] and p['static_stack_frame_sum_bytes']==288 and summary['elf_nx_pie_libc_only'] is True and summary['actual_symbols_exact'] is True,'exact actual static-only ELF proof')
    g.need(summary['artifact_id']==BUILD_ART and summary['zip_sha256']==BUILD_ZIP_SHA and summary['artifact_proof_sha256']==BUILD_PROOF_SHA and p['artifact_files']==summary['artifact_files']=={n:{'size':len(files[n]),'sha256':g.sha(files[n])} for n in members-{'SHA256SUMS','build-proof.json'}} and p['artifact_files']['dc_tiny_input']=={'size':BIN_SIZE,'sha256':BIN_SHA},'exact all raw compiler member digests')
    return files
def prior_dirs():
    if CODE==pathlib.Path('/bench-dc'):
        a,b=pathlib.Path('/bench-code'),pathlib.Path('/bench-negative')
    else:
        a,b=CODE.parent/'corpus-input-benign-qualify',CODE.parent/'corpus-wrong-final-grant'
    for d,hsh in ((a,OLD_SOURCE),(b,NEG_SOURCE)):
        g.need(d.resolve(strict=True)==d and not d.is_symlink(),'exact prior canonical source path')
        if CODE==pathlib.Path('/bench-dc'):g.need(bool(os.statvfs(d).f_flag&os.ST_RDONLY),'actual readonly prior source mount')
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
    return results
def verify_meta(m,kind):
    if kind in ('old36','v5','negative'):return prior_meta(m,kind)
    if kind=='build':
        rid,jid,head,branch,tree,parent,artifact,zsha,zsize,created,expires,name,workflow=BUILD_RUN,BUILD_JOB,BUILD_HEAD,BUILD_BRANCH,BUILD_TREE,BUILD_PARENT,BUILD_ART,BUILD_ZIP_SHA,BUILD_ZIP_SIZE,BUILD_CREATED,BUILD_EXPIRES,'corpus-dc-tiny-build-only',474995762
        expected_steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact source and compiler-only scope','Upload exact static witness only','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
        artname='corpus-dc-tiny-build-only-'+head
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
    return {'old36':OLD36,'v5':V5,'negative':NEG,
      'build':{'run':BUILD_RUN,'job':BUILD_JOB,'artifact':BUILD_ART,'head':BUILD_HEAD,'zip_sha256':BUILD_ZIP_SHA,'zip_bytes':BUILD_ZIP_SIZE,'created_at':BUILD_CREATED,'expires_at':BUILD_EXPIRES},
      'kernel':{'run':q['run'],'job':q['job'],'artifact':q['artifact'],'head':q['head_sha'],'zip_sha256':q['zip_sha256'],'zip_bytes':q['zip_size'],'created_at':KERNEL_CREATED,'expires_at':KERNEL_EXPIRES}}
def verify_compact_proof(raw):
    x=g.unique_json(raw)
    g.need(raw==g.canon(x)+b'\n' and type(x) is dict and set(x)=={'kind','provider','expiry_before','expiry_after','new_native_executed','real_corpus_used','prior_actual'} and x['kind']=='fixed-synthetic-corpus-qualification-provider-v1' and x['provider']==expected_compact() and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact canonical complete compact actual provider identity/digests/size/timestamps/schema')
    before=x['expiry_before']['earliest']['observed_utc_epoch_ns'];after=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',before) and x['expiry_after']==evaluate_all('batch',after) and before<=after,'exact provider fixed batch UTC through complete validation')
    return x
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--metadata',required=True);p.add_argument('--build-zip',required=True);p.add_argument('--kernel-zip',required=True);p.add_argument('--old36-zip',required=True);p.add_argument('--v5-zip',required=True);p.add_argument('--negative-zip',required=True);a=p.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);before=all_live('batch')
    m={k:{n:g.unique_json(g.read_regular(meta/f'{k}-{n}.json',g.MIB)) for n in ('run','jobs','artifacts','commit')} for k in ('build','kernel','old36','v5','negative')}
    prov={k:verify_meta(m[k],k) for k in m}
    kr=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB);g.need(verify_kernel_qualification(a.kernel_zip),'prior actual old kernel-stop qualification')
    new=g.read_regular(pathlib.Path(a.build_zip),g.MIB,BUILD_ZIP_SHA);files=verify_build_zip(new)
    out=w/'dc-tiny-input';g.need(not out.exists() and not out.is_symlink(),'fresh fixed synthetic artifact input');out.mkdir(mode=0o700)
    for n,b in {**files,'artifact.zip':new}.items():
        f=out/n;g.write_new(f,b);f.chmod(0o500 if n=='dc_tiny_input' else 0o400)
    g.write_new(w/'kernel-qualification.zip',kr);(w/'kernel-qualification.zip').chmod(0o400)
    g.need(verify_kernel_qualification(w/'kernel-qualification.zip'),'retained exact original harmless raw proof')
    raws={k:g.read_regular(pathlib.Path(getattr(a,k+'_zip')),g.MIB) for k in ('old36','v5','negative')}
    prior=prior_raw(raws)
    root=w/'dc-prior';g.need(not root.exists() and not root.is_symlink(),'fresh exact prior raw workspace');root.mkdir(mode=0o700)
    for k,b in raws.items():g.write_new(root/(k+'.zip'),b);(root/(k+'.zip')).chmod(0o400)
    rec={'kind':'fixed-synthetic-corpus-qualification-provider-v1','provider':prov,'expiry_before':before,'expiry_after':all_live('batch'),'new_native_executed':False,'real_corpus_used':False,'prior_actual':prior}
    b=g.canon(rec)+b'\n';g.need(verify_compact_proof(b)==rec,'exact complete compact provider proof');g.write_new(w/'corpus-provider.json',b);(w/'corpus-provider.json').chmod(0o400);g.need(g.read_regular(w/'corpus-provider.json',g.MIB)==b,'exact immutable provider evidence');print(g.sha(b))
if __name__=='__main__':main()
