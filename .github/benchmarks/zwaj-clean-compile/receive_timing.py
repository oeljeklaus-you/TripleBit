"""Prospective ZWAJ clean timing binary receiver. Actual provider/guard binding
must occur before numeric qualification. No benchmark authority."""
import struct, math
SAMPLES=256
CLOCK_SAMPLES=1024
PACKET=53280
BODY_NS=175_000_000_000
FLOOR=100_000_000
ROSTER=[{"id":"singleton16","inner":128,"calls":32768,"callbacks":98304,"role":"target","graph":48,"perApi":3,"full":3},{"id":"singleton24","inner":128,"calls":32768,"callbacks":98304,"role":"target","graph":72,"perApi":3,"full":3},{"id":"singleton32_reversed","inner":128,"calls":32768,"callbacks":98304,"role":"target","graph":96,"perApi":3,"full":3},{"id":"stream16_prefix1","inner":16,"calls":4096,"callbacks":1060864,"role":"target","graph":4144,"perApi":259,"full":259},{"id":"stream16_prefix129","inner":16,"calls":4096,"callbacks":1585152,"role":"target","graph":6192,"perApi":387,"full":387},{"id":"stream24_prefix129_prospective","inner":16,"calls":4096,"callbacks":1232896,"role":"target","graph":7224,"perApi":301,"full":301},{"id":"stream32_prefix1","inner":16,"calls":4096,"callbacks":536576,"role":"target","graph":4192,"perApi":131,"full":131},{"id":"stream32_prefix129_duplicates","inner":16,"calls":4096,"callbacks":1060864,"role":"target","graph":8288,"perApi":259,"full":259},{"id":"complete_peer2_late","inner":128,"calls":32768,"callbacks":131072,"role":"control","graph":64,"perApi":4,"full":4},{"id":"stream_peer2_early","inner":16,"calls":4096,"callbacks":2113536,"role":"control","graph":4144,"perApi":516,"full":516},{"id":"stream_peer2_late","inner":16,"calls":4096,"callbacks":1064960,"role":"control","graph":4192,"perApi":260,"full":260},{"id":"two_stream_stale32","inner":1,"calls":256,"callbacks":4260608,"role":"control","graph":4192,"perApi":16643,"full":16643},{"id":"exact_buffer_cap32","inner":16,"calls":4096,"callbacks":532480,"role":"control","graph":4160,"perApi":130,"full":130},{"id":"short2","inner":1024,"calls":262144,"callbacks":786432,"role":"control","graph":6,"perApi":3,"full":3},{"id":"no_convergence16","inner":128,"calls":32768,"callbacks":0,"role":"control","graph":48,"perApi":0,"full":0},{"id":"short15","inner":128,"calls":32768,"callbacks":98304,"role":"control","graph":45,"perApi":3,"full":3},{"id":"long33","inner":128,"calls":32768,"callbacks":98304,"role":"control","graph":99,"perApi":3,"full":3},{"id":"worker2","inner":128,"calls":32768,"callbacks":98304,"role":"control","graph":48,"perApi":3,"full":3},{"id":"dataset_default","inner":128,"calls":32768,"callbacks":98304,"role":"control","graph":48,"perApi":3,"full":3},{"id":"distinct","inner":64,"calls":16384,"callbacks":49152,"role":"control","graph":4144,"perApi":3,"full":259},{"id":"offset","inner":16,"calls":4096,"callbacks":1052672,"role":"control","graph":4144,"perApi":257,"full":259}]
def need(ok,why):
    if not ok:raise ValueError(why)
def nearest(data,p):
    return sorted(data)[math.ceil(len(data)*p/100)-1]
def receive(raw,expected_role):
    need(type(raw) is bytes and len(raw)==PACKET,"exact packet length")
    need(raw[:8]==b"ZWAJTIM1","exact magic")
    role,n,total=struct.unpack_from("<3Q",raw,8)
    need(role==expected_role and role in (0,1) and n==21 and total==PACKET,"fixed role/count/length")
    offset=32
    clock=list(struct.unpack_from("<1024Q",raw,offset));offset+=8192
    clock_p50=nearest(clock,50);sample_floor=max(1000,20*clock_p50)
    elapsed_sum=sum(clock);seen=[];calls=rows=verified=0
    for i,c in enumerate(ROSTER):
        ix,inner,cnt,got,api,wall,graph,pre,post,setup_ns,pre_ns,post_ns=struct.unpack_from("<12Q",raw,offset);offset+=96
        points=list(struct.unpack_from("<256Q",raw,offset));offset+=2048
        need(ix==i and inner==c["inner"] and cnt==c["calls"] and got==c["callbacks"] and graph==c["graph"] and pre==post==c["perApi"],"exact class count/order")
        need(cnt==inner*SAMPLES and got==cnt*pre and sum(points)<=api<=wall,"actual timing/counter consistency")
        if inner==1:need(sum(points)==api,"all queries sampled for inner1")
        elapsed_sum+=setup_ns+pre_ns+post_ns+wall
        calls+=cnt;rows+=got;verified+=pre+post
        floor_ok=clock_p50>0 and api>=FLOOR and wall>=FLOOR and min(points)>=sample_floor
        seen.append({"id":c["id"],"class":c["role"],"calls":cnt,"callbacks":got,"api_ns":api,"wall_ns":wall,
                     "api_floor":api>=FLOOR,"wall_floor":wall>=FLOOR,"sample_floor_ns":sample_floor,
                     "sample_min_ns":min(points),"clock_valid":clock_p50>0,"floor_ok":floor_ok,
                     "p50":nearest(points,50),"p95":nearest(points,95),"p99":nearest(points,99),
                     "setup_ns":setup_ns,"pre_ns":pre_ns,"post_ns":post_ns})
    fc,fr,fv,ft=struct.unpack_from("<4Q",raw,offset);offset+=32
    need(offset==PACKET and ft==PACKET and fc==calls==610560 and fr==rows==16155392 and fv==verified==38348,"complete footer/totals")
    need(elapsed_sum<=BODY_NS,"sum nonoverlap measured regions within original body")
    return {"role":role,"clock_p50_ns":clock_p50,"sample_floor_ns":sample_floor,"classes":seen,"elapsed_nonoverlap_ns":elapsed_sum,"floor_all":all(x["floor_ok"] for x in seen)}
def compare_abba(packets):
    # This function only validates raw numerical matching, not physical host
    # or provider provenance. Caller must validate exact same-host ABBA,
    # per-process RSS/AS/FSIZE/time, cleanup, static and source custody before
    # making any actual claim. Any underfloor class/arm forbids its ratios.
    need(type(packets) in (tuple,list) and len(packets)==4,"exact four arms")
    arms=[receive(x,r) for x,r in zip(packets,(0,1,1,0))]
    classes=[]
    for i,c in enumerate(ROSTER):
        pairs=[]
        class_floor=all(a["classes"][i]["floor_ok"] for a in arms)
        for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
            a,b=off["classes"][i],on["classes"][i]
            if not class_floor:
                pairs.append({"state":"UNDERFLOOR","ratio":None});continue
            pairs.append({"state":"VALID_RAW_PAIR","api_qps_ratio":a["api_ns"]/b["api_ns"],
                          "wall_qps_ratio":a["wall_ns"]/b["wall_ns"],"p50_ratio":b["p50"]/a["p50"],
                          "p95_ratio":b["p95"]/a["p95"],"p99_ratio":b["p99"]/a["p99"]})
        classes.append({"id":c["id"],"kind":c["role"],"pairs":pairs})
    return {"state":"RAW_VALID_ONLY" if all(a["floor_all"] for a in arms) else "NUMERIC_HOLD_UNDERFLOOR",
            "class_denominator":21,"target_denominator":8,"control_denominator":13,"classes":classes,
            "native_or_provider_qualified":False}

# Untimed qualification: exact observed ordinal runs only after full lexical
# equality in the C++ independent Expected oracle. Original timing receiver above unchanged.
QUAL_SHAPES=[
 (16,[],[0,15,0]),(24,[],[0,23,0]),(32,[],[0,31,0]),
 (16,[(0,257)],[0,1,0]),(16,[(15,385)],[15,0,15]),
 (24,[(23,299)],[23,0,23]),(32,[(31,129)],[31,0,31]),
 (32,[(0,257)],[1,1]),(16,[(15,2)],[0,15,0]),
 (16,[(15,257),(0,2)],[15,0,15]),(32,[(0,129),(31,2)],[0,31,0]),
 (32,[(0,129),(1,129)],[]),(32,[(0,128)],[0,1,0]),
 (2,[],[]),(16,[],[]),(15,[],[0,14,0]),(33,[],[0,32,0]),
 (16,[],[0,15,0]),(16,[],[0,15,0]),(16,[(0,257)],[]),(16,[(0,257)],[])]
def qual_rows(i):
    c=ROSTER[i];k,hot,cols=QUAL_SHAPES[i]
    if c['id']=='no_convergence16':return []
    if c['id']=='distinct':return [(h,) for h in range(3)]
    out=[]
    for h in range(3):
        dims=[1]*k
        if h==1:
            for p,n in hot:dims[p]=n
        wide=[p for p,n in enumerate(dims) if n>4096//k]
        varying=[p for p,n in enumerate(dims) if n>1]
        # Dense two-stream control projects hub only; multiplicity is exact.
        if len(wide)>1:
            need(not cols,'two-wide fixture only hub projection')
            out.extend([(h,)]*math.prod(dims));continue
        order=sorted(varying,key=lambda p:(0 if p in wide else 1,dims[p],p))
        for local in range(math.prod(dims)):
            coord=[0]*k;x=local
            for p in reversed(order):coord[p]=x%dims[p];x//=dims[p]
            need(x==0,'independent full Cartesian ordinal')
            out.append((h,*(coord[p] for p in cols)))
    if c['id']=='offset':out=out[2:]
    need(len(out)==c['perApi'],'exact qualification row count')
    return out
def qual_runs(rows):
    out=[]
    for row in rows:
        if out:
            count,first,last,delta=out[-1]
            d=tuple(a-b for a,b in zip(row,last))
            if count==1 or delta==d:
                out[-1]=(count+1,first,row,d if count==1 else delta);continue
        out.append((1,row,row,(0,)*len(row)))
    return [(n,first,delta) for n,first,last,delta in out]
def qualify(raw,mode):
    import re
    need(type(mode) is int and mode in (0,1) and type(raw) is bytes and 0<len(raw)<=65536 and raw.endswith(b'\n') and b'\r' not in raw,'exact typed role bounded wire')
    lines=raw.decode('ascii','strict').split('\n');at=0
    def line():
        nonlocal at
        need(at<len(lines)-1,'complete qualification record')
        a=lines[at].split(' ');at+=1;need(all(a),'canonical separation');return a
    def num(s,limit,signed=False):
        pattern=r'0|-?[1-9][0-9]{0,5}' if signed else r'0|[1-9][0-9]{0,5}'
        need(re.fullmatch(pattern,s) is not None,'canonical bounded integer')
        v=int(s);need((-limit if signed else 0)<=v<=limit,'bounded integer');return v
    need(line()==['ZWAJ_QUALIFY_V1',str(mode),'21'],'exact qualification header')
    result=[];calls=full=0
    for i,c in enumerate(ROSTER):
        want=qual_rows(i);width=1+len(QUAL_SHAPES[i][2])
        need(line()==['CASE',str(i),c['id'],str(c['graph']),str(width),str(c['perApi']),str(c['full'])],'exact immutable case header')
        target=qual_runs(want);need(len(target)<=258,'bounded reference runs')
        phases=[]
        for phase in range(3):
            h=line();need(len(h)==4 and h[:3]==['PHASE',str(phase),str(c['perApi'])],'exact phase identity')
            count=num(h[3],258);need(count==len(target),'canonical exact run count')
            rows=[];observed=[]
            for _ in range(count):
                q=line();need(len(q)==3+2*width and q[0]=='RUN','exact run columns')
                n=num(q[1],16643);need(n>0 and num(q[2],4)==width and n<=len(want)-len(rows),'bounded run size')
                first=tuple(num(v,999) for v in q[3:3+width]);delta=tuple(num(v,999,True) for v in q[3+width:])
                observed.append((n,first,delta))
                for j in range(n):
                    row=tuple(a+j*b for a,b in zip(first,delta))
                    need(all(0<=v<=999 for v in row),'bounded actual ordinal')
                    rows.append(row)
            need(observed==target and rows==want,'exact all actual ordinal rows and canonical compression')
            phases.append(rows);calls+=len(rows);full+=c['full']
        result.append(phases)
    need(line()==['DONE','21','57522','58296'] and at==len(lines)-1 and lines[-1]=='' and calls==57522 and full==58296,'exact full qualification closure')
    return result
def compare_qual(off,on):
    a,b=qualify(off,0),qualify(on,1);need(a==b,'exact full pre/core/post actual ordinal pair')
    return {'cases':42,'public_calls':126,'callbacks':115044,'full_rows':116592,'performance_claim':False}
def synth_qual(mode):
    need(type(mode) is int and mode in (0,1),'exact role')
    lines=[f'ZWAJ_QUALIFY_V1 {mode} 21']
    for i,c in enumerate(ROSTER):
        want=qual_rows(i);width=1+len(QUAL_SHAPES[i][2]);runs=qual_runs(want)
        lines.append(f"CASE {i} {c['id']} {c['graph']} {width} {c['perApi']} {c['full']}")
        for phase in range(3):
            lines.append(f"PHASE {phase} {c['perApi']} {len(runs)}")
            for n,first,delta in runs:lines.append('RUN '+' '.join(map(str,[n,width,*first,*delta])))
    return ('\n'.join(lines+['DONE 21 57522 58296'])+'\n').encode('ascii')
