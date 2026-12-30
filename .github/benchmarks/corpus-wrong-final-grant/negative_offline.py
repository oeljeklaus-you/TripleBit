"""Independent pure raw observation audit of a completed actual qualification.
Requires externally authenticated actual artifact ZIP SHA and CI identity.
No child/helper execution or file extraction.
"""
import sys
sys.path.insert(1,'/bench-code')
import argparse,io,zipfile,stat,pathlib,math
import recovery_guard as g
import negative_guard as h
import negative_observer as oracle
import trace_prework_guard as old
import kernel_exit_observer as old_oracle
import prework_probe as old_probe
import observe_prework_probe as old_obs
import benign_probe as normal
import negative_provider as provider
import negative_controller as controller
import live_expiry as live
import negative_expiry as expiry

def exact_outer_shape(r,ci):
    g.need(type(r) is dict and set(r)=={'kind','ci','negative','actual_returncode','launcher_elapsed_s','original_same_job_observed_sha256','provider_sha256','prior_v5_provider_sha256','prior_actual_prefork_refusals','actual_fixed_wrong_final_grant_refused','valid_G_written','negative_handshake_qualified','product_native_executed','real_corpus_used','performance_claim','whole_workspace_bytes','approval_sha256','outer_launch_sha256','outer_return_sha256','child_finish_sha256','validated_sha256','expiry_outer_launch','expiry_outer_return','expiry_finish','expiry_chain','expiry_chain_sha256','expiry_file_sha256'} and r['kind']=='fixed-synthetic-corpus-negative-observed-v1' and r['ci']==ci and type(r['actual_returncode']) is int and r['actual_returncode']==0 and r['actual_fixed_wrong_final_grant_refused'] is True and r['valid_G_written'] is False and type(r['launcher_elapsed_s']) in (int,float) and math.isfinite(r['launcher_elapsed_s']) and 0<r['launcher_elapsed_s']<g.DEADLINE and type(r['prior_actual_prefork_refusals']) is int and r['prior_actual_prefork_refusals']==3 and all(r[k] is False for k in ('negative_handshake_qualified','product_native_executed','real_corpus_used','performance_claim')) and type(r['whole_workspace_bytes']) is int and 0<=r['whole_workspace_bytes']<=g.SCRATCH_MAX,'exact outer normal return schema and bounds')
    g.need(all(g.shape(r[k]) for k in ('original_same_job_observed_sha256','provider_sha256','prior_v5_provider_sha256','approval_sha256','outer_launch_sha256','outer_return_sha256','child_finish_sha256','validated_sha256','expiry_chain_sha256')),'exact digest shape for all outer evidence')
    return True
def verify(raw,digest,ci):
    g.need(0<len(raw)<=8*g.MIB and g.sha(raw)==digest,'actual independent provider ZIP digest')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();g.need(0<len(infos)<=100 and len(infos)==len(set(z.namelist())) and z.testzip() is None,'bounded exact unique ZIP CRC')
        files={}
        for i in infos:
            name=i.filename;path=pathlib.PurePosixPath(name)
            g.need(not path.is_absolute() and '..' not in path.parts and not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and not i.flag_bits&1 and 0<=i.file_size<=g.MIB,'safe bounded raw receipt member')
            files[name]=z.read(i)
    required={n for n,_ in expiry.PRE}|{expiry.FINAL[0],'corpus-provider-sha.txt','corpus-provider.json','kernel-qualification.zip','negative-provider-sha.txt','negative-prior/positive.zip','negative-prior/provider.json','negative-controller-normal-return.json','negative-final-binding-sha.txt','prework-probe-observed.json','prework-observer-normal-return.json'}
    required|={'prework-probe-proof/'+n for n in ('approval.json','attempt-once.json')}
    required|={'prework-probe-run1/'+n for n in ('completion.json','gate-status.partial','native.stderr','native.stdout','probe-verification.json','terminal.json')}
    required|={'negative-probe-proof/'+n for n in ('approval.json','attempt-once.json','launch-expiry.json','finish-expiry.json')}
    required|={'negative-probe-run1/'+n for n in ('completion.json','gate-status.partial','native.stderr','native.stdout','negative-intent.json','probe-verification.json','terminal.json')}
    required|={'negative-admission/'+n for n in ('launcher-return.json','launcher.stderr','launcher.stdout','observed.json','outer-launch-expiry.json','validated-expiry.json')}
    g.need(len(required)==50 and set(files)=={'corpus-bounded/'+n for n in required}|{'corpus-original-meta/verification.json'},'exact 51-member successful negative archive; no excess or missing member')
    g.need(g.sha(files['corpus-original-meta/verification.json'])=='9aa6d75b945f8bad40c9e4f1c79f211540a4ae437d4fb66592acfa2a95ff5624','exact original compiler-only provider proof bytes')
    def get(suffix):return files['corpus-bounded/'+suffix]
    def j(s):return g.unique_json(get(s))
    pr=j('negative-admission/observed.json');g.need(exact_outer_shape(pr,ci) and get('negative-admission/observed.json')==expiry.canonical(pr),'strict canonical actual outer result');g.need(get('negative-controller-normal-return.json')==get('negative-admission/observed.json') and pr['kind']=='fixed-synthetic-corpus-negative-observed-v1' and pr['ci']==ci and pr['actual_returncode']==0 and pr['actual_fixed_wrong_final_grant_refused'] is True and pr['valid_G_written'] is False and pr['prior_actual_prefork_refusals']==3 and pr['negative_handshake_qualified'] is False and pr['product_native_executed'] is False and pr['real_corpus_used'] is False and pr['performance_claim'] is False,'actual controller normal return matches independent observed file; narrow scope only')
    # Original prior externally authenticated immutable raw witness plus same-job original actual.
    provider_raw=get('corpus-provider.json');g.need(g.sha(provider_raw)==pr['provider_sha256']==get('corpus-provider-sha.txt').decode().strip(),'exact actual same-job provider proof')
    proof=provider.base.verify_compact_proof(provider_raw)
    k=get('kernel-qualification.zip');g.need(provider.base.verify_kernel_qualification_bytes(k),'exact prior original raw ZIP independently reparsed and verified')
    ob=get('prework-probe-observed.json');g.need(ob==get('prework-observer-normal-return.json') and g.sha(ob)==pr['original_same_job_observed_sha256'],'actual same-job original normal-return evidence')
    x=g.unique_json(ob);g.need(x['ci']==ci and x['returncode']==0 and x['kernel_exit_stop_observed'] is True,'same live original job')
    prefix='prework-probe-run1/'
    t=get(prefix+'terminal.json');d=g.unique_json(t);m=get(prefix+'completion.json');stdout=get(prefix+'native.stdout');stderr=get(prefix+'native.stderr');status=get(prefix+'gate-status.partial');rv=get(prefix+'probe-verification.json')
    g.need(g.sha(t)==x['terminal_sha256'] and g.sha(m)==x['completion_candidate_sha256'] and g.sha(rv)==x['verification_sha256']==x['stdout_sha256'] and g.sha(get('prework-probe-proof/approval.json'))==x['approval_sha256'] and g.sha(get('prework-probe-proof/attempt-once.json'))==x['attempt_sha256'],'exact actual original raw receipt hashes')
    old_a=get('prework-probe-proof/approval.json');old_attempt=get('prework-probe-proof/attempt-once.json')
    launcher='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1';observer='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
    original_app=old_probe.approval_schema(old_a,g.sha(old_a),launcher)
    g.need(original_app['ci']==ci and old_attempt==expiry.canonical({'kind':'benign-prework-attempt-once-v1','approval_sha256':g.sha(old_a),'prework_guard_sha256':old_probe.PREWORK_SHA,'launcher_sha256':launcher}),'exact original same-job approval and attempt')
    original_v=old_probe.validate_completion({**d,'final_event':'PASS'},t,m,stdout,stderr,status,original_app,x['elapsed_s'])
    original_v.update({'approval_sha256':g.sha(old_a),'prework_guard_sha256':old_probe.PREWORK_SHA,'launcher_sha256':launcher,'attempt_sha256':g.sha(old_attempt),'ci':ci})
    g.need(rv==expiry.canonical(original_v) and ob==expiry.canonical(old_obs.observation(original_v,rv,launcher,observer,ci,x['elapsed_s'])) and old_oracle.verify(d,stdout,stderr,status),'actual unmodified original same-job normal return and kernel-stop proof')
    nr=get('negative-prior/provider.json');v5=provider.verify_prior_bytes(nr,get('negative-prior/positive.zip'))
    g.need(g.sha(nr)==pr['prior_v5_provider_sha256']==get('negative-provider-sha.txt').decode().strip(),'exact actual previous V5 positive and three independent pre-fork refusals retained, no current native generic negative claim')
    a=get('negative-probe-proof/approval.json');app=g.unique_json(a);ap=g.sha(a)
    g.need(a==expiry.canonical(app) and app['ci']==ci and app['scope']==h.NEG_SCOPE and app['one_attempt'] is True and app['real_corpus_used'] is False and app['negative_handshake_qualified'] is False and app['provider_sha256']==pr['provider_sha256'] and app['original_same_job_observed_sha256']==pr['original_same_job_observed_sha256'] and app['prior_v5_provider_sha256']==pr['prior_v5_provider_sha256'] and app['binary']['sha256']==provider.base.BIN_SHA and app['binary']['size']==provider.base.BIN_SIZE and pr['approval_sha256']==ap,'exact one fixed negative synthetic approval')
    g.need(type(app) is dict and set(app)=={'kind','authorization_ref','one_attempt','scope','explicit_root_review','ci','source_set_sha256','provider_sha256','original_same_job_observed_sha256','prior_v5_provider_sha256','binary','argv','protocol','limits','allocator','valid_G_written','negative_handshake_qualified','real_corpus_used','expiry_chain','expiry_chain_sha256','expiry_file_sha256'} and app['kind']=='fixed-synthetic-corpus-negative-approval-v1','exact full canonical approval schema')
    binary=app['binary'];g.need(type(binary) is dict and set(binary)=={'path','sha256','size','dev','ino','elf_interp'} and binary['path']=='/bench/corpus-benign-input/benign_input' and binary['elf_interp']=='/lib64/ld-linux-x86-64.so.2' and type(binary['dev']) is int and binary['dev']>=0 and type(binary['ino']) is int and binary['ino']>0 and type(binary['size']) is int,'exact fixed helper path, pinned loader and actual inode identity')
    set_sha=g.sha(g.read_regular(provider.CODE/'reviewed-files.sha256',g.MIB))
    g.need(app['source_set_sha256']==set_sha and app['authorization_ref']=='one-fixed-harmless-sealed-fd198-wrong-final-grant-X-v1' and app['valid_G_written'] is False and app['protocol']==h.NEG_PROTOCOL and app['explicit_root_review'] is True and app['limits']==normal.LIMITS and app['allocator']=='single-arena' and app['argv']==['/bench/corpus-benign-input/benign_input'],'exact reviewed fixed new source set, caps and scope')
    computed=expiry.pure_chain(get);prior=expiry.bind_chain(app,computed)
    g.need(all(pr[k]==app[k] for k in computed),'actual result binds prelaunch expiry chain and canonical file hashes')
    controller.verify_provider_order(proof,v5,computed)
    prefix='negative-probe-proof/'
    attempt=get(prefix+'attempt-once.json');at=g.unique_json(attempt)
    launch=get(prefix+'launch-expiry.json');la=g.unique_json(launch)
    finish=get(prefix+'finish-expiry.json');fi=g.unique_json(finish)
    g.need(attempt==expiry.canonical({'kind':'fixed-negative-attempt-once-v1','approval_sha256':ap,'ci':ci,'expiry_admission':at['expiry_admission']}) and launch==expiry.canonical({'kind':'fixed-negative-launch-expiry-v1','attempt_sha256':g.sha(attempt),'ci':ci,'expiry_launch':la['expiry_launch']}),'actual canonical consumed-once and child pre-guard UTC')
    prefix='negative-probe-run1/'
    tb=get(prefix+'terminal.json');disk=g.unique_json(tb);mb=get(prefix+'completion.json');streams=[get(prefix+n) for n in ('native.stdout','native.stderr','gate-status.partial')]
    ret_raw=get('negative-admission/launcher-return.json');ret=g.unique_json(ret_raw);vr=get(prefix+'probe-verification.json');actual_stdout=get('negative-admission/launcher.stdout');actual_stderr=get('negative-admission/launcher.stderr')
    g.need(actual_stdout==vr and actual_stderr==b'' and type(ret['returncode']) is int and ret['returncode']==0 and ret['stdout_sha256']==g.sha(vr) and ret['stderr_sha256']==g.sha(b'') and ret['elapsed_s']==pr['launcher_elapsed_s'],'actual independently observed normal launcher return')
    g.need(h.validate_completion({**disk,'final_event':h.NEG_RESULT},tb,mb,*streams,ret['elapsed_s'])==disk and disk['positive_exec']['actual_exe']==[app['binary']['dev'],app['binary']['ino']],'actual independent FD198/R/close/X and parent EOF available, kernel-stop raw typed2 proof')
    g.need(pr['whole_workspace_bytes']+disk['corpus_capability']['charged_bytes']<=g.SCRATCH_MAX and pr['whole_workspace_bytes']+disk['scratch_peak']<=g.SCRATCH_MAX,'exact aggregate scratch bound')
    intent=get(prefix+'negative-intent.json');g.need(intent==expiry.canonical(disk['negative_intent']) and g.sha(intent)==disk['negative_intent_sha256'],'actual persisted immutable pre-X intent')
    v=g.unique_json(vr);g.need(type(v) is dict and set(v)=={'kind','final_event','ci','approval_sha256','attempt_sha256','launch_sha256','expiry_chain_sha256','expiry_child_admission','expiry_child_launch','expiry_child_finish','terminal_sha256','completion_candidate_sha256','corpus_evidence_sha256','kernel_evidence_sha256','actual_fd198_read_close_x_eof_available','actual_fixed_wrong_final_grant_refused','valid_G_written','negative_handshake_qualified','real_corpus_used','product_native_executed','performance_claim'} and v['final_event']==h.NEG_RESULT and v['ci']==ci and all(v[k] is False for k in ('negative_handshake_qualified','real_corpus_used','product_native_executed','performance_claim')),'exact canonical negative verification schema');g.need(v==pr['negative'] and vr==expiry.canonical(v) and v['kind']=='fixed-synthetic-corpus-negative-verification-v1' and v['terminal_sha256']==g.sha(tb) and v['completion_candidate_sha256']==g.sha(mb) and v['approval_sha256']==ap and v['attempt_sha256']==g.sha(attempt) and v['launch_sha256']==g.sha(launch) and v['expiry_chain_sha256']==app['expiry_chain_sha256'] and v['expiry_child_admission']==at['expiry_admission'] and v['expiry_child_launch']==la['expiry_launch'] and v['expiry_child_finish']==fi['expiry_finish'] and v['corpus_evidence_sha256']==g.sha(g.canon(disk['corpus_capability'])) and v['kernel_evidence_sha256']==g.sha(g.canon([disk[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])) and v['actual_fd198_read_close_x_eof_available'] is True and v['actual_fixed_wrong_final_grant_refused'] is True and v['valid_G_written'] is False and v['negative_handshake_qualified'] is False,'exact raw receipt hashes including new capability and actual child expiry')
    g.need(finish==expiry.canonical({'kind':'fixed-negative-finish-expiry-v1','approval_sha256':ap,'attempt_sha256':g.sha(attempt),'launch_sha256':g.sha(launch),'ci':ci,'verification_sha256':g.sha(vr),'expiry_finish':fi['expiry_finish']}),'exact canonical child finish binds attempt/launch/result')
    outer_launch=get('negative-admission/outer-launch-expiry.json');ol=g.unique_json(outer_launch)
    validated=get('negative-admission/validated-expiry.json');va=g.unique_json(validated)
    g.need(outer_launch==expiry.canonical({'kind':'fixed-negative-outer-launch-v1','approval_sha256':ap,'ci':ci,'expiry_launch':pr['expiry_outer_launch']}) and ret_raw==expiry.canonical({'kind':'fixed-negative-outer-return-v1','approval_sha256':ap,'outer_launch_sha256':g.sha(outer_launch),'ci':ci,'returncode':0,'elapsed_s':pr['launcher_elapsed_s'],'stdout_sha256':g.sha(vr),'stderr_sha256':g.sha(b''),'expiry_return':pr['expiry_outer_return']}) and validated==expiry.canonical({'kind':'fixed-negative-validated-v1','approval_sha256':ap,'outer_return_sha256':g.sha(ret_raw),'child_finish_sha256':g.sha(finish),'ci':ci,'expiry_validated':pr['expiry_finish']}),'actual canonical outer launch, normal return and independent validated expiry')
    g.need(pr['outer_launch_sha256']==g.sha(outer_launch) and pr['outer_return_sha256']==g.sha(ret_raw) and pr['child_finish_sha256']==g.sha(finish) and pr['validated_sha256']==g.sha(validated),'actual immutable outer and child binding')
    final=get('expiry-final-shell.json');fe=g.unique_json(final)
    g.need(final==expiry.canonical(fe) and get('negative-final-binding-sha.txt')==(g.sha(get('negative-admission/observed.json'))+'\n').encode(),'actual final shell UTC and verified normal result hash')
    expiry.ordered(prior,[('arm',ol['expiry_launch']),('arm',at['expiry_admission']),('arm',la['expiry_launch']),('finish',fi['expiry_finish']),('finish',ret['expiry_return']),('finish',va['expiry_validated']),('finish',fe)])
    return {'kind':'independent-fixed-synthetic-wrong-final-grant-actual-audit-v1','ci':ci,'zip_sha256':digest,'actual_fixed_wrong_final_grant_refused':True,'actual_native_exitcode':2,'valid_G_written':False,'prior_actual_v5_positive':True,'prior_actual_prefork_refusals':3,'actual_page_size':disk['corpus_capability']['page_size'],'actual_blocks':disk['corpus_capability']['sealed']['blocks'],'actual_charge_bytes':disk['corpus_capability']['charged_bytes'],'negative_handshake_qualified':False,'real_corpus_access_qualified':False,'product_native_executed':False,'performance_claim':False}
def main():
    a=argparse.ArgumentParser();a.add_argument('--zip',required=True);a.add_argument('--sha256',required=True);a.add_argument('--head',required=True);a.add_argument('--run',required=True);q=a.parse_args()
    ci={'head_sha':q.head,'run_id':q.run,'run_attempt':'1','job':'corpus-input-benign-qualify'}
    print(g.canon(verify(g.read_regular(pathlib.Path(q.zip),8*g.MIB,q.sha256),q.sha256,ci)).decode())
if __name__=='__main__':main()
