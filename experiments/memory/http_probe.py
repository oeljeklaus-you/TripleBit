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
rows = [line.split('\t') for line in signatures.read_text().splitlines()]
with Popen([sys.executable,'-u','-m','triplebit_http.server',str(dataset),'--dataset',
            '--binary',str(binary.resolve()),'--port','0'],stdout=-1,stderr=DEVNULL,text=True) as server:
    url=server.stdout.readline().strip().split()[-1]
    if not url.startswith('http://127.0.0.1:'):
        raise RuntimeError('Expected loopback service, got '+url)
    vals=[]
    version=None
    try:
        for rep in range(3):
            for src,dst,hops,status,examined,length,*edges in rows:
                args=dict(source=src,target=dst,predicate='<urn:snap:patent:cites>',max_hops=hops,max_edges=1000)
                if version:args['version']=version
                start=time.perf_counter_ns()
                with urlopen(url+'/v1/shortest-path?'+urlencode(args),timeout=20) as response:
                    payload=json.load(response)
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
print(f'current_http cases={len(rows)} samples={len(vals)} version={version} p95_ms={vals[math.ceil(len(vals)*.95)-1]:.6f}')
