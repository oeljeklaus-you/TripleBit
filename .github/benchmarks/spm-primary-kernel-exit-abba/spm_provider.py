"""Exact provider admission; no native action."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
SOURCE='3c1c02652fe14f5c49665e30985d15d63897b876'
SOURCE_TREE='59a754166248fea3f14e2fb14e8b3ec3a51344a8'
BASE='c488ccf8c06819e51d739878225f368909c0ad56'
FULL_HEAD='79fcdaf0d570196528aacc75b2ba0e2a6175104e'
FULL_TREE='5761591d2c32164bf6063d81ebb3f6ee61e06906'
BUILD='d9361aead930fe81b56ce132e2320fbe540780a9'
BUILD_TREE='5c020fc8bcbd62e108c2986094bd38f1d5abe3e3'
SOURCE_BRANCH='validation/spm-genuine-resident-first-20261231'
FULL_BRANCH='validation/spm-genuine-resident-full-linux-20261231'
BUILD_BRANCH='validation/spm-genuine-resident-select-section-witness-build-only-20261231'
FAILED='cdf9db3596e9f9dc917ac298816d8a9247d63cb4'
FAILED_TREE='324cebc17d31fa83adc0b6c2a0925087d289e2c3'
FAILED_BRANCH='validation/spm-genuine-resident-select-pair-build-only-20261231'
PINS_SHA='2ba128c5ee533f47e41ba9698d30b2af488499f27e4e0ab5d38e6589d6e92c4a'
MANIFEST_SHA='d6cd817a3cf0b0c32e2d13671f466f7763b09523aa6774946c28771ce8333b57'
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'spm-build-pins.json',g.MIB,PINS_SHA))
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
    g.need(type(p) is dict and set(p)=={'correct','full','oldoff','build','failed','kernel','source-commit','full-commit','build-commit','failed-commit','kernel-commit','build-artifacts','failed-artifacts','kernel-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact complete actual provider run')
        g.need(j['total_count']==len(j['jobs'])==len(expected) and set(by)==set(expected),'exact provider job count')
        for n,x in by.items():g.need(x['id']==expected[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']=='success','exact successful source job')
        return by
    focused=run('correct',52811481564,SOURCE,SOURCE_BRANCH,{'focused (0, 0, 0)':163474085409,'focused (0, 1, 0)':163474085222,'focused (1, 0, 1)':163474084951,'focused (1, 0, 0)':163474085419,'focused (1, 1, 0)':163474085392})
    full=run('full',52814005320,FULL_HEAD,FULL_BRANCH,{'full-correctness (linux-b1-combo-sanitizer-stock, ubuntu-24.04, sanitize)':163482684480,'full-correctness (linux-default-pair, ubuntu-24.04, default-pair)':163482685193,'full-correctness (linux-b1-pair, ubuntu-24.04, b1-pair)':163482684879})
    oldoff=run('oldoff',52814005168,FULL_HEAD,FULL_BRANCH,{'old-off-objects':163482684729})['old-off-objects']
    build=run('build',52822296523,BUILD,BUILD_BRANCH,{'pair':163510820884})['pair']
    bad=p['failed'];br=bad['run'];bj=bad['jobs'];g.need(br['id']==52819004614 and br['run_attempt']==1 and br['head_sha']==FAILED and br['head_branch']==FAILED_BRANCH and br['event']=='push' and br['status']=='completed' and br['conclusion']=='failure' and bj['total_count']==len(bj['jobs'])==1,'exact original failed witness preserved')
    badjob=bj['jobs'][0];g.need(badjob['id']==163499649707 and badjob['name']=='pair' and badjob['status']=='completed' and badjob['conclusion']=='failure' and badjob['head_sha']==FAILED and badjob['run_attempt']==1 and badjob['run_id']==52819004614,'actual original failure')
    badsteps={x['name']:x['conclusion'] for x in badjob['steps']}
    g.need(badsteps['Exact reviewed source and pure raw wire model']=='success' and badsteps['Compile only old analyzed ABC, candidate OFF and ON; never execute helper']=='failure' and badsteps['Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02']=='skipped' and p['failed-artifacts']['total_count']==len(p['failed-artifacts']['artifacts'])==0,'original failed compile and no artifact retained as HOLD')
    kernel=kernel_pins();f=run('kernel',kernel['run'],kernel['head_sha'],'validation/kernel-exit-stop-benign-20261230',{'kernel-exit-stop-benign':kernel['job']})['kernel-exit-stop-benign']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for j in focused.values():
        step(j,'Exact source, SPM OFF projection and three prior inverse proofs');step(j,'Exact nohook or independent diagnostic switch state correctness')
    for n,j in full.items():
        step(j,'Exact clean source and three inverses');step(j,'Full no-hook matrix, exact named native inventory and maintenance')
        if 'sanitize)' in n:step(j,'Exact unchanged stock Makefile sanitizer suite (B1 combo, no hooks)')
        else:step(j,'Opposite build legacy checkpoint compatibility')
    step(oldoff,'Compile only old and candidate OFF at identical absolute paths')
    step(build,'Exact reviewed source and pure raw wire model');step(build,'Compile only old analyzed ABC, candidate OFF and ON; never execute helper')
    u=step(build,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('full-commit',FULL_HEAD,FULL_TREE,SOURCE),('failed-commit',FAILED,FAILED_TREE,FULL_HEAD),('build-commit',BUILD,BUILD_TREE,FAILED)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'exact source lineage')
    e=step(build,'Preserve exact expanded-text evidence and any original cap crossing or failure')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==2,'exact pair and separate text evidence artifacts')
    q=pins();by={x['id']:x for x in a['artifacts']}
    g.need(set(by)=={q['artifact'],q['expanded']['artifact']},'exact actual artifact IDs')
    for x,pin,name,upload in ((by[q['artifact']],q,'spm-genuine-primary-select-section-witness-compile-only-'+BUILD,u),(by[q['expanded']['artifact']],q['expanded'],'spm-primary-static-text-evidence-'+BUILD,e)):
        g.need(x['id']==pin['artifact'] and x['name']==name and x['size_in_bytes']==pin['zip_size'] and x['digest']=='sha256:'+pin['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==q['run'] and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and upload['started_at']<=x['created_at']<=upload['completed_at'],'exact actual uploaded static evidence')
    step(f,'Verify exact reviewed separate source branch');step(f,'Authenticate exact harmless compiler-only artifact; no execution');step(f,'Prepare exact pinned isolated Linux image');step(f,'One harmless kernel-exit-stop gate; no product or privilege change');upload=step(f,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless qualification source/sole parent')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'exact prior harmless provider artifact inventory')
    fz=fa['artifacts'][0];g.need(fz['id']==kernel['artifact'] and fz['name']=='kernel-exit-stop-benign-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and fz['size_in_bytes']==kernel['zip_size'] and fz['digest']=='sha256:'+kernel['zip_sha256'] and fz['expired'] is False and fz['workflow_run']['id']==kernel['run'] and fz['workflow_run']['head_sha']==kernel['head_sha'] and fz['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-20261230' and upload['started_at']<=fz['created_at']<=upload['completed_at'],'exact prior benign provider artifact')
    return True
def validate_expanded(path):
    q=pins()['expanded'];raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'] and q['complete_text'] is False,'actual original expanded witness remains unavailable')
    manifest=g.unique_json(g.read_regular(CODE/'spm-build-manifest.json',g.MIB,MANIFEST_SHA))
    g.need(manifest['expanded_text_witness_complete'] is False and manifest['old']['helper']==manifest['off']['helper']==manifest['on']['helper'],'exact reviewed raw helper and incomplete legacy text')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==3 and set(z.namelist())==set(q['members'])=={'old.json','off.json','on.json'},'exact dedicated immutable mode evidence')
        for m in z.infolist():
            p=q['members'][m.filename];g.need(not m.is_dir() and not stat.S_ISLNK(m.external_attr>>16) and not m.flag_bits&1 and m.file_size==p['size'] and g.sha(z.read(m))==p['sha256'],'exact raw mode text witness')
            v=g.unique_json(z.read(m));mode=m.filename[:-5]
            t=v['original_expanded_text_witness']
            g.need(v['mode']==mode.upper() and v['object_sha256']==q['object_sha256'] and v['section_witness_sha256']==q['section_witness_sha256'] and t==manifest['expanded_text_witnesses'][mode] and t=={'cap_bytes':2000000,'cleanup_reaped':True,'complete_stdout_bytes':None,'complete_stdout_sha256':None,'kind':'expanded-text-v1','observed_prefix_bytes':2000001,'observed_stderr_prefix_bytes':0,'returncode':-9,'status':'UNAVAILABLE_CAP_CROSSED'},'exact original text cap HOLD, not complete')
    return True
def validate_pair(directory):
    d=pathlib.Path(directory);q=pins();expected=q['members'];g.need({x.name for x in d.iterdir()}==set(expected)|{'artifact.zip'},'exact pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact provider ZIP size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(expected)==7 and set(z.namelist())==set(expected),'exact flat bounded archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=g.read_regular(d/i.filename,16*g.MIB,m['sha256']);g.need(b==z.read(i),'exact retained artifact member')
            st=(d/i.filename).stat()
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('spm-primary-select-off','spm-primary-select-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'spm-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--expanded-zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('correct','full','oldoff','build','failed','kernel')}
    for k in ('source-commit','full-commit','build-commit','failed-commit','build-artifacts','failed-artifacts','kernel-commit','kernel-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True and validate_expanded(a.expanded_zip) is True,'actual green source and prior genuine harmless qualification')
    kernel=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel['zip_sha256']);g.write_new(w/'kernel-qualification.zip',kernel_raw);(w/'kernel-qualification.zip').chmod(0o400)
    g.need(verify_kernel_qualification(w/'kernel-qualification.zip') is True,'retained exact prior harmless proof')
    ep=pins()['expanded'];raw=g.read_regular(pathlib.Path(a.expanded_zip),g.MIB,ep['zip_sha256']);g.write_new(w/'expanded-evidence.zip',raw);(w/'expanded-evidence.zip').chmod(0o400)
    g.need(validate_expanded(w/'expanded-evidence.zip') is True,'retained exact incomplete expanded evidence')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'spm-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==7 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('spm-primary-select-off','spm-primary-select-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'spm-provider.json',raw)
    live.require_live('batch')
    print(g.sha(raw))
if __name__=='__main__':main()
