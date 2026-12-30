"""Static audit of immutable reviewed source only; never run a native process."""
import ast,hashlib,pathlib
ROOT=pathlib.Path(__file__).parent
PINS={'pipe_guard.py':'8f7e16382d2b9f3f9d21ec48e3a65b24e11d5e284895b93f1721bf7d553be4f2','recovery_guard.py':'1d750c5428655ecdbb38b92d3bfaf441d81297abaa8305c0622cd046c29b5ef0'}
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def read(name):
    data=(ROOT/name).read_bytes();need(hashlib.sha256(data).hexdigest()==PINS[name],'reviewed guard bytes')
    return data.decode()
def method(tree,name):
    cls=next(c for c in tree.body if isinstance(c,ast.ClassDef) and c.name=='PipeDriver')
    return next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==name)
def attr(node,owner,name):
    return isinstance(node,ast.Attribute) and node.attr==name and isinstance(node.value,ast.Name) and node.value.id==owner
def writes(n):return [v for v in ast.walk(n) if isinstance(v,ast.Call) and attr(v.func,'os','write')]
def verify():
    src=read('pipe_guard.py');base=read('recovery_guard.py');tree=ast.parse(src)
    init=method(tree,'__init__');execute=method(tree,'execute');pump=method(tree,'pump');writer=method(tree,'_write');make=method(tree,'_make_session')
    ix=ast.get_source_segment(src,init);ex=ast.get_source_segment(src,execute);pu=ast.get_source_segment(src,pump);wr=ast.get_source_segment(src,writer);mk=ast.get_source_segment(src,make)
    need('self.session=None' in ix and 'self.sent=0' in ix,'fixed initial empty input accounting')
    need(ex.index('self.input_pin=a.InputPin.materialize')<ex.index('pid=os.fork()')<ex.index("os.write(ack_w,b'G')")<ex.index("self.state.exec(")<ex.index("self.exec_evidence=")<ex.index("self._make_session()"),'immutable parent-only input and positive actual exec before session')
    need(len(writes(execute))==1 and ast.unparse(writes(execute)[0])=="os.write(ack_w, b'G')",'only gate ACK before positive exec; no stdin writes')
    need(pu.index('if self.session is None or self._cleanup_mode:')<pu.index('return super().pump(timeout)')<pu.index("self._write(fd)"),'pre-positive and cleanup use common read-only pump')
    need(mk.index("self.state.executed is True")<mk.index("self.session=")<mk.index("self._sync_writer()"),'positive actual identity before writer registration')
    need(wr.index("self.state.executed is True")<wr.index("self._verify_writer()")<wr.index("self.session.next_bytes(now)")<wr.index("os.write(fd,data)"),'positive gate before immutable bounded write')
    need(len(writes(writer))==1,'only one actual stdin write call')
    all_writes=[(n.name,ast.unparse(v)) for cls in tree.body if isinstance(cls,ast.ClassDef) for n in cls.body if isinstance(n,ast.FunctionDef) for v in writes(n)]
    need(sorted(all_writes)==sorted([('execute',"os.write(ack_w, b'G')"),('_write','os.write(fd, data)')]),'no alternative write path')
    old=ast.parse(base);driver=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='Driver')
    common_pump=next(n for n in driver.body if isinstance(n,ast.FunctionDef) and n.name=='pump')
    need(not writes(common_pump),'common pre-positive pump has no write call')
if __name__=='__main__':
    verify();print('Reviewed static input order verified: no stdin bytes before positive exec; actual qualification remains required')
