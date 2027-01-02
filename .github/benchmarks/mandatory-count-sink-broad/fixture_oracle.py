"""Independent pure small RDF-set/bag COUNT oracle; no product/native/files."""
import re,collections
def need(x,msg):
    if not x:raise ValueError(msg)
def uri(k,i):return f'<urn:mcs-broad:{k}{i}>'
P='<urn:mcs-broad:p>';Q='<urn:mcs-broad:q>'
def typed(i):return f'"{i}"^^<http://www.w3.org/2001/XMLSchema#integer>'
def graph(name):
    if name=='cycle':return {(uri('h',i),P,uri('h',(i+1)%128)) for i in range(128)}
    left={'below':127,'tiny':1,'blank-small':1}.get(name,128)
    right={'ratio15':2047,'ratio16':2048,'empty':0,'tiny':1,'blank-small':1}.get(name,128)
    dense=name in ('dense','dup','equal');skew=name=='skew';orient=int(name[-1]) if name.startswith('orient') else 0
    triples=set()
    for predicate,n,side in ((P,left,0),(Q,right,1)):
        for i in range(n):
            h=uri('h',10000+i if name=='disjoint' and side else 0 if dense else i%17 if skew else i)
            leaf=uri('a' if side==0 or name=='equal' else 'b',i)
            if name=='typed' and side==0:
                leaf=(typed(i),'"text"@en','"not-an-int"^^<http://www.w3.org/2001/XMLSchema#integer>',leaf)[i%4]
            if name=='blank-small' and side==0:leaf='_:b'
            triples.add((leaf,predicate,h) if orient&(1<<side) else (h,predicate,leaf))
    need(len(triples)==left+right,'exact set cardinality')
    return triples
PLAIN=re.compile(r'^SELECT \(COUNT\((\*|\?[A-Za-z][A-Za-z0-9_]*)\) AS \?n\) WHERE \{\s*(.*?)\s*\}$')
PAT=re.compile(r'\?(\w+) (<[^>]+>) \?(\w+)\s*\.')
def natural(g,patterns):
    groups=[]
    for s,p,o in patterns:
        groups.append([{s:a,o:b} for a,k,b in g if k==p and (s!=o or a==b)])
    result=[{}]
    for group in groups:
        result=[a|b for a in result for b in group if all(a[k]==b[k] for k in a.keys()&b.keys())]
    return result
def plain(g,case):
    match=PLAIN.fullmatch(case['query'])
    if match is None:return None
    arg,body=match.groups();patterns=PAT.findall(body)
    if len(patterns)!=2 or PAT.sub('',body).strip():return None
    if case['kind'] in ('cancel','parse-error'):return None
    result=natural(g,patterns);n=sum(arg=='*' or arg[1:] in row for row in result)
    a,b=patterns;counts=[sum(k==pat[1] for _,k,_ in g) for pat in patterns]
    common={a[0],a[2]}&{b[0],b[2]}
    small,large=sorted(counts)
    gate=a[0]!=a[2] and b[0]!=b[2] and a[1]!=b[1] and len(common)==1 and small>=128 and large//small<16 and (arg=='*' or arg[1:] in {a[0],a[2],b[0],b[2]}) and case['workers']==1 and case['kind'] not in ('dataset-details','dataset-named')
    return n,((1 if arg=='*' else 2) if gate else 0)
def check(expected):
    cases=expected['cases'];need(len(cases)==141 and len({c['label'] for c in cases})==141,'exact unique matrix')
    cache={};plain_n=0;special_n=0
    for c in cases:
        if c['kind'] in ('parse-error','cancel'):
            need(c['rows']==[] and c['route']==0,'fixed parser/cancel result shape');continue
        g=cache.setdefault(c['fixture'],graph(c['fixture']))
        a=plain(g,c)
        if a is not None:
            n,route=a
            need(c['rows']==[[typed(n)]] and c['route']==route,'independent plain BGP numeric and gate '+c['label']);plain_n+=1;continue
        special_n+=1
        label=c['label'];d=natural(g,[('h',P,'a'),('h',Q,'b')]);n=len(d)
        if label=='dense-distinct-h':result=[[typed(len({x['h'] for x in d}))]]
        elif label=='dense-distinct-a':result=[[typed(len({x['a'] for x in d}))]]
        elif label in ('dense-distinct-star','constant','expression','select-distinct','filter-true','optional-matched','values-fixed','trailing-values-fixed','bind','group-constant','having-true','order','limit1','typed-bound-filter','dataset-from','dataset-graph-clause','property-path','anonymous-root'):result=[[typed(n)]]
        elif label in ('filter-false','optional-unmatched-right','different-missing','repeat-endpoint'):result=[[typed(0)]]
        elif label in ('having-false','limit0','offset1'):result=[]
        elif label=='multiple-counts':result=[[typed(n),typed(len({x['a'] for x in d}))]]
        elif label=='filter-equality':result=[[typed(sum(x['a']==x['b'] for x in d))]]
        elif label=='optional-unmatched-left':result=[[typed(sum(k==P for _,k,_ in g))]]
        elif label=='union-duplicate':result=[[typed(2*sum(k==P for _,k,_ in g))]]
        elif label=='union-distinct':result=[[typed(len({b for _,k,b in g if k==P}))]]
        elif label=='group-projected':
            groups=collections.Counter(x['h'] for x in d);result=sorted([[h,typed(v)] for h,v in groups.items()])
        elif label=='fixed-endpoint':result=[[typed(sum(x['a']==uri('a',0) for x in d))]]
        elif label=='variable-predicate':
            q_by_h=collections.Counter(a for a,k,_ in g if k==Q);result=[[typed(sum(q_by_h[a] for a,_,_ in g))]]
        elif label=='disconnected':result=[[typed(sum(k==P for _,k,_ in g)*sum(k==Q for _,k,_ in g))]]
        elif label=='two-common-endpoints':result=[[typed(sum(x['a']==x['b'] for x in d))]]
        elif label=='blank-filter':result=[[typed(sum(x['a'].startswith('_:') for x in d))]]
        else:raise ValueError('unclassified '+label)
        need(c['rows']==result and c['route']==0,'independent fallback exact result '+label)
    return {'plain_cases':plain_n,'special_cases':special_n,'parse_or_cancel':6,'native':False}
if __name__=='__main__':raise SystemExit("HARD HOLD: pure oracle is not a launcher")
