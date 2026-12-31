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
PARENT='8ff8e3977d86a5f61d9ef497afe3f0be6e9bb286'
PARENT_TREE='85becf89a67898052e1bf2db6d074e67d4e8b77d'
PROVIDER_SET_SHA='999d10105a4d85028289c511a48d658e5232cd30b40a88585ee1578c9801eefe'
CURRENT_STOCK_SHA='6f7295c77f1c4954ef25ad8a8016b5420a6c102119da1f204aa86a315e7345dc'
CANDIDATE_SOURCE_STOCK_SHA='e721bd81563f34dd80f9b72c180e533b6077e07bbdd2a1914a4843063a146cad'
CANDIDATE_FOCUSED_SHA='501c4a409e53d75677785b69093a5594a4f05eb81836e9a8b134390ec83532bc'
RENEWED_SHA='c1b7700b309e66917d47e8f71280b5e16797edaac1d358db6881c2d635787ef8'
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
    return {'kind':'initial-build-b-runtime-source-observed-v1','ci':ci,'branch':identity.BRANCH,'head':ci['head_sha'],'tree':tree,'parent':PARENT,'parent_tree':PARENT_TREE,'source_set_sha256':source,'reviewed_paths_sha256':paths_sha,'original_guard_pins_sha256':identity.ORIGINAL_GUARD_PINS_SHA,'plan_sha256':identity.PLAN_SHA,'active_static_proof_sha256':identity.ACTUAL_STATIC_PINS['independent_raw_proof_sha256'],'stable_stock_proof_sha256':identity.STABLE_HISTORY_PROOF_SHA,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'candidate_source_stock_proof_sha256':CANDIDATE_SOURCE_STOCK_SHA,'candidate_focused_proof_sha256':CANDIDATE_FOCUSED_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA,'control_plane':'reviewed-first-ref-push; external-root-approval-required'}
def prepare_host():
    import expiry_chain as expiry
    g.need(ROOT is not None,'host source context only')
    ci,tree,paths_sha=_host_identity()
    source=source_set(full=True)
    g.read_regular(CODE/'INITIAL-BUILD-B-CURRENT-PINS.json',g.MIB,PROVIDER_SET_SHA)
    g.read_regular(CODE/'INITIAL-BUILD-B-PAIR-STATIC-PROOF.json',g.MIB,identity.ACTUAL_STATIC_PINS['independent_raw_proof_sha256'])
    g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,identity.STABLE_HISTORY_PROOF_SHA)
    g.read_regular(CODE/'INITIAL-BUILD-B-CURRENT-STOCK-PROOF.json',g.MIB,CURRENT_STOCK_SHA)
    g.read_regular(CODE/'INITIAL-BUILD-B-SOURCE-STOCK-PROOF.json',g.MIB,CANDIDATE_SOURCE_STOCK_SHA)
    g.read_regular(CODE/'INITIAL-BUILD-B-FOCUSED-PROOF.json',g.MIB,CANDIDATE_FOCUSED_SHA)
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
    runtime={'head':x['head'],'tree':x['tree'],'source_set_sha256':source,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'candidate_source_stock_proof_sha256':CANDIDATE_SOURCE_STOCK_SHA,'candidate_focused_proof_sha256':CANDIDATE_FOCUSED_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA}
    identity.runtime_pins(runtime)
    return {'record':x,'raw':raw,'sha256':g.sha(raw),'runtime':runtime}
