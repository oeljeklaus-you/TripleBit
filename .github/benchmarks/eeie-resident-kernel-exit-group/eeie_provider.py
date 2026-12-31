"""Exact provider and raw static pair admission; no product execution."""
import argparse,io,pathlib,stat,zipfile
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import eeie_scope as scope
SOURCE='f8db4a8b5ca287b6b0b38ec31d90f88a123ff47e'
SOURCE_TREE='f8a126ffcc648cf3af938a5943a230708fb03a06'
SOURCE_PARENT='36d9d7a8e452be7f9dc151aaf7e5f3884d55f481'
SOURCE_BRANCH='validation/eeie-genuine-resident-focused-20261231'
BUILD='2e14dcb2a8582eb70ad2901b8fd04c04a33538f9'
BUILD_TREE='f55ae703f3e41114bc7c38288112922e3029f763'
BUILD_BRANCH='validation/eeie-resident-matched-locale-fix-20261231'
PINS_SHA='628583237564dcd136a9a4c65b7ce9c66e6acefc8cf7ca855013fe773d245ce4'
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'eeie-build-pins.json',g.MIB,PINS_SHA))
def selection(workspace):
    w=pathlib.Path(workspace);raw=g.read_regular(w/'eeie-group.json',4096);r=g.unique_json(raw)
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='resident-group-v1' and r['stack'] in scope.STACKS and r['group'] in scope.GROUPS and r['sequence']==scope.GROUPS[r['group']] and r['artifact_id']==pins()['stacks'][r['stack']]['id'] and r['pins_sha256']==PINS_SHA and raw==g.canon(r)+b'\n','exact finite group and stack')
    return r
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
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'resident','correct','old-off','build','kernel','source-commit','full-commit','failed-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts','selection'},'exact provider inventory')
    def run(k,rid,head,branch,expected):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact actual successful provider run')
        g.need(j['total_count']==len(j['jobs'])==len(expected) and set(by)==set(expected),'exact job inventory')
        for n,x in by.items():g.need(x['id']==expected[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']=='success','exact actual job')
        return by
    full_head='855b3c5d5f31ae34dcf124a3e855e02ea89966d2';full_branch='validation/eeie-endpoint-incidence-full-linux-20261231'
    resident=run('resident',52861013973,SOURCE,SOURCE_BRANCH,{'focused (offdiag)':163642243293,'focused (on)':163642243624,'focused (san)':163642243908,'focused (ondiag)':163642244001,'focused (off)':163642244088})
    full=run('correct',52859710302,full_head,full_branch,{'full (release-pair)':163637816401,'full (sanitizer)':163637816817})
    oldoff=run('old-off',52859710294,full_head,full_branch,{'old-off':163637816657})
    build=run('build',52866251497,BUILD,BUILD_BRANCH,{'compiler-only':163660150714})
    kernel=kernel_pins();kj=run('kernel',kernel['run'],kernel['head_sha'],'validation/kernel-exit-stop-benign-20261230',{'kernel-exit-stop-benign':kernel['job']})['kernel-exit-stop-benign']
    def step(j,n,conclusion='success'):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']==conclusion,'actual required named step');return hits[0]
    for j in resident.values():
        step(j,'Exact scoped source');step(j,'Uniform flags and actual build witness');step(j,'Fixed exact focused correctness, no timing benchmark');step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for n,j in full.items():
        step(j,'Exact focused-qualified source');step(j,'Full ordinary stock CTest and applicable sanitizer nohook')
        san=n.endswith('(sanitizer)');step(j,'Exact opposite build checkpoint and native scene equality','skipped' if san else 'success');step(j,'Existing stock Makefile sanitizer nohook ON','success' if san else 'skipped');step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for j in oldoff.values():
        step(j,'Exact focused-qualified parent and source');step(j,'Compile-only same absolute path exact 21 core objects and archive');step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    q=pins()['stacks']['default'];arts=p['build-artifacts'];g.need(arts['total_count']==len(arts['artifacts'])==1,'one static pair artifact only')
    j=build['compiler-only'];step(j,'Exact qualified lineage and default stack nohook compile-only pair');upload=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    x=arts['artifacts'][0];g.need(x['id']==q['id'] and x['name']==q['name'] and x['size_in_bytes']==q['size'] and x['digest']==q['digest'] and x['expired'] is False and x['created_at']==q['created_utc'] and x['expires_at']==q['expires_utc'] and x['workflow_run']['id']==52866251497 and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and upload['started_at']<=x['created_at']<=upload['completed_at'],'exact actual static artifact')
    failed='731e735348e0456054c420af715a97787540861a'
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,SOURCE_PARENT),('full-commit',full_head,'9a51f732e233cad9378892314ff0289f78422c49',SOURCE_PARENT),('failed-commit',failed,'fe53012b261e22b7cf120dc58f201fe3980d741f',SOURCE),('build-commit',BUILD,BUILD_TREE,failed)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'exact source lineage')
    step(kj,'Verify exact reviewed separate source branch');step(kj,'Authenticate exact harmless compiler-only artifact; no execution');step(kj,'Prepare exact pinned isolated Linux image');step(kj,'One harmless kernel-exit-stop gate; no product or privilege change');upload=step(kj,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless source')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'prior harmless artifact inventory')
    z=fa['artifacts'][0];g.need(z['id']==kernel['artifact'] and z['name']=='kernel-exit-stop-benign-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and z['size_in_bytes']==kernel['zip_size'] and z['digest']=='sha256:'+kernel['zip_sha256'] and z['expired'] is False and z['workflow_run']['id']==kernel['run'] and z['workflow_run']['head_sha']==kernel['head_sha'] and z['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-20261230' and upload['started_at']<=z['created_at']<=upload['completed_at'],'actual old harmless provider artifact')
    return True
def validate_pair(directory,stack):
    q=pins()['stacks'][stack];d=pathlib.Path(directory);g.need({x.name for x in d.iterdir()}=={'artifact.zip','off-binary','on-binary'},'exact flat retained pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'] and (d/'artifact.zip').stat().st_mode&0o777==0o400,'exact provider ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];g.need(len(z.infolist())==len(e)==23 and set(z.namelist())==set(e) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB and z.testzip() is None,'exact safe whole raw pair')
        for i in z.infolist():
            m=e[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.external_attr>>16==m['mode'] and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact static pair raw member')
        for mode in ('OFF','ON'):
            p=q['binaries'][mode];path=d/(mode.lower()+'-binary');b=g.read_regular(path,4*g.MIB,p['sha256'])
            g.need(len(b)==p['size'] and b==z.read(mode.lower()+'/'+scope.TARGET) and path.stat().st_mode&0o777==0o500,'exact retained ELF bytes')
        pair=g.unique_json(z.read('pair.json'))
        g.need(g.sha(z.read('pair.json'))==q['pair_manifest_sha256'] and pair['changed_core_objects']==['CMakeFiles/triplebit_core.dir/src/query/execution.cpp.o'] and pair['identical_helper_object'] is True and pair['runtime_executed'] is False and pair['old_off_archive_identity_claim'] is False and pair['source']['head']==BUILD and pair['source']['tree']==BUILD_TREE,'exact independently reviewed static raw pair')
        g.need(z.read('plan.json')==g.read_regular(CODE/'eeie-resident-bench-plan.json',g.MIB,pins()['workload_plan_sha256']) and g.sha(g.read_regular(CODE/'eeie_resident_bench_receipts.py',g.MIB))==pins()['receipt_sha256'],'exact fixed compiled source plan and receiver')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('resident','correct','old-off','build','kernel')}
    for k in ('source-commit','full-commit','failed-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts'):p[k]=load(k)
    q=pins()['stacks'][a.stack]
    sel={'kind':'resident-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['id'],'pins_sha256':PINS_SHA}
    p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual source and genuine prior harmless proof')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'],'exact selected pair ZIP')
    d=w/'eeie-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==23 and set(z.namelist())==set(q['members']) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB,'exact bounded pair archive')
        for mode in ('OFF','ON'):
            path=d/(mode.lower()+'-binary');v=q['binaries'][mode];b=z.read(mode.lower()+'/'+scope.TARGET)
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact selected ELF')
            g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'reviewed complete pair')
    g.write_new(w/'eeie-group.json',g.canon(sel)+b'\n');g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'eeie-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
