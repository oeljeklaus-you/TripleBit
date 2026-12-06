"""Run from the prepared S4 local-bench directory with the source checkout as argv[1]."""
import hashlib,json,statistics,time,sys,math
from pathlib import Path
from threading import Thread
from urllib.request import Request,urlopen
import numpy as np
base=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(base/'python'))
from triplebit_http.server import Endpoint
root=Path.cwd()
topic='43'
topics=json.loads(Path('../corpus/topics.json').read_text())
filters=json.loads(Path('../corpus/filter.json').read_text())
ids=[json.loads(s) for s in (root/'doc-id-map.jsonl').open()]
relevant=set(filters['relevant'])
eligible=set(filters['eligible'])
i=(root/'query-order.txt').read_text().split().index(topic)
vector=[float(x) for x in np.load('../embeddings/queries.npy',mmap_mode='r')[i]]
selection=root/'eligible-filter-evidence.rq'
selection.write_text('SELECT ?resource { ?resource <urn:tb:s4:eligible> <urn:tb:s4:bottled> }\n')
samples=[]
before=hashlib.sha256((root/'dataset'/'HEAD').read_bytes()).hexdigest()
with Endpoint(base/'build/triplebit',root/'dataset',dataset=True,workers=1,
              evidence_indexes=[("-",root/'corpus.tbtext',root/'corpus.tbvec')],
              evidence_filters=[("-","bottled",selection)],timeout_ms=12000) as s:
    thread=Thread(target=s.serve_forever)
    thread.start()
    try:
      url=f'http://127.0.0.1:{s.server_port}/v1/retrieve'
      for repeat in range(7):
        for mode in ('lexical','vector','hybrid'):
          p={'graph':None,'filter':'bottled','limit':10,'candidates':32}
          if mode!='vector':p['text']=topics[topic]['query']
          if mode!='lexical':p['vector']=vector
          start=time.perf_counter()
          with urlopen(Request(url,data=json.dumps(p).encode(),headers={'Content-Type':'application/json'}),timeout=14) as r:
           data=r.read(); elapsed=(time.perf_counter()-start)*1000
          obj=json.loads(data)
          assert obj['graph'] is None
          h=obj['hits']; names=[ids[int(x['resource'].removeprefix('<urn:tb:s4:d').removesuffix('>'))] for x in h]
          assert len(h)==10 and set(names)<=eligible
          assert all(z['source']['state']=='missing' for z in h)
          samples.append(dict(repeat=repeat,mode=mode,result_ids=names,bytes=len(data),ms=elapsed,
                              version=obj['version'],judged=sum(x in relevant for x in names)))
    finally:
      s.shutdown(); thread.join()
assert hashlib.sha256((root/'dataset'/'HEAD').read_bytes()).hexdigest()==before
out=[]
for mode in ('lexical','vector','hybrid'):
    r=[s for s in samples if s['mode']==mode and s['repeat']>0]; assert len(r)==6
    assert all(v['result_ids']==r[0]['result_ids'] and v['version']==r[0]['version'] for v in r)
    times=sorted(z['ms'] for z in r)
    out.append(dict(mode=mode,n=len(r),wait_ms_p50=statistics.median(times),wait_ms_p95=times[math.ceil(.95*len(times))-1],
                    response_bytes=r[0]['bytes'],relevant=r[0]['judged'],eligible_relevant=len(relevant)))
Path('evidence-http-100k.json').write_text(json.dumps(dict(summary=out,samples=samples),indent=2)+'\n')
print(json.dumps(out))
