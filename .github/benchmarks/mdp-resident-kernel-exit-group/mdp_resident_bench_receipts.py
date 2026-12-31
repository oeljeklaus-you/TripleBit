"""Pure static receiver for exact fixed MDP natural resident total SELECT workload. No runner."""
import base64,json,re,struct
from pathlib import Path
UINT=re.compile(r'0|[1-9][0-9]*')
CAP=180_000_000_000
SAMPLES=4096
FLOOR=100_000_000
def uint(x):
    assert isinstance(x,str) and UINT.fullmatch(x) and 0<=int(x)<2**64
    return int(x)
def typed_hex(x):
    assert x and re.fullmatch(r'(?:[0-9a-f]{2})+',x)
    b=bytes.fromhex(x);assert b.decode('utf-8').encode()==b
    return b
def plan_wire(w,expected):
    parts=w.split(';');h=parts[0].split(',');assert len(h)==6
    route,workers,first,est,np,no=h
    assert route==expected[0] and workers==('0' if route=='0' else '1') and est==expected[1] and np==expected[5]
    n,o=uint(np),uint(no);assert n<=33 and o<=128 and len(parts)==1+n+o
    assert (first=='-' if route in ('0','6') else uint(first)<n)
    if est!='-' and route not in ('0','6'):assert first==est.split(':')[0]
    if est!='-':
        i,j,r=est.split(':');assert uint(i)<n and uint(j)<n and i!=j and uint(r)>0
    for pattern in parts[1:1+n]:
        x=pattern.split(',');assert len(x)==5
        for value in x[:3]:uint(value)
        for end in x[3:]:
            if end!='-':
                a,b=end.split(':');assert uint(a)>0 and uint(b)>0
    for op in parts[1+n:]:typed_hex(op)
    return w
def parse(raw,plan,work,group):
    assert work=='select' and plan['work']==['select'] and type(group) is int and 0<=group<len(plan['groups'])
    assert isinstance(raw,bytes) and len(raw)<=1048576 and raw.endswith(b'\n') and b'\r' not in raw
    lines=raw.decode('ascii').splitlines();cases=plan['groups'][group]['classes'];assert len(lines)==len(cases)+1
    assert lines[-1]==f'MDP_BENCH_PASS {work} {group} {len(cases)}'
    result=[]
    for line,c in zip(lines,cases):
        x=line.split(' ');assert len(x)==10 and x[:2]==['MDP_BENCH',c['label']]
        calls,samples,api,wall,direct=map(uint,x[2:7]);assert calls==c['calls'] and samples==SAMPLES and calls%samples==0
        assert 0<api<=wall<=direct<CAP
        assert x[7]==c['plan_wire']==plan_wire(x[7],c['expected']) and x[8]==c['row_wire']
        b=base64.b64decode(x[9],validate=True);assert base64.b64encode(b).decode()==x[9] and len(b)==samples*8
        pairs=list(struct.iter_unpack('<II',b));assert all(0<a<=w for a,w in pairs)
        aa=sum(a for a,w in pairs);ww=sum(w-a for a,w in pairs)
        assert api>=aa+(calls-samples) and wall-api>=ww
        def quant(v):
            v=sorted(v)
            return {str(p):v[(len(v)*p+99)//100-1] for p in (50,95,99)}
        result.append({'label':c['label'],'calls':calls,'sample_count':samples,'api_ns':api,'call_wall_ns':wall,'direct_wall_ns':direct,
                       'api_sampled_ns':quant(a for a,w in pairs),'call_wall_sampled_ns':quant(w for a,w in pairs),'plan_wire':x[7],'row_wire':x[8],
                       'adequate':min(api,wall,direct)>=FLOOR,'target':c['target']})
    return result
def equal_cross_mode(arms):
    assert len(arms)==4
    first=[(x['label'],x['calls'],x['plan_wire'],x['row_wire']) for x in arms[0]]
    assert all([(x['label'],x['calls'],x['plan_wire'],x['row_wire']) for x in a]==first for a in arms)
    return first
def load_plan(path):
    raw=Path(path).read_bytes();p=json.loads(raw)
    assert p['kind']=='MDP-V2-current-main-natural-total-select-v1' and p['source']=='ea8d70862ce7ce9a321f4712b2400cb7967a7142' and p['prior_measured_hold_run']==52881699165 and p['work']==['select'] and len(p['groups'])==8
    assert [g['group'] for g in p['groups']]==list(range(8)) and sum(len(g['classes']) for g in p['groups'])==27
    assert p['samples']==SAMPLES and p['warmup']==128 and p['caps']['min_class_each_clock_ns']==FLOOR
    assert p['caps']['arm_seconds']==180 and p['caps']['batch_seconds']==720 and p['caps']['raw_bytes']==1048576 and p['caps']['strict_adverse_pct']==5
    assert p['caps']['target_qps_gain_pct']==p['caps']['target_p95_reduction_pct']==10
    labels=[c['label'] for g in p['groups'] for c in g['classes']];assert len(labels)==len(set(labels))
    assert {c['label'] for g in p['groups'] for c in g['classes'] if c['target']}=={'star16','star32','star-ratio15','star-two-key-bag'}
    for g in p['groups']:
        assert 1<=len(g['classes'])<=4
        for c in g['classes']:
            assert c['calls']>=SAMPLES and c['calls']%SAMPLES==0 and type(c['target']) is bool
            assert c['plan_wire']==plan_wire(c['plan_wire'],c['expected'])
            rows=[] if c['row_wire']=='-' else [[typed_hex(x) for x in row.split(',')] for row in c['row_wire'].split(';')]
            assert len(rows)==uint(c['expected'][2]) and all(len(row)==3 for row in rows)
            def digest(rows):
                h=14695981039346656037
                for row in rows:
                    for v in row:
                        for b in v+b'\0':h=((h^b)*1099511628211)%(2**64)
                    h=((h^255)*1099511628211)%(2**64)
                return h
            assert (digest(rows),digest(sorted(rows)))==(uint(c['expected'][3]),uint(c['expected'][4]))
    return p,raw
def decisions(arms,whole):
    # Input order literal OFF ON ON OFF; external actual guard proves ordering,
    # normal return, arm/identity/immutable raw, elapsed wall and peak RSS.
    equal_cross_mode(arms)
    assert len(whole)==4 and all(type(x['wall_ns']) is int and 0<x['wall_ns']<CAP and type(x['peak_rss_bytes']) is int and 0<x['peak_rss_bytes']<=1073741824 for x in whole)
    assert all(w['wall_ns']>=sum(x['direct_wall_ns'] for x in a) for a,w in zip(arms,whole))
    results=[]
    for a,b,c,d in zip(*arms):
        assert a['target']==b['target']==c['target']==d['target']
        x={'label':a['label'],'adequate':all(t['adequate'] for t in (a,b,c,d)),'pairs':[]}
        if not x['adequate']:x['pass']=False;results.append(x);continue
        for off,on in ((a,b),(d,c)):
            qps={k:off[k]/on[k] for k in ('api_ns','call_wall_ns','direct_wall_ns')}
            tail={k:{j:on[k][j]/off[k][j] for j in ('50','95','99')} for k in ('api_sampled_ns','call_wall_sampled_ns')}
            good=all(off[k]*100>=on[k]*95 for k in qps) and all(on[k][j]*100<=off[k][j]*105 for k in tail for j in tail[k])
            target=not a['target'] or (off['api_ns']*100>=on['api_ns']*110 and on['api_sampled_ns']['95']*100<=off['api_sampled_ns']['95']*90)
            x['pairs'].append({'qps_ratios':qps,'sampled_latency_ratios':tail,'pass':good and target})
        x['pass']=all(t['pass'] for t in x['pairs']);results.append(x)
    whole_pairs=[{k:on[k]/off[k] for k in ('wall_ns','peak_rss_bytes')} for off,on in ((whole[0],whole[1]),(whole[3],whole[2]))] if all(x['adequate'] for x in results) else []
    return {'classes':results,'whole_pairs':whole_pairs,'pass':all(x['pass'] for x in results) and all(on[k]*100<=off[k]*105 for off,on in ((whole[0],whole[1]),(whole[3],whole[2])) for k in ('wall_ns','peak_rss_bytes'))}
