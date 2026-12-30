"""Pure exact DPC private-stage receipt and matched metrics, no native invocation."""
import dpc_model as model
READY=b'SG_WORKLOAD_READY_V1\n'
NAMES=tuple(model.PRIMARY)
SAMPLES=128
WIRE=313000
FLOOR_NS=100_000_000
def parse(raw,mode,bundle):
 assert type(bundle) is int and 0<=bundle<5 and mode in ('off','on') and len(raw)<=WIRE and raw.startswith(READY)
 v=model.parse_receipt(raw,NAMES[bundle]);changed=0 if bundle>=3 else SAMPLES
 assert v['changed']==changed and v['samples']==SAMPLES and (v['deleted'],v['inserted'])==((64,64) if changed else (0,0))
 x=dict(id=bundle,name=NAMES[bundle],samples=SAMPLES,changed=changed,deleted=v['deleted'],inserted=v['inserted'],rate_basis='changed_private_stage_calls' if changed else 'no_change_stage_attempts',raw_ns=v['latencies_ns'],api_ns=v['api_sum_ns'],wall_ns=v['verification_inclusive_wall_ns'])
 assert 0<x['api_ns']<=x['wall_ns']<180_000_000_000
 x['adequate']=x['api_ns']>=FLOOR_NS and x['wall_ns']>=FLOOR_NS
 return dict(mode=mode,bundle=bundle,classes=[x],total_wall_ns=x['wall_ns'])
def metrics(c):
 v=sorted(c['raw_ns']);assert len(v)==SAMPLES
 q=lambda a,b:v[(a*SAMPLES+b-1)//b-1]
 return dict(qps=SAMPLES*1e9/c['api_ns'],verification_inclusive_wall_qps=SAMPLES*1e9/c['wall_ns'],p50_ns=q(1,2),p95_ns=q(95,100),p99_ns=q(99,100),api_ns=c['api_ns'],wall_ns=c['wall_ns'],samples=SAMPLES,rate_basis=c['rate_basis'])
def compare(arms):
 assert [a['mode'] for a in arms]==['off','on','on','off'] and len({a['bundle'] for a in arms})==1
 bundle=arms[0]['bundle'];v=[a['classes'][0] for a in arms];ms=[metrics(x) for x in v]
 keys=('id','name','samples','changed','inserted','deleted','rate_basis')
 assert all(tuple(x[k] for k in keys)==tuple(v[0][k] for k in keys) for x in v)
 out=dict(name=NAMES[bundle],rate_basis=v[0]['rate_basis'],changed_calls_each=v[0]['changed'],attempts_each=SAMPLES,absolute=ms,adequate=all(x['adequate'] for x in v),target=bundle==0)
 if not out['adequate']:return [{**out,'pass_gate':False,'ratios':None}]
 pairs=[]
 for a,b in ((0,1),(3,2)):
  x,y=ms[a],ms[b]
  # Exact integer comparison for thresholds, floats only descriptive ratios.
  target_ok=x['api_ns']*100>=y['api_ns']*105 and y['p95_ns']*100<=x['p95_ns']*95
  control_ok=x['api_ns']*100>=y['api_ns']*95 and y['p95_ns']*100<=x['p95_ns']*105
  adverse=y['p50_ns']*100<=x['p50_ns']*105 and y['p99_ns']*100<=x['p99_ns']*105 and x['wall_ns']*100>=y['wall_ns']*95
  ok=(target_ok if bundle==0 else control_ok) and adverse
  ratios={k:y[k]/x[k]-1 for k in ('qps','verification_inclusive_wall_qps','p50_ns','p95_ns','p99_ns')}
  pairs.append(dict(off=x,on=y,ratios=ratios,pass_gate=ok))
 return [{**out,'pairs':pairs,'pass_gate':all(x['pass_gate'] for x in pairs)}]
