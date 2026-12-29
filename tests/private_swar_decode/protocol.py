"""Synthetic Linux-only volatile CLI regression (CTest).

Checks exact persistent Q/U frames, generation versions, error recovery,
whole-request rejection, limits, fresh process restart, and no persistent
files in the owned working/temp directory. It does not certify absence of
transient filesystem writes, hard real-time cancellation, performance,
or compatibility against a separate old binary. Native pinned-generation
and existing worker_deadline tests cover deterministic cancellation logic.
"""
import hashlib, json, os, re, selectors, subprocess, time, pathlib, signal, sys, tempfile
from collections import Counter

MIB=1024*1024
PRIVATE_FLAG=[]
QUERY='SELECT ?s ?p ?o WHERE { ?s ?p ?o } ORDER BY ?s ?p ?o'
P='<urn:p>'
A='<urn:a>'
B='<urn:b>'
C='<urn:c>'
D='<urn:d>'
BASE_GRAPH={(A,P,B),(B,P,C),(A,'<urn:q>','"hello"')}
def check(ok,reason):
    if not ok: raise AssertionError(reason)
def sha(data): return hashlib.sha256(data).hexdigest()
def triples(rows):
    return ' '.join(' '.join(x)+' .' for x in sorted(rows))
def frame(kind,text):
    b=text.encode('utf-8') if isinstance(text,str) else text
    return f'{kind} {len(b)}\n'.encode()+b
def inventory(root):
    return {str(x.relative_to(root)):sha(x.read_bytes()) if x.is_file() else '<dir>' for x in sorted(root.rglob('*'))}
def record(**d): print(json.dumps(d,sort_keys=True),flush=True)
class Session:
    def __init__(self,bin,cwd,cap=256,timeout=10000,inherit=None):
        self.cwd=cwd;self.buf=bytearray();self.count=0;self.version=0;self.p=None
        cwd.mkdir()
        env={**os.environ,'TMPDIR':str(cwd),'TMP':str(cwd),'TEMP':str(cwd)}
        argv=[str(bin),'memory-session','--address-space-mib',str(cap),'--timeout-ms',str(timeout),*PRIVATE_FLAG]
        preexec=None
        if inherit:
            import resource
            def preexec(): resource.setrlimit(resource.RLIMIT_AS,(inherit*MIB,inherit*MIB))
        self.p=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0,preexec_fn=preexec,start_new_session=True)
        self.sel=selectors.DefaultSelector();self.sel.register(self.p.stdout,selectors.EVENT_READ)
        try:
            line=self.header(time.monotonic()+10)
            m=re.fullmatch(rb'READY volatile-v1 ([0-9a-f]{32}) ([0-9]+)',line)
            check(m is not None,'invalid READY '+repr(line))
            self.epoch=m.group(1).decode()
            check(int(m.group(2))==(min(cap,inherit) if inherit else cap)*MIB,'wrong effective RLIMIT_AS')
            record(event='ready',epoch=self.epoch,cap=int(m.group(2)),timeout=timeout)
        except BaseException:
            self.close(force=True);raise
    def fill(self,deadline):
        remain=deadline-time.monotonic()
        check(remain>0 and self.sel.select(remain),'outer read deadline')
        data=os.read(self.p.stdout.fileno(),65536)
        check(data!=b'','unexpected EOF')
        self.buf.extend(data)
    def header(self,deadline):
        while b'\n' not in self.buf:
            check(len(self.buf)<256,'response header unbounded');self.fill(deadline)
        i=self.buf.index(10)
        check(i<256,'oversized response header')
        out=bytes(self.buf[:i]);del self.buf[:i+1];return out
    def body(self,n,deadline):
        check(0<=n<=16*MIB,'response size limit')
        while len(self.buf)<n:self.fill(deadline)
        out=bytes(self.buf[:n]);del self.buf[:n];return out
    def send(self,k,text,expected_version,ok=True,media=None,error=None):
        b=frame(k,text);deadline=time.monotonic()+40
        # Avoid indefinitely blocking a write when child stops reading.
        fd=self.p.stdin.fileno();os.set_blocking(fd,False)
        with selectors.DefaultSelector() as s:
            s.register(fd,selectors.EVENT_WRITE)
            v=memoryview(b)
            while v:
                left=deadline-time.monotonic()
                check(left>0 and s.select(left),'outer write deadline')
                try:n=os.write(fd,v)
                except BlockingIOError:continue
                check(n>0,'zero write');v=v[n:]
        h=self.header(deadline).split(b' ')
        check(len(h)==4 and h[0] in (b'OK',b'ERR') and h[1].isdigit() and h[3].isdigit(),'response framing')
        payload=self.body(int(h[3]),deadline)
        check(int(h[1])==expected_version,'version mismatch '+repr(h))
        check((h[0]==b'OK')==ok,'wrong result '+repr(h)+repr(payload[:200]))
        if media:check(h[2].decode()==media,'media mismatch')
        if error:check(error in payload.decode(errors='replace'),'wrong error '+repr(payload[:200]))
        if not ok:
            check(h[2] in (b'REQUEST',b'MEMORY_LIMIT'),'error type')
            check(len(payload)<=8192,'unbounded error')
        self.version=expected_version;self.count+=1
        record(event='frame',kind=k,version=self.version,ok=ok,type=h[2].decode(),bytes=len(payload),sha256=sha(payload),elapsed_ms=round((40-(deadline-time.monotonic()))*1000,3))
        return payload
    def update(self,body,version,inserted,deleted):
        x=self.send('U',body,version,media='application/json')
        check(json.loads(x)=={'inserted':inserted,'deleted':deleted},'update counts')
    def exact(self,expected,version):
        x=self.send('Q',QUERY,version,media='text/tab-separated-values').decode()
        lines=x.splitlines();check(lines[0]=='?s\t?p\t?o','TSV header')
        check(Counter(tuple(y.split('\t')) for y in lines[1:])==Counter(expected),'graph mismatch: '+x[:1000])
        check([tuple(y.split('\t')) for y in lines[1:]]==sorted(expected),'ordering mismatch')
    def ask(self,body,version,value):
        x=self.send('Q',body,version,media='application/sparql-results+json')
        check(json.loads(x)=={'head':{},'boolean':value},'ASK truth mismatch')
    def kill(self):
        os.killpg(self.p.pid,signal.SIGKILL)
    def close(self,force=False):
        if not self.p:return
        if self.p.poll() is None:
            if force:self.kill()
            else:self.p.stdin.close()
            try:self.p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.kill();self.p.wait();raise AssertionError('process failed bounded shutdown')
        if hasattr(self,'sel'):self.sel.close()
        if not force:
            check(self.p.returncode==0,'clean close failed '+repr(self.p.stderr.read()[:500]))
            check(not self.buf and self.p.stdout.read()==b'','unexpected extra response')
            check(inventory(self.cwd)=={},'session wrote persistent artifacts')
        for stream in (self.p.stdin,self.p.stdout,self.p.stderr):
            if not stream.closed:stream.close()
    def __enter__(self):return self
    def __exit__(self,t,v,tb):self.close(force=t is not None)

def normal(bin,root):
    with Session(bin,root/'normal') as s:
        s.exact(set(),0)
        s.update('INSERT DATA { '+triples(BASE_GRAPH)+' }',1,3,0)
        s.exact(BASE_GRAPH,1)
        s.update('INSERT DATA { '+triples(BASE_GRAPH)+' }',1,0,0)
        s.update('DELETE DATA { <urn:no> <urn:p> <urn:none> . }',1,0,0)
        s.update('INSERT DATA {}',1,0,0)
        s.ask('ASK WHERE { <urn:a> <urn:p> <urn:b> }',1,True)
        s.ask('ASK WHERE { <urn:c> <urn:p> <urn:a> }',1,False)
        join=s.send('Q','SELECT ?s ?o WHERE { ?s <urn:p> ?m . ?m <urn:p> ?o } ORDER BY ?s ?o',1,media='text/tab-separated-values')
        check(join==b'?s\t?o\n<urn:a>\t<urn:c>\n','join result')
        newer=(BASE_GRAPH-{(B,P,C)})|{(C,P,D)}
        s.update('DELETE DATA { <urn:b> <urn:p> <urn:c> . }; INSERT DATA { <urn:c> <urn:p> <urn:d> . }',2,1,1)
        s.exact(newer,2)
        for q in [
            'SELECT ?s WHERE { GRAPH <urn:g> { ?s <urn:p> ?o } }',
            'SELECT ?s FROM <urn:g> WHERE { ?s <urn:p> ?o }',
            'SELECT ?s FROM NAMED <urn:g> WHERE { ?s <urn:p> ?o }',
            'SELECT ?s WHERE { ?s <urn:p> ?o FILTER EXISTS { GRAPH <urn:g> { ?a ?b ?c } } }',
            'SELECT (EXISTS { GRAPH <urn:g> { ?a ?b ?c } } AS ?x) WHERE {}',
            'SELECT ?x WHERE { BIND(EXISTS { GRAPH <urn:g> { ?a ?b ?c } } AS ?x) }',
            'SELECT ?s WHERE { { SELECT ?s WHERE { ?s <urn:p> ?o } } }',
            'CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }',
            'DESCRIBE <urn:a>',
            'SELECT ?s WHERE { ',
            ' ',
        ]:
            s.send('Q',q,2,ok=False)
        for u in [
            'INSERT DATA { <urn:never> <urn:p> <urn:x> . }; DELETE WHERE { ?s ?p ?o }',
            'INSERT DATA { <urn:never> <urn:p> <urn:x> . }; INSERT DATA { <urn:broken>',
            'INSERT DATA { GRAPH <urn:g> { <urn:never> <urn:p> <urn:x> . } }',
            'DELETE DATA { _:b <urn:p> <urn:x> . }',
            'CLEAR DEFAULT',
            'DROP DEFAULT',
            'LOAD <urn:source>',
            'INSERT { ?s <urn:q> ?o } WHERE { ?s <urn:p> ?o }',
            'WITH <urn:g> INSERT DATA { <urn:s> <urn:p> <urn:o> . }',
        ]:
            s.send('U',u,2,ok=False);s.exact(newer,2)
        # Two real blank nodes with the same request-local label must not alias.
        s.update('INSERT DATA { _:same <urn:p> <urn:b> . }',3,1,0)
        s.update('INSERT DATA { _:same <urn:p> <urn:b> . }',4,1,0)
        x=s.send('Q','SELECT ?s WHERE { ?s <urn:p> <urn:b> FILTER(isBlank(?s)) }',4,media='text/tab-separated-values')
        rows=x.decode().splitlines();check(rows[0]=='?s' and len(rows)==3 and len(set(rows[1:]))==2 and all(r.startswith('_:') for r in rows[1:]),'blank identity')
        s.ask('ASK WHERE { <urn:never> ?p ?o }',4,False)
        epoch=s.epoch
    with Session(bin,root/'restart',cap=128,inherit=96) as s:
        check(s.epoch!=epoch,'same volatility epoch after process restart')
        s.exact(set(),0)
    # Size/framing failures deliberately terminate distinct process; no arbitrary continuation.
    for index,data in enumerate([b'X 2\nxx',b'Q 1048577\n',b'Q 0\n',b'Q -1\n',b'Q '+b'1'*65+b'\n',b'Q 10\nabc',b'Q 23']):
        cwd=root/f'bad-frame-{index}';cwd.mkdir()
        result=subprocess.run([str(bin),'memory-session','--address-space-mib','128','--timeout-ms','5000',*PRIVATE_FLAG],input=data,capture_output=True,timeout=8,cwd=cwd,env={**os.environ,'TMPDIR':str(cwd)})
        check(result.returncode!=0 and result.stdout.startswith(b'READY volatile-v1 ') and b'\nOK ' not in result.stdout,'bad framing accepted')
        check(inventory(cwd)=={},'bad frame changed files')
        record(event='fatal-frame',index=index,code=result.returncode,stderr_sha256=sha(result.stderr))
    for cap,t in [('63','5000'),('128','0'),('128','30001')]:
        r=subprocess.run([str(bin),'memory-session','--address-space-mib',cap,'--timeout-ms',t,*PRIVATE_FLAG],capture_output=True,timeout=8,cwd=root/'restart')
        check(r.returncode!=0 and b'READY' not in r.stdout,'invalid startup option accepted')
def factorized_star(bin,root):
    hub='<urn:star:hub>'
    p={(hub,'<urn:star:p>',f'<urn:star:p:{i:03d}>') for i in range(128)}
    q={(hub,'<urn:star:q>',f'<urn:star:q:{i:03d}>') for i in range(128)}
    removed=(hub,'<urn:star:p>','<urn:star:p:000>')
    query='SELECT (COUNT(*) AS ?n) { ?h <urn:star:p> ?a . ?h <urn:star:q> ?b }'
    with Session(bin,root/'factorized-star') as s:
        def exact_count(value,version):
            row=s.send('Q',query,version,media='text/tab-separated-values')
            expected=f'?n\n"{value}"^^<http://www.w3.org/2001/XMLSchema#integer>\n'.encode()
            check(row==expected,'star count mismatch')
        exact_count(0,0)
        s.update('INSERT DATA { '+triples(p|q)+' }',1,256,0)
        exact_count(16384,1)
        s.update('DELETE DATA { '+triples({removed})+' }',2,0,1)
        exact_count(16256,2)
        s.update('INSERT DATA { '+triples({removed})+' }',3,1,0)
        exact_count(16384,3)
        s.update('INSERT DATA { '+triples({removed})+' }',3,0,0)
        s.send('U','INSERT DATA { <urn:star:hub> <urn:star:p> <urn:star:new> . }; DELETE WHERE { ?s ?p ?o }',3,ok=False)
        exact_count(16384,3)
        s.exact(p|q,3)

def bounded_outputs(bin,root):
    with Session(bin,root/'bounds',cap=256,timeout=30000) as s:
        # Exact request maximum accepted with harmless whitespace, and no trailing delimiter needed.
        q='ASK WHERE {}';s.ask(q+' '*(MIB-len(q)),0,True)
        # Large bounded result from compact request; actual classification must be result-cap error.
        v=' '.join(str(i) for i in range(128));lit='x'*1100
        q=f'SELECT ?x WHERE {{ VALUES ?a {{ {v} }} VALUES ?b {{ {v} }} BIND("{lit}" AS ?x) }}'
        s.send('Q',q,0,ok=False,error='16 MiB')
        s.exact(set(),0)
        # Prefix expansion (input below 1 MiB) forces generated/update workspace cap.
        prefix='urn:'+'x'*800
        u='PREFIX t: <'+prefix+'> INSERT DATA { '+''.join(f't:s{i} t:p t:o . ' for i in range(3000))+'}'
        x=s.send('U',u,0,ok=False)
        check(any(k in x.lower() for k in (b'limit',b'workspace',b'bound',b'memory')), 'not a bounded update refusal')
        s.exact(set(),0)


def decoder_matrix(bin,root):
    p='<urn:swar:p>';h='<urn:swar:hub>';term=lambda c,i:f'<urn:swar:{c}{i:05d}>'
    rows={(h,p,term('o',i)) for i in range(2051)} | {(term('s',i),p,h) for i in range(2051)} | {(term('x',i),p,term('y',i)) for i in range(8200)}
    ordered=sorted(rows);v=0
    with Session(bin,root/'decoder-matrix') as s:
        for i in range(0,len(ordered),512):
            chunk=ordered[i:i+512];v+=1;s.update('INSERT DATA { '+triples(chunk)+' }',v,len(chunk),0)
        def projected(q,key,expected):
            raw=s.send('Q',q,v,media='text/tab-separated-values').decode().splitlines()
            check(raw[0]==key and raw[1:]==sorted(expected),'decoder directional result')
        for subject,obj in [(h,term('o',2050)),(term('s',2050),h),(term('x',8199),term('y',8199))]:
            s.ask(f'ASK WHERE {{ {subject} {p} {obj} }}',v,True)
            s.ask(f'ASK WHERE {{ {subject} {p} <urn:swar:absent> }}',v,False)
        projected(f'SELECT ?o WHERE {{ {h} {p} ?o }} ORDER BY ?o','?o',[term('o',i) for i in range(2051)])
        projected(f'SELECT ?s WHERE {{ ?s {p} {h} }} ORDER BY ?s','?s',[term('s',i) for i in range(2051)])
        s.exact(rows,v)

def main():
    check(sys.platform == "linux", "volatile memory-session CLI test is Linux-only")
    global PRIVATE_FLAG
    check(len(sys.argv)==2, "usage: protocol.py <triplebit>")
    PRIVATE_FLAG=[]
    binary=pathlib.Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="triplebit-memory-session-") as tmp:
        root=pathlib.Path(tmp)
        normal(binary,root)
        factorized_star(binary,root)
        decoder_matrix(binary,root)
        bounded_outputs(binary,root)
    record(event="complete",pass_=True)

if __name__=="__main__":main()
