"""Independent fixed workload and lossless receipt decoder, not a native launcher."""
from pathlib import Path
import base64, json, re
MAX=175_000_000_000
CAP=1024*1024
COHORTS={}
for side in ('so','os'):
    COHORTS['wide-'+side]=[(side+'-'+shape,1024) for shape in (
        '1023-wide','1024-wide','1024-wide-swapped','1024-wide-variable',
        '1024-wide-costed-allvar','1024-wide-wal','1024-wide-folded',
        '1025-wide','1024-small','1024-equal')]
    COHORTS['repeat-'+side]=[(side+'-1024-wide-repeated',64)]
COHORTS.update({'tiny-limit':[('tiny-limit0',524288),('tiny-missing',524288)],
                'tiny-point':[('tiny-hit',262144),('tiny-miss',262144)],
                'tiny-bound':[('tiny-bound',65536),('tiny-no-shared',65536)],
                'eager-controls':[(name,1024) for name in ('eager-small','eager-so-wide','eager-os-wide','eager-parallel-scan','eager-parallel-join')]})
def digest(rows):
    h=14695981039346656037
    for row in rows:
        for cell in row:
            for b in cell.encode()+b'\0':h=((h^b)*1099511628211)&((1<<64)-1)
        h=((h^255)*1099511628211)&((1<<64)-1)
    return h
def iri(kind,i):return f'<urn:{kind}:{i}>'
def broad(seed,all_target=False):
    target=seed+4096
    return [(iri('k',i),iri('v',target+j if i==1 else i)) for i in range(target if all_target else seed)
            if i>=seed or i%7 for j in range(1300 if i==1 else 1)]
def model(label):
    if label=='tiny-limit0':return 0,digest([])
    if label in ('tiny-hit','tiny-miss','tiny-missing'):return int(label=='tiny-hit'),int(label=='tiny-hit')
    if label=='tiny-bound':rows=[('<urn:o:0>',)]
    elif label in ('tiny-no-shared','eager-small'):rows=[('<urn:o:0>','<urn:o:1>')]
    elif label in ('eager-so-wide','eager-os-wide'):rows=broad(1024)
    elif label=='eager-parallel-scan':rows=broad(12288,True)
    elif label=='eager-parallel-join':rows=broad(12288)
    else:raise ValueError(label)
    return len(rows),digest(sorted(rows))
FOCUSED={'os-1023-wide': (2175, 13925391077537757161, [0, 0, 0, 0], [1, 1023, 1, 1, 0, 4906, 876, 2175, 877, 3, 874, 77618]), 'os-1024-equal': (1024, 10974641052425169323, [1, 1024, 1022, 2], [1, 1024, 1, 1, 0, 4064, 1, 1024, 1024, 1, 1023, 85476]), 'os-1024-small': (1023, 4034777514601100527, [0, 0, 0, 0], [1023, 1023, 1023, 1, 1022, 67782, 1, 1023, 1, 1, 0, 3006]), 'os-1024-wide': (2176, 12990985706084656385, [1, 1024, 874, 4], [1, 1024, 1, 1, 0, 4911, 1, 2176, 878, 3, 875, 77732]), 'os-1024-wide-costed-allvar': (2176, 12990985706084656385, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4911, 877, 2176, 878, 3, 875, 77732]), 'os-1024-wide-folded': (2177, 13054364074196406763, [1, 1024, 874, 5], [1, 1024, 1, 1, 0, 4911, 1, 2177, 879, 4, 875, 77773]), 'os-1024-wide-repeated': (0, 14695981039346656037, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4911, 1024, 6422528, 7168, 7168, 0, 20404224]), 'os-1024-wide-swapped': (2176, 12990985706084656385, [1, 1024, 874, 4], [1, 2176, 878, 3, 875, 77732, 1, 1024, 1, 1, 0, 4911]), 'os-1024-wide-variable': (2176, 12990985706084656385, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4911, 877, 2176, 878, 3, 875, 77732]), 'os-1024-wide-wal': (2177, 13054364074196406763, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4911, 1024, 2177, 878, 3, 875, 77732]), 'os-1025-wide': (2177, 15408488089550894031, [1, 1025, 875, 4], [1, 1025, 2, 2, 0, 4916, 1, 2177, 879, 3, 876, 77807]), 'so-1023-wide': (2175, 13925391077537757161, [0, 0, 0, 0], [1, 1023, 1, 1, 0, 4904, 876, 2175, 877, 3, 874, 77620]), 'so-1024-equal': (1024, 10974641052425169323, [1, 1024, 1022, 2], [1, 1024, 1, 1, 0, 4065, 1, 1024, 1024, 1, 1023, 85476]), 'so-1024-small': (1023, 4034777514601100527, [0, 0, 0, 0], [1023, 1023, 1023, 1, 1022, 67785, 1, 1023, 1, 1, 0, 3006]), 'so-1024-wide': (2176, 12990985706084656385, [1, 1024, 874, 4], [1, 1024, 1, 1, 0, 4909, 1, 2176, 878, 3, 875, 77734]), 'so-1024-wide-costed-allvar': (2176, 12990985706084656385, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4907, 877, 2176, 878, 3, 875, 77734]), 'so-1024-wide-folded': (2177, 13054364074196406763, [1, 1024, 874, 5], [1, 1024, 1, 1, 0, 4909, 1, 2177, 879, 4, 875, 77775]), 'so-1024-wide-repeated': (0, 14695981039346656037, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4909, 1024, 6422528, 7168, 7168, 0, 19204096]), 'so-1024-wide-swapped': (2176, 12990985706084656385, [1, 1024, 874, 4], [1, 2176, 878, 3, 875, 77734, 1, 1024, 1, 1, 0, 4909]), 'so-1024-wide-variable': (2176, 12990985706084656385, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4909, 877, 2176, 878, 3, 875, 77734]), 'so-1024-wide-wal': (2177, 13054364074196406763, [0, 0, 0, 0], [1, 1024, 1, 1, 0, 4909, 1024, 2177, 878, 3, 875, 77734]), 'so-1025-wide': (2177, 15408488089550894031, [1, 1025, 875, 4], [1, 1025, 2, 2, 0, 4914, 1, 2177, 879, 3, 876, 77809])}
def positive_tokens(text):
    assert re.fullmatch(r'(?:0|[1-9][0-9]*)(?: (?:0|[1-9][0-9]*))*',text)
    return list(map(int,text.split()))
def decode_histogram(text,bits,distinct,count,expected_sum):
    assert 0<bits<=4*1024*1024 and 0<distinct<=count and 0<expected_sum<MAX
    raw=base64.b64decode(text,validate=True)
    assert base64.b64encode(raw).decode()==text and len(raw)==(bits+7)//8
    assert bits%8==0 or raw[-1]&((1<<(8-bits%8))-1)==0
    at=0
    def next_bit():
        nonlocal at
        assert at<bits
        v=(raw[at//8]>>(7-at%8))&1;at+=1
        return v
    def gamma():
        z=0
        while not next_bit():
            z+=1;assert z<=63
        x=1
        for _ in range(z):x=x*2+next_bit()
        return x
    n=total=prior=0;quantiles={}
    ranks={k:(count*k+99)//100 for k in (50,95,99)}
    for _ in range(distinct):
        prior+=gamma();freq=gamma()
        assert prior<MAX and 0<freq<=count-n
        n+=freq;total+=prior*freq
        for k,rank in ranks.items():
            if k not in quantiles and n>=rank:quantiles[k]=prior
    assert at==bits and n==count and total==expected_sum and len(quantiles)==3
    return quantiles
def parse(raw,cohort):
    assert cohort in COHORTS and isinstance(raw,bytes) and len(raw)<CAP and raw.endswith(b'\n')
    lines=raw.decode('ascii').splitlines()
    plan=COHORTS[cohort]
    assert lines[:2]==['B1_WORKLOAD_READY_V1','PHYSICAL_V1A_BENCH_V1 '+cohort]
    assert len(lines)==3+2*len(plan) and lines[-1]==f'END {len(plan)} {sum(n for _,n in plan)}'
    output={}
    for i,(label,count) in enumerate(plan):
        h=lines[2+i*2];prefix='CLASS '+label+' ';assert h.startswith(prefix)
        v=positive_tokens(h[len(prefix):]);assert len(v)>=15
        n,rows,rhash,requested,strategy,workers,api,wall,distinct,bits=v[:10]
        stages=v[10:14];np=v[14]
        assert np in (0,6,12) and len(v)>15+np
        probe=v[15:15+np];na=v[15+np];parallel=v[16+np:]
        assert na==len(parallel)==np//6*7
        assert n==count and 0<=rhash<2**64 and 0<api<=wall<MAX
        if label in FOCUSED:
            a,b,c,d=FOCUSED[label];assert (rows,rhash,stages,probe)==(a,b,c,d)
            assert requested==1 and strategy==4 and workers==1 and not any(parallel)
        else:
            assert (rows,rhash)==model(label) and stages==[0]*4
            if label.startswith('eager-parallel'):
                assert requested==workers==4 and strategy==(3 if label.endswith('scan') else 7)
            else:
                assert requested==1 and workers<=1 and strategy in range(9)
        encoded=lines[3+i*2];assert encoded.startswith('B64 ')
        quant=decode_histogram(encoded[4:],bits,distinct,count,api)
        output[label]={'count':count,'rows':rows,'hash':rhash,'requested_workers':requested,'actual_preclock_workers':workers,
                       'preclock_strategy':strategy,'stages':stages,'probe':probe,'parallel':parallel,
                       'api_ns':api,'wall_ns':wall,'distinct':distinct,'p50_ns':quant[50],'p95_ns':quant[95],'p99_ns':quant[99],
                       'adequate':api>=100_000_000 and wall>=100_000_000}
    return output
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('cohort',choices=sorted(COHORTS));p.add_argument('raw',type=Path);a=p.parse_args()
    print(json.dumps(parse(a.raw.read_bytes(),a.cohort),sort_keys=True))
