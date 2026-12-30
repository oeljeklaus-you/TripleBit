"""Pure exact native output parser; never admits a benchmark or runs any binary."""
import hashlib,math,re
READY=b'B1_WORKLOAD_READY_V1\n'
OUTPUT_MAX=1048576
DEADLINE_NS=180*10**9
SEED='ee89c4345e19609c042518ba8ae3754e6de5cb7fc9f558a8ccd8896c80cf1c04'
WARM='9dee754febfc2bef080ad787dce9862b712a15506287377e17ea5af4169cda04'
FINAL='d0dc1527b22f91a886f98c166d1dde5f6829dfca67ccf6c22d5707036b702213'
def need(b,reason):
    if not b:raise ValueError(reason)
def number(x,maxv=2**63-1):
    need(type(x) is str and len(x)<=19 and re.fullmatch(r'0|[1-9][0-9]*',x) is not None,"canonical unsigned integer")
    n=int(x);need(n<=maxv,"bounded value");return n
def verify_receipts(stdout,stderr):
    need(type(stdout) is bytes and type(stderr) is bytes and not stderr and stdout.startswith(READY) and len(stdout)+len(stderr)<=OUTPUT_MAX and stdout.endswith(b'\n') and b'\r' not in stdout and b'\0' not in stdout,"exact marker, bounded complete stdout, no stderr")
    body=stdout[len(READY):];lines=body.decode('ascii').splitlines()
    need(len(lines)==517 and lines[0]=='ACCOUNT 1 512 512 512 512 1',"single-graph/single-writer exact accounting")
    need(lines[1]==f'SEED 16 8192 0 {SEED}' and lines[2]==f'WARM 16 16 16 {WARM}',"exact seed/warm receipts and RDF")
    a=lines[3].split(' ')
    need(len(a)==8 and a[:2]==['LANE','0'] and a[6:]==['544',FINAL],"exact final graph revision and RDF")
    epoch=tuple(number(x,2**32-1) for x in a[2:6]);need(any(epoch),"nonzero graph epoch")
    lat=[]
    for k,row in enumerate(lines[4:516]):
        a=row.split(' ')
        need(len(a)==7 and a[0]=='EVENT' and [number(x) for x in a[1:6]]==[k,32+k,33+k,1,1],"exact measured sequence/revision/delete/insert")
        elapsed=number(a[6]);need(elapsed>0,"positive API latency");lat.append(elapsed)
    a=lines[516].split(' ');need(len(a)==2 and a[0]=='PASS',"exact single terminal")
    wall=number(a[1]);need(0<wall<DEADLINE_NS and sum(lat)<=wall,"single-writer API sum within wall")
    ordered=sorted(lat);stats={f'p{p}_ns':ordered[math.ceil(p/100*len(ordered))-1] for p in (50,95,99)}
    return {'verified':True,'workers':1,'graphs':1,'validated':512,'triple_edits':1024,'epoch':epoch,'final_revision':544,'seed_bag_sha256':SEED,'warm_bag_sha256':WARM,'final_bag_sha256':FINAL,'api_ns':stats,'wall_ns':wall,'commits_per_second':512e9/wall,'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'body_sha256':hashlib.sha256(body).hexdigest()}
def summary(arms):
    need(type(arms) is list and len(arms)==4 and [x['mode'] for x in arms]==['off','on','on','off'] and [x['index'] for x in arms]==list(range(4)),"exact sequential ABBA")
    # These are only inputs obtained by outer controller real observed readback.
    need(all(x['actual_normal_return'] is True and x['result']['verified'] is True and x['result']['workers']==x['result']['graphs']==1 and x['result']['validated']==512 and x['result']['triple_edits']==1024 and x['result']['final_revision']==544 and x['result']['final_bag_sha256']==FINAL and 0<x['peak_aggregate_rss']<=1073741824 for x in arms),"all exact workload and resource receipts")
    epochs=[tuple(x['result']['epoch']) for x in arms];need(len(set(epochs))==4 and all(any(x) for x in epochs),"four fresh distinct epochs")
    pairs=[]
    for off,on in ((arms[0],arms[1]),(arms[3],arms[2])):
        o,n=off['result'],on['result']
        pairs.append({'off_arm':off['index'],'on_arm':on['index'],'throughput_on_over_off':n['commits_per_second']/o['commits_per_second'],'p50_on_over_off':n['api_ns']['p50_ns']/o['api_ns']['p50_ns'],'p95_on_over_off':n['api_ns']['p95_ns']/o['api_ns']['p95_ns'],'p99_on_over_off':n['api_ns']['p99_ns']/o['api_ns']['p99_ns'],'aggregate_rss_on_over_off':on['peak_aggregate_rss']/off['peak_aggregate_rss']})
    return {'kind':'p1-n1-fixed512-abba-v1','scope':'one private graph, one writer, existing-IRI object swaps, frozen dictionary ON both arms; volatile engine only; no same-graph multiwriter, HTTP, durable or read throughput claim','arms':arms,'pairs':pairs}
