"""Review-gated source and provider admission for exactly one HPRF ABBA."""
import os,pathlib
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import hprf_provider as provider
import compare as decision_oracle
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
PRODUCT_GUARD_SHA='1cfb1e47d7c74eaa14b2d7e576ad30e7c05d7a2f563fc633426836637cb62de4'
PRODUCT_ORACLE_SHA='24ff27927db511cde449c6bed83cc56c0dcaaf6b56c05cb6d74080369a60061a'
LAUNCHER_SHA='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='independent-linux-ci-hprf-wah-bucket-proof-kernel-exit-abba-v1'
SCOPE='HPRF one synthetic serial in-memory MemorySession stage ABBA, 9 fixed classes 5760 exact changed stages per arm, no owner/durable/HTTP/multiwriter/universal throughput claim'
SEQUENCE=['OFF','ON','ON','OFF']
DECISION=decision_oracle.POLICY
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'hprf-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'hprf_admission.py','external reviewed exact plan digest and source mount')
    p=g.unique_json(g.read_regular(CODE/'hprf-plan.json',g.MIB,plan_sha))
    req={'kind':'hprf-kernel-exit-reviewed-plan-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'full_commit':provider.FULL_HEAD,'full_tree':provider.FULL_TREE,'mac_commit':provider.MAC_HEAD,'mac_tree':provider.MAC_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'performance_decision':DECISION,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'product_guard_sha256':PRODUCT_GUARD_SHA,'product_oracle_sha256':PRODUCT_ORACLE_SHA}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed plan scope and artifact identities')
    fs=p['files'];required={'recovery_guard.py','prework_guard.py','trace_prework_guard.py','kernel_exit_observer.py','hprf_trace_prework_guard.py','hprf_kernel_exit_observer.py','kernel-qualification-pins.json','kernel-proof-summary.json','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','hprf-build-pins.json','hprf-build-manifest.json','hprf_provider.py','hprf_observe.py','hprf_timing_receipts.py','hprf_admission.py','hprf_adapter.py','arm_runner.py','paired_batch.py','compare.py'}
    g.need(set(fs)==required and all(g.shape(v) for v in fs.values()) and fs['recovery_guard.py']==GUARD_SHA and fs['prework_guard.py']=='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d' and fs['trace_prework_guard.py']==PREWORK_SHA and fs['hprf_trace_prework_guard.py']==PRODUCT_GUARD_SHA and fs['hprf_kernel_exit_observer.py']==PRODUCT_ORACLE_SHA and fs['prework_probe.py']==LAUNCHER_SHA and fs['observe_prework_probe.py']==OBSERVER_SHA and fs['hprf-build-pins.json']==provider.PINS_SHA and fs['hprf-build-manifest.json']==provider.MANIFEST_SHA and fs['kernel-qualification-pins.json']==provider.KERNEL_PINS_SHA and fs['kernel-proof-summary.json']==provider.KERNEL_SUMMARY_SHA and fs['kernel_exit_observer.py']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','exact qualified guard and source files')
    for n,s in fs.items():g.read_regular(CODE/n,g.MIB,s)
    return p
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual externally observed harmless prework result')
    ci=benign.ci_context();g.need(ci['job']=='hprf-wah-bucket-proof-kernel-exit-abba','exact reviewed dedicated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same job direct kernel-stop harmless positive return')
    return ci
def provider_proof(workspace,provider_sha):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual host-authenticated provider digest')
    v=g.unique_json(g.read_regular(w/'hprf-provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v) is True and provider.verify_kernel_qualification(w/'kernel-qualification.zip') is True,'actual source/qualification and independently verified prior harmless proof')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha)
    return {'kind':'hprf-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'full_commit':provider.FULL_HEAD,'full_tree':provider.FULL_TREE,'mac_commit':provider.MAC_HEAD,'mac_tree':provider.MAC_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'product_guard_sha256':PRODUCT_GUARD_SHA,'product_oracle_sha256':PRODUCT_ORACLE_SHA,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact consumed reviewed runtime approval envelope')
    return True
