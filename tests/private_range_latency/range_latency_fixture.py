# Deterministic range comparison fixture/oracle; no native execution or writes.
from collections import Counter
import hashlib,json
P='<urn:rr:p>'
SEED='<urn:rr:seed>'
SEEDPOINT='<urn:rr:pointseed>'
GAP='<urn:rr:gap>'
FLAG='<urn:rr:flag>'
HUB='<urn:rr:hub>'
def iri(tag,i):return f'<urn:rr:{tag}:{100000+i}>'
def sha(x):return hashlib.sha256(x).hexdigest()
def model(incoming, materialize=False):
    data=[];pairs=[]
    for i in range(2080):
        k=iri('k',i)
        if i%17:
            for j in range(1301 if i==1 else 1+i%5):
                v=iri('v',2080*8+j if i==1 else i*8+j)
                pairs.append((k,v))
                t=(v,P,k) if incoming else (k,P,v)
                data.append(t)
                if i==2:data.append(t)
        if i<64:
            data.append((k,SEED,HUB))
            if i%3==0:
                for j in range(2):data.append((k,FLAG,iri('f',j)))
        elif i%17==0:data.append((k,GAP,HUB))
    target=set(pairs)
    # Seed pair hits and known-ID misses; all terms already exist in target's
    # endpoint dictionary. No missing term fast-path. Restrict to 64 seeds.
    pointseeds=set()
    for i in range(64):
        k,v=pairs[(i*97+331)%len(pairs)]
        pointseeds.add((k,v))
        u,w=pairs[(i*97+349)%len(pairs)]
        if (k,w) not in target:pointseeds.add((k,w))
    for k,v in sorted(pointseeds):data.append((v,SEEDPOINT,k) if incoming else (k,SEEDPOINT,v))
    targetpattern=f'?v {P} ?k' if incoming else f'?k {P} ?v'
    seedpoint=f'?v {SEEDPOINT} ?k' if incoming else f'?k {SEEDPOINT} ?v'
    rangepattern=f'?k {SEED} {HUB} . {targetpattern}'
    rangeoracle=[(k,v) for k,v in pairs if int(k.rsplit(':',1)[1][:-1])-100000<64]
    knownhits=sorted(target&pointseeds)
    knownmisses=sorted(pointseeds-target)
    assert knownhits and knownmisses
    # Repeated point queries are distinct from point joins; use an interior
    # known hit and a known-IDs miss, verify actual profiles separately.
    hit=knownhits[len(knownhits)//2]
    miss=knownmisses[len(knownmisses)//2]
    def exact(t):
        k,v=t
        return f'{v} {P} {k}' if incoming else f'{k} {P} {v}'
    classes={
      'point-hit-ask':(f'ASK {{ {exact(hit)} }}',True),
      'point-known-miss-ask':(f'ASK {{ {exact(miss)} }}',False),
      'point-join':(f'SELECT ?k ?v {{ {seedpoint} . {targetpattern} }} ORDER BY ?k ?v',knownhits),
      'range-join':(f'SELECT ?k ?v {{ {rangepattern} }} ORDER BY ?k ?v',sorted(rangeoracle)),
      'broad-control':(f'SELECT ?k ?v {{ {targetpattern} }} ORDER BY ?k ?v',sorted(target)),
    }
    nt=''.join(' '.join(t)+' .\n' for t in data).encode()
    oracle_rdf=''.join('\t'.join(t)+'\n' for t in sorted(set(data))).encode()
    def response(v):
        if isinstance(v,bool):return ('TRUE\n' if v else 'FALSE\n').encode()
        return ''.join('\t'.join(t)+'\n' for t in v).encode()
    metadata={'direction':'OS' if incoming else 'SO','nt_bytes':len(nt),'nt_sha256':sha(nt),
      'offered':len(data),'distinct':len(set(data)),'rdf_sha256':sha(oracle_rdf),
      'point_seed_count':len(pointseeds),'point_hits':len(knownhits),'known_id_misses':len(knownmisses),
      'classes':{k:{'query':q,'result_rows':1 if isinstance(v,bool) else len(v),
         'result_bytes':len(response(v)),'result_sha256':sha(response(v))}for k,(q,v) in classes.items()}}
    if materialize:return metadata,nt,oracle_rdf,{k:response(v) for k,(q,v) in classes.items()}
    return metadata
if __name__=='__main__':
    print(json.dumps([model(False),model(True)],sort_keys=True,indent=2))
