import hashlib, pathlib, sys
def read(path):
    b=pathlib.Path(path).read_bytes()
    lines=b.decode("ascii").splitlines()
    assert lines[-1]=="PASS range-offset-fixture",path
    values={}
    for line in lines[:-1]:
        marker,key,*nums=line.split()
        assert marker=="M" and len(nums)==6 and key not in values,line
        values[key]=tuple(map(int,nums))
        assert all(n>=0 for n in values[key]),line
    return values, hashlib.sha256(b).hexdigest()
a,ha=read(sys.argv[1]);b,hb=read(sys.argv[2])
assert a.keys()==b.keys()
counts={}
for key,x in a.items():
    y=b[key]
    assert x[:5]==y[:5],(key,x,y)
    assert y[5]<=x[5],(key,x,y)
    if "-cursor-broad-" in key: assert x==y,(key,x,y)
    parts=key.split("-")
    group="-".join(parts[:3]) if parts[1]=="cursor" else "-".join(parts[:2])
    c=counts.setdefault(group,[0,0,0,0])
    c[0]+=1;c[1]+=x[5];c[2]+=y[5];c[3]+=x[5]>y[5]
for direction in ("SO","OS"):
    for cat in ("one","point"):
        assert counts[direction+"-cursor-"+cat][3]>0,(direction,cat,counts)
for grp,c in sorted(counts.items()):print(grp,*c)
print("RAW_SHA256",ha,hb)
print("PASS same-source exact counters and strict cursor savings")
