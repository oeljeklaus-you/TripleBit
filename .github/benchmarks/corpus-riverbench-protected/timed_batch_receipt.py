"""Source-only pure exact timing receipt model; no OS, clocks or launch."""
import hashlib,math,struct,json,re
import timing_receipt as wire
ORDER=('riverbench-old','riverbench-current','riverbench-current','riverbench-old')
def need(ok,why):
    if not ok:raise ValueError(why)
def compact(stdout,stderr):
    p=wire.verify(stdout,stderr)
    classes=[]
    for x in p['classes']:
        v=x['api_samples_ns']
        classes.append({k:x[k] for k in ('id','rows_per_call','warmups','timed','api_ns','wall_ns','adequate','preflight_ordinal_sha256')}|{'api_samples_sha256':hashlib.sha256(struct.pack('<'+'Q'*len(v),*v)).hexdigest()})
    return {'kind':'riverbench-fixed-two-clock-timing-receipt-v1','raw_stdout_bytes':len(stdout),'raw_stdout_sha256':hashlib.sha256(stdout).hexdigest(),'classes':classes,'all_classes_adequate':p['all_classes_adequate'],'warm_total':324,'timed_total':33168,'performance_claim':False}
def rank(values,n,d):
    v=sorted(values)
    return v[(len(v)*n+d-1)//d-1]
def bounded_clock(x,e):
    # Cross-check the same child guard's full G..finish window (only bound).
    need(type(e) in (float,int) and math.isfinite(e) and 0<e<175,'exact child prework-to-exit body bound')
    need(sum(r['wall_ns'] for r in x['classes'])<=math.ceil(e*1e9),'nonoverlapping serial class wall clocks within child grant window')
BENIGN_PIN={'bytes':16352,'sha256':'c34fcbb31861303a09025bc2ec8411770c0a17e610ac7970d3e6f824ec70f445'}
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
def exact_json(raw):
    def pairs(kv):
        out={}
        for k,v in kv:need(k not in out,'duplicate raw JSON key');out[k]=v
        return out
    need(type(raw) is bytes and 0<len(raw)<=wire.CAP,'bounded raw identity receipt')
    return json.loads(raw,object_pairs_hook=pairs)
def held_pin(p,want):
    need(type(p) is dict and set(p)=={'dev','ino','bytes','sha256','mode','mtime_ns','ctime_ns','nlink'} and all(type(p[k]) is int and p[k]>=0 for k in ('dev','ino','bytes','mode','mtime_ns','ctime_ns','nlink')) and p['ino']>0 and p['mode']==0o500 and p['nlink']==1 and {k:p[k] for k in ('bytes','sha256')}==want,'exact retained private role file identity')
    return [p['dev'],p['ino']]
def fresh_arm_binding(files,coord,held):
    # Only after complete independent donor replay; shared by producer and offline.
    need(type(coord) is dict and type(coord.get('index')) is int and 0<=coord['index']<len(ORDER) and coord['role']==ORDER[coord['index']] and files['fixed-arm-coordinate.json']==canonical(coord),'exact raw arm coordinate')
    need(type(held) is dict and set(held)=={'before','after'} and held['before']==held['after'] and type(held['before']) is dict and set(held['before'])=={'product','benign'},'exact retained private role files stable before/after')
    need(all(type(v) is dict and all(type(v[k]) is int for k in ('dev','ino','bytes','mode','mtime_ns','ctime_ns','nlink')) for v in held['after'].values()),'typed retained after evidence')
    product=held_pin(held['before']['product'],{'bytes':coord['binary_bytes'],'sha256':coord['binary_sha256']})
    benign=held_pin(held['before']['benign'],BENIGN_PIN)
    need(product!=benign,'distinct retained product and benign files')
    a='corpus-probe-proof/approval.json';t='corpus-probe-run1/terminal.json';n='corpus-controller-normal-return.json'
    ba='prework-probe-proof/approval.json';bt='prework-probe-run1/terminal.json';bn='prework-observer-normal-return.json'
    app,term,normal,bapp,bterm,bnormal=map(lambda x:exact_json(files[x]),(a,t,n,ba,bt,bn))
    need(app['ci']==bapp['ci']==normal['ci']==bnormal['ci']==coord['ci'] and app['arm_coordinate']==normal['arm_coordinate']==coord,'exact same coordinate and same-job prework')
    need(normal['approval_sha256']==digest(files[a]) and normal['positive']['terminal_sha256']==digest(files[t]) and normal['positive']['arm_coordinate_sha256']==digest(canonical(coord)[:-1]),'product normal return and terminal bound to this coordinate')
    need(bnormal['approval_sha256']==digest(files[ba]) and bnormal['terminal_sha256']==digest(files[bt]) and files[bn]==files['prework-probe-observed.json'] and normal['original_same_job_observed_sha256']==digest(files[bn]) and app['original_same_job_observed_sha256']==digest(files[bn]),'same-arm exact benign approval/terminal/normal return')
    for approval,terminal,id,want,path in ((app,term,product,{'bytes':coord['binary_bytes'],'sha256':coord['binary_sha256']},'/bench/fixed-db-input/riverbench-typed-read'),(bapp,bterm,benign,BENIGN_PIN,'/bench/prework-benign-input/benign_prework')):
        v=approval['binary'];i=terminal['positive_exec']['identity']
        need(type(v['dev']) is type(v['ino']) is type(v['size']) is int and [v['dev'],v['ino']]==id and v['path']==path and {'bytes':v['size'],'sha256':v['sha256']}==want and [i['dev'],i['ino']]==id==terminal['positive_exec']['actual_exe'],'actual child/approval matches retained host executable dev/inode and exact byte pin')
    return {'index':coord['index'],'role':coord['role'],'coordinate_sha256':digest(files['fixed-arm-coordinate.json']),'product_approval_sha256':digest(files[a]),'product_terminal_sha256':digest(files[t]),'product_normal_sha256':digest(files[n]),'benign_approval_sha256':digest(files[ba]),'benign_terminal_sha256':digest(files[bt]),'benign_normal_sha256':digest(files[bn]),'product_dev_ino':product,'benign_dev_ino':benign,'retained':held['after']}
def fresh_sequence(bindings,complete=True):
    need(type(bindings) is list and 0<len(bindings)<=4 and (not complete or len(bindings)==4),'exact complete or current sequential binding inventory')
    need(all(type(b['index']) is int and b['index']==i and b['role']==ORDER[i] for i,b in enumerate(bindings)),'exact role/index order')
    for k in ('coordinate_sha256','product_approval_sha256','product_terminal_sha256','product_normal_sha256','benign_approval_sha256','benign_terminal_sha256','benign_normal_sha256'):
        v=[b[k] for b in bindings]
        need(all(type(x) is str and re.fullmatch(r'[0-9a-f]{64}',x) for x in v) and len(set(v))==len(v),'fresh independently owned arm '+k)
    ids=[tuple(b[k]) for b in bindings for k in ('product_dev_ino','benign_dev_ino')]
    need(all(len(v)==2 and all(type(x) is int and x>=0 for x in v) and v[1]>0 for v in ids) and len(set(ids))==len(ids),'all fresh separately retained host role/benign inodes')
    # Namespace PID reuse and byte-identical native stdout are lawful. No
    # comparison of PID values or stdout inequality enters freshness.
    return True
def verify_batch(arms):
    need(type(arms) is list and len(arms)==4,'exact ABBA arm inventory')
    allrows=[];under=[];pins=[]
    for i,(role,a) in enumerate(zip(ORDER,arms)):
        need(type(a) is dict and set(a)=={'index','role','stdout','stderr','g_to_exit_s','verified_timing'} and type(a['index']) is int and a['index']==i and a['role']==role,'exact fixed already independently guarded arm coordinate')
        full=wire.verify(a['stdout'],a['stderr']);pin=compact(a['stdout'],a['stderr']);need(pin==a['verified_timing'],'same raw stdout as guard proof')
        bounded_clock(full,a['g_to_exit_s'])
        allrows.append(full['classes']);pins.append(pin)
        under.extend({'arm':i,'class':x['id'],'api_ns':x['api_ns'],'wall_ns':x['wall_ns']} for x in full['classes'] if not x['adequate'])
    out={'kind':'riverbench-historical-timed-ABBA-receipt-v1','order':list(ORDER),'arm_receipts':pins,'underfloor':under,'status':'HOLD_UNDERFLOOR' if under else 'ADEQUATE_PAIR_RAW_ONLY','performance_claim':False}
    if under:return out
    # Exact integer ratios, separate reversed adjacent pairs; no aggregate
    # average hiding an adverse class and no unguarded universal claim.
    pairs=[]
    for oi,ci in ((0,1),(3,2)):
        rows=[]
        for a,b in zip(allrows[oi],allrows[ci]):
            need(a['id']==b['id'] and (a['timed'],a['warmups'],a['rows_per_call'])==(b['timed'],b['warmups'],b['rows_per_call']),'matched class exact work')
            quant={}
            for label,n,d in (('p50',1,2),('p95',95,100),('p99',99,100)):
                quant[label]={'old_ns':rank(a['api_samples_ns'],n,d),'current_ns':rank(b['api_samples_ns'],n,d)}
            rows.append({'id':a['id'],'timed':a['timed'],'api_qps_ratio_current_over_old':[a['api_ns'],b['api_ns']],'whole_class_qps_ratio_current_over_old':[a['wall_ns'],b['wall_ns']],'api_latency':quant})
        pairs.append({'old_arm':oi,'current_arm':ci,'classes':rows})
    out['adequate_exact_integer_pairs']=pairs
    return out
def selftest():
    x=wire.synthetic();p=compact(x,b'')
    arms=[{'index':i,'role':r,'stdout':x,'stderr':b'','g_to_exit_s':1,'verified_timing':p} for i,r in enumerate(ORDER)]
    a=verify_batch(arms);need(a['status']=='HOLD_UNDERFLOOR' and len(a['underfloor'])==24 and 'adequate_exact_integer_pairs' not in a,'underfloor suppresses every ratio')
    mutants=[arms[:-1],[{**arms[0],'role':'riverbench-current'},*arms[1:]],[{**arms[0],'index':1},*arms[1:]],[{**arms[0],'stdout':x+b'X'},*arms[1:]],[{**arms[0],'g_to_exit_s':1e-10},*arms[1:]],[{**arms[0],'verified_timing':{}},*arms[1:]]]
    for m in mutants:
        try:verify_batch(m)
        except ValueError:continue
        raise AssertionError('pure invalid arm accepted')
    def synthetic_adequate(under=None):
        b=bytearray(x[:wire.PREFIX_BYTES+10])
        for k,(n,w,t) in enumerate(zip(wire.ROWS,wire.WARM,wire.TIMED)):
            a=1 if k==under else wire.MIN_NS//t+1
            b+=struct.pack('<HIIIQQ',k,n,w,t,t*a,t*a)+wire.canonical_digest(n,w)+wire.canonical_digest(n,t)+struct.pack('<'+'Q'*t,*([a]*t))
        return bytes(b+wire.TERMINAL)
    y=synthetic_adequate();py=compact(y,b'')
    adequate=[{**a,'stdout':y,'verified_timing':py,'g_to_exit_s':2} for a in arms]
    good=verify_batch(adequate)
    need(good['status']=='ADEQUATE_PAIR_RAW_ONLY' and not good['underfloor'] and len(good['adequate_exact_integer_pairs'])==2 and all(len(p['classes'])==6 for p in good['adequate_exact_integer_pairs']),'synthetic adequate pair receipt structure')
    u=synthetic_adequate(5);pu=compact(u,b'')
    mixed=verify_batch([*adequate[:3],{**adequate[3],'stdout':u,'verified_timing':pu}])
    need(mixed['status']=='HOLD_UNDERFLOOR' and len(mixed['underfloor'])==1 and 'adequate_exact_integer_pairs' not in mixed,'one inadequate class suppresses all ratios')
    def binding(i):
        def h(k):return digest((k+str(i)).encode())
        return {'index':i,'role':ORDER[i],**{k:h(k) for k in ('coordinate_sha256','product_approval_sha256','product_terminal_sha256','product_normal_sha256','benign_approval_sha256','benign_terminal_sha256','benign_normal_sha256')},'product_dev_ino':[1,2*i+1],'benign_dev_ino':[1,2*i+2],'same_native_stdout':digest(x),'namespace_pid':39}
    bindings=[binding(i) for i in range(4)]
    need(fresh_sequence(bindings),'synthetic same stdout and namespace PID permitted')
    keys=('coordinate_sha256','product_approval_sha256','product_terminal_sha256','product_normal_sha256','benign_approval_sha256','benign_terminal_sha256','benign_normal_sha256','product_dev_ino','benign_dev_ino')
    for k in keys:
        bad=[*bindings[:3],{**bindings[3],k:bindings[0][k]}]
        try:fresh_sequence(bad)
        except ValueError:continue
        raise AssertionError('replayed structural freshness accepted '+k)
    return {'freshness_mutants_rejected':len(keys),'same_stdout_and_pid_allowed':True,'mutants_rejected':len(mutants),'underfloor':24,'mixed_underfloor':1,'ratio_fields_present_on_hold':False,'adequate_pair_shape_model':True,'performance_claim':False}
if __name__=='__main__':raise SystemExit(78)
