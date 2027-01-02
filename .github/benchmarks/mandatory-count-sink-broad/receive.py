"""Closed broad COUNT focused receipt grammar. Pure source-only draft, no launch."""
import hashlib
CAP=65536
def need(ok,why):
    if not ok:raise ValueError(why)
def route(c,on,profile=False):
    if c['kind']=='dataset-details':return 0 if profile else 2*int(on)
    return 2*int(on) if c['route']==2 else c['route']
def parse_broad(raw,expected,on):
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
def verify_broad(off,on,expected):
    a,b=parse_broad(off,expected,False),parse_broad(on,expected,True)
    for c in expected['cases']:
        x,y=a['cases'][c['label']],b['cases'][c['label']]
        if x is None:
            need(y is None,'exact paired parser/cancel');continue
        need(x[2:13]==y[2:13],'unchanged exact result and physical/logical work')
        if c['route']!=2:need(x[13]==y[13],'unchanged fallback/factor count batches')
    return {'cases':141,'eligible':54,'factor_controls':18,'non_sink':87,'typed_rows_exact_by_helper':True,'exact_paired_physical':True,'pre_cancel':3,'parser_errors':3,'benchmark':False,'native_authority':False,'off':{k:a[k] for k in ('sha256','bytes')},'on':{k:b[k] for k in ('sha256','bytes')}}
def model_broad(expected,on):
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
def selftest_broad(expected):
    a,b=model_broad(expected,False),model_broad(expected,True);verify_broad(a,b,expected)
    tests=[(a,True),(b,False),(b+b'\n',True),(b[:-1],True),(b.replace(b'BROAD_CASE 1 ',b'BROAD_CASE 2 ',1),True),(b.replace(b'BROAD_COUNT_TERMINAL 1 141',b'BROAD_COUNT_TERMINAL 1 140'),True),(b.replace(b' 2 2 1 ',b' 0 2 1 ',1),True),(b.replace(b' 2 2 1 ',b' 2 2 0 ',1),True),(b.replace(b' E E 0',b' C E 0',1),True),(b.replace(b' C C 0',b' C C 1',1),True),(b.replace(b' 2 128 2 256 0 0 0',b' 2 0 2 256 0 0 0',1),True),(b.replace(b' 2 128 2 256 0 0 0',b' 2 128 2 256 0 0 1',1),True)]
    n=0
    for raw,on in tests:
        try:parse_broad(raw,expected,on)
        except ValueError:n+=1
        else:raise AssertionError('bad receipt accepted')
    other=b.replace(b' 2 128 2 256 0 0 0',b' 2 129 2 256 0 0 0',1)
    parse_broad(other,expected,True)
    try:verify_broad(a,other,expected)
    except ValueError:n+=1
    else:raise AssertionError('paired work drift accepted')
    return n
# New fixed isolation-only witness; broad old 141 case receiver unchanged.
import json
EXTRAS=json.loads("[{\"id\":\"direct_dense\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":true,\"route\":2,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"plain\"},{\"id\":\"parsed_dense\",\"graph\":256,\"direct\":false,\"attempt\":true,\"admit\":true,\"route\":2,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"plain\"},{\"id\":\"direct_below_total256\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":127,\"fixture\":\"below-plus\",\"variant\":\"plain\"},{\"id\":\"parsed_below_total256\",\"graph\":256,\"direct\":false,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":127,\"fixture\":\"below-plus\",\"variant\":\"plain\"},{\"id\":\"direct_graph255\",\"graph\":255,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":127,\"fixture\":\"below\",\"variant\":\"plain\"},{\"id\":\"direct_same_predicate\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"same\"},{\"id\":\"direct_missing\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":0,\"fixture\":\"dense\",\"variant\":\"missing\"},{\"id\":\"direct_unbound_count\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":0,\"fixture\":\"dense\",\"variant\":\"unbound\"},{\"id\":\"direct_projection_mismatch\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":null,\"fixture\":\"dense\",\"variant\":\"alias\"},{\"id\":\"direct_ratio15\",\"graph\":2175,\"direct\":true,\"attempt\":true,\"admit\":true,\"route\":2,\"value\":128,\"fixture\":\"ratio15\",\"variant\":\"plain\"},{\"id\":\"direct_ratio16\",\"graph\":2176,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":128,\"fixture\":\"ratio16\",\"variant\":\"plain\"},{\"id\":\"direct_workers2\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"plain\",\"workers\":2},{\"id\":\"direct_factor_star\",\"graph\":256,\"direct\":true,\"attempt\":false,\"admit\":false,\"route\":1,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"star\"},{\"id\":\"parsed_count_expression\",\"graph\":256,\"direct\":false,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":16384,\"fixture\":\"dense\",\"variant\":\"expression\"},{\"id\":\"old_snapshot_pin\",\"graph\":256,\"direct\":true,\"attempt\":true,\"admit\":true,\"route\":2,\"value\":16384,\"fixture\":\"old-pin\",\"variant\":\"plain\"},{\"id\":\"new_snapshot_255\",\"graph\":255,\"direct\":true,\"attempt\":true,\"admit\":false,\"route\":0,\"value\":16256,\"fixture\":\"new-pin\",\"variant\":\"plain\"}]")
def scalar(e):
    return '' if e['value'] is None else '"'+str(e['value'])+'"^^<http://www.w3.org/2001/XMLSchema#integer>'
def trace(e,on,sink):
    d=int(e['direct']);o=int(on and e['admit']);attempt=int(on and e['attempt'])
    return (attempt,o,o*d,2*o*d,1-o,(1-o)*d,2*(1-o)*d,o*int(sink))
def numbers(tokens):
    need(all(t.isascii() and t.isdecimal() and len(t)<=20 and str(int(t))==t and int(t)<2**64 for t in tokens),'exact bounded integer receipt')
    return tuple(map(int,tokens))
def lex(s):
    parts=s.split(':');need(len(parts)==2,'exact lexical wire')
    n,x=parts;length=numbers([n])[0];need(length<=128 and len(x)==2*length and all(c in '0123456789abcdef' for c in x),'exact lexical field')
    return bytes.fromhex(x).decode('ascii','strict')
def parse_extra(lines,on):
    need(len(lines)==20 and lines[-1]=='ISO_TERMINAL 16 3','exact extra closure')
    result={}
    for i,(line,e) in enumerate(zip(lines[:16],EXTRAS),1):
        t=line.split(' ');need(len(t)==42 and t[:3]==['ISO_CASE',str(i),e['id']],'exact extra ordinal and field count')
        route=e['route'] if e['route']!=2 else 2*int(on)
        need(numbers(t[3:6])==(e['graph'],route,route) and lex(t[6])==scalar(e),'exact scalar and actual plan/profile route')
        expected=trace(e,on,False)+trace(e,on,True)+trace(e,on,True)
        need(numbers(t[7:31])==expected,'exact observed direct group reserve/copies and sink trace')
        stats=numbers(t[31:]);need(len(stats)==11,'exact extra profile counters')
        if e['route']==2:
            need(stats[:4]==(1,e['value'],e['value'],1) and min(stats[4:8])>0 and stats[8:10]==(0,0),'exact admitted logical and physical profile')
            if on:need(stats[10]==0,'no sink count batch')
        if e['route']==1:need(stats[:4]==(0,0,e['value'],1) and stats[10]==0,'unchanged factorized route')
        result[e['id']]={'stats':stats,'trace':expected,'scalar':lex(t[6])}
    tails=[line.split(' ') for line in lines[16:19]]
    need(tails[0][:4]==['ISO_SPECIAL','cancel','0','1'] and numbers(tails[0][4:])==(0,)*8,'exact pre-cancel no admission')
    need(tails[1][:4]==['ISO_SPECIAL','throw','1','1'] and numbers(tails[1][4:])==trace(EXTRAS[0],on,True),'exact thrown callback one traversal')
    need(tails[2][:4]==['ISO_SPECIAL','reentrant','1','1'] and numbers(tails[2][4:])==trace(EXTRAS[0],on,True)+trace(EXTRAS[-1],on,True),'exact reentrant isolation and fallback')
    return result

def abi_expected(on):
    o=int(on);scalar_value='"16384"^^<http://www.w3.org/2001/XMLSchema#integer>'
    lexbag=','.join(sorted('<urn:mcs-broad:a'+str(i)+'>' for i in range(128)))
    plan=('mandatory-count-sink,' if on else '')+'basic-graph-pattern,left-join,values,aggregate,select-expression'
    store=(1,0,o,0);dataset=(0,1,o,o);zero=(0,0,0,0)
    return [
        ('store-admitted',1,scalar_value,store),
        ('dataset-named',1,scalar_value,dataset),
        ('basic-bypass',128,lexbag,zero),
        ('plan-metadata',0,plan,store),
        ('throw',1,scalar_value,store),
        ('dataset-cancel',0,'',zero)]
def abi_lex(s):
    p=s.split(':');need(len(p)==2,'ABI exact lexical wire')
    n=numbers([p[0]])[0];x=p[1]
    need(n<=8192 and len(x)==2*n and all(c in '0123456789abcdef' for c in x),'ABI bounded lexical bytes')
    return bytes.fromhex(x).decode('ascii','strict')
def parse_abi(lines,on):
    need(len(lines)==8 and lines[-1]=='ABI_TERMINAL 7','exact ABI closure')
    es=abi_expected(on);out={}
    for i,e in zip((0,1,2,3,4,6),es):
        t=lines[i].split(' ');name,count,value,trace=e
        need(len(t)==11 and t[:2]==['ABI_CASE',name],'exact ABI case order')
        need(numbers(t[2:6])==(count,1,1,1) and abi_lex(t[6])==value and numbers(t[7:])==trace,'ABI exact cardinality/context/lexical/seam evidence')
        out[name]={'rows':count,'value':value,'trace':trace,'context':(1,1,1)}
    t=lines[5].split(' ');value=es[0][2];store=es[0][3];dataset=es[1][3]
    need(len(t)==18 and t[0]=='ABI_REENTRY' and numbers(t[1:8])==(1,)*7 and abi_lex(t[8])==abi_lex(t[9])==value and numbers(t[10:])==store+dataset,'ABI exact nested context and caller routes')
    out['reentry']={'outer':store,'inner':dataset,'context':(1,)*7,'value':value}
    return out
def model_abi(on):
    def wire(v):return str(len(v))+':'+v.encode().hex()
    es=abi_expected(on);out=[]
    for name,count,value,trace in es:
        out.append(' '.join(map(str,('ABI_CASE',name,count,1,1,1,wire(value))+trace)))
    v=wire(es[0][2]);out.insert(5,' '.join(map(str,('ABI_REENTRY',)+(1,)*7+(v,v)+es[0][3]+es[1][3])))
    return ('\n'.join(out+['ABI_TERMINAL 7'])+'\n').encode()
def parse(raw,expected,on):
    need(type(raw) is bytes and 0<len(raw)<=CAP and raw.endswith(b'\n'),'exact bounded complete packet')
    lines=raw[:-1].decode('ascii','strict').split('\n')
    need(len(lines)==170,'exact preserved broad and extra closure')
    out=parse_broad(('\n'.join(lines[:142])+'\n').encode('ascii'),expected,on)
    out['extras']=parse_extra(lines[142:162],on);out['abi']=parse_abi(lines[162:],on);out['sha256']=hashlib.sha256(raw).hexdigest();out['bytes']=len(raw)
    return out
def verify(off,on,expected):
    a,b=parse(off,expected,False),parse(on,expected,True)
    pa=('\n'.join(off.decode().splitlines()[:142])+'\n').encode();pb=('\n'.join(on.decode().splitlines()[:142])+'\n').encode()
    result=verify_broad(pa,pb,expected)
    for e in EXTRAS:
        x,y=[r['extras'][e['id']] for r in (a,b)]
        need(x['scalar']==y['scalar'] and x['stats'][:10]==y['stats'][:10],'exact extra scalar/logical/physical paired equality')
        if e['route']!=2:need(x['stats'][10]==y['stats'][10],'exact extra fallback batch counter')
    result.update({'abi_cases_each':7,'abi_context_and_exact_routes_verified':True,'isolated_extra_cases':16,'isolated_exception_cases':3,'all_cases_per_role':167,'typed_direct_decline_group_copy_verified':True,'off':{k:a[k] for k in ('sha256','bytes')},'on':{k:b[k] for k in ('sha256','bytes')}})
    return result
def model_extra(on):
    lines=[]
    for i,e in enumerate(EXTRAS,1):
        route=e['route'] if e['route']!=2 else 2*int(on)
        value=scalar(e);lexical=str(len(value))+':'+value.encode().hex()
        if e['route']==2:stats=(1,e['value'],e['value'],1,2,128,2,512,0,0,0 if on else 2)
        elif e['route']==1:stats=(0,0,e['value'],1,2,128,2,512,0,0,0)
        else:stats=(1,0,0,1,2,128,2,512,0,0,0)
        lines.append(' '.join(map(str,('ISO_CASE',i,e['id'],e['graph'],route,route,lexical)+trace(e,on,False)+trace(e,on,True)+trace(e,on,True)+stats)))
    lines.append('ISO_SPECIAL cancel 0 1 '+' '.join(['0']*8))
    lines.append('ISO_SPECIAL throw 1 1 '+' '.join(map(str,trace(EXTRAS[0],on,True))))
    lines.append('ISO_SPECIAL reentrant 1 1 '+' '.join(map(str,trace(EXTRAS[0],on,True)+trace(EXTRAS[-1],on,True))))
    lines.append('ISO_TERMINAL 16 3')
    return ('\n'.join(lines)+'\n').encode()
def model(expected,on):
    return model_broad(expected,on)+model_extra(on)+model_abi(on)
def selftest(expected):
    count=selftest_broad(expected);a,b=model(expected,False),model(expected,True);verify(a,b,expected)
    def reject(fn):
        nonlocal count
        try:fn()
        except ValueError:count+=1
        else:raise AssertionError('malformed isolation receipt accepted')
    rows=b.decode().splitlines()
    for idx in (3,4,5,6,7,8,9,10,11,12,13,14,15,23,30):
        changed=rows[:];t=changed[144].split();t[idx]=str(int(t[idx])+1) if idx!=6 else '0:';changed[144]=' '.join(t)
        bad=('\n'.join(changed)+'\n').encode();reject(lambda:parse(bad,expected,True))
    for raw in (b[:-1],b+b'\n'):reject(lambda:parse(raw,expected,True))
    changed=rows[:];t=changed[144].split();t[35]=str(int(t[35])+1);changed[144]=' '.join(t);bad=('\n'.join(changed)+'\n').encode()
    parse(bad,expected,True);reject(lambda:verify(a,bad,expected))
    for index,field in ((162,2),(162,3),(162,6),(162,8),(163,10),(164,6),(167,5),(167,14),(168,7)):
        changed=rows[:];t=changed[index].split(' ')
        t[field]='0:' if field==6 else str(int(t[field])+1)
        changed[index]=' '.join(t);bad=('\n'.join(changed)+'\n').encode()
        reject(lambda:parse(bad,expected,True))
    return count
if __name__=='__main__':raise SystemExit('Source-only receiver not a launcher')
