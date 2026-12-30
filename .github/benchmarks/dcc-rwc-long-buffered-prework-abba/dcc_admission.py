"""Review-gated source and provider admission for exactly one DCC ABBA."""
import os,pathlib
import recovery_guard as g
import prework_guard as h
import benign_probe as benign
import observe_prework_probe as observer
import dcc_provider as provider
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
LAUNCHER_SHA='7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d'
OBSERVER_SHA='d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775'
AUTH_REF='independent-linux-ci-dcc-rwc-long-buffered-prework-abba-v1'
SCOPE="DCC enabled both modes, default other optional flags OFF; RWC OFF versus ON fully class-buffered compact synthetic single-worker in-memory read ABBA, 12 exact classes 3072 samples each including missing and split-absent witnesses, explicit API sum and class wall; no durable/HTTP/writes/concurrency/universal throughput or SP/OP combination claim"
SEQUENCE=['OFF','ON','ON','OFF']
CONTROLS={"all_p50_max_pct":5,"all_p95_max_pct":5,"all_p99_max_pct":5,"all_qps_min_pct":-5,"eligible_benefit_min_pct":5,"eligible_so":[1,2,8],"eligible_os":[5,6,10],"noneligible_controls":[0,3,4,7,9,11],"require_same_metric_both_matched_pairs":True,"require_benefit_both_orientations":True,"min_timed_ns":100000000,"min_class_wall_ns":100000000,"report_raw_p99":True,"no_outlier_deletion":True}
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'dcc-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'dcc_admission.py','external reviewed exact plan digest and source mount')
    p=g.unique_json(g.read_regular(CODE/'dcc-plan.json',g.MIB,plan_sha))
    req={'kind':'dcc-prework-reviewed-plan-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'predeclared_controls':CONTROLS}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed plan scope and artifact identities')
    fs=p['files'];required={'recovery_guard.py','prework_guard.py','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','dcc-build-pins.json','dcc-build-manifest.json','dcc_provider.py','dcc_observe.py','domain_chunk_timing_receipts.py','dcc_admission.py','dcc_adapter.py','arm_runner.py','paired_batch.py'}
    g.need(set(fs)==required and all(g.shape(v) for v in fs.values()) and fs['recovery_guard.py']==GUARD_SHA and fs['prework_guard.py']==PREWORK_SHA and fs['prework_probe.py']==LAUNCHER_SHA and fs['observe_prework_probe.py']==OBSERVER_SHA and fs['dcc-build-pins.json']==provider.PINS_SHA and fs['dcc-build-manifest.json']==provider.MANIFEST_SHA,'exact qualified guard and source files')
    for n,s in fs.items():g.read_regular(CODE/n,g.MIB,s)
    return p
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual externally observed harmless prework result')
    ci=benign.ci_context();g.need(ci['job']=='dcc-rwc-long-buffered-prework-abba','exact reviewed dedicated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-standalone-observed-v1' and v['returncode']==0 and v['ci']==ci,'actual same job harmless prework and v3 positive return')
    return ci
def provider_proof(workspace,provider_sha):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual host-authenticated provider digest')
    v=g.unique_json(g.read_regular(w/'dcc-provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v) is True,'actual source ordinary/dedicated correct and build provider success')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha)
    return {'kind':'dcc-prework-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'pair_pins_sha256':provider.PINS_SHA,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact consumed reviewed runtime approval envelope')
    return True
