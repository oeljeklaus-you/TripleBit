"""DSDM frozen synthetic fixture oracle. Pure Python, no native, files, timing or ref."""
import hashlib, json, math
GROUPS=(
("G1_mid_targets",(("T01_sparse_permuted_4096_k1","sparse",4096,1,2048,True),("T02_sparse_permuted_8192_k2","sparse",8192,2,2048,True),("T03_dense_8192_k4","densehole",8192,4,2048,True),("T04_skew_16384_k2","skew",16384,2,1536,False),("T05_block_cross_16384_k4","block",16384,4,1536,False))),
("G2_upper_targets",(("T06_sparse_32768_k4","sparse",32768,4,1024,False),("T07_dense_65536_k1","dense",65536,1,1024,False),("T08_skew_65536_k4","skew",65536,4,1024,False))),
("G3_upper_controls",(("C01_above_upper_65538_k1","sparse",65538,1,1024,False),("C02_sorted_32768_k1","sorted",32768,1,1024,False),("C03_reverse_32768_k1","reverse",32768,1,1024,False))),
("G4_short_controls",(("C04_tiny_changed_n2","tiny",2,1,65536,False),("C05_below_lower_4095_k1","sparse",4095,1,4096,False),("C06_known_noop_8192","noop",8192,0,8192,False),("C07_novel_8192","novel",8192,1,2048,True),("C08_multipred_8192_k2","multi",8192,2,2048,False),("C09_effective_over4_8192","wide",8192,5,2048,False),("C10_tiny_noop_n2","tiny_noop",2,0,262144,False))))
def need(v,m):
    if not v: raise ValueError(m)
def term(n):return f"<urn:dsdm:v{n:08d}>"
def pred(p):return f"<urn:dsdm:p{p}>"
def row(t):return f"{term(t[0])} {pred(t[1])} {term(t[2])} ."
def bag(rows):return "".join(row(t)+"\n" for t in sorted(rows)).encode("ascii")
def req(insertion,rows):return ("INSERT DATA { " if insertion else "DELETE DATA { ")+"".join(row(t)+" " for t in sorted(rows))+"}"
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(b):return {"bytes":len(b),"sha256":sha(b)}
def permutation(n):
    a=next(a for a in range(5,n+7,2) if math.gcd(a,n)==1)
    return [(a*i+17)%n for i in range(n)]
def fixture(spec):
    label,kind,n,k,N,insert_first=spec
    if kind in ("tiny","tiny_noop"): seed={(0,0,0),(1,0,1)}
    elif kind=="dense":seed={(s,0,o) for s in range(256) for o in range(256)}
    elif kind=="densehole":
        holes={(1+o%127,0,o) for o in range(64)}
        seed={(s,0,o) for s in range(129) for o in range(64)}-holes
    elif kind=="skew":
        q=n//4
        seed={(0,0,2+i) for i in range(2*q)}
        seed|={(2+2*q+i,0,1) for i in range(q)}
        seed|={(2+3*q+2*i,0,3+3*q+2*i) for i in range(q)}
    else:
        perm=list(range(n)) if kind=="sorted" else list(reversed(range(n))) if kind=="reverse" else permutation(n)
        seed={(i,0,o) for i,o in enumerate(perm)}
        if kind=="multi":seed|={(i,1,o) for i,o in enumerate(perm)}
    so=sorted(t for t in seed if t[1]==0);os=sorted(so,key=lambda t:(t[2],t[0]))
    need(len(so)==n,"affected bucket cardinality")
    if kind=="block":
        edits={so[1023],so[1024],os[2047],os[2048]}
        need(len(edits)==4,"distinct cross-direction rank boundaries")
    elif kind=="densehole":edits={t for t in sorted(holes)[:4]}
    elif kind=="dense":edits={(128,0,128)}
    elif kind=="skew":
        q=n//4
        edits={(0,0,2),(2+2*q,0,1)} if k==2 else {(0,0,2),(0,0,2+2*q-1),(2+2*q,0,1),(2+3*q,0,3+3*q)}
    elif kind=="multi":edits={so[0],(so[0][0],1,so[0][2])}
    elif kind=="wide":edits=set(so[:5])
    elif kind in ("noop","tiny_noop","novel"):edits=set()
    elif insert_first:edits={(i,0,permutation(n)[(i+1)%n]) for i in [j*n//k for j in range(k)]}
    else:edits={so[j*n//k] for j in range(k)}
    nodes=sorted({v for s,p,o in seed for v in (s,o)})
    ids={v:i+1+(i>0) for i,v in enumerate(nodes)} # anchor predicate p9 interning immediately after first node
    anchors={(v,9,v) for v in nodes}
    anchor_rows=bag(anchors)
    # Seed input must be anchors in numeric order followed by sorted target triples.
    input_bytes=anchor_rows+bag(seed)
    need(kind in ("novel","noop","tiny_noop") or len(edits)==k,"fixed effective batch")
    if kind not in ("novel","noop","tiny_noop"):
        need((not edits&seed) if insert_first else edits<=seed,"initial edit membership")
        need(all(x in ids for s,p,o in edits for x in (s,o)),"known terms")
    if kind=="tiny_noop":absent=(0,0,1)
    elif kind=="noop":absent=(so[0][0],0,so[1][2])
    else:absent=None
    if absent is not None:need(absent not in seed and absent[0] in ids and absent[2] in ids,"known missing pair")
    osrank={t:i for i,t in enumerate(os)};sorank={t:i for i,t in enumerate(so)}
    rank=[{"triple":t,"subject_id":ids[t[0]],"object_id":ids[t[2]],"so_rank":sorank.get(t),"os_rank":osrank.get(t)} for t in sorted(edits) if t[1]==0]
    disorder=sum(sorank[t]!=osrank[t] for t in so)
    if kind=="sorted":need(disorder==0,"actual OS aligned")
    if kind=="reverse":need(all(sorank[t]+osrank[t]==n-1 for t in so),"actual OS reversed")
    if kind=="block":need({1023,1024}<={r["so_rank"] for r in rank} and {2047,2048}<={r["os_rank"] for r in rank},"actual block boundaries")
    return seed,edits,nodes,anchors,input_bytes,rank,disorder,absent
def request_for(spec,seed,edits,absent,i):
    label,kind,n,k,N,insert_first=spec
    if kind=="novel":return True,{(0,0,n+i)}
    if kind in ("noop","tiny_noop"):return (True,{min(seed)}) if i%2==0 else (False,{absent})
    return (i%2==0)==insert_first,edits
def samples(N):
    out=sorted(2*((2*j+1)*(N//2)//1024)+p for p in (0,1) for j in range(512))
    need(len(out)==len(set(out))==1024 and out[-1]<N,"exact unique stratified sample ordinals")
    return out
def certificate(spec):
    label,kind,n,k,N,first=spec
    seed,edits,nodes,anchors,input_bytes,rank,disorder,absent=fixture(spec)
    # Setup-only anchor deletion chunk limit128; exact parser workspace upper bound.
    # Timed workload, graph and sample counts are unchanged.
    ordered_anchors=sorted(anchors)
    anchor_sequence=[ordered_anchors[i:i+128] for i in range(0,len(ordered_anchors),128)]
    anchor_parser=[]
    for chunk in anchor_sequence:
        b=len(req(False,set(chunk)).encode('ascii'));rows=len(chunk)
        upper=64*b+rows*(4*512+8*(20+13))+4*(1024+128+512)+2*128
        logical=rows*58
        need(1<=rows<=128 and b==15+58*rows and upper<=778944<4*1024*1024 and logical<=4*1024*1024,'bounded exact anchor parser and memory-stage charge')
        anchor_parser.append((b,upper,logical))
    seed_hash=pin(bag(seed));current=set(seed);dig=hashlib.sha256();d_all=i_all=0
    trace=[]
    for i in range(N):
        ins,rows=request_for(spec,seed,edits,absent,i)
        before=len(current)
        if ins:
            d=0;added=rows-current;i_count=len(added);current.update(added)
        else:
            i_count=0;deleted=rows&current;d=len(deleted);current.difference_update(deleted)
        need((d+i_count)==k,"fixed per-op effective count")
        if label.startswith("T"):
            need(4096<=before<=65536 and 1<=d+i_count<=4 and len({p for s,p,o in rows})==1,"pure target structural eligibility")
        # Stable ASCII request/receipt transcript, exact ordinal and no ambiguity.
        text=req(ins,rows)
        dig.update(f"{i}|{d}|{i_count}|{len(text)}|".encode("ascii"));dig.update(text.encode("ascii"));dig.update(b"\n")
        d_all+=d;i_all+=i_count
        if i in (0,1,N-2,N-1):trace.append([i,d,i_count,before,len(current),sha(text.encode("ascii"))])
    sample_ord=samples(N)
    return {"label":label,"kind":kind,"n":n,"k":k,"attempts":N,"seed":seed_hash,"initial_count":len(seed),"final":pin(bag(current)),"final_count":len(current),"anchor_input":pin(input_bytes),"anchor_count":len(anchors),"anchor_chunks":[len(x) for x in anchor_sequence],"anchor_receipt_deleted":len(anchors),"anchor_parser":{"chunk_limit":128,"max_request_bytes":max(x[0] for x in anchor_parser),"max_parser_upper_charge":max(x[1] for x in anchor_parser),"max_staged_bytes":max(x[2] for x in anchor_parser)},"anchor_requests_sha256":sha("".join(req(False,set(x))+"\n" for x in anchor_sequence).encode("ascii")),"encoded_rank_disorder":disorder,"mutation_rank_rows":rank,"edits":[list(t) for t in sorted(edits)],"known_absent":absent,"seed_old_pin":seed_hash,"accepted":N,"deleted":d_all,"inserted":i_all,"ordered_request_receipt_sha256":dig.hexdigest(),"sample_ordinals_sha256":sha((" ".join(map(str,sample_ord))+"\n").encode("ascii")),"sample_count":1024,"trace_edges":trace}
def main():
    need(__debug__,"optimized Python forbidden")
    return {"kind":"DSDM clean pure deterministic fixture certificate","groups":[{"name":g,"classes":[certificate(s) for s in specs]} for g,specs in GROUPS],"native":False,"timing":False,"data":False,"ref":False}
if __name__=="__main__":print(json.dumps(main(),sort_keys=True,separators=(",",":")))
