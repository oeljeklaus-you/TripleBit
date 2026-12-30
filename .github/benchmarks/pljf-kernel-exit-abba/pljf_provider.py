"""Actual provider and safe build-only artifact admission, not native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
SOURCE='78b3f50669c9b8575f5d94df7f55dbe39c4f2ff2'
SOURCE_TREE='0103577e7706879d1e84182af1865c037ba276b8'
BASE='0e58d233a9469933db5e0aff179f9ef7f19d9efb'
BUILD='7a74a6d7828a218ff404c0c3fadcb094203c91e7'
BUILD_TREE='969631da6d5e052f88853b269f6d0c4bfe5ce31d'
SOURCE_BRANCH='validation/pljf-linux-first-20261230'
BUILD_BRANCH='validation/pljf-timing-build-20261230'
ORDINARY=52676138677
CORRECT=52676138723
COMPILE=52677718919
ARTIFACT=18211071386
PINS_SHA='4860872084fb88fffb3b9ae0a0762bafeeafef7f640062b94e871cd9cf39ea2e'
MANIFEST_SHA='c0a0de3e4be9bf1a1e7164888b09acddf8885c82959d680191b3c541aeb9ba4e'
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
FULL=52676897758
FULL_HEAD='c14ab00cf421f2ec60bf784de2a12347c214be17'
FULL_TREE='86372e096e41bdb25aa337e44016aaa6d1236031'
FULL_BRANCH='validation/pljf-linux-full-on-20261230'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'pljf-build-pins.json',g.MIB,PINS_SHA))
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
    g.need(type(p) is dict and set(p)=={'ordinary','correct','full','build','kernel','kernel-commit','kernel-artifacts','source-commit','full-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped):
        row=p[k];r=row['run'];jobs=row['jobs']
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','actual complete exact first attempt')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(expected)+len(skipped) and set(by)==set(expected)|set(skipped),'exact job names')
        for n,j in by.items():
            good=n in expected
            g.need(j['id']==(expected[n] if good else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped'),'all required provider job results')
        return by
    run('ordinary',ORDINARY,SOURCE,SOURCE_BRANCH,{'build (ubuntu-latest)':163018778420,'build (macos-latest)':163018778847,'sanitizer':163018778821,'container':163018778737},{'release-artifacts':163018780223,'publish-release':163043747311})
    c=run('correct',CORRECT,SOURCE,SOURCE_BRANCH,{'exact (off)':163018778205,'exact (on)':163018777853,'exact (endpoint)':163018778249},{})
    full=run('full',FULL,FULL_HEAD,FULL_BRANCH,{'full-linux (off)':163021288803,'full-linux (on)':163021289080,'sanitizer':163021289216},{})
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'build-only':163024010555},{})['build-only']
    kernel=kernel_pins();f=run('kernel',kernel['run'],kernel['head_sha'],'validation/kernel-exit-stop-benign-20261230',{'kernel-exit-stop-benign':kernel['job']},{})['kernel-exit-stop-benign']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for job in c.values():
        for n in ('Build exact receipt and work-counter regression (no timed helper)','Exact receipt, immutable generation and fallback assertions'):step(job,n)
    for n,job in full.items():
        step(job,'Admit identical PLJF product and workflow-only delta')
        if n=='sanitizer':
            step(job,'Full ordinary Make test with PLJF frozen and endpoint ON under ASan UBSan')
            step(job,'Explicit PLJF and frozen correctness test under ASan UBSan')
        else:
            step(job,'Full uninstrumented release build')
            step(job,'Complete uninstrumented CTest regression')
    step(b,'Verify fixed build-only script and exact no-hook pair (never execute helper)');u=step(b,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('build-commit',BUILD,BUILD_TREE,SOURCE),('full-commit',FULL_HEAD,FULL_TREE,SOURCE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='pljf-no-hook-build-only-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
    step(f,'Verify exact reviewed separate source branch');step(f,'Authenticate exact harmless compiler-only artifact; no execution');step(f,'Prepare exact pinned isolated Linux image');step(f,'One harmless kernel-exit-stop gate; no product or privilege change');upload=step(f,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless qualification source/sole parent')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'exact prior harmless provider artifact inventory')
    fz=fa['artifacts'][0];g.need(fz['id']==kernel['artifact'] and fz['name']=='kernel-exit-stop-benign-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and fz['size_in_bytes']==kernel['zip_size'] and fz['digest']=='sha256:'+kernel['zip_sha256'] and fz['expired'] is False and fz['workflow_run']['id']==kernel['run'] and fz['workflow_run']['head_sha']==kernel['head_sha'] and fz['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-20261230' and upload['started_at']<=fz['created_at']<=upload['completed_at'],'exact prior benign provider artifact')
    return True
def validate_pair(directory):
    d=pathlib.Path(directory);q=pins();expected=q['members'];g.need({x.name for x in d.iterdir()}==set(expected)|{'artifact.zip'},'exact pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact provider ZIP size')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(expected)==4 and set(z.namelist())==set(expected),'exact flat bounded archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=g.read_regular(d/i.filename,16*g.MIB,m['sha256']);g.need(b==z.read(i),'exact retained artifact member')
            st=(d/i.filename).stat()
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('pljf-off','pljf-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'pljf-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('ordinary','correct','full','build','kernel')}
    for k in ('source-commit','full-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual green source and prior genuine harmless qualification')
    kernel=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel['zip_sha256']);g.write_new(w/'kernel-qualification.zip',kernel_raw);(w/'kernel-qualification.zip').chmod(0o400)
    g.need(verify_kernel_qualification(w/'kernel-qualification.zip') is True,'retained exact prior harmless proof')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'pljf-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==4 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('pljf-off','pljf-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'pljf-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
