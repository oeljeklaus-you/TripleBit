"""Locked one-graph scope for a fixed immutable base build and real harmless gate."""
import os,pathlib
import recovery_guard as g
import trace_prework_guard as prior
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import density_provider as provider
import prior_kernel
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
LAUNCHER='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
SCOPE='Unchanged c488 one fixed synthetic density graph, exact lexical bags and process HWM only; no performance or retained RSS claim'
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact isolated workspace/read-only source')
    return w,w/'density-arm-proof'
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'density_admission.py' and g.shape(plan_sha),'exact reviewed plan/source')
    p=g.unique_json(g.read_regular(CODE/'density-plan.json',g.MIB,plan_sha))
    g.need(p['kind']=='density-one-graph-kernel-exit-v1' and p['scope']==SCOPE and p['explicit_root_review'] is True and p['classes']==list(range(8)) and p['job']=='density' and p['mode']=='BASE' and p['allocator']=='single-arena' and p['limits']==benign.LIMITS and p['prework_protocol']==prior.PREWORK_PROTOCOL and p['ptrace_revision']==kernel.REVISION and p['queries_each']==7 and p['one_arm_each_host'] is True and p['no_performance'] is True and p['hwm_scope']=='Linux getrusage cumulative self HWM, retained RSS unavailable','exact one graph/class and unchanged caps')
    g.need(p['artifact_sha256']==provider.ZIP_SHA and p['artifact_id']==provider.ART and p['artifact_expires_utc']=='2026-12-31T17:17:08Z' and p['benign_expires_utc']=='2026-12-31T02:46:10Z' and p['kernel_expires_utc']=='2027-01-06T04:46:14Z','exact source and live-provider cutoffs')
    for n,v in p['source_pins'].items():g.read_regular(CODE/n,g.MIB,v)
    return p
def same_job_observation(w,observed_sha):
    ci=benign.ci_context();g.need(ci['job']=='density' and g.shape(observed_sha),'actual same-job scope')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER,OBSERVER,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same-job harmless direct kernel proof before any payload')
    return ci
def provider_proof(w,provider_sha):
    g.need(g.shape(provider_sha),'exact host-authenticated provider digest')
    raw=g.read_regular(w/'density-provider/provider.json',g.MIB,provider_sha)
    v=g.unique_json(raw)
    g.need(raw==g.canon(v)+b'\n' and provider.verify_provider(v) is True and prior_kernel.verify_kernel_qualification(w/'density-provider/kernel-qualification.zip') is True,'actual prior source/jobs/kernel proof')
    return v
def expected_approval(w,plan_sha,observed_sha,provider_sha):
    p=plan(w,plan_sha);ci=same_job_observation(w,observed_sha);v=provider_proof(w,provider_sha)
    c=provider.class_id();g.need(c==v['class'] and c in p['classes'],'fixed CI class')
    return {'kind':'density-kernel-exit-reviewed-admission-v1','scope':SCOPE,'class':c,'mode':'BASE','argv':['/bench/density-artifacts/density-correctness',str(c)],'plan_sha256':plan_sha,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'artifact_zip_sha256':provider.ZIP_SHA,'guard_sha256':GUARD_SHA,'ci':ci,'one_attempt':True}
def validate_runtime_approval(w,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(w);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(w,plan_sha,observed_sha,provider_sha))+b'\n','exact reviewed one-class envelope')
    return True
