"""Exact earliest pinned artifact wall-clock cutoff, separate from native runtime guard."""
import argparse, datetime, json, time
ARTIFACT=18205206873
CREATED_UTC='2026-12-30T02:46:11Z'
EXPIRES_UTC='2026-12-31T02:46:10Z'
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
def require_live(stage):
    return evaluate(stage,time.time_ns())
def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=tuple(HEADROOM),required=True);a=p.parse_args()
    print(json.dumps(require_live(a.stage),sort_keys=True),flush=True)
if __name__=='__main__':main()
