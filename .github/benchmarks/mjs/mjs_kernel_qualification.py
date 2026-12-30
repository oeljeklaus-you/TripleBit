"""Exact previously qualified harmless kernel-stop provider proof. No native execution."""
import io,pathlib,stat,zipfile
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def kernel_pins():
    return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def verify_kernel_qualification(path):
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256'])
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

def verify_kernel_metadata(run,jobs,commit,artifacts):
    q=kernel_pins()
    g.need(run['id']==q['run'] and run['run_attempt']==1 and run['event']=='push' and run['head_sha']==q['head_sha'] and run['head_branch']=='validation/kernel-exit-stop-benign-20261230' and run['status']=='completed' and run['conclusion']=='success','actual prior harmless successful first attempt')
    g.need(jobs['total_count']==len(jobs['jobs'])==1,'exact prior harmless job inventory')
    f=jobs['jobs'][0]
    g.need(f['name']=='kernel-exit-stop-benign' and f['id']==q['job'] and f['run_id']==q['run'] and f['run_attempt']==1 and f['head_sha']==q['head_sha'] and f['status']=='completed' and f['conclusion']=='success','actual prior harmless job')
    def step(n):
        hits=[s for s in f['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step');return hits[0]
    step('Verify exact reviewed separate source branch');step('Authenticate exact harmless compiler-only artifact; no execution');step('Prepare exact pinned isolated Linux image');step('One harmless kernel-exit-stop gate; no product or privilege change');upload=step('Preserve independent harmless gate evidence including HOLD')
    g.need(commit['sha']==q['head_sha'] and commit['tree']['sha']==q['tree'] and [v['sha'] for v in commit['parents']]==[q['parent']],'exact prior harmless qualification source/sole parent')
    g.need(artifacts['total_count']==len(artifacts['artifacts'])==1,'exact prior harmless provider artifact inventory')
    z=artifacts['artifacts'][0]
    g.need(z['id']==q['artifact'] and z['name']=='kernel-exit-stop-benign-qualification-'+q['head_sha']+'-'+str(q['run']) and z['size_in_bytes']==q['zip_size'] and z['digest']=='sha256:'+q['zip_sha256'] and z['expired'] is False and z['workflow_run']['id']==q['run'] and z['workflow_run']['head_sha']==q['head_sha'] and z['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-20261230' and upload['started_at']<=z['created_at']<=upload['completed_at'],'exact prior benign provider artifact')
    return True
