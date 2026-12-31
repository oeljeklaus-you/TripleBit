"""Strict authenticated host provider and ZIP admission; never run the helper here."""
import argparse,hashlib,json,os,pathlib,stat,zipfile
from io import BytesIO
import live_expiry as expiry
BUILD_HEAD='a30caf61ef15fb8a60347f24b99ade0a9108ea71'
BUILD_BRANCH='validation/original-benign-renewal-build-only-20261231'
RUN=52883470375
JOB=163717615753
ARTIFACT=18296255932
ZIP_SHA='5ae3e003d24c7019a8fc982a2fb4326c9133125eeceb9c5983732a4673519087'
MEMBERS={'benign_prework':('c34fcbb31861303a09025bc2ec8411770c0a17e610ac7970d3e6f824ec70f445',16352),'build-proof.json':('cc5fcf9437e6ef7f34cb5853a59b3ba0aed3cfa7c9ba4ba436d8f54c74ec231d',834),'SHA256SUMS':('fac6c758f4ced16db44b23623ec3e9b87096d07a0f8a5f98b284ec67a95a6548',164)}
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args();meta=pathlib.Path(a.metadata);w=pathlib.Path(a.workspace)
    expiry.require_live('batch')
    run=load(meta/'run.json');jobs=load(meta/'jobs.json');arts=load(meta/'artifacts.json');commit=load(meta/'commit.json')
    need(run['id']==RUN and run['workflow_id']==473803332 and run['head_sha']==BUILD_HEAD and run['head_branch']==BUILD_BRANCH and run['event']=='push' and run['run_attempt']==1 and run['status']=='completed' and run['conclusion']=='success','actual exact first-attempt successful build-only provider run')
    need(jobs['total_count']==1 and len(jobs['jobs'])==1,'exact sole provider build job')
    j=jobs['jobs'][0];need(j['id']==JOB and j['run_id']==RUN and j['head_sha']==BUILD_HEAD and j['name']=='benign-build-only' and j['status']=='completed' and j['conclusion']=='success' and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'actual exact successful compiler-only provider job')
    need([s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Build fixed harmless source (never execute helper)','Upload exact benign build-only artifact','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'],'exact reviewed compile-only six steps')
    need(arts['total_count']==1 and len(arts['artifacts'])==1,'exact sole provider build artifact')
    x=arts['artifacts'][0];need(x['id']==ARTIFACT and x['name']=='original-benign-renewal-build-only-'+BUILD_HEAD and x['size_in_bytes']==3871 and x['digest']=='sha256:'+ZIP_SHA and x['expired'] is False and x['created_at']==expiry.CREATED_UTC and x['expires_at']==expiry.EXPIRES_UTC and x['workflow_run']['id']==RUN and x['workflow_run']['head_sha']==BUILD_HEAD and x['workflow_run']['head_branch']==BUILD_BRANCH,'exact provider artifact pins')
    need(commit['sha']==BUILD_HEAD and commit['tree']['sha']=='9b17f9722f4326b67bb1f970d878cd9246676b58' and [p['sha'] for p in commit['parents']]==['e99a05861144e15dfca458d19d52655bb84757f0'],'exact reviewed compile-only source tree and sole parent')
    expiry.require_live('batch')
    raw=pathlib.Path(a.zip).read_bytes();need(len(raw)==3871 and sha(raw)==ZIP_SHA,'exact ZIP readback')
    data={}
    with zipfile.ZipFile(BytesIO(raw)) as z:
        need(len(z.infolist())==3 and set(z.namelist())==set(MEMBERS),'exact archive inventory')
        for i in z.infolist():
            digest,size=MEMBERS[i.filename];need(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1 and i.file_size==size,'exact safe flat member')
            b=z.read(i);need(len(b)==size and sha(b)==digest,'exact reviewed archive member bytes');data[i.filename]=b
    need(data['SHA256SUMS']==''.join(f'{MEMBERS[n][0]}  {n}\n' for n in ('benign_prework','build-proof.json')).encode(),'canonical checksums')
    proof=json.loads(data['build-proof.json']);need(proof['native_executed'] is False and proof['product_native_executed'] is False and proof['benchmark_executed'] is False and proof['binary']=={'sha256':MEMBERS['benign_prework'][0],'size':MEMBERS['benign_prework'][1]} and proof['ci']=={'run_id':str(RUN),'run_attempt':'1','head_sha':BUILD_HEAD,'job':'benign-build-only'},'exact compiler proof, no native')
    out=w/'prework-benign-input';need(not out.exists() and not out.is_symlink(),'fresh exact input');out.mkdir(mode=0o700)
    for n,b in {**data,'artifact.zip':raw}.items():
        f=out/n;f.write_bytes(b);f.chmod(0o500 if n=='benign_prework' else 0o400)
    expiry.require_live('batch')
    print(json.dumps({'kind':'benign-compile-only-provider-verification-v1','run_id':RUN,'job_id':JOB,'artifact_id':ARTIFACT,'head_sha':BUILD_HEAD,'zip_sha256':ZIP_SHA,'zip_size':3871,'members':MEMBERS,'product_native_executed':False,'native_executed':False},sort_keys=True))
if __name__=='__main__':main()
