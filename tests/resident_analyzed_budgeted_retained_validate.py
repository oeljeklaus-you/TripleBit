"""Pure fixed budgeted stats receipt and retained RSS reader; no native execution or guard admission."""
import re

READY=b"B1_WORKLOAD_READY_V1\n"
SHAPES=((4,16384),(256,256),(4096,16))
N=65536
RSS_MAX=1<<30
AS_SOFT=1<<28
BUDGET=256
MINIMUM=1
MODE_ORDER=('off','on','on','off')

def lexical_bitmap_digest():
    h=14695981039346656037
    for b in bytes([255])*(N//8):
        h=((h^b)*1099511628211)&((1<<64)-1)
    return h

def api_for(group,mode):
    assert type(group) is int and 0<=group<2*len(SHAPES)
    assert mode in ('off','on')
    return 'budget' if mode=='on' else ('full' if group<3 else 'default')

def expected(group,mode):
    api=api_for(group,mode)
    p,r=SHAPES[group%3]
    assert p*r==N and r%8==0 and r>=MINIMUM
    selected=p if api=='full' else min(BUDGET,p) if api=='budget' else 0
    return [p,r,N+p,N,N,lexical_bitmap_digest(),p,p*((r+1023)//1024),0,
            selected,selected*r//8,selected*8,selected*8,selected*r//8]

def exact_receipt(stdout,stderr,group,mode):
    assert type(stdout) is bytes and type(stderr) is bytes and not stderr and len(stdout)<1024
    assert stdout.startswith(READY)
    body=stdout[len(READY):]
    match=re.fullmatch(rb'RABUDGET_V1 ([0-5]) (off|on) (full|budget|default)((?: (?:0|[1-9][0-9]{0,19})){15}) LIVE_STORE\n',body)
    assert match and int(match[1])==group and match[2].decode()==mode and match[3].decode()==api_for(group,mode)
    fields=list(map(int,match[4].split()))
    assert len(fields)==15 and all(0<=v<(1<<64) for v in fields)
    ns=fields.pop(4)
    assert 0<ns<175_000_000_000 and fields==expected(group,mode)
    return {'group':group,'mode':mode,'api':api_for(group,mode),'build_ns':ns,'rows':N,'predicates':SHAPES[group%3][0],
            'raw_input_rows':N+SHAPES[group%3][0],'bitmap_digest':fields[5],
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
    return {'retained_child_rss':rss,'whole_process_child_peak_hwm':hwm,'stopped_child_vms':vms,
            'aggregate_supervisor_child_peak_sampled':aggregate_sample}

def compare(arms):
    """One same-host ABBA group. No cross-host comparison or speed claim."""
    assert len(arms)==4 and tuple(a['mode'] for a in arms)==MODE_ORDER
    group=arms[0]['group']
    assert all(a['group']==group and a['api']==api_for(group,a['mode']) and
               a['stats_records']==expected(group,a['mode'])[9] and
               a['verified'] is True and a['retained_store_live_at_exit'] is True for a in arms)
    pairs=((0,1),(3,2))
    metrics=('retained_child_rss','whole_process_child_peak_hwm')
    assert all(type(a.get(k)) is int and a[k]>0 for a in arms for k in metrics+('build_ns','aggregate_supervisor_child_peak_sampled'))
    assert all(a['retained_child_rss']<=a['aggregate_supervisor_child_peak_sampled']<=RSS_MAX for a in arms)
    review=any((arms[on][k]-arms[off][k])*100>arms[off][k]*5 for off,on in pairs for k in metrics)
    # Whole-process sampled retained graph RSS is not logical stats-vector bytes.
    # Build wall remains diagnostic absolute only even when above prior floor;
    # no rerun of the rejected short-build timing comparison.
    return {'group':group,'baseline_api':api_for(group,'off'),'candidate_api':'budget',
            'stats_records':[a['stats_records'] for a in arms],
            'build_ns_absolute_diagnostic':[a['build_ns'] for a in arms],
            'retained_rss_absolute':[a['retained_child_rss'] for a in arms],
            'peak_hwm_absolute':[a['whole_process_child_peak_hwm'] for a in arms],
            'aggregate_sampled_peak_absolute':[a['aggregate_supervisor_child_peak_sampled'] for a in arms],
            'paired_rss_delta_bytes':[arms[on]['retained_child_rss']-arms[off]['retained_child_rss'] for off,on in pairs],
            'paired_hwm_delta_bytes':[arms[on]['whole_process_child_peak_hwm']-arms[off]['whole_process_child_peak_hwm'] for off,on in pairs],
            'build_ratio_on_over_off':None,'status':'HOLD_RSS_REVIEW' if review else 'RSS_REVIEW_ONLY',
            'rss_review':review,'not_a_percentile':True,'no_automatic_merge':True}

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
        counts=[0]*p
        for _,pred,_ in bag:counts[pred]+=1
        assert all(n==r for n in counts)
        for group in (g,g+3):
            for mode in ('off','on'):
                api=api_for(group,mode)
                records=min(BUDGET,p) if api=='budget' else p if api=='full' else 0
                # Independent sorted internal-ID tie oracle: all buckets have equal unique row count.
                ids=sorted(range(p),key=lambda pred:(-counts[pred],pred))[:records]
                assert ids==list(range(records))
                fields=expected(group,mode);fields.insert(4,100_000_000)
                assert fields[10]==records
                line=READY+f"RABUDGET_V1 {group} {mode} {api} ".encode()+b' '.join(str(x).encode() for x in fields)+b' LIVE_STORE\n'
                rec=exact_receipt(line,b'',group,mode)
                assert rec['build_ns']==100_000_000 and rec['verified'] and rec['stats_records']==records
                bad=0
                for candidate in (line.replace(b' LIVE_STORE',b' DEAD_STORE'),line+b'extra\n',
                                  line.replace(b'100000000 ',b'0 ',1),line.replace(b'65536 ',b'65535 ',1),
                                  line.replace((' '+api+' ').encode(),b' wrong ',1)):
                    try:exact_receipt(candidate,b'',group,mode)
                    except AssertionError:bad+=1
                assert bad==5
    assert memory_from_verified_exit("VmRSS:\t4096 kB\nVmHWM:\t8192 kB\nVmSize:\t16384 kB\n",12<<20)['retained_child_rss']==4<<20
    for bad in ("VmRSS: 0 kB\nVmHWM: 8192 kB\nVmSize: 16384 kB\n",
                "VmRSS: 4096 kB\nVmRSS: 4096 kB\nVmHWM: 8192 kB\nVmSize: 16384 kB\n"):
        try:memory_from_verified_exit(bad,12<<20)
        except AssertionError:pass
        else:raise AssertionError("invalid external status accepted")
    good=[{'group':0,'mode':m,'api':api_for(0,m),'stats_records':4,'verified':True,'retained_store_live_at_exit':True,
           'build_ns':100_000_000,'retained_child_rss':100<<10,'whole_process_child_peak_hwm':200<<10,'aggregate_supervisor_child_peak_sampled':300<<10} for m in MODE_ORDER]
    assert compare(good)['status']=='RSS_REVIEW_ONLY' and compare(good)['build_ratio_on_over_off'] is None
    good[1]['retained_child_rss']=106<<10
    assert compare(good)['status']=='HOLD_RSS_REVIEW'
    good[1]['retained_child_rss']=105<<10;good[2]['build_ns']=99_999_999
    assert compare(good)['status']=='RSS_REVIEW_ONLY' and compare(good)['build_ratio_on_over_off'] is None
    print('RABUDGET_FIXED_MODEL_EXACT 3x65536 distinct 6 same-host pairs 12 mode receipts 60 negatives RSS boundary diagnostic wall only')

if __name__=='__main__':selftest()
