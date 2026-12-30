"""Pure parser exercise; all receipt inputs synthetic, not actual runtime."""
import importlib.util,json,hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("verify_density",root/"verify_density.py")
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
def i(n):return f'<urn:tb-density:v{n:04d}>'.encode()
def edges(c):
 if c==2:return [(a,b) for a in range(64) for b in range(64,128)]
 if c==3:return sorted((a,b) for a in range(64) for b in range(256) if (b-a)%4==1)
 n,k=[(4096,1),(256,16),(0,0),(0,0),(128,2),(128,8),(128,32),(128,64)][c]
 return sorted((a,(a+j)%n) for a in range(n) for j in range(1,k+1))
def synth(c,d):
 es=edges(c);a,b=es[0]
 out=[y for x,y in es if x==a];ins=[x for x,y in es if y==b];two=[y for x,y in es for _ in [0] if x in out]
 # Fixed graph has no duplicate endpoint per source; x membership equivalent to
 # source first-hop expansion, retains path multiplicity across x.
 p=v.P
 nt=b''.join(i(x)+b' '+p+b' '+i(y)+b' .\n' for x,y in es)
 bags=[sorted(i(y) for y in out),sorted(i(x) for x in ins),[p],[],sorted(i(y) for y in two),sorted({i(y) for y in two}),[i(x)+b'\t'+i(y) for x,y in es]]
 b=v.READY+f'DENSITY_V1 {c} {d["id"]}\nHWM start 100\nINPUT {len(es)} {len(nt)} {v.fnv(nt)}\nHWM prebuild 101\nHWM built 102\nHWM fixture_released 102\n'.encode()
 for j,(key,bag) in enumerate(zip(v.IDS,bags)):
  raw=b''.join(x+b'\n' for x in bag);q=d['queries'][key]['sparql'].encode()
  b+=f'Q {j} {key} {len(q)} {len(bag)} {len(raw)}\n'.encode()+q+b'\n'+raw+b'\n'+f'HWM query {j} {103+j} {103+j}\n'.encode()
 return b+f'DONE {c} 7 {len(es)} 109\n'.encode()
proof=[];rejected=0
for c,d in enumerate(v.load_manifest()):
 b=synth(c,d);r=v.exact_receipt(b,b'',c)
 mutations=[(b[:-1],b'',c),(b+b'\n',b'',c),(b,b'error',c),(b,b'',(c+1)%8),
  (b.replace(v.READY,b'BAD\n',1),b'',c),(b.replace(b'HWM built 102',b'HWM built 99',1),b'',c),
  (b.replace(b'HWM query 0 103 103',b'HWM query 0 0 103',1),b'',c),
  (b.replace(b'Q 0 out ',b'Q 1 out ',1),b'',c),
  (b.replace(b'SELECT ?o',b'SELECT ?s',1),b'',c),
  (b.replace(b'<urn:tb-density:v',b'<urn:tb-density:x',1),b'',c),
  (b.replace(b'HWM start 100',b'HWM start 0100',1),b'',c),
  (b.replace(b'HWM prebuild 101',b'HWM prebuild 1048577',1),b'',c),
  (b.replace(b'\nINPUT ',b'\nINPUT 0',1),b'',c),(b'X'*(v.CAP+1),b'',c)]
 # Corrupt lexical result (not query) and input hash independently.
 q=d['queries']['out']['sparql'].encode();at=b.index(q+b'\n')+len(q)+1
 mutations.append((b[:at]+bytes([b[at]^1])+b[at+1:],b'',c))
 parts=b.split(b'\n');idx=next(j for j,x in enumerate(parts) if x.startswith(b'INPUT '));p=parts[idx].split();p[-1]=b'0';parts[idx]=b' '.join(p);mutations.append((b'\n'.join(parts),b'',c))
 for args in mutations:
  try:v.exact_receipt(*args)
  except (ValueError,OverflowError):rejected+=1
  else:raise AssertionError(('accepted mutation',c))
 proof.append({'id':d['id'],'bytes':len(b),'queries':len(r['exact_queries']),'data_sha256':r['data_sha256'],'mutations_rejected':len(mutations)})
out={'scope':'pure synthetic parser exercise only; no native CI/measurement/guard evidence','valid_receipts':len(proof),'exact_bags':sum(x['queries'] for x in proof),'mutation_rejects':rejected,'max_synthetic_bytes':max(x['bytes'] for x in proof),'cases':proof}
print(json.dumps(out,sort_keys=True))
