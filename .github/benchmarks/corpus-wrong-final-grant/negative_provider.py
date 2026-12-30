"""Exact fourth provider qualification and strict UTC. Static raw verification only."""
import sys
sys.path.insert(1,'/bench-code')
import argparse,json,pathlib,time
import recovery_guard as g
import corpus_provider as base
import offline_verify as old_offline
import expiry_chain as immutable
import prepare_benign_input as original
import live_expiry as live
CODE=pathlib.Path(__file__).resolve(strict=True).parent
V5_RUN=52845902271
V5_JOB=163591025628
V5_ART=18280043462
V5_HEAD='2d593c1d79a131822a63bd524b9bb52d1c9de60b'
V5_TREE='73c67b479b55d365a0a6d89e8139ab3b5fbf1a99'
V5_PARENT='a86a8f3d433f02995cca0c6ecf7c5ba760e328f8'
V5_BRANCH='validation/corpus-input-benign-qualify-canonical-fd-20261231'
V5_SIZE=44832
V5_SHA='db12d1084a6025327680cce8ddd86b49cb01b8fe8b88f40d572f05c2ef2b0b80'
V5_CREATED='2026-12-30T21:43:23Z'
V5_EXPIRES='2027-01-06T21:43:21Z'
V5_SOURCE_SET='dd9528556d04fe7cfb0d16d1b3fb59203281dae4ab810f469e958d83dc9aa543'
V5_CI={'head_sha':V5_HEAD,'run_id':str(V5_RUN),'run_attempt':'1','job':'corpus-input-benign-qualify'}
def expected():
    return {'run':V5_RUN,'job':V5_JOB,'artifact':V5_ART,'head':V5_HEAD,'tree':V5_TREE,'parent':V5_PARENT,'zip_bytes':V5_SIZE,'zip_sha256':V5_SHA,'created_at':V5_CREATED,'expires_at':V5_EXPIRES}
def verify_meta(m):
    r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    g.need(r['id']==V5_RUN and r['workflow_id']==474906886 and r['path']=='.github/workflows/corpus-input-benign-qualify.yml' and r['head_sha']==V5_HEAD and r['head_branch']==V5_BRANCH and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success' and r['event']=='push','exact V5 first actual provider run')
    g.need(j['total_count']==len(j['jobs'])==1,'exact V5 sole job')
    j=j['jobs'][0];g.need(j['id']==V5_JOB and j['run_id']==V5_RUN and j['head_sha']==V5_HEAD and j['name']==V5_CI['job'] and j['status']=='completed' and j['conclusion']=='success','exact V5 qualified job')
    g.need([s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Verify exact reviewed standalone source scope','Authenticate exactly three live harmless provider artifacts','Prepare exact existing isolated Linux image','Original harmless gate then fixed synthetic pre-fork refusals and positive capability','Preserve independent harmless corpus evidence including HOLD','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'exact V5 nine steps')
    g.need(a['total_count']==len(a['artifacts'])==1,'exact V5 sole artifact')
    a=a['artifacts'][0];g.need(a['id']==V5_ART and a['size_in_bytes']==V5_SIZE and a['digest']=='sha256:'+V5_SHA and a['workflow_run']['head_sha']==V5_HEAD and a['workflow_run']['head_branch']==V5_BRANCH and a['workflow_run']['id']==V5_RUN and a['name']==f'fixed-synthetic-corpus-qualification-{V5_HEAD}-{V5_RUN}' and a['expired'] is False and a['created_at']==V5_CREATED and a['expires_at']==V5_EXPIRES,'exact actual fourth artifact metadata')
    g.need(c['sha']==V5_HEAD and c['tree']['sha']==V5_TREE and [x['sha'] for x in c['parents']]==[V5_PARENT],'exact V5 source')
    return expected()
def verify_original_meta(m):
    r,j,a,c=[m[k] for k in ('run','jobs','artifacts','commit')]
    g.need(r['id']==original.RUN and r['workflow_id']==473803332 and r['head_sha']==original.BUILD_HEAD and r['head_branch']==original.BUILD_BRANCH and r['event']=='push' and r['run_attempt']==1 and r['status']=='completed' and r['conclusion']=='success','exact actual original first compiler-only provider')
    g.need(j['total_count']==len(j['jobs'])==1,'exact original sole job')
    j=j['jobs'][0];g.need(j['id']==original.JOB and j['run_id']==original.RUN and j['head_sha']==original.BUILD_HEAD and j['name']=='benign-build-only' and j['status']=='completed' and j['conclusion']=='success' and [s['name'] for s in j['steps']]==['Set up job','Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Build fixed harmless source (never execute helper)','Upload exact benign build-only artifact','Post Run actions/checkout@11d5960a326750d5838078e36cf38b85af677262','Complete job'] and all(s['status']=='completed' and s['conclusion']=='success' for s in j['steps']),'exact original six compiler-only steps')
    g.need(a['total_count']==len(a['artifacts'])==1,'exact original sole artifact')
    a=a['artifacts'][0];g.need(a['id']==original.ARTIFACT and a['name']=='b1-prework-benign-build-only-'+original.BUILD_HEAD and a['size_in_bytes']==3872 and a['digest']=='sha256:'+original.ZIP_SHA and a['expired'] is False and a['created_at']==live.CREATED_UTC and a['expires_at']==live.EXPIRES_UTC and a['workflow_run']['id']==original.RUN and a['workflow_run']['head_sha']==original.BUILD_HEAD and a['workflow_run']['head_branch']==original.BUILD_BRANCH,'exact original provider artifact pins')
    g.need(c['sha']==original.BUILD_HEAD and c['tree']['sha']=='3329b9647cd8a61d404a716a7e8d2bd5ff92a154' and [p['sha'] for p in c['parents']]==['0e58d233a9469933db5e0aff179f9ef7f19d9efb'],'exact original source tree and sole parent')
    return True
def evaluate_all(stage,now):
    r=base.evaluate_all(stage,now)
    g.need(live.epoch_ns(V5_CREATED)<=now<live.epoch_ns(V5_EXPIRES) and live.epoch_ns(V5_EXPIRES)-now>=live.HEADROOM[stage]*10**9,'exact fourth artifact live and headroom')
    return {**r,'prior_v5':{'id':V5_ART,'created':V5_CREATED,'expires':V5_EXPIRES}}
def all_live(stage):return evaluate_all(stage,time.time_ns())
def verify_raw(raw):
    g.need(len(raw)==V5_SIZE and g.sha(raw)==V5_SHA and g.sha(g.read_regular(base.CODE/'reviewed-files.sha256',g.MIB))==V5_SOURCE_SET,'exact previously reviewed V5 raw/source')
    a=old_offline.verify(raw,V5_SHA,V5_CI)
    g.need(a['actual_positive'] is True and a['actual_prefork_refusals']==3 and a['negative_handshake_qualified'] is False and a['real_corpus_access_qualified'] is False and a['product_native_executed'] is False and a['performance_claim'] is False,'actual prior fixed positive only')
    return a
def verify_prior(w,digest):
    path=w/'negative-prior';g.need({x.name for x in path.iterdir()}=={'positive.zip','provider.json'},'exact prior qualification inventory')
    raw=immutable.read_immutable(path/'provider.json',g.MIB,digest)
    return verify_prior_bytes(raw,immutable.read_immutable(path/'positive.zip',g.MIB,V5_SHA))
def verify_prior_bytes(raw,zip_raw):
    x=g.unique_json(raw)
    a=verify_raw(zip_raw)
    g.need(raw==immutable.canonical(x) and set(x)=={'kind','provider','prior_actual','expiry_before','expiry_after'} and x['kind']=='fixed-prior-V5-provider-v1' and x['provider']==expected() and x['prior_actual']==a,'exact prior compact proof')
    before=x['expiry_before']['earliest']['observed_utc_epoch_ns'];after=x['expiry_after']['earliest']['observed_utc_epoch_ns']
    g.need(x['expiry_before']==evaluate_all('batch',before) and x['expiry_after']==evaluate_all('batch',after) and before<=after,'exact actual prior provider UTC')
    return x
def main():
    p=argparse.ArgumentParser();p.add_argument('--metadata',required=True);p.add_argument('--zip',required=True);p.add_argument('--workspace',required=True);a=p.parse_args();w=pathlib.Path(a.workspace);m=pathlib.Path(a.metadata)
    before=all_live('batch');meta={n:g.unique_json(g.read_regular(m/f'{n}.json',g.MIB)) for n in ('run','jobs','artifacts','commit')};prov=verify_meta(meta)
    raw=g.read_regular(pathlib.Path(a.zip),g.MIB,V5_SHA);verified=verify_raw(raw)
    root=w/'negative-prior';g.need(not root.exists() and not root.is_symlink(),'fresh prior raw output');root.mkdir(mode=0o700)
    immutable.write_immutable(root/'positive.zip',raw)
    out=immutable.canonical({'kind':'fixed-prior-V5-provider-v1','provider':prov,'prior_actual':verified,'expiry_before':before,'expiry_after':all_live('batch')})
    immutable.write_immutable(root/'provider.json',out);g.need(verify_prior(w,g.sha(out)),'actual prior V5 verification');print(g.sha(out))
if __name__=='__main__':main()
