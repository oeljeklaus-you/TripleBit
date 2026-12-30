"""Actual provider and safe build-only artifact admission, not native execution."""
import io,pathlib,stat,zipfile,json,argparse
import recovery_guard as g
import prework_guard as h
import fd_exit_observer as fd_oracle
SOURCE='7bc8b9f3e6e533ecdd58ffac06f4d3172a05532b'
SOURCE_TREE='f0edf44e6453fee7097543aace599446978643b6'
BASE='bfe2f8113f28bf84bf9c1378c8bfad721530be09'
BUILD='995c73d3b1a959e39cba87ede0eb86dc6ac868e4'
BUILD_TREE='c558532473102db98fde197e4f0c42c92954a079'
SOURCE_BRANCH='validation/reactive-domain-linux-frozen-fix-20261230'
BUILD_BRANCH='validation/reactive-domain-timing-build-20261230'
ORDINARY=52673292720
CORRECT=52673292634
COMPILE=52674737051
ARTIFACT=18210210180
PINS_SHA='ba774c2ef3b937caded09ed678842e87e057327f65f9ec151f3ac8a0e30815fd'
MANIFEST_SHA='62119a85cd5c2c3468a35339fc874dd58d21dc67546f3a7f491cb4c54c2e4ae5'
FD_PINS_SHA='c455719182a497d57726b58b434e8d3a5c3a0bfa803924124d7b973b810f7fd1'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():
    return g.unique_json(g.read_regular(CODE/'rdp-build-pins.json',g.MIB,PINS_SHA))
def fd_pins():
    return g.unique_json(g.read_regular(CODE/'fd-qualification-pins.json',g.MIB,FD_PINS_SHA))
def verify_fd_qualification(path):
    q=fd_pins();raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256'])
    g.need(len(raw)==q['zip_size'] and q['fd_exit_revision']==h.FD_EXIT_REVISION and q['fd_exit_path_exercised'] is False,'exact actual prior qualification, new FD-denial path not executed')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected)==11 and set(z.namelist())==set(expected),'exact bounded prior qualification archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact prior raw qualification member')
        pref='prework-benign-bounded/'
        ob=z.read(pref+'prework-probe-observed.json')
        g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual independently observed normal return bytes')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'prework-fd-exit-benign','run_attempt':'1','run_id':str(q['run'])}
        g.need(v['kind']=='benign-prework-fd-exit-observed-v2' and v['returncode']==0 and v['ci']==ci and v['fd_exit_revision']==h.FD_EXIT_REVISION and v['fd_exit_path_exercised'] is False and v['fd_exit_evidence_sha256'] is None,'exact prior harmless gate, not forced EACCES evidence')
        g.need(v['base_guard_sha256']=='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0' and v['prework_guard_sha256']=='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d' and v['launcher_sha256']=='d68cc798593ca33078995b8cf60d27b274a09ee290a08784a9bae5e70ee2c08f' and v['observer_sha256']=='20df4e628cfa637b08d01ad63fd6eb14745cdadd8e8c5523eebe5badcc400ba3','exact guard/launcher/observer prior scope')
        n=pref+'prework-probe-run1/';t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial')
        vr=z.read(n+'probe-verification.json');vrx=g.unique_json(vr)
        g.need(g.sha(t)==v['terminal_sha256'] and g.sha(marker)==v['completion_candidate_sha256'] and g.sha(vr)==v['verification_sha256']==v['stdout_sha256'] and v['stderr_sha256']==g.sha(b'') and v['approval_sha256']==g.sha(z.read(pref+'prework-probe-proof/approval.json')) and v['attempt_sha256']==g.sha(z.read(pref+'prework-probe-proof/attempt-once.json')),'exact prior raw proof pins')
        g.need(vrx['final_event']=='PREWORK_PROBE_PASS' and vrx['product_native_executed'] is False and vrx['product_ci_pass'] is False and vrx['performance_claim'] is False and vrx['fd_exit_path_exercised'] is False,'prior harmless result, not product or performance')
        g.need(stdout==h.PREWORK_READY+b'B1_PREWORK_BENIGN_PASS_V1\n' and stderr==status==b'' and d['fd_exit_race'] is None and d['exit_race'] is not None,'exact harmless stdout and separate existing ENOENT path')
        g.need(h.validate_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,v['elapsed_s'])==d and fd_oracle.verify_fd_exit(d,stdout,stderr,status) is True,'independently verify actual prior benign terminal; FD proof explicit null')
    return True
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'ordinary','correct','build','fd','fd-commit','fd-artifacts','source-commit','build-commit','build-artifacts'},'exact provider inventory')
    def run(k,rid,head,branch,expected,skipped):
        row=p[k];r=row['run'];jobs=row['jobs']
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','actual complete exact first attempt')
        by={x['name']:x for x in jobs['jobs']}
        g.need(jobs['total_count']==len(jobs['jobs'])==len(expected)+len(skipped) and set(by)==set(expected)|set(skipped),'exact job names')
        for n,j in by.items():
            good=n in expected
            g.need(j['id']==(expected[n] if good else skipped[n]) and j['run_id']==rid and j['run_attempt']==1 and j['head_sha']==head and j['status']=='completed' and j['conclusion']==('success' if good else 'skipped'),'all required provider job results')
        return by
    run('ordinary',ORDINARY,SOURCE,SOURCE_BRANCH,{'build (ubuntu-latest)':163009489880,'build (macos-latest)':163009489687,'sanitizer':163009489243,'container':163009489814},{'release-artifacts':163009491285,'publish-release':163021653572})
    c=run('correct',CORRECT,SOURCE,SOURCE_BRANCH,{'linux-first (off)':163009489779,'linux-first (on)':163009489077,'linux-first (on-frozen)':163009489746},{})
    b=run('build',COMPILE,BUILD,BUILD_BRANCH,{'build-only':163014207461},{})['build-only']
    fd=fd_pins();f=run('fd',fd['run'],fd['head_sha'],'validation/prework-fd-exit-benign-20261230',{'prework-fd-exit-benign':fd['job']},{})['prework-fd-exit-benign']
    def step(j,n):
        hits=[s for s in j['steps'] if s['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step')
        return hits[0]
    for job in c.values():
        for n in ('Admit exact independent candidate source','Compile one exact diagnostic correctness variant','Independent actual native correctness and bounded diagnostics (no timing)','Upload exact source and correctness diagnostic receipt only'):step(job,n)
    step(b,'Verify fixed build-only script and exact no-hook pair (never execute helper)');u=step(b,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,BASE),('build-commit',BUILD,BUILD_TREE,SOURCE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'actual exact source commit tree and sole parent')
    a=p['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole artifact')
    x=a['artifacts'][0];q=pins()
    g.need(x['id']==ARTIFACT and x['name']=='rdp-no-hook-build-only-'+BUILD and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['workflow_run']['id']==COMPILE and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and u['started_at']<=x['created_at']<=u['completed_at'],'exact actual artifact and upload')
    step(f,'Verify exact reviewed separate source branch');step(f,'Authenticate exact harmless compiler-only artifact; no execution');step(f,'Prepare exact pinned isolated Linux image');step(f,'One harmless prework gate with separate FD-exit proof; no product or forced exception');upload=step(f,'Preserve independent harmless gate evidence including HOLD')
    fc=p['fd-commit'];g.need(fc['sha']==fd['head_sha'] and fc['tree']['sha']==fd['tree'] and [v['sha'] for v in fc['parents']]==[fd['parent']],'exact prior harmless qualification source/sole parent')
    fa=p['fd-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'exact prior harmless provider artifact inventory')
    fz=fa['artifacts'][0];g.need(fz['id']==fd['artifact'] and fz['name']=='prework-fd-exit-benign-qualification-'+fd['head_sha']+'-'+str(fd['run']) and fz['size_in_bytes']==fd['zip_size'] and fz['digest']=='sha256:'+fd['zip_sha256'] and fz['expired'] is False and fz['workflow_run']['id']==fd['run'] and fz['workflow_run']['head_sha']==fd['head_sha'] and fz['workflow_run']['head_branch']=='validation/prework-fd-exit-benign-20261230' and upload['started_at']<=fz['created_at']<=upload['completed_at'],'exact prior benign provider artifact')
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
            g.need(st.st_mode&0o777==(0o500 if i.filename in ('rdp-off','rdp-on') else 0o400),'exact file modes')
    m=g.read_regular(d/'manifest.json',g.MIB,MANIFEST_SHA)
    g.need(m==g.read_regular(CODE/'rdp-build-manifest.json',g.MIB,MANIFEST_SHA),'actual independently reviewed build proof')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--fd-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('ordinary','correct','build','fd')}
    for k in ('source-commit','build-commit','build-artifacts','fd-commit','fd-artifacts'):p[k]=load(k)
    g.need(verify_provider(p) is True and verify_fd_qualification(a.fd_zip) is True,'actual green source and prior genuine harmless qualification')
    fd=fd_pins();fd_raw=g.read_regular(pathlib.Path(a.fd_zip),g.MIB,fd['zip_sha256']);g.write_new(w/'fd-qualification.zip',fd_raw);(w/'fd-qualification.zip').chmod(0o400)
    g.need(verify_fd_qualification(w/'fd-qualification.zip') is True,'retained exact prior harmless proof')
    q=pins();raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'],'exact archive size')
    d=w/'rdp-artifacts';d.mkdir(mode=0o700)
    (d/'artifact.zip').write_bytes(raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==4 and set(z.namelist())==set(q['members']),'exact safe archive')
        for i in z.infolist():
            m=q['members'][i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'],'exact safe member')
            b=z.read(i);g.need(g.sha(b)==m['sha256'],'exact actual member digest')
            f=d/i.filename;f.write_bytes(b);f.chmod(0o500 if i.filename in ('rdp-off','rdp-on') else 0o400)
    g.need(validate_pair(d) is True,'actual reviewed pair')
    raw=g.canon(p)+b'\n';g.write_new(w/'rdp-provider.json',raw)
    print(g.sha(raw))
if __name__=='__main__':main()
