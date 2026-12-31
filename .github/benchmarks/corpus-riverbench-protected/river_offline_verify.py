"""Independent pure raw observation audit of a completed actual qualification.
Requires externally authenticated actual artifact ZIP SHA and CI identity.
No child/helper execution or file extraction.
"""
import argparse,io,zipfile,stat,pathlib,math,subprocess,sys,base64,json
import recovery_guard as g
import river_corpus_guard as h
import river_corpus_observer as oracle
import trace_prework_guard as old
import kernel_exit_observer as old_oracle
import river_reference_binding as transport
import benign_probe as normal
import corpus_provider as provider
import arm_authority as arm
import river_timed_static_identity as static_identity
import timed_batch_receipt as timed_batch
import expiry_chain as expiry
import historical_external_review as external
CODE=pathlib.Path(__file__).resolve().parent

def exact_outer_shape(r,ci):
    g.need(type(r) is dict and set(r)=={'kind','ci','positive','arm_coordinate','actual_returncode','launcher_elapsed_s','original_same_job_observed_sha256','provider_sha256','transport_receipt_sha256','typed_reference_sha256','prior_actual_prefork_refusals','negative_handshake_qualified','product_native_executed','real_corpus_database_qualified','fixed_real_corpus_db_scope','performance_claim','whole_workspace_bytes','approval_sha256','outer_launch_sha256','outer_return_sha256','child_finish_sha256','validated_sha256','expiry_outer_launch','expiry_outer_return','expiry_finish','expiry_chain','expiry_chain_sha256','expiry_file_sha256'} and r['kind']=='fixed-riverbench-typed-arm-observed-v1' and r['fixed_real_corpus_db_scope'] is True and r['ci']==ci and type(r['actual_returncode']) is int and r['actual_returncode']==0 and type(r['launcher_elapsed_s']) in (int,float) and math.isfinite(r['launcher_elapsed_s']) and 0<r['launcher_elapsed_s']<g.DEADLINE and type(r['prior_actual_prefork_refusals']) is int and r['prior_actual_prefork_refusals']==3 and r['negative_handshake_qualified'] is False and r['product_native_executed'] is True and r['real_corpus_database_qualified'] is True and r['performance_claim'] is False and type(r['whole_workspace_bytes']) is int and 0<=r['whole_workspace_bytes']<=g.SCRATCH_MAX,'exact outer normal return schema and bounds')
    g.need(all(g.shape(r[k]) for k in ('original_same_job_observed_sha256','provider_sha256','transport_receipt_sha256','typed_reference_sha256','approval_sha256','outer_launch_sha256','outer_return_sha256','child_finish_sha256','validated_sha256','expiry_chain_sha256')),'exact digest shape for all outer evidence')
    return True
def required_receipts():
    names={n for n,_ in expiry.PRE}|{expiry.FINAL[0],'fixed-arm-coordinate.json','batch-intent.json','renewed-input-provider.json','corpus-provider-sha.txt','corpus-provider.json','real-transport/transport-receipt.json','real-transport/opaque-owner.json','corpus-controller-normal-return.json','corpus-final-binding-sha.txt','prework-probe-observed.json','prework-observer-normal-return.json',external.NAME}
    names|={'prework-probe-proof/'+n for n in ('approval.json','attempt-once.json')}
    names|={'prework-probe-run1/'+n for n in ('completion.json','gate-status.partial','native.stderr','native.stdout','probe-verification.json','terminal.json')}
    names|={'corpus-probe-proof/'+n for n in ('approval.json','attempt-once.json','launch-expiry.json','finish-expiry.json')}
    names|={'corpus-probe-run1/'+n for n in ('completion.json','gate-status.partial','native.stderr','native.stdout','probe-verification.json','terminal.json')}
    names|={'corpus-admission/'+n for n in ('launcher-return.json','launcher.stderr','launcher.stdout','observed.json','outer-launch-expiry.json','validated-expiry.json')}
    return names
def verify_files(files,ci,coord,provider_root):
    g.need(type(files) is dict and set(files)==required_receipts() and all(type(b) is bytes and len(b)<=g.MIB for b in files.values()),'exact bounded arm raw receipt inventory, no corpus or binary payload')
    def get(n):return files[n]
    def j(n):return g.unique_json(get(n))
    context=external.require_authenticated_review()
    g.need(get(external.NAME)==context['raw'] and ci==context['record']['ci'] and coord['runtime_source_sha256']==context['sha256'],'exact independently bound shared actual runtime source receipt')
    pr=j('corpus-admission/observed.json');g.need(exact_outer_shape(pr,ci) and get('corpus-admission/observed.json')==expiry.canonical(pr),'strict canonical actual outer result');g.need(get('corpus-controller-normal-return.json')==get('corpus-admission/observed.json') and pr['kind']=='fixed-riverbench-typed-arm-observed-v1' and pr['ci']==ci and pr['actual_returncode']==0 and pr['prior_actual_prefork_refusals']==3 and pr['negative_handshake_qualified'] is False and pr['product_native_executed'] is True and pr['real_corpus_database_qualified'] is True and pr['performance_claim'] is False,'actual controller normal return matches independent observed file; narrow scope only')
    # Original prior externally authenticated immutable raw witness plus same-job original actual.
    provider_raw=get('corpus-provider.json');g.need(g.sha(provider_raw)==pr['provider_sha256']==get('corpus-provider-sha.txt').decode().strip(),'exact actual same-job provider proof')
    proof=provider.verify_compact_proof(provider_raw)
    g.need(proof['runtime_source_sha256']==context['sha256'],'exact provider binds actual runtime source')
    raw_files,pairfiles,renewed=provider.verify_artifacts(pathlib.Path(provider_root))
    g.need(renewed==proof['renewed'],'exact current renewed raw qualification independent reverified')
    g.need(g.sha(get('renewed-input-provider.json'))=='0cb18303d5a7a1eb27995a68885c6b67f4efa9e9a36fdb4a6eedf5b8271c2b15','exact actual renewed static provider receipt')
    # Current same-arm raw renewed observer is independently checked using the exact
    # reviewed launcher source; no inference from disk marker or historical original.
    old_names={n for n in files if n.startswith('prework-probe-proof/') or n.startswith('prework-probe-run1/')}|{'prework-probe-observed.json','prework-observer-normal-return.json'}
    packet={'ci':ci,'files':{n:base64.b64encode(files[n]).decode() for n in old_names}}
    z=subprocess.run([sys.executable,'-B',str(provider.RENEWED/'verify_samearm_raw.py')],cwd=provider.RENEWED,input=g.canon(packet),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120,check=True)
    g.need(z.stderr==b'' and g.unique_json(z.stdout)==j('prework-probe-observed.json') and g.sha(get('prework-probe-observed.json'))==pr['original_same_job_observed_sha256'],'exact observed current renewed same-arm normal0')
    nr=get('real-transport/transport-receipt.json');n=g.unique_json(nr)
    g.need(nr==expiry.canonical(n) and g.sha(nr)==pr['transport_receipt_sha256'] and transport.validate_host_transport(n,ci)==n,'exact actual host transport receipt with opaque data excluded from archive')
    bound=transport.validate_reference(n['reference']);g.need(g.sha(transport.canonical(bound))==n['reference_sha256']==pr['typed_reference_sha256'],'exact actual host typed reference and outer source binding')
    provider.verify_owner_receipt(get('real-transport/opaque-owner.json'),n,ci)
    a=get('corpus-probe-proof/approval.json');app=g.unique_json(a);ap=g.sha(a)
    c=g.unique_json(get('fixed-arm-coordinate.json'));g.need(get('fixed-arm-coordinate.json')==expiry.canonical(c) and c==coord==pr['arm_coordinate']==app['arm_coordinate'] and arm.verify(c,ci,app['source_set_sha256'],app['provider_sha256'],app['transport_receipt_sha256'],app['typed_reference_sha256'],context['sha256'],g.sha(get('batch-intent.json')),coord['index'])==c,'exact independently expected host coordinate, approval and external arm return')
    g.need(type(c['wire_mode']) is int and c['wire_mode']==0,'exact ordinary raw receipt wire mode')
    mode=0;g.need(c['role'] in timed_batch.ORDER and type(c['index']) is int and c['role']==timed_batch.ORDER[c['index']],'exact fixed timed role');pin=static_identity.pins(g.read_regular(CODE/'RIVER-TIMED-STATIC-PINS.json',g.MIB,static_identity.PIN_SHA))['roles'][c['role'].removeprefix('riverbench-')]['binary']
    g.need(a==expiry.canonical(app) and app['ci']==ci and app['fixed_real_corpus_db_scope'] is True and app['scope']==h.SCOPE and app['one_attempt'] is True and app['real_corpus_database_qualified'] is False and app['negative_handshake_qualified'] is False and app['provider_sha256']==pr['provider_sha256'] and app['original_same_job_observed_sha256']==pr['original_same_job_observed_sha256'] and app['transport_receipt_sha256']==pr['transport_receipt_sha256'] and app['typed_reference_sha256']==pr['typed_reference_sha256'] and app['binary']['sha256']==pin['sha256'] and app['binary']['size']==pin['bytes'] and pr['approval_sha256']==ap,'exact one positive synthetic approval')
    g.need(type(app) is dict and set(app)=={'kind','authorization_ref','one_attempt','scope','explicit_root_review','ci','source_set_sha256','provider_sha256','original_same_job_observed_sha256','transport_receipt_sha256','typed_reference_sha256','binary','arm_coordinate','argv','protocol','limits','allocator','negative_handshake_qualified','real_corpus_database_qualified','fixed_real_corpus_db_scope','expiry_chain','expiry_chain_sha256','expiry_file_sha256'} and app['kind']=='fixed-riverbench-typed-capability-approval-v1','exact full canonical approval schema')
    binary=app['binary'];g.need(type(binary) is dict and set(binary)=={'path','sha256','size','dev','ino','elf_interp'} and binary['path']=='/bench/fixed-db-input/riverbench-typed-read' and binary['elf_interp']=='/lib64/ld-linux-x86-64.so.2' and type(binary['dev']) is int and binary['dev']>=0 and type(binary['ino']) is int and binary['ino']>0 and type(binary['size']) is int,'exact fixed helper path, pinned loader and actual inode identity')
    set_sha=g.sha(g.read_regular(provider.CODE/'reviewed-files.sha256',g.MIB))
    g.need(app['source_set_sha256']==set_sha and app['authorization_ref']=='one-fixed-riverbench-historical-timed-arm-v1' and app['protocol']==h.PREWORK_PROTOCOL and app['explicit_root_review'] is True and app['limits']==normal.LIMITS and app['allocator']=='single-arena' and app['argv']==['/bench/fixed-db-input/riverbench-typed-read'],'exact reviewed fixed new source set, caps and scope')
    computed=expiry.pure_chain(get);prior=expiry.bind_chain(app,computed)
    g.need(all(pr[k]==app[k] for k in computed),'actual result binds prelaunch expiry chain and canonical file hashes')
    records=computed['expiry_chain']
    expiry.ordered(expiry.epoch('batch',records[expiry.index('expiry-host-before-off-static-zip.json')]),[('batch',proof['expiry_before']),('batch',proof['expiry_after']),('batch',records[expiry.index('expiry-host-after-provider.json')])])
    expiry.ordered(expiry.epoch('batch',records[expiry.index('expiry-host-before-transport.json')]),[('batch',n['expiry_before']),('batch',n['expiry_after']),('batch',records[expiry.index('expiry-host-after-transport.json')])])
    prefix='corpus-probe-proof/'
    attempt=get(prefix+'attempt-once.json');at=g.unique_json(attempt)
    launch=get(prefix+'launch-expiry.json');la=g.unique_json(launch)
    finish=get(prefix+'finish-expiry.json');fi=g.unique_json(finish)
    g.need(attempt==expiry.canonical({'kind':'fixed-corpus-attempt-once-v2','approval_sha256':ap,'ci':ci,'expiry_admission':at['expiry_admission']}) and launch==expiry.canonical({'kind':'fixed-corpus-launch-expiry-v2','attempt_sha256':g.sha(attempt),'ci':ci,'expiry_launch':la['expiry_launch']}),'actual canonical consumed-once and child pre-guard UTC')
    prefix='corpus-probe-run1/'
    tb=get(prefix+'terminal.json');disk=g.unique_json(tb);mb=get(prefix+'completion.json');streams=[get(prefix+n) for n in ('native.stdout','native.stderr','gate-status.partial')]
    ret_raw=get('corpus-admission/launcher-return.json');ret=g.unique_json(ret_raw);vr=get(prefix+'probe-verification.json');actual_stdout=get('corpus-admission/launcher.stdout');actual_stderr=get('corpus-admission/launcher.stderr')
    g.need(actual_stdout==vr and actual_stderr==b'' and type(ret['returncode']) is int and ret['returncode']==0 and ret['stdout_sha256']==g.sha(vr) and ret['stderr_sha256']==g.sha(b'') and ret['elapsed_s']==pr['launcher_elapsed_s'],'actual independently observed normal launcher return')
    g.need(h.validate_completion({**disk,'final_event':'PASS'},tb,mb,*streams,ret['elapsed_s'],mode,bound)==disk and disk['positive_exec']['actual_exe']==[app['binary']['dev'],app['binary']['ino']] and disk['corpus_capability']['materialization']['host_receipt_sha256']==app['transport_receipt_sha256'],'actual independent full new FD198/R/close/G/EOF and kernel-stop raw positive proof')
    # Retain independent guard/launcher bounding order. Grant is witnessed before
    # parent close/EOF; kernel wait stop is after body. This bounds native clocks.
    grant=disk['positive_prework']['grant_elapsed_s'];stop=disk['ptrace_exit_stop']['wait_elapsed_s']
    g.need(type(grant) in (int,float) and type(stop) in (int,float) and math.isfinite(grant) and math.isfinite(stop) and 0<grant<stop<=disk['elapsed_s']<=ret['elapsed_s']<g.DEADLINE,'actual enclosing grant/stop/guard/launcher order')
    g.need(pr['whole_workspace_bytes']+disk['corpus_capability']['charged_bytes']<=g.SCRATCH_MAX and pr['whole_workspace_bytes']+disk['scratch_peak']<=g.SCRATCH_MAX,'exact aggregate scratch caps')
    v=g.unique_json(vr);g.need(type(v) is dict and set(v)=={'kind','final_event','ci','approval_sha256','attempt_sha256','launch_sha256','expiry_chain_sha256','expiry_child_admission','expiry_child_launch','expiry_child_finish','terminal_sha256','completion_candidate_sha256','corpus_evidence_sha256','kernel_evidence_sha256','actual_fd198_read_d_c_close_g_eof','negative_handshake_qualified','real_corpus_database_qualified','fixed_real_corpus_db_scope','product_native_executed','performance_claim','arm_coordinate_sha256','typed_reference_sha256','typed_correctness_receipt_sha256'} and v['final_event']=='RIVERBENCH_TYPED_HISTORICAL_TIMED_ARM_PASS' and v['ci']==ci and v['fixed_real_corpus_db_scope'] is True and v['negative_handshake_qualified'] is False and v['real_corpus_database_qualified'] is True and v['product_native_executed'] is True and v['performance_claim'] is False,'exact canonical positive verification schema');g.need(v==pr['positive'] and vr==expiry.canonical(v) and v['kind']=='fixed-riverbench-typed-positive-verification-v1' and v['terminal_sha256']==g.sha(tb) and v['completion_candidate_sha256']==g.sha(mb) and v['approval_sha256']==ap and v['attempt_sha256']==g.sha(attempt) and v['launch_sha256']==g.sha(launch) and v['expiry_chain_sha256']==app['expiry_chain_sha256'] and v['expiry_child_admission']==at['expiry_admission'] and v['expiry_child_launch']==la['expiry_launch'] and v['expiry_child_finish']==fi['expiry_finish'] and v['corpus_evidence_sha256']==g.sha(g.canon(disk['corpus_capability'])) and v['kernel_evidence_sha256']==g.sha(g.canon([disk[k] for k in ('ptrace_attach','ptrace_exit_stop','ptrace_continue','ptrace_actions')])) and v['actual_fd198_read_d_c_close_g_eof'] is True and v['negative_handshake_qualified'] is False and v['arm_coordinate_sha256']==g.sha(g.canon(coord)) and v['typed_reference_sha256']==app['typed_reference_sha256'] and v['typed_correctness_receipt_sha256']==g.sha(g.canon(disk['result'])),'exact raw receipt hashes including new capability and actual child expiry')
    g.need(finish==expiry.canonical({'kind':'fixed-corpus-finish-expiry-v2','approval_sha256':ap,'attempt_sha256':g.sha(attempt),'launch_sha256':g.sha(launch),'ci':ci,'verification_sha256':g.sha(vr),'expiry_finish':fi['expiry_finish']}),'exact canonical child finish binds attempt/launch/result')
    outer_launch=get('corpus-admission/outer-launch-expiry.json');ol=g.unique_json(outer_launch)
    validated=get('corpus-admission/validated-expiry.json');va=g.unique_json(validated)
    g.need(outer_launch==expiry.canonical({'kind':'fixed-corpus-outer-launch-v2','approval_sha256':ap,'ci':ci,'expiry_launch':pr['expiry_outer_launch']}) and ret_raw==expiry.canonical({'kind':'fixed-corpus-outer-return-v2','approval_sha256':ap,'outer_launch_sha256':g.sha(outer_launch),'ci':ci,'returncode':0,'elapsed_s':pr['launcher_elapsed_s'],'stdout_sha256':g.sha(vr),'stderr_sha256':g.sha(b''),'expiry_return':pr['expiry_outer_return']}) and validated==expiry.canonical({'kind':'fixed-corpus-validated-v2','approval_sha256':ap,'outer_return_sha256':g.sha(ret_raw),'child_finish_sha256':g.sha(finish),'ci':ci,'expiry_validated':pr['expiry_finish']}),'actual canonical outer launch, normal return and independent validated expiry')
    g.need(pr['outer_launch_sha256']==g.sha(outer_launch) and pr['outer_return_sha256']==g.sha(ret_raw) and pr['child_finish_sha256']==g.sha(finish) and pr['validated_sha256']==g.sha(validated),'actual immutable outer and child binding')
    final=get('expiry-final-shell.json');fe=g.unique_json(final)
    g.need(final==expiry.canonical(fe) and get('corpus-final-binding-sha.txt')==(g.sha(get('corpus-admission/observed.json'))+'\n').encode(),'actual final shell UTC and verified normal result hash')
    expiry.ordered(prior,[('arm',ol['expiry_launch']),('arm',at['expiry_admission']),('arm',la['expiry_launch']),('finish',fi['expiry_finish']),('finish',ret['expiry_return']),('finish',va['expiry_validated']),('finish',fe)])
    timing=disk['result']['timed_receipt'];span=stop-grant # conservative observed grant before EOF to actual kernel wait
    timed_batch.bounded_clock(timing,span)
    g.need(timing==timed_batch.compact(streams[0],streams[1]),'exact raw two-clock receipt and grant window')
    return {'g_to_exit_s':span,'kind':'independent-fixed-riverbench-typed-arm-raw-audit-v1' ,'ci':ci,'coordinate':coord,'actual_positive':True,'native_exit':disk['exitcode'],'charged_peak_rss_bytes':disk['peak_aggregate_rss'],'scratch_peak':disk['scratch_peak'],'receipt':disk['result'],'typed_reference_sha256':app['typed_reference_sha256'],'guard_elapsed_s':disk['elapsed_s'],'launcher_elapsed_s':ret['elapsed_s'],'actual_normal_return_sha256':g.sha(get('corpus-controller-normal-return.json')),'final_expiry':fe,'performance_claim':False}
