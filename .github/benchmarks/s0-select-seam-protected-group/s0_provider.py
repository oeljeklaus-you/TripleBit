"""Exact S0 static pair/provider admission; never execute the helper here."""
import argparse,io,json,pathlib,stat,zipfile
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import s0_scope as scope
SOURCE='08c5abf6be4842a243d436bef24e046c7249137f'
SOURCE_TREE='8a8cc2e8bb93ac6653093009fc3bfb29e333c0ba'
SOURCE_PARENT='c488ccf8c06819e51d739878225f368909c0ad56'
SOURCE_BRANCH='validation/rcc-macro-free-select-seam-s0-focused-v2-20261231'
BUILD='2a41edad7451a044b3df3e24c37009da119d4f73'
BUILD_TREE='bdbcdbf834e9bd2ad4e7e6697e9c148a26afb0a9'
BUILD_BRANCH='validation/rcc-macro-free-select-seam-s0-timing-compile-20261231'
BASELINE='0e97c1052192cd3bcd30c3971e302458edd54c7d'
BASELINE_TREE='44e8758edae1147393322da2e11053fcd89bf910'
BASELINE_BRANCH='validation/rcc-macro-free-select-seam-s0-static-v2-20261231'
PINS_SHA='e3e10f064259f56221f43c858b5ce0c978a95a125b7f4e32b91728039a23ee2b'
KERNEL_PINS_SHA='bf78a13bc1f8da343aa9e75895435aeb263aec9a9980848678f08709a59055a1'
KERNEL_SUMMARY_SHA='1877843eae9ddbd7d9476e1476fba2b43ad8f3da4dbf97d6594bd91f5affb457'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
def pins():return g.unique_json(g.read_regular(CODE/'s0-build-pins.json',g.MIB,PINS_SHA))
def validate_selection(r):
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='s0-baseline-group-v1' and type(r['stack']) is str and r['stack'] in scope.STACKS and type(r['group']) is str and r['group'] in scope.GROUPS and type(r['sequence']) is list and r['sequence']==scope.GROUPS[r['group']] and type(r['artifact_id']) is int and r['artifact_id']==pins()['stacks'][r['stack']]['id'] and r['pins_sha256']==PINS_SHA,'exact finite S0 old/seam group and stack')
    return True
def selection(workspace):
    w=pathlib.Path(workspace);raw=g.read_regular(w/'s0-group.json',4096);r=g.unique_json(raw)
    g.need(validate_selection(r) is True and raw==g.canon(r)+b'\n','exact canonical selection')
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
    g.need(type(p) is dict and set(p)=={'correct','prior-full','focused','build','baseline-static','baseline-stock','kernel','source-commit','build-commit','baseline-commit','build-artifacts','baseline-static-artifacts','baseline-stock-artifacts','kernel-commit','kernel-artifacts','correct-artifacts','prior-full-artifacts','focused-artifacts','selection'},'exact S0 provider inventory')
    g.need(validate_selection(p['selection']) is True,'exact selected group')
    def run(k,rid,head,branch,expected):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==rid and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==head and r['head_branch']==branch and r['status']=='completed' and r['conclusion']=='success','exact actual successful provider run')
        g.need(j['total_count']==len(j['jobs'])==len(expected) and set(by)==set(expected),'exact job inventory')
        for n,x in by.items():g.need(x['id']==expected[n] and x['run_id']==rid and x['run_attempt']==1 and x['head_sha']==head and x['status']=='completed' and x['conclusion']==('skipped' if n in ('release-artifacts','publish-release') else 'success'),'exact actual job')
        return by
    full=run('correct',52949996477,BUILD,BUILD_BRANCH,{'container':163937013321,'sanitizer':163937013339,'build (macos-latest)':163937012802,'build (ubuntu-latest)':163937013171,'release-artifacts':163937015461,'publish-release':163947428607})
    ordinary=run('prior-full',52938400353,SOURCE,SOURCE_BRANCH,{'container':163898195569,'sanitizer':163898195437,'build (macos-latest)':163898195489,'build (ubuntu-latest)':163898195064,'release-artifacts':163898197777,'publish-release':163907932281})
    focused=run('focused',52938400576,SOURCE,SOURCE_BRANCH,{'focused (macos-latest)':163898196320,'focused (ubuntu-latest)':163898196640,'make-stock (ubuntu-latest)':163898196666,'make-stock (macos-latest)':163898196719})
    build=run('build',52949996575,BUILD,BUILD_BRANCH,{'compiler-only':163937013318})
    basebuild=run('baseline-static',52945712988,BASELINE,BASELINE_BRANCH,{'compiler-only':163922663158})
    basestock=run('baseline-stock',52945712859,BASELINE,BASELINE_BRANCH,{'container':163922663715,'sanitizer':163922663279,'build (macos-latest)':163922663535,'build (ubuntu-latest)':163922663646,'release-artifacts':163922665423,'publish-release':163934447223})
    kernel=kernel_pins();kj=run('kernel',kernel['run'],kernel['head_sha'],'validation/kernel-exit-stop-benign-renewal-20261231',{'kernel-exit-stop-benign':kernel['job']})['kernel-exit-stop-benign']
    def step(j,n,conclusion='success'):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']==conclusion,'actual required named step');return hits[0]
    for ci in (full,ordinary,basestock):
        for n in ('build (ubuntu-latest)','build (macos-latest)'):
            step(ci[n],'Run cmake -S . -B build -DCMAKE_BUILD_TYPE=Release')
            step(ci[n],'Run cmake --build build --parallel')
            step(ci[n],'Run ctest --test-dir build --output-on-failure')
        step(ci['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
        step(ci['container'],'Verify the isolated single-node container and persistent volumes')
        g.need(ci['release-artifacts']['conclusion']==ci['publish-release']['conclusion']=='skipped' and ci['release-artifacts']['steps']==ci['publish-release']['steps']==[],'both stock release jobs skipped zero steps')
    for key in ('correct-artifacts','prior-full-artifacts','baseline-stock-artifacts','focused-artifacts'):
        g.need(p[key]['total_count']==0 and p[key]['artifacts']==[],'no stock/focused publication artifacts')
    for n,x in focused.items():
        step(x,'Exact reviewed source scope and inherited workflows')
        step(x,'Independent CMake old and seam correctness only' if n.startswith('focused (') else 'Verify actual ordinary Make build and test')
    def artifact(key,v,run_id,head,branch,j,compile_step):
        step(j,'Exact clean S0 versus c488 and inherited workflow scope')
        step(j,compile_step)
        step(j,'Bound complete compiler evidence including failure')
        upload=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
        arts=p[key];g.need(arts['total_count']==len(arts['artifacts'])==1,'exact single static artifact only')
        x=arts['artifacts'][0]
        g.need(x['id']==v['id'] and x['name']==v['name'] and x['size_in_bytes']==v['size'] and x['digest']==v['digest'] and x['expired'] is False and x['created_at']==v['created_utc'] and x['expires_at']==v['expires_utc'] and x['workflow_run']['id']==run_id and x['workflow_run']['head_sha']==head and x['workflow_run']['head_branch']==branch and x['workflow_run']['repository_id']==x['workflow_run']['head_repository_id']==1478038091 and upload['started_at']<=x['created_at']<=upload['completed_at'],'exact actual static artifact')
    q=pins()
    artifact('build-artifacts',q['stacks']['default'],52949996575,BUILD,BUILD_BRANCH,build['compiler-only'],'Independent old and seam static core and helper compiler builds, no native execution')
    artifact('baseline-static-artifacts',q['baseline_artifact'],52945712988,BASELINE,BASELINE_BRANCH,basebuild['compiler-only'],'Independent old and seam static compiler builds, no product execution')
    # S0 focused/static/timing candidates are independent sole c488 children.
    for k,head,tree in [('source-commit',SOURCE,SOURCE_TREE),('build-commit',BUILD,BUILD_TREE),('baseline-commit',BASELINE,BASELINE_TREE)]:
        x=p[k];g.need(x['sha']==head and x['tree']['sha']==tree and [v['sha'] for v in x['parents']]==[SOURCE_PARENT],'exact independent source lineage')
    step(kj,'Verify exact reviewed separate source branch');step(kj,'Authenticate exact harmless compiler-only artifact; no execution');step(kj,'Prepare exact pinned isolated Linux image');step(kj,'One harmless kernel-exit-stop gate; no product or privilege change');upload=step(kj,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless source')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'prior harmless artifact inventory')
    z=fa['artifacts'][0];g.need(z['id']==kernel['artifact'] and z['name']=='kernel-exit-stop-benign-renewal-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and z['size_in_bytes']==kernel['zip_size'] and z['digest']=='sha256:'+kernel['zip_sha256'] and z['expired'] is False and z['created_at']==kernel['created_utc'] and z['expires_at']==kernel['expires_utc'] and z['workflow_run']['id']==kernel['run'] and z['workflow_run']['head_sha']==kernel['head_sha'] and z['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-renewal-20261231' and upload['started_at']<=z['created_at']<=upload['completed_at'],'actual old harmless provider artifact')
    return True
def validate_pair_zip(raw,q):
    g.need(type(raw) is bytes and len(raw)==q['size'] and len(raw)<=32*g.MIB and g.sha(raw)==q['digest'].removeprefix('sha256:'),'exact reviewed pair ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];g.need(len(z.infolist())==len(e)==99 and len({x.filename for x in z.infolist()})==99 and set(z.namelist())==set(e) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB and z.testzip() is None,'exact safe whole raw S0 pair')
        for i in z.infolist():
            m=e[i.filename];g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and not i.filename.startswith('/') and all(x not in ('','.','..') for x in i.filename.split('/')) and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact static pair raw member')
        src=g.unique_json(z.read('source.json'));pair=g.unique_json(z.read('pair-proof.json'))
        g.need(g.sha(z.read('source.json'))==q['source_manifest_sha256'] and src['head']==BUILD and src['parent']==SOURCE_PARENT and src['validation_tree']==BUILD_TREE and src['product_tree']==q['product_tree'] and src['native'] is src['performance'] is src['RCC'] is False and src['analyzed_donor_class9']=='HOLD_NOT_CLEAN_API','exact static source')
        g.need(g.sha(z.read('pair-proof.json'))==q['pair_manifest_sha256'] and pair['changed_old_members']==['execution.cpp.o'] and pair['added_member']=='select_dispatch.cpp.o' and pair['nonexecution_legacy_core_equal']==20 and pair['helper_equal'] is True and pair['old_archive_members']==21 and pair['new_archive_members']==22 and pair['native'] is pair['performance'] is pair['old_execution_object_equivalence_claim'] is False,'exact independent raw matched S0 compiler scope')
        g.need(z.read('exact.txt')==b'S0_TIMING_HELPER_SCOPE_COMPLETE NO_NATIVE NO_TIMING OLD_EXECUTION_NOT_IDENTICAL\n','exact static completion')
        g.need(all(all(symbol in z.read(m+'/helper.nm.raw.txt') for symbol in (b' U read',b' U write',b' U _Exit')) for m in ('old','seam')) and z.read('old/select_seam_timing.o')==z.read('seam/select_seam_timing.o') and g.sha(z.read('old/select_seam_timing.o'))==q['helper_object_sha256'],'actual grant/live-store helper identical')
        for mode,count in (('old',21),('seam',22)):
            proof=g.unique_json(z.read(mode+'/proof.json'));pin=q['binaries'][mode];b=z.read(mode+'/'+scope.TARGET)
            g.need(proof['actual_core']==count and proof['actual_helper']==1 and len(proof['members'])==count and proof['native'] is False and proof['binary_sha256']==pin['sha256'] and g.sha(b)==pin['sha256'] and len(b)==pin['size']<=4*g.MIB,'exact role proof and ELF')
        g.need(z.read('old/'+scope.TARGET)!=z.read('seam/'+scope.TARGET) and z.read('receipt.py')==g.read_regular(CODE/'s0_timing_receipts.py',g.MIB,q['members']['receipt.py']['sha256']),'exact distinct roles and compiled workload receiver')
    return True
def validate_pair(directory,stack):
    q=pins()['stacks'][stack];d=pathlib.Path(directory);g.need({x.name for x in d.iterdir()}=={'artifact.zip','old-binary','seam-binary'},'exact flat retained pair inventory')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['digest'].removeprefix('sha256:'));g.need((d/'artifact.zip').stat().st_mode&0o777==0o400 and validate_pair_zip(raw,q) is True,'exact retained reviewed ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for mode in ('old','seam'):
            pin=q['binaries'][mode];path=d/(mode+'-binary');b=g.read_regular(path,4*g.MIB,pin['sha256'])
            g.need(len(b)==pin['size'] and b==z.read(mode+'/'+scope.TARGET) and path.stat().st_mode&0o777==0o500,'exact retained role ELF bytes')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in ('correct','prior-full','focused','build','baseline-static','baseline-stock','kernel')}
    for k in ('source-commit','build-commit','baseline-commit','build-artifacts','baseline-static-artifacts','baseline-stock-artifacts','kernel-commit','kernel-artifacts','correct-artifacts','prior-full-artifacts','focused-artifacts'):p[k]=load(k)
    q=pins()['stacks'][a.stack]
    sel={'kind':'s0-baseline-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['id'],'pins_sha256':PINS_SHA}
    p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual source and genuine prior harmless proof')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(validate_pair_zip(raw,q) is True,'exact selected pair ZIP')
    d=w/'s0-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for mode in ('old','seam'):
            path=d/(mode+'-binary');v=q['binaries'][mode];b=z.read(mode+'/'+scope.TARGET)
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact selected ELF')
            g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'reviewed complete pair')
    g.write_new(w/'s0-group.json',g.canon(sel)+b'\n');g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'s0-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
