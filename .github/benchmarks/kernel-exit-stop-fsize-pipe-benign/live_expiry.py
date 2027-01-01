"""Exact previous expiry model with only the newly qualified artifact pins."""
import argparse,datetime,json,time
ARTIFACT=18409275503
CREATED_UTC='2027-01-01T15:16:04Z'
EXPIRES_UTC='2027-01-02T15:16:03Z'
def epoch_ns(utc):
    return int(datetime.datetime.fromisoformat(utc.removesuffix('Z')+'+00:00').timestamp())*1_000_000_000
CREATED_NS=epoch_ns(CREATED_UTC)
EXPIRES_NS=epoch_ns(EXPIRES_UTC)
HEADROOM={'batch':900,'arm':185,'finish':0}
def evaluate(stage,now_ns):
    if stage not in HEADROOM or type(now_ns) is not int or not CREATED_NS<=now_ns<EXPIRES_NS:
        raise ValueError('HOLD: actual UTC outside exact earliest artifact lifetime')
    remaining=EXPIRES_NS-now_ns
    if remaining<HEADROOM[stage]*1_000_000_000:
        raise ValueError('HOLD: insufficient actual UTC headroom before exact earliest artifact expiry')
    return {'artifact_id':ARTIFACT,'created_utc':CREATED_UTC,'expires_utc':EXPIRES_UTC,'stage':stage,'observed_utc_epoch_ns':now_ns,'remaining_ns':remaining,'required_headroom_s':HEADROOM[stage]}
def require_live(stage):return evaluate(stage,time.time_ns())
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=tuple(HEADROOM),required=True);a=p.parse_args()
    print(json.dumps(require_live(a.stage),sort_keys=True),flush=True)
