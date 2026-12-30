"""Independent pure lexical/route receipt checker; not a native runner or timing parser."""
from pathlib import Path
import collections,hashlib,json,sys
import prb_matched_verify as matched
def need(x,msg):
    if not x:raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(rows):return sha(json.dumps(rows,separators=(',',':'),ensure_ascii=False).encode())
def fixtures(enabled):
    f={}
    for n in (2,4,8,16,32):
        base=[('s',f'p{i}',f'o{i}') for i in range(n)];f[f'star{n}']=base
        d=list(base);d[-1]=('other',d[-1][1],d[-1][2]);f[f'disjoint{n}']=d
    for n in (2,8,16):f[f'chain{n}']=[(f'node{i}',f'p{i}',f'node{i+1}') for i in range(n)]
    f['balanced']=[('s0','p0','a'),('s0','p0','b'),('s0','p1','c'),('s1','p0','b'),('s1','p1','d')]
    f['skew']=[('s','p1','only')]+[('s','p0',f'o{i}') for i in range(32)]
    full=dict(f);extra={'ordinary-unanalyzed':set(),'budget-partial':{'p0'},'budget-empty':set(),'budget-full':{'p0','p1'}}
    for k in extra:f[k]=f['balanced']
    if enabled:
        o=[('s','p0','a'),('s','p1','b')]
        for name in ('owner','equal-lexical-new-owner','expired-owner'):f[name]=o;full[name]=o
        f['updated-owner']=o+[('new','p2','c')];full['updated-owner']=f['updated-owner']
        f['different-same-count-owner']=[o[0],('other','p1','b')];full['different-same-count-owner']=f['different-same-count-owner']
    inputs={};stats={}
    for n,t in f.items():
        if n in full:
            b=''.join(' '.join(matched.term(v) for v in r)+' .\n' for r in t).encode()
            inputs[n]={'sha':sha(b),'bytes':len(b),'rows':len(t),'predicates':len({r[1] for r in t})}
        for p in {r[1] for r in t}:
            rr=[r for r in t if r[1]==p];a=collections.Counter(r[0] for r in rr);b=collections.Counter(r[2] for r in rr)
            stats[(n,matched.term(p))]=[len(rr),len(a),max(a.values()),len(b),max(b.values())] if n not in extra or p in extra[n] else None
    return inputs,stats
def frames(raw,mode):
    enabled=mode in ('on','max-on','san')
    need(mode in ('off','on','max-off','max-on','san'),'exact mode')
    old_raw=Path('tests/prb_matched_plan.json').read_bytes()
    need(sha(old_raw)=='758350c3e06bd7c551e3b9a954d87e40ace7e8c85bdb7b7db17c84448e53cd8a','exact original plan pin')
    plan=json.loads(old_raw);scene_model={x['name']:{k:x[k] for k in ('route','rows','ordered_sha256','bag_sha256')} for x in plan['classes'] if x['name']!='disk'}
    scene_model['budget_partial_prepared']=dict(scene_model['balanced_duplicate'])
    scene_model['budget_empty_reject']={**scene_model['balanced_duplicate'],'route':-1}
    oracle=matched.oracle();del oracle['disk'];oracle['budget_partial_prepared']=oracle['balanced_duplicate'];oracle['budget_empty_reject']=oracle['balanced_duplicate']
    controls=(matched.CONTROLS-{'disk'})|{'budget_empty_reject'}
    expected_inputs,expected_stats=fixtures(enabled);inputs={};stats={};scenes={};markers=[]
    for line in raw.splitlines():
        a=line.split(' ')
        if a[0]=='PRB_RESIDENT_INPUT':
            need(len(a)==5,'input frame');_,n,h,r,p=a;need(n not in inputs,'unique source')
            b=bytes.fromhex(h);v={'sha':sha(b),'bytes':len(b),'rows':int(r),'predicates':int(p)}
            need(v==expected_inputs[n],'exact independent source '+n);inputs[n]=v
        elif a[0]=='PRB_RESIDENT_STATS':
            need(len(a) in (4,8),'statistics frame');_,n,p,*v=a;p=bytes.fromhex(p).decode();k=(n,p)
            need(k not in stats,'unique stats');row=None if v==['ABSENT'] else list(map(int,v))
            need(k in expected_stats and row==expected_stats[k],'exact source endpoint stats '+str(k));stats[k]=row
        elif a[0]=='PRB_MATCH':
            need(len(a)==6,'query frame');_,n,r,c,h,pre=a;need(n not in scenes and n in oracle,'unique case')
            rows=matched.decode(h);need(len(rows)==int(c) and sorted(rows)==sorted(oracle[n]),'exact independent lexical bag')
            if n in controls:need(pre=='UNSUPPORTED' and int(r)==-1,'unsupported ordinary control')
            else:need(matched.decode(pre)==rows if enabled else pre=='OFF','exact prepared order')
            row={'route':int(r),'rows':len(rows),'ordered_sha256':digest(rows),'bag_sha256':digest(sorted(rows))}
            need(row==scene_model[n],'exact prior scoped route and output '+n);scenes[n]=row
        else:markers.append(line)
    need(inputs==expected_inputs and stats==expected_stats and scenes==scene_model,'full exact 41 scene/fixture/stats receipt')
    expected_markers=['PRB_RESIDENT_BUILDER_CAP full-cap/budget-zero/threshold-zero/cancel PASS','PRB_RESIDENT_BUDGET partial/empty/full exact natural and prepared controls PASS',
        'PRB_OWNER exact reprepare/move/stale/noop/cancel/callback/cap/64 handles PASS' if enabled else 'PRB_OWNER FEATURE_OFF unavailable','PRB_RESIDENT_COMBINATION_CORRECTNESS PASS']
    need(markers==expected_markers,'exact terminal control witnesses')
    return {'mode':mode,'source_inputs':len(inputs),'stats_records':len(stats),'scenes':scenes,'scope':'distinct resident-only correctness; original disk and full performance HOLD','prior_hold':matched.PRIOR_HOLD,'timing':False}
if __name__=='__main__':
    raw=Path(sys.argv[2]).read_text()
    print(json.dumps(frames(raw,sys.argv[1]),sort_keys=True,separators=(',',':')))
