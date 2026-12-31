"""Pure exact current product timing artifact authority projection.
Historical old original and nested raw are separate, never live launch permission."""
from pathlib import Path
import json,hashlib,datetime,time
SOURCE=Path(__file__).resolve().parent
PINS_SHA='8d1a1429169e5a776b6d798f59cf860e39e8deae36d5e0ea638cbbd841c01113'
EXPECTED_LIVE_ARTIFACT_IDS=frozenset({17890916823,18261161685,18261531411,18261875814,18292570543,18294027193,18294164442,18294839941,18296255932,18297405093,18358369376})
EARLIEST_LIVE_ARTIFACT_ID=18292570543
ACTIVE_ROLE_ARTIFACT_ID=18358369376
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
    def no_const(_):raise ValueError('invalid JSON constant')
    def finite_float(token):
        value=float(token);need(value==value and value not in (float('inf'),float('-inf')),'finite JSON number');return value
    need(type(b) is bytes and 0<len(b)<=1<<20,'bounded provider JSON')
    return json.loads(b.decode('utf-8','strict'),object_pairs_hook=unique,parse_constant=no_const,parse_float=finite_float)
def pins():
    need(PINS_SHA is not None,'HOLD: actual historical-version source/stock/live authority not frozen')
    b=(SOURCE/'MANDATORY-COUNT-CURRENT-PINS.json').read_bytes();need(sha(b)==PINS_SHA,'exact current provider source pins');return parse(b)
def project(raw):
    r,j,a,c=[raw[n] for n in ('run','jobs','artifacts','commit')]
    need(j['total_count']==len(j['jobs']) and a['total_count']==len(a['artifacts']),'exact complete provider inventory')
    return {'run':{n:r[n] for n in ('id','workflow_id','path','head_sha','head_branch','event','run_attempt','status','conclusion')},'jobs':[{**{n:x[n] for n in ('id','run_id','head_sha','name','status','conclusion')},'steps':[{n:s[n] for n in ('name','status','conclusion')} for s in x['steps']]} for x in sorted(j['jobs'],key=lambda x:x['id'])],'artifacts':[{**{n:x[n] for n in ('id','name','size_in_bytes','digest','created_at','expires_at','expired')},'workflow_run':{n:x['workflow_run'][n] for n in ('id','head_sha','head_branch')}} for x in sorted(a['artifacts'],key=lambda x:x['id'])],'commit':{'sha':c['sha'],'tree':c['tree']['sha'],'parents':[p['sha'] for p in c['parents']]}}
def verify_meta(raw):
    expected=pins();need(set(raw)==set(expected),'all exact required artifact/source groups')
    actual={k:project(x) for k,x in raw.items()};need(actual==expected,'exact current provider run/jobs/steps/artifacts/source metadata and all live flags')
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
