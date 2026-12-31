"""Original reviewed first-ref control-plane binding, not a detached approval issuer.

The root approves exact child/tree/source set externally before first ref.
This module binds actual CI/checkout and readonly source/arm context only.
No caller-supplied runtime pins, generic workload, network or product launch.
"""
import os,pathlib,re,stat,subprocess
import recovery_guard as g
import historical_role_identity as identity
CODE=pathlib.Path(__file__).resolve(strict=True).parent
ROOT=CODE.parents[2] if CODE!=pathlib.Path('/bench-db') else None
NAME='historical-runtime-source.json'
PARENT='d8f8e5e2f359b0c4386f53128b84991cdf6a404a'
PARENT_TREE='5f77faee54f93ba74c971758f34f989eb915bc4a'
PROVIDER_SET_SHA='aa82e8568ec15995847ed8a7053bd9e85842ceb225e5a4a48b861e84297eaa6a'
CURRENT_STOCK_SHA='927d2ab62527a253cff5a227031079a1cbfc8b97e0f60e229b1c6293d47e6683'
RENEWED_SHA='c1b7700b309e66917d47e8f71280b5e16797edaac1d358db6881c2d635787ef8'
def require_final_pins():
    # These are source/proof identities only. They are not an authorization
    # token; external root review of the exact first-ref child/tree/source set
    # is mandatory, and no candidate self-hash or detached approval is minted.
    g.need(identity.shape(PROVIDER_SET_SHA) and identity.shape(CURRENT_STOCK_SHA),'HOLD missing exact active stock and refreshed provider pins')
def ci_context():
    import benign_probe as normal
    if ROOT is None:
        # Actual /bench-db product runtime must satisfy the unchanged
        # unprivileged, capability-free, isolated-loopback verifier.
        ci=normal.ci_context()
    else:
        # The reviewed GitHub host handles provider metadata and fixed opaque
        # transport before Docker; it is not the isolated product runtime.
        import host_transport as transport
        ci=transport.ci_context()
    g.need(normal.valid_ci(ci) and os.environ.get('GITHUB_REF')==identity.BRANCH and ci['job']==identity.JOB and ci['run_attempt']=='1','exact historical first dedicated CI schema/branch/job')
    return ci
def source_set(full=False):
    raw=g.read_regular(CODE/'reviewed-files.sha256',g.MIB)
    if full:
        rows=raw.decode('ascii').splitlines();names=[]
        for row in rows:
            m=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9_.-]+)',row);g.need(m is not None,'strict reviewed source pin row')
            digest,name=m.groups();names.append(name);g.read_regular(CODE/name,g.MIB,digest)
        g.need(names==sorted(set(names)) and set(names)=={x.name for x in CODE.iterdir()}-{'reviewed-files.sha256','reviewed-paths.txt'},'exact complete reviewed flat source inventory')
    return g.sha(raw)
def path():
    if ROOT is None:return pathlib.Path('/bench')/NAME
    return pathlib.Path(os.environ['RUNNER_TEMP']).resolve(strict=True)/NAME
def git(*argv):
    g.need(ROOT is not None and pathlib.Path.cwd().resolve(strict=True)==ROOT,'exact checked out historical host root')
    return subprocess.check_output(['git',*argv],cwd=ROOT,timeout=30)
def _host_identity():
    g.need(ROOT is not None and os.environ.get('GITHUB_EVENT_NAME')=='push','reviewed first push host only')
    ci=ci_context();head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
    g.need(head==ci['head_sha'] and g.shape(tree,40) and git('show','-s','--format=%P','HEAD').decode().strip()==PARENT and git('rev-parse',PARENT+'^{tree}').decode().strip()==PARENT_TREE,'actual exact checkout and one reviewed historical parent')
    g.need(not git('status','--porcelain'),'clean exact actual source checkout')
    want=g.read_regular(CODE/'reviewed-paths.txt',g.MIB)
    actual=('\n'.join(sorted(git('diff','--name-only','--no-renames',PARENT,head).decode('ascii').splitlines()))+'\n').encode('ascii')
    g.need(want==actual and not git('diff','--check',PARENT,head),'exact reviewed changed path inventory')
    return ci,tree,g.sha(want)
def _record(ci,tree,source,paths_sha):
    return {'kind':'scan-count-diagnostic-runtime-source-observed-v1','ci':ci,'branch':identity.BRANCH,'head':ci['head_sha'],'tree':tree,'parent':PARENT,'parent_tree':PARENT_TREE,'source_set_sha256':source,'reviewed_paths_sha256':paths_sha,'original_guard_pins_sha256':identity.ORIGINAL_GUARD_PINS_SHA,'plan_sha256':identity.PLAN_SHA,'active_static_proof_sha256':identity.ACTUAL_STATIC_PINS['independent_raw_proof_sha256'],'second_static_proof_sha256':identity.SECOND_STATIC_PROOF_SHA,'prior_historical_count_hold_proof_sha256':identity.PRIOR_HISTORICAL_COUNT_HOLD_SHA,'stable_stock_proof_sha256':identity.STABLE_HISTORY_PROOF_SHA,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA,'control_plane':'reviewed-first-ref-push; external-root-approval-required'}
def prepare_host():
    require_final_pins()
    import expiry_chain as expiry
    g.need(ROOT is not None,'host source context only')
    ci,tree,paths_sha=_host_identity()
    source=source_set(full=True)
    g.read_regular(CODE/'SCAN-COUNT-CURRENT-PINS.json',g.MIB,PROVIDER_SET_SHA)
    g.read_regular(CODE/'SCAN-COUNT-PAIR-STATIC-PROOF.json',g.MIB,identity.ACTUAL_STATIC_PINS['independent_raw_proof_sha256'])
    g.read_regular(CODE/'SCAN-COUNT-SECOND-STATIC-PROOF.json',g.MIB,identity.SECOND_STATIC_PROOF_SHA)
    g.read_regular(CODE/'SCAN-COUNT-PRIOR-HISTORICAL-HOLD-PROOF.json',g.MIB,identity.PRIOR_HISTORICAL_COUNT_HOLD_SHA)
    g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,identity.STABLE_HISTORY_PROOF_SHA)
    g.read_regular(CODE/'SCAN-COUNT-CURRENT-STOCK-PROOF.json',g.MIB,CURRENT_STOCK_SHA)
    g.read_regular(CODE/'HISTORICAL-COUNT-CURRENT-STOCK-PROOF.json',g.MIB,'8de0e5889cfb895946ffc6705ecb0b62af15351ba1042bf5d19d85f2d40100bc')
    g.read_regular(CODE/'RENEWED-KERNEL-PROOF.json',g.MIB,RENEWED_SHA)
    record=_record(ci,tree,source,paths_sha)
    expiry.write_immutable(path(),expiry.canonical(record))
    return require_authenticated_review()
def verify_observed_context(raw,ci,source,paths_sha):
    # Pure observed identity check, never approval or admission.
    x=identity.canonical_read(raw)
    g.need(type(x) is dict and g.shape(x.get('tree'),40) and raw==identity.canonical(_record(ci,x['tree'],source,paths_sha)),'exact actual source-context schema and immutable CI/source identity')
    return x
def require_authenticated_review():
    require_final_pins()
    import expiry_chain as expiry
    ci=ci_context()
    if ROOT is None:g.need(os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact readonly reviewed source mount')
    else:g.need(pathlib.Path.cwd().resolve(strict=True)==ROOT,'exact reviewed host checkout path')
    source=source_set()
    paths_sha=g.sha(g.read_regular(CODE/'reviewed-paths.txt',g.MIB))
    raw=expiry.read_immutable(path(),g.MIB)
    x=verify_observed_context(raw,ci,source,paths_sha)
    # Host context was issued only after exact Git/source pins and workflow
    # preflight. Root independently verifies actual provider head/tree against
    # externally approved candidate before first-ref and after run.
    runtime={'head':x['head'],'tree':x['tree'],'source_set_sha256':source,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA}
    identity.runtime_pins(runtime)
    return {'record':x,'raw':raw,'sha256':g.sha(raw),'runtime':runtime}
