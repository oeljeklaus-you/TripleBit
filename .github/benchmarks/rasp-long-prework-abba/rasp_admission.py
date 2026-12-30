"""Fixed actual source-pinned RASP runtime plan and same-job harmless prework proof."""
import os,pathlib
import benign_probe as benign
import observe_prework_probe as observer
import prework_guard as h
import recovery_guard as g
import rasp_provenance as v
import rasp_bundle as b
import rasp_receipts as receipt
CODE=pathlib.Path('/bench-code')
GUARD='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
LAUNCHER='7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d'
OBSERVER='d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775'
SUPPORT='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
AUTH='independent-linux-ci-rasp-long-prework-actual-pair-abba-v1'
SCOPE='RASP fixed33554432 long stratified one resident graph one direct cursor reader, 16 scene directions, OFF/ON restart prediction only; deterministic sampled 32-query batch-total latency and all-call summed internal cursor throughput; each class/direction >=100ms per arm or HOLD without ratios; predeclared per-class target/fallback and P99 review; no planner/HTTP/durable/universal claim'
SEQUENCE=['off','on','on','off']
JOB='rasp-long-prework-abba'
PRIOR={'run':52666234091,'head':'e1d49d4d400ad62236d647c4055b8ba3141cc2bc','artifact':18205144831,'zip_sha256':'e5786a7c12d1851935f008c0894ba96cd2a68b4d814fa8ddc4b462b4783e77c5'}
def root_paths(workspace):
    w=pathlib.Path(workspace);g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and bool(os.statvfs(CODE).f_flag&os.ST_RDONLY),'actual exclusive workspace and readonly code')
    return w,w/'rasp-long-batch-proof'
def plan_fields():
    return {'kind':'rasp-long-prework-paired-ci-reviewed-plan-v1','authorization_ref':AUTH,'lane':'rasp-long','source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'product_tree':b.BASE_TREE,'pair_evidence_sha256':v.PAIR,'provider_sha256':v.PROVIDER_SHA,'actual_pins_sha256':v.PINS_SHA,'scope':SCOPE,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'min_internal_ns_per_class_arm':100000000,'performance_criteria':receipt.CRITERIA,'prior_harmless_qualification':PRIOR,'prior_actual_hold':{'run':52686965244,'artifact_id':18214626660,'artifact_zip_sha256':'2416d11773eec2e7e9821f1252ee7bd6b2d4d0884f33fcd3b532787172d38702','result_sha256':'ecd0eabb5fbb3b3c7c030e88e148b63275caa2e4126326a6087545a521b59327','outcome':'ABBA_HOLD_INSUFFICIENT_DURATION','min_class_ms':1.004270,'max_grant_to_post_reap_s':0.2880960429999959}}
def validate_plan_data(p):
    fixed=plan_fields()
    g.need(type(p) is dict and set(p)==set(fixed)|{'files'} and all(p[k]==x for k,x in fixed.items()),'exact reviewed RASP plan, actual pair, fixed scope and limits')
    fs=p['files']
    required={'Dockerfile','recovery_guard.py','prework_guard.py','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','b1_prework_observe.py','b1_prework_receipts.py','rasp_bundle.py','rasp_observe.py','rasp_receipts.py','rasp_source_ci.py','rasp_provenance.py','rasp_admission.py','rasp_adapter.py','prepare_inputs.py','arm_runner.py','paired_batch.py','provider.json','compiler.log','actual-pins.json','actual-compiler-summary.json','verified-pair-evidence.json'}|{f'rasp-source-ci-{n}.json' for n in (52675701286,52678134326,52678111323)}|{'source-review/'+n for n in ('build_pair.py','reader.cpp','fixture.json','workflow.yml','BUILD-ASSEMBLY-MANIFEST.json')}
    g.need(type(fs) is dict and set(fs)==required and all(g.shape(x) for x in fs.values()),'exact fixed complete runtime plan source inventory')
    pins={'recovery_guard.py':GUARD,'prework_guard.py':PREWORK,'prework_probe.py':LAUNCHER,'observe_prework_probe.py':OBSERVER,'benign_probe.py':SUPPORT,'provider.json':v.PROVIDER_SHA,'actual-pins.json':v.PINS_SHA,'compiler.log':v.LOG_SHA,'actual-compiler-summary.json':v.SUMMARY_SHA,'verified-pair-evidence.json':v.EVIDENCE_SHA,'b1_prework_observe.py':'87fe186e85efce5e900b957bc643d9c651237f370b6a65474933d218cf91f68e','b1_prework_receipts.py':'8939c014909723eaf595daab2fd77271908ee122fb64d51197584343c78d21bf'}
    g.need(all(fs[k]==x for k,x in pins.items()),'same unchanged qualified guard, actual pair pins and independent generic exit proof')
    return True
def plan(workspace,sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'rasp_admission.py' and g.shape(sha),'external reviewed entire plan digest')
    p=g.unique_json(g.read_regular(CODE/'rasp-long-plan.json',g.MIB,sha));g.need(validate_plan_data(p) is True,'exact live plan')
    for name,x in p['files'].items():g.read_regular(CODE/name,g.MIB,x)
    return p
def same_job_observation(workspace,observed):
    w,_=root_paths(workspace);ci=benign.ci_context()
    g.need(ci['job']==JOB and g.shape(observed),'actual first-attempt exact runtime job and external observed digest')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed)
    outer=g.read_regular(w/'prework-observer-normal-return.json',g.MIB,observed)
    actual=observer.verify_observed_prework_probe(str(w),LAUNCHER,OBSERVER,ci,observed)
    g.need(outer==raw==g.canon(actual)+b'\n' and actual['kind']=='benign-prework-standalone-observed-v1' and actual['returncode']==0 and actual['ci']==ci,'actual independent same-job standalone harmless G+EOF proof')
    return ci
def expected_approval(workspace,plan_sha,observed):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed)
    return {'kind':'rasp-long-prework-paired-ci-runtime-admission-v1','authorization_ref':AUTH,'scope':SCOPE,'source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'plan_sha256':plan_sha,'guard_sha256':GUARD,'prework_guard_sha256':PREWORK,'observer_sha256':OBSERVER,'prework_observed_sha256':observed,'provider_sha256':v.PROVIDER_SHA,'pair_evidence_sha256':v.PAIR,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed):
    _,proof=root_paths(workspace);g.need(g.shape(approval_sha),'actual exact approval digest')
    raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed))+b'\n','exact fresh reviewed runtime approval envelope')
    return True
