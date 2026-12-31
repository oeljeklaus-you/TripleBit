"""Original reviewed first-ref control-plane binding, not a detached approval issuer.

The root approves exact child/tree/source set externally before first ref.
This module binds actual CI/checkout and readonly source/arm context only.
No caller-supplied runtime pins, generic workload, network or product launch.
"""
import os,pathlib,re,stat,subprocess
import recovery_guard as g
import river_old_static_identity as identity
BRANCH='refs/heads/validation/corpus-riverbench-typed-historical-old-protected-correctness-20270101'
JOB='corpus-riverbench-protected-correctness'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
ROOT=CODE.parents[2] if CODE!=pathlib.Path('/bench-db') else None
NAME='riverbench-runtime-source.json'
PARENT='4b4623b7c3f3a5335c88f83bcd053171b0e6fc85'
PARENT_TREE='06b9d3cf97b4df1ced67fde7292b9721f89c561f'
PROVIDER_SET_SHA='122ebc68a5402013d76e640c9aaced89d198367f241e1ccebc2c220b1e2f08bd'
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
def first_created_event():
    g.need(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','first created push only')
    p=pathlib.Path(os.environ['GITHUB_EVENT_PATH'])
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        s=os.fstat(fd);g.need(stat.S_ISREG(s.st_mode) and 0<s.st_size<=g.MIB,'bounded real provider event')
        data=b''
        while len(data)<=g.MIB:
            block=os.read(fd,min(65536,g.MIB+1-len(data)))
            if not block:break
            data+=block
        g.need(len(data)==s.st_size and os.fstat(fd).st_size==s.st_size,'complete exact provider event bytes')
    finally:os.close(fd)
    x=g.unique_json(data)
    g.need(type(x) is dict and x.get('created') is True and x.get('deleted') is False and x.get('before')=='0'*40 and x.get('ref')==BRANCH and x.get('after')==os.environ.get('GITHUB_SHA') and g.shape(x.get('after'),40),'exact first-created branch ref before/after')
    return True
def hard_gate():
    # Exact reviewed public-safe proof projection; external root first-ref approval remains separate.
    x=g.unique_json(g.read_regular(CODE/'RIVER-HISTORICAL-OLD-GATE.json',g.MIB))
    fixed=g.unique_json("{\"kind\":\"riverbench-historical-typed-prior-projection-v1\",\"matched_compiler\":{\"run\":53013891675,\"job\":164150160635,\"head\":\"bdf403b590d47764883734807821f94635e1b77a\",\"tree\":\"19390ac5876090e15766b649c0071e8ead2038b1\",\"artifact\":18350311246,\"zip\":{\"bytes\":6500304,\"sha256\":\"01ac4d95a1de6b8f8c7c2b9d355a7129721e7cf02015bfdb6bca0d40da88efa9\"},\"proof_sha256\":[\"9dc6944f1377a75a0c28ea87a893d9caec1eaf0cce0d8f14895f0efa981eaf43\",\"752e5c856720d75f34041dd43490d2359205e5c71102e0ce42c75f82e4afa0a3\"],\"old\":{\"commit\":\"4b7f88dbe75af122e3491b1eb15a2daa6ca31e60\",\"archive\":{\"bytes\":5133970,\"sha256\":\"66f03aa8cdae37f812610206b7d3e28a85888e4371c21d5551e723ce83388e80\"},\"helper\":{\"bytes\":180216,\"sha256\":\"66286ee0421dfbbcef2f23aca13b93c223ea6a93ac50bf289c543d188630d53b\"},\"binary\":{\"bytes\":2762872,\"sha256\":\"c6e03a4d5b5eb12a4107d1a3b250dae4650e3bb7c0f887b053aeed903c5ddfd8\"}},\"current\":{\"commit\":\"c488ccf8c06819e51d739878225f368909c0ad56\",\"archive\":{\"bytes\":5379290,\"sha256\":\"e471fe44395349fea518189b4f204b9c8386295e5fca0fc45677b361ce53abde\"},\"helper\":{\"bytes\":180216,\"sha256\":\"66286ee0421dfbbcef2f23aca13b93c223ea6a93ac50bf289c543d188630d53b\"},\"binary\":{\"bytes\":2892696,\"sha256\":\"b5cc4e93b3af97821415947d76f20bd3a2a08d0d9e5801a747db27c2cc14586c\"}},\"native_executed\":false,\"real_data_used\":false,\"performance_claim\":false},\"current_actual_correctness\":{\"run\":53000979384,\"job\":164106807629,\"head\":\"4b4623b7c3f3a5335c88f83bcd053171b0e6fc85\",\"artifact\":18343689098,\"zip\":{\"bytes\":352806,\"sha256\":\"4df8455ad934ad03d8397c41a5bdecdb845db49b895deb3e0bde79dfe81d737f\"},\"proof_sha256\":[\"f899658d29617ff5ed01aaf4d33eef31df03eef701af6fccbc11154932cb1972\",\"25b243294cd8c964288b7583269f2adfae7b58ba34844cd2e62f04d04560f775\"],\"binary\":{\"bytes\":2892696,\"sha256\":\"b5cc4e93b3af97821415947d76f20bd3a2a08d0d9e5801a747db27c2cc14586c\"},\"graph\":82424,\"typed_bag_rows\":108021,\"reference_sha256\":\"6c84fa640f4ff9ac0ab524717f09b3a5896b0231e2d5079985d546980814fc0e\",\"performance_claim\":false},\"current_correctness_stock\":{\"run\":53000979212,\"proof_sha256\":\"759b3a5289b6e4e4a1f60c5cb52e572fe742856ea6560b9bfa1ab41dcc47d3e7\"},\"matched_compiler_stock\":{\"run\":53013891314,\"head\":\"bdf403b590d47764883734807821f94635e1b77a\",\"tree\":\"19390ac5876090e15766b649c0071e8ead2038b1\",\"proof_sha256\":\"6789178cbc362e705f5ba48840aa257d31b51a8bc3c9c300e5e78caab6e7d5f8\",\"all_required_actual_success\":true,\"release_skipped\":true,\"artifact_count\":0},\"provider_pin_sha256\":\"122ebc68a5402013d76e640c9aaced89d198367f241e1ccebc2c220b1e2f08bd\",\"root_authorization\":null,\"launch_enabled\":true,\"old_typed_correctness\":null,\"performance_claim\":false}")
    g.need(type(x) is dict and g.canon(x)==g.canon(fixed),'exact prior proof hash, corpus and role projection')
    g.need(x['launch_enabled'] is True and g.shape(x['provider_pin_sha256']) and PROVIDER_SET_SHA==x['provider_pin_sha256'],'exact matched stock and provider authority pins')
    s=x['matched_compiler_stock']
    g.need(type(s) is dict and set(s)=={'run','head','tree','proof_sha256','all_required_actual_success','release_skipped','artifact_count'} and s['run']==53013891314 and s['head']==identity.PINS['head'] and s['tree']==identity.PINS['tree'] and g.shape(s['proof_sha256']) and s['all_required_actual_success'] is True and s['release_skipped'] is True and type(s['artifact_count']) is int and s['artifact_count']==0,'exact matched compiler actual stock proof projection required')
    return x
def _host_identity():
    g.need(ROOT is not None and os.environ.get('GITHUB_EVENT_NAME')=='push','reviewed first push host only')
    first_created_event();hard_gate()
    ci=ci_context();head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
    g.need(head==ci['head_sha'] and g.shape(tree,40) and git('show','-s','--format=%P','HEAD').decode().strip()==PARENT and git('rev-parse',PARENT+'^{tree}').decode().strip()==PARENT_TREE,'actual exact checkout and one reviewed historical parent')
    g.need(not git('status','--porcelain'),'clean exact actual source checkout')
    want=g.read_regular(CODE/'reviewed-paths.txt',g.MIB)
    actual=('\n'.join(sorted(git('diff','--name-only','--no-renames',PARENT,head).decode('ascii').splitlines()))+'\n').encode('ascii')
    g.need(want==actual and not git('diff','--check',PARENT,head),'exact reviewed changed path inventory')
    return ci,tree,g.sha(want)
def _record(ci,tree,source,paths_sha):
    return {'kind':'riverbench-typed-runtime-source-observed-v1','ci':ci,'branch':BRANCH,'head':ci['head_sha'],'tree':tree,'parent':PARENT,'parent_tree':PARENT_TREE,'source_set_sha256':source,'reviewed_paths_sha256':paths_sha,'active_static_proof_sha256':identity.PINS['matched_proofs'],'old_static_role':'riverbench-old','old_stock_and_current_correctness_projection_sha256':g.sha(g.read_regular(CODE/'RIVER-HISTORICAL-OLD-GATE.json',g.MIB)),'static_zip_sha256':identity.PINS['zip']['sha256'],'stable_stock_proof_sha256':STABLE_STOCK_SHA,'current_stock_proof_sha256':CURRENT_STOCK_SHA,'byte_qualification_public_projection_sha256':BYTE_PUBLIC_PROJECTION_SHA,'byte_qualification_original_independent_proof_sha256':BYTE_ORIGINAL_INDEPENDENT_PROOF_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA,'control_plane':'reviewed-first-ref-push; external-root-approval-required'}
def prepare_host():
    import expiry_chain as expiry
    g.need(ROOT is not None,'host source context only')
    ci,tree,paths_sha=_host_identity()
    source=source_set(full=True)
    g.read_regular(CODE/'RIVER-HISTORICAL-PINS.json',g.MIB,PROVIDER_SET_SHA)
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
    hard_gate()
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
