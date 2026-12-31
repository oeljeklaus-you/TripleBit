"""Exact provider and raw static pair admission; no product execution."""
import argparse,io,json,pathlib,stat,zipfile
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import umpc_scope as scope
SOURCE='a93144129917738d0dcc8ea0f38da1d1418734ae'
SOURCE_TREE='4dc5187f2115a488dff1c29fda617644b01738fe'
SOURCE_PARENT='d9f07e96d0e9422614f5dd3d222c769992e588a3'
SOURCE_BRANCH='validation/volatile-query-ast-direct-emplace-focused-20261231'
BUILD='70a0f8cba0a7cdafc679f5cf98aed9376cdc748e'
BUILD_TREE='e5a8207d683581083131ad0c8ac0b791183832ba'
BUILD_BRANCH='validation/ast-direct-emplace-matched-compile-only-20261231'
PINS_SHA='b5d8123d102968c88b3e0f9d43447ce81733a29000f243dae92acf4d3af3e2d3'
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
RUN_KEYS=('correct','prior-full','negative-full','focused','negative','direct-focused','direct-full','build-stock','build','kernel')
COMMIT_KEYS=('source-commit','negative-commit','direct-commit','build-commit','kernel-commit')
def verify_provider(p):
    required=set(RUN_KEYS)|set(COMMIT_KEYS)|{k+'-artifacts' for k in RUN_KEYS}|{'selection'}
    g.need(type(p) is dict and set(p)==required,'exact complete AST provider inventory')
    q=pins();known=q['runs']
    def check_run(k,expect):
        row=p[k];r=row['run'];j=row['jobs'];by={x['name']:x for x in j['jobs']}
        g.need(r['id']==expect['id'] and r['run_attempt']==expect['attempt']==1 and r['event']==expect['event']=='push' and r['head_sha']==expect['head'] and r['head_branch']==expect['branch'] and r['status']==expect['status']=='completed' and r['conclusion']==expect['conclusion']=='success','actual exact run head/branch/attempt')
        g.need(j['total_count']==len(j['jobs'])==len(expect['jobs']) and set(by)==set(expect['jobs']),'actual exact job inventory')
        for n,x in by.items():
            e=expect['jobs'][n]
            g.need(x['id']==e['id'] and x['run_id']==r['id'] and x['run_attempt']==1 and x['head_sha']==r['head_sha'] and x['status']==e['status']=='completed' and x['conclusion']==e['conclusion'] and len(x.get('steps',[]))==e['step_count'],'exact actual job and step inventory')
        return by
    def step(j,n):
        hits=[x for x in j['steps'] if x['name']==n];g.need(len(hits)==1 and hits[0]['status']=='completed' and hits[0]['conclusion']=='success','required named actual step');return hits[0]
    def artifacts(k,expected):
        a=p[k+'-artifacts'];g.need(a['total_count']==len(a['artifacts'])==len(expected) and {v['id'] for v in a['artifacts']}=={v['id'] for v in expected},'exact artifact inventory '+k)
        by={x['id']:x for x in a['artifacts']}
        for e in expected:
            x=by[e['id']]
            g.need(all(x[n]==v for n,v in e.items()) and x['expired'] is False,'exact live artifact provenance '+k)
        return by
    for k in ('correct','prior-full','negative-full','direct-full','build-stock'):
        by=check_run(k,known[k])
        for n in ('build (ubuntu-latest)','build (macos-latest)'):
            for s in ('Run cmake -S . -B build -DCMAKE_BUILD_TYPE=Release','Run cmake --build build --parallel','Run ctest --test-dir build --output-on-failure'):step(by[n],s)
        step(by['sanitizer'],'Run make test CXX=clang++ CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer"')
        step(by['container'],'Verify the isolated single-node container and persistent volumes')
        g.need(all(by[n]['conclusion']=='skipped' and not by[n].get('steps',[]) for n in ('release-artifacts','publish-release')),'no publisher steps')
        artifacts(k,[])
    for k,count in (('focused',3),('negative',2),('direct-focused',2)):
        by=check_run(k,known[k]);arts=artifacts(k,known[k]['artifacts']);e=q['earlier_focused_actual'][k]
        g.need(e['actual_raw_independent'] is True and g.shape(e['raw_proof_sha256']) and e['artifacts']==len(arts)==count and e['actual_named_tests']==(12 if k=='focused' else 10),'exact independently audited earlier actual correctness')
        for x in arts.values():
            mode=x['name'].rsplit('-',1)[-1];j=by['focused ('+mode+')']
            for n in ('Exact current-main private volatile AST source','Uniform flags and actual build witness','Fixed exact focused correctness, no timing benchmark'):step(j,n)
            up=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02');g.need(up['started_at']<=x['created_at']<=up['completed_at'],'actual focused upload chronology')
    by=check_run('build',known['build']);a=artifacts('build',known['build']['artifacts'])
    j=by['compiler-only']
    for n in ('Exact unchanged product and fixed source-only helper scope','Exact old and direct ON helper static compare, same core and no execution','Bound static text and file evidence including failure'):step(j,n)
    up=step(j,'Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02')
    v=q['stacks']['default'];x=a[v['id']]
    g.need(x['name']==v['name'] and x['size_in_bytes']==v['size'] and x['digest']==v['digest'] and x['created_at']==v['created_utc'] and x['expires_at']==v['expires_utc'] and x['workflow_run']['id']==q['build_run'] and x['workflow_run']['head_sha']==BUILD and up['started_at']<=x['created_at']<=up['completed_at'],'exact actual old/direct static artifact')
    for k,e in q['source_commits'].items():
        x=p[k];g.need(x['sha']==e['sha'] and x['tree']['sha']==e['tree'] and [v['sha'] for v in x['parents']]==[e['parent']],'exact historical source lineage')
    # Prior renewed actual kernel-stop authority, unchanged existing proof/cutoff.
    kernel=kernel_pins();kj=p['kernel'];r=kj['run'];j=kj['jobs']
    g.need(r['id']==kernel['run'] and r['run_attempt']==1 and r['event']=='push' and r['head_sha']==kernel['head_sha'] and r['head_branch']=='validation/kernel-exit-stop-benign-renewal-20261231' and r['status']=='completed' and r['conclusion']=='success' and j['total_count']==len(j['jobs'])==1,'exact actual renewed harmless authority run')
    x=j['jobs'][0];g.need(x['name']=='kernel-exit-stop-benign' and x['id']==kernel['job'] and x['run_id']==kernel['run'] and x['run_attempt']==1 and x['head_sha']==kernel['head_sha'] and x['status']=='completed' and x['conclusion']=='success','exact prior actual harmless job')
    for n in ('Verify exact reviewed separate source branch','Authenticate exact harmless compiler-only artifact; no execution','Prepare exact pinned isolated Linux image','One harmless kernel-exit-stop gate; no product or privilege change'):step(x,n)
    up=step(x,'Preserve independent harmless gate evidence including HOLD')
    fc=p['kernel-commit'];g.need(fc['sha']==kernel['head_sha'] and fc['tree']['sha']==kernel['tree'] and [v['sha'] for v in fc['parents']]==[kernel['parent']],'exact prior harmless source')
    fa=p['kernel-artifacts'];g.need(fa['total_count']==len(fa['artifacts'])==1,'prior harmless artifact inventory')
    z=fa['artifacts'][0];g.need(z['id']==kernel['artifact'] and z['name']=='kernel-exit-stop-benign-renewal-qualification-'+kernel['head_sha']+'-'+str(kernel['run']) and z['size_in_bytes']==kernel['zip_size'] and z['digest']=='sha256:'+kernel['zip_sha256'] and z['expired'] is False and z['created_at']==kernel['created_utc'] and z['expires_at']==kernel['expires_utc'] and z['workflow_run']['id']==kernel['run'] and z['workflow_run']['head_sha']==kernel['head_sha'] and z['workflow_run']['head_branch']=='validation/kernel-exit-stop-benign-renewal-20261231' and up['started_at']<=z['created_at']<=up['completed_at'],'exact prior actual harmless artifact')
    return True
def validate_pair(directory,stack):
    q=pins()['stacks'][stack];d=pathlib.Path(directory)
    g.need({x.name for x in d.iterdir()}=={'artifact.zip','old-binary','direct-binary'},'two exact static ELFs and full archive')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'] and (d/'artifact.zip').stat().st_mode&0o777==0o400,'exact provider ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];g.need(len(z.infolist())==len(e)==105 and set(z.namelist())==set(e) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB and z.testzip() is None,'exact safe complete static pair')
        for i in z.infolist():
            m=e[i.filename];g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and i.external_attr>>16==m['mode'] and i.file_size==m['size'] and g.sha(z.read(i))==m['sha256'],'exact static raw member')
        pair=g.unique_json(z.read('pair-proof.json'));source=g.unique_json(z.read('source.json'))
        g.need(g.sha(z.read('pair-proof.json'))==q['pair_manifest_sha256'] and pair=={'binary_identical': False, 'binary_sha256': {'candidate': '197f1851d575f643c0f81fcea368102bf5d3bfd0ce5186a6ea62156b86f4bf61', 'old': '9dc8108218d5bc6f84a54b73f7cc45d0ff7347f76c8ad91d06c6347e1748eff3'}, 'cli_transport_claim': False, 'core_objects_identical': 21, 'disassembly_identical': False, 'each_helper_has_runtime_modes': ['OFF', 'ON'], 'kind': 'ast-direct-emplacement-exact-helper-static-comparison-v1', 'native_executed': False, 'object_identical': False, 'old_and_candidate_on_feature_equal': True, 'old_core_archive_identical': True, 'performance_claim': False, 'same_path_helpers': True} and source['head']==BUILD and source['parent']==SOURCE and source['tree']==BUILD_TREE and source['parent_tree']==SOURCE_TREE and source['native_executed'] is False and source['old']==SOURCE_PARENT,'exact independently audited same-path two-binary source and pair')
        for role,sub in (('old','old'),('direct','candidate')):
            v=q['binaries'][role];path=d/(role+'-binary');b=g.read_regular(path,4*g.MIB,v['sha256'])
            g.need(len(b)==v['size'] and b==z.read(sub+'/'+scope.TARGET) and path.stat().st_mode&0o777==0o500,'exact role-specific retained ELF')
            hp=g.unique_json(z.read(sub+'/helper-proof.json'))
            g.need(hp['binary_sha256']==v['sha256'] and hp['native_executed'] is False and hp['same_binary_runtime_modes']==['OFF','ON'] and hp['helper_object_sha256']==g.sha(z.read(sub+'/ast_helper.o')) and hp['core_archive_sha256']==g.sha(z.read(sub+'/libtriplebit_core.a')),'exact independently proven helper and archive')
        g.need(z.read('old/libtriplebit_core.a')==z.read('candidate/libtriplebit_core.a') and z.read('old/ast_helper.o')!=z.read('candidate/ast_helper.o') and z.read('old/ast_api_timing')!=z.read('candidate/ast_api_timing'),'actual identical archive and distinct helper machine code')
        g.need(z.read('receipts.py')==g.read_regular(CODE/'umpc_resident_receipts.py',g.MIB,e['receipts.py']['sha256']) and z.read('plan.json')==g.read_regular(CODE/'ast-fixed-plan.json',g.MIB,pins()['fixed_plan_sha256']) and g.unique_json(z.read('pure-receiver.json'))=={'groups':8,'mutants_rejected':37,'native':False,'synthetic_only':True},'exact unchanged compiled receiver and fixed source plan')
    return True
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in RUN_KEYS}
    for k in COMMIT_KEYS+tuple(k+'-artifacts' for k in RUN_KEYS):p[k]=load(k)
    q=pins()['stacks'][a.stack]
    sel={'kind':'resident-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['id'],'pins_sha256':PINS_SHA};p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual source/static/ordinary and prior genuine renewed harmless proof')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(len(raw)==q['size'],'exact static ZIP')
    d=w/'umpc-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==105 and set(z.namelist())==set(q['members']) and sum(x.file_size for x in z.infolist())==q['total']<=28*g.MIB,'exact bounded compiled archive')
        for role,sub in (('old','old'),('direct','candidate')):
            pth=d/(role+'-binary');v=q['binaries'][role];b=z.read(sub+'/'+scope.TARGET)
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact role-only static ELF')
            g.write_new(pth,b);pth.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'exact two approved static binaries for ON only')
    g.write_new(w/'umpc-group.json',g.canon(sel)+b'\n');g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'umpc-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
