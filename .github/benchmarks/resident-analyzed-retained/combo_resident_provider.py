"""Resident-only exact artifact preflight. No native execution or network."""
import io,pathlib,stat,zipfile,json
import live_expiry as live
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel_oracle
from resident_analyzed_retained_validate import MODE_ORDER
KERNEL_PINS_SHA='315957d557544386cb516665ee73c590b89f3d6efb70dda5866fce89e5261c9b'
KERNEL_SUMMARY_SHA='9ff1905c3c1ff2ae18aad4f91d96ea40714997e7068a139beee63bfa6c12d89c'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
HEAD='fcbe31dbb29f662bee864a336129e37827c0973b'
TREE='7ac5b253250ab7b7c864f5b4ffc47b0ed1e7215f'
PARENT='e3746567dbf75f645d3adcc84350ae9a680279ac'
RUN=52818353761
JOB=163497474161
HELPER_SHA='1d4358316a172f855c6789d4a8a84b25f615fcf37e31644c55e94ec4dcf5bdb3'
RECEIPT_SHA='46c3a54a5884cc9052872b147e2933dadafe37254da825e7a0fa41f18962f058'
NAMES={'compile-commands.normalized.json','compiler.log','SHA256SUMS','core-archive-members.json','elf-dynamic.txt','elf-headers.txt','helper-dependencies.json','helper-undefined-symbols.json','helper-undefined-raw.json','helper-undefined.nm.txt','helper.cpp.o','helper.cpp.o.d','libtriplebit_core.a','manifest.json','triplebit_resident_analyzed_budgeted_retained'}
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
    g.need(type(bundle) is int and bundle in (0,1,2,3,4,5) and mode in ('off','on'),'exact fixed group and mode')
    return 'triplebit_resident_analyzed_budgeted_retained'
def pair_pin(plan):
    g.need(plan.get('explicit_root_review') is True,'exact reviewed fixed retained group scope')
    p=plan['pair']
    g.need(p['run']==RUN and p['job']==JOB and p['head']==HEAD and p['tree']==TREE and p['parent']==PARENT and p['artifact_name']=='resident-analyzed-budgeted-retained-build-only-'+HEAD,'exact single compile lineage')
    g.need(p['artifact_id']==18268753319 and p['zip_sha256']=='aad88b29ec9ba2b62c1787f72ae9be2f26246c9050105000ca25529692a0deaa' and p['zip_size']==2772443 and set(p['members'])==NAMES,'actual exact single-binary archive pin')
    g.need(all(type(v) is dict and set(v)=={'sha256','size'} and g.shape(v['sha256']) and type(v['size']) is int and 0<v['size']<=8*g.MIB for v in p['members'].values()) and sum(v['size'] for v in p['members'].values())<=12*g.MIB,'bounded exact static member pins')
    return p
def binary_pin(bundle,mode,plan):
    return pair_pin(plan)['members'][name(bundle,mode)]
def check_archive(raw,plan):
    p=pair_pin(plan)
    g.need(len(raw)==p['zip_size'] and g.sha(raw)==p['zip_sha256'],'exact live provider archive')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        g.need(len(z.infolist())==len(NAMES)==15 and set(z.namelist())==NAMES and z.testzip() is None,'exact 15 unique artifact members and CRC')
        data={}
        for x in z.infolist():
            f=p['members'][x.filename]
            g.need(not x.is_dir() and stat.S_IFMT(x.external_attr>>16) in (0,stat.S_IFREG) and not x.flag_bits&1 and x.file_size==f['size'],'exact bounded regular member')
            b=z.read(x);g.need(len(b)==f['size'] and g.sha(b)==f['sha256'],'exact member digest');data[x.filename]=b
    g.need(data['SHA256SUMS']==''.join(g.sha(data[n])+'  '+n+'\n' for n in sorted(NAMES-{'SHA256SUMS'})).encode(),'exact 14 member checksum inventory')
    m=g.unique_json(data['manifest.json']);static=g.unique_json(g.read_regular(CODE/'actual-compile-static-proof.json',g.MIB,p['independent_proof_sha256']))
    g.need(m['scope']=='compile-only; no helper or product native execution' and m['head']==HEAD and m['tree']==TREE and m['sole_parent']==PARENT and m['parent_tree']==plan['runs']['full']['tree'] and m['helper_sha256']==HELPER_SHA and m['reader_sha256']==RECEIPT_SHA and m['fixed_stack']=='ABC000 nohook production default','actual source, exact public API and stack')
    g.need(static['no_native_execution'] is True and static['artifact_id']==p['artifact_id'] and static['zip_digest']=='sha256:'+p['zip_sha256'] and static['zip_bytes']==p['zip_size'] and static['head']==HEAD and static['tree']==TREE and static['parent']==PARENT and static['parent_tree']==m['parent_tree'],'actual independent static raw proof')
    g.need(static['product_pins']==m['product_pins'] and static['members']=={n:{'sha256':g.sha(b),'bytes':len(b)} for n,b in data.items()},'independent all15 actual member proof')
    g.need(static['actual_archive_ordered21']==m['ordered_archive_members']==g.unique_json(data['core-archive-members.json']) and len(static['actual_archive_ordered21'])==21 and static['actual_built_objects']==22 and static['configured_objects']==m['compile_objects']==67 and static['configured_sources']==m['compile_sources']==64 and static['actual_verbose_compile_recipes']==22 and static['actual_verbose_link_recipes']==1,'actual raw ordered archive and object inventory proof')
    g.need(static['actual_symbol_count']==65 and static['actual_symbol_digest']==m['actual_direct_inventory_sha256']==m['predicted_new_direct_inventory_sha256']=='894296811d088a7168fdc40aeef42297e2beba8b53200ef704db41cbbed37104' and m['prior_helper_direct_inventory_sha256']=='3476265a0fce1c4f826031583fa6d7598f9c935c215a5b78c9f094a01e09aa5c' and static['direct_symbols']==m['direct_symbols']==g.unique_json(data['helper-undefined-symbols.json']) and static['repository_dependencies']==m['helper_repository_dependencies']==['tests/resident_analyzed_budgeted_retained.cpp','include/triplebit.hpp'],'actual read-only raw helper symbol/dependency proof')
    n=name(0,'off');binary=data[n]
    g.need(static['binary']==m['binary']=={'sha256':g.sha(binary),'bytes':len(binary)} and binary[:6]==b'\x7fELF\x02\x01' and binary[18:20]==b'>\x00' and static['needed_ordered']==m['dynamic_needed_ordered'] and static['rpath']==m['rpath']==[] and static['runpath']==m['runpath']==[],'exact same ELF/ordered dependencies/no search path')
    return data
def validate_pair(w,plan,bundle,materialize=False):
    directory=w/'physical-combo-artifacts';input_=w/'physical-combo-input';p=pair_pin(plan)
    g.need(input_.resolve(strict=True)==input_ and {x.name for x in input_.iterdir()}=={'artifact.zip'},'exact input root')
    raw=g.read_regular(input_/'artifact.zip',16*g.MIB,p['zip_sha256'])
    data=check_archive(raw,plan);binary=name(bundle,'off');selected={binary,'manifest.json','SHA256SUMS'}
    if materialize:
        g.need(not directory.exists() and not directory.is_symlink(),'fresh retained directory')
        directory.mkdir(mode=0o700)
        for n in selected:
            dst=directory/n;g.write_new(dst,data[n]);dst.chmod(0o500 if n==binary else 0o400)
    g.need(directory.resolve(strict=True)==directory and not directory.is_symlink() and {q.name for q in directory.iterdir()}==selected,'only exact single executable and manifests materialized')
    for n in selected:
        dst=directory/n;g.need(g.read_regular(dst,8*g.MIB,p['members'][n]['sha256'])==data[n] and dst.stat().st_mode&0o777==(0o500 if n==binary else 0o400),'exact retained binary in every arm')
    return True
def live_cutoff():
    # Exact WEN V2 actual UTC gate, strict earliest prerequisite lifetime.
    return live.require_live('finish')
def compact_run(r):
    return {k:r[k] for k in ('id','workflow_id','path','head_sha','head_branch','event','run_attempt','status','conclusion')}
def compact_jobs(j):
    return {'total_count':j['total_count'],'jobs':[{**{k:x[k] for k in ('id','name','run_id','head_sha','status','conclusion')},'steps':[{k:s[k] for k in ('name','status','conclusion','number')} for s in x['steps']]} for x in j['jobs']]}
def compact_commit(c):
    return {'sha':c['sha'],'tree':{'sha':c['tree']['sha']},'parents':[{'sha':x['sha']} for x in c['parents']]}
def compact_artifacts(a):
    g.need(a['total_count']==len(a['artifacts'])==len({x['id'] for x in a['artifacts']}),'exact provider artifact page')
    return sorted([{**{k:x[k] for k in ('id','name','size_in_bytes','digest','expired','expires_at')},'workflow_run':{k:x['workflow_run'][k] for k in ('id','head_sha','head_branch')}} for x in a['artifacts']],key=lambda x:x['id'])
def verify_provider(packet,plan):
    live_cutoff()
    model=g.unique_json(g.read_regular(CODE/'source-jobs.json',g.MIB,plan['source_jobs_sha256']))
    artifacts=g.unique_json(g.read_regular(CODE/'source-artifacts.json',g.MIB,plan['source_artifacts_sha256']))
    g.need(set(packet)==set(plan['runs'])|{'artifacts','ci'},'exact retained provider inventory')
    ci=packet['ci'];g.need(set(ci)=={'run_id','run_attempt','head_sha','job'} and ci['job'] in plan['job_bundles'] and ci['run_attempt']=='1' and g.shape(ci['head_sha'],40) and type(ci['run_id']) is str and ci['run_id'].isdigit() and int(ci['run_id'])>0,'same first exact isolated group context')
    for key,pin in plan['runs'].items():
        row=packet[key];g.need(set(row)=={'run','jobs','commit'},'exact provider record roles')
        r,j,c=(row[k] for k in ('run','jobs','commit'))
        g.need(r=={'id':pin['run'],'workflow_id':pin['workflow'],'path':pin['path'],'head_sha':pin['head'],'head_branch':pin['branch'],'event':'push','run_attempt':1,'status':'completed','conclusion':'success'},'exact actual first complete '+key)
        g.need(c=={'sha':pin['head'],'tree':{'sha':pin['tree']},'parents':[{'sha':pin['parent']}]},'exact actual lineage')
        want={x['name']:x for x in model[str(pin['run'])]}
        g.need(j['total_count']==len(j['jobs'])==len(want) and {x['name'] for x in j['jobs']}==set(want),'exact job inventory')
        for x in j['jobs']:
            v=want[x['name']]
            g.need(x['id']==v['id'] and x['run_id']==pin['run'] and x['head_sha']==pin['head'] and x['status']==v['status']=='completed' and x['conclusion']==v['conclusion']=='success' and [[s['name'],s['status'],s['conclusion'],s['number']] for s in x['steps']]==v['steps'],'exact complete named steps')
    g.need(set(packet['artifacts'])==set(plan['runs']) and packet['artifacts']=={k:artifacts[k] for k in plan['runs']},'exact unexpired focused/full/build/kernel artifact inventory')
    for name,sha in plan['ordinary_proofs'].items():g.read_regular(CODE/name,g.MIB,sha)
    a=g.unique_json(g.read_regular(CODE/'actual-focused-proof.json',g.MIB,plan['ordinary_proofs']['actual-focused-proof.json']))
    focused={x['id']:x for x in packet['artifacts']['focused']}
    g.need(len(a)==5 and {x['artifact'] for x in a}==set(focused) and all(x['digest']==focused[x['artifact']]['digest'] and x['canonical_A22_B35_C13'] is True and len(x['actual_resident_receipts'])==5 and 'RESIDENT_ANALYZED_BUDGETED PASS' in x['actual_resident_receipts'] and x['registry']==78 and x['objects']==66 and x['same_canonical_reader'] is True and x['cap']>=4 and len(x['actual_native_names'])==(8 if 'sanitizer' in x['mode'] else 4) and x['actual_compiles']==(29 if 'sanitizer' in x['mode'] else 25) and x['actual_links']==len(x['actual_native_names']) for x in a),'actual independent focused receipts all five')
    full={x['id']:x for x in packet['artifacts']['full']}
    seen_full=[];modes=[]
    for filename in ('actual-full-max-san-proof.json','actual-full-default-proof.json'):
        a=g.unique_json(g.read_regular(CODE/filename,g.MIB,plan['ordinary_proofs'][filename]))
        for v in a:
            seen_full.append(v['artifact']);modes.extend(m['mode'] for m in v['modes'])
            g.need(v['artifact'] in full and v['digest']==full[v['artifact']]['digest'] and all(m['canonical_A22_B35_C13'] is True and len(m['actual_resident_receipts'])==5 and 'RESIDENT_ANALYZED_BUDGETED PASS' in m['actual_resident_receipts'] and m['registry']==78 and m['abi_objects']==66 and m['core_source_unchanged']==21 and m['cap']>=4 and m['actual_compiles']==(35 if m['mode']=='sanitize' else 57) and m['actual_links']==(13 if m['mode']=='sanitize' else 33) and len(m['native_names'])==(13 if m['mode']=='sanitize' else 78) for m in v['modes']),'independent actual full receipts')
            if [m['mode'] for m in v['modes']]==['sanitize']:
                m=v['modes'][0];g.need(m['driver_links']==13 and m['stock_native_invocations']==15 and m['stock_compiles']==36,'actual scoped and stock sanitizer')
            else:g.need(len(v['modes'])==2 and v['cross_each_direction']==877 and all(m['maintenance'] is True for m in v['modes']),'actual paired maintenance and cross compatibility')
    g.need(len(seen_full)==3 and set(seen_full)=={x['id'] for x in packet['artifacts']['full']} and sorted(modes)==['b1','combo','off','on','sanitize'],'all actual independent full modes')
    q=pair_pin(plan);static=g.unique_json(g.read_regular(CODE/'actual-compile-static-proof.json',g.MIB,q['independent_proof_sha256']))
    g.need(static['no_native_execution'] is True and static['head']==HEAD and static['tree']==TREE and static['binary']=={'bytes':2800360,'sha256':'52b612a83e5ceec179f271b820fa55519eec4438b5b2300b42c59e3566dee41d'},'independent verified one binary')
    return True
def main():
    import argparse,os
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',required=True);ap.add_argument('--metadata',required=True);ap.add_argument('--zip',required=True);ap.add_argument('--kernel-zip',required=True);a=ap.parse_args()
    w=pathlib.Path(a.workspace);meta=pathlib.Path(a.metadata)
    g.need(w.resolve(strict=True)==w and w.is_dir(),'fresh exact workspace')
    plan=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB))
    ci={'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'head_sha':os.environ.get('GITHUB_SHA'),'job':os.environ.get('GITHUB_JOB')}
    def load(n):return g.unique_json(g.read_regular(meta/(n+'.json'),g.MIB))
    packet={k:{'run':compact_run(load(k+'-run')),'jobs':compact_jobs(load(k+'-jobs')),'commit':compact_commit(load(k+'-commit'))} for k in plan['runs']}
    packet.update({'artifacts':{k:compact_artifacts(load(k+'-artifacts')) for k in plan['runs']},'ci':ci})
    g.need(verify_provider(packet,plan) is True and verify_kernel_qualification(a.kernel_zip) is True,'actual full source and kernel gate admission')
    raw=g.read_regular(pathlib.Path(a.zip),16*g.MIB,plan['pair']['zip_sha256'])
    check_archive(raw,plan)
    source=w/'physical-combo-input';proof=w/'physical-combo-provider'
    g.need(not source.exists() and not proof.exists() and not source.is_symlink() and not proof.is_symlink(),'fresh provider inputs')
    source.mkdir(mode=0o700);proof.mkdir(mode=0o700)
    g.write_new(source/'artifact.zip',raw);(source/'artifact.zip').chmod(0o400)
    q=kernel_pins();kernel_raw=g.read_regular(pathlib.Path(a.kernel_zip),g.MIB,q['zip_sha256'])
    g.write_new(proof/'kernel-qualification.zip',kernel_raw);(proof/'kernel-qualification.zip').chmod(0o400)
    data=g.canon(packet)+b'\n';g.write_new(proof/'provider.json',data);(proof/'provider.json').chmod(0o400)
    g.need(g.read_regular(proof/'provider.json',8*g.MIB,g.sha(data))==data and verify_kernel_qualification(proof/'kernel-qualification.zip') is True,'exact retained actual admission')
    print(g.sha(data),flush=True)
if __name__=='__main__':main()
