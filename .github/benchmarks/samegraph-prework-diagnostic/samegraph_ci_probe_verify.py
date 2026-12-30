"""Independent exact same-job SG standalone harmless prework proof; no sleep gate or B1 reuse."""
import os,pathlib,re
import recovery_guard as g
import benign_probe as b
import prework_guard as h
import prework_probe as p
import observe_prework_probe as v
HERE=pathlib.Path(__file__).resolve().parent

def verify_probe(workspace):
    guard=os.environ.get('TRIPLEBIT_CI_GUARD_SHA256','');normal_support=os.environ.get('TRIPLEBIT_CI_PROBE_SHA256','');me=os.environ.get('TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256','')
    pg=os.environ.get('TRIPLEBIT_CI_SG_PREWORK_GUARD_SHA256','');pl=os.environ.get('TRIPLEBIT_CI_SG_PREWORK_LAUNCHER_SHA256','');po=os.environ.get('TRIPLEBIT_CI_SG_PREWORK_OBSERVER_SHA256','');ps=os.environ.get('TRIPLEBIT_CI_SG_PREWORK_SOURCE_SHA256','');pd=os.environ.get('TRIPLEBIT_CI_SG_PREWORK_OBSERVED_SHA256','')
    g.need(guard==p.BASE_SHA and normal_support==p.NORMAL_SUPPORT_SHA and pg==p.PREWORK_SHA and ps==p.SOURCE_SHA and h.PREWORK_PROTOCOL=='samegraph-main-entry-grant-eof-v1','exact SG-only independently reviewed standalone prework guard/source')
    for name,digest in (('recovery_guard.py',guard),('benign_probe.py',normal_support),('samegraph_ci_probe_verify.py',me),('prework_guard.py',pg),('prework_probe.py',pl),('observe_prework_probe.py',po),('benign_prework.cpp',ps)):
        g.need(g.shape(digest),'exact independently reviewed code pin');g.read_regular(HERE/name,g.MIB,digest)
    ci=b.ci_context();workspace=pathlib.Path(workspace)
    g.need(workspace.is_absolute() and workspace.resolve(strict=True)==workspace and workspace.is_dir() and not workspace.is_symlink(),'canonical dedicated CI workspace')
    raw=g.read_regular(workspace/'prework-observer-normal-return.json',g.MIB,pd)
    pre=v.verify_observed_prework_probe(str(workspace),pl,po,ci,pd)
    g.need(raw==g.canon(pre)+b'\n' and pre['ci']==ci and pre['returncode']==0 and pre['kind']=='benign-prework-standalone-observed-v1','actual SG-only same-job positive standalone prework gate proof and outer observer normal returned bytes')
    return {'ci':ci,'prework_observation_sha256':pd,'prework_terminal_sha256':pre['terminal_sha256'],'prework_completion_sha256':pre['completion_candidate_sha256'],'prework_evidence_sha256':pre['prework_evidence_sha256']}
