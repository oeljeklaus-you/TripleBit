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
def route_expect(c):
    mode=c['mode'];merge=mode not in ('variablePredicate','missing','preStop')
    if mode=='preStop':return None
    profile=int(mode in ('profile','forced'))
    return [0,6 if merge else 5 if mode=='variablePredicate' else 0,2 if mode=='worker2' else 1,0,profile,profile,int(mode=='forced')]
def groups_expect(c,g,on):
    mode=c['mode'];merge=mode not in ('variablePredicate','missing','preStop')
    if not merge or c['kind']=='noConvergence':return []
    if mode in ('bound','ask'):hs=[1 if mode=='bound' else 0]
    elif mode=='limit':hs=[0,1]
    elif c['stop']:
        hs=[];prior=0
        for h,group in enumerate(g):
            if prior>=c['stop']:break
            hs.append(h);prior+=math.prod(group)
    else:hs=range(c['hubs'])
    out=[];before=0
    for i,h in enumerate(hs):
        group=g[h];k=c['k'];cap=4096//k
        first,second,peer,mask=order(group,k)
        chosen=int(on and c['target'] and second!=64 and mask.bit_count()>=2)
        full=math.prod(group);emitted=full
        if c['stop']:emitted=min(full,c['stop']-before)
        elif mode=='limit':emitted=min(full,2-before)
        rootrows=0 if first==64 else group[first]
        perseed=full//rootrows if rootrows else 1
        seeds=(emitted+perseed-1)//perseed if rootrows else 0
        pe=ge=po=go=0
        if second!=64:
            branches=perseed
            for pos,p in enumerate(peer):
                opens=(emitted+branches-1)//branches
                if chosen:
                    if not mask&(1<<p):po+=opens
                else:ge+=opens*(len(peer)-pos);go+=opens
                branches//=group[p]
            if chosen:pe=len(peer)-mask.bit_count()
        sizes=[0 if p>second else min(n,cap) for p,n in enumerate(group)]
        rank=peer if chosen else []
        vals=[k,cap,first,second,mask,mask if chosen else 0,chosen,len(rank),seeds if chosen else 0,0 if chosen else seeds,pe,ge,po,go,*sizes,*rank]
        out.append((i,f'<urn:pbor:h:{h:03d}>',vals));before+=emitted
    return out
def synth(role):
    lines=[f'PBOR_FOCUSED_V1 {role} {N}']
    on=role=='ON'
    for c in ROSTER:
        g=counts(c);rows=expected_rows(c,g);runs=compact(rows);by=collections.Counter(row[0] for row in rows)
        route=route_expect(c);groups=groups_expect(c,g,on)
        pub=int(c['mode'] not in ('profile','forced','ask'))
        case=[c['id'],len(rows),c['term'],graph_size(c,g),pub,int(on and c['target']),int(route is not None),len(groups),len(runs),*[by[h] for h in range(4)]]
        lines.append('CASE '+' '.join(map(str,case)))
        if route is not None:lines.append('ROUTE '+' '.join(map(str,route)))
        for i,key,vals in groups:lines.append('GROUP '+' '.join(map(str,[i,key,*vals])))
        for r in runs:lines.append('RUN '+' '.join(map(str,r)))
    lines.append(f'DONE {N} {CALLS} {FULL}')
    return ('\n'.join(lines)+'\n').encode()
def parse(raw,role):
    need(type(raw) is bytes and 0<len(raw)<=CAP and role in ('OFF','ON'),'bounded exact role wire')
    need(raw.endswith(b'\n') and b'\r' not in raw and all(x==10 or 32<=x<=126 for x in raw),'strict ASCII line wire')
    lines=raw.decode('ascii').split('\n')[:-1];it=iter(lines)
    def line():
        try:t=next(it).split(' ')
        except StopIteration as e:raise ValueError('truncated wire') from e
        need(all(t),'nonempty fields');return t
    need(line()==['PBOR_FOCUSED_V1',role,str(N)],'exact header')
    on=role=='ON';result=[]
    for c in ROSTER:
        g=counts(c);want=expected_rows(c,g);route=route_expect(c);groups=groups_expect(c,g,on)
        t=line();need(len(t)==14 and t[:2]==['CASE',c['id']] and t[3]==c['term'],'exact case order/termination')
        vals=[integer(x) for x in t[2:3]+t[4:]]
        callbacks,size,pub,shape,nr,ng,nrun,*by=vals
        need([callbacks,size,pub,shape,nr,ng]==[c['callbacks'],graph_size(c,g),int(c['mode'] not in ('profile','forced','ask')),int(on and c['target']),int(route is not None),len(groups)] and nrun<=1024 and len(by)==4,'exact case counts and route')
        if route is not None:
            t=line();need(t[0]=='ROUTE' and [integer(x) for x in t[1:]]==route,'exact source route')
        for i,key,expected in groups:
            t=line();need(len(t)==3+len(expected) and t[:3]==['GROUP',str(i),key] and [integer(x) for x in t[3:]]==expected,'exact actual rank/mask/seed/prefix operation proof')
        rows=[];seen_runs=[];width=len(cols(c))
        for _ in range(nrun):
            t=line();need(len(t)==3+2*width and t[0]=='RUN','exact run width')
            n,w=map(integer,t[1:3]);need(w==width and 1<=n<=callbacks-len(rows),'bounded exact observed run')
            a=tuple(map(integer,t[3:3+w]));d=tuple(integer(x,True) for x in t[3+w:])
            need(n!=1 or all(x==0 for x in d),'canonical singleton delta')
            for i in range(n):
                row=tuple(a[j]+i*d[j] for j in range(w))
                need(all(0<=x<1000 for x in row),'actual lexical ordinal bound')
                rows.append(row)
            seen_runs.append((n,w,*a,*d))
        need(compact(rows)==seen_runs and len(rows)==callbacks,'canonical lossless observed rows')
        actual_by=collections.Counter(x[0] for x in rows)
        need(by==[actual_by[h] for h in range(4)],'actual callback hub totals')
        if c['mode']=='variablePredicate':
            need(collections.Counter(rows)==collections.Counter(want),'exact variable predicate bag')
        else:need(rows==want,'exact independent ordered lexical ordinal sequence')
        result.append({'id':c['id'],'callbacks':callbacks,'rows':rows,'groups':groups,'route':route})
    need(line()==['DONE',str(N),str(CALLS),str(FULL)] and next(it,None) is None,'exact denominator and EOF')
    need(sum(x['callbacks'] for x in result)==CALLS,'exact callbacks')
    return result
def pair(off,on):
    a=parse(off,'OFF');b=parse(on,'ON')
    need(all(x['id']==y['id'] and x['rows']==y['rows'] for x,y in zip(a,b)),'exact paired callback sequences incl variable-predicate order')
    return {'cases':N,'callbacks_per_role':CALLS,'full_rows_per_role':FULL,'native_performance':False,'rows':a,'candidate_rows':b}
def selftest():
    off,on=synth('OFF'),synth('ON')
    need(pair(off,on)['cases']==N,'exact modeled pair')
    bad=0
    def reject(candidate):
        nonlocal bad
        try:parse(candidate,'ON')
        except ValueError:bad+=1
        else:raise AssertionError('invalid wire accepted')
    for b in (on+b'\n',on[:-1],on.replace(b'PBOR_FOCUSED_V1 ON',b'PBOR_FOCUSED_V1 OFF'),on.replace(b'\n',b'\r\n',1),on+b'extra\n'):
        reject(b)
    lines=on.decode().rstrip('\n').split('\n')
    for kind,cid,fields in [('CASE','late32',(2,4,6,7,8,9)),('ROUTE','late32',(2,3,4,5,6,7)),('GROUP','late32',(3,4,5,6,7,8,9,10,11,13,15,17)),('GROUP','two_hot_stale32',(7,8,9)),('RUN','mixed_rank32',(1,2,3,4))]:
        start=next(i for i,l in enumerate(lines) if l.startswith('CASE '+cid+' '))
        i=start if kind=='CASE' else next(i for i in range(start+1,len(lines)) if lines[i].startswith(kind+' ') and (kind!='GROUP' or lines[i].startswith('GROUP 1 ')))
        q=lines[i].split(' ')
        for j in fields:
            t=q.copy();t[j]=str(int(t[j])+1)
            reject(('\n'.join(lines[:i]+[' '.join(t)]+lines[i+1:])+'\n').encode())
    print('synthetic pair raw bytes',len(off),len(on),'negative mutations',bad,'callbacks',CALLS)
    return {'off_bytes':len(off),'on_bytes':len(on),'rejected':bad}
