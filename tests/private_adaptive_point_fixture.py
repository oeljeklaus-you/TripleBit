# Pure deterministic adaptive index workload model; no files/native execution.
import hashlib,json
N=2048
P={x:f"<urn:adaptive:p-{x}>" for x in "abc"}
SHIFT={"a":1,"b":17,"c":33}
def s(i):return f"<urn:adaptive:s:{i:04d}>"
def o(i):return f"<urn:adaptive:o:{i%N:04d}>"
def point(p,i,extra=0):return (s(i),o(i+SHIFT[p]+extra))
def seed(p,q,small=False):return f"<urn:adaptive:{'cold' if small else 'seed'}-{p}-{q:02d}>"
def hints(p,q,small=False):
    n=4 if small else 64
    ids=[(q*131+37*j)%N for j in range(n)]
    return sorted(set([point(p,i) for i in ids]+[point(p,i,3) for i in ids]))
def rows_model():
    rdf={(x,P[p],y) for p in P for i in range(N) for x,y in [point(p,i)]}
    for p in P:
        for small in (False,True):
            for q in range(16):
                rdf.update((x,seed(p,q,small),y) for x,y in hints(p,q,small))
    return rdf
def q(p,i,small=False):
    j=i%16
    return f"SELECT ?s ?o {{ ?s {seed(p,j,small)} ?o . ?s {P[p]} ?o }}"
def result(rdf,p,i,small=False):
    return sorted((a,b) for a,b in hints(p,i%16,small) if (a,P[p],b) in rdf)
def digest_rows(r):
    return hashlib.sha256("".join("\t".join(v)+"\n" for v in sorted(r)).encode()).hexdigest()
def schedule():
    for case in ("hot","cold","shift","write-heavy"):
        rdf=rows_model();frames=[];rev=0
        n=256 if case!="shift" else 512
        for j in range(n):
            p="a" if case in ("hot","write-heavy") else ("abc"[j%3] if case=="cold" else ("a" if j<256 else "b"))
            small=case=="cold"
            truth=result(rdf,p,j,small)
            frames.append(("R",rev,q(p,j,small),len(truth),digest_rows(truth)))
            if case=="write-heavy" and (j+1)%8==0:
                k=(j*13)%N
                old=(s(k),P["a"],o(k+1));new=(s(k),P["a"],o(k+4))
                assert old in rdf and new not in rdf
                rdf.remove(old);rdf.add(new);rev+=1
                request="DELETE DATA { "+" ".join(old)+" . }; INSERT DATA { "+" ".join(new)+" . }"
                frames.append(("W",rev,request,1,1))
        yield case,{"frames":len(frames),"reads":n,"writes":rev,
             "schedule_sha256":hashlib.sha256(json.dumps(frames,separators=(",",":")).encode()).hexdigest(),
             "final_rdf_sha256":digest_rows(rdf)}
if __name__=="__main__":
    r=rows_model()
    print(json.dumps({"initial_rows":len(r),"initial_rdf_sha256":digest_rows(r),"cases":dict(schedule())},sort_keys=True,indent=2))
