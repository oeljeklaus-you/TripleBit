"""Pure fixed PFR four-group receipt checker. No guard execution, no authorization.
Mode-specific actual receipt and per-group ABBA arithmetic only. Future reviewed
controller must independently validate live G/EOF/FD/PIDFD, job and provenance."""
import json,hashlib,re,pathlib,math,base64,binascii
READY=b'B1_WORKLOAD_READY_V1\n'
MAX_NS=180*10**9;MIN_NS=100_000_000
FIXTURE=pathlib.Path(__file__).resolve().parent/'source-review/fixture.json'
CAP=1048576
GROUPS={1:(1,2,9),2:(3,4,10),3:(5,6,11),4:(7,8,12)}
CALLS={1:1572864,2:1572864,3:1572864,4:1572864}
BATCHES=64
TARGETS=set(range(1,9))
CONTROL=set(range(9,13))
SEQUENCE=('off','on','on','off')
def need(x,s):
 if not x:raise ValueError(s)
def u(s):
 need(type(s) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',s) is not None,'canonical unsigned')
 return int(s)
def percentile(ns,p):return sorted(ns)[math.ceil(len(ns)*p/100)-1]
class Gamma:
 def __init__(self,text,bits):
  need(0<len(text)<=CAP and 0<bits<8*CAP,'bounded canonical frequency encoding')
  try:self.raw=base64.b64decode(text,validate=True)
  except binascii.Error:raise ValueError('base64')
  need(base64.b64encode(self.raw).decode('ascii')==text and len(self.raw)==(bits+7)//8,'canonical exact encoded length')
  need(not (self.raw[-1]&((1<<(8-bits%8))-1)) if bits%8 else True,'zero gamma pad')
  self.bits=bits;self.i=0
 def bit(self):
  need(self.i<self.bits,'exact gamma EOF')
  v=(self.raw[self.i//8]>>(7-self.i%8))&1;self.i+=1;return v
 def positive(self):
  z=0
  while not self.bit():
   z+=1;need(z<38,'bounded positive duration gamma integer')
  v=1
  for _ in range(z):v=(v<<1)|self.bit()
  return v
def frequency(head,freq,scene,queries,total):
 tok=head.split(' ')
 need(len(tok)==6 and tok[:3]==['HIST',str(scene),str(queries)] and freq.startswith('FREQ '),'exact per-query frequency framing')
 distinct,bits,declared=map(u,tok[3:])
 need(0<distinct<=queries and declared==total,'exact class frequency inventory')
 g=Gamma(freq[5:],bits);prior=count=sum_ns=0;quantiles=[]
 thresholds=[(50*queries+99)//100,(95*queries+99)//100,(99*queries+99)//100]
 for _ in range(distinct):
  n=prior+g.positive();f=g.positive()
  need(prior<n<MAX_NS and 0<f<=queries-count,'strict bounded exact duration/frequency')
  prior=n;count+=f;sum_ns+=n*f
  need(sum_ns<=total,'bounded exact duration sum')
  while len(quantiles)<3 and count>=thresholds[len(quantiles)]:quantiles.append(n)
 need(g.i==bits and count==queries and sum_ns==total and len(quantiles)==3,'all calls retained exact count sum and EOF')
 return {'query_p50_ns':quantiles[0],'query_p95_ns':quantiles[1],'query_p99_ns':quantiles[2],'frequency_distinct':distinct,'frequency_bits':bits,'frequency_sha256':hashlib.sha256(freq[5:].encode('ascii')).hexdigest()}
def table():
 f=json.loads(FIXTURE.read_text());need(f['queries_total']==sum(CALLS.values())==6291456,'exact fixed total')
 need({x['group']:tuple(x['classes']) for x in f['groups']}==GROUPS,'exact fixed group inventory')
 return {x['scene']:x for x in f['classes']}
def verify_receipts(stdout,stderr,mode,group):
 need(type(group) is int and group in GROUPS and mode in SEQUENCE,'fixed group mode')
 need(not stderr and stdout.startswith(READY) and len(stdout)<=1048576 and stdout.endswith(b'\n'),'actual exact bounded native receipts')
 lines=stdout[len(READY):].decode('ascii').splitlines()
 need(lines and lines[0]==f'GROUP {group}' and len(lines)==2+len(GROUPS[group])*(BATCHES+4),'exact group and full line inventory')
 f=table();pos=1;total=0;all_ns=0;scenes={}
 for i in GROUPS[group]:
  x=f[i];truth=x['output_rows'];batch=x['queries_per_batch'];tokens=lines[pos].split(' ');pos+=1
  need(len(tokens)==8 and tokens[:5]==['FIXTURE',str(i),str(x['graph_rows']),str(truth),str(batch)],'exact fixture identity, graph cardinality and SELECT bag repeats')
  work=list(map(u,tokens[5:]));need(len(work)==3,'exact chunk/decode/row profile receipt')
  if i in TARGETS:
   # The same public SELECT must preserve exact point result and agree with
   # independently qualified physical chunk routing. Decoded bytes may include
   # public planner/profile work; keep exact actual counts in receipt and do
   # not allow more than the independently qualified native point work.
   need(work==[x[('old' if mode=='off' else 'new')+'_chunks'],x[('old' if mode=='off' else 'new')+'_decoded_bytes'],truth],'exact per-mode focused route/decoded/result work')
  elif i in (11,12):need(work==[0,0,0],'exact tiny single-bound/full-scan profile work; public output bag verified separately')
  else:need(work[2]==truth,'exact ordinary control rows')
  ns=[]
  for b in range(BATCHES):
   tok=lines[pos].split(' ');pos+=1
   need(len(tok)==6 and tok[:5]==['BATCH',str(i),str(b),str(batch),str(batch*truth)],'exact batch inventory and truth/IRI bag')
   n=u(tok[5]);need(0<n<MAX_NS,'positive bounded batch time');ns.append(n)
  t=sum(ns);q=batch*BATCHES
  need(lines[pos]==f'SCENE {i} {q} {q*truth} {t}','complete exact scene sum');pos+=1
  need(q==x['queries'],'exact measured call count')
  hist=frequency(lines[pos],lines[pos+1],i,q,t);pos+=2
  scenes[str(i)]={'queries':q,'positives':q*truth,'internal_ns':t,'batch_p50_ns':percentile(ns,50),'batch_p95_ns':percentile(ns,95),'batch_p99_ns':percentile(ns,99),'work':work,'timing_adequate':t>=MIN_NS,**hist}
  total+=q;all_ns+=t
 need(lines[pos]==f'PASS {group} {len(GROUPS[group])} {CALLS[group]}' and pos==len(lines)-1 and total==CALLS[group] and 0<all_ns<MAX_NS,'exact complete group body')
 return {'group':group,'verified':True,'validated':total,'internal_ns':all_ns,'timing_adequate':all(x['timing_adequate'] for x in scenes.values()),'scenes':scenes,'stdout_sha256':hashlib.sha256(stdout).hexdigest()}
def summary_group(group,arms):
 need(type(group) is int and group in GROUPS and len(arms)==4,'fixed group four arms')
 need(tuple(x['mode'] for x in arms)==SEQUENCE and all(x['group']==group and x['index']==i and x['actual_normal_return'] is True and x['result']['verified'] is True and x['result']['group']==group and x['result']['validated']==CALLS[group] and type(x['peak_aggregate_rss']) is int and 0<x['peak_aggregate_rss']<=1073741824 for i,x in enumerate(arms)),'actual exact group arm receipts, resource bounds')
 need(all(set(a['result']['scenes'])==set(map(str,GROUPS[group])) for a in arms),'all predeclared classes every arm')
 # Check same-class scoped work even if time adequacy fails.
 for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
  for i in GROUPS[group]:
   a,b=off['result']['scenes'][str(i)],on['result']['scenes'][str(i)]
   if i in CONTROL:need(a['work']==b['work'],'exact ordinary control logical work unchanged')
 adequate=all(a['result']['timing_adequate'] for a in arms)
 out={'group':group,'scope':'fixed group resident public SELECT, 64 batch total samples and exact lossless every-query frequency per class; no query chronology or cross-group aggregates','verified':True,'timing_adequate':adequate,'performance_pass':False}
 if not adequate:
  out['final_event']='ABBA_HOLD_INSUFFICIENT_DURATION';return out
 pairs=[];passed=True
 for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
  classes={}
  for i in GROUPS[group]:
   a,b=off['result']['scenes'][str(i)],on['result']['scenes'][str(i)]
   need(a['queries']==b['queries'] and a['positives']==b['positives'],'equal matched class')
   qok=a['internal_ns']*100>=b['internal_ns']*(110 if i in TARGETS else 95)
   p95ok=b['batch_p95_ns']*100<=a['batch_p95_ns']*(90 if i in TARGETS else 105)
   review=b['batch_p99_ns']*100>a['batch_p99_ns']*120
   qp95=b['query_p95_ns']*100<=a['query_p95_ns']*(90 if i in TARGETS else 105)
   qp99=b['query_p99_ns']*100<=a['query_p99_ns']*105
   serious=b['query_p99_ns']*100>a['query_p99_ns']*120
   ok=qok and p95ok and not review and qp95 and qp99;passed=passed and ok
   classes[str(i)]={'qps_on_over_off':a['internal_ns']/b['internal_ns'],'batch_p95_on_over_off':b['batch_p95_ns']/a['batch_p95_ns'],'batch_p99_on_over_off':b['batch_p99_ns']/a['batch_p99_ns'],'query_p50_on_over_off':b['query_p50_ns']/a['query_p50_ns'],'query_p95_on_over_off':b['query_p95_ns']/a['query_p95_ns'],'query_p99_on_over_off':b['query_p99_ns']/a['query_p99_ns'],'qps_pass':qok,'p95_pass':p95ok,'p99_review':review,'query_p95_pass':qp95,'query_p99_pass':qp99,'query_p99_serious_diagnostic':serious,'pass':ok}
  pairs.append({'off_arm':off['index'],'on_arm':on['index'],'aggregate_rss_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss'],'classes':classes})
 out.update({'pairs':pairs,'performance_pass':passed,'final_event':'ABBA_PASS' if passed else 'ABBA_HOLD_PERFORMANCE_CRITERIA'})
 return out
def all_groups(results):
 need(len(results)==4 and {x['group'] for x in results}==set(GROUPS) and all(x['verified'] is True for x in results),'all four actual independently verified group results required')
 # Future provider must pin four distinct job IDs, same source/compile-pair.
 # This is a pure status combiner only; no aggregate throughput/latency across hosts.
 return {'groups':{str(x['group']):x['final_event'] for x in results},'all_adequate':all(x['timing_adequate'] for x in results),'performance_pass':all(x['performance_pass'] for x in results),'no_cross_group_aggregate':True}
