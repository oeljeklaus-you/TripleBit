"""Exact group-bound reviewed gamma runtime plan and real same-job harmless gate."""
import os,pathlib
import benign_probe as benign
import observe_prework_probe as observer
import prework_guard as h
import recovery_guard as g
import pfr_provenance as v
import pfr_bundle as b
import pfr_group as group
import pfr_source_ci as source
CODE=pathlib.Path('/bench-code')
GUARD='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
LAUNCHER='7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d'
OBSERVER='d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775'
AUTH='independent-linux-ci-pfr-fixed-long-four-group-gamma-prework-abba-v1'
SEQUENCE=['off','on','on','off']
SUPPORT='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
SCOPE='PFR fixed four independent matched-host groups, total6291456 resident SELECT per complete group-set arm; fixed64 batch samples plus exact every-query duration frequency per class, new 6144/12288-query batch units, no cross-run batch comparisons, no chronology, no cross-group aggregation, no HTTP/durable/concurrent claim.'
def root_paths(workspace):
    w=pathlib.Path(workspace);g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and bool(os.statvfs(CODE).f_flag&os.ST_RDONLY),'actual exclusive workspace and readonly code')
    return w,w/'pfr-batch-proof'
def plan_fields():
    fixture=b.fixture()
    return {'kind':'pfr-long-four-group-prework-reviewed-plan-v1','authorization_ref':AUTH,'lane':'pfr-long-four-group','source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'product_tree':b.BASE_TREE,'pair_evidence_sha256':v.PAIR,'provider_sha256':v.PROVIDER_SHA,'actual_pins_sha256':v.PINS_SHA,'scope':SCOPE,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_each_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'min_internal_ns_per_class_arm':100000000,'performance_criteria':fixture['criteria']|{'all_classes_each_arm_adequate':True,'both_pairs':True,'no_ratios_if_insufficient':True,'all_query_p99_above_1_05_hold':True,'query_p99_above_1_20_serious_diagnostic_only':True},'histogram':{'bound_total_api_ns':180000000000,'class_count_sum_matches_batch_totals':True,'class_histogram_records':2,'encoding':'canonical-base64-msb-first-Elias-gamma-positive-duration-delta-and-frequency','every_measured_call':True,'group_output_bound_bytes':906315,'gamma_bits_upper_bound':5302750,'base64_bytes_including_padding_upper_bound':883804,'framing_bytes_upper_bound':22511,'max_class_vector_bytes':6291456,'no_chronology':True,'per_call_unit':'nanoseconds'},'groups':fixture['groups'],'group_protocol':{'all_groups_required':True,'cleanup_reserve_s':5,'first_attempt_each':True,'max_arms_total':16,'max_guarded_arm_seconds_total':2880,'max_jobs':4,'no_dynamic_group_selection':True,'per_job_same_job_harmless_positive_gate':True,'selector_after_actual_g_eof':True,'wall_s_per_arm':180},'all_queries_per_group_set_arm':6291456,'prior_harmless_qualification':{'run':52666234091,'head':'e1d49d4d400ad62236d647c4055b8ba3141cc2bc','artifact':18205144831,'zip_sha256':'e5786a7c12d1851935f008c0894ba96cd2a68b4d814fa8ddc4b462b4783e77c5'},'prior_actual_hold':fixture['prior_hold']|{'summary_sha256':'4eadaad6981d789295167a48070f767ed306f8027297535259257e7d08b117b4','no_retroactive_completion_or_ratios':True},'long_scope':fixture['long_scope'],'source_qualification':{'focused_run':52708608449,'ordinary_off':52713748566,'ordinary_on':52713781824,'original_mac_job_cancelled_without_runner':163142118914,'compensation_run':52720297818,'compensation_mac_off':163164090405,'original_mac_on':163142222648,'exact_appleclang':'21.0.0.21000101','raw_proof_sha256':source.PROOF_SHA,'source_runs_sha256':source.RUNS_SHA}}

def validate_plan_data(p):
    fixed=plan_fields()
    g.need(type(p) is dict and set(p)==set(fixed)|{'files'} and all(p[k]==x for k,x in fixed.items()),'exact reviewed fixed group scope, limits and true query tail')
    fs=p['files'];required=set(['Dockerfile', 'actual-compiler-summary.json', 'actual-pins.json', 'arm_runner.py', 'b1_prework_observe.py', 'b1_prework_receipts.py', 'benign_prework.cpp', 'benign_probe.py', 'compiler.log', 'observe_prework_probe.py', 'paired_batch.py', 'pfr-source-raw-proof.json', 'pfr-source-runs.json', 'pfr_adapter.py', 'pfr_admission.py', 'pfr_bundle.py', 'pfr_group.py', 'pfr_observe.py', 'pfr_provenance.py', 'pfr_receipts.py', 'pfr_source_ci.py', 'prepare_approval.py', 'prepare_benign_input.py', 'prepare_inputs.py', 'prework_guard.py', 'prework_probe.py', 'prior-hold-summary.json', 'provider.json', 'recovery_guard.py', 'source-review/BUILD-ASSEMBLY-MANIFEST.json', 'source-review/VALIDATOR-CORRECTION-MANIFEST.json', 'source-review/build_pair.py', 'source-review/counter.cpp', 'source-review/fixture.json', 'source-review/validator-correction.patch', 'source-review/workflow.yml'])
    g.need(type(fs) is dict and set(fs)==required and all(g.shape(x) for x in fs.values()),'exact complete runtime plan source inventory')
    pins={'recovery_guard.py':GUARD,'prework_guard.py':PREWORK,'prework_probe.py':LAUNCHER,'observe_prework_probe.py':OBSERVER,'benign_probe.py':SUPPORT,'provider.json':v.PROVIDER_SHA,'actual-pins.json':v.PINS_SHA,'compiler.log':v.LOG_SHA,'actual-compiler-summary.json':v.SUMMARY_SHA,'pfr-source-raw-proof.json':source.PROOF_SHA,'pfr-source-runs.json':source.RUNS_SHA,'prior-hold-summary.json':'4eadaad6981d789295167a48070f767ed306f8027297535259257e7d08b117b4','source-review/VALIDATOR-CORRECTION-MANIFEST.json':'d3bd2cae36ca42f04fc5375ef02252bcf25749a3a01d34e5472981ffcab5b6da','source-review/validator-correction.patch':'70cfec0799b6bb3c96bbc5bf78794c6afaf5ee8b30bbede67692d4944eb14f93','b1_prework_observe.py':'87fe186e85efce5e900b957bc643d9c651237f370b6a65474933d218cf91f68e','b1_prework_receipts.py':'8939c014909723eaf595daab2fd77271908ee122fb64d51197584343c78d21bf'}
    g.need(all(fs[k]==x for k,x in pins.items()),'same unchanged guard and actual pair/source')
    return True
def plan(workspace,sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'pfr_admission.py' and g.shape(sha),'external reviewed plan digest')
    p=g.unique_json(g.read_regular(CODE/'pfr-long-plan.json',g.MIB,sha));g.need(validate_plan_data(p) is True,'exact live reviewed plan')
    for name,x in p['files'].items():g.read_regular(CODE/name,g.MIB,x)
    v.verify_source()
    return p
def same_job_observation(workspace,observed):
    w,_=root_paths(workspace);ci=benign.ci_context();n=group.group_from_ci(ci)
    g.need(g.shape(observed),'actual exact group job and external observed digest')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed);outer=g.read_regular(w/'prework-observer-normal-return.json',g.MIB,observed)
    actual=observer.verify_observed_prework_probe(str(w),LAUNCHER,OBSERVER,ci,observed)
    g.need(outer==raw==g.canon(actual)+b'\n' and actual['kind']=='benign-prework-standalone-observed-v1' and actual['returncode']==0 and actual['ci']==ci,'actual independently observed same-job positive G EOF proof')
    return ci,n
def expected_approval(workspace,plan_sha,observed):
    plan(workspace,plan_sha);ci,n=same_job_observation(workspace,observed)
    return {'kind':'pfr-prework-paired-ci-runtime-admission-v1','authorization_ref':AUTH,'group':n,'selector':group.selector(n),'scope':group.scope(n),'source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'plan_sha256':plan_sha,'guard_sha256':GUARD,'prework_guard_sha256':PREWORK,'observer_sha256':OBSERVER,'prework_observed_sha256':observed,'provider_sha256':v.PROVIDER_SHA,'pair_evidence_sha256':v.PAIR,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed):
    _,proof=root_paths(workspace);g.need(g.shape(approval_sha),'actual exact approval digest')
    raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed))+b'\n','exact fresh group-specific reviewed runtime approval envelope')
    return True
