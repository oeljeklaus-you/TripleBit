"""Exact no-op focused receipt, fixed source-bound ordinal and exact native assertions only."""
import hashlib
def need(ok,msg):
    if not ok:raise ValueError(msg)
def expected(mode):
    need(type(mode) is int and mode in (0,1),'exact role')
    rows=[];cases=[]
    def route(r,receipt=None):
        i=len(rows)+1;rows.append(r)
        if receipt is not None:cases.append((i,*receipt))
    def fast(r):return r if mode else 3
    for _ in range(5):
        route(fast(1),(0,0));route(fast(2),(0,0));route(3,(0,1));route(3,(1,0))
    for i in range(8):route(3,(0,1) if i==4 else (0,0))
    for _ in range(3):route(3)
    for _ in range(4):route(0)
    route(3,(0,0));route(3,(0,0))
    for _ in range(65):route(3)
    route(fast(1));route(fast(2));route(0);route(0);route(3)
    for _ in range(65):route(3)
    route(3);route(0)
    for _ in range(65):route(3)
    route(0)
    need(len(rows)==240 and len(cases)==30 and [rows.count(i) for i in range(4)]==([8,6,6,220] if mode else [8,0,0,232]),'fixed route/case model')
    case_map={i:(d,a) for i,d,a in cases};lines=[]
    for i,r in enumerate(rows,1):
        lines.append(f'EXACT_NOOP_ROUTE index={i} expected={r} insert={int(r==1)} delete={int(r==2)} clone={int(r==3)}')
        if i in case_map:
            d,a=case_map[i];lines.append(f'EXACT_NOOP_CASE index={i} ast=exact bag=exact endpoints=exact deleted={d} inserted={a}')
    lines.append(f'EXACT_NOOP_FOCUS_PASS gate={mode}')
    return ('\n'.join(lines)+'\n').encode('ascii'),rows,cases
def parse(raw,mode):
    wanted,rows,cases=expected(mode)
    need(type(raw) is bytes and 0<len(raw)<=65536 and raw==wanted,'exact canonical role stdout incl all CASE/ROUTE and terminal graph assertions')
    return {'role':mode,'routes':len(rows),'cases':len(cases),'route_counts':[rows.count(i) for i in range(4)],'stdout_bytes':len(raw),'stdout_sha256':hashlib.sha256(raw).hexdigest(),'no_timing':True}
def verify(off,on):return {'off':parse(off,0),'on':parse(on,1),'exact_native_graph_assertion_bound_by_terminal':True}
def selftest():
    a,b=expected(0)[0],expected(1)[0]
    verify(a,b)
    for raw,mode in ((a,1),(b,0),(b+b'\n',1),(b.replace(b'\n',b'\r\n'),1),(b.replace(b'bag=exact',b'bag=bad',1),1),(b.replace(b'index=2 ',b'index=1 ',1),1),(b[:-1],1),(b.replace(b'inserted=1',b'inserted=0',1),1),(b.replace(b'clone=1',b'clone=0',1),1),(b.replace(b'gate=1',b'gate=0'),1)):
        try:parse(raw,mode)
        except ValueError:continue
        raise AssertionError('invalid exact receipt accepted')
