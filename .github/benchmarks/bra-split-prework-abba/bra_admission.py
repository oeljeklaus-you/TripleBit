"""Exact group-bound reviewed gamma runtime plan and real same-job harmless gate."""
import os,pathlib
import benign_probe as benign
import observe_prework_probe as observer
import prework_guard as h
import recovery_guard as g
import bra_provenance as v
import bra_bundle as b
import bra_group as group
import bra_source_ci as source
CODE=pathlib.Path('/bench-code')
GUARD='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
LAUNCHER='7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d'
OBSERVER='d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775'
AUTH='independent-linux-ci-bra-fixed-four-group-gamma-prework-abba-v1'
SEQUENCE=['off','on','on','off']
SUPPORT='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
SCOPE='BRA fixed four independent matched-host groups, total958464 resident ASK/SELECT per complete group-set arm; fixed64 batch samples plus exact every-query duration frequency per class, combined P*/P+ distribution, no chronology, no cross-group aggregation, no HTTP/durable/concurrent claim.'
def root_paths(workspace):
    w=pathlib.Path(workspace);g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and bool(os.statvfs(CODE).f_flag&os.ST_RDONLY),'actual exclusive workspace and readonly code')
    return w,w/'bra-batch-proof'
def plan_fields():
    fixture=b.fixture()
    return {'kind':'bra-gamma-four-group-prework-reviewed-plan-v1','authorization_ref':AUTH,'lane':'bra-gamma-four-group','source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'product_tree':b.BASE_TREE,'pair_evidence_sha256':v.PAIR,'provider_sha256':v.PROVIDER_SHA,'actual_pins_sha256':v.PINS_SHA,'scope':SCOPE,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_each_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'min_internal_ns_per_class_arm':100000000,'performance_criteria':fixture['criteria'],'histogram':fixture['histogram'],'groups':fixture['groups'],'group_protocol':fixture['group_protocol'],'all_queries_per_group_set_arm':958464,'prior_harmless_qualification':{'run':52666234091,'head':'e1d49d4d400ad62236d647c4055b8ba3141cc2bc','artifact':18205144831,'zip_sha256':'e5786a7c12d1851935f008c0894ba96cd2a68b4d814fa8ddc4b462b4783e77c5'},'source_qualification':{'focused_run':52695639815,'ordinary_off':52697229839,'ordinary_on':52697250708,'original_mac_jobs_cancelled_without_runner':[163087835527,163087902486],'compensation_run':52709449624,'compensation_mac_off':163127796595,'compensation_mac_on':163127796277,'exact_appleclang':'21.0.0.21000101','raw_proof_sha256':source.PROOF_SHA},'prior_compile_unbuffered_not_measured':{'run':52698830988,'pair_evidence_sha256':'3c72647a8f7de1754887da1f0930ada45324c08fa49b5dcff5a4abc258291e26','native_execution':False}}
def validate_plan_data(p):
    fixed=plan_fields()
    g.need(type(p) is dict and set(p)==set(fixed)|{'files'} and all(p[k]==x for k,x in fixed.items()),'exact reviewed fixed group scope, limits and true query tail')
    fs=p['files'];required=set(['Dockerfile', 'actual-compiler-summary.json', 'actual-pins.json', 'arm_runner.py', 'b1_prework_observe.py', 'b1_prework_receipts.py', 'benign_prework.cpp', 'benign_probe.py', 'bra-source-ci-52695639815.json', 'bra-source-ci-52697229839.json', 'bra-source-ci-52697250708.json', 'bra-source-ci-52709449624.json', 'bra-source-ci-raw-proof.json', 'bra_adapter.py', 'bra_admission.py', 'bra_bundle.py', 'bra_group.py', 'bra_observe.py', 'bra_provenance.py', 'bra_receipts.py', 'bra_source_ci.py', 'compiler.log', 'observe_prework_probe.py', 'paired_batch.py', 'prepare_approval.py', 'prepare_benign_input.py', 'prepare_inputs.py', 'prework_guard.py', 'prework_probe.py', 'provider.json', 'recovery_guard.py', 'source-review/BUILD-ASSEMBLY-MANIFEST.json', 'source-review/build_pair.py', 'source-review/counter.cpp', 'source-review/fixture.json', 'source-review/workflow.yml'])
    g.need(type(fs) is dict and set(fs)==required and all(g.shape(x) for x in fs.values()),'exact complete runtime plan source inventory')
    pins={'recovery_guard.py':GUARD,'prework_guard.py':PREWORK,'prework_probe.py':LAUNCHER,'observe_prework_probe.py':OBSERVER,'benign_probe.py':SUPPORT,'provider.json':v.PROVIDER_SHA,'actual-pins.json':v.PINS_SHA,'compiler.log':v.LOG_SHA,'actual-compiler-summary.json':v.SUMMARY_SHA,'bra-source-ci-raw-proof.json':source.PROOF_SHA,'b1_prework_observe.py':'87fe186e85efce5e900b957bc643d9c651237f370b6a65474933d218cf91f68e','b1_prework_receipts.py':'8939c014909723eaf595daab2fd77271908ee122fb64d51197584343c78d21bf'}
    g.need(all(fs[k]==x for k,x in pins.items()),'same unchanged guard and actual pair/source')
    return True
def plan(workspace,sha):
    root_paths(workspace)
    g.need(pathlib.Path(__file__).resolve(strict=True)==CODE/'bra_admission.py' and g.shape(sha),'external reviewed plan digest')
    p=g.unique_json(g.read_regular(CODE/'bra-gamma-plan.json',g.MIB,sha));g.need(validate_plan_data(p) is True,'exact live reviewed plan')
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
    return {'kind':'bra-prework-paired-ci-runtime-admission-v1','authorization_ref':AUTH,'group':n,'selector':group.selector(n),'scope':group.scope(n),'source':v.HEAD,'source_tree':b.CANDIDATE_TREE,'product':b.BASE,'plan_sha256':plan_sha,'guard_sha256':GUARD,'prework_guard_sha256':PREWORK,'observer_sha256':OBSERVER,'prework_observed_sha256':observed,'provider_sha256':v.PROVIDER_SHA,'pair_evidence_sha256':v.PAIR,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed):
    _,proof=root_paths(workspace);g.need(g.shape(approval_sha),'actual exact approval digest')
    raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed))+b'\n','exact fresh group-specific reviewed runtime approval envelope')
    return True
