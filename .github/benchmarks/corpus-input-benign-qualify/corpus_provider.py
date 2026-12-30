"""Exact fixed harmless provider verification; no native/helper execution."""
import argparse,io,json,pathlib,stat,zipfile,time
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
CODE=pathlib.Path(__file__).resolve(strict=True).parent
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
BUILD_RUN=52833910953
BUILD_JOB=163550337940
BUILD_ART=18276130269
BUILD_HEAD='b6bde4b93a44e63a6d73fbebb42442b18043d72c'
BUILD_TREE='b894aeaa0ffca3172bfc31914300b3ca4249eb4b'
BUILD_PARENT='c488ccf8c06819e51d739878225f368909c0ad56'
BUILD_BRANCH='validation/corpus-input-benign-build-only-20261231'
BUILD_ZIP_SHA='3ab7b04e3c12c09f0778a002920397abf5321a3eb9bf5a0cac9dfc526fca89dc'
BUILD_ZIP_SIZE=11841
BUILD_CREATED='2026-12-30T20:29:41Z'
BUILD_EXPIRES='2026-12-31T20:29:41Z'
KERNEL_CREATED='2026-12-30T04:46:14Z'
KERNEL_EXPIRES='2027-01-06T04:46:14Z'
BUILD_PROOF_SHA='300c0d0cf56d7f78629b35f55a5aa2ae1c40ccb7c30f69073da837bacaae8ce9'
STATIC_SHA='1775b16686fb73d1ae3dd6df9c508a8717011156178a72e16c2e78d5e5a8b428'
SOURCE_SHA='d088dbb28ce54b24e1bb10e8601939356002275c816d3061ecfa1cbfac51160d'
V2_SHA='7f3f64ee37a5d8876f29de3f10393a243d34e49e33f9d4d5f9ce748a2e4b9a1a'
BIN_SHA='1b6f389b16b64b4487a7a566ac5a4ac9442ae7b2b0e12d2dcb9e3eec9eb497f3'
BIN_SIZE=16616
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
    groups=[{'id':BUILD_ART,'created':BUILD_CREATED,'expires':BUILD_EXPIRES},{'id':18210983345,'created':KERNEL_CREATED,'expires':KERNEL_EXPIRES}]
    for x in groups:
        g.need(live.epoch_ns(x['created'])<=moment<live.epoch_ns(x['expires']) and live.epoch_ns(x['expires'])-moment>=live.HEADROOM[stage]*10**9,'all actual pinned artifacts live')
    return {'earliest':proof,'later_artifacts':groups}
def all_live(stage):return evaluate_all(stage,time.time_ns())
def verify_build_zip(raw):
    g.need(len(raw)==BUILD_ZIP_SIZE and g.sha(raw)==BUILD_ZIP_SHA,'exact new harmless compile ZIP')
    members={'benign_input','benign_input.o','binary-undefined.txt','SHA256SUMS','build-proof.json','compiler-version.txt','elf-dynamic.txt','elf-header.txt','elf-versions.txt','object-sections-relocs.txt','object-undefined.txt'}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();g.need(len(infos)==len(members) and set(z.namelist())==members,'exact safe compile-only archive membership')
        files={}
        for i in infos:
            g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and 0<i.file_size<=65536,'bounded regular flat member')
            files[i.filename]=z.read(i)
        g.need(files['SHA256SUMS']==''.join(f'{g.sha(files[n])}  {n}\n' for n in sorted(members-{'SHA256SUMS'})).encode(),'exact canonical checksums')
    p=g.unique_json(files['build-proof.json']);summary=g.unique_json(g.read_regular(CODE/'COMPILER-ACTUAL-PROOF.json',g.MIB,STATIC_SHA))
    g.need(g.sha(files['build-proof.json'])==BUILD_PROOF_SHA and p['source_sha256']==SOURCE_SHA and p['source_only_integration_manifest_sha256']==V2_SHA and g.sha(g.read_regular(CODE/'MANIFEST-V2.json',g.MIB))==V2_SHA and p['ci']=={'head_sha':BUILD_HEAD,'job':'corpus-benign-build-only','run_attempt':'1','run_id':str(BUILD_RUN)},'exact reviewed compile source and old V2 source-only proof')
    g.need(all(p[k] is False for k in ('native_executed','product_native_executed','benchmark_executed','capability_qualified','real_corpus_used')) and summary['actual_raw_static_audit'] is True and summary['capability_qualified'] is False,'compile-only actual proof, not new qualification')
    g.need(summary['artifact']==BUILD_ART and summary['zip_sha256']==BUILD_ZIP_SHA and summary['binary']=={'size':BIN_SIZE,'sha256':BIN_SHA} and summary['build_proof_sha256']==BUILD_PROOF_SHA and p['needed']==['libc.so.6'] and p['elf_interp']=='/lib64/ld-linux-x86-64.so.2' and summary['stack_nonexec'] is True,'exact audited ELF pins')
    g.need(set(p['artifact_files'])==members-{'SHA256SUMS','build-proof.json'} and all(p['artifact_files'][n]=={'size':len(files[n]),'sha256':g.sha(files[n])} for n in p['artifact_files']) and p['artifact_files']['benign_input']==summary['binary'],'exact all raw compiler member digests')
    return files
def verify_meta(m,kind):
    if kind=='build':
        rid,jid,head,branch,tree,parent,artifact,zsha,zsize,created,expires,name,workflow=BUILD_RUN,BUILD_JOB,BUILD_HEAD,BUILD_BRANCH,BUILD_TREE,BUILD_PARENT,BUILD_ART,BUILD_ZIP_SHA,BUILD_ZIP_SIZE,BUILD_CREATED,BUILD_EXPIRES,'corpus-benign-build-only',474856240
        expected_steps=['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact source and compiler-only scope','Upload exact static witness only','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job']
        artname='corpus-input-benign-build-only-'+head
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
    return {
      'build':{'run':BUILD_RUN,'job':BUILD_JOB,'artifact':BUILD_ART,'head':BUILD_HEAD,'zip_sha256':BUILD_ZIP_SHA,'zip_bytes':BUILD_ZIP_SIZE,'created_at':BUILD_CREATED,'expires_at':BUILD_EXPIRES},
      'kernel':{'run':q['run'],'job':q['job'],'artifact':q['artifact'],'head':q['head_sha'],'zip_sha256':q['zip_sha256'],'zip_bytes':q['zip_size'],'created_at':KERNEL_CREATED,'expires_at':KERNEL_EXPIRES}}
def verify_compact_proof(raw):
    x=g.unique_json(raw)
    g.need(raw==g.canon(x)+b'\n' and type(x) is dict and set(x)=={'kind','provider','expiry_before','expiry_after','new_native_executed','real_corpus_used'} and x['kind']=='fixed-synthetic-corpus-qualification-provider-v1' and x['provider']==expected_compact() and x['new_native_executed'] is False and x['real_corpus_used'] is False,'exact canonical complete compact actual provider identity/digests/size/timestamps/schema')
    before=x['expiry_before']['earliest']['observed_utc_epoch_ns'];after=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',before) and x['expiry_after']==evaluate_all('batch',after) and before<=after,'exact provider fixed batch UTC through complete validation')
    return x
def main():
    p=argparse.ArgumentParser();p.add_argument('--workspace',required=True);p.add_argument('--metadata',required=True);p.add_argument('--build-zip',required=True);p.add_argument('--kernel-zip',required=True);a=p.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);before=all_live('batch')
    m={k:{n:g.unique_json(g.read_regular(meta/f'{k}-{n}.json',g.MIB)) for n in ('run','jobs','artifacts','commit')} for k in ('build','kernel')}
    prov={k:verify_meta(m[k],k) for k in m}
    kr=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB);g.need(verify_kernel_qualification(a.kernel_zip),'prior actual old kernel-stop qualification')
    new=g.read_regular(pathlib.Path(a.build_zip),g.MIB,BUILD_ZIP_SHA);files=verify_build_zip(new)
    out=w/'corpus-benign-input';g.need(not out.exists() and not out.is_symlink(),'fresh fixed synthetic artifact input');out.mkdir(mode=0o700)
    for n,b in {**files,'artifact.zip':new}.items():
        f=out/n;g.write_new(f,b);f.chmod(0o500 if n=='benign_input' else 0o400)
    g.write_new(w/'kernel-qualification.zip',kr);(w/'kernel-qualification.zip').chmod(0o400)
    g.need(verify_kernel_qualification(w/'kernel-qualification.zip'),'retained exact original harmless raw proof')
    rec={'kind':'fixed-synthetic-corpus-qualification-provider-v1','provider':prov,'expiry_before':before,'expiry_after':all_live('batch'),'new_native_executed':False,'real_corpus_used':False}
    b=g.canon(rec)+b'\n';g.need(verify_compact_proof(b)==rec,'exact complete compact provider proof');g.write_new(w/'corpus-provider.json',b);(w/'corpus-provider.json').chmod(0o400);g.need(g.read_regular(w/'corpus-provider.json',g.MIB)==b,'exact immutable provider evidence');print(g.sha(b))
if __name__=='__main__':main()
