"""No native execution. Independent exact fixed workload receipt parser."""
import argparse,base64,hashlib,json,math,re,struct
from pathlib import Path
PLAN_PATH=Path(__file__).with_name('prb_resident_plan.json')
MODES=('steady-direct','steady-prepared','one-shot-direct','one-shot-prepared','setup-only')
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load_plan():
    b=PLAN_PATH.read_bytes();p=json.loads(b)
    need(len(p['classes'])==41 and sum(not x['prepare_eligible'] for x in p['classes'])==12 and sum(x['prepare_eligible'] and x['adverse_control'] for x in p['classes'])==1 and len({x['name'] for x in p['classes']})==41,'exact classes')
    need(p['prior_hold']['overall']=='HOLD_PRIOR_RESOURCE_FAILURE','prior HOLD')
    need(not p['native_executed'] and p['gates']['strict_adverse_max_regression_pct']==5 and p['gates']['all_classes_all_arms_min_api_and_call_wall_and_direct_class_wall_ns']==100000000,'predeclared gates')
    need(p['caps']['deadline_s']==180 and p['caps']['output_cap']==1048576 and p['explicit_exclusion']['name']=='disk','original caps')
    return p,b
def decode_rows(s):
    if s=='-':return []
    return [[] if r=='~' else [bytes.fromhex(x).decode('utf8') for x in r.split(',')] for r in s.split(';')]
def enc(rows):return json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()
def n(s):
    need(bool(re.fullmatch(r'0|[1-9][0-9]*',s)),'canonical nonnegative integer')
    return int(s)
def percentiles(sequence):
    s=sorted(sequence);return {f'p{q}_ns':s[math.ceil(len(s)*q/100)-1] for q in (50,95,99)}
def parse(raw,mode,feature):
    p,b=load_plan();need(mode in MODES and feature in (0,1),'exact mode')
    need(feature or mode in ('steady-direct','one-shot-direct'),'OFF cannot prepared')
    need(len(raw)<p['caps']['output_cap'] and raw.endswith(b'\n'),'bounded complete raw')
    lines=raw.decode('ascii').splitlines();need(lines[0]==f'PRB RESIDENT MATCHED V1 {mode} {feature}','mode header exact')
    scenes=[x for x in p['classes'] if mode!='setup-only' or x['prepare_eligible']]
    need(len(lines)==len(scenes)+2,'exact ordered complete lines')
    out=[];class_total=0;api_total=0;wall_total=0;calls_total=0;all_samples=0
    for line,scene in zip(lines[1:-1],scenes):
        f=line.split(' ');need(len(f)==14 and f[:2]==['CLASS',scene['name']],'exact class order')
        _,name,route,kind,calls,rows,api,wall,classwall,stride,offset,samples,encoded,rowdata=f
        exp_kind='ordinary-control' if not scene['prepare_eligible'] else 'explicit-setup' if mode=='setup-only' else 'explicit-prepared' if mode.endswith('prepared') else 'ordinary'
        need(route==str(scene['route']) and kind==exp_kind,'actual stable route/mode')
        calls,rows,api,wall,classwall,stride,offset,samples=map(n,(calls,rows,api,wall,classwall,stride,offset,samples))
        need(calls==scene['calls'] and rows==scene['rows'] and stride==scene['sample_stride'] and offset==scene['sample_offset'] and samples==scene['samples']==2048,'fixed schedule')
        need(0<api<=wall<=classwall<p['caps']['deadline_s']*1000000000,'direct class clock includes call wall/API')
        observed=decode_rows(rowdata);need(len(observed)==rows and sha(enc(observed))==scene['ordered_sha256'] and sha(enc(sorted(observed)))==scene['bag_sha256'],'independent prior actual lexical oracle')
        samples_raw=base64.b64decode(encoded,validate=True);need(len(samples_raw)==samples*8 and base64.b64encode(samples_raw).decode()==encoded,'canonical lossless uint32 samples')
        pairs=list(struct.iter_unpack('<II',samples_raw));need(all(0<a<=w for a,w in pairs),'sample wall includes API')
        ap=[x[0] for x in pairs];wa=[x[1] for x in pairs]
        # Every non-sampled API call also has positive integer nanos; the
        # sampled WALL-API deltas are nonnegative contributions to the
        # total call-wall minus total API sum. Mere subset sums are insufficient.
        need(api>=sum(ap)+(calls-samples),'positive unsampled API totals')
        need(wall-api>=sum(w-a for a,w in pairs),'sampled wall-minus-API totals')
        need(sum(wa)<=wall,'sampled wall totals subset')
        floor=p['gates']['all_classes_all_arms_min_api_and_call_wall_and_direct_class_wall_ns'];adequate=api>=floor and wall>=floor and classwall>=floor
        out.append({'name':name,'route':int(route),'kind':kind,'prepare_eligible':scene['prepare_eligible'],'adverse_control':scene['adverse_control'],'calls':calls,'rows':rows,'api_sum_ns':api,'call_wall_sum_ns':wall,'class_wall_ns':classwall,'sample_count':samples,'sample_stride':stride,'sample_offset':offset,'sample_sha256':sha(samples_raw),'sampled_api_percentiles':percentiles(ap),'sampled_call_wall_percentiles':percentiles(wa),'percentile_scope':'deterministic nearest-rank 2048 sampled call pairs, not full latency distribution','adequate':adequate,'qps_class_wall':calls*1e9/classwall if adequate else None})
        class_total+=classwall;api_total+=api;wall_total+=wall;calls_total+=calls;all_samples+=samples
    done=lines[-1].split(' ');need(len(done)==6 and done[0]=='DONE','exact terminal')
    count,controls,calls,nsamples,total=map(n,done[1:])
    need(count==len(scenes) and controls==sum(not x['prepare_eligible'] for x in scenes) and calls==calls_total==p['schedule'][mode] and nsamples==all_samples and class_total<=total<p['caps']['deadline_s']*1000000000,'complete actual bounded terminal')
    return {'plan_sha256':sha(b),'raw_sha256':sha(raw),'mode':mode,'feature':feature,'actual_calls':calls_total,'actual_sample_pairs':all_samples,'total_native_wall_ns':total,'all_api_sum_ns':api_total,'all_call_wall_sum_ns':wall_total,'class_wall_sum_ns':class_total,'classes':out,'all_class_adequate':all(x['adequate'] for x in out),'prior_overall_hold':True,'original_disk_and_40_performance_hold':True,'scope':'one complete arm only; no ratio or merge authority'}
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('raw',type=Path);a.add_argument('mode',choices=MODES);a.add_argument('feature',type=int,choices=(0,1));x=a.parse_args()
    print(json.dumps(parse(x.raw.read_bytes(),x.mode,x.feature),sort_keys=True))
