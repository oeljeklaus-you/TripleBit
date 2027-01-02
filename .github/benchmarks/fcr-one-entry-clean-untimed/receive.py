"""Lossless 22-case clean FCR untimed receiver; fixture-local IDs encode exact observed lexical values."""
import sys,re
def need(ok,msg):
    if not ok: raise ValueError(msg)
def iri(s): return "<urn:fcr:"+s+">"
def a(i): return iri("a:"+str(i))
def b(i): return iri("b:"+str(i))
def c(i): return iri("c:"+str(i))
def z(i,j): return iri("z:"+str(i)+":"+str(j))
def encode(edges, rows):
    terms={}
    for pred, pairs in zip(("p","q","r","l"),edges):
        for left,right in pairs:
            for term in (left,iri(pred),right):
                if term not in terms:terms[term]=len(terms)+1
    return [tuple(terms[k] for k in row) for row in rows]
def fixture(f,kind):
    edges=[[(a(1),b(1)),(a(2),b(2))],[(a(1),c(1)),(a(2),c(2))],[],[(a(i),z(i,j)) for i in (1,2) for j in range(f)]]
    edges[2]=[(b(1),c(2)),(b(2),c(1))]
    if kind=="positive":edges[2]=[(b(1),c(1)),(b(2),c(2))]
    if kind=="mixed":edges[2].append((b(2),c(2)))
    if kind=="inner":edges[2].append((b(1),c(1)))
    if kind=="alternating":
        edges[1]+=[(a(1),c(3)),(a(2),c(4))]
        edges[2]+=[(b(1),c(4)),(b(2),c(3))]
    for i in range(3):
        while len(edges[i])<2*f+2+i:
            n=len(edges[i]);edges[i].append((iri(f"decoy:s:{i}:{n}"),iri(f"decoy:o:{i}:{n}")))
    need(sum(map(len,edges))==8*f+9,"exact fixture")
    roots={"positive":(1,2),"mixed":(2,),"inner":(1,)}.get(kind,())
    return encode(edges,[(a(i),b(i),c(i),z(i,j)) for i in roots for j in range(f)])
def wrong_final():
    q=iri("z:s")
    edges=[[(a(1),b(2)),(a(1),b(3)),(a(2),b(2))],[(a(1),c(2)),(a(2),c(1)),(a(2),c(2)),(a(3),c(3))],[(b(1),c(2)),(b(1),c(3)),(b(2),c(1)),(b(2),c(3)),(b(3),c(2))],[(a(1),q),(a(2),q),(a(3),q)]]
    return encode(edges,[(a(1),b(3),c(2),q),(a(2),b(2),c(1),q)])
def expected(role):
    need(role in ("OFF","ON"),"exact role")
    records=[f"FCR_CLEAN_UNTIMED_V1 {role} 22"];case=0;counts=[]
    def rec(rows, phases=None, before=(), after=()):
        nonlocal case
        case+=1; records.append(f"CASE {case}");records.extend(before)
        for i,row in enumerate(rows):
            phase=phases[i] if phases else "main"
            records.append("ROW "+phase+" "+" ".join(map(str,row)))
        records.extend(after);records.append(f"END {case} {len(rows)}");counts.append(len(rows))
    for f in (16,64,256):
        for kind in ("missing","positive","alternating","mixed"):rec(fixture(f,kind))
    rec([]);rec([]);rec([])
    rec([],before=("SCRATCH_CHECK built","SCRATCH_CHECK analyzed","ANALYZED 137 4 4","SCRATCH_CHECK selected","SCRATCH_ABSENT 1"))
    rec([]);rec(fixture(16,"positive")[:1]);rec([])
    rec(wrong_final())
    row=fixture(1,"mixed")[0];rec([row,row],["throw","old"],after=("THROW_OLD_FRESH 1 1 0",))
    rec([row,fixture(1,"inner")[0]],["outer","inner"])
    need(len(counts)==22 and sum(counts[:14])==1008 and sum(counts)==1015,"roster sums")
    records.append("DONE 22 1008 1015")
    return ("\n".join(records)+"\n").encode("ascii")
def receive(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=65536,"bounded exact bytes")
    want=expected(role)
    scratch=[]
    clean=[]
    for line in raw.splitlines(keepends=True):
        if line.startswith(b"SCRATCH_CHECK "):
            m=re.fullmatch(rb"SCRATCH_CHECK (built|analyzed|selected) ([1-9][0-9]?) (0|[1-9][0-9]?) ([1-9][0-9]{0,4})\n",line)
            need(m is not None,"exact observed scratch receipt")
            f,d,n=map(int,m.groups()[1:]);need(f+d<=32 and n<=65536,"bounded snapshot scratch checkpoints")
            scratch.append([m[1].decode(),f,d,n])
            clean.append(b"SCRATCH_CHECK "+m[1]+b"\n")
        else:clean.append(line)
    need([s[0] for s in scratch]==["built","analyzed","selected"],"exact scratch checkpoint order")
    need(b"".join(clean)==want,"exact ordered lexical callbacks and public witnesses")
    return {"cases":22,"baseline_callbacks":1008,"total_callbacks":1015,"bytes":len(raw),"analyzed_public_witness":True,"scratch_absent":True,"scratch_checkpoints":scratch}
if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("role and exact raw path")
    with open(sys.argv[2],"rb") as f:raw=f.read(65537)
    print(receive(raw,sys.argv[1]))
