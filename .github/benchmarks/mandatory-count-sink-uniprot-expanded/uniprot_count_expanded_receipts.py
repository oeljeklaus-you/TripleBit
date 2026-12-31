"""Hard source-only expanded UniProt U0-U5 receiver. No runtime authority, native or data."""
if not __debug__:
    raise RuntimeError("COUNT verifier requires Python assertions enabled")
import struct,hashlib
import uniprot_fixed_db_off_receipts as off
HARD_NATIVE_AUTHORITY=None
CAP=1<<20
MAX_NS=180_000_000_000
AGGREGATE_CAP_NS=175_000_000_000
HEADER=b'TBCNT003'
TAIL=b'TB_DB_COUNT_PATH_TIMING_COMPLETE_V3\n'
FRAME_CAP=49152  # internal fixed six-class grammar, original total CAP unchanged
CLASSES=tuple(range(10,16))
ROWS={cid:11922 if cid==14 else 23811 for cid in CLASSES}
TARGETS={11,12,13}
UNTIMED={20:6990,21:1,22:0}
def scalar(n):return ('"'+str(n)+'"^^<http://www.w3.org/2001/XMLSchema#integer>').encode('ascii')
FALLBACK=[b'basic-graph-pattern',b'aggregate',b'select-expression']
FACTOR=[b'factorized-star-count',*FALLBACK]
SINK=[b'mandatory-count-sink',*FALLBACK]
# Two exact external roles; wire mode remains ordinary zero.
def route(cid,role):return 1 if cid==10 else (2 if cid in TARGETS and role=='candidate' else 0)
def operators(cid,role):return (FALLBACK,FACTOR,SINK)[route(cid,role)]
def counters(cid,role):
    return (0,0,0) if cid==10 else (1,ROWS[cid],0 if cid==15 or route(cid,role)==2 else (ROWS[cid]+63)//64)
def expected_plan_sha(cid,role):
    ops=operators(cid,role)
    pack=lambda *a:struct.pack('<'+'Q'*len(a),*a)
    return hashlib.sha256(pack(8,1,route(cid,role),len(ops))+b''.join(pack(len(op))+op for op in ops)).hexdigest()
def need(v,msg):
    if not v:raise ValueError(msg)
def verify(stdout,stderr,role):
    need(role in ('control','candidate') and type(stdout) is bytes and type(stderr) is bytes and stderr==b'' and len(stdout)<=CAP,'exact role/cap')
    native=off.verify(stdout[:off.STDOUT_BYTES],stderr)
    raw=stdout[off.STDOUT_BYTES:]
    need(0<len(raw)<=FRAME_CAP+len(TAIL) and raw.startswith(HEADER) and raw.endswith(TAIL),'exact COUNT timing framing')
    buf=raw[:-len(TAIL)];cursor=len(HEADER)
    def u():
        nonlocal cursor
        need(cursor+8<=len(buf),'truncated u64')
        x=struct.unpack_from('<Q',buf,cursor)[0];cursor+=8;return x
    def txt():
        nonlocal cursor
        n=u();need(1<=n<=128 and cursor+n<=len(buf),'bounded string')
        x=buf[cursor:cursor+n];cursor+=n
        need(all(32<=b<127 for b in x),'strict ASCII')
        return x
    need(u()==3 and u()==0,'schema and both ordinary wire mode')
    build=u();need(0<build<MAX_NS and u()==6,'exact build clock and classes')
    need(build<=AGGREGATE_CAP_NS,'build within total native guard')
    aggregate=build
    out=[];untimed=[]
    need(u()==3,'exact untimed correctness controls')
    for cid,n in UNTIMED.items():
        need(u()==cid and txt()==scalar(n),'exact untimed typed scalar')
        untimed.append({'id':cid,'scalar':scalar(n).decode()})
    for cid in CLASSES:
        need(u()==cid and u()==ROWS[cid] and u()==16 and u()==768,'fixed order/cardinality/count')
        total,wall=u(),u();need(0<total<=wall<MAX_NS,'bounded direct clocks')
        need(wall<=AGGREGATE_CAP_NS-aggregate,'disjoint build and class walls exceed fixed native cap')
        aggregate+=wall
        start=cursor
        factor=int(cid==10)
        selected=route(cid,role)
        want=operators(cid,role)
        need(u()==8 and u()==1 and u()==selected and u()==len(want),'exact role-specific natural plan')
        ops=[txt() for _ in want];need(ops==want,'fixed plan operators, no extras')
        plan_sha=hashlib.sha256(buf[start:cursor]).hexdigest()
        actual,workers,rows,inputs,groups=u(),u(),u(),u(),u()
        need((actual,workers,rows,inputs,groups)==(8,1,1,ROWS[cid],1),'actual natural profile and exact count cardinality')
        opens,scanned,chunks,decoded,dreads,dhits=(u() for _ in range(6))
        need(dreads==dhits==0,'resident only')
        if cid<=13:
            need((opens,scanned,chunks,decoded,dreads,dhits)==(2,45468,46,210446,0,0),'exact prior path physical scan work')
        else:
            need(0<opens<=2+28980+16488 and 0<chunks<=29*opens and 0<scanned<=1024*chunks and 2*scanned<=decoded<=65536*chunks,'bounded new control resident scan work')
        bgp_subplans,bgp_rows,count_batches=u(),u(),u()
        need((bgp_subplans,bgp_rows,count_batches)==counters(cid,role),'exact role-specific BGP and count batches')
        need(plan_sha==expected_plan_sha(cid,role),'exact canonical role plan bytes')
        need(txt()==scalar(ROWS[cid]),'independent checked exact scalar lexical form')
        samples=[u() for _ in range(768)]
        need(all(0<x<MAX_NS for x in samples) and sum(samples)==total,'exact positive sample clocks')
        out.append({'id':cid,'logical_input_rows':ROWS[cid],'emitted_rows_per_call':1,'warmups':16,'accepted':768,
                    'api_sum_ns':total,'direct_wall_ns':wall,'adequate':total>=100_000_000 and wall>=100_000_000,
                    'plan':{'strategy':8,'workers':1,'factorized':bool(factor),'route':selected,'operators':[x.decode() for x in ops],'sha256':plan_sha},
                    'profile':{'actual_strategy':actual,'workers':workers,'output_rows':rows,'aggregate_input_rows':inputs,'aggregate_groups':groups,
                        'scan_opens':opens,'scanned_rows':scanned,'chunks':chunks,'decoded_bytes':decoded,'disk_reads':dreads,'disk_hits':dhits,
                        'bgp_subplans':bgp_subplans,'bgp_rows':bgp_rows,'count_batches':count_batches,'timing_claim':False},'scalar':scalar(ROWS[cid]).decode(),'samples_ns':samples})
    need(cursor==len(buf),'no trailing payload')
    return {'role':role,'mode':0,'build_ns':build,'aggregate_native_lower_bound_ns':aggregate,'classes':out,'actual_count':4608,'warmup_count':96,'untimed_controls':untimed,'full_ordinal_correctness':native}
def model(role,under=None,api_sample=1_000_000,target_sample=None):
    # Synthetic numerical model only; never a physical witness.
    pack=lambda *a:struct.pack('<'+'Q'*len(a),*a)
    txt=lambda x:pack(len(x))+x
    raw=bytearray(off.model()+HEADER+pack(3,0,1_000_000,6,len(UNTIMED)))
    for cid,n in UNTIMED.items():raw+=pack(cid)+txt(scalar(n))
    for cid in CLASSES:
        selected=route(cid,role);ops=operators(cid,role)
        sample=1 if cid==under else target_sample if cid in TARGETS and target_sample is not None else api_sample
        total=768*sample;wall=total+192*sample
        raw+=pack(cid,ROWS[cid],16,768,total,wall,8,1,selected,len(ops))
        for op in ops:raw+=txt(op)
        raw+=pack(8,1,1,ROWS[cid],1,2,45468,46,210446,0,0)
        raw+=pack(*counters(cid,role))
        raw+=txt(scalar(ROWS[cid]))+pack(*([sample]*768))
    return bytes(raw+TAIL)
def rank(v,p):
    a=sorted(v);return a[(len(a)*p+99)//100-1]
def compare_raw_model(arms,batch_elapsed_ns):
    # This accepts only raw role streams and externally supplied physical
    # enclosure/resource shapes. It cannot authenticate actual execution.
    # Final outer verifier must independently prove all physical fields,
    # exact same-host role custody and original provider/FD198/cleanup chain.
    need(type(arms) is list and len(arms)==4 and type(batch_elapsed_ns) is int and 0<batch_elapsed_ns<=720_000_000_000,'exact fixed ABBA envelope')
    order=('control','candidate','candidate','control')
    parsed=[]
    for i,(a,role) in enumerate(zip(arms,order)):
        need(type(a) is dict and set(a)=={'index','role','stdout','stderr','guard_elapsed_ns','postgrant_stop_upper_ns','arm_elapsed_ns','charged_peak_rss_bytes'} and type(a['index']) is int and a['index']==i and a['role']==role,'exact raw arm role')
        p=verify(a['stdout'],a['stderr'],role)
        g,b,t,r=(a[k] for k in ('guard_elapsed_ns','postgrant_stop_upper_ns','arm_elapsed_ns','charged_peak_rss_bytes'))
        need(all(type(x) is int for x in (g,b,t,r)) and 0<p['aggregate_native_lower_bound_ns']<=b<=g<t<180_000_000_000 and b<175_000_000_000 and 0<r<=1_073_741_824,'original protected physical enclosing and aggregate RSS shapes')
        parsed.append(p)
    need(sum(a['arm_elapsed_ns'] for a in arms)<=batch_elapsed_ns,'serial arm bounds inside batch')
    # Within each class all four logical and physical profile fields except
    # target batch count must be identical. Do not invent new control values.
    for j,cid in enumerate(CLASSES):
        profiles=[v['classes'][j]['profile'] for v in parsed]
        expected={k:v for k,v in profiles[0].items() if k!='count_batches'}
        need(all({k:x for k,x in p.items() if k!='count_batches'}==expected for p in profiles),'exact same-class cross-role resident and logical work')
        need(all(v['classes'][j]['scalar']==scalar(ROWS[cid]).decode() for v in parsed),'exact scalar for all four roles')
    under=[{'arm':i,'class':c['id']} for i,v in enumerate(parsed) for c in v['classes'] if not c['adequate']]
    answer={'status':'MODEL_HOLD_UNDERFLOOR' if under else 'MODEL_ONLY','underfloor':under,'ratios':None,'native_authority':False,'performance_claim':False,'automatic_merge':False}
    if under:return answer
    ratios=[];failures=[]
    for old,new in ((0,1),(3,2)):
        for a,b in zip(parsed[old]['classes'],parsed[new]['classes']):
            cid=a['id'];target=cid in TARGETS
            row={'pair':[old,new],'class':cid,'qps':{},'sampled_api_latency':{}}
            for clock in ('api_sum_ns','direct_wall_ns'):
                x,y=a[clock],b[clock];row['qps'][clock]=[x,y]
                if 100*x<(110 if target else 95)*y:failures.append([old,new,cid,clock,'qps'])
            for p in (50,95,99):
                x,y=rank(a['samples_ns'],p),rank(b['samples_ns'],p)
                row['sampled_api_latency']['p'+str(p)]=[y,x]
                if 100*y>(90 if target and p==95 else 105)*x:failures.append([old,new,cid,p,'latency'])
            ratios.append(row)
        x,y=arms[old]['charged_peak_rss_bytes'],arms[new]['charged_peak_rss_bytes']
        if 100*y>105*x:failures.append([old,new,'charged_peak_rss_bytes'])
    answer.update(status='MODEL_HOLD_REGRESSION' if failures else 'MODEL_NUMERICAL_PASS_ONLY',ratios=ratios,failures=failures)
    return answer
def selftest():
    tests=0
    for role in ('control','candidate'):
        raw=model(role);p=verify(raw,b'',role)
        need(p['actual_count']==4608 and p['warmup_count']==96 and len(p['untimed_controls'])==3,'exact new model')
        need(verify(model(role,15),b'',role)['classes'][-1]['adequate'] is False,'fixed last class may be underfloor')
        other='candidate' if role=='control' else 'control'
        # Exact offsets derived from protocol lengths, not raw lexical searches.
        start=off.STDOUT_BYTES+8+5*8+sum(16+len(scalar(n)) for n in UNTIMED.values())
        pos=start
        loc={}
        for cid in CLASSES:
            ops=operators(cid,role);profile=pos+80+sum(8+len(x) for x in ops)
            loc[cid]=(pos,profile)
            pos=profile+14*8+8+len(scalar(ROWS[cid]))+768*8
        need(pos==len(raw)-len(TAIL),'exact frame offset model')
        def mutate(i,v):return raw[:i]+struct.pack('<Q',v)+raw[i+8:]
        bad=[(raw[:-1],b'',role),(raw+b'X',b'',role),(raw,b'X',role),(raw,b'',other),(mutate(off.STDOUT_BYTES+8,2),b'',role),(mutate(off.STDOUT_BYTES+8+3*8,2),b'',role),(mutate(off.STDOUT_BYTES+8+4*8,2),b'',role),(mutate(loc[14][0]+8,11921),b'',role),(mutate(loc[14][1]+13*8,0),b'',role),(mutate(loc[15][1]+13*8,1),b'',role),(mutate(loc[12][1]+6*8,45467),b'',role),(mutate(loc[13][0]+24,767),b'',role),(mutate(loc[11][0]+32,1),b'',role)]
        for x,err,r in bad:
            try:verify(x,err,r)
            except ValueError:tests+=1
            else:raise AssertionError('invalid pure receiver record accepted')
    def arm(i,role,under=None,sample=1_000_000,target_sample=None):
        raw=model(role,under,sample,target_sample)
        return {'index':i,'role':role,'stdout':raw,'stderr':b'','guard_elapsed_ns':10_000_000_000,'postgrant_stop_upper_ns':9_000_000_000,'arm_elapsed_ns':11_000_000_000,'charged_peak_rss_bytes':100_000_000}
    arms=[arm(i,r) for i,r in enumerate(('control','candidate','candidate','control'))]
    need(compare_raw_model(arms,44_000_000_000)['status']=='MODEL_HOLD_REGRESSION','equal target speed not sufficient')
    good=[arm(i,r,target_sample=800_000 if r=='candidate' else None) for i,r in enumerate(('control','candidate','candidate','control'))]
    need(compare_raw_model(good,44_000_000_000)['status']=='MODEL_NUMERICAL_PASS_ONLY','pure strong target and flat controls pass shape')
    u=[*arms[:3],arm(3,'control',15)]
    q=compare_raw_model(u,44_000_000_000)
    need(q['status']=='MODEL_HOLD_UNDERFLOOR' and q['ratios'] is None and q['underfloor']==[{'arm':3,'class':15}],'single underfloor suppresses every ratio')
    for k,v in (('role','candidate'),('postgrant_stop_upper_ns',1),('charged_peak_rss_bytes',1_073_741_825),('arm_elapsed_ns',180_000_000_001)):
        bad=[{**arms[0],k:v},*arms[1:]]
        try:compare_raw_model(bad,44_000_000_000)
        except ValueError:tests+=1
        else:raise AssertionError('invalid outer shape accepted')
    return {'pure_mutants_rejected':tests,'single_underfloor_all_ratios_suppressed':True,'equal_target_speed_rejected':True,'wire_bytes_control':len(model('control')),'wire_bytes_candidate':len(model('candidate')),'native_authority':False}
def verify_actual(*args,**kwargs):
    raise RuntimeError('HARD HOLD: no current exact matched compiler/stock/protected authority')
if __name__=='__main__':raise SystemExit(78)
