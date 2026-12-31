"""Fixed finite SMF qualification: exact historical static and harmless provider packets only."""
import argparse,io,pathlib,stat,zipfile,json
import recovery_guard as g
import live_expiry as live
import finite_scope as scope
import smf_prepare_benign_input as smf_build
import smf_prework_probe as benign_launch
import smf_observe_prework_probe as benign_observer
import smf_kernel_exit_observer as kernel
import smf_live_expiry as smf_expiry
import smf_verify_expiry_chain as smf_chain
import default_scope_observer as default_scope
import finite_historical_smf as historical
SOURCE='bc4b6d3a0606d7c90bbe057eaedce87bc3b0209e'
SOURCE_TREE='8c17a7be77cd5ac2039513bd03615c1b64f54948'
SOURCE_PARENT='8df6431ddd2298f5896ed884216c0865e0c9861a'
SOURCE_BRANCH='validation/apc-pbp-typed-owner-finite-write-correctness-20261231'
BUILD='c0ccb49cdc5c31fec78cb77274e38e466a14a48d'
BUILD_TREE='87d63b7c847db982a9cf6cbdb215a2ba1516e59b'
BUILD_PARENT='58fcb521da8535b4f4db0e645e08f91d5b11c83b'
BUILD_BRANCH='validation/apc-pbp-finite-stable-maps-compile-observed-symbols-20261231'
PINS_SHA='bed0de8e7b11911fd68d96a0ec932b8c2a6f57c21c5712277025f3cdbba4de21'
KERNEL_PINS_SHA='a83854fe49de601a52b6f112efac889a7f1d5f13e17fb9a40b79998cb9534750'
KERNEL_SUMMARY_SHA='7f89a918ead1ae2ccd6401f7d02d6f95fc791840367a88368a970de57af9cedd'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'finite-build-pins.json',g.MIB,PINS_SHA))
def kernel_pins():return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def selection(workspace):
    w=pathlib.Path(workspace);raw=g.read_regular(w/'finite-group.json',4096);r=g.unique_json(raw)
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='finite-group-v1' and r['stack']=='default16' and r['group'] in scope.GROUPS and r['sequence']==scope.GROUPS[r['group']] and r['artifact_id']==pins()['artifact_id'] and r['pins_sha256']==PINS_SHA and raw==g.canon(r)+b'\n','exact one finite qualification group')
    return r
def verify_provider(p):
    keys={'correct','build','stock','kernel','smf-build','source-commit','build-commit','kernel-commit','smf-build-commit','build-artifacts','stock-artifacts','kernel-artifacts','smf-build-artifacts','allocation-failure','prior-runtime-failure','fd-failure','selection'}
    g.need(type(p) is dict and set(p)==keys,'exact actual provider inventory')
    def run(k,rid,head,branch,jobs):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact first actual provider run')
        g.need(j['total_count']==len(j['jobs'])==len(jobs) and set(by)==set(jobs),'exact provider job inventory')
        for n,x in by.items():
            skip=n in ('release-artifacts','publish-release')
            g.need(x['id']==jobs[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']==('skipped' if skip else 'success') and (x['steps']==[] if skip else all(s['status']=='completed' and (k=='stock' or s['conclusion']=='success') for s in x['steps'])),'exact actual job and step scope')
        return by
    q=kernel_pins();b=pins()
    correct=run('correct',52881674591,SOURCE,SOURCE_BRANCH,{'focused (on)':163711662944,'focused (san)':163711662525})
    build=run('build',52905252976,BUILD,BUILD_BRANCH,{'focused (on)':163789436906})['focused (on)']
    stock=run('stock',52905252914,BUILD,BUILD_BRANCH,{'build (ubuntu-latest)':163789436934,'build (macos-latest)':163789436827,'sanitizer':163789436925,'container':163789436586,'release-artifacts':163789438254,'publish-release':163799278193})
    kj=run('kernel',q['run'],q['head_sha'],q['branch'],{'stable-maps-benign':q['job']})['stable-maps-benign']
    def step(j,n):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','actual required successful step');return hits[0]
    for j in correct.values():
        for n in ('Exact source-only child and prior owner HOLD','Build actual exact uniform PBP codec/view/resident stack, typed Owner OFF/ON','Exact finite accepted-write correctness U D H only','Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02'):step(j,n)
    for n in ('Exact source-only child and prior owner HOLD','Build exact old Release core and two stable descriptor helper targets','Static ELF/archive proof only, never invoke either helper','Enforce bounded actual evidence even on HOLD'):step(build,n)
    upload=step(build,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    for n in ('build (ubuntu-latest)','build (macos-latest)'):
        for name in ('Run cmake -S . -B build -DCMAKE_BUILD_TYPE=Release','Run cmake --build build --parallel','Run ctest --test-dir build --output-on-failure'):step(stock[n],name)
    step(stock['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
    step(stock['container'],'Verify the isolated single-node container and persistent volumes')
    g.need(p['stock-artifacts']['total_count']==0 and p['stock-artifacts']['artifacts']==[],'no publication artifacts')
    for n in ('Verify exact reviewed separate source branch','Authenticate exact harmless compiler-only artifact; no execution','Prepare exact pinned isolated Linux image','One harmless kernel-exit-stop gate; no product or privilege change'):step(kj,n)
    kup=step(kj,'Preserve independent harmless gate evidence including HOLD')
    for key,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,SOURCE_PARENT),('build-commit',BUILD,BUILD_TREE,BUILD_PARENT),('kernel-commit',q['head_sha'],q['tree'],q['parent'])]:
        z=p[key];g.need(z['sha']==head and z['tree']['sha']==tree and [v['sha'] for v in z['parents']]==[parent],'exact lineage')
    smf_build.verify_metadata(p['smf-build']['run'],p['smf-build']['jobs'],p['smf-build-artifacts'],p['smf-build-commit'])
    def artifact(arts,pin,run_id,head,branch,job,ident,size,digest,name):
        g.need(arts['total_count']==len(arts['artifacts'])==1,'sole actual artifact')
        z=arts['artifacts'][0];g.need(z['id']==ident and z['name']==name and z['size_in_bytes']==size and z['digest']=='sha256:'+digest and z['expired'] is False and z['created_at']==pin['created_utc'] and z['expires_at']==pin['expires_utc'] and z['workflow_run']['id']==run_id and z['workflow_run']['head_sha']==head and z['workflow_run']['head_branch']==branch and job['started_at']<=z['created_at']<=job['completed_at'],'exact raw artifact identity and upload chronology')
    artifact(p['build-artifacts'],b,b['run'],BUILD,BUILD_BRANCH,upload,b['artifact_id'],b['size'],b['zip_sha256'],b['name'])
    artifact(p['kernel-artifacts'],q,q['run'],q['head_sha'],q['branch'],kup,q['artifact'],q['zip_size'],q['zip_sha256'],q['name'])
    for k,rid,head in [('allocation-failure',52876115417,'e3f56fa004a1ce457e32d6a18e4f27f9ca7cae15'),('prior-runtime-failure',52889002351,'b2cb049c1303ce3c983a26e372c6db2c8bc1cf45'),('fd-failure',52892047004,'b3bfee124dd9cfe348d5beecc36a14b24a7431de')]:
        old=p[k];g.need(old['id']==rid and old['head_sha']==head and old['run_attempt']==1 and old['status']=='completed' and old['conclusion']=='failure','exact historical HOLD preserved')
    return True
def validate_pair(directory,stack):
    g.need(stack=='default16','only previously validated scoped default16')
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
        g.need(g.sha(raw_static)==q['static_manifest_sha256'] and m['compile_only'] is True and m['executable_invoked'] is False and m['archive_sha256']==q['archive_sha256'] and m['prior_correctness_run']==52881674591 and m['prior_stock_owner_hold'] is True and m['prior_finite_runtime_hold'] is True and m['stable_maps_harmless_run']==52897056247,'exact actual static proof, old HOLD preserved, no native')
    return True
def verify_kernel_qualification(path,benign_input):
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256']);g.need(len(raw)==q['zip_size'] and summary['actual_raw_independent'] is True and summary['artifact']==q['artifact'] and summary['zip_sha256']==q['zip_sha256'] and summary['product_native_executed'] is False,'actual independently audited SMF harmless scope')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected) and set(z.namelist())==set(expected) and z.testzip() is None,'exact prior qualified SMF raw archive')
        for i in z.infolist():
            m=expected[i.filename];g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact prior qualification member')
        pref='prework-benign-bounded/';n=pref+'prework-probe-run1/';pr=pref+'prework-probe-proof/'
        ob=z.read(pref+'prework-probe-observed.json');g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual prior external normal return')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'stable-maps-benign','run_attempt':'1','run_id':str(q['run'])}
        ap=z.read(pr+'approval.json');x=benign_launch.approval_schema(ap,g.sha(ap),q['launcher_sha256'])
        g.need(x['ci']==v['ci']==ci and v['returncode']==0 and v['kernel_exit_stop_observed'] is True and v['observer_sha256']==q['observer_sha256'] and v['launcher_sha256']==q['launcher_sha256'] and x['allocator']['mode']=='default','exact actual prior SMF scope authority')
        t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial');vr=z.read(n+'probe-verification.json');sr=z.read(n+'default-scope.json')
        g.need(benign_launch.validate_artifact_zip(pathlib.Path(benign_input),x) is True,'same exact current SMF static artifact matches prior actual approval')
        uid_raw=z.read(pref+'host-runner-identity.json');uid=g.unique_json(uid_raw)
        g.need(type(uid) is dict and set(uid)=={'uid','gid'} and all(type(u) is int and u>0 for u in uid.values()) and uid_raw==(json.dumps(uid,sort_keys=True)+'\n').encode() and uid==x['runner_identity'] and v['runner_identity_sha256']==g.sha(uid_raw)==x['runner_identity_sha256'] and d['stable_maps']['owner_uid']==uid['uid'],'exact historical actual same host/container nonroot identity')
        vv=historical.archived_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,x,v['elapsed_s'],uid['uid'])
        g.need(kernel.verify(d,stdout,stderr,status) is True and default_scope.verify_scope(sr,d),'complete actual prior SMF kernel and default stack witness')
        attempt=z.read(pr+'attempt-once.json');g.need(attempt==g.canon({'kind':'smf-benign-prework-attempt-once-v1','approval_sha256':g.sha(ap),'prework_guard_sha256':benign_launch.PREWORK_SHA,'launcher_sha256':q['launcher_sha256']})+b'\n','actual prior once receipt')
        vv.update({'default_scope_sha256':g.sha(sr),'approval_sha256':g.sha(ap),'prework_guard_sha256':benign_launch.PREWORK_SHA,'launcher_sha256':q['launcher_sha256'],'attempt_sha256':g.sha(attempt),'ci':ci})
        g.need(vr==g.canon(vv)+b'\n' and ob==g.canon(benign_observer.observation(vv,vr,q['launcher_sha256'],q['observer_sha256'],ci,v['elapsed_s']))+b'\n','actual prior rederived entire observer proof')
        g.need(summary['observed']==v and summary['observed_sha256']==g.sha(ob) and summary['default_scope_sha256']==g.sha(sr) and summary['stable_maps_evidence_sha256']==v['stable_maps_evidence_sha256'] and summary['runner_identity_sha256']==g.sha(uid_raw),'independently audited historical SMF identity')
        u=g.unique_json(z.read('prework-benign-provider/utc-chain.json'));records={};last=0
        for name,stage,inside in smf_chain.ORDER:
            clock=z.read((pref if inside else 'prework-benign-provider/')+name+'.json');r=g.unique_json(clock)
            g.need(r==smf_expiry.evaluate(stage,r['observed_utc_epoch_ns']) and clock==(json.dumps(r,sort_keys=True)+'\n').encode() and r['observed_utc_epoch_ns']>=last,'exact prior actual canonical SMF UTC record');last=r['observed_utc_epoch_ns'];records[name]=r
        provider_raw=z.read('prework-benign-provider/verification.json');g.need(provider_raw==(json.dumps(smf_build.verification(),sort_keys=True)+'\n').encode(),'exact prior SMF provider receipt')
        g.need(u=={'kind':'stable-maps-benign-utc-chain-v1','stable_maps_evidence_sha256':v['stable_maps_evidence_sha256'],'runner_identity_sha256':g.sha(uid_raw),'default_scope_sha256':g.sha(sr),'records':records,'actual_cutoff_pass':True,'provider_sha256':g.sha(provider_raw),'observed_sha256':g.sha(ob)},'exact prior eight UTC and guard binding')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch');smf_expiry.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('correct','build','stock','kernel','smf-build')}
    for k in ('source-commit','build-commit','kernel-commit','smf-build-commit','build-artifacts','stock-artifacts','kernel-artifacts','smf-build-artifacts'):p[k]=load(k)
    for k in ('allocation-failure','prior-runtime-failure','fd-failure'):p[k]=load(k+'-run')
    q=pins();sel={'kind':'finite-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['artifact_id'],'pins_sha256':PINS_SHA};p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip,w/'prework-benign-input') is True,'actual exact finite and prior SMF authority')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['zip_sha256']);g.need(len(raw)==q['size'],'exact actual compile bytes')
    d=w/'finite-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==33 and set(z.namelist())==set(q['members']) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB,'exact bounded actual archive')
        for kind in ('official','diagnostic'):
            path=d/(kind+'-binary');v=q['binaries'][kind];b=z.read(v['path'])
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact approved ELF raw bytes');g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'exact retained pair');g.write_new(w/'finite-group.json',g.canon(sel)+b'\n');(w/'finite-group.json').chmod(0o400)
    g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'finite-provider.json',raw);(w/'finite-provider.json').chmod(0o400);live.require_live('batch');smf_expiry.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
