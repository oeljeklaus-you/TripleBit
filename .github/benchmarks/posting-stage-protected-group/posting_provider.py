"""Posting exact actual pair provider. External root reviews exact source and authorizes its first ref separately."""
import argparse,io,json,os,pathlib,stat,zipfile
import recovery_guard as g
import live_expiry as live
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
import posting_scope as scope
SOURCE='6d331738ceb86304323e2bbdea02f3054a862356'
SOURCE_TREE='0dbb3d7fa8c972d3c61169436f8210c59a008f6b'
SOURCE_PARENT='c488ccf8c06819e51d739878225f368909c0ad56'
BUILD='ba33821e771d13533f69e25aa315f3e6e57cf9ea'
BUILD_TREE='9c0a7fb804608088f2f57f07da7683fd7f9e3f64'
BUILD_BRANCH='validation/stage-posting-run-memo-performance-prework-compile-only-20261231'
PINS_SHA='4c3c7ead46c76ca6a4c293eb8e18a29c7ae3e296648e887db2fe64c54bb1475d'
KERNEL_PINS_SHA='bf78a13bc1f8da343aa9e75895435aeb263aec9a9980848678f08709a59055a1'
KERNEL_SUMMARY_SHA='1877843eae9ddbd7d9476e1476fba2b43ad8f3da4dbf97d6594bd91f5affb457'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
ACTUAL_STATIC_PROOFS=('0db01ea3d3f85cc354900a736bb5bf6441d4754a0869e0535f88718d9d7dee9b','f4d6adfae671aa1fd0c1c00f5f789fdf25d28d39af74672357f5e29689bce9ba')
ACTUAL_NEW_STOCK_PROOF='4cb5fa181fbff1910f9330198fb8c3300805e75ebbd0e9b1a12b418fffcf6328'
EXTERNAL_ROOT_REVIEW={'mechanism': 'external-root-reviewed-exact-first-ref-only', 'branch': 'validation/stage-posting-run-memo-protected-overhead-20261231', 'event': 'push', 'created': True, 'run_attempt': 1, 'external_review_required_before_ref_creation': True}
def require_frozen_authority():
    # This only binds the exact proof and CI branch-gate contract. The actual
    # independent source review and root first-ref authorization are external.
    q=_pins()
    g.need(q['current_stock_independent_raw_proof_sha256']==ACTUAL_NEW_STOCK_PROOF and q['prior_static_new_proofs']==dict(zip(('rcc','ordinary'),ACTUAL_STATIC_PROOFS)) and q['root_first_ref_external_review']==EXTERNAL_ROOT_REVIEW,'actual independently audited stock/compiler proof and external first-ref prerequisite')
    stock=q['provider_groups']['correct']
    g.need(stock is not None and q['run_ids']['correct']==52997242086 and stock['run']['head_sha']==BUILD and stock['run']['head_branch']==BUILD_BRANCH and stock['run']['conclusion']=='success' and stock['artifacts']==[],'actual complete exact newly matched stock pin')
    g.need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_JOB')=='posting-stage-protected-group','HOLD outside exact first-attempt dedicated CI job')
def _pins():return g.unique_json(g.read_regular(CODE/'posting-build-pins.json',g.MIB,PINS_SHA))
def pins():
    require_frozen_authority()
    return _pins()
def validate_selection(r):
    g.need(type(r) is dict and set(r)=={'kind','stack','group','sequence','artifact_id','pins_sha256'} and r['kind']=='posting-stage-group-v1' and r['stack']=='default' and r['group']=='0' and r['sequence']==scope.GROUPS['0'] and type(r['artifact_id']) is int and r['artifact_id']==pins()['stacks']['default']['id'] and r['pins_sha256']==PINS_SHA,'exact finite Posting OFF/ON group')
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

def _projection(row,artifacts):
    r=row['run'];j=row['jobs'];js=j['jobs'];arts=artifacts['artifacts']
    g.need(j['total_count']==len(js)==len({x['id'] for x in js}) and artifacts['total_count']==len(arts)==len({x['id'] for x in arts}),'exact provider inventory without duplicate IDs')
    return {'run':{k:r[k] for k in ('id','run_attempt','event','head_sha','head_branch','status','conclusion')},'jobs':sorted([{'id':x['id'],'name':x['name'],'run_id':x['run_id'],'run_attempt':x['run_attempt'],'head_sha':x['head_sha'],'status':x['status'],'conclusion':x['conclusion'],'steps':[{k:s[k] for k in ('name','number','status','conclusion','started_at','completed_at')} for s in x['steps']]} for x in js],key=lambda x:x['id']),'artifacts':sorted([{k:x[k] for k in ('id','name','size_in_bytes','digest','expired','created_at','expires_at','workflow_run')} for x in arts],key=lambda x:x['id'])}
def _verify_provider_projection(p,q):
    expected=q['provider_groups'];ids=q['run_ids']
    inv=set(ids)|{k+'-artifacts' for k in ids}|{'source-commits','selection'}
    g.need(set(p)==inv and set(expected)==set(ids),'exact complete Posting provider key inventory')
    for k,r in expected.items():
        g.need(r is not None,'HOLD missing actual independent current stock provider')
        v=_projection(p[k],p[k+'-artifacts'])
        g.need(v==r and v['run']['id']==ids[k] and v['run']['run_attempt']==1 and v['run']['event']=='push' and v['run']['status']=='completed' and v['run']['conclusion']=='success','actual exact completed provider projection '+k)
        for j in v['jobs']:
            g.need(j['head_sha']==v['run']['head_sha'] and j['run_id']==ids[k] and j['run_attempt']==1 and j['status']=='completed' and j['conclusion']==('skipped' if j['name'] in ('release-artifacts','publish-release') else 'success') and (j['name'] not in ('release-artifacts','publish-release') or j['steps']==[]),'actual exact job plus zero-step release '+k)
        for x in v['artifacts']:
            g.need(x['expired'] is False and x['workflow_run']['id']==ids[k] and x['workflow_run']['head_sha']==v['run']['head_sha'] and x['workflow_run']['head_branch']==v['run']['head_branch'] and x['workflow_run']['repository_id']==x['workflow_run']['head_repository_id']==1478038091,'actual exact live artifact source '+k)
    g.need(set(p['source-commits'])==set(q['source_commits']),'exact fixed commit projection inventory')
    for k,x in p['source-commits'].items():
        g.need({'sha':x['sha'],'tree':x['tree']['sha'],'parents':[v['sha'] for v in x['parents']]}==q['source_commits'][k],'exact immutable source lineage '+k)
    return True
def verify_provider(p):
    require_frozen_authority()
    return validate_selection(p['selection']) is True and _verify_provider_projection(p,pins())
def validate_pair_zip(raw,q):
    # This parser is pure and never selects/executes a role. Exact 71-member
    # Posting compiler artifact; the old S0 99-member/28MiB pair is distinct.
    g.need(type(raw) is bytes and 0<len(raw)==q['size']==10251988 and len(raw)<=32*g.MIB and g.sha(raw)==q['digest'].removeprefix('sha256:'),'exact actual Posting pair ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        e=q['members'];items=z.infolist()
        g.need(len(items)==len(e)==71 and len({x.filename for x in items})==71 and set(z.namelist())==set(e) and sum(x.file_size for x in items)==q['total']==30504769 and q['total']<=32*g.MIB,'exact bounded actual raw member inventory')
        for i in items:
            m=e[i.filename]
            g.need(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and not i.filename.startswith('/') and all(x not in ('','.','..') for x in i.filename.split('/')) and i.file_size==m['size'] and i.file_size<=16*g.MIB,'exact safe member metadata')
            with z.open(i) as f:b=f.read(m['size']+1)
            g.need(len(b)==m['size'] and g.sha(b)==m['sha256'],'exact bounded member bytes and CRC')
        g.need(z.testzip() is None,'actual ZIP CRC closure')
        ck=z.read('SHA256SUMS')
        expected=''.join(e[k]['sha256']+'  '+k+'\n' for k in sorted(set(e)-{'SHA256SUMS'})).encode('ascii')
        g.need(ck==expected and g.sha(ck)==q['checksum_sha256'],'exact 70 raw checksum records')
        src=g.unique_json(z.read('source.json'));pair=g.unique_json(z.read('comparison.json'))
        g.need(src==q['source'] and src['head']==BUILD and src['tree']==BUILD_TREE and src['native'] is False and src['macro']=='TRIPLEBIT_PRIVATE_MEMORY_POSTING_RUN_MEMO' and g.sha(z.read('source.json'))==q['source_manifest_sha256'],'exact actual prework source and provenance')
        g.need(all(pair[k]==v for k,v in q['comparison'].items()) and pair['status']=='PASS_STATIC_ONLY' and pair['native'] is False and pair['phase']=='matched' and pair['new_helper_only'] is True and len(pair['prior_exact_raw_core_cli_log']['off'])==len(pair['prior_exact_raw_core_cli_log']['on'])==28 and pair['changed_core']==['src/storage/storage.cpp','src/storage/snapshot.cpp'] and len(pair['same_core'])==19 and g.sha(z.read('comparison.json'))==q['pair_manifest_sha256'],'exact no-native matched compiler scope')
        g.need(z.read('off/focus.o')==z.read('on/focus.o') and g.sha(z.read('off/focus.o'))==q['helper_object_sha256'],'exact common rebuilt prework helper')
        for mode,value in (('off',0),('on',1)):
            proof=g.unique_json(z.read(mode+'/role.json'));pin=q['binaries'][mode];b=z.read(mode+'/focus')
            g.need(type(proof['mode']) is int and proof['mode']==value and proof['source_commit']==SOURCE and proof['phase']=='matched' and len(proof['objects'])==21 and proof['focus']['binary']=={'bytes':pin['size'],'sha256':pin['sha256']} and len(b)==pin['size']<=4*g.MIB and g.sha(b)==pin['sha256'],'exact active role ELF and compile metadata')
        g.need(z.read('off/focus')!=z.read('on/focus'),'exact distinct pinned OFF/ON')
    return True
def validate_pair(directory,stack):
    require_frozen_authority()
    q=pins()['stacks'][stack];d=pathlib.Path(directory)
    g.need({x.name for x in d.iterdir()}=={'artifact.zip','off-binary','on-binary'},'exact retained flat pair')
    raw=g.read_regular(d/'artifact.zip',32*g.MIB,q['digest'].removeprefix('sha256:'))
    g.need((d/'artifact.zip').stat().st_mode&0o777==0o400 and validate_pair_zip(raw,q) is True,'exact retained actual pair')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for mode in ('off','on'):
            pin=q['binaries'][mode];path=d/(mode+'-binary');b=g.read_regular(path,4*g.MIB,pin['sha256'])
            g.need(len(b)==pin['size'] and b==z.read(mode+'/focus') and path.stat().st_mode&0o777==0o500,'exact retained role ELF bytes')
    return True
def main():
    require_frozen_authority()
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);ap.add_argument('--stack',required=True,choices=scope.STACKS);ap.add_argument('--group',required=True,choices=scope.GROUPS);a=ap.parse_args()
    live.require_live('batch')
    w=pathlib.Path(a.workspace);g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact host workspace');meta=pathlib.Path(a.metadata)
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),8*g.MIB))
    p={k:{'run':load(k+'-run'),'jobs':load(k+'-jobs')} for k in pins()['run_ids']}
    for k in pins()['run_ids']:p[k+'-artifacts']=load(k+'-artifacts')
    p['source-commits']={k:load('commit-'+k) for k in pins()['source_commits']}
    q=pins()['stacks'][a.stack]
    sel={'kind':'posting-stage-group-v1','stack':a.stack,'group':a.group,'sequence':scope.GROUPS[a.group],'artifact_id':q['id'],'pins_sha256':PINS_SHA}
    p['selection']=sel
    g.need(verify_provider(p) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual source and genuine prior harmless proof')
    raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,kernel_pins()['zip_sha256']);g.write_new(w/'kernel-qualification.zip',raw);(w/'kernel-qualification.zip').chmod(0o400)
    raw=g.read_regular(pathlib.Path(a.zip),32*g.MIB,q['digest'].removeprefix('sha256:'));g.need(validate_pair_zip(raw,q) is True,'exact selected pair ZIP')
    d=w/'s0-artifacts';d.mkdir(mode=0o700);g.write_new(d/'artifact.zip',raw);(d/'artifact.zip').chmod(0o400)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for mode in ('off','on'):
            path=d/(mode+'-binary');v=q['binaries'][mode];b=z.read(mode+'/focus')
            g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact selected ELF')
            g.write_new(path,b);path.chmod(0o500)
    g.need(validate_pair(d,a.stack) is True,'reviewed complete pair')
    g.write_new(w/'s0-group.json',g.canon(sel)+b'\n');g.need(selection(w)==sel,'exact selection')
    raw=g.canon(p)+b'\n';g.write_new(w/'s0-provider.json',raw);live.require_live('batch');print(g.sha(raw))
if __name__=='__main__':main()
