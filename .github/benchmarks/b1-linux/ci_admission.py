"""Strict source-pinned same-job admission for paired benchmark batches."""
from __future__ import annotations
import os, pathlib
import benign_probe as benign
import observe_probe as observer
import recovery_guard as g

CODE=pathlib.Path('/bench-code')
GUARD_SHA='1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'
LAUNCHER_SHA='e0c1e8e7dd116c2fcf3b7f5793874bf27229149e2e950e6f87f24704dad073b4'
OBSERVER_SHA='c6b40835cbc77241711fdf48d37847bf98c4fc61de7431de43ac45b8f44c921a'
AUTH_REF='independent-linux-ci-exit-readiness-product-abba-v1'
SEQUENCE=['off','on','on','off']
SCOPE={'p1':'P1 one sequential ABBA under unchanged caps','b1':'B1 one sequential ABBA under unchanged caps'}
PAIR={'p1':'a65063a7a8d2690210c9af6c2d4ff00da59c98a42a03b243ac3ce5e9b2743ac3','b1':'a9d212ca2a49f81607a3724039a8d1f4412d8fab38aca887ab4199eda46f1e97'}
SOURCE={'p1':('e1eb44d4a9df05af3882a1a103f7188e8d06052c','4cff88055c936702ed93ebdf155639670d725c69'),'b1':('15e5c979dc1fb4e18b0238903ed5572051a0ef30','d10336bf97218502930784edc752587bbcebcce3')}
BASE_FILES={'recovery_guard.py','benign_probe.py','observe_probe.py','ci_admission.py','paired_batch.py','arm_runner.py','prepare_sources.py'}
def required_files(lane):
    out=BASE_FILES|{lane+'_adapter.py',lane+'-provider.json'}
    return out|({'b1-build-proof.json','b1-admission.json'} if lane=='b1' else set())
def root_paths(workspace,lane):
    p=pathlib.Path(workspace);g.need(str(p)=='/bench' and p.resolve(strict=True)==p and p.is_dir() and not p.is_symlink(),'exact canonical dedicated CI scratch')
    g.need(lane in PAIR and pathlib.Path(__file__).resolve(strict=True)==CODE/'ci_admission.py' and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact read-only reviewed source mount')
    return p,p/(lane+'-batch-proof')
def plan(workspace,lane,plan_sha,pair,provider,scope):
    root_paths(workspace,lane)
    g.need(g.shape(plan_sha) and pair==PAIR[lane] and scope==SCOPE[lane],'exact approved lane scope')
    raw=g.read_regular(CODE/(lane+'-plan.json'),g.MIB,plan_sha);p=g.unique_json(raw)
    req={'kind':'triplebit-paired-ci-reviewed-plan-v1','authorization_ref':AUTH_REF,'lane':lane,'source':SOURCE[lane][0],'source_tree':SOURCE[lane][1],'pair_evidence_sha256':pair,'ordinary_proof_sha256':provider,'scope':scope,'allocator':'single-arena','sequence':SEQUENCE,'synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':benign.LIMITS}
    g.need(type(p) is dict and set(p)==set(req)|{'files'} and all(p[k]==v for k,v in req.items()),'exact root-reviewed plan and unchanged resource limits')
    files=p['files'];g.need(type(files) is dict and set(files)==required_files(lane),'exact reviewed source inventory')
    g.need(files['recovery_guard.py']==GUARD_SHA and files['benign_probe.py']==LAUNCHER_SHA and files['observe_probe.py']==OBSERVER_SHA and files[lane+'-provider.json']==provider,'exact guard, probe, provider source pins')
    for name,h in files.items():g.read_regular(CODE/name,g.MIB,h)
    return p
def admitted_observation(workspace,observed_sha):
    g.need(g.shape(observed_sha),'external actual observer digest required')
    ci=benign.ci_context()
    path=pathlib.Path(workspace)/observer.OBSERVED
    raw=g.read_regular(path,g.MIB,observed_sha)
    x=observer.verify_observed_probe(str(workspace),GUARD_SHA,LAUNCHER_SHA,OBSERVER_SHA,ci)
    g.need(raw==g.canon(x)+b'\n','actual same-job independent observer evidence')
    return ci
def expected_approval(workspace,lane,plan_sha,observed_sha,pair,provider,scope):
    plan(workspace,lane,plan_sha,pair,provider,scope);ci=admitted_observation(workspace,observed_sha)
    return {'kind':'triplebit-paired-ci-runtime-admission-v1','authorization_ref':AUTH_REF,'lane':lane,'scope':scope,'plan_sha256':plan_sha,'guard_sha256':GUARD_SHA,'observer_sha256':OBSERVER_SHA,'probe_observed_sha256':observed_sha,'ordinary_proof_sha256':provider,'pair_evidence_sha256':pair,'allocator':'single-arena','sequence':SEQUENCE,'ci':ci}
def validate_runtime_approval(workspace,lane,plan_sha,approval_sha,observed_sha,pair,provider,scope):
    _,proof=root_paths(workspace,lane);g.need(g.shape(approval_sha),'actual batch admission digest')
    raw=g.read_regular(proof/'approval.json',g.MIB,approval_sha)
    p=expected_approval(workspace,lane,plan_sha,observed_sha,pair,provider,scope)
    g.need(raw==g.canon(p)+b'\n','exact actual runtime admission')
    return True
