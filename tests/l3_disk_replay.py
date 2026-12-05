"""Compare durable managed graph edits through the CLI and one in-process writer."""
from pathlib import Path
import json, sys, shutil, subprocess as sp, time
from statistics import median
root=Path(sys.argv[1]).resolve()
repo=Path(sys.argv[2]).resolve()
data=Path(sys.argv[3]).resolve()
sys.path.insert(0,str(repo/'tests'))
from l3_managed_overlap import row, other, reopen, hash_file
cli=repo/'build/triplebit'
clock=time.perf_counter_ns
count=400

def summary(seq):
 s=sorted(seq)
 return dict(n=len(s),p50_ns=median(s),p95_ns=s[(95*len(s)+99)//100-1],p99_ns=s[(99*len(s)+99)//100-1],
             max_ns=s[-1],sum_ns=sum(s))

def measure(scale, mode):
 source=root/f'scale-{scale}'
 manifest=json.loads((source/'manifest.json').read_text())
 assert hash_file(source/'graph.nt')==manifest['nt_sha256']
 p=data/f'run-{scale}-{mode}'
 p.mkdir()
 db=p/'store'
 shutil.copytree(source/'managed-seed',db)
 old=p/'old.nt'
 new=p/'new.nt'
 def edit(script):
  return sp.run([cli,'dataset-transaction', db,'-','--graph-memory-mib','4'],input=script,text=True,cwd=p,
                capture_output=True,check=True,timeout=40)
 new.write_text(row(0))
 assert edit(f'BEGIN GRAPH EDITS\nINSERT DEFAULT new.nt\nINSERT {other} new.nt\nCOMMIT\n').stderr=='committed: deleted 0, inserted 2 triples\n'
 summary_data={}
 if mode=='direct':
  begin=clock()
  q=sp.check_output([data/'probe',db,str(count)],text=True,timeout=200)
  end=clock()
  raw=[[int(x) for x in line.split(',')] for line in q.splitlines()]
  assert [x[0] for x in raw]==list(range(1,count+1))
  for i,k in enumerate(('begin','prepare','commit','transaction'),1): summary_data[k]=summary([x[i] for x in raw])
 else:
  script=f'BEGIN GRAPH EDITS\nDELETE DEFAULT old.nt\nDELETE {other} old.nt\nINSERT DEFAULT new.nt\nINSERT {other} new.nt\nCOMMIT\n'
  raw=[]
  begin=clock()
  for i in range(1,count+1):
   old.write_text(row(i-1))
   new.write_text(row(i))
   start=clock()
   q=edit(script)
   raw.append([i,clock()-start])
   assert q.stderr=='committed: deleted 2, inserted 2 triples\n'
  end=clock()
  summary_data['transaction']=summary([x[1] for x in raw])
 report={'mode':mode,'scale':scale,'transactions':count,'wall_ns':end-begin,'workload_edits_per_sec':count*4e9/(end-begin),
   'summary':summary_data,'samples':raw,'input_digest':manifest['nt_sha256'],'cli_digest':hash_file(cli)}
 (p/'samples.json').write_text(json.dumps(report,indent=1)+'\n')
 report['reopened_digest']=reopen(cli,p,db,source/'graph.nt',count)
 (p/'samples.json').write_text(json.dumps(report,indent=1)+'\n')
 shutil.rmtree(db)
 print(json.dumps({k:v for k,v in report.items() if k!='samples'}),flush=True)
 return report

for edges in [int(x) for x in sys.argv[4:]] or [1000000,10000000]:
 a=measure(edges,'cli')
 b=measure(edges,'direct')
 assert a['reopened_digest']==b['reopened_digest']
