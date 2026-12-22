import hashlib,json,os,statistics,subprocess,sys,tempfile,time,shutil
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'tests'))
from benchmark_managed_http_mix import HOT,EMPTY,VALUE,edits,graph_update,ledger_entry,point,native
from benchmark_managed_maintenance import exact_quads,inventory
baseline,candidate=map(Path,sys.argv[1:3])
points=[point(i) for i in range(65536)]
BATCH=8; N=64
def percentile(a,p): return round(sorted(a)[max(0,(len(a)*p+99)//100-1)]/1e6,4)
def proc_cpu(pid):
    a=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
    return (int(a[11])+int(a[12]))/os.sysconf('SC_CLK_TCK')
def call(p,op,payload):
    start=time.perf_counter_ns()
    p.stdin.write(op+b' '+str(len(payload)).encode()+b'\n'+payload);p.stdin.flush()
    header=p.stdout.readline().split()
    if len(header)!=6 or header[0]!=b'OK':
        raise RuntimeError((header,p.stdout.read(int(header[-1])) if header and header[-1].isdigit() else b''))
    body=p.stdout.read(int(header[-1])); elapsed=time.perf_counter_ns()-start
    return header,body,elapsed
with tempfile.TemporaryDirectory(prefix='native-small-cost-') as t:
    root=Path(t); seed=root/'seed'
    native(baseline,'dataset-create',seed)
    native(baseline,'dataset-update',seed,'-',data=(f'CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; '+graph_update('INSERT',points+edits(BATCH,0))).encode())
    native(baseline,'dataset-checkpoint',seed,'--memory-mib','64')
    start=inventory(baseline,seed); exact_quads(baseline,seed,points+edits(BATCH,0))
    seed_manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in seed.iterdir() if p.is_file()}
    for mode in ('depth8','accumulating'):
        rec=[]
        for j,label in enumerate(('baseline','candidate','candidate','baseline','candidate','baseline','baseline','candidate')):
            b=baseline if label=='baseline' else candidate
            target=root/f'{mode}-{j}';shutil.copytree(seed,target)
            assert inventory(b,target)==start
            p=subprocess.Popen([str(b),'dataset-protocol-worker',str(target),'--bounded-data-writes','--coordinate-writes','--write-receipts','--memory-mib','64','--graph-memory-mib','64','--timeout-ms','15000'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            reads=[];writes=[];cpu_read=cpu_write=0.0;cpu_start=proc_cpu(p.pid)
            try:
                for epoch in range(1,N+1):
                    data=(graph_update('DELETE',edits(BATCH,epoch-1))+'; '+graph_update('INSERT',edits(BATCH,epoch)+[ledger_entry(epoch)])).encode()
                    digest=hashlib.sha256(b'TripleBit direct managed SPARQL update v1\x00'+data).hexdigest()
                    before=proc_cpu(p.pid)
                    h,body,elapsed=call(p,b'R',(f'{epoch:032x}'+digest).encode()+data)
                    cpu_write+=proc_cpu(p.pid)-before
                    assert h[1]==b'-' and not body,(h,body);writes.append(elapsed)
                    idx=epoch*997%len(points)
                    query=(f'SELECT ?v ?first ?last {{ GRAPH {HOT} {{ <urn:mix:point:{idx}> {VALUE} ?v . <urn:mix:epoch:0> {VALUE} ?first . <urn:mix:epoch:{BATCH-1}> {VALUE} ?last . }} }}').encode()
                    before=proc_cpu(p.pid)
                    h,body,elapsed=call(p,b'Q',query)
                    cpu_read+=proc_cpu(p.pid)-before
                    assert body.decode().splitlines()==['?v\t?first\t?last',f'<urn:mix:value:{idx}>\t<urn:mix:commit:{epoch}>\t<urn:mix:commit:{epoch}>'],(h,body)
                    reads.append(elapsed)
                    if mode=='depth8' and epoch%8==0:
                        native(baseline,'dataset-checkpoint',target,'--wal-only','--min-wal-segments','8','--memory-mib','64')
                cpu_total=proc_cpu(p.pid)-cpu_start
            finally:
                p.stdin.close()
                assert p.wait(timeout=10)==0
            proof=exact_quads(b,target,points+edits(BATCH,N)+[ledger_entry(i) for i in range(1,N+1)])
            for i in range(1,N+1):
                receipt=json.loads(native(b,'dataset-write-receipt',target,f'{i:032x}'))
                assert receipt['inserted']==9 and receipt['deleted']==8
            health=json.loads(native(b,'dataset-health',target))
            assert native(b,'dataset-verify',target)==b'verified\t3 graphs\n'
            assert {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in seed.iterdir() if p.is_file()}==seed_manifest
            r=dict(mode=mode,label=label,run=j,receipt_count=N,proof=proof,depth=health['wal_segments'],read_p50_ms=percentile(reads,50),read_p95_ms=percentile(reads,95),write_p50_ms=percentile(writes,50),write_p95_ms=percentile(writes,95),read_cpu_s=round(cpu_read,3),write_cpu_s=round(cpu_write,3),total_cpu_s=round(cpu_total,3))
            print(json.dumps(r),flush=True);rec.append(r);shutil.rmtree(target)
        assert len({r['proof']['sorted_rdf_sha256'] for r in rec})==1
        print(json.dumps(dict(summary=mode,median={m:{key:statistics.median(r[key] for r in rec if r['label']==m) for key in ('read_p50_ms','read_p95_ms','write_p50_ms','write_p95_ms','read_cpu_s','write_cpu_s','total_cpu_s')} for m in ('baseline','candidate')})),flush=True)
