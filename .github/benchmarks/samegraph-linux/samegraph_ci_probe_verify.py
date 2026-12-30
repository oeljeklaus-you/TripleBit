"""Independent local verification of actual CI job-observed benign gate evidence."""
import os,pathlib,re
import recovery_guard as g
import observe_probe as o
import benign_probe as b

HERE=pathlib.Path(__file__).resolve().parent

def verify_probe(workspace):
    guard=os.environ.get('TRIPLEBIT_CI_GUARD_SHA256','')
    launcher=os.environ.get('TRIPLEBIT_CI_PROBE_SHA256','')
    observer=os.environ.get('TRIPLEBIT_CI_PROBE_OBSERVER_SHA256','')
    me=os.environ.get('TRIPLEBIT_CI_SAMEGRAPH_PROBE_VERIFY_SHA256','')
    for name,digest in (('recovery_guard.py',guard),('benign_probe.py',launcher),('observe_probe.py',observer),('samegraph_ci_probe_verify.py',me)):
        g.need(g.shape(digest),'exact independently reviewed source pin')
        g.read_regular(HERE/name,g.MIB,digest)
    g.need(os.environ.get('GITHUB_ACTIONS')=='true' and os.confstr('CS_GNU_LIBC_VERSION')=='glibc 2.41','same standard Linux CI and glibc runtime')
    ci={k:os.environ.get(v,'') for k,v in (('run_id','GITHUB_RUN_ID'),('run_attempt','GITHUB_RUN_ATTEMPT'),('head_sha','GITHUB_SHA'),('job','GITHUB_JOB'))}
    g.need(re.fullmatch('[1-9][0-9]*',ci['run_id']) is not None and ci['run_attempt']=='1' and g.shape(ci['head_sha'],40) and re.fullmatch('[A-Za-z0-9_-]{1,100}',ci['job']) is not None,'exact same first-attempt CI context')
    workspace=pathlib.Path(workspace)
    g.need(workspace.is_absolute() and workspace.resolve(strict=True)==workspace and workspace.is_dir() and not workspace.is_symlink(),'canonical CI scratch workspace')
    obs=o.verify_observed_probe(workspace,guard,launcher,observer,ci)
    raw=g.read_regular(workspace/'gate-probe-observed.json',g.MIB)
    g.need(g.unique_json(raw)==obs and obs['ci']==ci and obs['returncode']==0,'actual independently observed successful CI gate and same job')
    return {**obs,'observation_sha256':g.sha(raw)}
