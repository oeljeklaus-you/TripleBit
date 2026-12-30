"""A0's exact immutable input and incremental receipt state machine.

This module does not spawn processes, initiate a benchmark, grant runtime
approval, or replace the ordinary output-only Linux benchmark guard.  A
separately reviewed and positively qualified pipe driver must call it.
"""
from __future__ import annotations

import dataclasses
import hashlib
import os
import pathlib
import re
import stat
import a0_receipts as r

MIB=1024*1024
OUTPUT_LIMIT=MIB
INPUT_LIMIT=128*1024
REQUEST_LIMIT=8192+32
HEADER_LIMIT=256
PER_FRAME_LIMIT_S=12
SCHEDULE_PINS={
 "hot-only":(283,69648,"e82311e38150bde20125dd43c6d54e26a07a819be64d59f1fc561e40a5bcf18c",351412,351484),
 "balanced-only":(316,71858,"c51f8bb8915e16ccc82e10b88743f644588e7e4c1d529ba99703f3e61b73ceb3",412967,413060),
 "broad-only16":(300,70258,"c116abf018ea19d603f4428c890f4673e3596be5cb03316d24e9c166692e99fa",840599,840692),
}
RDF_SHA="09f7397629b249407ab81dbe3424d3a0088eb9fe0dde50a4104354c577d6b3be"
NT_SHA="a7bf4e81dece8964b112f8d9a613e3cd89d2835e1a2388ab53daf27f401ee878"

class Hold(RuntimeError):pass
def need(ok,msg):
    if not ok:raise Hold(msg)
def sha(x):return hashlib.sha256(x).hexdigest()

def expected_body(f,mode):
    if f.kind=="D":
        c=r.expected_diag(1024,mode,f.checkpoint)
        return (mode.upper()+" "+" ".join(str(c[n]) for n in r.NAMES)+"\n").encode("ascii")
    return f.truth

def header(f,seq,body):
    return f"OK {f.kind} {seq} {f.revision} {f.rows} {len(body)}\n".encode("ascii")

@dataclasses.dataclass(frozen=True)
class Cell:
    name:str
    frames:tuple
    wires:tuple
    stream:bytes
    sha256:str
    output_base:tuple

def build_cell(name):
    need(name in SCHEDULE_PINS,"predeclared cell")
    rows,original=r.schedule(1024)
    need(len(rows)==1216 and sha(r.rows_bytes(rows))==RDF_SHA and
         sha("".join(r.nt(t)+"\n" for t in rows).encode())==NT_SHA,"exact source layout")
    picked=[];broad=0
    for f in original:
        if f.phase=="balanced-control":
            if name!="balanced-only":continue
        elif f.phase=="broad-control":
            if name!="broad-only16" or broad>=16:continue
            broad+=1
        elif f.kind=="D" and f.checkpoint=="controls" and name=="hot-only":
            continue
        picked.append(f)
    frames=tuple(picked)
    wires=tuple(f.wire() for f in frames)+(b"X\n",)
    stream=b"".join(wires)
    n,total,digest,off,on=SCHEDULE_PINS[name]
    need(len(frames)==n and len(stream)==total and sha(stream)==digest,"exact fixed schedule")
    need(len(stream)<=INPUT_LIMIT and all(0<len(w)<=REQUEST_LIMIT for w in wires),"immutable input bounds")
    totals=tuple(sum(len(b)+len(header(f,i,b)) for i,f in enumerate(frames)
                     for b in [expected_body(f,mode)]) for mode in ("off","on"))
    need(totals==(off,on) and max(totals)+2*HEADER_LIMIT<=OUTPUT_LIMIT,"exact predicted output below original cap")
    need(sum(f.phase=="learn" for f in frames)==128 and sum(f.phase=="trigger" for f in frames)==1 and
         sum(f.phase=="after" for f in frames)==127,"exact complete hot work")
    need(sum(f.phase=="balanced-control" for f in frames)==(32 if name=="balanced-only" else 0) and
         sum(f.phase=="broad-control" for f in frames)==(16 if name=="broad-only16" else 0),
         "exact adverse cell")
    return Cell(name,frames,wires,stream,digest,totals)

class InputPin:
    """Open immutable ordinary 0400 no-link transcript, pin descriptor for arm.
    Caller keeps it parent-only until verification/cleanup completes.
    Child fd0 is a separate pipe, not this descriptor. No process is started.
    """
    def __init__(self,path,cell):
        self.path=pathlib.Path(path).absolute()
        self.cell=cell
        self.fd=None
        need(self.path.resolve(strict=True)==self.path,"exact nonsymlink input path")
        fd=os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            st=os.fstat(fd)
            self.identity=(st.st_dev,st.st_ino,st.st_size)
            self.fd=fd
            self.verify()
        except BaseException:
            os.close(fd);self.fd=None;raise
    @staticmethod
    def materialize(path,cell):
        """Create the exact stream exclusively in an existing pinned root."""
        p=pathlib.Path(path).absolute()
        need(p.parent.resolve(strict=True)==p.parent and p.parent.is_dir(),"fixed ordinary parent")
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o400)
        try:
            os.fchmod(fd,0o400)
            total=0
            while total<len(cell.stream):
                n=os.write(fd,cell.stream[total:])
                need(n>0,"complete immutable input write")
                total+=n
            os.fsync(fd)
        finally: os.close(fd)
        dfd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:os.fsync(dfd)
        finally:os.close(dfd)
        return InputPin(p,cell)
    def verify(self):
        need(self.fd is not None,"held immutable input fd")
        need(self.path.resolve(strict=True)==self.path,"unchanged nonsymlink input path")
        st=os.fstat(self.fd);ps=self.path.lstat()
        need(stat.S_ISREG(st.st_mode) and stat.S_ISREG(ps.st_mode) and
             stat.S_IMODE(st.st_mode)==stat.S_IMODE(ps.st_mode)==0o400 and
             st.st_nlink==ps.st_nlink==1 and
             (st.st_dev,st.st_ino,st.st_size)==self.identity==(ps.st_dev,ps.st_ino,ps.st_size) and
             st.st_size==len(self.cell.stream)<=INPUT_LIMIT,
             "same regular readonly single-link input identity")
        offset=0;parts=[]
        while offset<st.st_size:
            b=os.pread(self.fd,min(65536,st.st_size-offset),offset)
            need(0<len(b)<=st.st_size-offset,"complete bounded readback")
            parts.append(b);offset+=len(b)
        need(os.pread(self.fd,1,offset)==b"","no trailing input bytes")
        data=b"".join(parts)
        need(data==self.cell.stream and sha(data)==self.cell.sha256,"exact pinned stream bytes")
        return {"sha256":self.cell.sha256,"bytes":len(data),"dev":st.st_dev,"ino":st.st_ino}
    def close(self):
        if self.fd is not None:
            os.close(self.fd);self.fd=None
    def __enter__(self):return self
    def __exit__(self,*exc):self.close()

class Session:
    """Pure transport state machine; times supplied by the actual parent guard.
    The caller MUST enforce positive actual child exec and live resource gates
    before each operation, and final positive exit/reaping separately.
    """
    def __init__(self,cell,mode,deadline,now):
        need(mode in ("off","on") and now<deadline,"mode/deadline")
        self.cell=cell;self.mode=mode;self.deadline=deadline;self.now=now
        self.state="ready";self.pending=bytearray();self.raw=bytearray();self.stderr=bytearray()
        self.seq=0;self.sent=0;self.start=now;self.epoch=None;self.samples=[];self.receipts=[]
        self.body_expected=None;self.body_header=None;self.body=bytearray();self.writer_closed=False
        self.stdout_closed=False;self.stderr_closed=False
    def advance(self,now):
        need(self.now<=now<self.deadline,"monotonic deadline")
        need(now-self.start<PER_FRAME_LIMIT_S,"per-frame deadline")
        self.now=now
    def _line(self):
        i=self.pending.find(b"\n")
        if i<0:
            need(len(self.pending)<HEADER_LIMIT,"bounded incomplete header")
            return None
        need(i<HEADER_LIMIT,"bounded complete header")
        line=bytes(self.pending[:i]);del self.pending[:i+1]
        need(b"\r" not in line,"canonical ASCII header")
        return line
    def _no_extra(self):
        need(not self.pending,"unsolicited stdout / multiple responses")
    def next_bytes(self,now):
        """Call immediately before attempting nonblocking write; no unsolicited input."""
        self.advance(now)
        need(self.state in ("send","sending") and not self.writer_closed,"exact single outstanding frame")
        if self.state=="send":
            self.start=now;self.sent=0;self.state="sending"
        return self.cell.wires[self.seq][self.sent:]
    def wrote(self,n,now):
        self.advance(now);need(self.state=="sending" and type(n) is int,"write phase")
        remaining=len(self.cell.wires[self.seq])-self.sent
        need(0<n<=remaining,"positive partial write within frame")
        self.sent+=n
        if self.sent==len(self.cell.wires[self.seq]):
            self.state="end" if self.seq==len(self.cell.frames) else "receipt"
    def would_block(self,now):
        self.advance(now);need(self.state=="sending","write backpressure only during frame")
    def write_closed(self,now):
        self.advance(now)
        need(self.seq==len(self.cell.frames) and self.state in ("end","done") and not self.writer_closed,
             "close parent writer only after complete X")
        self.writer_closed=True
    def feed(self,data,now):
        self.advance(now);need(not self.stdout_closed and isinstance(data,bytes) and bool(data),"positive stdout bytes")
        need(len(self.raw)+len(self.stderr)+len(data)<=OUTPUT_LIMIT,"strict aggregate cap")
        self.raw.extend(data);self.pending.extend(data)
        if self.state=="ready":
            line=self._line()
            if line is None:return
            try:epoch=r.ready(line)
            except Exception as e:raise Hold("exact READY") from e
            words=epoch.split("-")
            need(len(words)==4 and all(str(int(x))==x and 0<=int(x)<2**32 for x in words) and any(int(x) for x in words),
                 "valid canonical uint32 epoch")
            self.epoch=epoch;self._no_extra();self.state="send";self.start=now;return
        if self.state=="end":
            line=self._line()
            if line is None:return
            need(r.end(line,self.cell.frames),"exact END")
            self._no_extra();self.state="done";self.start=now;return
        need(self.state=="receipt","stdout only with exactly one completed request in flight")
        f=self.cell.frames[self.seq]
        if self.body_expected is None:
            line=self._line()
            if line is None:return
            # Exact header predicted from the independent source-specific oracle.
            # A later canonical bag verification still checks actual body bytes.
            expect=expected_body(f,self.mode)
            need(line+b"\n"==header(f,self.seq,expect),"exact header length/seq/revision/cardinality")
            self.body_header=line;self.body_expected=len(expect)
        take=min(len(self.pending),self.body_expected-len(self.body))
        self.body.extend(self.pending[:take]);del self.pending[:take]
        if len(self.body)<self.body_expected:return
        self._no_extra()
        elapsed=now-self.start
        need(elapsed>0,"positive response interval")
        try:receipt=r.verify(f,self.seq,self.body_header,bytes(self.body),1024,self.mode)
        except Exception as e:raise Hold("exact response semantic receipt") from e
        need(receipt["request_sha256"]==sha(self.cell.wires[self.seq]),"exact request pin")
        self.receipts.append(receipt)
        self.samples.append({"seq":self.seq,"phase":f.phase,"elapsed_s":elapsed})
        self.seq+=1;self.sent=0;self.state="send";self.start=now
        self.body_expected=None;self.body_header=None;self.body.clear()
    def feed_stderr(self,data,now):
        self.advance(now);need(isinstance(data,bytes) and bool(data),"stderr bytes")
        need(len(self.raw)+len(self.stderr)+len(data)<=OUTPUT_LIMIT,"strict aggregate cap")
        self.stderr.extend(data);raise Hold("unexpected stderr")
    def eof(self,which,now):
        self.advance(now);need(which in ("stdout","stderr"),"known output pipe")
        if which=="stdout":
            need(not self.stdout_closed and self.state=="done" and not self.pending,"positive complete END before stdout EOF")
            self.stdout_closed=True
        else:
            # stderr and stdout can become EOF in either readiness order
            # after complete X. Positive done remains required by proof().
            need(not self.stderr_closed and self.state in ("end","done") and not self.stderr,
                 "no stderr EOF before complete X")
            self.stderr_closed=True
    def proof(self,now):
        self.advance(now)
        need(self.state=="done" and self.writer_closed and self.stdout_closed and self.stderr_closed and
             self.seq==len(self.cell.frames) and len(self.receipts)==len(self.samples)==self.seq and self.epoch and not self.stderr,
             "exact protocol completion (not actual process qualification)")
        need(sum(x["phase"]=="learn" for x in self.samples)==128 and
             sum(x["phase"]=="trigger" for x in self.samples)==1 and
             sum(x["phase"]=="after" for x in self.samples)==127,"complete hot receipt work")
        return {"kind":"a0-protocol-completion-only-v1","protocol_verified":True,"cell":self.cell.name,
                "mode":self.mode,"epoch":self.epoch,"input_sha256":self.cell.sha256,
                "stdout_sha256":sha(self.raw),"stdout_bytes":len(self.raw),"stderr_bytes":0,
                "receipts":self.receipts,"samples":self.samples}
