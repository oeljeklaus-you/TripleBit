"""Offline exact framing for diagnostic-only stdout. No native invocation."""
from pathlib import Path
import sys
STAGES=("Other","Planning","ConstantLookup","PairCost","Estimate","StatsLookup","Replan","CursorScan","Join","Reduction","Materialize","Algebra","DistinctSort","Project","Callback")
CASES={shape:[("chain16",1,64),("star16",1,64),("chain32",1,64),("star32",1,64)] for shape in (0,1)}
def require(x):
    if not x: raise ValueError("diagnostic receipt mismatch")
def uint(x):
    require(x.isascii() and x.isdecimal() and (x=="0" or not x.startswith("0")))
    v=int(x);require(v<2**64);return v
def verify(raw,shape,diag):
    require(len(raw)<=1048576 and raw.endswith(b"\n"))
    marker=b"B1_WORKLOAD_READY_V1\n"
    require(raw.startswith(marker))
    lines=iter(raw[len(marker):].decode("ascii").splitlines())
    def line(prefix):
        fields=next(lines).split(" ")
        require(fields[0]==prefix and all(fields))
        return fields[1:]
    require(shape in CASES and line("SHAPE")==[str(shape),"64"])
    result={}
    for label,rows,samples in CASES[shape]:
        f=line("CASE");require(len(f)==7 and f[:3]==[label,str(rows),str(samples)])
        init_parse=[uint(x) for x in f[3:5]]
        strategy,actual=map(uint,f[5:]);require(strategy==actual and strategy<=8)
        star=label.startswith("star")
        count=int(label[-2:])
        require(strategy==(6 if star else 5))
        plan=line("PLAN")
        require(plan==["1","-" if star else "0"]+(["0","1","1"] if shape==1 else ["-","-","-"]))
        stats=[]
        for i in range(count):
            f=line("STATS")
            require(f==[str(i),"1","1","0"]+(["1","1","1","1"] if shape==1 else ["-","-","-","-"]))
            stats.append(f[1:])
        physical=[]
        expected_patterns=count
        for i in range(expected_patterns):
            f=line("PHYSICAL");require(len(f)==20 and uint(f[0])==i)
            physical.append([uint(x) for x in f[1:]])
        if star:
            require(all(not any(p[:4]+p[8:16]) and p[4]>0 and p[5]>0 for p in physical))
        else:
            require(all(not any(p[4:8]+p[12:16]) for p in physical))
            require(sum(p[0] for p in physical)>0 and sum(p[8] for p in physical)>0)
            require(sum(p[1] for p in physical)>0 and sum(p[9] for p in physical)>0)
        parse=[]
        for i in range(samples):
            f=line("PARSE");require(len(f)==5 and uint(f[0])==i)
            n=[uint(x) for x in f[1:]]
            require(sum(n[:3])==n[3]);parse.append(n)
        call=[[] for _ in range(4)]
        traces=[[] for _ in range(4)]
        for i in range(samples):
            for arm in range(4):
                f=line("CALL");traced=diag and arm in (1,2)
                require(len(f)==(6+2*len(STAGES) if traced else 3))
                require([uint(x) for x in f[:2]]==[i,arm])
                wall=uint(f[2]);require(wall>0);call[arm].append(wall)
                if traced:
                    elapsed,switches,callbacks=map(uint,f[3:6])
                    stage=[uint(x) for x in f[6:6+len(STAGES)]]
                    entries=[uint(x) for x in f[6+len(STAGES):]]
                    require(0<elapsed<=wall and sum(stage)==elapsed and switches>0)
                    require(callbacks==rows==entries[STAGES.index("Callback")])
                    ep=dict(zip(STAGES,entries))
                    require(ep["Planning"]==1 and ep["PairCost"]==1 and ep["ConstantLookup"]==count)
                    require(ep["StatsLookup"]==(0 if shape==0 else count+2*((count*(count-1)//2) if star else count-1)))
                    require(ep["Project"]==ep["Callback"]==1 and not ep["Algebra"] and not ep["DistinctSort"])
                    require(stage[STAGES.index("Algebra")]==stage[STAGES.index("DistinctSort")]==0)
                    require(all(not n or e for n,e in zip(stage[1:],entries[1:])))
                    require(sum(e>0 for e in entries[1:])+1<=switches<=2*sum(entries)+1)
                    traces[arm].append(dict(elapsed=elapsed,switches=switches,stage=stage,entries=entries))
        require(line("END")==[label])
        sums=[sum(x) for x in call]
        # Only original fixed duration adequacy can support descriptive perturbation ratio.
        adequate=min(sums)>=100000000
        result[label]=dict(rows=rows,strategy=strategy,actual=actual,plan=plan,stats=stats,physical=physical,init_parse=init_parse,parse=parse,call=call,traces=traces,wall_sum=sums,adequate=adequate)
    require(line("DONE")==[] and next(lines,None) is None)
    return result
def compare(off_raw,diag_raw,shape):
    off=verify(off_raw,shape,False);diag=verify(diag_raw,shape,True)
    require(off.keys()==diag.keys())
    for label in off:
        a,b=off[label],diag[label]
        require(all(a[k]==b[k] for k in ("rows","strategy","actual","plan","stats","physical")))
    return dict(off=off,diag=diag)
if __name__=="__main__":
    import json
    # local/offline receipt parser; must not emit raw corpus or execute helper.
    if len(sys.argv)==4 and sys.argv[3] in ("off","diag"):
        result=verify(Path(sys.argv[1]).read_bytes(),int(sys.argv[2]),sys.argv[3]=="diag")
    elif len(sys.argv)==5 and sys.argv[4]=="pair":
        result=compare(Path(sys.argv[1]).read_bytes(),Path(sys.argv[2]).read_bytes(),int(sys.argv[3]))
    else:raise ValueError("exact receipt arguments required")
    print(json.dumps(result,sort_keys=True))
