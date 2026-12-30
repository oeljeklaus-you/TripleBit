"""Review-gated source and provider admission for exactly one DPC ABBA."""
import os,pathlib,json,stat
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import dpc_resident_provider as provider
import live_expiry as live
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
LAUNCHER_SHA='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='dpc-matched-kernel-exit-v1'
SCOPE='DPC exact private serial stage max-only ABBA; no owner publication/multiwriter/Mac waiver/automatic merge/default'
SEQUENCE=['OFF','ON','ON','OFF']
from controller_model import JOBS
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'resident-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'dpc_resident_admission.py' and g.shape(plan_sha),'exact reviewed mounted plan')
    p=g.unique_json(g.read_regular(CODE/'resident-plan.json',g.MIB,plan_sha))
    g.need(p['kind']=='dpc-matched-reviewed-kernel-exit-v1' and p['scope']==SCOPE and p['sequence']==SEQUENCE and p['job_bundles']==JOBS and p['limits']==benign.LIMITS and p['allocator']=='single-arena' and p['protocol']==h.PREWORK_PROTOCOL and p['ptrace_revision']==kernel.REVISION and p['explicit_root_review'] is True and p['samples_per_bundle']==128 and p['classes']==1 and p['wire_bound_per_bundle']==313000 and p['overflow_policy']=='whole-arm-HOLD-no-saturate-drop-trim' and p['target_classes']==['dominant-cold'] and p['decision']=={'target_qps_gain_pct':5,'target_p95_reduction_pct':5,'max_adverse_p50_pct':5,'max_adverse_p95_pct':5,'max_adverse_p99_pct':5,'max_adverse_qps_loss_pct':5,'max_adverse_wall_qps_loss_pct':5,'max_adverse_aggregate_rss_pct':5,'minimum_api_ns_each_class_each_arm':100000000,'minimum_direct_wall_ns_each_class_each_arm':100000000,'no_automatic_merge':True},'fixed resident DPC reviewed scope and gates')
    g.need(p['earliest_artifact_expiry']=={'artifact_id':live.ARTIFACT,'created_utc':live.CREATED_UTC,'expires_utc':live.EXPIRES_UTC,'batch_headroom_s':live.HEADROOM['batch'],'arm_headroom_s':live.HEADROOM['arm']},'exact real UTC artifact cutoff and headroom')
    provider.all_pins(p);g.need(p['model_sha256']==provider.RECEIPT_SHA,'exact compiled receipt parser')
    g.need(p['exact_common_guard']==GUARD_SHA and p['exact_prior_kernel_guard']==PREWORK_SHA and p['exact_prior_kernel_oracle']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','unchanged guard pins')
    # The outer reviewed-files digest pins every local code object before actual harmless or any product launch.
    for n,d in {'recovery_guard.py':GUARD_SHA,'trace_prework_guard.py':PREWORK_SHA,'prework_probe.py':LAUNCHER_SHA,'observe_prework_probe.py':OBSERVER_SHA,'kernel_exit_observer.py':p['exact_prior_kernel_oracle'],'dpc_trace_prework_guard.py':p['product_guard_sha256'],'dpc_kernel_exit_observer.py':p['product_oracle_sha256'],'controller_model.py':p['controller_model_sha256'],'dpc_model.py':p['model_sha256'],'dpc_resident_receipts.py':p['parser_sha256'],'live_expiry.py':p['live_expiry_sha256']}.items():g.read_regular(CODE/n,g.MIB,d)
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
    v=g.unique_json(g.read_regular(w/'dpc-provider/provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v,p) is True and provider.verify_kernel_qualification(w/'dpc-provider/kernel-qualification.zip') is True and v['ci']==benign.ci_context(),'same job exact previous source/build/qualification')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    p=plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);v=provider_proof(workspace,provider_sha,p)
    w,_=root_paths(workspace);later=[]
    for n in provider.LATER_LABELS:
        path=w/'dpc-provider'/(n+'-expiry.json');g.need(stat.S_IMODE(path.stat().st_mode)==0o400 and not path.is_symlink(),'read-only actual UTC receipt')
        later.append(provider.utc_record(n,g.read_regular(path,4096)))
    chain=v['host_fetch_expiry']+later
    provider.validate_utc_chain(chain,provider.HOST_FETCH_LABELS+provider.LATER_LABELS)
    return {'kind':'resident-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'plan_sha256':plan_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'pair_zip_sha256':provider.pair_pin(p,JOBS[ci['job']])['zip_sha256'],'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'sequence':SEQUENCE,'allocator':'single-arena','bundle':JOBS[ci['job']],'ci':ci,'prework_utc_chain':chain}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact one consumed reviewed envelope')
    return True

def verify_outer_finish(workspace):
    w,proof=root_paths(workspace)
    result=g.unique_json(g.read_regular(proof/'result.json',g.MIB))
    path=proof/'outer-final-expiry.json';g.need(stat.S_IMODE(path.stat().st_mode)==0o400 and not path.is_symlink(),'read-only enclosing UTC receipt')
    raw=g.read_regular(path,4096);v=g.unique_json(raw)
    g.need(raw==(json.dumps(v,sort_keys=True)+'\n').encode() and v==live.evaluate('finish',v['observed_utc_epoch_ns']) and result['expiry_finish']['observed_utc_epoch_ns']<=v['observed_utc_epoch_ns'],'actual enclosing final UTC after committed batch')
    return True
