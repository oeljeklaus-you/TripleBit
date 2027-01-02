"""Fixed exact PBOR native witness decoder; synthetic selftest is never performance."""
import collections, itertools, math, re
ROSTER=[{"id":"late32","k":32,"kind":"late","mode":"select","hubs":3,"full":16643,"callbacks":16643,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"mixed_rank32","k":32,"kind":"mixed","mode":"natural","hubs":3,"full":33284,"callbacks":33284,"term":"normal","stop":0,"target":True,"orientation":"REVERSE_ALTERNATE","projection":"FULL","root":3,"peer":29,"extra":4,"hot":[[1,3,129],[1,29,129],[1,4,2]]},{"id":"early32","k":32,"kind":"early","mode":"natural","hubs":3,"full":16643,"callbacks":16643,"term":"normal","stop":0,"target":True,"orientation":"REVERSE_ALL","projection":"FULL","root":0,"peer":1,"extra":2,"hot":[[1,0,129],[1,1,129]]},{"id":"one_complete32","k":32,"kind":"one","mode":"natural","hubs":3,"full":16643,"callbacks":4,"term":"cancel","stop":4,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":2,"extra":1,"hot":[[1,0,129],[1,2,129]]},{"id":"two_hot_stale32","k":32,"kind":"twoHot","mode":"natural","hubs":4,"full":33284,"callbacks":16645,"term":"cancel","stop":16645,"target":True,"orientation":"REVERSE_ALTERNATE","projection":"HOT4","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129],[2,1,129],[2,30,129]]},{"id":"late16_prefix","k":16,"kind":"late","mode":"natural","hubs":3,"full":66051,"callbacks":3,"term":"cancel","stop":3,"target":True,"orientation":"REVERSE_ALL","projection":"FULL","root":0,"peer":15,"extra":1,"hot":[[1,0,257],[1,15,257]]},{"id":"singleton16","k":16,"kind":"singleton","mode":"select","hubs":3,"full":3,"callbacks":3,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":15,"extra":1,"hot":[]},{"id":"single_stream32","k":32,"kind":"stream","mode":"natural","hubs":3,"full":131,"callbacks":131,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129]]},{"id":"exact_cap32","k":32,"kind":"cap","mode":"natural","hubs":3,"full":130,"callbacks":130,"term":"normal","stop":0,"target":True,"orientation":"REVERSE_ALL","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,128]]},{"id":"no_convergence16","k":16,"kind":"noConvergence","mode":"natural","hubs":3,"full":0,"callbacks":0,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"short15","k":15,"kind":"singleton","mode":"natural","hubs":3,"full":3,"callbacks":3,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":14,"extra":1,"hot":[]},{"id":"long33","k":33,"kind":"singleton","mode":"natural","hubs":3,"full":3,"callbacks":3,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":32,"extra":1,"hot":[]},{"id":"worker2_late","k":32,"kind":"late","mode":"worker2","hubs":3,"full":16643,"callbacks":4,"term":"cancel","stop":4,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"profile_late","k":32,"kind":"late","mode":"profile","hubs":3,"full":16643,"callbacks":4,"term":"cancel","stop":4,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"forced_late","k":32,"kind":"late","mode":"forced","hubs":3,"full":16643,"callbacks":4,"term":"cancel","stop":4,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"ask","k":16,"kind":"singleton","mode":"ask","hubs":3,"full":0,"callbacks":0,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"distinct_late","k":32,"kind":"late","mode":"distinct","hubs":3,"full":16643,"callbacks":3,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"limit_late","k":32,"kind":"late","mode":"limit","hubs":3,"full":16643,"callbacks":2,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"offset_single","k":16,"kind":"singleton","mode":"offset","hubs":3,"full":3,"callbacks":1,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":15,"extra":1,"hot":[]},{"id":"repeated_leaf","k":16,"kind":"singleton","mode":"repeated","hubs":3,"full":0,"callbacks":0,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"bound_endpoint","k":16,"kind":"singleton","mode":"bound","hubs":3,"full":1,"callbacks":1,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"variable_predicate","k":16,"kind":"singleton","mode":"variablePredicate","hubs":3,"full":48,"callbacks":48,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"missing_predicate","k":16,"kind":"singleton","mode":"missing","hubs":3,"full":0,"callbacks":0,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"pre_stop32","k":32,"kind":"late","mode":"preStop","hubs":3,"full":16643,"callbacks":0,"term":"cancel","stop":0,"target":False,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"cancel_root_boundary","k":32,"kind":"late","mode":"natural","hubs":3,"full":16643,"callbacks":130,"term":"cancel","stop":130,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"cancel_tail_seed","k":32,"kind":"late","mode":"natural","hubs":3,"full":16643,"callbacks":16514,"term":"cancel","stop":16514,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"throw_hot_first","k":32,"kind":"late","mode":"natural","hubs":3,"full":16643,"callbacks":2,"term":"throw","stop":2,"target":True,"orientation":"REVERSE_ALL","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"throw_root_boundary","k":32,"kind":"late","mode":"natural","hubs":3,"full":16643,"callbacks":130,"term":"throw","stop":130,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"throw_hot_last","k":32,"kind":"late","mode":"natural","hubs":3,"full":16643,"callbacks":16642,"term":"throw","stop":16642,"target":True,"orientation":"REVERSE_ALTERNATE","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"snapshot_after","k":32,"kind":"snapshotAfter","mode":"natural","hubs":3,"full":16514,"callbacks":16514,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,128]]},{"id":"snapshot_old","k":32,"kind":"snapshotOld","mode":"natural","hubs":3,"full":16643,"callbacks":16643,"term":"normal","stop":0,"target":True,"orientation":"SO","projection":"FULL","root":0,"peer":31,"extra":1,"hot":[[1,0,129],[1,31,129]]},{"id":"nested","k":16,"kind":"singleton","mode":"nested","hubs":3,"full":3,"callbacks":3,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]},{"id":"order","k":16,"kind":"singleton","mode":"order","hubs":3,"full":3,"callbacks":3,"term":"normal","stop":0,"target":False,"orientation":"SO","projection":"H_ONLY","root":0,"peer":15,"extra":1,"hot":[]}]
CAP=65536
N=33
CALLS=150140
FULL=399106
def need(ok,msg):
    if not ok:raise ValueError(msg)
def integer(t,signed=False):
    need(re.fullmatch(r'(?:0|[1-9][0-9]*'+(r'|-[1-9][0-9]*' if signed else '')+')',t) is not None,'canonical integer')
    v=int(t);need(-999<=v<=2**64-1,'bounded integer');return v
def counts(c):
    g=[[1]*c['k'] for _ in range(c['hubs'])]
    for h,p,n in c['hot']:g[h][p]=n
    return g
def cols(c):
    if c['projection']=='H_ONLY':return [-1]
    if c['projection']=='HOT4':return [-1,0,31,1,30,0]
    return [-1,c['root'],c['extra'],c['peer'],c['root']]
def graph_size(c,g):
    if c['kind']=='noConvergence':return c['k']*c['hubs']
    return c['k']*max(map(sum,zip(*g)))-int(c['kind']=='snapshotAfter')
def order(g,k):
    cap=4096//k
    overflow=[i for i,n in enumerate(g) if n>cap]
    first=overflow[0] if overflow else 64
    second=overflow[1] if len(overflow)>1 else 64
    peer=sorted((i for i in range(k) if i!=first),key=lambda i:(g[i],i))
    mask=sum(1<<i for i in range(k) if i<second and i!=first and g[i]<=cap)
    return first, second, peer, mask
def expected_rows(c,g):
    mode=c['mode'];columns=cols(c)
    if mode in ('variablePredicate','distinct','bound'):
        if mode=='variablePredicate':return [(h,) for h in range(c['hubs']) for _ in range(c['k'])]
        if mode=='distinct':return [(h,) for h in range(c['hubs'])]
        return [(1,)]
    remaining=c['callbacks'];out=[]
    if remaining==0:return out
    skip=2 if mode=='offset' else 0
    for h,group in enumerate(g):
        first,second,peer,mask=order(group,c['k'])
        dims=([first] if first!=64 else [])+peer
        for coords in itertools.product(*(range(group[p]) for p in dims)):
            if skip:skip-=1;continue
            bound=dict(zip(dims,coords))
            out.append(tuple(h if p==-1 else bound[p] for p in columns))
            remaining-=1
            if not remaining:return out
    need(remaining==0,'complete expected rows')
    return out
def compact(rows):
    out=[]
    for row in rows:
        if out:
            r=out[-1];delta=tuple(a-b for a,b in zip(row,r[3]))
            if r[0]==1 or delta==r[2]:
                if r[0]==1:r[2]=delta
                r[0]+=1;r[3]=row;continue
        out.append([1,row,(0,)*len(row),row])
    return [tuple([n,len(a),*a,*d]) for n,a,d,_ in out]

# Prospective first clean timing roster, predeclared from original focused cases.
TIMING=[(a,b,c) for a,b,c in [[0,4,True],[1,2,True],[4,4,True],[24,64,True],[25,4,True],[2,4,False],[3,64,False],[5,64,False],[6,256,False],[7,32,False],[8,32,False],[9,256,False],[10,256,False],[11,256,False],[12,64,False],[13,64,False],[14,64,False],[16,4,False],[31,128,False],[32,128,False]]]
SAMPLES=32
TICKS=64
def row_lines(c):
    g=counts(c);rows=expected_rows(c,g);runs=compact(rows);by=collections.Counter(row[0] for row in rows)
    return ['CASE '+' '.join(map(str,[c['id'],c['callbacks'],c['term'],graph_size(c,g),len(runs),*[by[h] for h in range(4)]]))]+['RUN '+' '.join(map(str,r)) for r in runs]
def parser(raw,role,kind):
    need(type(raw) is bytes and 0<len(raw)<=CAP and role in ('OFF','ON') and kind in ('QUALIFY','TIMING'),'bounded wire')
    need(raw.endswith(b'\n') and b'\r' not in raw and all(x==10 or 32<=x<=126 for x in raw),'strict ASCII line wire')
    it=iter(raw.decode('ascii').split('\n')[:-1])
    def line():
        try:t=next(it).split(' ')
        except StopIteration as e:raise ValueError('truncated wire') from e
        need(all(t),'nonempty fields');return t
    def rows(c):
        g=counts(c);want=expected_rows(c,g);t=line()
        need(len(t)==10 and t[:2]==['CASE',c['id']] and t[3]==c['term'],'exact case identity/termination')
        callbacks,size,nrun,*by=[integer(x) for x in t[2:3]+t[4:]]
        need([callbacks,size]==[c['callbacks'],graph_size(c,g)] and nrun<=1024 and len(by)==4,'exact count and graph')
        observed=[];seen=[];width=len(cols(c))
        for _ in range(nrun):
            t=line();need(len(t)==3+2*width and t[0]=='RUN','exact run width')
            n,w=map(integer,t[1:3]);need(w==width and 1<=n<=callbacks-len(observed),'bounded observed run')
            a=tuple(map(integer,t[3:3+w]));d=tuple(integer(x,True) for x in t[3+w:])
            need(n!=1 or all(x==0 for x in d),'canonical singleton')
            for i in range(n):
                row=tuple(a[j]+i*d[j] for j in range(w))
                need(all(0<=x<1000 for x in row),'bounded observed lexical ordinal')
                observed.append(row)
            seen.append((n,w,*a,*d))
        need(compact(observed)==seen and len(observed)==callbacks,'canonical lossless observed rows')
        actual_by=collections.Counter(x[0] for x in observed)
        need(by==[actual_by[h] for h in range(4)],'actual hub totals')
        if c['mode']=='variablePredicate':
            need(collections.Counter(observed)==collections.Counter(want),'exact variable-predicate bag')
        else:need(observed==want,'exact independent ordered lexical sequence')
        return observed
    n=N if kind=='QUALIFY' else len(TIMING)
    need(line()==['PBOR_CLEAN_'+kind+'_V1',role,str(n)],'exact role header')
    records=[];clock=[]
    if kind=='TIMING':
        t=line();need(len(t)==TICKS+2 and t[:2]==['CLOCK',str(TICKS)],'exact clock ticks')
        clock=[integer(x) for x in t[2:]]
        need(all(x<=1_000_000_000 for x in clock),'bounded clock sample')
        for ordinal,inner,target in TIMING:
            c=ROSTER[ordinal];pre=rows(c);t=line()
            need(len(t)==SAMPLES+7 and t[:2]==['TIMING',c['id']],'exact timing record identity')
            calls,observed,api,wall,samples,*ns=map(integer,t[2:])
            need(calls==SAMPLES*inner and observed==calls*c['callbacks'] and samples==SAMPLES and len(ns)==SAMPLES and all(x>0 for x in ns) and sum(ns)<=api and 0<api<=wall<=175_000_000_000,'exact denominators/time partition')
            post=rows(c);need(pre==post,'exact lexical pre/post')
            records.append({'id':c['id'],'target':target,'inner':inner,'calls':calls,'callbacks':observed,'api_ns':api,'wall_ns':wall,'samples_ns':ns,'sequence':pre})
        need(line()==['DONE',str(n)] and next(it,None) is None,'exact timing EOF')
    else:
        for c in ROSTER:records.append({'id':c['id'],'sequence':rows(c)})
        need(line()==['DONE',str(N),str(CALLS),str(FULL)] and next(it,None) is None,'exact qualification denominator/EOF')
    return {'clock':clock,'records':records}
def qualify(raw,mode):
    need(type(mode) is int and mode in (0,1),'typed mode');return parser(raw,('OFF','ON')[mode],'QUALIFY')
def compare_qual(off,on):
    a,b=qualify(off,0),qualify(on,1)
    need(a==b,'exact paired ordered lexical qualification incl variable-predicate order')
    return {'cases':66,'callbacks':2*CALLS,'full_rows':2*FULL,'performance_claim':False}
def timing(raw,mode):
    need(type(mode) is int and mode in (0,1),'typed mode');return parser(raw,('OFF','ON')[mode],'TIMING')
def synth(role,kind,maxdigits=False):
    n=N if kind=='QUALIFY' else len(TIMING);lines=[f'PBOR_CLEAN_{kind}_V1 {role} {n}']
    if kind=='QUALIFY':
        for c in ROSTER:lines+=row_lines(c)
        lines.append(f'DONE {N} {CALLS} {FULL}')
    else:
        lines+=['CLOCK '+str(TICKS)+' '+' '.join(['1000000000' if maxdigits else '25']*TICKS)]
        for ordinal,inner,target in TIMING:
            c=ROSTER[ordinal];lines+=row_lines(c)
            sample=5_000_000_000 if maxdigits else 4_000_000
            calls=inner*SAMPLES;api=sample*SAMPLES
            lines.append('TIMING '+' '.join(map(str,[c['id'],calls,calls*c['callbacks'],api,api+1,SAMPLES,*([sample]*SAMPLES)])))
            lines+=row_lines(c)
        lines.append(f'DONE {n}')
    return ('\n'.join(lines)+'\n').encode()
