"""Exact paired synthetic correctness output receiver. No native execution or timing."""
import re
CAP=16384
END='Exact pair replay: counters, repeated probes, WAL, CRC, cancellation and checkpoint passed'
def need(x,m):
    if not x:raise ValueError(m)
def uint(s):
    need(re.fullmatch(r'0|[1-9][0-9]{0,8}',s) is not None,'exact bounded unsigned integer')
    return int(s)
def parse(raw,legacy):
    need(type(raw) is bytes and 0<len(raw)<=CAP and type(legacy) is bool,'bounded exact raw focused receipt')
    lines=raw.decode('ascii','strict').splitlines()
    need(raw==('\n'.join(lines)+'\n').encode('ascii') and len(lines)==37 and lines[-1]==END,'exact complete native scope lines')
    want_tiny=6 if legacy else 4
    need(lines[:2]==['tiny eager '+str(want_tiny),'tiny disk '+str(want_tiny)],'distinct single-row physical decode witness')
    cursors=[]
    at=2
    for tag,n in [('SO',4096),('OS',6144)]:
        cases=[('broad-so','SO',n),('broad-os','OS',n),('subject','SO',2 if tag=='SO' else 3),('object','OS',2)]
        cases += [('hit'+str(i),tag,1) for i in range(8)]+[('miss',tag,0)]
        for label,direction,rows in cases:
            fields=lines[at].split(' ');at+=1
            need(len(fields)==8 and fields[:3]==['cursor',tag+'-'+label,direction],'exact cursor class/order/direction')
            observed,opens,chunks,decoded,extra=map(uint,fields[3:])
            need(observed==rows and opens==1 and 0<=chunks<=n//1024 and decoded<=1_048_576,'exact resident cursor row/open/chunk/byte bounds')
            if label.startswith('broad'):
                need(chunks==n//1024 and 2*rows<=decoded<=10*rows,'exact full resident scan geometry')
            else:need(chunks>0 and decoded>0,'finite reached candidate chunks and positive independent decode')
            need(1<=extra<=80 if label.startswith('hit') else extra==0,'exact independent restart-prefix plus hit byte domain')
            cursors.append({'id':tag+'-'+label,'direction':direction,'rows':rows,'opens':opens,'chunks':chunks,'decoded_bytes':decoded,'extra':extra})
    wal=[]
    for view in ('disk','eager'):
        for change,truth in [('deleted',0),('inserted',1)]:
            for direction in ('SO','OS'):
                fields=lines[at].split(' ');at+=1
                label='WAL-'+view+'-'+direction+'-'+change
                need(len(fields)==11 and fields[:2]==['wal',label],'exact WAL class order')
                output,so,os,opens,rows,chunks,decoded,reads,hits=map(uint,fields[2:])
                need(output==truth and opens==1 and rows==truth and chunks<=6 and decoded<=1_048_576 and reads<=6 and hits<=6,'exact WAL semantic and bounded scan counters')
                if view=='disk' and direction=='OS':
                    need(so==0 and os>0 and chunks>0 and reads+hits>0,'reached actual reversed base WAL probe')
                if view=='eager':need(reads==hits==0,'no disk work on eager replay')
                wal.append({'id':label,'output':output,'so':so,'os':os,'opens':opens,'rows':rows,'chunks':chunks,'decoded_bytes':decoded,'disk_reads':reads,'disk_hits':hits})
    need(at==len(lines)-1,'complete exact receipt')
    return {'tiny':want_tiny,'cursors':cursors,'wal':wal}
def verify(control_raw,legacy_raw):
    c=parse(control_raw,False);l=parse(legacy_raw,True)
    for a,b in zip(c['cursors'],l['cursors']):
        need({k:v for k,v in a.items() if k!='decoded_bytes'}=={k:v for k,v in b.items() if k!='decoded_bytes'},'same exact resident logical counters and independent replay size')
        need(b['decoded_bytes']-a['decoded_bytes']==a['extra'],'exact positive both-bound extra decode, zero for other cases')
    for a,b in zip(c['wal'],l['wal']):
        need({k:v for k,v in a.items() if k!='decoded_bytes'}=={k:v for k,v in b.items() if k!='decoded_bytes'},'same exact WAL logical and physical non-byte counters')
        delta=b['decoded_bytes']-a['decoded_bytes']
        wants_extra=a['id'].startswith('WAL-disk-') and a['id'].endswith('-deleted') or a['id'].startswith('WAL-eager-') and a['id'].endswith('-inserted')
        need(1<=delta<=80 if wants_extra else delta==0,'positive replay only for base verified hit (even if suppressed), exact miss unchanged')
    return {'kind':'legacy-scan-focused-correctness-only-v1','resident_cases':26,'wal_cases':8,'tiny_cases':2,'exact_pair_replay_extra_bytes':sum(v['extra'] for v in c['cursors']),'reversed_overlay_checked':True,'native_timing':False,'performance_claim':False,'control':c,'legacy':l}
