"""Original reviewed first-ref control-plane binding, not a detached approval issuer.

The root approves exact child/tree/source set externally before first ref.
This module binds actual CI/checkout and readonly source/arm context only.
No caller-supplied runtime pins, generic workload, network or product launch.
"""
import os,pathlib,re,stat,subprocess,json
import recovery_guard as g
import river_old_static_identity as historical_identity
import river_timed_static_identity as timed_identity
BRANCH='refs/heads/validation/corpus-riverbench-typed-historical-timed-protected-20270101'
JOB='corpus-riverbench-protected-correctness'
CODE=pathlib.Path(__file__).resolve(strict=True).parent
ROOT=CODE.parents[2] if CODE!=pathlib.Path('/bench-db') else None
NAME='riverbench-runtime-source.json'
PARENT='819c77fa3094b2f69e70d172a73c1705d0f04db6'
PARENT_TREE='b8ba791794f49a7fc3637c6c3da9a5de7b91fb9b'
PROVIDER_SET_SHA='524b23dabaec128fd506983cb72f803512f9c936d521df8749287f4cee77c2cb'
HISTORICAL_CURRENT_STOCK_SHA=historical_identity.CURRENT_STOCK_PROOF['sha256']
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
    g.need(type(x) is dict and x.get('created') is True and x.get('deleted') is False and x.get('forced') is False and x.get('before')=='0'*40 and x.get('ref')==BRANCH and x.get('after')==os.environ.get('GITHUB_SHA') and g.shape(x.get('after'),40),'exact first-created branch ref before/after')
    return True
TIMED_GATE_SHA='eefae93bb0df1b64d360b49bddb4cccfed88adc597e39b58e11386a0adaff4fa'
TIMED_STOCK_HASH_ONLY={'run': 53023925624, 'head': '7906772558428e5e05ae5f3e0683eceba30cd911', 'tree': '80e3ee6dbd21bfd50705493b898e08a0295b964c', 'proof_bytes': 44258, 'proof_sha256': 'd6fe8208b791eca43f45e7221452ba8e8e25e79f8df50b455e2507eb13650e7c', 'all_required_actual_success': True, 'release_skipped': True, 'artifact_count': 0, 'native_authority': False}
TIMED_RUNTIME_STOCK_BINDING={'kind': 'same-head-timed-compiler-stock-independent-actual-hash-only-v1', 'stock_proof_sha256': 'd6fe8208b791eca43f45e7221452ba8e8e25e79f8df50b455e2507eb13650e7c', 'stock_proof_bytes': 44258, 'provider_set_sha256': '524b23dabaec128fd506983cb72f803512f9c936d521df8749287f4cee77c2cb', 'timed_stock_projection_sha256': '79d118f82d5bfd7a3d309ab9e130ead65afafc7da375b560b0db1bea9331e39c', 'timed_pair_projection_sha256': 'c9d831650859e2d08d5553259e48f76b4b271505e3e01d12988e7972bb56fa45', 'head': '7906772558428e5e05ae5f3e0683eceba30cd911', 'tree': '80e3ee6dbd21bfd50705493b898e08a0295b964c', 'stock_run': 53023925624, 'pair_run': 53023925772, 'required_job_ids': [164183638072, 164183638315, 164183638407, 164183638457], 'release_skip_job_ids': [164183640586, 164192191610], 'artifact_count': 0, 'actual_first_attempt': True, 'native_authority': False}
HARD_V2_MANIFEST_SHA='1ef7acda4d6995505288f12b912bb13858f8fb29eb58b1c66dd3324c9467279b'
HARD_V2_REVIEW_SHA=['cd5d0440ed6457eedd8512267dc9e2752f7356a1b08b93c198bce717a70001fd', '61a73fc72d05f83ce8ff24d56a5ac81567509b65063c6de27d53339dd848b609']
def active_timed_projection(gate_bytes,static_bytes,provider_bytes):
    # Exact source projection only. Root approves the exact reviewed child
    # and first-created ref externally. No local approval is granted here.
    g.need(type(gate_bytes) is type(provider_bytes) is bytes and g.sha(gate_bytes)==TIMED_GATE_SHA and g.sha(provider_bytes)==PROVIDER_SET_SHA,'exact immutable new timed gate and provider bytes')
    x=g.unique_json(gate_bytes);p=timed_identity.pins(static_bytes);v=g.unique_json(provider_bytes)
    fields=('run','head','tree','artifact','zip','roles','prior_proofs','raw_total','member_count')
    g.need(x['timed_compiler']=={k:p[k] for k in fields} and x['timed_compiler_stock']==TIMED_STOCK_HASH_ONLY and (p['head'],p['tree'])==(TIMED_STOCK_HASH_ONLY['head'],TIMED_STOCK_HASH_ONLY['tree']),'new timed active pair and same-head stock projection')
    g.need(x['kind']=='riverbench-historical-timed-protected-final-source-projection-v1' and x['launch_enabled'] is True and x['provider_pin_sha256']==PROVIDER_SET_SHA and x['runtime_stock_binding']==TIMED_RUNTIME_STOCK_BINDING and x['root_authorization'] is None and x['timed_executed'] is False and x['performance_claim'] is False and x['hard_draft_v2_manifest_sha256']==HARD_V2_MANIFEST_SHA and x['hard_draft_v2_review_sha256']==HARD_V2_REVIEW_SHA,'exact reviewed final source, prior source proof and external root boundary')
    g.need(type(v) is dict and set(v)=={'renewed_build','renewed_kernel','pair','on_actual','off_actual','on_static','off_static','full_source','stable_stock','current_stock','river_byte_qualification','matched_compiler_stock','timed_compiler_stock','old_actual_correctness','old_correctness_stock'},'exact fifteen provider groups')
    stock=v['timed_compiler_stock'];pair=v['pair'];binding=TIMED_RUNTIME_STOCK_BINDING
    def compact_sha(y):return g.sha((json.dumps(y,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
    g.need(compact_sha(stock)==binding['timed_stock_projection_sha256'] and compact_sha(pair)==binding['timed_pair_projection_sha256'],'exact independent timed pair and stock provider projections')
    for z,run in ((stock,binding['stock_run']),(pair,binding['pair_run'])):
        r=z['run'];c=z['commit'];g.need(r['id']==run and type(r['run_attempt']) is int and r['run_attempt']==1 and r['event']=='push' and r['status']=='completed' and r['conclusion']=='success' and r['head_sha']==c['sha']==p['head'] and c['tree']==p['tree'] and c['parents']==['c488ccf8c06819e51d739878225f368909c0ad56'],'exact successful same timed compiler head and stock source, first attempt')
    jobs=stock['jobs'];g.need(len(jobs)==6 and {j['id'] for j in jobs if j['conclusion']=='success'}==set(binding['required_job_ids']) and {j['id'] for j in jobs if j['conclusion']=='skipped'}==set(binding['release_skip_job_ids']) and stock['artifacts']==[] and all(not j['steps'] for j in jobs if j['conclusion']=='skipped'),'all four actual stock jobs, release skips and zero artifact')
    a=pair['artifacts'];g.need(len(pair['jobs'])==1 and pair['jobs'][0]['id']==164183638468 and pair['jobs'][0]['conclusion']=='success' and len(a)==1 and a[0]['id']==p['artifact'] and a[0]['size_in_bytes']==p['zip']['bytes'] and a[0]['digest']=='sha256:'+p['zip']['sha256'] and a[0]['expired'] is False,'exact active matched static artifact only')
    return {'timed_gate_sha256':TIMED_GATE_SHA,'timed_static_projection_sha256':timed_identity.PIN_SHA,'active_timed_compiler':x['timed_compiler'],'timed_compiler_stock':TIMED_STOCK_HASH_ONLY,'runtime_stock_binding':TIMED_RUNTIME_STOCK_BINDING,'provider_set_sha256':PROVIDER_SET_SHA}
def timed_projection():
    return active_timed_projection(g.read_regular(CODE/'RIVER-TIMED-RUNTIME-GATE.json',g.MIB,TIMED_GATE_SHA),g.read_regular(CODE/'RIVER-TIMED-STATIC-PINS.json',g.MIB,timed_identity.PIN_SHA),g.read_regular(CODE/'RIVER-HISTORICAL-PINS.json',g.MIB,PROVIDER_SET_SHA))
def hard_gate():
    # Full exact gate for existing independently replayed provider verification.
    # Root must independently approve and create the exact first ref; source
    # gate and static proof alone do not grant runtime authority.
    timed_projection()
    return g.unique_json(g.read_regular(CODE/'RIVER-TIMED-RUNTIME-GATE.json',g.MIB,TIMED_GATE_SHA))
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
    active=timed_projection()
    return {'kind':'riverbench-historical-timed-runtime-source-observed-v2','ci':ci,'branch':BRANCH,'head':ci['head_sha'],'tree':tree,'parent':PARENT,'parent_tree':PARENT_TREE,'source_set_sha256':source,'reviewed_paths_sha256':paths_sha,'active_timed_projection':active,'historical_correctness_gate_sha256':g.sha(g.read_regular(CODE/'RIVER-HISTORICAL-OLD-GATE.json',g.MIB)),'historical_stable_stock_proof_sha256':STABLE_STOCK_SHA,'historical_current_stock_proof_sha256':HISTORICAL_CURRENT_STOCK_SHA,'byte_qualification_public_projection_sha256':BYTE_PUBLIC_PROJECTION_SHA,'byte_qualification_original_independent_proof_sha256':BYTE_ORIGINAL_INDEPENDENT_PROOF_SHA,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA,'control_plane':'reviewed-first-ref-push; external-root-approval-required'}
def prepare_host():
    import expiry_chain as expiry
    g.need(ROOT is not None,'host source context only')
    ci,tree,paths_sha=_host_identity()
    source=source_set(full=True)
    g.read_regular(CODE/'RIVER-HISTORICAL-PINS.json',g.MIB,PROVIDER_SET_SHA)
    active=timed_projection()
    # Prior correctness source/static proofs are historical prerequisites only.
    historical_identity.check_prior(g.read_regular(CODE/'RIVER-CURRENT-RCC-RAW-PROOF.json',g.MIB,historical_identity.PINS['proofs'][0]),g.read_regular(CODE/'RIVER-CURRENT-ORDINARY-RAW-PROOF.json',g.MIB,historical_identity.PINS['proofs'][1]))
    g.read_regular(CODE/'HISTORICAL-STABLE-STOCK-PROOF.json',g.MIB,STABLE_STOCK_SHA)
    historical_identity.check_stock(g.read_regular(CODE/'CURRENT-STOCK-PROOF.json',g.MIB,HISTORICAL_CURRENT_STOCK_SHA))
    g.read_regular(CODE/'RIVER-BYTE-QUALIFICATION-PROOF.json',g.MIB,BYTE_PUBLIC_PROJECTION_SHA)
    g.read_regular(CODE/'RENEWED-KERNEL-PROOF.json',g.MIB,RENEWED_SHA)
    record=_record(ci,tree,source,paths_sha)
    g.need(record['active_timed_projection']==active,'exact new active timed projection before source receipt')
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
    active=timed_projection();g.need(x['active_timed_projection']==active,'exact active timed source context')
    runtime={'head':x['head'],'tree':x['tree'],'source_set_sha256':source,'active_timed_projection':active,'timed_compiler_stock_proof_sha256':TIMED_STOCK_HASH_ONLY['proof_sha256'],'runtime_stock_binding':TIMED_RUNTIME_STOCK_BINDING,'renewed_actual_proof_sha256':RENEWED_SHA,'provider_set_sha256':PROVIDER_SET_SHA}
    g.need(all(g.shape(runtime[k]) for k in ('source_set_sha256','timed_compiler_stock_proof_sha256','renewed_actual_proof_sha256','provider_set_sha256')) and g.shape(runtime['head'],40) and g.shape(runtime['tree'],40),'exact observed runtime identity only; root first-ref approval external')
    return {'record':x,'raw':raw,'sha256':g.sha(raw),'runtime':runtime}
