"""Resident-only exact artifact preflight. No native execution or network."""
import io,pathlib,stat,zipfile,json
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
from controller_model import SEQUENCE
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
HEAD='4ac20df9581918e1bbee77a1528f24207bbe7b9d'
TREE='69b757fda951bf3457eb0b3b42c9efcb7c6258b8'
PARENT='6fc5b69ce6390855fbf33a1c2956b88a14fb9f4a'
RUN=52795973850
JOB=163421049173
HELPER_SHA='617f4355f5451dd78e35683774bfcfcb6480ae33d9502c20eeff35f896e27060'
RECEIPT_SHA='5f59739402f23f25964f26b6019bf8eb15d85be96ce6db5c7b06ad2f01af051b'
NAMES={'manifest.json','SHA256SUMS'}|{f'physical-bc-resident-{m.lower()}' for m in ('OFF','ON')}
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

def name(bundle,mode):
    g.need(type(bundle) is int and bundle == 0 and mode in ('OFF','ON'),'resident BC00/BC11 fixed binary')
    return f'physical-bc-resident-{mode.lower()}'

def pair_pin(plan):
    # Real actual independent pins must be supplied after compile success.
    # No synthetic success, no default or fallback.
    g.need(plan.get('explicit_root_review') is True,'actual root reviewed exact resident scope')
    p=plan['pair']
    g.need(p['run']==RUN and p['job']==JOB and p['head']==HEAD and p['tree']==TREE and p['parent']==PARENT and p['artifact_name']=='physical-bc-resident-abba-matched-build-only-'+HEAD,'exact resident compile lineage')
    g.need(type(p['artifact_id']) is int and p['artifact_id']>0 and g.shape(p['zip_sha256']) and 0<p['zip_size']<=16*g.MIB and set(p['members'])==NAMES,'exact actual reviewed ZIP pin')
    g.need(all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=8*g.MIB for v in p['members'].values()) and sum(v['size'] for v in p['members'].values())<=12*g.MIB,'exact four bounded member pins')
    return p
def binary_pin(bundle,mode,plan):
    return pair_pin(plan)['members'][name(bundle,mode)]
def check_archive(raw,plan):
    p=pair_pin(plan)
    g.need(len(raw)==p['zip_size'] and g.sha(raw)==p['zip_sha256'],'actual provider-pinned ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(NAMES)==4 and set(z.namelist())==NAMES and z.testzip() is None,'exact four unique members CRC')
        data={}
        for x in z.infolist():
            f=p['members'][x.filename];g.need(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and x.file_size==f['size'],'bounded exact regular member')
            b=z.read(x);g.need(len(b)==f['size'] and g.sha(b)==f['sha256'],'exact member digest');data[x.filename]=b
    g.need(data['SHA256SUMS']==''.join(g.sha(data[n])+'  '+n+'\n' for n in sorted(NAMES-{'SHA256SUMS'})).encode(),'exact manifest + binary checksums')
    m=g.unique_json(data['manifest.json'])
    g.need(m['kind']=='physical-bc-resident-abba-pair-build-only-v1' and m['source_commit']==HEAD and m['source_tree']==TREE and m['parent']==PARENT and m['helper_sha256']==HELPER_SHA and m['receipt_sha256']==RECEIPT_SHA and m['native_workload_executed'] is False and m['performance_benchmark_executed'] is False and m['resident_only'] is True and m['a_enabled'] is False and m['features']==['-DTRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT=1','-DTRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER=1'] and m['actual_diagnostic_run']==52792906487 and m['actual_diagnostic_proof_sha256']==plan['diagnostic_proof_sha256'] and m['actual_diagnostic_canonical_sha256']==plan['diagnostic_canonical_sha256'],'exact resident build-only source')
    g.need(m['old_off_equivalence']==m['modes']['OFF'] and m['modes']['OFF']['core_sha256']=='e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde' and set(m['modes'])=={'OFF','ON'} and m['changed_core_objects']==['src/query/algebra.cpp','src/query/execution.cpp'],'actual expected mode-only product delta')
    for mode in ('OFF','ON'):
        mm=m['modes'][mode]
        g.need(len(mm['core_objects'])==21 and set(mm['bundles'])=={'0'},'one resident BC helper and 21 core objects')
        for i in (0,):
            n=name(i,mode);x=mm['bundles'][str(i)];b=data[n]
            g.need(x['binary_sha256']==g.sha(b) and x['binary_size']==len(b) and b[:6]==b'\x7fELF\x02\x01' and b[18:20]==b'>\x00','exact x86_64 raw binary')
            g.need(x['resident_symbol_proof']['forbidden_fd_symbols']==[] and x['resident_symbol_proof']['undefined_symbols_sha256']==g.sha(('\n'.join(x['resident_symbol_proof']['undefined_symbols'])+'\n').encode()),'actual exact direct helper FD/FS proof')
    a,b=m['modes']['OFF'],m['modes']['ON']
    g.need(set(a['core_objects'])==set(b['core_objects']) and {n for n in a['core_objects'] if a['core_objects'][n]!=b['core_objects'][n]}=={'src/query/algebra.cpp','src/query/execution.cpp'},'only expected two core objects differ')
    for i in ('0',):
        l,r=a['bundles'][i],b['bundles'][i]
        g.need(l['binary_sha256']!=r['binary_sha256'] and all(l[k]==r[k] for k in ('helper_object_sha256','repo_dependencies','system_dependency_list_sha256','resident_symbol_proof')),'exact independent matched helper object/dependency scope')
    return data

def validate_pair(w,plan,bundle,materialize=False):
    directory=w/'physical-bc-artifacts';input_=w/'physical-bc-input';p=pair_pin(plan)
    g.need(input_.resolve(strict=True)==input_ and {x.name for x in input_.iterdir()}=={'artifact.zip'},'exact input root')
    raw=g.read_regular(input_/'artifact.zip',16*g.MIB,p['zip_sha256'])
    data=check_archive(raw,plan)
    selected={name(bundle,m) for m in ('OFF','ON')}|{'manifest.json','SHA256SUMS'}
    if materialize:
        g.need(not directory.exists() and not directory.is_symlink(),'fresh pair directory')
        directory.mkdir(mode=0o700)
        for n in selected:
            dst=directory/n;g.write_new(dst,data[n]);dst.chmod(0o500 if n.startswith('physical-bc-resident-') else 0o400)
    g.need(directory.resolve(strict=True)==directory and not directory.is_symlink() and {q.name for q in directory.iterdir()}==selected,'only exact bundle pair and manifests materialized')
    for n in selected:
        dst=directory/n;g.need(g.read_regular(dst,8*g.MIB,p['members'][n]['sha256'])==data[n] and dst.stat().st_mode&0o777==(0o500 if n.startswith('physical-bc-resident-') else 0o400),'exact retained pair')
    return True
def diagnostic_pins(plan):
    p=g.unique_json(g.read_regular(CODE/'diagnostic-pins.json',g.MIB,plan['diagnostic_pins_sha256']))
    g.need(set(p)=={'00','01','10','11'},'all four actual previously qualified cells')
    return p
def verify_diagnostic_metadata(packet,plan):
    pins=diagnostic_pins(plan);a=packet['diagnostic-artifacts']
    g.need(a['total_count']==len(a['artifacts'])==4,'exact four diagnostic artifacts')
    for cell,v in pins.items():
        x=[q for q in a['artifacts'] if q['id']==v['id']];g.need(len(x)==1,'exact prior diagnostic artifact ID');x=x[0]
        g.need(x['name']==v['artifact_name'] and x['size_in_bytes']==v['size'] and x['digest']=='sha256:'+v['sha256'] and x['expired'] is False and x['expires_at']==v['expires_at'] and x['workflow_run']['id']==52792906487 and x['workflow_run']['head_sha']==plan['runs']['diagnostic']['head'] and x['workflow_run']['head_branch']==plan['runs']['diagnostic']['branch'],'actual live diagnostic artifact')
    return True
def verify_diagnostic_qualification(directory,plan):
    pins=diagnostic_pins(plan);summary=g.unique_json(g.read_regular(CODE/'actual-diagnostic-proof.json',g.MIB,plan['diagnostic_proof_sha256']))
    g.need(summary['all_cells_exact'] is True and summary['run']==52792906487 and summary['head']==plan['runs']['diagnostic']['head'] and len(summary['cells'])==4,'prior independent actual diagnostic proof')
    names={'abi.json','compile_commands.json','source.txt','compiler.txt','compiler.sha256','helper-undefined-symbols.txt','helper-nm.stderr','raw.txt','raw.stderr','receiver.json','canonical.json','workflow-phase.json','SHA256SUMS'}
    for cell,p in pins.items():
        raw=g.read_regular(pathlib.Path(directory)/('diagnostic-'+cell+'.zip'),g.MIB,p['sha256'])
        g.need(len(raw)==p['size'],'exact four actual prior diagnostic ZIP bytes')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            g.need(len(z.infolist())==13 and set(z.namelist())==names==set(p['members']) and z.testzip() is None,'exact diagnostic member inventory CRC')
            data={}
            for f in z.infolist():
                pin=p['members'][f.filename]
                g.need(not f.is_dir() and stat.S_IFMT(f.external_attr>>16) in (0,stat.S_IFREG) and not f.flag_bits&1 and f.file_size==pin['size'] and f.file_size<=g.MIB,'actual bounded diagnostic member')
                b=z.read(f);g.need(len(b)==pin['size'] and g.sha(b)==pin['sha256'],'exact actual diagnostic member bytes');data[f.filename]=b
            s=next(x for x in summary['cells'] if x['cell']==cell)
            g.need(s['status']=='PASS' and s['artifact']==p['id'] and s['zip_sha256']==p['sha256'] and s['canonical_sha256']==plan['diagnostic_canonical_sha256']==g.sha(data['canonical.json']) and s['raw_stdout_sha256']==g.sha(data['raw.txt']) and s['canonical_sha256']==g.sha(g.canon(s['records'])+b'\n'),'exact previously independent actual diagnostic receipts')
            # The prior canonical is compact JSON with exact canonical records;
            # compare content as well as bytes to the independent proof.
            g.need(g.unique_json(data['canonical.json'])==s['records'] and data['raw.stderr']==data['helper-nm.stderr']==b'','exact actual raw and canonical')
            r=g.unique_json(data['receiver.json'])
            g.need(r==s['receiver'] and r['status']=='PASS' and r['native_returncode']==0 and r['marker_exact'] is True and r['grant_written'] is True and r['stdin_closed'] is True and r['stdout_eof'] is True and r['stderr_eof'] is True,'actual previous correctness receiver only, not runtime performance gate')
            target=s['records'][3];g.need(target['exact'][1:3]==[3586,3584] and target['exact'][6:10]==[0,1,6144,6144] and target['physical']==[2,3584,4,10640,0,0,0,0,0,0,0] and target['trace'][5]==['B','6','6','6','0','1','0','2','2','2'] and target['trace'][8]==['B','11','6','6','6','1','1','2','2','2'],'real prior nested B plan/dispatched MergeJoin and C Ordinary exact target')
            g.need(all(x['exact'][7:9]==[0,0] and len(x['trace'])==3 for x in s['records'][:3]),'three exact C-only controls')
    return True
def verify_provider(packet,plan):
    model_raw=g.read_regular(CODE/'source-jobs.json',g.MIB,plan['source_jobs_sha256'])
    model=g.unique_json(model_raw);g.need(set(packet)==set(plan['runs'])|{'build-artifacts','kernel-artifacts','diagnostic-artifacts','ci'},'exact prior actual provider inventory')
    ci=packet['ci']
    g.need(set(ci)=={'run_id','run_attempt','head_sha','job'} and ci['job'] in plan['job_bundles'] and ci['run_attempt']=='1' and g.shape(ci['head_sha'],40) and type(ci['run_id']) is str and ci['run_id'].isdigit() and int(ci['run_id'])>0,'only fixed same-job scope')
    for key,pin in plan['runs'].items():
        row=packet[key];g.need(set(row)=={'run','jobs','commit'},'exact provider record roles')
        r,j,c=(row[k] for k in ('run','jobs','commit'))
        g.need(r['id']==pin['run'] and r['workflow_id']==pin['workflow'] and r['path']==pin['path'] and r['head_sha']==pin['head'] and r['head_branch']==pin['branch'] and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']==pin['conclusion'],'exact first attempt '+key)
        g.need(c['sha']==pin['head'] and c['tree']['sha']==pin['tree'] and [x['sha'] for x in c['parents']]==[pin['parent']],'exact actual source lineage')
        want={x['name']:x for x in model[str(pin['run'])]}
        g.need(j['total_count']==len(j['jobs'])==len(want) and {x['name'] for x in j['jobs']}==set(want),'exact job inventory')
        for x in j['jobs']:
            v=want[x['name']]
            g.need(x['id']==v['id'] and x['run_id']==pin['run'] and x['head_sha']==pin['head'] and x['status']==v['status']=='completed' and x['conclusion']==v['conclusion'] and [[s['name'],s['status'],s['conclusion'],s['number']] for s in x['steps']]==v['steps'],'exact actual job and named step statuses')
    g.need(verify_diagnostic_metadata(packet,plan) is True,'actual diagnostic metadata')
    q=pair_pin(plan);a=packet['build-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole build archive')
    x=a['artifacts'][0];g.need(x['id']==q['artifact_id'] and x['name']==q['artifact_name'] and x['size_in_bytes']==q['zip_size'] and x['digest']=='sha256:'+q['zip_sha256'] and x['expired'] is False and x['expires_at']==plan['pair_expires_utc'] and x['workflow_run']['id']==RUN and x['workflow_run']['head_sha']==HEAD and x['workflow_run']['head_branch']==plan['runs']['build']['branch'],'exact actual live build artifact no substitute')
    k=kernel_pins();a=packet['kernel-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole prior kernel archive')
    x=a['artifacts'][0];g.need(x['id']==k['artifact'] and x['name']=='kernel-exit-stop-benign-qualification-'+k['head_sha']+'-'+str(k['run']) and x['size_in_bytes']==k['zip_size'] and x['digest']=='sha256:'+k['zip_sha256'] and x['expired'] is False and x['expires_at']==plan['prior_kernel_expires_utc'] and x['workflow_run']['id']==k['run'] and x['workflow_run']['head_sha']==k['head_sha'] and x['workflow_run']['head_branch']==plan['runs']['kernel']['branch'],'actual live prior benign kernel archive')
    static=g.unique_json(g.read_regular(CODE/'actual-pair-static-proof.json',g.MIB,q['independent_proof_sha256']))
    g.need(static['artifact_zip_sha256']==q['zip_sha256'] and static['artifact_zip_bytes']==q['zip_size'] and static['manifest_sha256']==q['manifest_sha256'] and static['old_off_exact'] is True and static['source']==HEAD and static['tree']==TREE and static['changed_core_objects']==['src/query/algebra.cpp','src/query/execution.cpp'] and static['native_workload_executed'] is False and static['performance_benchmark_executed'] is False,'independent exact resident pair proof')
    for n in NAMES-{'manifest.json','SHA256SUMS'}:
        r=static['bundles'][n]
        g.need(r['sha256']==q['members'][n]['sha256'] and r['bytes']==q['members'][n]['size'] and r['forbidden_direct_fd_symbols']==[] and 'main' in r['actual_static_routines'],'actual static helper resident-only proof')
    return True

def main():
    import argparse,os
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata)
    g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    plan=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB))
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),g.MIB))
    packet={k:{r:load(k+'-'+r) for r in ('run','jobs','commit')} for k in plan['runs']}
    packet.update({'build-artifacts':load('build-artifacts'),'kernel-artifacts':load('kernel-artifacts'),'diagnostic-artifacts':load('diagnostic-artifacts'),'ci':ci})
    g.need(verify_provider(packet,plan) is True and verify_kernel_qualification(a.kernel_zip) is True and verify_diagnostic_qualification(meta,plan) is True,'all actual source, BC diagnostic and prior kernel admission')
    raw=g.read_regular(pathlib.Path(a.zip),16*g.MIB,plan['pair']['zip_sha256'])
    check_archive(raw,plan)
    source=w/'physical-bc-input';proof=w/'physical-bc-provider'
    g.need(not source.exists() and not proof.exists() and not source.is_symlink() and not proof.is_symlink(),'fresh provider inputs')
    source.mkdir(mode=0o700);proof.mkdir(mode=0o700)
    g.write_new(source/'artifact.zip',raw);(source/'artifact.zip').chmod(0o400)
    q=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,q['zip_sha256'])
    g.write_new(proof/'kernel-qualification.zip',kernel_raw);(proof/'kernel-qualification.zip').chmod(0o400)
    for cell,pin in diagnostic_pins(plan).items():
        n='diagnostic-'+cell+'.zip';raw_diag=g.read_regular(meta/n,g.MIB,pin['sha256']);g.write_new(proof/n,raw_diag);(proof/n).chmod(0o400)
    g.need(verify_diagnostic_qualification(proof,plan) is True,'exact retained actual BC diagnostic admission')
    data=g.canon(packet)+b'\n';g.write_new(proof/'provider.json',data);(proof/'provider.json').chmod(0o400)
    g.need(g.read_regular(proof/'provider.json',8*g.MIB,g.sha(data))==data and verify_kernel_qualification(proof/'kernel-qualification.zip') is True,'exact retained actual admission')
    print(g.sha(data),flush=True)
if __name__=='__main__':main()
