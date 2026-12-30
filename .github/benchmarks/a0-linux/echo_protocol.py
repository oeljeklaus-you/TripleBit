"""Fixed benign echo qualification protocol; no process I/O or timing claim."""
from __future__ import annotations
import hashlib
import dataclasses
import a0_input as a

WIRE=(b'bounded-stdin-probe-one\n',b'bounded-stdin-probe-two\n')
WRITE_CHUNK=3
READ_CHUNK=5
@dataclasses.dataclass(frozen=True)
class EchoCell:
    name:str='fixed-echo-two'
    wires:tuple=WIRE
    stream:bytes=b''.join(WIRE)
    sha256:str=hashlib.sha256(b''.join(WIRE)).hexdigest()

class EchoSession:
    """Echo may return a bounded prefix during partial send; never accepts
    bytes beyond what the parent actually wrote. No new chunk until exact echo.
    """
    def __init__(self,cell,deadline,now):
        a.need(cell==EchoCell() and now<deadline,'exact echo scope')
        self.cell=cell;self.deadline=deadline;self.now=now;self.start=now
        self.seq=0;self.sent=0;self.pos=0;self.state='send'
        self.raw=bytearray();self.stderr=bytearray();self.writer_closed=False
        self.stdout_closed=False;self.stderr_closed=False
        self.receipts=[];self.writes=0;self.reads=0
    def advance(self,now):
        a.need(self.now<=now<self.deadline and now-self.start<a.PER_FRAME_LIMIT_S,'bounded echo time')
        self.now=now
    def next_bytes(self,now):
        self.advance(now)
        a.need(self.state in ('send','sending') and not self.writer_closed,'exact one echo frame')
        if self.state=='send':
            self.start=now;self.sent=self.pos=0;self.state='sending'
        return self.cell.wires[self.seq][self.sent:]
    def wrote(self,n,now):
        self.advance(now)
        a.need(self.state=='sending' and type(n) is int and 0<n<=min(WRITE_CHUNK,len(self.cell.wires[self.seq])-self.sent),'positive bounded echo write')
        self.sent+=n;self.writes+=1
        if self.sent==len(self.cell.wires[self.seq]):self.state='receipt'
    def would_block(self,now):
        self.advance(now);a.need(self.state=='sending','echo write backpressure')
    def feed(self,data,now):
        self.advance(now)
        a.need(self.state in ('sending','receipt') and isinstance(data,bytes) and 0<len(data)<=READ_CHUNK and not self.stdout_closed,'bounded echo read in active frame')
        a.need(len(self.raw)+len(self.stderr)+len(data)<=a.OUTPUT_LIMIT,'aggregate output cap')
        self.raw.extend(data);self.reads+=1
        wire=self.cell.wires[self.seq]
        a.need(self.pos+len(data)<=self.sent and data==wire[self.pos:self.pos+len(data)],'exact echo prefix, no unsolicited bytes')
        self.pos+=len(data)
        if self.pos==len(wire):
            a.need(self.state=='receipt' and self.sent==self.pos,'complete exact echo')
            self.receipts.append({'seq':self.seq,'bytes':len(wire),'sha256':a.sha(wire)})
            self.seq+=1;self.state='end' if self.seq==len(self.cell.wires) else 'send';self.start=now
    def feed_stderr(self,data,now):
        self.advance(now)
        a.need(isinstance(data,bytes) and data and len(self.raw)+len(self.stderr)+len(data)<=a.OUTPUT_LIMIT,'bounded stderr')
        self.stderr.extend(data);raise a.Hold('unexpected echo stderr')
    def write_closed(self,now):
        self.advance(now)
        a.need(self.state=='end' and self.seq==len(self.cell.wires) and not self.writer_closed,'close only after last exact echo')
        self.writer_closed=True
    def eof(self,which,now):
        self.advance(now);a.need(which in ('stdout','stderr') and self.state=='end' and self.writer_closed,'EOF only after complete stream and writer close')
        if which=='stdout':
            a.need(not self.stdout_closed,'one stdout EOF');self.stdout_closed=True
        else:
            a.need(not self.stderr_closed and not self.stderr,'one empty stderr EOF');self.stderr_closed=True
        if self.stdout_closed and self.stderr_closed:self.state='done'
    def proof(self,now):
        self.advance(now)
        a.need(self.state=='done' and self.seq==len(self.cell.wires) and self.writer_closed and self.stdout_closed and self.stderr_closed and bytes(self.raw)==self.cell.stream and not self.stderr and self.writes>=2 and self.reads>=2,'exact benign echo completion')
        return {'kind':'fixed-echo-protocol-only-v1','protocol_verified':True,'input_sha256':self.cell.sha256,'stdout_sha256':a.sha(self.raw),'stdout_bytes':len(self.raw),'stderr_bytes':0,'receipts':self.receipts,'controlled_write_limit':WRITE_CHUNK,'controlled_read_limit':READ_CHUNK,'actual_positive_write_calls':self.writes,'actual_positive_read_calls':self.reads,'performance_claim':False}
