"""Original reviewed first-ref control-plane binding, not a detached approval issuer.

The root approves exact child/tree/source set externally before first ref.
This module binds actual CI/checkout and readonly source/arm context only.
No caller-supplied runtime pins, generic workload, network or product launch.
"""
import os,pathlib,re,stat,subprocess
import recovery_guard as g
import river_current_static_identity as identity
BRANCH='refs/heads/validation/corpus-riverbench-typed-current-protected-correctness-v3-20261231'
JOB='corpus-riverbench-protected-correctness'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
ROOT=CODE.parents[2] if CODE!=pathlib.Path('/bench-db') else None
NAME='riverbench-runtime-source.json'
PARENT='f3c2013534443b2e687f06d8e19e3155566ba3cc'
PARENT_TREE='2b736caba3d927d84ab0779c311ae495a9bc04b6'
PROVIDER_SET_SHA='d9f3b63cc4ae177e4afae800c8a3c6dcdeb491a565f60c582f06724a4a3dea57'
CURRENT_STOCK_SHA=identity.CURRENT_STOCK_PROOF['sha256']
STABLE_STOCK_SHA='dc29e534e9f85a3111f3da2cf6fa004fef19c0b5c91ae3e2c82baeafc2d1c75d'
BYTE_PUBLIC_PROJECTION_SHA='8b1d1b89c0b8331b004406bc3c8ef169ec00d493584ea80dba80424a3619aa44'
BYTE_ORIGINAL_INDEPENDENT_PROOF_SHA='48301148a28774ef002a79ca38476409b59cee65ba24da48686f24c0e8db1796' # external private proof digest metadata only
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
    g.need(normal.valid_ci(ci) and os.environ.get('GITHUB_REF')==BRANCH and ci['job']==JOB and ci['run_attempt']=='1','exact historical first dedicated CI schema/branch/job')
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
    return {'kind':'riverbench-typed-runtime-source-observed-v1','ci':ci,'branch':BRANCH,'head':ci['head_sha'],'tree':tree,'parent':PARENT,'parent_tree':PARENT_TREE,'source_set_sha256':source,'reviewed_paths_sha256':paths_sha,'active_static_proof_sha256':identity.PINS['proofs'],'static_zip_sha256':identity.PINS['zip']['sha256'],'stable_stock_proof_sha256':STABLE_STOCK_SHA,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'byte_qualification_public_projection_sha256':BYTE_PUBLIC_PROJECTION_SHA,'byte_qualification_original_independent_proof_sha256':BYTE_ORIGINAL_INDEPENDENT_PROOF_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA,'control_plane':'reviewed-first-ref-push; external-root-approval-required'}
def prepare_host():
    import expiry_chain as expiry
    g.need(ROOT is not None,'host source context only')
    ci,tree,paths_sha=_host_identity()
    source=source_set(full=True)
    g.read_regular(CODE/'RIVER-CURRENT-PINS.json',g.MIB,PROVIDER_SET_SHA)
    identity.check_prior(g.read_regular(CODE/'RIVER-CURRENT-RCC-RAW-PROOF.json',g.MIB,identity.PINS['proofs'][0]),g.read_regular(CODE/'RIVER-CURRENT-ORDINARY-RAW-PROOF.json',g.MIB,identity.PINS['proofs'][1]))
    g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,STABLE_STOCK_SHA)
    identity.check_stock(g.read_regular(CODE/'CURRENT-STOCK-PROOF.json',g.MIB,CURRENT_STOCK_SHA))
    g.read_regular(CODE/'RIVER-BYTE-QUALIFICATION-PROOF.json',g.MIB,BYTE_PUBLIC_PROJECTION_SHA)
    g.read_regular(CODE/'RENEWED-KERNEL-PROOF.json',g.MIB,RENEWED_SHA)
    record=_record(ci,tree,source,paths_sha)
    expiry.write_immutable(path(),expiry.canonical(record))
    return require_authenticated_review()
def verify_observed_context(raw,ci,source,paths_sha):
    # Pure observed identity check, never approval or admission.
    x=g.unique_json(raw)
    g.need(type(x) is dict and g.shape(x.get('tree'),40) and raw==g.canon(_record(ci,x['tree'],source,paths_sha))+b'\n','exact actual source-context schema and immutable CI/source identity')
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
    runtime={'head':x['head'],'tree':x['tree'],'source_set_sha256':source,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA}
    g.need(all(g.shape(runtime[k]) for k in ('source_set_sha256','current_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')) and g.shape(runtime['head'],40) and g.shape(runtime['tree'],40),'exact observed runtime identity only; root first-ref approval external')
    return {'record':x,'raw':raw,'sha256':g.sha(raw),'runtime':runtime}
