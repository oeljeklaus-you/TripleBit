"""Pure fixed receipt and external RSS reader; no native execution or guard admission."""
import re

READY=b"B1_WORKLOAD_READY_V1\n"
SHAPES=((4,16384),(256,256),(4096,16))
N=65536
RSS_MAX=1<<30
AS_SOFT=1<<28
MIN_API_NS=100_000_000
MODE_ORDER=('off','on','on','off')

def lexical_bitmap_digest():
    h=14695981039346656037
    for b in bytes([255])*(N//8):
        h=((h^b)*1099511628211)&((1<<64)-1)
    return h

def expected(group,mode):
    assert type(group) is int and 0<=group<len(SHAPES)
    assert mode in ('off','on')
    p,r=SHAPES[group]
    assert p*r==N and r%8==0
    return [p,r,N+p,N,N,lexical_bitmap_digest(),p,p*((r+1023)//1024),0,
            p if mode=='on' else 0,p*r//8 if mode=='on' else 0,p*8 if mode=='on' else 0,
            p*8 if mode=='on' else 0,p*r//8 if mode=='on' else 0]

def exact_receipt(stdout,stderr,group,mode):
    assert type(stdout) is bytes and type(stderr) is bytes and not stderr and len(stdout)<1024
    assert stdout.startswith(READY)
    body=stdout[len(READY):]
    match=re.fullmatch(rb'RABUILD_V1 ([0-2]) (off|on)((?: (?:0|[1-9][0-9]{0,19})){15}) LIVE_STORE\n',body)
    assert match and int(match[1])==group and match[2].decode()==mode
    fields=list(map(int,match[3].split()))
    assert len(fields)==15 and all(0<=v<(1<<64) for v in fields)
    # P,R,raw,N,wall,rows,bitmap,predicates,chunksSO,chunksOS,
    # stat records, subject distinct/peak totals, object distinct/peak totals.
    ns=fields.pop(4)
    assert 0<ns<175_000_000_000 and fields==expected(group,mode)
    return {'group':group,'mode':mode,'build_ns':ns,'rows':N,'predicates':SHAPES[group][0],
            'raw_input_rows':N+SHAPES[group][0],'bitmap_digest':fields[5],
            'stats_records':fields[9],'verified':True,'retained_store_live_at_exit':True}

def memory_from_verified_exit(raw_status,aggregate_sample):
    """Only after the independent existing kernel-stop verifier passes.
    This reader does not grant work, inspect process state, or validate identity.
    """
    assert type(raw_status) is str and raw_status.isascii() and len(raw_status)<=65536
    def kb(key):
        fields=re.findall(r'^'+key+r':\s+([1-9][0-9]*) kB\s*$',raw_status,re.M)
        assert len(fields)==1
        return int(fields[0])*1024
    rss,hwm,vms=kb('VmRSS'),kb('VmHWM'),kb('VmSize')
    assert type(aggregate_sample) is int and 0<rss<=hwm<=AS_SOFT and rss<=vms<=AS_SOFT
    assert rss<=aggregate_sample<=RSS_MAX
    return {'retained_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms}

def compare(arms):
    """Exactly one same-host group; caller must independently bind all guards/host.
    One build per arm: no P95/P99 or cross-host pooling.
    """
    assert len(arms)==4 and tuple(a['mode'] for a in arms)==MODE_ORDER
    group=arms[0]['group']
    assert all(a['group']==group and a['verified'] is True and a['retained_store_live_at_exit'] is True for a in arms)
    pairs=((0,1),(3,2))
    metrics=('retained_child_rss','whole_process_child_peak_hwm')
    assert all(type(a.get(k)) is int and a[k]>0 for a in arms for k in metrics+('build_ns',))
    review=any((arms[on][k]-arms[off][k])*100>arms[off][k]*5 for off,on in pairs for k in metrics)
    sufficient=all(a['build_ns']>=MIN_API_NS for a in arms)
    return {'group':group,'build_ns_absolute':[a['build_ns'] for a in arms],
            'retained_rss_absolute':[a['retained_child_rss'] for a in arms],
            'peak_hwm_absolute':[a['whole_process_child_peak_hwm'] for a in arms],
            'build_ratio_on_over_off':[arms[on]['build_ns']/arms[off]['build_ns'] for off,on in pairs] if sufficient else None,
            'status':'HOLD_RSS_REVIEW' if review else ('REVIEW_ONLY' if sufficient else 'HOLD_SHORT_BUILD'),
            'rss_review':review,'build_duration_sufficient':sufficient,'not_a_percentile':True,'no_automatic_merge':True}

def selftest():
    # Independent model checks exact row uniqueness and duplicates per predicate,
    # lexical mapping, block/endpoint formula for every predetermined fixture.
    for g,(p,r) in enumerate(SHAPES):
        bag=set();raw=0
        for pred in range(p):
            sf={};of={}
            for j in range(r+1):
                row=0 if j==0 else j-1
                key=(row//8,pred,row%8);raw+=1
                if key in bag:continue
                bag.add(key);sf[key[0]]=sf.get(key[0],0)+1;of[key[2]]=of.get(key[2],0)+1
            assert len(sf)==r//8 and len(of)==8 and max(sf.values())==8 and max(of.values())==r//8
        assert len(bag)==N and raw==N+p
        bits=bytearray(N//8)
        for s,pred,o in bag:
            i=pred*r+8*s+o;m=1<<(i%8)
            assert not bits[i//8]&m;bits[i//8]|=m
        assert all(x==255 for x in bits)
        for mode in ('off','on'):
            fields=expected(g,mode);fields.insert(4,100_000_000)
            line=READY+f"RABUILD_V1 {g} {mode} ".encode()+b' '.join(str(x).encode() for x in fields)+b' LIVE_STORE\n'
            rec=exact_receipt(line,b'',g,mode)
            assert rec['build_ns']==100_000_000 and rec['verified']
            bad=0
            for candidate in (line.replace(b' LIVE_STORE',b' DEAD_STORE'),line+b'extra\n',
                              line.replace(b'100000000 ',b'0 ',1),line.replace(b'65536 ',b'65535 ',1)):
                try:exact_receipt(candidate,b'',g,mode)
                except AssertionError:bad+=1
            assert bad==4
    assert memory_from_verified_exit("VmRSS:\t4096 kB\nVmHWM:\t8192 kB\nVmSize:\t16384 kB\n",12<<20)['retained_child_rss']==4<<20
    for bad in ("VmRSS: 0 kB\nVmHWM: 8192 kB\nVmSize: 16384 kB\n",
                "VmRSS: 4096 kB\nVmRSS: 4096 kB\nVmHWM: 8192 kB\nVmSize: 16384 kB\n"):
        try:memory_from_verified_exit(bad,12<<20)
        except AssertionError:pass
        else:raise AssertionError("invalid external status accepted")
    good=[{'group':0,'mode':m,'verified':True,'retained_store_live_at_exit':True,
           'build_ns':100_000_000,'retained_child_rss':100<<10,'whole_process_child_peak_hwm':200<<10} for m in MODE_ORDER]
    assert compare(good)['status']=='REVIEW_ONLY'
    good[1]['retained_child_rss']=106<<10
    assert compare(good)['status']=='HOLD_RSS_REVIEW'
    good[1]['retained_child_rss']=105<<10;good[2]['build_ns']=99_999_999
    assert compare(good)['status']=='HOLD_SHORT_BUILD' and compare(good)['build_ratio_on_over_off'] is None
    print('RABUILD_FIXED_MODEL_EXACT 3x65536 distinct 6 modes 24 receipt negatives boundary RSS and short timing controls')

if __name__=='__main__':selftest()
