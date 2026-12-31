"""Exact private finite compile/correctness and current default16 harmless admission.
Exact actual independently verified default16 raw authority.
No product execution or generic executable input.
"""
import argparse,io,pathlib,stat,zipfile,json
import recovery_guard as g
import live_expiry as live
import finite_scope as scope
import prework_probe as benign_launch
import observe_prework_probe as benign_observer
import kernel_exit_observer as kernel
import default_scope_observer as default_scope
SOURCE='bc4b6d3a0606d7c90bbe057eaedce87bc3b0209e'
SOURCE_TREE='8c17a7be77cd5ac2039513bd03615c1b64f54948'
SOURCE_PARENT='8df6431ddd2298f5896ed884216c0865e0c9861a'
SOURCE_BRANCH='validation/apc-pbp-typed-owner-finite-write-correctness-20261231'
BUILD='8fe63bd1cc58ae89c4ec509946fdd5d1fd0fb95f'
BUILD_TREE='001d16c064ba94a49596c83692d6bc6c7731942b'
BUILD_BRANCH='validation/apc-pbp-typed-owner-finite-write-compile-20261231'
PINS_SHA='d19d940954a0941040bb75d37b582fe2da0ddc171f85e3e6d113b082c584d1e1'
DEFAULT_AUTHORITY_READY=True
KERNEL_PINS_SHA='693e9e32d48c8b8e79b1ca2af91b2d795901490e2501bf560caa45cc1baf2763'
KERNEL_SUMMARY_SHA='5e64792c3cafe1ec467fefdbdab7b612f027ea0b700ed74ac8b15d77ade03c8a'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'finite-build-pins.json',g.MIB,PINS_SHA))
def kernel_pins():
    g.need(DEFAULT_AUTHORITY_READY is True and g.shape(KERNEL_PINS_SHA) and g.shape(KERNEL_SUMMARY_SHA),'HOLD: actual independent default16 scope authority not yet qualified')
    return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def selection(workspace):
    w=pathlib.Path(workspace);raw=g.read_regular(w/'finite-group.json',4096);r=g.unique_json(raw)
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='finite-group-v1' and r['stack']=='default16' and r['group'] in scope.GROUPS and r['sequence']==scope.GROUPS[r['group']] and r['artifact_id']==pins()['artifact_id'] and r['pins_sha256']==PINS_SHA and raw==g.canon(r)+b'\n','exact one finite group')
    return r
def verify_provider(p):
    q=kernel_pins()
    g.need(type(p) is dict and set(p)=={'correct','build','kernel','source-commit','build-commit','kernel-commit','build-artifacts','kernel-artifacts','allocation-failure','selection'},'exact actual provider inventory')
    def run(k,rid,head,branch,jobs):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact first actual provider run')
        g.need(j['total_count']==len(j['jobs'])==len(jobs) and set(by)==set(jobs),'exact provider job inventory')
        for n,x in by.items():g.need(x['id']==jobs[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in x['steps']),'exact actual successful job and all steps')
        return by
    correct=run('correct',52881674591,SOURCE,SOURCE_BRANCH,{'focused (on)':163711662944,'focused (san)':163711662525})
    build=run('build',52883765589,BUILD,BUILD_BRANCH,{'focused (on)':163718609574})['focused (on)']
    kj=run('kernel',q['run'],q['head_sha'],q['branch'],{'kernel-exit-stop-benign':q['job']})['kernel-exit-stop-benign']
    def step(j,n):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step');return hits[0]
    for j in correct.values():
        for n in ('Exact source-only child and prior owner HOLD','Build actual exact uniform PBP codec/view/resident stack, typed Owner OFF/ON','Exact finite accepted-write correctness U D H only','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02'):step(j,n)
    for n in ('Exact source-only child and prior owner HOLD','Build actual exact uniform PBP codec/view/resident stack, typed Owner OFF/ON','Static ELF/archive proof only, never invoke either helper'):step(build,n)
    upload=step(build,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for n in ('Verify exact reviewed separate source branch','Authenticate exact harmless compiler-only artifact; no execution','Prepare exact pinned isolated Linux image','One harmless kernel-exit-stop gate; no product or privilege change'):step(kj,n)
    kup=step(kj,'Preserve independent harmless gate evidence including HOLD')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,SOURCE_PARENT),('build-commit',BUILD,BUILD_TREE,SOURCE),('kernel-commit',q['head_sha'],q['tree'],q['parent'])]:
        z=p[k];g.need(z['sha']==head and z['tree']['sha']==tree and [v['sha'] for v in z['parents']]==[parent],'exact lineage')
    b=pins();arts=p['build-artifacts'];g.need(arts['total_count']==len(arts['artifacts'])==1,'sole actual compile artifact')
    z=arts['artifacts'][0];g.need(z['id']==b['artifact_id'] and z['name']=='apc-pbp-typed-owner-finite-write-compile-on-'+BUILD and z['size_in_bytes']==b['size'] and z['digest']=='sha256:'+b['zip_sha256'] and z['expired'] is False and z['created_at']==b['created_utc'] and z['expires_at']==b['expires_utc'] and z['workflow_run']['id']==b['run'] and z['workflow_run']['head_sha']==BUILD and z['workflow_run']['head_branch']==BUILD_BRANCH and upload['started_at']<=z['created_at']<=upload['completed_at'],'exact raw compile artifact identity')
    arts=p['kernel-artifacts'];g.need(arts['total_count']==len(arts['artifacts'])==1,'sole current default scope artifact')
    z=arts['artifacts'][0];g.need(z['id']==q['artifact'] and z['name']=='kernel-exit-stop-benign-default16-qualification-'+q['head_sha']+'-'+str(q['run']) and z['size_in_bytes']==q['zip_size'] and z['digest']=='sha256:'+q['zip_sha256'] and z['expired'] is False and z['created_at']==q['created_utc'] and z['expires_at']==q['expires_utc'] and z['workflow_run']['id']==q['run'] and z['workflow_run']['head_sha']==q['head_sha'] and z['workflow_run']['head_branch']==q['branch'] and kup['started_at']<=z['created_at']<=kup['completed_at'],'exact actual default scope artifact')
    old=p['allocation-failure'];g.need(old['id']==52876115417 and old['head_sha']=='e3f56fa004a1ce457e32d6a18e4f27f9ca7cae15' and old['run_attempt']==1 and old['status']=='completed' and old['conclusion']=='failure','actual prior bad_alloc HOLD preserved')
    return True
def validate_pair(directory,stack):
    g.need(stack=='default16','only previously validated default scope')
    q=pins();d=pathlib.Path(directory);g.need({x.name for x in d.iterdir()}=={'artifact.zip','official-binary','diagnostic-binary'},'exact retained artifact/binary inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['size'] and (d/'artifact.zip').stat().st_mode&0o777==0o400,'exact retained static ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];g.need(len(z.infolist())==len(e)==33 and set(z.namelist())==set(e) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB and z.testzip() is None,'exact bounded actual raw compile archive')
        for i in z.infolist():
            m=e[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact raw compile archive member')
        for kind in ('official','diagnostic'):
            pin=q['binaries'][kind];path=d/(kind+'-binary');b=g.read_regular(path,4*g.MIB,pin['sha256'])
            g.need(len(b)==pin['size'] and b==z.read(pin['path']) and path.stat().st_mode&0o777==0o500,'exact retained approved ELF')
        raw_static=z.read('static-build.json');m=g.unique_json(raw_static)
        g.need(g.sha(raw_static)==q['static_manifest_sha256'] and m['compile_only'] is True and m['executable_invoked'] is False and m['archive_sha256']==q['archive_sha256'] and m['prior_correctness_run']==52881674591 and m['prior_stock_owner_hold'] is True,'exact actual static proof, no native')
    return True
def verify_kernel_qualification(path,benign_input):
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'] and summary['actual_raw_independent'] is True and summary['artifact']==q['artifact'] and summary['zip_sha256']==q['zip_sha256'] and summary['product_native_executed'] is False,'actual independently audited distinct default scope')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected) and set(z.namelist())==set(expected) and z.testzip() is None,'exact prior qualified default scope raw archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact prior default qualification member')
        pref='prework-benign-bounded/';n=pref+'prework-probe-run1/';pr=pref+'prework-probe-proof/'
        ob=z.read(pref+'prework-probe-observed.json');g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual prior external normal return')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'kernel-exit-stop-benign','run_attempt':'1','run_id':str(q['run'])}
        ap=z.read(pr+'approval.json');x=benign_launch.approval_schema(ap,g.sha(ap),q['launcher_sha256'])
        g.need(x['ci']==v['ci']==ci and v['returncode']==0 and v['kernel_exit_stop_observed'] is True and v['observer_sha256']==q['observer_sha256'] and v['launcher_sha256']==q['launcher_sha256'] and x['allocator']['mode']=='default','exact actual default16 scope authority')
        t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial')
        vr=z.read(n+'probe-verification.json');sr=z.read(n+'default-scope.json')
        g.need(benign_launch.validate_artifact_zip(pathlib.Path(benign_input),x) is True,'exact current renewed benign raw artifact matches prior actual approval')
        vv=benign_launch.validate_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,x,v['elapsed_s'])
        g.need(kernel.verify(d,stdout,stderr,status) is True and default_scope.verify_scope(sr,d),'complete actual prior kernel and default stack witnesses')
        attempt=z.read(pr+'attempt-once.json');g.need(attempt==g.canon({'kind':'benign-prework-attempt-once-v1','approval_sha256':g.sha(ap),'prework_guard_sha256':benign_launch.PREWORK_SHA,'launcher_sha256':q['launcher_sha256']})+b'\n','actual prior once receipt')
        vv.update({'default_scope_sha256':g.sha(sr),'approval_sha256':g.sha(ap),'prework_guard_sha256':benign_launch.PREWORK_SHA,'launcher_sha256':q['launcher_sha256'],'attempt_sha256':g.sha(attempt),'ci':ci})
        g.need(vr==g.canon(vv)+b'\n' and ob==g.canon(benign_observer.observation(vv,vr,q['launcher_sha256'],q['observer_sha256'],ci,v['elapsed_s']))+b'\n','actual prior rederived entire observer proof')
        g.need(summary['observed']==v and summary['default_scope_sha256']==g.sha(sr),'exact independently audited prior default scope identity')
        u=g.unique_json(z.read('prework-benign-provider/utc-chain.json'));records={}
        order=[('host-before-fetch','batch',False),('host-before-zip','batch',False),('host-after-provider','batch',False),('host-before-container','batch',False),('container-preapproval','arm',True),('container-preprobe','arm',True),('container-postprobe','finish',True),('host-final','finish',False)]
        last=0
        for name,stage,inside in order:
            raw_clock=z.read((pref if inside else 'prework-benign-provider/')+name+'.json');r=g.unique_json(raw_clock);g.need(r==live.evaluate(stage,r['observed_utc_epoch_ns']) and raw_clock==(json.dumps(r,sort_keys=True)+'\n').encode() and r['observed_utc_epoch_ns']>=last,'exact prior actual canonical UTC record');last=r['observed_utc_epoch_ns'];records[name]=r
        provider_raw=z.read('prework-benign-provider/verification.json');pv=g.unique_json(provider_raw)
        g.need(pv['artifact_id']==18296255932 and pv['native_executed'] is False and pv['product_native_executed'] is False,'exact prior renewed static provider receipt')
        g.need(u=={'kind':'renewed-benign-utc-chain-v1','default_scope_sha256':g.sha(sr),'records':records,'actual_cutoff_pass':True,'provider_sha256':g.sha(provider_raw),'observed_sha256':g.sha(ob)},'prior exact UTC scope and provider binding')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    kernel_pins();live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('correct','build','kernel')}
    for k in ('source-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts','allocation-failure'):p[k]=load(k)
    q=pins();sel={'kind':'finite-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['artifact_id'],'pins_sha256':PINS_SHA};p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip,w/'prework-benign-input') is True,'actual exact finite/default authority')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['size'],'exact actual compile bytes')
    d=w/'finite-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==33 and set(z.namelist())==set(q['members']) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB,'exact bounded actual archive')
        for kind in ('official','diagnostic'):
            path=d/(kind+'-binary');v=q['binaries'][kind];b=z.read(v['path'])
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact approved ELF raw bytes');g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'exact retained pair');g.write_new(w/'finite-group.json',g.canon(sel)+b'\n')
    g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'finite-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
