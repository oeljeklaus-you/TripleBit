"""Closed broad COUNT focused receipt grammar. Pure source-only draft, no launch."""
import hashlib
CAP=65536
def need(ok,why):
    if not ok:raise ValueError(why)
def route(c,on,profile=False):
    if c['kind']=='dataset-details':return 0 if profile else 2*int(on)
    return 2*int(on) if c['route']==2 else c['route']
def parse(raw,expected,on):
    need(type(on) is bool and type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'exact role and bounded canonical stdout')
    cases=expected['cases'];need(expected['kind']=='mandatory-count-sink-broad-correctness-only' and expected['count']==len(cases)==141,'exact closed case inventory')
    lines=raw[:-1].decode('ascii','strict').split('\n')
    need(len(lines)==142 and lines[-1]==f'BROAD_COUNT_TERMINAL {int(on)} 141','exact terminal and no extras')
    result={}
    for i,(line,c) in enumerate(zip(lines,cases),1):
        tok=line.split(' ')
        need(tok[:3]==['BROAD_CASE',str(i),c['label']] and c['label'] not in result,'exact case ordinal/label')
        if c['kind'] in ('parse-error','cancel'):
            typ='E' if c['kind']=='parse-error' else 'C'
            need(tok==['BROAD_CASE',str(i),c['label'],typ,typ,'0'],'exact parser/cancel receipt')
            result[c['label']]=None;continue
        need(len(tok)==17 and all(x.isascii() and x.isdecimal() and len(x)<=20 and str(int(x))==x and int(x)<2**64 for x in tok[3:]),'canonical bounded numeric receipt')
        v=tuple(map(int,tok[3:]));rp,rr,n,sub,rows,inputs,groups,opens,scanned,chunks,decoded,dreads,dhits,batches=v
        need((rp,rr,n)==(route(c,on),route(c,on,True),len(c['rows'])),'exact natural route and result rows')
        if c['route']==2 and c['kind']!='dataset-details':
            need((sub,rows,inputs,groups)==(1,c['logical'],c['logical'],1) and min(opens,scanned,chunks,decoded)>0 and dreads==dhits==0,'exact mandatory logical and resident physical counters')
            if on:need(batches==0,'sink does not fabricate generic COUNT batches')
        if rr==1:need((sub,rows,inputs,groups,batches)==(0,0,c['logical'],1,0),'unchanged factorized route counters')
        result[c['label']]=v
    return {'cases':result,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
def verify(off,on,expected):
    a,b=parse(off,expected,False),parse(on,expected,True)
    for c in expected['cases']:
        x,y=a['cases'][c['label']],b['cases'][c['label']]
        if x is None:
            need(y is None,'exact paired parser/cancel');continue
        need(x[2:13]==y[2:13],'unchanged exact result and physical/logical work')
        if c['route']!=2:need(x[13]==y[13],'unchanged fallback/factor count batches')
    return {'cases':141,'eligible':54,'factor_controls':18,'non_sink':87,'typed_rows_exact_by_helper':True,'exact_paired_physical':True,'pre_cancel':3,'parser_errors':3,'benchmark':False,'native_authority':False,'off':{k:a[k] for k in ('sha256','bytes')},'on':{k:b[k] for k in ('sha256','bytes')}}
def model(expected,on):
    # Deliberately invented physical counts, not evidence from any executable.
    lines=[]
    for i,c in enumerate(expected['cases'],1):
        pre=f'BROAD_CASE {i} {c["label"]}'
        if c['kind'] in ('parse-error','cancel'):
            typ='E' if c['kind']=='parse-error' else 'C';lines.append(f'{pre} {typ} {typ} 0');continue
        rp,rr=route(c,on),route(c,on,True)
        if c['route']==2:sub,rows,inputs,groups,batches=1,c['logical'],c['logical'],1,0 if on else (c['logical']+63)//64
        elif rr==1:sub,rows,inputs,groups,batches=0,0,c['logical'],1,0
        else:sub,rows,inputs,groups,batches=0,0,0,0,0
        vals=(rp,rr,len(c['rows']),sub,rows,inputs,groups,2,128,2,256,0,0,batches)
        lines.append(pre+' '+' '.join(map(str,vals)))
    lines.append(f'BROAD_COUNT_TERMINAL {int(on)} 141')
    return ('\n'.join(lines)+'\n').encode('ascii')
def selftest(expected):
    a,b=model(expected,False),model(expected,True);verify(a,b,expected)
    tests=[(a,True),(b,False),(b+b'\n',True),(b[:-1],True),(b.replace(b'BROAD_CASE 1 ',b'BROAD_CASE 2 ',1),True),(b.replace(b'BROAD_COUNT_TERMINAL 1 141',b'BROAD_COUNT_TERMINAL 1 140'),True),(b.replace(b' 2 2 1 ',b' 0 2 1 ',1),True),(b.replace(b' 2 2 1 ',b' 2 2 0 ',1),True),(b.replace(b' E E 0',b' C E 0',1),True),(b.replace(b' C C 0',b' C C 1',1),True),(b.replace(b' 2 128 2 256 0 0 0',b' 2 0 2 256 0 0 0',1),True),(b.replace(b' 2 128 2 256 0 0 0',b' 2 128 2 256 0 0 1',1),True)]
    n=0
    for raw,on in tests:
        try:parse(raw,expected,on)
        except ValueError:n+=1
        else:raise AssertionError('bad receipt accepted')
    other=b.replace(b' 2 128 2 256 0 0 0',b' 2 129 2 256 0 0 0',1)
    parse(other,expected,True)
    try:verify(a,other,expected)
    except ValueError:n+=1
    else:raise AssertionError('paired work drift accepted')
    return n
if __name__=='__main__':raise SystemExit("HARD HOLD: broad correctness draft has no native or compiler authority")
