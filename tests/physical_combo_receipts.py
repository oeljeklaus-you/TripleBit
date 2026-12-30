"""Pure independent fixture/oracle/receipt model. Never invokes product/native."""
from collections import Counter,defaultdict
from itertools import product
from functools import lru_cache
import hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
WARM=16
FRAME=256
SAMPLES=((98304,98304),(49152,49152,49152,49152),(256,256,256,128,128,128,2048,512,256,256,512),(65536,1024,256,128,64,128))
NAMES=(('missing','limit-zero'),('identity','simple-lookup','both-bound-variable-predicate','repeated-ask'),('serial-scan-window','parallel-scan-free','parallel-scan-held','parallel-join-free','parallel-join-held','merge-join','skew-indexed','semi-join','algebra-ordered-late-pair','algebra-wal-fallback','scope-distinct-order-limit'),('count-metadata','count-chunks','factorized-star','bounded-id-group','bounded-id-fallback','ordinary-count-distinct'))
EXPECTED_ROWS=((0,0),(1,1,1,0),(1023,1024,1024,4096,4096,4096,64,512,17,17,19),(1,1,1,1,9000,1))
def require(ok,reason):
    if not ok:raise ValueError(reason)
def I(name):return '<urn:phys:'+name+'>'
def T(kind,n):
    require(0<=n<=999999,'IRI')
    return I(kind+f'{n:06d}')
def integer(n):return '"'+str(n)+'"^^<http://www.w3.org/2001/XMLSchema#integer>'
def nt(t):return ' '.join(t)+' .\n'
def B(s,p,o):return ' '.join((s,p,o))+' . '
def Q(v,body):return 'SELECT '+v+' WHERE { '+body+' }'
def fnv(data,start=14695981039346656037):
    for b in data:start=((start^b)*1099511628211)&((1<<64)-1)
    return start
def bag_hash(rows,ordered):
    rows=rows if ordered else sorted(rows)
    return fnv(b''.join(b''.join(t.encode()+b'\0' for t in r)+b'\xff' for r in rows))
# A bounded lexical relational reference join, separate from product and
# from helper arithmetic. Repeated variables and duplicate projected rows.
def join(rdf,patterns):
    by_pred=defaultdict(list);by_s=defaultdict(list);by_o=defaultdict(list)
    for t in rdf:
        by_pred[t[1]].append(t);by_s[(t[1],t[0])].append(t);by_o[(t[1],t[2])].append(t)
    rows=[{}]
    for s,p,o in patterns:
        nxt=[]
        for row in rows:
            def bound(x):return row.get(x) if x.startswith('?') else x
            sv,pv,ov=bound(s),bound(p),bound(o)
            candidates=by_s.get((pv,sv),[]) if pv and sv else by_o.get((pv,ov),[]) if pv and ov else by_pred.get(pv,[]) if pv else rdf
            for triple in candidates:
                merged=dict(row)
                for key,val in zip((s,p,o),triple):
                    if key.startswith('?'):
                        if key in merged and merged[key]!=val:break
                        merged[key]=val
                    elif key!=val:break
                else:nxt.append(merged)
        rows=nxt
    return rows
def project(bindings,variables):return [tuple(b.get(v,'') for v in variables) for b in bindings]

@lru_cache(maxsize=23)
def fixture(bundle,cls):
    p,q,r,a,bb=map(I,('p','q','r','a','b'));rdf=[];mutation=[];want=[];ordered=ask=truth=False
    if bundle<2:
        rdf=[(a,p,bb),(bb,p,bb),(bb,q,a)]
        if bundle==0:
            query=Q('?o',B(I('missing') if cls==0 else a,p,'?o'))+(' LIMIT 0' if cls==1 else '')
            want=project(join(rdf,[(I('missing') if cls==0 else a,p,'?o')]),('?o',))[:0 if cls==1 else None]
        elif cls==0:query='SELECT * WHERE { }';want=project(join(rdf,[]),())
        elif cls==1:query=Q('?o',B(a,p,'?o'));want=project(join(rdf,[(a,p,'?o')]),('?o',))
        elif cls==2:query=Q('?pred',B(bb,'?pred',a));want=project(join(rdf,[(bb,'?pred',a)]),('?pred',))
        else:query='ASK WHERE { '+B('?x',p,'?x')+' }';ask=True;truth=bool(join(rdf,[('?x',p,'?x')]))
    elif bundle==2:
        if cls<=2:
            rdf=[(T('s',i),p,T('o',i)) for i in range(16384)]
            n=1023 if cls==0 else 1024;query=Q('?s ?o',B('?s',p,'?o'))+' LIMIT '+str(n)
            ordered=True;want=project(join(rdf,[('?s',p,'?o')]),('?s','?o'))[:n]
        elif cls<=6:
            left,right=(64,2048) if cls==6 else (4096,4096)
            rdf=[(T('s',i),p,T('x',i)) for i in range(left)]+[(T('x',i),q,T('o',i)) for i in range(right)]
            query=Q('?s ?o',B('?s',p,'?x')+B('?x',q,'?o'))
            want=project(join(rdf,[('?s',p,'?x'),('?x',q,'?o')]),('?s','?o'))
        elif cls==7:
            for i in range(512):rdf += [(T('s',i),p,T('x',i)),(T('x',i),q,T('y',i)),(T('y',i),r,T('o',i))]
            query=Q('?s ?o',B('?s',p,'?x')+B('?x',q,'?y')+B('?y',r,'?o'))
            want=project(join(rdf,[('?s',p,'?x'),('?x',q,'?y'),('?y',r,'?o')]),('?s','?o'))
        elif cls in (8,9):
            seed,target,hub=map(I,('seed','target','hub'))
            for i in range(5120):
                if i<1024 and i%7==0:continue
                if i==1:rdf += [(T('k',i),target,T('v',10000+j)) for j in range(1300)]
                else:rdf.append((T('k',i),target,T('v',i)))
            rdf += [(T('k',i),seed,hub) for i in range(1024)]
            if cls==9:mutation=[(T('k',0),target,I('v-new'))]
            query=Q('?k ?v',B('?k',seed,hub)+B('?k',target,'?v'))+' ORDER BY ?k ?v LIMIT 17 OFFSET 1021'
            all_rows=sorted(project(join(rdf+mutation,[('?k',seed,hub),('?k',target,'?v')]),('?k','?v')))
            require(len(all_rows)==2176+len(mutation),'independent late witness count')
            want=all_rows[1021:1038];ordered=True
        else:
            opt=I('opt')
            for i in range(256):
                s,v,w,z=(T(k,i) for k in ('r','v','w','z'));rdf += [(s,p,v),(s,p,w),(v,q,z),(w,q,z),(v,opt,I('defined'))]
            bgp=B('?s',p,'?x')+B('?x',q,'?z')
            query=Q('DISTINCT ?s','{ '+bgp+' OPTIONAL { '+B('?x',opt,'?v')+'} } UNION { '+bgp+'}')+' ORDER BY ?s LIMIT 19 OFFSET 7'
            rows=join(rdf,[('?s',p,'?x'),('?x',q,'?z')])
            opt_rows=[]
            for row in rows:
                m=join(rdf,[(row['?x'],opt,'?v')]);opt_rows.extend([{**row,**x} for x in m] or [row])
            combined=project(opt_rows+rows,('?s',));require(len(combined)==1024 and set(Counter(combined).values())=={4},'exact union+optional multiplicity')
            want=sorted(set(combined))[7:26];ordered=True
    elif bundle==3:
        if cls in (0,5):
            rdf=[(T('s',i),p,T('o',i)) for i in range(16384)]
            rows=join(rdf,[('?s',p,'?o')])
            if cls==0:query=Q('(COUNT(*) AS ?n) (COUNT(?absent) AS ?u)',B('?s',p,'?o'));want=[(integer(len(rows)),integer(sum('?absent'in b for b in rows)))]
            else:query=Q('(COUNT(DISTINCT ?o) AS ?n)',B('?s',p,'?o'));want=[(integer(len({b['?o'] for b in rows})),)]
        elif cls==1:
            rdf=[(T('s',i),p,I('other') if i%4 else T('s',i)) for i in range(32768)]+[(p,p,p)]
            query=Q('(COUNT(*) AS ?n) (COUNT(?x) AS ?b) (COUNT(?absent) AS ?u)',B('?x',p,'?x'))
            rows=join(rdf,[('?x',p,'?x')]);want=[(integer(len(rows)),integer(sum('?x'in b for b in rows)),integer(sum('?absent'in b for b in rows)))]
        elif cls==2:
            for i in range(4096):rdf.extend([(T('h',i),p,T('a',i*4+j)) for j in range(4)]+[(T('h',i),q,T('b',i*3+j)) for j in range(3)])
            query=Q('(COUNT(*) AS ?n)',B('?h',p,'?a')+B('?h',q,'?b'))
            want=[(integer(len(join(rdf,[('?h',p,'?a'),('?h',q,'?b')]))),)]
        else:
            rdf=[(T('s',i),p,I('target')) for i in range(9000)];rows=join(rdf,[('?s',p,'?o')])
            if cls==3:
                query=Q('?o (COUNT(?s) AS ?n)',B('?s',p,'?o'))+' GROUP BY ?o'
                want=[(k,integer(v)) for k,v in Counter(b['?o'] for b in rows).items()]
            else:
                query=Q('?s (COUNT(?o) AS ?n)',B('?s',p,'?o'))+' GROUP BY ?s ORDER BY ?s'
                want=sorted((k,integer(v)) for k,v in Counter(b['?s'] for b in rows).items());ordered=True
    else:raise ValueError('bundle')
    require(len(rdf)==len(set(rdf)) and len(want)==EXPECTED_ROWS[bundle][cls],'exact fixture/result cardinality')
    require(not mutation or not set(mutation)&set(rdf),'exact unique WAL insert')
    data=''.join(nt(t) for t in rdf).encode();mut=''.join(nt(t) for t in mutation).encode()
    return dict(rows=tuple(want),row_count=len(want),ask=ask,truth=truth,ordered=ordered,fixture_sha256=hashlib.sha256(data).hexdigest(),mutation_sha256=hashlib.sha256(mut).hexdigest(),query_sha256=hashlib.sha256(query.encode()).hexdigest(),f_fixture=fnv(data),f_mutation=fnv(mut),f_query=fnv(query.encode()),f_bag=bag_hash(want,ordered))
def disk_class(bundle,cls):return (bundle==2 and cls in (8,9)) or (bundle==3 and cls in (3,4))
def class_header(bundle,cls,snapshot):
    q=fixture(bundle,cls)
    return ('CLASS '+' '.join(map(str,(cls,SAMPLES[bundle][cls],WARM,q['row_count'],int(q['ask']),int(q['truth']),int(q['ordered']),q['f_fixture'],q['f_mutation'],q['f_query'],q['f_bag'])))+' '+snapshot+'\n').encode()
def encode(x):
    require(type(x) is int and 0<x<10_000_000_000,'positive bounded ns')
    out=bytearray()
    while x:
        b=x&127;x>>=7;out.append(b|(128 if x else 0))
    return bytes(out)
def decode(raw,n):
    p=0;out=[]
    for _ in range(n):
        v=0;start=p
        for k in range(5):
            require(p<len(raw),'truncated ULEB');c=raw[p];p+=1;v|=(c&127)<<(7*k)
            if not c&128:break
        else:raise ValueError('overlong ULEB')
        require(0<v<10_000_000_000 and raw[start:p]==encode(v),'canonical positive bounded ULEB')
        out.append(v)
    require(p==len(raw),'exact payload length');return out
def read_line(raw,p):
    i=raw.find(b'\n',p);require(p<=i and i-p<=512,'bounded exact text line')
    return raw[p:i+1],i+1
def read_receipts(raw,stderr,bundle):
    require(type(raw) is bytes and type(stderr) is bytes and not stderr and len(raw)<=1048576 and raw.startswith(READY),'exact bounded prework wire')
    line,p=read_line(raw,len(READY));match=re.fullmatch(rb'SCOPE PHYSICAL-COMBO-LEB128-V1 ([0-3]) ([2-8])\n',line)
    require(match and int(match[1])==bundle,'exact scope and safe actual worker capacity')
    cap=int(match[2]);results=[]
    for cls,n in enumerate(SAMPLES[bundle]):
        line,p=read_line(raw,p);snapshot=line.rstrip(b'\n').rsplit(b' ',1)[-1]
        require((re.fullmatch(rb'[a-f0-9]{64}',snapshot) is not None) if disk_class(bundle,cls) else snapshot==b'-','exact snapshot digest field')
        require(line==class_header(bundle,cls,snapshot.decode()),'exact class/work/result fingerprint')
        vals=[]
        for offset in range(0,n,FRAME):
            used=min(FRAME,n-offset);line,p=read_line(raw,p)
            m=re.fullmatch(rb'TIMES (0|[1-9][0-9]*) (0|[1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*)\n',line)
            require(m and tuple(map(int,m.groups()[:3]))==(cls,offset,used) and len(line)<=32,'exact canonical frame header')
            size=int(m[4]);require(used<=size<=5*used and p+size<len(raw) and raw[p+size]==10,'bounded frame bytes and delimiter')
            vals.extend(decode(raw[p:p+size],used));p+=size+1
        require(len(vals)==n,'complete raw samples')
        ordered=sorted(vals);total=sum(vals)
        results.append(dict(cls=cls,name=NAMES[bundle][cls],samples=n,snapshot_sha256=snapshot.decode(),total_api_ns=total,sufficient=total>=100_000_000,qps=n*1e9/total,p50_ns=ordered[(50*n+99)//100-1],p95_ns=ordered[(95*n+99)//100-1],p99_ns=ordered[(99*n+99)//100-1],sample_sha256=hashlib.sha256(b''.join(encode(v) for v in vals)).hexdigest()))
    line,p=read_line(raw,p);require(line==f'DONE {bundle} {len(results)} {sum(SAMPLES[bundle])}\n'.encode() and p==len(raw),'exact terminal inventory and EOF')
    return dict(bundle=bundle,cap=cap,classes=results,stdout_sha256=hashlib.sha256(raw).hexdigest(),verified=True)
def compare(arms):
    # Only four complete independently verified same-job raw results may reach here.
    require(len(arms)==4 and all(a['verified'] is True for a in arms),'all four exact arms')
    require([a['mode'] for a in arms]==['OFF','ON','ON','OFF'],'exact ABBA mode order')
    bundle=arms[0]['bundle'];cap=arms[0]['cap']
    require(all(a['bundle']==bundle and a['cap']==cap and len(a['classes'])==len(SAMPLES[bundle]) for a in arms),'same bundle/work/actual worker capacity')
    outcomes=[]
    for k,name in enumerate(NAMES[bundle]):
        rows=[a['classes'][k] for a in arms]
        require(all(r['cls']==k and r['samples']==SAMPLES[bundle][k] for r in rows),'matched sample inventory')
        require(len({r['snapshot_sha256'] for r in rows})==1,'same byte-exact disk snapshot family across arms')
        adequate=all(r['total_api_ns']>=100_000_000 for r in rows)
        pairs=[]
        if adequate:
            for off,on in ((rows[0],rows[1]),(rows[3],rows[2])):
                rate=off['total_api_ns']/on['total_api_ns']
                p95=on['p95_ns']/off['p95_ns']
                p99=on['p99_ns']/off['p99_ns']
                bad=off['total_api_ns']*20<on['total_api_ns']*19 or on['p95_ns']*20>off['p95_ns']*21 or on['p99_ns']*20>off['p99_ns']*21
                pairs.append(dict(qps_ratio=rate,p50_ratio=on['p50_ns']/off['p50_ns'],p95_ratio=p95,p99_ratio=p99,adverse=bad))
        outcomes.append(dict(cls=k,name=name,adequate=adequate,pairs=pairs))
    inadequate=[r['cls'] for r in outcomes if not r['adequate']]
    adverse=[r['cls'] for r in outcomes if any(p['adverse'] for p in r['pairs'])]
    state='HOLD_ADVERSE' if adverse else 'HOLD_INSUFFICIENT_TIME' if inadequate else 'ARCHITECTURE_REVIEW_ONLY'
    return dict(bundle=bundle,classes=outcomes,inadequate=inadequate,adverse=adverse,status=state,no_automatic_merge=True)
def wire(bundle,value):
    out=bytearray(READY+f'SCOPE PHYSICAL-COMBO-LEB128-V1 {bundle} 4\n'.encode())
    for cls,n in enumerate(SAMPLES[bundle]):
        out.extend(class_header(bundle,cls,'a'*64 if disk_class(bundle,cls) else '-'))
        for offset in range(0,n,FRAME):
            count=min(FRAME,n-offset);data=encode(value)*count
            out.extend(f'TIMES {cls} {offset} {count} {len(data)}\n'.encode());out.extend(data+b'\n')
    out.extend(f'DONE {bundle} {len(SAMPLES[bundle])} {sum(SAMPLES[bundle])}\n'.encode())
    return bytes(out)
def model():
    for bundle,ns in enumerate(SAMPLES):
        raw=wire(bundle,9_999_999_999);bound=5*sum(ns)+32*sum((n+255)//256 for n in ns)+4096
        require(len(raw)<=bound<=1048576,'exact conservative raw bound')
        verified=read_receipts(raw,b'',bundle);require(all(x['p99_ns']==9_999_999_999 for x in verified['classes']),'exact worst wire decoded')
        for invalid in [raw[:-1],raw+b'x',raw.replace(b'CLASS 0 ',b'CLASS 1 ',1),raw.replace(b'TIMES 0 0 ',b'TIMES 0 1 ',1),raw.replace(READY,b'WRONG\n',1)]:
            try:read_receipts(invalid,b'',bundle)
            except ValueError:pass
            else:raise AssertionError('invalid wire accepted')
        require(verified['cap']==4,'capacity receipt')
        print('bundle',bundle,'classes',len(ns),'samples',sum(ns),'wire',len(raw),'bound',bound)
    # Native callback model: preserve multiplicities under all small sequences,
    # reject unexpected/missing/duplicate beyond intended; ordered sequence exact.
    universe=(('a',),('b',),('a','b'));cases=0
    for n in range(4):
        for expected in product(universe,repeat=n):
            if len({len(x) for x in expected})>1:continue
            k=Counter(expected);width=len(expected[0]) if expected else 0
            for m in range(4):
                for actual in product(universe,repeat=m):
                    seen=Counter();admitted=True
                    for row in actual:
                        if len(row)!=width or row not in k or seen[row]>=k[row]:admitted=False;break
                        seen[row]+=1
                    admitted=admitted and seen==k
                    require(admitted==(Counter(actual)==k),'exact bag multiplicity model')
                    cases+=1
    import copy
    verified=read_receipts(wire(0,2000),b'',0)
    arms=[{**copy.deepcopy(verified),'mode':m} for m in ('OFF','ON','ON','OFF')]
    require(compare(arms)['status']=='ARCHITECTURE_REVIEW_ONLY','neutral exact adequate comparison')
    changed=copy.deepcopy(arms);changed[1]['classes'][0]['p99_ns']=2101
    require(compare(changed)['status']=='HOLD_ADVERSE','strict >5% P99 regression')
    changed=copy.deepcopy(arms);changed[1]['classes'][0]['p95_ns']=2101
    require(compare(changed)['status']=='HOLD_ADVERSE','strict >5% P95 regression')
    changed=copy.deepcopy(arms);changed[1]['classes'][0]['total_api_ns']=arms[0]['classes'][0]['total_api_ns']*106//100
    require(compare(changed)['status']=='HOLD_ADVERSE','strict >5% QPS decline')
    changed=copy.deepcopy(arms);changed[1]['classes'][0]['total_api_ns']=99_999_999
    require(compare(changed)['status']=='HOLD_INSUFFICIENT_TIME' and compare(changed)['classes'][0]['pairs']==[],'no inadequate ratio')
    changed=copy.deepcopy(arms);changed[1]['classes'][0]['snapshot_sha256']='b'*64
    try:compare(changed)
    except ValueError:pass
    else:raise AssertionError('different disk identity accepted')
    for raw in [b'\x80\0',b'\x80',b'\0',b'\x80'*5,b'\xff'*4+b'\x7f',b'\x01\x01']:
        try:decode(raw,1)
        except ValueError:pass
        else:raise AssertionError('invalid encoding accepted')
    print('exact pure model cases',cases)
if __name__=='__main__':model()
