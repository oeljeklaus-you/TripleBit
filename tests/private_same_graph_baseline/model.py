"""Static independent exact fixture and future output validator. No native."""
from pathlib import Path
import hashlib,json,statistics,sys
N=512;SCOPES=8
SHAPES={"below":512,"above":1024}
SHAPE=sys.argv[1] if len(sys.argv)>1 else "below"
if SHAPE not in SHAPES:raise ValueError("exact shape")
FILLERS=SHAPES[SHAPE];SEED=8*(64+FILLERS+1);SEEDS=(SEED+63)//64
def need(v,m):
    if not v:raise ValueError(m)
def iri(role,a,b=0):return f'<urn:sg:{role}:{a}:{b}>'
def before(i):s,r=i%8,i//8;return iri('subject',s,r),iri('predicate',s),iri('old',s,r)
def after(i):s,r=i%8,i//8;return iri('subject',s,r),iri('predicate',s),iri('new',s)
def line(t):return ' '.join(t)+' . '
def change(i):return 'DELETE DATA { '+line(before(i))+'}; INSERT DATA { '+line(after(i))+'}'
def digest(b):return hashlib.sha256(b).hexdigest()
rows=[]
for s in range(8):
    rows.append((iri('anchor',s),iri('predicate',s),iri('new',s)))
    rows.extend(before(r*8+s) for r in range(64))
    rows.extend((iri('filler-s',s,r),iri('predicate',s),iri('filler-o',s,r)) for r in range(FILLERS))
base=set(rows);terms={t for r in rows for t in r}
need(len(base)==len(rows)==SEED,'unique initial rows')
SLOTS=len(terms)+1
need((SLOTS>=16384)==(SHAPE=='above'),'source-model threshold admission')
need(all(before(i) in base and after(i) not in base and all(t in terms for t in after(i)) for i in range(N)),'all existing IDs, exact changes')
seed=['INSERT DATA { '+''.join(map(line,rows[i:i+64]))+'}' for i in range(0,len(rows),64)]
# Original fixture's conservative parser bound, same as prior adaptive runner.
charge=lambda raw,rs:64*len(raw.encode())+4096*(4*len(rs)+14)+8*sum(len(s)+len(p) for s,p,o in rs)
need(len(seed)==SEEDS and all(len(x.encode())<=8192 and charge(x,rows[i*64:(i+1)*64])<=4*1024**2 for i,x in enumerate(seed)),'bounded seeded parser')
need(all(len(change(i).encode())<=8192 for i in range(N)),'bounded offered bodies')
scopekeys=[{(direction,r[column]) for r in rows if r[1]==iri('predicate',s) for direction,column in [('out',0),('in',2)]} for s in range(8)]
need(all(not(scopekeys[a]&scopekeys[b]) for a in range(8) for b in range(a+1,8)),'disjoint directional endpoint scopes')
for n in [1,2,4,8]:
    need(all(len({i%8 for i in range(r*n,(r+1)*n)})==n for r in range(N//n)),'disjoint round predicates')
def oracle(ids):
    bag=set(base)
    for i in ids:
        need(before(i) in bag and after(i) not in bag,'duplicate/invalid accepted ID')
        bag.remove(before(i));bag.add(after(i))
    need(len(bag)==SEED,'exact cardinality')
    return digest('\n'.join('\t'.join(t) for t in sorted(bag)).encode())
def stats(samples):
    # Descriptive only; no CI performance result, enough samples required.
    s=sorted(samples);return {'n':len(s),'p50_ns':statistics.median(s) if s else None,'p95_ns':s[(95*len(s)+99)//100-1] if len(s)>=64 else None,'max_ns':max(s) if s else None}
def verify_grid(raw,n):
    need(n in (1,2,4,8),'concurrency')
    records=[];header=[];passed=[]
    for l in raw.splitlines():
        x=l.split()
        if x[:1]==['OFFER']:records.append(x)
        elif x[:1]==['GRID']:header.append(x)
        elif x[:2]==['PASS','GRID']:passed.append(x)
        else:raise ValueError('unexpected output')
    need(len(records)==512 and len(header)==len(passed)==1,'exact log record inventory')
    h=header[0];need(len(h)==5 and list(map(int,h[1:4]))==[n,N,N//n] and int(h[4])>0,'exact header')
    need(passed[0]==['PASS','GRID',str(n),'old/new','exact',str(SEED),'accepted',str(N//n)],'actual semantic pass marker')
    ids=[];all_ns=[];ok_ns=[];counts={'accepted':0,'writer_busy':0,'stale':0}
    for round in range(N//n):
        winners=[]
        for lane in range(n):
            i=round*n+lane;x=records[i]
            need(len(x) in (7,11) and list(map(int,x[1:5]))==[n,i,i%8,SEEDS+round],'exact offered version/ID/scope')
            status=x[5];need(status in counts and int(x[6])>0,'typed result/time');counts[status]+=1;all_ns.append(int(x[6]))
            if status=='accepted':
                need(len(x)==11 and list(map(int,x[7:]))==[SEEDS+round,SEEDS+round+1,1,1],'exact accepted receipt')
                winners.append(i);ok_ns.append(int(x[6]))
            else:need(len(x)==7,'no refusal receipt')
        need(len(winners)==1,'exact one winner per shared-token round');ids.extend(winners)
    need(counts['accepted']==N//n,'acceptance conservation')
    return {'n':n,'offered':N,'counts':counts,'accepted_ids':ids,'expected_final_bag_sha256':oracle(ids),'success_only':stats(ok_ns),'all_offered':stats(all_ns),'raw_wall_ns':int(h[4]),'performance_claim_allowed':False}
def synthetic(n):
    lines=[]
    for r in range(N//n):
        for j in range(n):
            i=r*n+j;status='accepted' if j==0 else 'writer_busy' if j%2 else 'stale'
            lines.append(f'OFFER {n} {i} {i%8} {SEEDS+r} {status} {i+1}'+(f' {SEEDS+r} {SEEDS+r+1} 1 1' if j==0 else ''))
    return '\n'.join(lines+[f'GRID {n} 512 {512//n} 12345',f'PASS GRID {n} old/new exact {SEED} accepted {512//n}'])
if __name__=='__main__':
    if len(sys.argv)==4:print(json.dumps(verify_grid(Path(sys.argv[3]).read_text(),int(sys.argv[2])),sort_keys=True))
    else:
        for n in [1,2,4,8]:
            raw=synthetic(n);r=verify_grid(raw,n);print('MODEL ONLY',n,r['counts'],'accepted literal bag SHA',r['expected_final_bag_sha256'])
        raw=synthetic(2)
        for bad in [raw.replace(f'OFFER 2 0 0 {SEEDS} accepted',f'OFFER 2 0 0 {SEEDS} writer_busy',1),raw.replace(f'OFFER 2 1 1 {SEEDS} writer_busy 2',f'OFFER 2 1 1 {SEEDS} accepted 2 {SEEDS} {SEEDS+1} 1 1',1),raw.replace(f'OFFER 2 1 1 {SEEDS}',f'OFFER 2 1 1 {SEEDS+1}',1),raw.replace('PASS GRID','HOLD GRID',1),raw.replace(f'OFFER 2 1 1 {SEEDS} writer_busy',f'OFFER 2 1 1 {SEEDS} oom',1)]:
            try:verify_grid(bad,2)
            except ValueError:pass
            else:raise ValueError('accepted invalid log model')
        print('PASS shape',SHAPE,'dictionary_slots',SLOTS,'static seeds',len(seed),'max bytes',max(map(len,seed)),'max modeled parser charge',max(charge(x,rows[i*64:(i+1)*64]) for i,x in enumerate(seed)), 'seed order SHA',digest('\n'.join('\t'.join(r) for r in rows).encode()),'full RDF SHA',oracle([]),'no native')
