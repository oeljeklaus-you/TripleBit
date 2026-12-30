"""Pure independent synthetic oracle and fail-closed exact per-call parser."""
import hashlib,json,re,sys
from collections import defaultdict
from pathlib import Path
SHAPES={'dense':(64,128,True),'contiguous':(64,128,False),'small':(8,64,True),'sparse':(64,0,True),'low':(64,20,True)}
READS={'subject':4096,'dual':4096,'object':128,'ask-positive':8192,'ask-negative':8192}
COMMON='<urn:dpr:common>'
def p(i):return f'<urn:dpr:p{i}>'
def s(i):return f'<urn:dpr:s{i}>'
def fixture(sh):
 pp,ss,scatter=SHAPES[sh];rows=set()
 if scatter:
  for j in range(pp):
   for i in range(32):rows.add((f'<urn:dpr:seed-s:{j}:{i}>',p(j),f'<urn:dpr:seed-o:{j}:{i}>'))
 else:
  for j in range(pp):rows.add(('<urn:dpr:head>',p(j),'<urn:dpr:tail>'))
 for i in range(ss):
  for j in range(pp):rows.add((s(i),p(j),COMMON))
 return rows
def sha(x):return hashlib.sha256(x.encode()).hexdigest()
def rd(rows):return sha(''.join(' '.join(r)+' .\n' for r in sorted(rows)))
def bd(rows):return sha(''.join(''.join(f'{len(x)}:{x}' for x in r)+'\n' for r in sorted(rows)))
def expected(sh,op):
 pp,ss,_=SHAPES[sh];rows=fixture(sh);old=rd(rows)
 if op in READS:
  period=(1 if ss else 64) if op=='object' else 128
  specs=[]
  for i in range(period):
   j=i%pp;sub=s(i%ss) if ss else f'<urn:dpr:seed-s:{j}:{i%32}>'
   obj=COMMON if ss else f'<urn:dpr:seed-o:{j}:{i%32}>'
   if op.startswith('ask-'):
    ans=int((sub,p(j),obj if op=='ask-positive' else sub) in rows)
    assert ans==(op=='ask-positive');specs.append((ans,'-'));continue
   if op=='subject':out={(b,c) for a,b,c in rows if a==sub}
   elif op=='dual':out={(b,) for a,b,c in rows if a==sub and c==obj}
   else:out={(a,b) for a,b,c in rows if c==obj}
   assert out;specs.append((len(out),bd(out)))
  return len(rows),old,old,[specs[i%period] for i in range(READS[op])]
 if op=='build':return len(rows),old,old,[(len(rows),old)]*16
 assert op in {'write-stage','topology-stage'} and ss>0
 if op=='topology-stage':
  for i in range(128):
   j=i//2;edit=(s(j%ss),f'<urn:dpr:novel-p:{j}>',COMMON)
   if i%2==0:assert edit not in rows;rows.add(edit)
   else:assert edit in rows;rows.remove(edit)
  assert rd(rows)==old
  return len(rows),old,old,[(1,'-')]*128
 for i in range(128):
  sj,pj=i%ss,i//ss
  a,b,c=s(sj),p(pj),s((sj+1)%ss)
  assert (a,b,COMMON) in rows and (a,b,c) not in rows
  rows.remove((a,b,COMMON));rows.add((a,b,c))
 return len(rows),old,rd(rows),[(2,'-')]*128
def parse(raw,sh,op,mode):
 assert len(raw)<=1048576 and raw.endswith(b'\n')
 lines=raw.decode('ascii').splitlines();n,old,new,spec=expected(sh,op)
 assert lines[0]=='SG_WORKLOAD_READY_V1' and lines[1]==f'DPR_PAIR_V1 {mode} {sh} {op} {n} {old} {new}'
 assert len(lines)==len(spec)+3
 samples=[]
 for i,(line,(count,digest)) in enumerate(zip(lines[2:-1],spec,strict=True)):
  a,b,c,d,e=line.split(' ');assert a=='S' and b==str(i) and d==str(count) and e==digest and re.fullmatch('[1-9][0-9]{0,11}',c)
  v=int(c);assert v<180_000_000_000;samples.append(v)
 a,b,c=lines[-1].split(' ');assert a=='PASS' and b==str(len(spec)) and re.fullmatch('[1-9][0-9]{0,11}',c)
 wall=int(c);assert sum(samples)<=wall<180_000_000_000
 return {'count':len(spec),'wall_ns':wall,'samples_ns':samples,'api_sum_ns':sum(samples),'p50_ns':sorted(samples)[(len(spec)+1)//2-1],'p95_ns':sorted(samples)[(len(spec)*95+99)//100-1],'p99_ns':sorted(samples)[(len(spec)*99+99)//100-1]}
def mock():
 # Separately fixed predeclared arms, no selection based on timings.
 cohorts=[(sh,o) for sh in SHAPES for o in READS]
 cohorts +=[(sh,'build') for sh in SHAPES]
 cohorts +=[(sh,o) for sh in SHAPES if SHAPES[sh][1] for o in ('write-stage','topology-stage')]
 result={}
 for sh,op in cohorts:
  n,old,new,spec=expected(sh,op)
  head=f'SG_WORKLOAD_READY_V1\nDPR_PAIR_V1 off {sh} {op} {n} {old} {new}\n'
  maxraw=(head+''.join(f'S {i} 179999999999 {c} {d}\n' for i,(c,d) in enumerate(spec))+f'PASS {len(spec)} 179999999999\n').encode()
  assert len(maxraw)<1048576
  raw=(head+''.join(f'S {i} 100 {c} {d}\n' for i,(c,d) in enumerate(spec))+f'PASS {len(spec)} {len(spec)*100}\n').encode()
  x=parse(raw,sh,op,'off');assert x['count']==len(spec) and x['p99_ns']==100
  assert expected(sh,op)==(n,old,new,spec)
  result[sh+'/'+op]={'rows':n,'before_sha256':old,'after_sha256':new,'calls':len(spec),'max_stdout_bytes':len(maxraw),'results_per_call_min':min(c for c,d in spec),'results_per_call_max':max(c for c,d in spec)}
 return {'cohorts':result,'maximum_stdout_bytes':max(x['max_stdout_bytes'] for x in result.values()),'schedules':'one cohort per same-host ABBA; no native in build; later runtime review/selection required'}
if __name__=='__main__':print(json.dumps(mock(),sort_keys=True,separators=(',',':')))
