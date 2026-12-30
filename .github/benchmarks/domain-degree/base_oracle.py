"""Independent synthetic receipt model, no database/runtime/native."""
import hashlib,json,re,math
from collections import Counter

def expected():
    triples=set()
    def a(i): return f"<urn:a{i}>"
    seed="<urn:seed>";yes="<urn:yes>";p="<urn:p>";q="<urn:q>"; b0="<urn:b0>";b1="<urn:b1>"
    for i in range(128):
        k=a(i);triples.add((k,seed,yes))
        if i%4:
            triples.update(((k,p,b0),(b0,q,k),(b1,q,k)))
            if i%3==0: triples.add((k,p,b1))
        if i%17==0: triples.add((k,p,k))
    triples.update(((b0,"<urn:tail>",yes),(b1,"<urn:tail>",yes),(yes,"<urn:end>","<urn:ok>")))
    # Independent relational formula for the fixture's fixed seed/end
    # chain, not a general SPARQL evaluator. Ensure seed/end is unique.
    seeds={s for s,r,o in triples if r==seed and (o,"<urn:end>","<urn:ok>") in triples}
    bags=[[] for _ in range(6)]
    for s,r,o in triples:
        if s in seeds:
            bags[4].append(s)
            if r==p:
                bags[0].append(s)
                if o==b0: bags[2].append(s)
                if o==s: bags[3].append(s)
                if (o,"<urn:tail>",yes) in triples: bags[5].append(s)
        if r==q and o in seeds: bags[1].append(o)
    out=[]
    for bag in bags:
        bag.sort();h=14695981039346656037
        for value in bag:
            for byte in value.encode()+b'\0':
                h=((h^byte)*1099511628211)&((1<<64)-1)
        out.append((len(bag),h,hashlib.sha256('\n'.join(bag).encode()).hexdigest()))
    return len(triples),out

def parse(raw,mode):
    if mode not in ('off','on'): raise ValueError('mode')
    if len(raw)>1048576 or not raw.endswith(b'\n') or any(b<32 and b!=10 or b>126 for b in raw): raise ValueError('raw bound')
    lines=raw.decode('ascii').splitlines()
    if len(lines)!=1+1+6*(1+1024)+1 or lines[:2]!=['B1_WORKLOAD_READY_V1','DEGREE V1']:
        raise ValueError('receipt shape')
    i=2;out=[];_,exp=expected()
    for cls,(rows,h,bag_hash) in enumerate(exp):
        pattern=r'CLASS '+str(cls)+r' '+str(rows)+r' '+str(h)+r' 16 1024 (0|[1-9][0-9]*)'
        m=re.fullmatch(pattern,lines[i]);i+=1
        if not m: raise ValueError('class receipt')
        opens=int(m[1])
        # Only positive controls have predeclared target-reduction proof.
        # Negative and mixed classes may still optimize unrelated edges.
        if cls in (0,1) and opens!=(0 if mode=='on' else 128): raise ValueError('eligible class open proof')
        samples=[]
        for j in range(1024):
            m=re.fullmatch(r'S '+str(cls)+r' '+str(j)+r' ([1-9][0-9]{0,9}) '+str(rows)+' '+str(h),lines[i]);i+=1
            if not m:raise ValueError('sample receipt')
            ns=int(m[1])
            if ns>=10000000000:raise ValueError('sample bound')
            samples.append(ns)
        a=sorted(samples)
        out.append({'class':cls,'rows_per_query':rows,'fnv64':h,'bag_sha256':bag_hash,'target_reduction_opens':opens,
                    'samples':len(a),'p50_ns':a[math.ceil(.5*len(a))-1],'p95_ns':a[math.ceil(.95*len(a))-1],
                    'sum_timed_ns':sum(a),'timed_qps':len(a)*1e9/sum(a)})
    m=re.fullmatch(r'DONE 6 6144 ([1-9][0-9]{0,11})',lines[i])
    if not m: raise ValueError('done receipt')
    wall=int(m[1])
    if wall<sum(x['sum_timed_ns'] for x in out) or wall>=180_000_000_000:raise ValueError('wall bound')
    return {'mode':mode,'raw_sha256':hashlib.sha256(raw).hexdigest(),'body_wall_ns':wall,
            'classes':out,'timed_qps':6144e9/sum(x['sum_timed_ns'] for x in out)}

def synthetic(mode):
    lines=['B1_WORKLOAD_READY_V1','DEGREE V1']
    _,out=expected()
    for cls,(n,h,_) in enumerate(out):
        opens=0 if mode=='on' else 128
        lines.append(f'CLASS {cls} {n} {h} 16 1024 {opens}')
        for i in range(1024):lines.append(f'S {cls} {i} {50000+i} {n} {h}')
    lines.append('DONE 6 6144 1000000000')
    return ('\n'.join(lines)+'\n').encode()

if __name__=='__main__':
    _,e=expected()
    positives=[parse(synthetic(m),m) for m in ('off','on')]
    a=synthetic('off')
    bad=[a[:-1],a.replace(b'S 0 0 ',b'S 0 1 ',1),a.replace(b'16 1024 128',b'16 1024 0',1),a.replace(b'DONE 6 6144',b'DONE 6 6143'),
         a.replace(b'50000 ',b'0 ',1),a.replace(b'DONE 6 6144 1000000000',b'DONE 6 6144 1'),a+b'X\n',b'x'*1048577,a.replace(b'\n',b'\r\n',1)]
    for b in bad:
        try:parse(b,'off')
        except ValueError:continue
        raise AssertionError('bad receipt accepted')
    print(json.dumps({'kind':'synthetic-oracle-not-product','triples':expected()[0],
          'classes':e,'raw_bytes':len(a),'model_exact_receipts':len(positives),'negative_rejections':len(bad)},indent=2))
