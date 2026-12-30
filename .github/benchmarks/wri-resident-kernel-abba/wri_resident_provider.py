"""Resident-only exact artifact preflight. No native execution or network."""
import io,pathlib,stat,zipfile,json
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
from controller_model import SEQUENCE
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
HEAD='47727a798fecad417c74685e8335f5ca0da0ccee'
TREE='5295bd860d71d3a4aa14d83de7b72cf4f704b699'
PARENT='4057ec065605a1ba5e14d3895acfc254b022f8fb'
RUN=52831005107
JOBS={'default':163540439528,'max':163540438984}
HELPER_SHA='6f535560cbd65652c3d75a2dc1d21177048f06eeb5202d307a623eeff6ecf3a7'
RECEIPT_SHA='6e526b72eb3b43a7feeb0b46eb6ffb01d7e3edc5f6450c99ac8f485c74db7f42'
STACKS=('default','max')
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
    g.need(type(bundle) is int and bundle in range(10) and mode in ('OFF','ON'),'fixed WRI stack binary')
    return f'wri-{mode.lower()}-{bundle}'
def all_pins(plan):
    g.need(plan.get('explicit_root_review') is True,'exact reviewed WRI scope')
    p=g.unique_json(g.read_regular(CODE/'pair-pins.json',g.MIB,plan['pair_pins_sha256']))
    g.need(set(p)==set(STACKS),'both separate exact compile archives')
    for stack in STACKS:
        q=p[stack]
        g.need(type(q['artifact_id']) is int and q['artifact_id']>0 and q['artifact_name']=='wri-resident-matched-build-'+stack+'-'+HEAD and g.shape(q['zip_sha256']) and 0<q['zip_size']<=16*g.MIB and len(q['members'])==116,'exact actual compile archive pin')
        g.need(all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=8*g.MIB for v in q['members'].values()) and sum(v['size'] for v in q['members'].values())<=12*g.MIB,'bounded regular archive member lengths')
    return p
def pair_pin(plan,bundle):
    g.need(type(bundle) is int and bundle in range(10),'fixed stack')
    return all_pins(plan)[STACKS[bundle//5]]
def binary_pin(bundle,mode,plan):
    return pair_pin(plan,bundle)['members'][mode.lower()+'/wri_timing']
def check_archive(raw,plan,bundle):
    p=pair_pin(plan,bundle);stack=STACKS[bundle//5]
    g.need(len(raw)==p['zip_size'] and g.sha(raw)==p['zip_sha256'],'actual exact provider pinned ZIP')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(p['members'])==116 and set(z.namelist())==set(p['members']) and z.testzip() is None,'exact unique bounded ZIP CRC')
        data={}
        for x in z.infolist():
            n=x.filename;v=p['members'][n]
            g.need(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and x.file_size==v['size'] and not pathlib.PurePosixPath(n).is_absolute() and '..' not in pathlib.PurePosixPath(n).parts,'safe exact regular archive member')
            b=z.read(x);g.need(len(b)==v['size'] and g.sha(b)==v['sha256'],'exact member digest');data[n]=b
    g.need(data['source.txt']==(HEAD+'\n'+PARENT+'\n'+TREE+'\nce526c28024b36522277cb971938ada77efa130f\n').encode() and data['stack.txt']==(stack+'\n').encode() and data['exact.txt']==('WRI_MATCHED_BUILD_ONLY_STATIC_PASS '+stack+'\n').encode(),'exact compile source and stack')
    g.need(g.sha(data['wri_resident_timing.cpp'])==HELPER_SHA and data['wri_resident_receipts.py']==g.read_regular(CODE/'wri_resident_receipts.py',g.MIB,RECEIPT_SHA),'exact source/receipt bytes')
    old=g.unique_json(data['old/proof.json']);off=g.unique_json(data['off/proof.json']);on=g.unique_json(data['on/proof.json'])
    g.need(data['old/proof.json']==data['off/proof.json'] and old==off and len(off['objects'])==21 and set(off['objects'])==set(on['objects']) and {n for n in off['objects'] if off['objects'][n]!=on['objects'][n]}=={'src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp'},'exact old/OFF and permitted ON object difference')
    changed=sorted(n for n in off['objects'] if off['objects'][n]!=on['objects'][n]);eligible=sorted(n for n in off['objects'] if all('src/storage/graph.hpp' in v['core_dependencies'][n]['repo_inputs'] for v in (off,on)))
    g.need(set(changed)<=set(eligible) and 'src/storage/scan.cpp' in changed and g.unique_json(data['pair-proof.json'])=={'changed_core':changed,'graph_header_dependent':eligible,'native_execution':False,'old_off_core_equal':True},'actual graph.hpp dependency scope')
    for n in off['objects']:
        g.need(off['core_invocations'][n]==[x for x in on['core_invocations'][n] if x!='-DTRIPLEBIT_EXPERIMENTAL_WAH_RUN_INTERSECTION=1'] and (n=='src/storage/scan.cpp' or off['core_dependencies'][n]==on['core_dependencies'][n]),'actual exact recipe-only mode difference')
    g.need(all(off[k]==on[k] for k in ('members','archive_links','helper_sha256','helper_bytes','helper_compile','helper_link','helper_dependencies','helper_undefined','helper_nm_sha256','needed')),'exact matched helper/direct dependency proof')
    g.need(data['old/clean-tree.txt']==b'109d22dd74be764bb604a05f738b98ec49ecacb1\n' and data['off/clean-tree.txt']==data['on/clean-tree.txt']==b'f4bf10c05bdcf4914632aeb184c46ec3be5f413b\n','exact clean product trees')
    static=g.unique_json(g.read_regular(CODE/'actual-pair-static-proof.json',g.MIB,plan['static_proof_sha256']))[stack]
    g.need(static['artifact']==p['artifact_id'] and static['zip_sha256']==p['zip_sha256'] and static['zip_size']==p['zip_size'] and static['source']==HEAD and static['tree']==TREE and static['native_workload_executed'] is False and static['performance_benchmark_executed'] is False and static['old_off_exact'] is True and static['graph_header_dependent']==eligible and static['changed_core_objects']==['src/query/algebra.cpp','src/query/execution.cpp','src/query/explore.cpp','src/storage/scan.cpp','src/storage/snapshot.cpp'] and static['helper_sha256']==off['helper_sha256'] and static['old_off_archive_sha256']==off['archive_sha256'] and static['on_archive_sha256']==on['archive_sha256'] and static['direct_fd_symbols']==['read','write'],'independent actual static proof pin')
    for mode,record in (('off',off),('on',on)):
        b=data[mode+'/wri_timing'];v=static['binaries'][mode]
        g.need(g.sha(b)==record['binary_sha256']==v['sha256'] and len(b)==record['binary_bytes']==v['bytes'] and b[:6]==b'\x7fELF\x02\x01' and b[18:20]==b'>\x00' and v['elf']['rpath'] is False and v['elf']['interpreter']=='/lib64/ld-linux-x86-64.so.2','exact independent raw executable identity')
        g.need(g.sha(data[mode+'/helper.nm.txt'])==record['helper_nm_sha256'] and {'read','write'}<=set(record['helper_undefined']),'actual helper direct stdio identity')
    return data
def validate_pair(w,plan,bundle,materialize=False):
    directory=w/'wri-artifacts';input_=w/'wri-input';p=pair_pin(plan,bundle)
    g.need(input_.resolve(strict=True)==input_ and {x.name for x in input_.iterdir()}=={'artifact.zip'},'exact retained input')
    data=check_archive(g.read_regular(input_/'artifact.zip',16*g.MIB,p['zip_sha256']),plan,bundle)
    selected={name(bundle,m):data[m.lower()+'/wri_timing'] for m in ('OFF','ON')}
    if materialize:
        g.need(not directory.exists() and not directory.is_symlink(),'fresh selected stack pair')
        directory.mkdir(mode=0o700)
        for n,b in selected.items():
            dst=directory/n;g.write_new(dst,b);dst.chmod(0o500)
    g.need(directory.resolve(strict=True)==directory and not directory.is_symlink() and {q.name for q in directory.iterdir()}==set(selected),'exact pair only')
    for n,b in selected.items():
        dst=directory/n;g.need(g.read_regular(dst,8*g.MIB,g.sha(b))==b and dst.stat().st_mode&0o777==0o500,'exact retained executable')
    return True
def verify_provider(packet,plan):
    model=g.unique_json(g.read_regular(CODE/'source-jobs.json',g.MIB,plan['source_jobs_sha256']))
    g.need(set(packet)==set(plan['runs'])|{'build-artifacts','kernel-artifacts','ci'},'exact actual provider roles')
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
    pins=all_pins(plan);a=packet['build-artifacts']
    g.need(a['total_count']==len(a['artifacts'])==2 and {x['id'] for x in a['artifacts']}=={p['artifact_id'] for p in pins.values()},'both exact build archives')
    for p in pins.values():
        x=next(x for x in a['artifacts'] if x['id']==p['artifact_id'])
        g.need(x['name']==p['artifact_name'] and x['size_in_bytes']==p['zip_size'] and x['digest']=='sha256:'+p['zip_sha256'] and x['expired'] is False and x['expires_at']==p['expires_at'] and x['workflow_run']['id']==RUN and x['workflow_run']['head_sha']==HEAD and x['workflow_run']['head_branch']==plan['runs']['build']['branch'],'actual live exact compile artifact')
    k=kernel_pins();a=packet['kernel-artifacts'];g.need(a['total_count']==len(a['artifacts'])==1,'exact sole prior kernel archive')
    x=a['artifacts'][0];g.need(x['id']==k['artifact'] and x['name']=='kernel-exit-stop-benign-qualification-'+k['head_sha']+'-'+str(k['run']) and x['size_in_bytes']==k['zip_size'] and x['digest']=='sha256:'+k['zip_sha256'] and x['expired'] is False and x['expires_at']==plan['prior_kernel_expires_utc'] and x['workflow_run']['id']==k['run'] and x['workflow_run']['head_sha']==k['head_sha'] and x['workflow_run']['head_branch']==plan['runs']['kernel']['branch'],'actual prior benign kernel archive')
    return True
def main():
    import argparse,os
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata)
    g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh canonical workspace')
    plan=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB))
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),g.MIB))
    packet={k:{r:load(k+'-'+r) for r in ('run','jobs','commit')} for k in plan['runs']}
    packet.update({'build-artifacts':load('build-artifacts'),'kernel-artifacts':load('kernel-artifacts'),'ci':ci})
    g.need(verify_provider(packet,plan) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual exact prior provider and kernel proof')
    bundle=plan['job_bundles'][ci['job']];p=pair_pin(plan,bundle)
    raw=g.read_regular(pathlib.Path(a.zip),16*g.MIB,p['zip_sha256']);check_archive(raw,plan,bundle)
    source=w/'wri-input';proof=w/'wri-provider'
    g.need(not source.exists() and not proof.exists() and not source.is_symlink() and not proof.is_symlink(),'fresh provider inputs')
    source.mkdir(mode=0o700);proof.mkdir(mode=0o700)
    g.write_new(source/'artifact.zip',raw);(source/'artifact.zip').chmod(0o400)
    k=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,k['zip_sha256'])
    g.write_new(proof/'kernel-qualification.zip',kernel_raw);(proof/'kernel-qualification.zip').chmod(0o400)
    data=g.canon(packet)+b'\n';g.write_new(proof/'provider.json',data);(proof/'provider.json').chmod(0o400)
    g.need(g.read_regular(proof/'provider.json',8*g.MIB,g.sha(data))==data and verify_kernel_qualification(proof/'kernel-qualification.zip') is True,'exact retained actual provider input')
    print(g.sha(data),flush=True)
if __name__=='__main__':main()
