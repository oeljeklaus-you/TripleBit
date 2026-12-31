"""Additional authorization envelope for one diagnostic arm; no qualification or performance."""
import pathlib, os
import recovery_guard as g
import finite_admission as c
import finite_scope as scope
import finite_first_error as d
CODE=pathlib.Path('/bench-code')
ORIGINAL_PLAN='4a2ebe19fa9dac136e37eb5ad3560ed57921c91ae3d1a94e61a84e2fef83c367'
PARENT='3469d9b3f8724226a9ec7fee5d0ea26e4573420a'
PARENT_TREE='74b757743ea8b9e6db7de11ae7b7539ed6bf6804'
AUTH='independent-linux-ci-private-finite-write-smf-first-error-diagnostic-v4'
FILES={'finite_first_error.py','finite_first_error_guard.py','finite_first_error_admission.py','finite_first_error_arm.py','finite_first_error_outer.py','finite_first_error_verify.py','run_first_error.sh'}
def verify_plan(workspace,plan_sha,diag_sha):
    c.root_paths(workspace);g.need(plan_sha==ORIGINAL_PLAN and g.shape(diag_sha),'exact retained qualification plan and separately pinned diagnostic plan')
    c.plan(workspace,plan_sha)
    raw=g.read_regular(CODE/'finite-first-error-plan.json',g.MIB,diag_sha);p=g.unique_json(raw)
    req={'kind':'finite-first-error-reviewed-plan-v1','authorization_ref':AUTH,'parent':PARENT,'parent_tree':PARENT_TREE,'original_plan_sha256':ORIGINAL_PLAN,'role':d.ROLE,'index':d.INDEX,'group':'u-diagnostic','stack':'default16','fixed_bursts':128,'accepted_per_burst':2,'qualification':False,'performance_claim':False,'no_automatic_merge':True,'prior_protected_run':52913282405,'prior_protected_hold':True,'same_job_standalone_prework_required':True,'limits':c.benign.LIMITS,'child_diagnostic_bytes':d.CHILD_TOTAL,'outer_diagnostic_bytes':d.OUTER_TOTAL}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()) and raw==g.canon(p)+b'\n','exact distinct narrow diagnostic plan')
    fs=p['files'];g.need(type(fs) is dict and set(fs)==FILES and all(g.shape(v) for v in fs.values()),'all exact supplemental diagnostic source bytes')
    for n,h in fs.items():g.read_regular(CODE/n,g.MIB,h)
    return p
def binding(approval_sha,provider_sha,observed_sha,diag_sha,ci):
    g.need(all(g.shape(x) for x in (approval_sha,provider_sha,observed_sha,diag_sha)) and c.benign.valid_ci(ci) and ci['job']=='stable-maps-benign','exact same-job bound diagnostic admission')
    return {'role':d.ROLE,'index':d.INDEX,'approval_sha256':approval_sha,'provider_sha256':provider_sha,'prework_observed_sha256':observed_sha,'diagnostic_plan_sha256':diag_sha,'original_plan_sha256':ORIGINAL_PLAN,'ci':ci}
def outer_path(workspace):
    w,_=c.root_paths(workspace);return w/'finite-first-error-outer'
