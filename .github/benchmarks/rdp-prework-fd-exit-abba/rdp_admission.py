"""Review-gated source and provider admission for exactly one RDP ABBA."""
import os,pathlib
import recovery_guard as g
import prework_guard as h
import benign_probe as benign
import observe_prework_probe as observer
import rdp_provider as provider
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d'
LAUNCHER_SHA='d68cc798593ca33078995b8cf60d27b274a09ee290a08784a9bae5e70ee2c08f'
OBSERVER_SHA='20df4e628cfa637b08d01ad63fd6eb14745cdadd8e8c5523eebe5badcc400ba3'
AUTH_REF='independent-linux-ci-rdp-prework-fd-exit-abba-v2'
SCOPE='RDP one synthetic single-worker in-memory read ABBA, 8 fixed classes 44032 exact-bag samples per arm, no durable/HTTP/universal throughput claim'
SEQUENCE=['OFF','ON','ON','OFF']
DECISION={'min_total_api_ns_each_class_each_arm': 100000000, 'primary_classes': [0, 1], 'primary_both_pairs_qps_ratio_at_least': [11, 10], 'primary_both_pairs_p95_ratio_at_most': [9, 10], 'all_both_pairs_qps_ratio_at_least': [19, 20], 'all_both_pairs_p95_ratio_at_most': [21, 20], 'p99_ratio_above_for_review': [6, 5], 'no_automatic_merge': True}
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'rdp-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'rdp_admission.py','external reviewed exact plan digest and source mount')
    p=g.unique_json(g.read_regular(CODE/'rdp-plan.json',g.MIB,plan_sha))
    req={'kind':'rdp-prework-fd-exit-reviewed-plan-v2','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'performance_decision':DECISION,'fd_exit_revision':h.FD_EXIT_REVISION,'prior_fd_qualification_sha256':provider.FD_PINS_SHA}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed plan scope and artifact identities')
    fs=p['files'];required={'recovery_guard.py','prework_guard.py','fd_exit_observer.py','fd-qualification-pins.json','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','rdp-build-pins.json','rdp-build-manifest.json','rdp_provider.py','rdp_observe.py','reactive_domain_timing_receipts.py','rdp_admission.py','rdp_adapter.py','arm_runner.py','paired_batch.py'}
    g.need(set(fs)==required and all(g.shape(v) for v in fs.values()) and fs['recovery_guard.py']==GUARD_SHA and fs['prework_guard.py']==PREWORK_SHA and fs['prework_probe.py']==LAUNCHER_SHA and fs['observe_prework_probe.py']==OBSERVER_SHA and fs['rdp-build-pins.json']==provider.PINS_SHA and fs['rdp-build-manifest.json']==provider.MANIFEST_SHA and fs['fd-qualification-pins.json']==provider.FD_PINS_SHA and fs['fd_exit_observer.py']=='8340024cd7b1a7d6634508923ede552601ffe0cd1cddfc800e71f4eb08fa4016','exact qualified guard and source files')
    for n,s in fs.items():g.read_regular(CODE/n,g.MIB,s)
    return p
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual externally observed harmless prework result')
    ci=benign.ci_context();g.need(ci['job']=='rdp-prework-fd-exit-abba','exact reviewed dedicated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-fd-exit-observed-v2' and v['returncode']==0 and v['ci']==ci and v['fd_exit_revision']==h.FD_EXIT_REVISION,'actual same job harmless prework and direct FD revision positive return')
    return ci
def provider_proof(workspace,provider_sha):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual host-authenticated provider digest')
    v=g.unique_json(g.read_regular(w/'rdp-provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v) is True and provider.verify_fd_qualification(w/'fd-qualification.zip') is True,'actual source/qualification and independently verified prior harmless proof')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha)
    return {'kind':'rdp-prework-fd-exit-runtime-admission-v2','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'fd_exit_revision':h.FD_EXIT_REVISION,'prior_fd_qualification_sha256':provider.FD_PINS_SHA,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact consumed reviewed runtime approval envelope')
    return True
