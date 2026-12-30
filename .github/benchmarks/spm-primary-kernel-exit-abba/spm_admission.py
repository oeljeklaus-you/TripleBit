"""Review-gated source and provider admission for exactly one SPM ABBA."""
import os,pathlib
import recovery_guard as g
import trace_prework_guard as h
import kernel_exit_observer as kernel
import benign_probe as benign
import observe_prework_probe as observer
import spm_provider as provider
import live_expiry as live
CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
PREWORK_SHA='d2cb783bf51910747e6cce79c39da5be6ac497f8846fea63165c61119951adcb'
PRODUCT_GUARD_SHA='38f0c77b6a7214ed3d9e64e710ecc0dc442f88731f4c321178455a630c1d89e7'
PRODUCT_ORACLE_SHA='89369484529248554797f032fe8bf800926f808404925d97af122bf6dc7d4983'
LAUNCHER_SHA='73b879d288d59710050583b526abafe3aa92669ead734469ead20ab8808803b1'
OBSERVER_SHA='5e49df8fde9e95603da5ed11a0eef50e363b58cb6220f4045b897e14a48c033f'
AUTH_REF='independent-linux-ci-spm-primary-kernel-exit-abba-v1'
SCOPE='SPM genuine resident public SELECT single-worker ABBA, 7 fixed classes 2560 exact lexical bag samples per arm canonical-uleb128-v1, no durable/HTTP or universal throughput claim'
SEQUENCE=['OFF','ON','ON','OFF']
DECISION={'min_total_api_ns_each_class_each_arm':100000000,'min_direct_wall_ns_each_class_each_arm':100000000,'all_both_pairs_wall_qps_ratio_at_least':[19,20],'all_both_pairs_rss_ratio_at_most':[21,20],'primary_classes':[0,1],'all_primary_required':True,'primary_both_pairs_qps_ratio_at_least':[11,10],'primary_both_pairs_p95_ratio_at_most':[9,10],'all_both_pairs_qps_ratio_at_least':[19,20],'all_both_pairs_p95_ratio_at_most':[21,20],'all_both_pairs_p50_ratio_at_most':[21,20],'p99_ratio_above_for_review':[21,20],'no_automatic_merge':True}
def root_paths(workspace):
    w=pathlib.Path(workspace)
    g.need(w==pathlib.Path('/bench') and w.resolve(strict=True)==w and w.is_dir() and not w.is_symlink() and os.statvfs(CODE).f_flag&os.ST_RDONLY,'actual isolated canonical workspace and read-only code')
    return w,w/'spm-batch-proof'
def plan(workspace,plan_sha):
    root_paths(workspace);g.need(g.shape(plan_sha) and pathlib.Path(__file__).resolve(strict=True)==CODE/'spm_admission.py','external reviewed exact plan digest and source mount')
    p=g.unique_json(g.read_regular(CODE/'spm-plan.json',g.MIB,plan_sha))
    req={'kind':'spm-kernel-exit-reviewed-plan-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'full_commit':provider.FULL_HEAD,'full_tree':provider.FULL_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'pair_pins_sha256':provider.PINS_SHA,'prior_failed_commit':provider.FAILED,'prior_failed_tree':provider.FAILED_TREE,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS,'prework_protocol':h.PREWORK_PROTOCOL,'same_job_standalone_prework_required':True,'performance_decision':DECISION,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'product_guard_sha256':PRODUCT_GUARD_SHA,'product_oracle_sha256':PRODUCT_ORACLE_SHA,'earliest_artifact_expiry':{'artifact_id':live.ARTIFACT,'created_utc':live.CREATED_UTC,'expires_utc':live.EXPIRES_UTC,'batch_headroom_s':live.HEADROOM['batch'],'arm_headroom_s':live.HEADROOM['arm']}}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact reviewed plan scope and artifact identities')
    fs=p['files'];required={'live_expiry.py','recovery_guard.py','prework_guard.py','trace_prework_guard.py','kernel_exit_observer.py','spm_trace_prework_guard.py','spm_kernel_exit_observer.py','kernel-qualification-pins.json','kernel-proof-summary.json','prework_probe.py','observe_prework_probe.py','benign_probe.py','benign_prework.cpp','prepare_approval.py','prepare_benign_input.py','spm-build-pins.json','spm-build-manifest.json','spm_provider.py','spm_observe.py','spm_primary_select_receipts.py','spm_admission.py','spm_adapter.py','arm_runner.py','paired_batch.py'}
    g.need(set(fs)==required and all(g.shape(v) for v in fs.values()) and fs['recovery_guard.py']==GUARD_SHA and fs['prework_guard.py']=='614349d5284c5e1cb0335d86b887f619c8a37c7dbb90494b1335437373f6f16d' and fs['trace_prework_guard.py']==PREWORK_SHA and fs['spm_trace_prework_guard.py']==PRODUCT_GUARD_SHA and fs['spm_kernel_exit_observer.py']==PRODUCT_ORACLE_SHA and fs['prework_probe.py']==LAUNCHER_SHA and fs['observe_prework_probe.py']==OBSERVER_SHA and fs['spm-build-pins.json']==provider.PINS_SHA and fs['spm-build-manifest.json']==provider.MANIFEST_SHA and fs['kernel-qualification-pins.json']==provider.KERNEL_PINS_SHA and fs['kernel-proof-summary.json']==provider.KERNEL_SUMMARY_SHA and fs['kernel_exit_observer.py']=='adef82c308ecf3c3ae9c898d9ae936121bac1cbed7ee79348710ce17f689e0bc','exact qualified guard and source files')
    for n,s in fs.items():g.read_regular(CODE/n,g.MIB,s)
    return p
EXPIRY_FILES=('expiry-host-before-fetch.json','expiry-host-before-benign-zip.json','expiry-host-after-provider.json','expiry-host-before-container.json','expiry-before-approval.json','expiry-before-probe.json','expiry-after-probe.json')
def validate_expiry_chain(records):
    g.need(type(records) is list and len(records)==len(EXPIRY_FILES),'exact complete UTC chain inventory')
    for value in records:g.need(value==live.evaluate('batch',value['observed_utc_epoch_ns']),'exact live UTC admission record')
    times=[r['observed_utc_epoch_ns'] for r in records]
    g.need(times==sorted(times),'actual ordered host and same-job standalone probe expiry records')
    return records
def expiry_chain(workspace):
    w,_=root_paths(workspace)
    records=validate_expiry_chain([g.unique_json(g.read_regular(w/n,4096)) for n in EXPIRY_FILES])
    g.need(live.require_live('finish')['observed_utc_epoch_ns']>=records[-1]['observed_utc_epoch_ns'],'actual current UTC follows same-job proof')
    return records
def same_job_observation(workspace,observed_sha):
    w,_=root_paths(workspace);g.need(g.shape(observed_sha),'actual externally observed harmless prework result')
    ci=benign.ci_context();g.need(ci['job']=='spm-primary-kernel-exit-abba','exact reviewed dedicated job')
    raw=g.read_regular(w/observer.OBSERVED,g.MIB,observed_sha)
    v=observer.verify_observed_prework_probe(str(w),LAUNCHER_SHA,OBSERVER_SHA,ci,observed_sha)
    g.need(raw==g.canon(v)+b'\n' and v['kind']=='benign-prework-kernel-exit-observed-v1' and v['returncode']==0 and v['ci']==ci and v['ptrace_revision']==kernel.REVISION and v['kernel_exit_stop_observed'] is True and g.shape(v['ptrace_evidence_sha256']),'actual same job direct kernel-stop harmless positive return')
    return ci
def provider_proof(workspace,provider_sha):
    w,_=root_paths(workspace);g.need(g.shape(provider_sha),'actual host-authenticated provider digest')
    v=g.unique_json(g.read_regular(w/'spm-provider.json',8*g.MIB,provider_sha))
    g.need(provider.verify_provider(v) is True and provider.verify_kernel_qualification(w/'kernel-qualification.zip') is True and provider.validate_expanded(w/'expanded-evidence.zip') is True,'actual source/qualification and independently verified prior harmless proof')
    return v
def expected_approval(workspace,plan_sha,observed_sha,provider_sha):
    plan(workspace,plan_sha);ci=same_job_observation(workspace,observed_sha);provider_proof(workspace,provider_sha);expiry=expiry_chain(workspace)
    return {'kind':'spm-kernel-exit-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':SCOPE,'source':provider.SOURCE,'source_tree':provider.SOURCE_TREE,'full_commit':provider.FULL_HEAD,'full_tree':provider.FULL_TREE,'pair_commit':provider.BUILD,'pair_tree':provider.BUILD_TREE,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'prework_guard_sha256':PREWORK_SHA,'observer_sha256':OBSERVER_SHA,'prework_observed_sha256':observed_sha,'provider_sha256':provider_sha,'pair_pins_sha256':provider.PINS_SHA,'prior_failed_commit':provider.FAILED,'prior_failed_tree':provider.FAILED_TREE,'allocator':'single-arena','sequence':SEQUENCE,'prework_protocol':h.PREWORK_PROTOCOL,'ptrace_revision':kernel.REVISION,'prior_kernel_qualification_sha256':provider.KERNEL_PINS_SHA,'kernel_compact_proof_sha256':provider.KERNEL_SUMMARY_SHA,'product_guard_sha256':PRODUCT_GUARD_SHA,'product_oracle_sha256':PRODUCT_ORACLE_SHA,'expiry_chain':expiry,'ci':ci}
def validate_runtime_approval(workspace,plan_sha,approval_sha,observed_sha,provider_sha):
    _,proof=root_paths(workspace);raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    g.need(raw==g.canon(expected_approval(workspace,plan_sha,observed_sha,provider_sha))+b'\n','exact consumed reviewed runtime approval envelope')
    return True
