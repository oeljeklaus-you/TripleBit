"""Validation-only adaptive merge correctness; no timing claim."""
import sys,tempfile,json,subprocess,hashlib,time
from pathlib import Path
from collections import Counter
from protocol import Session

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def iri(x):return '<urn:'+x+'>'
S,O=iri('s'),iri('o')
def fixture(ns=64,no=64,offset=0,packed=False):
    ordered=[];seen=set()
    def add(s,p,o):
        r=(s,p,o)
        if r not in seen:ordered.append(r);seen.add(r)
    for i in range(max(ns,offset+no)):
        add(iri('dummy:s'),iri(f'p:{i:05}'),iri('dummy:o'))
        if not packed:
            add(iri(f'f1s:{i:05}'),iri(f'f1p:{i:05}'),iri(f'f1o:{i:05}'))
            add(iri(f'f2s:{i:05}'),iri(f'f2p:{i:05}'),iri(f'f2o:{i:05}'))
    for i in range(ns):
        add(S,iri(f'p:{i:05}'),iri(f'out:{i:05}'))
        if i%3==0:add(S,iri(f'p:{i:05}'),iri('extra:o'))
    for i in range(offset,offset+no):
        add(iri(f'in:{i:05}'),iri(f'p:{i:05}'),O)
        if i%3==1:add(iri('extra:s'),iri(f'p:{i:05}'),O)
        if i<ns and i%2==0:add(S,iri(f'p:{i:05}'),O)
    return ordered
def nt(rows):return " ".join(" ".join(r)+" ." for r in rows)
def insert(rows):return 'INSERT DATA { '+nt(rows)+' }'
def delete(rows):return 'DELETE DATA { '+nt(rows)+' }'
def oracle(rows,pairs):
    return Counter((s,o,p) for bs,bo in pairs for s,p,o in rows if (s,o)==(bs,bo))
def bag(raw,cols):
    lines=raw.decode('ascii').splitlines()
    need(lines and lines[0]=='\t'.join('?'+x for x in cols),'TSV shape')
    parsed=[tuple(x.split('\t')) for x in lines[1:]]
    need(all(len(x)==len(cols) for x in parsed),'TSV width')
    return Counter(parsed)
def cases(rows):
    pairs=[(S,O),(S,O),(iri('dummy:s'),iri('dummy:o')),
           (iri('extra:s'),O),(S,iri('extra:o')),(O,S),
           (iri('missing:s'),O)]
    values=' '.join('('+s+' '+o+')' for s,o in pairs)
    q='SELECT ?s ?o ?p WHERE { VALUES (?s ?o) { '+values+' } ?s ?p ?o }'
    yield q,('s','o','p'),oracle(rows,pairs)
    for s,o in pairs:
        q=f'SELECT ?p WHERE {{ {s} ?p {o} }}'
        yield q,('p',),Counter((p,) for a,p,b in rows if a==s and b==o)
    q='SELECT ?p ?o WHERE { '+S+' ?p ?o }'
    yield q,('p','o'),Counter((p,o) for s,p,o in rows if s==S)
    q='SELECT ?s ?p WHERE { ?s ?p '+O+' }'
    yield q,('s','p'),Counter((s,p) for s,p,o in rows if o==O)
    q='SELECT ?s ?o WHERE { ?s '+iri('p:00000')+' ?o }'
    yield q,('s','o'),Counter((s,o) for s,p,o in rows if p==iri('p:00000'))
def verify_queries(query,rows):
    n=0
    for q,cols,expected in cases(rows):
        got=query(q);need(bag(got,cols)==expected,'exact RDF bag: '+q);n+=1
    return n
def mutated(rows):
    removed=(S,iri('p:00000'),O);added=(S,iri('p:00001'),O)
    need(removed in rows and added not in rows,'fixture edits')
    return removed,added,(set(rows)-{removed})|{added}
def volatile(binary,root):
    variants=[('threshold-minus',31,64,0,False),('threshold',32,32,0,False),
              ('ratio-boundary',32,128,0,False),('skew',32,129,0,False),
              ('reverse-side',128,32,0,False),('balanced',64,64,0,False),
              ('disjoint',64,64,64,False),('packed',64,64,0,True)]
    checks=0
    for label,ns,no,offset,packed in variants:
        ordered=fixture(ns,no,offset,packed);rows=set(ordered)
        with Session(binary,root/label) as s:
            s.update(insert(ordered),1,len(rows),0)
            q=lambda text:s.send('Q',text,s.version,media='text/tab-separated-values')
            checks+=verify_queries(q,rows)
            # Repeated insertion is no-op; revision and exact result bag stable.
            s.update(insert([ordered[0]]),1,0,0)
            checks+=verify_queries(q,rows)
            if label=='balanced':
                removed,added,new=mutated(rows)
                s.update(delete([removed])+'; '+insert([added]),2,1,1)
                checks+=verify_queries(q,new);s.exact(new,2)
    print(json.dumps({'adaptive_volatile_exact_query_groups':checks,'fixtures':len(variants)}),flush=True)
def durable(off,on,root):
    deadline=time.monotonic()+160
    ordered=fixture();rows=set(ordered);removed,added,new=mutated(rows)
    def run(binary,db,verb,*args,data=None,expected_stderr=''):
        remaining=deadline-time.monotonic();need(remaining>0,'durable wall limit')
        r=subprocess.run([str(binary),verb,str(db),*args],input=data,capture_output=True,timeout=min(30,remaining))
        need(r.returncode==0 and r.stderr.decode()==expected_stderr and len(r.stdout)<=8*1024*1024,'durable exit/stderr: '+verb+' '+repr(r.stderr[:1000]))
        return r.stdout
    def info(binary,db):return json.loads(run(binary,db,'dataset-info','--with-version'))
    def verify(binary,db,expected,segments):
        state=info(binary,db);version=state['version']
        need(isinstance(version,str) and version and len(state['graphs'])==1 and state['graphs'][0]['graph'] is None and state['graphs'][0]['triples']==len(expected),'durable graph identity')
        wal=state['graphs'][0]['wal_segments'];need(wal==0 if segments==0 else wal>0,'actual WAL stage')
        for opts in ((),('--graph-memory-mib','1')):
            q=lambda text:run(binary,db,'dataset-query','-','--format','tsv','--expect-version',version,*opts,data=text.encode())
            verify_queries(q,expected)
        need(info(binary,db)==state,'read-only state unchanged')
        export=run(binary,db,'dataset-export','nquads','--expect-version',version).decode().splitlines()
        need(len(export)==len(expected) and set(export)=={' '.join(r)+' .' for r in expected},'exact durable RDF')
        return state
    for i,(writer,reader) in enumerate(((off,on),(on,off))):
        db=root/f'pair{i}'
        need(run(writer,db,'dataset-create')==b'','create')
        need(run(writer,db,'dataset-update','-',data=insert(ordered).encode(),expected_stderr=f'deleted 0, inserted {len(rows)} triples\n')==b'','seed')
        need(run(writer,db,'dataset-checkpoint','--memory-mib','64')==b'checkpointed\t1 graphs\n','initial checkpoint')
        before=verify(writer,db,rows,0);need(verify(reader,db,rows,0)==before,'cross checkpoint read')
        need(run(reader,db,'dataset-update','-','--expect-version',before['version'],data=insert([ordered[0]]).encode(),expected_stderr='deleted 0, inserted 0 triples\n')==b'','no-op receipt')
        need(verify(writer,db,rows,0)==before,'no-op changed version/WAL')
        need(run(reader,db,'dataset-update','-','--expect-version',before['version'],data=(delete([removed])+'; '+insert([added])).encode(),expected_stderr='deleted 1, inserted 1 triples\n')==b'','WAL change receipt')
        after=verify(reader,db,new,1);need(after['version']!=before['version'] and verify(writer,db,new,1)==after,'cross WAL read')
        need(run(writer,db,'dataset-checkpoint','--expect-version',after['version'],'--memory-mib','64')==b'checkpointed\t1 graphs\n','post edit checkpoint')
        terminal=verify(reader,db,new,0);need(verify(writer,db,new,0)==terminal,'cross post checkpoint read')
    print('PASS adaptive eager/disk/WAL two-way exact mixed-bindings/no-op',flush=True)
def main():
    need(len(sys.argv) in (2,3),'usage: adaptive_protocol.py off [on]')
    binaries=[Path(p).resolve(strict=True) for p in sys.argv[1:]]
    with tempfile.TemporaryDirectory(prefix='tb-adaptive-check-') as d:
        root=Path(d)
        if len(binaries)==1:volatile(binaries[0],root)
        else:durable(*binaries,root)
if __name__=='__main__':main()
