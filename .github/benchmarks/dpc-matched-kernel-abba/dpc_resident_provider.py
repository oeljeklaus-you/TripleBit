"""Resident-only exact artifact preflight. No native execution or network."""
import io,pathlib,stat,zipfile,json
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
from controller_model import SEQUENCE
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
HEAD='37ff485a2caa576f630f164a2c7b13da97b240b9'
TREE='b85dca1785191eb84dc419b986d7079763ade15e'
PARENT='a25fe11db03064b19f5208afc703b2bcb9dc2a82'
RUN=52818369437
JOB=163497530704
RECEIPT_SHA='fb5fd998c3d6f98b1d0ce6f47ea08537218d9027846da8535cd02f2c2f06b2d3'
from controller_model import JOBS
import live_expiry as live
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

def shape(bundle):
    g.need(type(bundle) is int and 0<=bundle<5,'exact fixed DPC shape')
    return next(k for k,v in JOBS.items() if v==bundle)
def name(bundle,mode):
    shape(bundle);g.need(mode in ('OFF','ON'),'fixed mode');return 'dpc-'+mode.lower()
def all_pins(plan):
    g.need(plan.get('explicit_root_review') is True,'exact reviewed DPC scope')
    p=g.unique_json(g.read_regular(CODE/'pair-pins.json',g.MIB,plan['pair_pins_sha256']))
    g.need(p['artifact_id']==18267724668 and p['zip_size']==2396900 and p['zip_sha256']=='ed811b349f216d7595abc9055b8cd57f18c86ec1ba5623b9dadc8de795eb66d3' and p['artifact_name']=='dpc-matched-aliasfix-pair-'+HEAD+'-'+str(RUN) and len(p['members'])==51,'exact actual compile archive pin')
    g.need(all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<=v['size']<=8*g.MIB for v in p['members'].values()) and sum(v['size'] for v in p['members'].values())<=12*g.MIB,'bounded regular archive member lengths')
    return p
def pair_pin(plan,bundle):
    shape(bundle);return all_pins(plan)
def binary_pin(bundle,mode,plan):
    return pair_pin(plan,bundle)['members'][name(bundle,mode)]
def check_archive(raw,plan,bundle):
    p=pair_pin(plan,bundle)
    g.need(len(raw)==p['zip_size'] and g.sha(raw)==p['zip_sha256'],'actual exact provider pinned ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(p['members'])==51 and set(z.namelist())==set(p['members']) and z.testzip() is None,'exact unique ZIP CRC')
        data={}
        for x in z.infolist():
            n=x.filename;v=p['members'][n]
            g.need(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and x.file_size==v['size'] and not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts,'safe bounded member')
            b=z.read(x);g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact member digest');data[n]=b
    sums={}
    for line in data['SHA256SUMS'].decode().splitlines():
        digest,n=line.split('  ./');g.need(n not in sums and g.shape(digest),'exact archive SHA list');sums[n]=digest
    g.need(set(sums)==set(data)-{'SHA256SUMS'} and all(g.sha(data[n])==q for n,q in sums.items()),'all raw member digests')
    s=g.unique_json(data['source.json']);m=g.unique_json(data['manifest.json'])
    static=g.unique_json(g.read_regular(CODE/'actual-pair-static-proof.json',g.MIB,plan['static_proof_sha256']))
    g.need(static['run']==RUN and static['job']==JOB and static['artifact']==p['artifact_id'] and static['zip_sha256']==p['zip_sha256'] and static['zip_bytes']==p['zip_size'] and static['source']==s and s['head']==HEAD and s['tree']==TREE and s['parent']==PARENT and m['source']==s and m['run_id']==str(RUN) and m['run_attempt']=='1' and m['job']=='compile-only' and m['native_executions']==0,'actual matched source and no execution')
    g.need(g.sha(data['manifest.json'])==static['manifest_sha256'] and g.sha(data['model.json'])==static['model_sha256']==m['model_sha256'] and g.sha(g.read_regular(CODE/'dpc_model.py',g.MIB,RECEIPT_SHA))==RECEIPT_SHA,'actual model and parser bytes')
    g.need(static['member_digests']=={n:{'bytes':len(b),'sha256':g.sha(b)} for n,b in data.items()} and m['primary_shapes']==list(JOBS) and m['prework']=={'eof':True,'grant':'G','marker':'SG_WORKLOAD_READY_V1'},'independent exact all raw archive proof and scope')
    off=g.unique_json(data['off/proof.json']);on=g.unique_json(data['on/proof.json'])
    g.need(len(off['core_objects'])==21 and set(off['core_objects'])==set(on['core_objects']) and {n for n in off['core_objects'] if off['core_objects'][n]!=on['core_objects'][n]}=={'src/storage/snapshot.cpp','src/storage/storage.cpp'} and m['different_core_objects']==static['actual_core_delta']==['src/storage/snapshot.cpp','src/storage/storage.cpp'],'exact two source object changes')
    g.need(off['helper_object_sha256']==on['helper_object_sha256']==static['helper_equal'] and off['compile_commands']==on['compile_commands'] and off['core_link']==on['core_link'] and off['normalized_helper_link']==on['normalized_helper_link'] and m['helper_object_equal'] is True and m['normalized_commands_equal'] is True,'same helper and matched compile/link')
    g.need(off['static_scope']==on['static_scope']==m['static_scope']==static['static_scope'] and len(static['static_scope']['helper_object_scope']['exact_alias_presentations_used'])==6 and static['static_scope']['helper_object_scope']['raw_undefined']==66 and static['static_scope']['helper_object_scope']['forbidden']==[],'exact actual direct helper static scope')
    g.need(static['static_scope']['elf_scope']['interpreter']=='/lib64/ld-linux-x86-64.so.2' and static['static_scope']['elf_scope']['nonexec_stack'] is True and static['static_scope']['elf_scope']['rpath_runpath'] is False and static['same_absolute_compile_link_recipes'] is True,'exact ELF/static build')
    for mode,record in (('off',off),('on',on)):
        name='dpc-'+mode;b=data[name];v=static['pair'][mode]
        g.need(record['binary']==v==m['pair'][mode] and g.sha(b)==v['sha256'] and len(b)==v['bytes'] and b[:6]==b'\x7fELF\x02\x01' and b[18:20]==b'>\x00' and data[mode+'/configure.status']==data[mode+'/build.status']==b'0 0\n','exact independent raw ELF byte identity')
    return data
def validate_pair(w,plan,bundle,materialize=False):
    directory=w/'dpc-artifacts';input_=w/'dpc-input';p=pair_pin(plan,bundle)
    g.need(input_.resolve(strict=True)==input_ and {x.name for x in input_.iterdir()}=={'artifact.zip'},'exact retained input')
    data=check_archive(g.read_regular(input_/'artifact.zip',16*g.MIB,p['zip_sha256']),plan,bundle)
    selected={name(bundle,m):data[name(bundle,m)] for m in ('OFF','ON')}
    if materialize:
        g.need(not directory.exists() and not directory.is_symlink(),'fresh selected pair')
        directory.mkdir(mode=0o700)
        for n,b in selected.items():
            dst=directory/n;g.write_new(dst,b);dst.chmod(0o500)
    g.need(directory.resolve(strict=True)==directory and not directory.is_symlink() and {q.name for q in directory.iterdir()}==set(selected),'exact pair only')
    for n,b in selected.items():
        dst=directory/n;g.need(g.read_regular(dst,8*g.MIB,g.sha(b))==b and dst.stat().st_mode&0o777==0o500,'exact retained binary')
    return True
HOST_FETCH_LABELS=('provider','before-pair-fetch','before-kernel-fetch','before-benign-fetch')
LATER_LABELS=('host-verified','host-container','container-start','before-harmless','after-harmless')
def utc_record(label,raw):
    v=g.unique_json(raw)
    g.need(raw==(json.dumps(v,sort_keys=True)+'\n').encode() and v==live.evaluate('batch',v['observed_utc_epoch_ns']),'exact original V2 observed UTC record bytes')
    return {'label':label,'evidence':v,'record_sha256':g.sha(raw)}
def validate_utc_chain(rows,labels):
    g.need(type(rows) is list and len(rows)==len(labels) and [v['label'] for v in rows]==list(labels),'all ordered fixed UTC gate records')
    previous=0
    for row in rows:
        g.need(set(row)=={'label','evidence','record_sha256'},'exact UTC receipt envelope')
        v=row['evidence'];raw=(json.dumps(v,sort_keys=True)+'\n').encode()
        g.need(row==utc_record(row['label'],raw) and v['observed_utc_epoch_ns']>=previous,'exact UTC gate and chronological no rollback')
        previous=v['observed_utc_epoch_ns']
    return previous
def verify_provider(packet,plan):
    model=g.unique_json(g.read_regular(CODE/'source-jobs.json',g.MIB,plan['source_jobs_sha256']))
    g.need(set(packet)==set(plan['runs'])|{'build-artifacts','kernel-artifacts','ci','host_fetch_expiry'},'exact actual provider roles')
    validate_utc_chain(packet['host_fetch_expiry'],HOST_FETCH_LABELS)
    ci=packet['ci']
    g.need(set(ci)=={'run_id','run_attempt','head_sha','job'} and ci['job'] in plan['job_bundles'] and ci['run_attempt']=='1' and g.shape(ci['head_sha'],40) and type(ci['run_id']) is str and ci['run_id'].isdigit() and int(ci['run_id'])>0,'actual same first CI job')
    for key,pin in plan['runs'].items():
        row=packet[key];g.need(set(row)=={'run','jobs','commit'},'exact provider roles')
        r,j,c=(row[k] for k in ('run','jobs','commit'))
        g.need(r['id']==pin['run'] and r['workflow_id']==pin['workflow'] and r['path']==pin['path'] and r['head_sha']==pin['head'] and r['head_branch']==pin['branch'] and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']==pin['conclusion'],'exact first attempt '+key)
        g.need(c['sha']==pin['head'] and c['tree']['sha']==pin['tree'] and [x['sha'] for x in c['parents']]==[pin['parent']],'exact source lineage')
        want={x['name']:x for x in model[str(pin['run'])]}
        g.need(j['total_count']==len(j['jobs'])==len(want) and {x['name'] for x in j['jobs']}==set(want),'exact jobs')
        for x in j['jobs']:
            v=want[x['name']]
            g.need(x['id']==v['id'] and x['run_id']==pin['run'] and x['head_sha']==pin['head'] and x['status']==v['status']=='completed' and x['conclusion']==v['conclusion'] and [[s['name'],s['status'],s['conclusion'],s['number']] for s in x['steps']]==v['steps'],'exact actual step receipts')
    p=all_pins(plan);a=packet['build-artifacts']
    g.need(a['total_count']==len(a['artifacts'])==1 and a['artifacts'][0]['id']==p['artifact_id'],'one exact build archive')
    x=a['artifacts'][0]
    g.need(x['name']==p['artifact_name'] and x['size_in_bytes']==p['zip_size'] and x['digest']=='sha256:'+p['zip_sha256'] and x['expired'] is False and x['expires_at']==p['expires_at'] and x['workflow_run']['id']==RUN and x['workflow_run']['head_sha']==HEAD and x['workflow_run']['head_branch']==plan['runs']['build']['branch'],'actual live exact compile artifact')
    k=kernel_pins();a=packet['kernel-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole prior kernel archive')
    x=a['artifacts'][0];g.need(x['id']==k['artifact'] and x['name']=='kernel-exit-stop-benign-qualification-'+k['head_sha']+'-'+str(k['run']) and x['size_in_bytes']==k['zip_size'] and x['digest']=='sha256:'+k['zip_sha256'] and x['expired'] is False and x['expires_at']==plan['prior_kernel_expires_utc'] and x['workflow_run']['id']==k['run'] and x['workflow_run']['head_sha']==k['head_sha'] and x['workflow_run']['head_branch']==plan['runs']['kernel']['branch'],'actual prior benign kernel archive')
    return True
def main():
    import argparse,os
    live.require_live('batch')
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata)
    g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh canonical workspace')
    plan=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB))
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),g.MIB))
    packet={k:{r:load(k+'-'+r) for r in ('run','jobs','commit')} for k in plan['runs']}
    host=[]
    for n in HOST_FETCH_LABELS:
        path=meta/(n+'-expiry.json');g.need(stat.S_IMODE(path.stat().st_mode)==0o400 and not path.is_symlink(),'read-only host actual UTC receipt')
        host.append(utc_record(n,g.read_regular(path,4096)))
    packet.update({'build-artifacts':load('build-artifacts'),'kernel-artifacts':load('kernel-artifacts'),'ci':ci,'host_fetch_expiry':host})
    g.need(verify_provider(packet,plan) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual exact prior provider and kernel proof')
    bundle=plan['job_bundles'][ci['job']];p=pair_pin(plan,bundle)
    raw=g.read_regular(pathlib.Path(a.zip),16*g.MIB,p['zip_sha256']);check_archive(raw,plan,bundle)
    source=w/'dpc-input';proof=w/'dpc-provider'
    g.need(not source.exists() and not proof.exists() and not source.is_symlink() and not proof.is_symlink(),'fresh provider inputs')
    source.mkdir(mode=0o700);proof.mkdir(mode=0o700)
    g.write_new(source/'artifact.zip',raw);(source/'artifact.zip').chmod(0o400)
    k=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,k['zip_sha256'])
    g.write_new(proof/'kernel-qualification.zip',kernel_raw);(proof/'kernel-qualification.zip').chmod(0o400)
    data=g.canon(packet)+b'\n';g.write_new(proof/'provider.json',data);(proof/'provider.json').chmod(0o400)
    g.need(g.read_regular(proof/'provider.json',8*g.MIB,g.sha(data))==data and verify_kernel_qualification(proof/'kernel-qualification.zip') is True,'exact retained actual provider input')
    print(g.sha(data),flush=True)
if __name__=='__main__':main()
