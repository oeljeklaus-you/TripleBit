"""Compare WAL-only maintenance with a full checkpoint on the same managed seed."""
from pathlib import Path
import hashlib,json,re,shutil,statistics,subprocess as p,sys,time
fixtures, repo, tools, home = (Path(arg).resolve() for arg in sys.argv[1:5])
cli=repo/'build/triplebit'
home.mkdir(exist_ok=True)
sys.path.insert(0,str(repo/'tests'))
from l3_managed_overlap import reopen
scale=int(sys.argv[5])
seed=fixtures/f'scale-{scale}'
data=seed/'graph.nt'
work=home/f'working-{scale}'
work.mkdir()
initial=work/'seed'
shutil.copytree(seed/'managed-seed',initial)
probe=tools/'probe'
prepare=tools/'prepare'
def call(args,stdin=None):
 return p.run([cli,*args],input=stdin,text=True,cwd=work,check=True,capture_output=True,timeout=180).stdout
def digest(path):
 with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

(work/'first.nt').write_text('<urn:measure:marker> <urn:measure:version> <urn:measure:v:0> .\n')
call(['dataset-transaction',initial,'-','--graph-memory-mib','4'],
     'BEGIN GRAPH EDITS\nINSERT DEFAULT first.nt\nINSERT <urn:other> first.nt\nCOMMIT\n')
with (work/'acks.txt').open('w') as out: p.run([probe,initial,'300'],stdout=out,check=True,timeout=120)
def prep(db):
 r=[int(x) for x in p.check_output([prepare,db],text=True,timeout=120).splitlines()]
 assert len(r)==100
 return r
initial_samples=prep(initial)
rows=[]
for variant,opts in [('wal-only',['--wal-only']),('full',[])]:
 out=work/variant
 out.mkdir()
 db=out/'store'
 shutil.copytree(initial,db)
 before=json.loads(call(['dataset-health',db]))
 base_before={x.name:digest(x) for x in db.glob('graph-*.tb')}
 head_before=digest(db/'HEAD')
 start=time.perf_counter_ns()
 result=call(['dataset-checkpoint', db,*opts,'--memory-mib','64'])
 elapsed=time.perf_counter_ns()-start
 after=json.loads(call(['dataset-health',db]))
 post=prep(db)
 new_bases={x.name:digest(x) for x in db.glob('graph-*.tb')}
 if variant=='wal-only': assert base_before==new_bases and result=='compacted WAL\t2 graphs\n'
 else: assert result=='checkpointed\t2 graphs\n'
 assert digest(db/'HEAD')!=head_before
 reopened=reopen(cli,out,db,data,300)
 report=dict(variant=variant,scale=scale,before=before,after=after,base_identical=base_before==new_bases,
  wall_ns=elapsed,initial_ns=initial_samples,after_ns=post,reopened_sha256=reopened)
 (out/'samples.json').write_text(json.dumps(report,separators=(',',':'))+'\n')
 print(variant,scale,before,after,'ms',round(elapsed/1e6,2),'before/after prepare med ms',
       round(statistics.median(initial_samples)/1e6,2),round(statistics.median(post)/1e6,2),reopened,flush=True)
 rows.append(report)
 shutil.rmtree(db)
assert rows[0]['reopened_sha256']==rows[1]['reopened_sha256']
shutil.rmtree(initial)
