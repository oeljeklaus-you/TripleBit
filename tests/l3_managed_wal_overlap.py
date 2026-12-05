"""Compare managed WAL-only maintenance with an append gated after staging."""
from pathlib import Path
import json, shutil, subprocess as sp, sys
from statistics import median
f, base, candidate, tools, r = (Path(arg).resolve() for arg in sys.argv[1:])
r.mkdir(exist_ok=True)
sys.path.insert(0,str(base/'tests'))
from l3_managed_overlap import reopen, hash_file, row, other
for scale in (1000000,10000000):
 source=f/f'scale-{scale}'
 assert hash_file(source/'graph.nt')==json.loads((source/'manifest.json').read_text())['nt_sha256']
 work=r/f'measured-{scale}'
 work.mkdir()
 seed=work/'seed'
 shutil.copytree(source/'managed-seed',seed)
 (work/'first.nt').write_text(row(0))
 sp.run([base/'build/triplebit','dataset-transaction',seed,'-','--graph-memory-mib','4'],cwd=work,check=True,text=True,
   input=f'BEGIN GRAPH EDITS\nINSERT DEFAULT first.nt\nINSERT {other} first.nt\nCOMMIT\n')
 with (work/'seed-acks.txt').open('w') as out:
  sp.run([tools/'seed-probe',seed,'300'],stdout=out,check=True,timeout=120)
 all_digests=[]
 for label,repo in [('base',base),('candidate',candidate)]:
  out=work/label
  out.mkdir()
  db=out/'store'
  shutil.copytree(seed,db)
  base_sha={p.name:hash_file(p) for p in db.glob('*.tb')}
  p=sp.check_output([tools/f'probe-{label}',db],text=True,timeout=180)
  d=json.loads(p)
  assert len(d['write_samples_ns'])==120 and d['overlap_acks']==12
  assert d['conflict']==(label=='base') and d['segments_after']==(626 if label=='base' else 4),d
  assert base_sha=={p.name:hash_file(p) for p in db.glob('*.tb')}
  d.update(scale=scale,variant=label, probe_sha256=hash_file(tools/f'probe-{label}'))
  (out/'samples.json').write_text(json.dumps(d)+'\n')
  d['reopened_sha256']=reopen(repo/'build/triplebit',out,db,source/'graph.nt',432)
  all_digests.append(d['reopened_sha256'])
  (out/'samples.json').write_text(json.dumps(d)+'\n')
  w=sorted(d['write_samples_ns'])
  print(label,scale,d['segments_after'],'maint ms',round(d['maintenance_ns']/1e6,2),
        'edits/s',round(480e9/d['write_wall_ns'],2),'write ms median/p95/p99',
        *[round(n/1e6,2) for n in (median(w),w[113],w[118])],d['reopened_sha256'],flush=True)
  shutil.rmtree(db)
 assert all_digests[0]==all_digests[1]
 shutil.rmtree(seed)
