"""Pure exact current product timing artifact authority projection.
Historical old original and nested raw are separate, never live launch permission."""
from pathlib import Path
import json,hashlib,datetime,time
SOURCE=Path(__file__).resolve().parent
PINS_SHA='999d10105a4d85028289c511a48d658e5232cd30b40a88585ee1578c9801eefe'
EXPECTED_LIVE_ARTIFACT_IDS=frozenset([17890916823,18261161685,18261531411,18261875814,18292570543,18294027193,18294164442,18294839941,18296255932,18297405093,18331775104,18333121201])
EARLIEST_LIVE_ARTIFACT_ID=18292570543
ACTIVE_ROLE_ARTIFACT_ID=18333121201
HEADROOM={'batch':900,'arm':185,'finish':0}
def need(x,m):
    if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(b):
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError('duplicate JSON key')
            d[k]=v
        return d
    return json.loads(b,object_pairs_hook=unique)
def pins():
    need(PINS_SHA is not None,'HOLD: actual historical-version source/stock/live authority not frozen')
    b=(SOURCE/'INITIAL-BUILD-B-CURRENT-PINS.json').read_bytes();need(sha(b)==PINS_SHA,'exact current provider source pins');return parse(b)
STOCK_GROUPS={'current_stock','current_stock_original_attempt'}
def run_projection(r,stock):
    keys=('id','workflow_id','path','head_sha','head_branch','event','run_attempt','status','conclusion')
    if stock:keys+=('created_at','run_started_at','updated_at')
    return {n:r[n] for n in keys}
def jobs_projection(j,stock):
    need(j['total_count']==len(j['jobs']),'exact complete provider jobs')
    keys=('id','run_id','head_sha','name','status','conclusion')
    steps=('name','status','conclusion')
    if stock:
        keys+=('run_attempt','started_at','completed_at','runner_id','runner_name','labels')
        steps+=('number','started_at','completed_at')
    return [{**{n:x[n] for n in keys},'steps':[{n:s[n] for n in steps} for s in x['steps']]} for x in sorted(j['jobs'],key=lambda x:x['id'])]
def project(raw,group):
    stock=group in STOCK_GROUPS
    expected={'run','jobs','artifacts','commit'}|({'attempt2_run','attempt2_jobs'} if group=='current_stock' else set())
    need(set(raw)==expected,'exact fixed provider resources; both stock attempts only')
    r,j,a,c=[raw[n] for n in ('run','jobs','artifacts','commit')]
    need(a['total_count']==len(a['artifacts']),'exact complete provider artifacts')
    out={'run':run_projection(r,stock),'jobs':jobs_projection(j,stock),'artifacts':[{**{n:x[n] for n in ('id','name','size_in_bytes','digest','created_at','expires_at','expired')},'workflow_run':{n:x['workflow_run'][n] for n in ('id','head_sha','head_branch')}} for x in sorted(a['artifacts'],key=lambda x:x['id'])],'commit':{'sha':c['sha'],'tree':c['tree']['sha'],'parents':[p['sha'] for p in c['parents']]}}
    if group=='current_stock':
        a2=run_projection(raw['attempt2_run'],True)
        need(a2['run_attempt']==2 and r['run_attempt']==2 and all(a2[n]==out['run'][n] for n in a2 if n!='created_at') and jobs_projection(raw['attempt2_jobs'],True)==out['jobs'],'actual latest attempt2 and exact attempt-specific job projection')
        out['attempt2_run']=a2 # actual attempt-specific creation time differs from latest overall run creation
    if stock:
        need(r['id']==52971221723 and r['path']=='.github/workflows/ci.yml' and r['run_attempt']==(2 if group=='current_stock' else 1) and r['conclusion']==('success' if group=='current_stock' else 'failure') and r['status']=='completed' and not out['artifacts'],'exact terminal current stock original failure and compensating success; no artifact')
    return out
def verify_meta(raw):
    expected=pins();need(set(raw)==set(expected),'all exact required artifact/source groups')
    actual={k:project(x,k) for k,x in raw.items()};need(actual==expected,'exact current provider run/jobs/steps/artifacts/source metadata and all live flags')
    return compact()
def compact():
    p=pins();out={k:{'run':v['run']['id'],'head':v['commit']['sha'],'tree':v['commit']['tree'],'jobs':[j['id'] for j in v['jobs']],'artifacts':[{k:x[k] for k in ('id','size_in_bytes','digest','created_at','expires_at')} for x in v['artifacts']]} for k,v in p.items()}
    need(type(EXPECTED_LIVE_ARTIFACT_IDS) is frozenset and {x['id'] for v in out.values() for x in v['artifacts']}==EXPECTED_LIVE_ARTIFACT_IDS,'exact separately reviewed complete live source/stock/role/renewal IDs')
    need(len(p['pair']['artifacts'])==1 and p['pair']['artifacts'][0]['id']==ACTIVE_ROLE_ARTIFACT_ID,'exact new active historical-version pair only')
    return out
def epoch(s):return int(datetime.datetime.fromisoformat(s.removesuffix('Z')+'+00:00').timestamp())*1_000_000_000
def evaluate(stage,now_ns):
    need(stage in HEADROOM and type(now_ns) is int,'exact UTC stage')
    out=[];earliest=None
    for v in compact().values():
        for x in v['artifacts']:
            a,b=epoch(x['created_at']),epoch(x['expires_at']);need(a<=now_ns<b and b-now_ns>=HEADROOM[stage]*1_000_000_000,'all exact required provider artifacts live with headroom')
            out.append({'id':x['id'],'created_utc':x['created_at'],'expires_utc':x['expires_at'],'remaining_ns':b-now_ns})
            if earliest is None or b<earliest[0]:earliest=(b,x['id'])
    need(type(EARLIEST_LIVE_ARTIFACT_ID) is int and earliest[1]==EARLIEST_LIVE_ARTIFACT_ID,'exact reviewed earliest still-required artifact lifetime, not old original authority')
    return {'stage':stage,'observed_ns':now_ns,'required_headroom_s':HEADROOM[stage],'earliest_live_container':earliest[1],'artifacts':sorted(out,key=lambda x:x['id']),'current_benign_authority':18296255932,'current_kernel_qualification':18297405093,'historical_original_not_current_authority':18205206873}
def all_live(stage):return evaluate(stage,time.time_ns())
