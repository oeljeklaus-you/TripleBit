"""Exact mandatory COUNT sink matched comparator raw receiver. Pure model; no native/data."""
if not __debug__:
    raise RuntimeError("COUNT verifier requires Python assertions enabled")
import struct,hashlib
import uniprot_fixed_db_off_receipts as off
CAP=1<<20
MAX_NS=180_000_000_000
AGGREGATE_CAP_NS=175_000_000_000
HEADER=b'TBCNT002'
TAIL=b'TB_DB_COUNT_PATH_TIMING_COMPLETE_V2\n'
SCALAR=b'"23811"^^<http://www.w3.org/2001/XMLSchema#integer>'
FALLBACK=[b'basic-graph-pattern',b'aggregate',b'select-expression']
FACTOR=[b'factorized-star-count',*FALLBACK]
SINK=[b'mandatory-count-sink',*FALLBACK]
# Two exact external roles; wire mode remains ordinary zero.
def route(cid,role):return 1 if cid==10 else (2 if role=='candidate' else 0)
def operators(cid,role):return (FALLBACK,FACTOR,SINK)[route(cid,role)]
def counters(cid,role):return (0,0,0) if cid==10 else (1,23811,0 if role=='candidate' else 373)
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
    need(0<len(raw)<=16384+len(TAIL) and raw.startswith(HEADER) and raw.endswith(TAIL),'exact COUNT timing framing')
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
    need(u()==2 and u()==0,'schema and both ordinary wire mode')
    build=u();need(0<build<MAX_NS and u()==2,'exact build clock and classes')
    need(build<=AGGREGATE_CAP_NS,'build within total native guard')
    aggregate=build
    out=[]
    for cid in (10,11):
        need(u()==cid and u()==23811 and u()==16 and u()==768,'fixed order/cardinality/count')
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
        need((actual,workers,rows,inputs,groups)==(8,1,1,23811,1),'actual natural profile and exact count cardinality')
        opens,scanned,chunks,decoded,dreads,dhits=(u() for _ in range(6))
        need(dreads==dhits==0,'resident only')
        # Keep the historical exact physical scan work as a conservative gate.
        # Candidate BGP counters differ by design; these are source-derived expectations.
        need((opens,scanned,chunks,decoded,dreads,dhits)==(2,45468,46,210446,0,0),'unchanged resident physical scan work')
        bgp_subplans,bgp_rows,count_batches=u(),u(),u()
        need((bgp_subplans,bgp_rows,count_batches)==counters(cid,role),'exact role-specific BGP and count batches')
        need(plan_sha==expected_plan_sha(cid,role),'exact canonical role plan bytes')
        need(txt()==SCALAR,'independent checked exact scalar lexical form')
        samples=[u() for _ in range(768)]
        need(all(0<x<MAX_NS for x in samples) and sum(samples)==total,'exact positive sample clocks')
        out.append({'id':cid,'logical_input_rows':23811,'emitted_rows_per_call':1,'warmups':16,'accepted':768,
                    'api_sum_ns':total,'direct_wall_ns':wall,'adequate':total>=100_000_000 and wall>=100_000_000,
                    'plan':{'strategy':8,'workers':1,'factorized':bool(factor),'route':selected,'operators':[x.decode() for x in ops],'sha256':plan_sha},
                    'profile':{'actual_strategy':actual,'workers':workers,'output_rows':rows,'aggregate_input_rows':inputs,'aggregate_groups':groups,
                        'scan_opens':opens,'scanned_rows':scanned,'chunks':chunks,'decoded_bytes':decoded,'disk_reads':dreads,'disk_hits':dhits,
                        'bgp_subplans':bgp_subplans,'bgp_rows':bgp_rows,'count_batches':count_batches,'timing_claim':False},'scalar':SCALAR.decode(),'samples_ns':samples})
    need(cursor==len(buf),'no trailing payload')
    return {'role':role,'mode':0,'build_ns':build,'aggregate_native_lower_bound_ns':aggregate,'classes':out,'actual_count':1536,'full_ordinal_correctness':native}
def model(role):
    pack=lambda *a:struct.pack('<'+'Q'*len(a),*a)
    txt=lambda x:pack(len(x))+x
    raw=bytearray(off.model()+HEADER+pack(2,0,1_000_000,2))
    for cid in (10,11):
        fac=route(cid,role)
        ops=operators(cid,role)
        raw+=pack(cid,23811,16,768,768_000_000,960_000_000,8,1,fac,len(ops))
        for op in ops:raw+=txt(op)
        raw+=pack(8,1,1,23811,1,2,45468,46,210446,0,0)
        raw+=pack(*counters(cid,role))
        raw+=txt(SCALAR)+pack(*([1_000_000]*768))
    return bytes(raw+TAIL)
def selftest():
    n=0
    for role in ('control','candidate'):
        raw=model(role);need(verify(raw,b'',role)['actual_count']==1536,'model accepted')
        first=off.STDOUT_BYTES+8+4*8
        mut=lambda off,v:raw[:off]+struct.pack('<Q',v)+raw[off+8:]
        wrong='old'
        other='candidate' if role=='control' else 'control'
        try:verify(raw,b'',other)
        except ValueError:n+=1
        else:raise AssertionError('role-specific route mutation accepted')
        tests=[(raw[:-1],b'',role),(raw+b'x',b'',role),(raw,b'x',role),(raw,b'',wrong),
               (mut(first,11),b'',role),(mut(first+8,23810),b'',role),(mut(first+16,15),b'',role),
               (mut(first+24,767),b'',role),(mut(first+32,1),b'',role),(mut(first+40,1),b'',role),
               (mut(first+48,6),b'',role),(mut(first+56,2),b'',role),(mut(first+64,0),b'',role),
               (mut(first+40,174_999_999_999),b'',role),(mut(first+72,7),b'',role),(raw.replace(SCALAR,b'"23810"^^<http://www.w3.org/2001/XMLSchema#integer>',1),b'',role)]
        # Locate exact profile fields after the known plan, not a search for a marker.
        po=first+80+sum(8+len(x) for x in (FACTOR))
        tests.extend([(mut(po+5*8,3),b'',role),(mut(po+6*8,45467),b'',role),(mut(po+7*8,45),b'',role),(mut(po+8*8,210445),b'',role),(mut(po+5*8,(1<<64)-1),b'',role),(mut(po+8*8,(1<<64)-1),b'',role),
                      (mut(po+7*8,1),b'',role),(mut(po+11*8,1),b'',role),(mut(po+12*8,1),b'',role),(mut(po+13*8,1),b'',role)])
        second=po+14*8+8+len(SCALAR)+768*8
        second_ops=operators(11,role)
        q=second+80+sum(8+len(x) for x in second_ops)
        tests.extend([(mut(second+64,1),b'',role),(mut(q+11*8,0),b'',role),(mut(q+12*8,23810),b'',role),(mut(q+13*8,373 if role=='candidate' else 0),b'',role)])
        for bad,err,r in tests:
            try:verify(bad,err,r)
            except ValueError:n+=1
            else:raise AssertionError('mutation accepted')
    return n
if __name__=='__main__':print('synthetic exact COUNT receiver rejects',selftest(),'no actual data/native')
