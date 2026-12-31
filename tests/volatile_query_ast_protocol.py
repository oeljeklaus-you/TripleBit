"""Synthetic private volatile memory-session exact framed regression only.
No benchmark, no HTTP/managed protocol, no actual execution in source review.
Invocation planned: <binary> off|on|diag."""
import os,pathlib,re,subprocess,sys,tempfile
MIB=1<<20
Q='SELECT ?s WHERE { ?s <urn:p> <urn:o> }'
Q2=Q+' '
QO=Q+' ORDER BY ?s'
QL=Q+' #'+('x'*1100)+'\n'
QA='ASK WHERE { <urn:s> <urn:p> <urn:o> }'
QF='SELECT ?s WHERE { ?s <urn:p> <urn:o> . FILTER (?s = <urn:s>) }'
QD='SELECT DISTINCT ?s WHERE { ?s <urn:p> <urn:o> }'
QG='SELECT ?s FROM <urn:g> WHERE { ?s <urn:p> <urn:o> }'
BAD='SELECT WHERE {'
INSERT='INSERT DATA { <urn:s> <urn:p> <urn:o> . }'
DELETE='DELETE DATA { <urn:s> <urn:p> <urn:o> . }'
EMPTY=b'?s\n'
ROW=b'?s\n<urn:s>\n'
TSV='text/tab-separated-values'
ASK='application/sparql-results+json'
JSON='application/json'
def update(ver,kind,result,ok=True):
    return ('U',kind,ver,ok,JSON if ok else 'REQUEST',result,False)
def query(q,ver,result,admit,media=TSV,ok=True):
    return ('Q',q,ver,ok,media,result,admit)
def cases():
    return [
      query(Q,0,EMPTY,True),query(Q,0,EMPTY,True),
      query(Q2,0,EMPTY,True),query(Q2,0,EMPTY,True),
      update(1,INSERT,b'{"deleted":0,"inserted":1}\n'),
      query(Q,1,ROW,True),query(Q,1,ROW,True),
      update(1,INSERT,b'{"deleted":0,"inserted":0}\n'),
      query(Q,1,ROW,True),query(BAD,1,None,False,'REQUEST',False),
      query(Q,1,ROW,True),query(QG,1,None,False,'REQUEST',False),
      query(Q,1,ROW,True),
      query(QA,1,b'{"head":{},"boolean":true}\n',False,ASK),
      query(QA,1,b'{"head":{},"boolean":true}\n',False,ASK),
      query(Q,1,ROW,True),query(QO,1,ROW,False),query(QO,1,ROW,False),
      query(Q,1,ROW,True),query(QL,1,ROW,False),
      query(Q,1,ROW,True),query(Q,1,ROW,True),
      update(1,'INSERT DATA {',None,False),query(Q,1,ROW,True),query(Q,1,ROW,True),
      query(QF,1,ROW,False),query(Q,1,ROW,True),
      query(QD,1,ROW,False),query(Q,1,ROW,True),query(Q,1,ROW,True),
      update(2,DELETE,b'{"deleted":1,"inserted":0}\n'),
      query(Q,2,EMPTY,True),query(Q,2,EMPTY,True)]
def all_unique():
    return [query(Q+' #'+str(i)+'\n',0,EMPTY,True) for i in range(64)]
def model(records):
    lookups=hits=parses=admitted=evicted=0;key=None
    for kind,raw,ver,ok,media,payload,admit in records:
        raw=raw.encode()
        if kind!='Q' or len(raw)>1024:
            evicted+=key is not None;key=None
        if kind!='Q':continue
        lookups+=1
        if key==raw:
            assert ok and admit;hits+=1;continue
        evicted+=key is not None;key=None
        parses+=1
        if ok and admit:
            assert len(raw)<=1024
            key=raw;admitted+=1
    return (lookups,hits,parses,admitted,evicted)
def frames(records):
    out=bytearray()
    for kind,text,*_ in records:
        raw=text.encode();out+=f'{kind} {len(raw)}\n'.encode()+raw
    assert len(out)<64*1024
    return bytes(out)
def parse(raw,records):
    ready,tail=raw.split(b'\n',1)
    assert re.fullmatch(rb'READY volatile-v1 [0-9a-f]{32} 134217728',ready)
    out=[]
    for kind,text,ver,ok,media,payload,admit in records:
        h,tail=tail.split(b'\n',1)
        m=re.fullmatch(rb'(OK|ERR) (0|[1-9][0-9]*) ([a-zA-Z0-9/+-]+) (0|[1-9][0-9]*)',h)
        assert m and int(m[2])==ver and (m[1]==b'OK')==ok and m[3].decode()==media
        n=int(m[4]);assert 0<=n<=16*MIB and len(tail)>=n
        body,tail=tail[:n],tail[n:]
        if payload is not None:assert body==payload
        else:assert not ok and 0<len(body)<=8192
        out.append((h,body))
    assert tail==b''
    return out
def run(binary,cwd,records,cache,diag):
    argv=[str(binary),'memory-session','--address-space-mib','128','--timeout-ms','5000']
    if cache:argv+=['--reuse-small-query-ast']
    cwd.mkdir()
    env={**os.environ,"TMPDIR":str(cwd),"TMP":str(cwd),"TEMP":str(cwd)}
    r=subprocess.run(argv,input=frames(records),capture_output=True,cwd=cwd,env=env,timeout=25,check=True)
    assert len(r.stdout)<64*1024 and not list(cwd.iterdir())
    expected=('VOLATILE_AST_EXACT '+' '.join(map(str,model(records)))+'\n').encode() if cache and diag else b''
    assert r.stderr==expected,'exact aggregate parser hits and no text/no stderr in normal mode'
    return parse(r.stdout,records)
def main():
    binary=pathlib.Path(sys.argv[1]).resolve(strict=True);mode=sys.argv[2];assert mode in ('off','on','diag')
    with tempfile.TemporaryDirectory(prefix='triplebit-volatile-ast-') as t:
        root=pathlib.Path(t)
        for i,records in enumerate((cases(),all_unique(),cases())):
            normal=run(binary,root/f'baseline{i}',records,False,False)
            if mode!='off':
                candidate=run(binary,root/f'cache{i}',records,True,mode=='diag')
                assert candidate==normal,'exact full framed baseline/cache equality'
            else:
                r=subprocess.run([str(binary),'memory-session','--address-space-mib','128','--timeout-ms','5000','--reuse-small-query-ast'],input=b'',capture_output=True,timeout=5)
                assert r.returncode!=0 and not r.stdout.startswith(b'READY')
            if mode=='diag':print('VOLATILE_AST_ACTUAL_COUNTS',mode,i,len(records),*model(records))
            else:print('VOLATILE_AST_WIRE',mode,i,len(records))
    print('VOLATILE_AST_PROTOCOL_EXACT_PASS')
if __name__=='__main__':main()
