"""Review-gated source and provider admission for exactly one WEN ABBA."""
import os,pathlib
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import wen_resident_provider as provider
import live_expiry as live
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
LAUNCHER_SHA='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='wen-resident-kernel-exit-v1'
SCOPE='WEN resident-only matched read query ABBA, default/max separate; no Mac waiver, no automatic merge/default'
SEQUENCE=['OFF','ON','ON','OFF']
JOBS={'stack-default':0,'stack-max':1}
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'resident-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'wen_resident_admission.py' and g.shape(plan_sha),'exact reviewed mounted plan')
    p=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB,plan_sha))
    g.need(p['kind']=='wen-resident-reviewed-kernel-exit-v1' and p['scope']==SCOPE and p['sequence']==SEQUENCE and p['job_bundles']==JOBS and p['limits']==benign.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['ptrace_revision']==kernel.REVISION and p['explicit_root_review'] is True and p['samples_per_bundle']==333824 and p['classes']==16 and p['wire_bound_per_bundle']==1045749 and p['fast_width_bytes']==3 and p['fast_max_ns']==16777215 and p['overflow_policy']=='whole-arm-HOLD-no-saturate-drop-trim' and p['target_classes']==['tiny'] and p['decision']=={'target_qps_gain_pct':5,'target_p95_reduction_pct':5,'max_adverse_p50_pct':5,'max_adverse_p95_pct':5,'max_adverse_p99_pct':5,'max_adverse_qps_loss_pct':5,'max_adverse_wall_qps_loss_pct':5,'max_adverse_aggregate_rss_pct':5,'minimum_api_ns_each_class_each_arm':100000000,'minimum_direct_wall_ns_each_class_each_arm':100000000,'no_automatic_merge':True},'fixed resident WEN reviewed scope and gates')
    g.need(p['earliest_artifact_expiry']=={'artifact_id':live.ARTIFACT,'created_utc':live.CREATED_UTC,'expires_utc':live.EXPIRES_UTC,'batch_headroom_s':live.HEADROOM['batch'],'arm_headroom_s':live.HEADROOM['arm']},'exact real UTC artifact cutoff and headroom')
    provider.all_pins(p);g.need(p['parser_sha256']==provider.RECEIPT_SHA,'exact compiled receipt parser')
    g.need(p['exact_common_guard']==GUARD_SHA and p['exact_prior_kernel_guard']==PREWORK_SHA and p['exact_prior_kernel_oracle']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','unchanged guard pins')
    # The outer reviewed-files digest pins every local code object before actual harmless or any product launch.
    for n,d in {'recovery_guard.py':GUARD_SHA,'trace_prework_guard.py':PREWORK_SHA,'prework_probe.py':LAUNCHER_SHA,'observe_prework_probe.py':OBSERVER_SHA,'kernel_exit_observer.py':p['exact_prior_kernel_oracle'],'wen_trace_prework_guard.py':p['product_guard_sha256'],'wen_kernel_exit_observer.py':p['product_oracle_sha256'],'controller_model.py':p['controller_model_sha256'],'wen_resident_receipts.py':p['parser_sha256'],'live_expiry.py':p['live_expiry_sha256']}.items():g.read_regular(CODE/n,g.MIB,d)
    return p
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual external harmless digest')
    ci=benign.ci_context();g.need(ci['job'] in JOBS,'exact resident-only isolated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same-job direct kernel harmless positive normal return')
    return ci
def provider_proof(workspace,provider_sha,p):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual authenticated host digest')
    v=g.unique_json(g.read_regular(w/'wen-provider/provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v,p) is True and provider.verify_kernel_qualification(w/'wen-provider/kernel-qualification.zip') is True and v['ci']==benign.ci_context(),'same job exact previous source/build/qualification')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    p=plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha,p)
    return {'kind':'resident-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'pair_zip_sha256':provider.pair_pin(p,JOBS[ci['job']])['zip_sha256'],'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'sequence':SEQUENCE,'allocator':'single-arena','bundle':JOBS[ci['job']],'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact one consumed reviewed envelope')
    return True
