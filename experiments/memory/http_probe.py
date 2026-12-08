"""Measure the released HTTP wrapper and compare its returned paths to pinned native signatures."""
import json
import math
from pathlib import Path
from subprocess import Popen, DEVNULL
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen

binary, dataset, signatures = map(Path,sys.argv[1:4])
worker = Path(sys.argv[4]).resolve() if len(sys.argv)>4 else None
rows = [line.split('\t') for line in signatures.read_text().splitlines()]
worker_flags = ["--memory-explorer", str(worker), "--memory-explorer-predicate", "urn:snap:patent:cites"] if worker else []
launch=time.perf_counter()
with Popen([sys.executable,'-u','-m','triplebit_http.server',str(dataset),'--dataset',
            '--binary',str(binary.resolve()),'--port','0',*worker_flags],stdout=-1,stderr=DEVNULL,text=True) as server:
    url=server.stdout.readline().strip().split()[-1]
    if not url.startswith('http://127.0.0.1:'):
        raise RuntimeError('Expected loopback service, got '+url)
    vals=[]
    version=None
    ready_ms=None
    try:
        if worker:
            a,b,hops,*_=rows[0]
            test_args=dict(source=a,target=b,predicate='<urn:snap:patent:cites>',max_hops=hops,max_edges=1000)
            while time.perf_counter()-launch<40:
                with urlopen(url+'/v1/shortest-path?'+urlencode(test_args),timeout=20) as warm:
                    warm.read()
                    if warm.headers.get("X-TripleBit-Exploration-Backend")=="memory":
                        ready_ms=(time.perf_counter()-launch)*1000
                        break
                time.sleep(.05)
            assert ready_ms is not None, "resident worker never became ready"
        for rep in range(3):
            for src,dst,hops,status,examined,length,*edges in rows:
                args=dict(source=src,target=dst,predicate='<urn:snap:patent:cites>',max_hops=hops,max_edges=1000)
                if version:args['version']=version
                start=time.perf_counter_ns()
                with urlopen(url+'/v1/shortest-path?'+urlencode(args),timeout=20) as response:
                    payload=json.load(response)
                    expected_backend="memory" if worker else "disk"
                    assert response.headers.get("X-TripleBit-Exploration-Backend")==expected_backend
                elapsed=(time.perf_counter_ns()-start)/1e6
                assert payload['status']==['found','unreachable','edge_limit','hop_limit'][int(status)],payload
                assert payload['examined_edges']==int(examined)
                assert len(payload['edges'])==int(length)
                for i,edge in enumerate(payload['edges']):
                    _,sub,pred,obj,adj,_=edges[i*6:i*6+6]
                    assert [edge['subject'],edge['predicate'],edge['object'],edge['neighbor']]==[sub,pred,obj,adj],edge
                assert not version or payload['version']==version
                version=payload['version']
                if rep:vals.append(elapsed)
    finally:
        server.terminate()
vals.sort()
def percentile(p):
    return vals[math.ceil(len(vals)*p)-1]
label="resident_http" if worker else "current_http"
print(f'{label} cases={len(rows)} samples={len(vals)} version={version} '
      f'p50_ms={percentile(.50):.6f} p95_ms={percentile(.95):.6f} p99_ms={percentile(.99):.6f}'
      +(f' warm_ready_ms={ready_ms:.3f}' if worker else ''))
