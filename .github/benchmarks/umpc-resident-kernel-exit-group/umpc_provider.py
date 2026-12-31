"""Exact provider and raw static pair admission; no product execution."""
import argparse,io,json,pathlib,stat,zipfile
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import umpc_scope as scope
SOURCE='08eaadd48f479689865fb9445b365162e8dc7379'
SOURCE_TREE='45f3c91e6fbe816042f15b02ad5ee382d6f3ed47'
SOURCE_PARENT='e6cb9f31b13130a8c6385a446368467b8e997c30'
SOURCE_BRANCH='validation/wprd-resident-combo-focused-20261231'
BUILD='e0a6d7b299546f4d8ef0b822a0c00b39b2956387'
BUILD_TREE='8fc4215fa88aeba3f4a6125c2bec937ba675aa49'
BUILD_BRANCH='validation/wprd-control-matched-compile-20261231'
OLD_MATCH='a48630bcac1019d00db11f04ab3f23002146646d'
OLD_TREE='68f3a07d2b26e00098626899bfe511bebe2306ae'
PINS_SHA='425e19a4b2eabecd74afe0bd06c74c154bc945baf0cecf0657b4530a42c19904'
KERNEL_PINS_SHA='bf78a13bc1f8da343aa9e75895435aeb263aec9a9980848678f08709a59055a1'
KERNEL_SUMMARY_SHA='1877843eae9ddbd7d9476e1476fba2b43ad8f3da4dbf97d6594bd91f5affb457'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'umpc-build-pins.json',g.MIB,PINS_SHA))
def selection(workspace):
    w=pathlib.Path(workspace);raw=g.read_regular(w/'umpc-group.json',4096);r=g.unique_json(raw)
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='resident-group-v1' and r['stack'] in scope.STACKS and r['group'] in scope.GROUPS and r['sequence']==scope.GROUPS[r['group']] and r['artifact_id']==pins()['stacks'][r['stack']]['id'] and r['pins_sha256']==PINS_SHA and raw==g.canon(r)+b'\n','exact finite group and stack')
    return r
def kernel_pins():
    return g.unique_json(g.read_regular(CODE/'kernel-qualification-pins.json',g.MIB,KERNEL_PINS_SHA))
def verify_kernel_qualification(path):
    q=kernel_pins();summary=g.unique_json(g.read_regular(CODE/'kernel-proof-summary.json',g.MIB,KERNEL_SUMMARY_SHA))
    raw=g.read_regular(pathlib.Path(path),g.MIB,q['zip_sha256'])
    g.need(len(raw)==q['zip_size'] and q['ptrace_revision']==kernel_oracle.REVISION and q['kernel_exit_stop_observed'] is True and q['compact_proof_sha256']==KERNEL_SUMMARY_SHA and q['kind']=='independent-renewed-kernel-exit-benign-qualification-v1' and q['independent_raw_proof_sha256']==summary['independent_raw_proof_sha256'],'exact prior actual direct kernel-stop qualification pin')
    g.need(summary['artifact_id']==q['artifact'] and summary['zip_sha256']==q['zip_sha256'] and summary['zip_bytes']==q['zip_size'] and summary['kernel_exit_stop_observed'] is True and summary['normal_return_log_matches'] is True and summary['actual_benign_only'] is True and summary['product_native_executed'] is False and summary['performance_claim'] is False,'independent prior actual raw audit')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        expected=q['members'];g.need(len(z.infolist())==len(expected)==20 and set(z.namelist())==set(expected)==set(summary['members']),'exact bounded prior qualification archive')
        for i in z.infolist():
            m=expected[i.filename];sm=summary['members'][i.filename]
            g.need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==m['size']==sm['bytes'] and g.sha(z.read(i))==m['sha256']==sm['sha256'],'independent exact prior raw qualification member')
        pref='prework-benign-bounded/'
        ob=z.read(pref+'prework-probe-observed.json');g.need(ob==z.read(pref+'prework-observer-normal-return.json'),'actual prior independent normal return bytes')
        v=g.unique_json(ob);ci={'head_sha':q['head_sha'],'job':'kernel-exit-stop-benign','run_attempt':'1','run_id':str(q['run'])}
        g.need(v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==summary['ci']==ci and v['ptrace_revision']==kernel_oracle.REVISION and v['kernel_exit_stop_observed'] is True and v['ptrace_evidence_sha256']==summary['ptrace_evidence_sha256'],'actual direct prior harmless kernel stop')
        g.need(v['base_guard_sha256']=='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0' and v['prework_guard_sha256']=='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb' and v['launcher_sha256']=='7db91146c4a8fb8fbb35a6d7754d731e790d4f5d0224ea435fd49854f6d09a20' and v['observer_sha256']=='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f','exact prior kernel guard/launcher/observer')
        n=pref+'prework-probe-run1/';t=z.read(n+'terminal.json');d=g.unique_json(t);marker=z.read(n+'completion.json');stdout=z.read(n+'native.stdout');stderr=z.read(n+'native.stderr');status=z.read(n+'gate-status.partial')
        vr=z.read(n+'probe-verification.json');vrx=g.unique_json(vr)
        g.need(g.sha(t)==v['terminal_sha256'] and g.sha(marker)==v['completion_candidate_sha256'] and g.sha(vr)==v['verification_sha256']==v['stdout_sha256'] and v['stderr_sha256']==g.sha(b'') and v['approval_sha256']==g.sha(z.read(pref+'prework-probe-proof/approval.json')) and v['attempt_sha256']==g.sha(z.read(pref+'prework-probe-proof/attempt-once.json')),'exact prior raw proof pins')
        g.need(vrx['final_event']=='PREWORK_PROBE_PASS' and vrx['product_native_executed'] is False and vrx['product_ci_pass'] is False and vrx['performance_claim'] is False and vrx['kernel_exit_stop_observed'] is True,'prior harmless result, not product timing')
        g.need(stdout==h.PREWORK_READY+b'B1_PREWORK_BENIGN_PASS_V1\n' and stderr==status==b'' and d['fd_exit_race'] is None and d['exit_race'] is None and g.sha(g.canon([d[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')]))==v['ptrace_evidence_sha256'],'exact prior direct kernel proof, old race paths null')
        g.need(h.validate_completion({**d,'final_event':'PASS'},t,marker,stdout,stderr,status,v['elapsed_s'])==d and kernel_oracle.verify(d,stdout,stderr,status) is True,'independently verify actual prior harmless direct stop/receipt/CONT/reap')
        # Independently replay exact eight historical renewed authority UTC
        # records from the original raw ZIP (no rehydrated JS clock numbers).
        chronological=(('host-before-fetch','batch'),('host-before-zip','batch'),('host-after-provider','batch'),('host-before-container','batch'),('container-preapproval','arm'),('container-preprobe','arm'),('container-postprobe','finish'),('host-final','finish'))
        records={}
        for name,stage in chronological:
            path=('prework-benign-bounded/' if name.startswith('container-') else 'prework-benign-provider/')+name+'.json'
            b=z.read(path);rec=g.unique_json(b)
            g.need(rec==live.evaluate(stage,rec['observed_utc_epoch_ns']) and b==(json.dumps(rec,sort_keys=True)+'\n').encode(),'exact renewed historical UTC record')
            records[name]=rec
        times=[records[name]['observed_utc_epoch_ns'] for name,stage in chronological]
        g.need(times==sorted(times),'exact renewed historical chronology')
        chain=z.read('prework-benign-provider/utc-chain.json');provider=z.read('prework-benign-provider/verification.json')
        expected_chain={'actual_cutoff_pass':True,'kind':'renewed-benign-utc-chain-v1','observed_sha256':g.sha(ob),'provider_sha256':g.sha(provider),'records':records}
        g.need(g.sha(chain)==summary['utc_chain_sha256'] and g.sha(ob)==summary['observed_sha256'] and g.sha(provider)==summary['provider_sha256'] and g.unique_json(chain)==expected_chain and chain==(json.dumps(expected_chain,sort_keys=True)+'\n').encode(),'exact historical renewed proof bound to full actual UTC chain')
        prior=g.unique_json(provider)
        g.need(prior['artifact_id']==18296255932 and prior['run_id']==52883470375 and prior['job_id']==163717615753 and prior['head_sha']=='a30caf61ef15fb8a60347f24b99ade0a9108ea71' and prior['zip_sha256']=='5ae3e003d24c7019a8fc982a2fb4326c9133125eeceb9c5983732a4673519087' and prior['zip_size']==3871 and prior['product_native_executed'] is False and prior['native_executed'] is False,'actual renewed original compiler-only provider')
    return True
def verify_provider(p):
    g.need(type(p) is dict and set(p)=={'correct','prior-full','prior-static-stock','focused','build','kernel','source-commit','old-build-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts','correct-artifacts','prior-full-artifacts','prior-static-stock-artifacts','focused-artifacts','selection'},'exact provider inventory')
    def run(k,rid,head,branch,expected):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact actual successful provider run')
        g.need(j['total_count']==len(j['jobs'])==len(expected) and set(by)==set(expected),'exact job inventory')
        for n,x in by.items():g.need(x['id']==expected[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']==('skipped' if n in ('release-artifacts','publish-release') else 'success'),'exact actual job')
        return by
    # Actual donor stock first attempt completed all applicable jobs; both publishing jobs skipped.
    full=run('correct',52925617315,BUILD,BUILD_BRANCH,{'build (macos-latest)': 163855896754, 'build (ubuntu-latest)': 163855897181, 'container': 163855897252, 'publish-release': 163865601941, 'release-artifacts': 163855899297, 'sanitizer': 163855897027})
    prior_static=run('prior-static-stock',52916695200,OLD_MATCH,'validation/wprd-resident-matched-compile-20261231',{'container': 163826813444, 'sanitizer': 163826813775, 'build (macos-latest)': 163826813866, 'build (ubuntu-latest)': 163826813873, 'release-artifacts': 163826816250, 'publish-release': 163836278146})
    ordinary=run('prior-full',52909683672,SOURCE,SOURCE_BRANCH,{'container': 163803849085, 'build (macos-latest)': 163803849441, 'build (ubuntu-latest)': 163803849491, 'sanitizer': 163803849638, 'release-artifacts': 163803850870, 'publish-release': 163813599484})
    focused=run('focused',52909683899,SOURCE,SOURCE_BRANCH,{'focused (san)': 163803849630, 'focused (ondiag)': 163803849910, 'focused (offdiag)': 163803849958, 'focused (off)': 163803850021, 'focused (on)': 163803850174})
    build=run('build',52925617422,BUILD,BUILD_BRANCH,{'compiler-only':163855897191})
    kernel=kernel_pins();kj=run('kernel',kernel['run'],kernel['head_sha'],'validation/kernel-exit-stop-benign-renewal-20261231',{'kernel-exit-stop-benign':kernel['job']})['kernel-exit-stop-benign']
    def step(j,n,conclusion='success'):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']==conclusion,'actual required named step');return hits[0]
    for ci in (full,ordinary,prior_static):
        for n in ('build (ubuntu-latest)','build (macos-latest)'):
            step(ci[n],'Run cmake -S . -B build -DCMAKE_BUILD_TYPE=Release')
            step(ci[n],'Run cmake --build build --parallel')
            step(ci[n],'Run ctest --test-dir build --output-on-failure')
        step(ci['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
        step(ci['container'],'Verify the isolated single-node container and persistent volumes')
        g.need(ci['release-artifacts']['conclusion']==ci['publish-release']['conclusion']=='skipped' and ci['release-artifacts']['steps']==ci['publish-release']['steps']==[],'both stock release jobs skipped zero steps')
    for key in ('correct-artifacts','prior-full-artifacts','prior-static-stock-artifacts'):
        g.need(p[key]['total_count']==0 and p[key]['artifacts']==[],'no stock publication artifacts')
    expected={a['id']:a for a in pins()['focused_artifacts']};items=p['focused-artifacts']
    g.need(items['total_count']==len(items['artifacts'])==len(expected)==5 and {a['id'] for a in items['artifacts']}==set(expected),'exact independently audited focused artifact identities')
    for v in items['artifacts']:
        w=expected[v['id']];g.need(all(v[k]==x for k,x in w.items()),'exact prior focused artifact metadata')
        mode=v['name'].removeprefix('wprd-resident-combo-focused-');j=focused['focused ('+mode+')']
        for name in ('Exact genuine resident analyzed WPR source','Uniform flags and actual build witness','Fixed exact focused correctness, no timing benchmark'):step(j,name)
        upload=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
        g.need(upload['started_at']<=v['created_at']<=upload['completed_at'],'exact focused upload chronology')
    q=pins();arts=p['build-artifacts'];g.need(arts['total_count']==len(arts['artifacts'])==1,'exact single static pair artifact only')
    by={x['id']:x for x in arts['artifacts']};g.need(set(by)=={v['id'] for v in q['stacks'].values()},'exact build artifact IDs')
    for stack,v in q['stacks'].items():
        j=build['compiler-only'];step(j,'Exact current-main WPRD and identical donor source pins');step(j,'Same absolute path exact WPRD-only nohook static compiler triple');step(j,'Bound complete compiler evidence including failure');upload=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
        x=by[v['id']];g.need(x['name']==v['name'] and x['size_in_bytes']==v['size'] and x['digest']==v['digest'] and x['expired'] is False and x['created_at']==v['created_utc'] and x['expires_at']==v['expires_utc'] and x['workflow_run']['id']==52925617422 and x['workflow_run']['head_sha']==BUILD and x['workflow_run']['head_branch']==BUILD_BRANCH and upload['started_at']<=x['created_at']<=upload['completed_at'],'exact actual static artifact')
    for k,head,tree,parent in [('source-commit',SOURCE,SOURCE_TREE,SOURCE_PARENT),('old-build-commit',OLD_MATCH,OLD_TREE,SOURCE),('build-commit',BUILD,BUILD_TREE,OLD_MATCH)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[parent],'exact source lineage')
    step(kj,'Verify exact reviewed separate source branch');step(kj,'Authenticate exact harmless compiler-only artifact; no execution');step(kj,'Prepare exact pinned isolated Linux image');step(kj,'One harmless kernel-exit-stop gate; no product or privilege change');upload=step(kj,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless source')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'prior harmless artifact inventory')
    z=fa['artifacts'][0];g.need(z['id']==kernel['artifact'] and z['name']=='kernel-exit-stop-benign-renewal-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and z['size_in_bytes']==kernel['zip_size'] and z['digest']=='sha256:'+kernel['zip_sha256'] and z['expired'] is False and z['created_at']==kernel['created_utc'] and z['expires_at']==kernel['expires_utc'] and z['workflow_run']['id']==kernel['run'] and z['workflow_run']['head_sha']==kernel['head_sha'] and z['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-renewal-20261231' and upload['started_at']<=z['created_at']<=upload['completed_at'],'actual old harmless provider artifact')
    return True
def validate_pair(directory,stack):
    q=pins()['stacks'][stack];d=pathlib.Path(directory);g.need({x.name for x in d.iterdir()}=={'artifact.zip','off-binary','on-binary'},'exact flat retained pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'] and (d/'artifact.zip').stat().st_mode&0o777==0o400,'exact provider ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];g.need(len(z.infolist())==len(e)==131 and set(z.namelist())==set(e) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB and z.testzip() is None,'exact safe whole raw pair')
        for i in z.infolist():
            m=e[i.filename];g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact static pair raw member')
        for mode in ('off','on'):
            p=q['binaries'][mode];path=d/(mode.lower()+'-binary');b=g.read_regular(path,4*g.MIB,p['sha256'])
            g.need(len(b)==p['size'] and b==z.read(mode.lower()+'/'+scope.TARGET) and path.stat().st_mode&0o777==0o500,'exact retained ELF bytes')
        pair=g.unique_json(z.read('pair-proof.json'))
        g.need(g.sha(z.read('pair-proof.json'))==q['pair_manifest_sha256'] and pair['source']['head']==BUILD and pair['source']['parent']==OLD_MATCH and pair['source']['tree']==BUILD_TREE and pair['control_only'] is True and pair['prior_target_groups_not_retested']==[1,2] and pair['changed_core']==['src/query/execution.cpp'] and pair['identical_helper_object'] is True and pair['native_execution'] is False and pair['persisted_reload_timing'] is False and pair['old_off_archive_and_helper_identity'] is True and pair['old_off_binary_equivalence_claim'] is True and pair['wprd_only_feature_delta'] is True and pair['eeie_product_present'] is False,'exact independently reviewed WPRD static triple')
        g.need(all(all(symbol in z.read(m+'/helper.nm.raw.txt') for symbol in (b' U read',b' U write',b' U _Exit')) for m in ('off','on')) and z.read('off/wprd_helper.o')==z.read('on/wprd_helper.o'),'actual exact grant/live-store helper identical')
        g.need(all(z.read('old/'+n)==z.read('off/'+n) for n in ('libtriplebit_core.a','wprd_helper.o','wprd_timing')),'actual old/OFF exact static byte identity')
        for mode in ('old','off','on'):
            inv=g.unique_json(z.read(mode+'/object-inventory.json'))
            g.need(len(inv)==22 and len({x['path'] for x in inv})==22 and any(x['path']=='wprd_helper.o' for x in inv) and all(x['regular'] is True and x['symlink'] is False for x in inv),'actual complete core and helper object inventory')
        g.need(z.read('wprd_control_receipts.py')==g.read_regular(CODE/'umpc_resident_receipts.py',g.MIB,q['members']['wprd_control_receipts.py']['sha256']) and z.read('wprd_control_model.py')==g.read_regular(CODE/'wprd_control_model.py',g.MIB,pins()['fixture_model_sha256']) and z.read('wprd_resident_model.py')==g.read_regular(CODE/'wprd_resident_model.py',g.MIB,pins()['original_fixture_model_sha256']) and z.read('wprd_control_plan.json')==g.read_regular(CODE/'wprd_control_plan.json',g.MIB,pins()['fixed_plan_sha256']),'exact compiled workload receiver, independent fixture model and fixed plan')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('correct','prior-full','prior-static-stock','focused','build','kernel')}
    for k in ('source-commit','old-build-commit','build-commit','build-artifacts','kernel-commit','kernel-artifacts','correct-artifacts','prior-full-artifacts','prior-static-stock-artifacts','focused-artifacts'):p[k]=load(k)
    q=pins()['stacks'][a.stack]
    sel={'kind':'resident-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['id'],'pins_sha256':PINS_SHA}
    p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual source and genuine prior harmless proof')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'],'exact selected pair ZIP')
    d=w/'umpc-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==131 and set(z.namelist())==set(q['members']) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB,'exact bounded pair archive')
        for mode in ('off','on'):
            path=d/(mode.lower()+'-binary');v=q['binaries'][mode];b=z.read(mode.lower()+'/'+scope.TARGET)
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact selected ELF')
            g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'reviewed complete pair')
    g.write_new(w/'umpc-group.json',g.canon(sel)+b'\n');g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'umpc-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
