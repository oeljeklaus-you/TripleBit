"""Local candidate admission logic; actual source/provider pins needed before any launch."""
import os,pathlib
import benign_probe as benign
import observe_prework_probe as observer
import prework_guard as h
import recovery_guard as g
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='370d1110d80a265c4ecb9610b505de25050ebe0f9e60e8346c64a27af30bb2a9'
LAUNCHER_SHA='7d72ffac6dea52660a82e635a506becacde4f6a2a5462752c7d0b182260ad36d'
OBSERVER_SHA='d0040abe4e06141b9a42fb20889d8d596221673a920baef259a869df4938b775'
SUPPORT_SHA='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
SOURCE='22344a4845526ac5df5c3b760c951c9aae94c392'
SOURCE_TREE='ddd826736c7d271f372c2016ff9224b412590c84'
VALIDATION_PARENT='15e5c979dc1fb4e18b0238903ed5572051a0ef30'
AUTH_REF='independent-linux-ci-b1-prework-product-abba-v1'
SCOPE='B1 one sequential prework ABBA under original unchanged caps'
SEQUENCE=['off','on','on','off']
FILES={'recovery_guard.py','benign_probe.py','prework_guard.py','prework_probe.py','observe_prework_probe.py','benign_prework.cpp','prepare_benign_input.py','prepare_approval.py','b1_prework_receipts.py','b1_prework_observe.py','b1_prework_admission.py','b1_prework_source.py','b1_prework_bundle.py','b1_prework_provider.py','b1_adapter.py','b1-provider.json','b1-build-proof.json','b1-admission.json','arm_runner.py','paired_batch.py','prepare_sources.py'}|{'source-review/'+n for n in ('lineage.json','base-CMakeLists.txt','workflow.yml','inputs.json','qualify.py','w0_writer.cpp','generate_fixture.py','memory_graph_set.hpp')}
def validate_plan_data(p,source,pair,provider):
    g.need(source==SOURCE and g.shape(pair) and g.shape(provider),'actual new source/build/provider pins required')
    req={'kind':'b1-prework-paired-ci-reviewed-plan-v1','authorization_ref':AUTH_REF,'lane':'b1','source':source,'source_tree':SOURCE_TREE,'validation_parent':VALIDATION_PARENT,'pair_evidence_sha256':pair,'ordinary_proof_sha256':provider,'scope':SCOPE,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'prior_harmless_qualification':{'head':'e1d49d4d400ad62236d647c4055b8ba3141cc2bc','run':52666234091,'artifact':18205144831,'zip_sha256':'e5786a7c12d1851935f008c0894ba96cd2a68b4d814fa8ddc4b462b4783e77c5'},'same_job_standalone_prework_required':True}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed B1-only plan, previous qualification and same-job gate, no prior result reuse')
    fs=p['files'];g.need(type(fs) is dict and set(fs)==FILES and all(g.shape(v) for v in fs.values()),'exact reviewed files')
    fixed={'recovery_guard.py':GUARD_SHA,'prework_guard.py':PREWORK_SHA,'prework_probe.py':LAUNCHER_SHA,'observe_prework_probe.py':OBSERVER_SHA,'benign_probe.py':SUPPORT_SHA,'b1-provider.json':provider,'b1_prework_receipts.py':'8939c014909723eaf595daab2fd77271908ee122fb64d51197584343c78d21bf','b1_prework_observe.py':'87fe186e85efce5e900b957bc643d9c651237f370b6a65474933d218cf91f68e','b1_prework_source.py':'a293d9bfb29e97b41a3b4053260e798a171b91c2186b93369acffba76bc21719'}
    g.need(all(fs[k]==v for k,v in fixed.items()),'exact qualified prework guard and independent receipt oracle pins')
    return True
def root_paths(workspace):
    w=pathlib.Path(workspace);g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual canonical isolated reviewed paths')
    return w,w/'b1-batch-proof'
def plan(workspace,plan_sha,source,pair,provider):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'b1_prework_admission.py','actual external reviewed plan digest and code mount')
    raw=g.read_regular(CODE/'b1-plan.json',g.MIB,plan_sha);p=g.unique_json(raw);g.need(validate_plan_data(p,source,pair,provider) is True,'exact reviewed actual new provenance plan')
    for n,s in p['files'].items():g.read_regular(CODE/n,g.MIB,s)
    return p
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'external actual same-job prework observation digest')
    ci=benign.ci_context();raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    actual=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(actual)+b'\n' and actual['kind']=='benign-prework-standalone-observed-v1' and actual['returncode']==0 and actual['ci']==ci,'actual same-job normal isolated harmless prework gate, not old sleep or historical marker')
    return ci
def expected_approval(workspace,plan_sha,observed_sha,source,pair,provider):
    plan(workspace,plan_sha,source,pair,provider);ci=same_job_observation(workspace,observed_sha)
    return {'kind':'b1-prework-paired-ci-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':source,'source_tree':SOURCE_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'ordinary_proof_sha256':provider,'pair_evidence_sha256':pair,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,source,pair,provider):
    _,proof=root_paths(workspace);g.need(g.shape(approval_sha),'actual exact runtime approval SHA')
    raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha);g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,source,pair,provider))+b'\n','exact actual approval envelope')
    return True
