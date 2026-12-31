"""Pure exact current product timing artifact authority projection.
Historical old original and nested raw are separate, never live launch permission."""
from pathlib import Path
import json,hashlib,datetime,time
SOURCE=Path(__file__).resolve().parent
PINS_SHA='a999c5f875d7cb4100f4ad4d0e5d68b959e465757ac18a310806ccae9e110ebb'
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
    b=(SOURCE/'CURRENT-PINS.json').read_bytes();need(sha(b)==PINS_SHA,'exact current provider source pins');return parse(b)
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
    need({x['id'] for v in out.values() for x in v['artifacts']}=={18296255932,18297405093,18296017388,18294027193,18294839941,18292570543,18294164442,18261875814,18261531411,18261161685},'explicit separate new authority and historical-but-currently-available proof containers; no old expired original')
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
    need(earliest[1]==18292570543,'exact earliest still-required historical raw container lifetime, not old original authority')
    return {'stage':stage,'observed_ns':now_ns,'required_headroom_s':HEADROOM[stage],'earliest_live_container':earliest[1],'artifacts':sorted(out,key=lambda x:x['id']),'current_benign_authority':18296255932,'current_kernel_qualification':18297405093,'historical_original_not_current_authority':18205206873}
def all_live(stage):return evaluate(stage,time.time_ns())
