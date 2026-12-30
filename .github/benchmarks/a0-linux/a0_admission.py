"""Strict one-cell A0 public synthetic CI admission and exact provider proof.
No network, native execution, generic command line, or new authorization.
"""
from __future__ import annotations
import os,pathlib
import recovery_guard as g
import benign_probe as common
import benign_input_probe as inp
import observe_input_probe as input_observer
import pipe_guard as pg
import pipe_proof as pp
import a0_input as a
import a0_artifact_verify as art

CODE=pathlib.Path('/bench-code')
AUTH_REF='independent-linux-ci-a0-bounded-input-abba-v1'
SOURCE=art.SOURCE
TREE=art.TREE
PROVIDER_SHA='0a35cfcf85637748c2af425a83c4a9f64a730f46224f75f5a4685ba495ad71ae'
ART_VERIFY_SHA='429a8ccf285adf9aa248b6e5640a64341c9d864d3490008172d82a58b8d0ce73'
MANIFEST_SHA='711c7aeb77f6d7507e51fd062ce00e6e69598788e9e5069302c8c2e12a4aca9f'
CHECKSUM_SHA='89e1ed1a7e5e7abc44d9e8511a269475984829012b1372f8f9c63eebfc4446cf'
SEQUENCE=['off','on','on','off']
BINARIES={
 'off':(3010048,'e8c2bd629fdb3364c9da28a44fd117e398d846f810c25c88549e4b9ebc4aa8bf'),
 'on':(3046136,'6acb93a5d2b3683583f8d89ad6a8c2707134546691ade76a4f269e2478784f55'),
}
ORDINARY={162490756642:('container','success'),162490757122:('sanitizer','success'),162490757235:('build (ubuntu-latest)','success'),162490757497:('build (macos-latest)','success'),162490758850:('release-artifacts','skipped'),162521570577:('publish-release','skipped')}
DEDICATED={162490755746:('strict-sanitizer','success'),162490756167:('correctness (ubuntu-latest, on)','success'),162490756193:('correctness (macos-latest, off)','success'),162490756220:('correctness (ubuntu-latest, off)','success'),162490756266:('correctness (macos-latest, on)','success'),162509722663:('paired-artifact','success')}
NEED=g.need

def validate_provider(raw):
    NEED(g.sha(raw)==PROVIDER_SHA,'exact root-reviewed actual provider bytes')
    v=g.unique_json(raw)
    NEED(type(v) is dict and set(v)=={'kind','ordinary','dedicated'} and v['kind']=='a0-actual-public-ci-and-artifact-proof-v1','exact provider proof scope')
    for key,run,jobs in [('ordinary',52521187823,ORDINARY),('dedicated',52521187927,DEDICATED)]:
        x=v[key]
        NEED(type(x) is dict and set(x)==({'run','jobs'}|({'artifacts'} if key=='dedicated' else set())),'exact proof inventory')
        NEED(x['run']=={'id':run,'head_sha':SOURCE,'head_branch':art.BRANCH,'run_attempt':1,'event':'push','status':'completed','conclusion':'success'},'exact terminal green CI run')
        NEED(type(x['jobs']) is list and len(x['jobs'])==len(jobs) and set(z['id'] for z in x['jobs'])==set(jobs),'exact required job inventory')
        for z in x['jobs']:
            name,conclusion=jobs[z['id']]
            NEED(z=={'id':z['id'],'name':name,'head_sha':SOURCE,'run_id':run,'run_attempt':1,'status':'completed','conclusion':conclusion},'exact applicable job success/skipped')
    expected={'id':art.ARTIFACT,'name':art.NAME,'size_in_bytes':art.ZIP_SIZE,'digest':'sha256:'+art.ZIP_SHA,'expired':False,'created_at':'2026-12-29T13:07:24Z','expires_at':'2027-01-05T13:07:23Z','workflow_run':{'id':art.RUN,'repository_id':1478038091,'head_repository_id':1478038091,'head_branch':art.BRANCH,'head_sha':SOURCE}}
    NEED(v['dedicated']['artifacts']==[expected],'exact original paired qualified provider artifact')
    return True

def scope(cell):return 'A0 '+cell+' one sequential ABBA under unchanged caps'
def paths(workspace,cell):
    p=common.Paths.from_arg(workspace).workspace
    NEED(cell in a.SCHEDULE_PINS and pathlib.Path(__file__).resolve(strict=True)==CODE/'a0_admission.py' and os.statvfs(CODE).f_flag&os.ST_RDONLY,'exact dedicated CI source/scratch and cell')
    return p,p/('a0-'+cell+'-batch-proof')
def plan(workspace,cell,plan_sha):
    paths(workspace,cell);c=a.build_cell(cell)
    raw=g.read_regular(CODE/'a0-plan.json',g.MIB,plan_sha);x=g.unique_json(raw)
    req={'kind':'a0-reviewed-bounded-input-ci-plan-v1','authorization_ref':AUTH_REF,'cell':cell,'scope':scope(cell),'source':SOURCE,'tree':TREE,'provider_sha256':PROVIDER_SHA,'artifact_id':art.ARTIFACT,'artifact_zip_sha256':art.ZIP_SHA,'manifest_sha256':MANIFEST_SHA,'input_sha256':c.sha256,'input_bytes':len(c.stream),'sequence':SEQUENCE,'allocator':'single-arena','synthetic_only':True,'no_merge_or_release':True,'first_attempt_only':True,'limits':common.LIMITS}
    NEED(type(x) is dict and set(x)==set(req)|{'files'} and all(x[k]==v for k,v in req.items()),'exact externally reviewed one-cell plan')
    files=x['files'];fixed={**inp.FIXED_SOURCES,'a0-provider.json':PROVIDER_SHA,'a0_artifact_verify.py':ART_VERIFY_SHA}
    external=inp.EXTERNAL_SOURCES|{'a0_admission.py','a0_arm_runner.py','a0_batch.py'}
    NEED(type(files) is dict and set(files)==set(fixed)|external and all(g.shape(v) for v in files.values()) and all(files[k]==v for k,v in fixed.items()),'exact reviewed source inventory and stable pins')
    for n,h in files.items():g.read_regular(CODE/n,g.MIB,h)
    NEED(validate_provider(g.read_regular(CODE/'a0-provider.json',g.MIB,PROVIDER_SHA)),'actual read-only qualified provider proof')
    return x

def input_pins(plan):
    return inp.check_source_shape({k:v for k,v in plan['files'].items() if k in set(inp.FIXED_SOURCES)|inp.EXTERNAL_SOURCES})
def observations(workspace,pl,observed_sha):
    pins=input_pins(pl);ci=common.ci_context();pr=inp.Paths.from_arg(workspace)
    raw=g.read_regular(pr.observed,g.MIB,observed_sha)
    q=input_observer.verify_observed_input_probe(workspace,pins,ci)
    NEED(raw==g.canon(q)+b'\n' and q['sources']==pins and q['ci']==ci,'actual same-job independent input qualification')
    out=inp.output_probe(pr,pins,ci,q['output_probe_sha256'])
    return ci,out
def expected_approval(workspace,cell,plan_sha,observed_sha):
    pl=plan(workspace,cell,plan_sha);ci,out=observations(workspace,pl,observed_sha)
    return {'kind':'a0-ci-runtime-admission-v1','authorization_ref':AUTH_REF,'scope':scope(cell),'cell':cell,'plan_sha256':plan_sha,'provider_sha256':PROVIDER_SHA,'input_probe_observed_sha256':observed_sha,'output_probe_observed_sha256':out,'input_sha256':pl['input_sha256'],'sequence':SEQUENCE,'allocator':'single-arena','ci':ci}

class Adapter:
    protocol_kind=pg.A0_KIND
    def __init__(self,workspace,cell,index,plan_sha,approval_sha,observed_sha):
        work,proof=paths(workspace,cell)
        NEED(type(index) is int and 0<=index<4,'fixed arm index')
        self.work=work;self.proof=proof;self.cell_name=cell;self.index=index;self.mode=SEQUENCE[index]
        self.plan_sha=plan_sha;self.approval_sha=approval_sha;self.observed_sha=observed_sha
        self.scope=scope(cell);self.allocator='single-arena';self.art=work/'a0-artifact'
        self.binary=self.art/('a0-worker-'+self.mode);self.argv=[str(self.binary)]
        self.binary_size,self.binary_sha=BINARIES[self.mode]
        c=common.Paths.from_arg(work);b=inp.Paths.from_arg(work)
        self.artifact_roots=(self.art,proof,c.proof,c.output,b.proof,b.output,*(work/f'a0-{cell}-arm-{i}' for i in range(index)))
    def verify_ordinary_ci(self):
        return validate_provider(g.read_regular(CODE/'a0-provider.json',g.MIB,PROVIDER_SHA))
    def verify_runtime_approval(self):
        raw=g.read_regular(self.proof/'approval.json',g.MIB,self.approval_sha)
        NEED(raw==g.canon(expected_approval(str(self.work),self.cell_name,self.plan_sha,self.observed_sha))+b'\n','exact actual same-job approved batch')
        return True
    def verify_input_probe(self):
        plan_=plan(str(self.work),self.cell_name,self.plan_sha)
        observations(str(self.work),plan_,self.observed_sha);return True
    def verify_output_probe(self):
        # Input observation verifier independently checks exact output-only gate.
        return self.verify_input_probe()
    def verify_provenance(self):
        NEED(self.verify_ordinary_ci() and self.verify_runtime_approval(),'exact CI and observed input admission')
        NEED(self.art.resolve(strict=True)==self.art and self.art.is_dir() and not self.art.is_symlink(),'fixed qualified artifact path')
        m=art.verify_extracted(self.art)
        NEED(art.sha(self.art/'manifest.json')==MANIFEST_SHA and art.sha(self.art/'SHA256SUMS')==CHECKSUM_SHA and m['files'][self.binary.name]=={'size':self.binary_size,'sha256':self.binary_sha} and self.binary.resolve(strict=True)==self.binary,'exact actual qualified paired bytes')
        return True
    def verify_receipts(self,stdout,stderr,protocol):
        NEED(pp.validate_a0(a.build_cell(self.cell_name),self.mode,stdout,stderr,protocol),'independent complete exact source-specific receipts')
        return {'verified':True,'protocol':protocol,'source':SOURCE,'artifact_zip_sha256':art.ZIP_SHA,'synthetic_only':True}
