"""Independent bounded transcript and input-transport terminal validation.
Pure checks; does not run a worker or imply actual CI/authorization.
"""
from __future__ import annotations
import math
import os
import stat
import a0_input as a
import a0_receipts as r
import echo_protocol as echo

def need(ok,msg):a.need(ok,msg)

def validate_echo(stdout,stderr,p):
    c=echo.EchoCell()
    need(stdout==c.stream and stderr==b'' and type(p) is dict and set(p)=={
        'kind','protocol_verified','input_sha256','stdout_sha256','stdout_bytes','stderr_bytes','receipts',
        'controlled_write_limit','controlled_read_limit','actual_positive_write_calls','actual_positive_read_calls','performance_claim'},'exact bounded benign receipt schema')
    expect=[{'seq':i,'bytes':len(w),'sha256':a.sha(w)} for i,w in enumerate(c.wires)]
    need(p['kind']=='fixed-echo-protocol-only-v1' and p['protocol_verified'] is True and p['performance_claim'] is False and
         p['input_sha256']==c.sha256==p['stdout_sha256'] and p['stdout_bytes']==len(c.stream) and p['stderr_bytes']==0 and
         p['receipts']==expect and p['controlled_write_limit']==echo.WRITE_CHUNK and p['controlled_read_limit']==echo.READ_CHUNK,
         'exact benign bytes and no product claim')
    for name,bound in [('actual_positive_write_calls',echo.WRITE_CHUNK),('actual_positive_read_calls',echo.READ_CHUNK)]:
        need(type(p[name]) is int and sum(math.ceil(len(w)/bound) for w in c.wires)<=p[name]<=len(c.stream),'actual bounded split call accounting')
    return True

def validate_a0(cell,mode,stdout,stderr,p):
    need(type(stdout) is bytes and 0<len(stdout)<=a.OUTPUT_LIMIT and stderr==b'' and type(p) is dict and set(p)=={
        'kind','protocol_verified','cell','mode','epoch','input_sha256','stdout_sha256','stdout_bytes','stderr_bytes','receipts','samples'},
        'exact independent A0 protocol schema')
    need(p['kind']=='a0-protocol-completion-only-v1' and p['protocol_verified'] is True and p['cell']==cell.name and p['mode']==mode and p['input_sha256']==cell.sha256 and
         p['stdout_sha256']==a.sha(stdout) and p['stdout_bytes']==len(stdout) and p['stderr_bytes']==0,'exact whole-stream pins')
    pos=0
    def line():
        nonlocal pos
        i=stdout.find(b'\n',pos,min(len(stdout),pos+a.HEADER_LIMIT))
        need(i>=pos,'bounded complete readback header')
        v=stdout[pos:i];pos=i+1;return v
    epoch=r.ready(line());words=epoch.split('-')
    need(epoch==p['epoch'] and len(words)==4 and all(str(int(x))==x and 0<=int(x)<2**32 for x in words) and any(int(x) for x in words),'actual canonical epoch')
    proof=[]
    for i,f in enumerate(cell.frames):
        hdr=line();body_len=len(a.expected_body(f,mode))
        need(hdr+b'\n'==a.header(f,i,a.expected_body(f,mode)) and pos+body_len<=len(stdout),'exact bounded complete readback body')
        body=stdout[pos:pos+body_len];pos+=body_len
        proof.append(r.verify(f,i,hdr,body,1024,mode))
    need(r.end(line(),cell.frames) and pos==len(stdout) and proof==p['receipts'],'exact END, complete independent receipt sequence, no trailing bytes')
    samples=p['samples']
    need(type(samples) is list and len(samples)==len(cell.frames),'one timer sample per exact request')
    for i,(f,x) in enumerate(zip(cell.frames,samples)):
        need(type(x) is dict and set(x)=={'seq','phase','elapsed_s'} and x['seq']==i and x['phase']==f.phase and type(x['elapsed_s']) in (float,int) and math.isfinite(x['elapsed_s']) and 0<x['elapsed_s']<a.PER_FRAME_LIMIT_S,'actual timing record shape')
    return True

def validate_transport_terminal(disk,cell,stdout,stderr):
    """Input-specific checks alongside common v3 terminal validation."""
    need(disk.get('input_transport_revision')=='bounded-immutable-stdin-v1','exact reviewed input revision')
    x=disk['input_transport'];p=disk['result']['protocol']
    need(type(x) is dict and set(x)=={'before_fork','after_exec','after_receipts','child_stdin_fd_identity','parent_writer_fd_identity','actual_written_bytes','actual_written_sha256','actual_positive_write_calls','actual_positive_stdout_read_calls','writer_closed','schedule_wall_s'},'strict input evidence schema')
    pin=x['before_fork']
    need(type(pin) is dict and set(pin)=={'sha256','bytes','dev','ino'} and pin==x['after_exec']==x['after_receipts']==disk['input_cleanup_pin'] and
         pin['sha256']==cell.sha256 and pin['bytes']==len(cell.stream)<=a.INPUT_LIMIT and
         type(pin['dev']) is int and pin['dev']>=0 and type(pin['ino']) is int and pin['ino']>0,'same held immutable input through final cleanup')
    need(type(x['actual_written_bytes']) is int and x['actual_written_bytes']==len(cell.stream) and x['actual_written_sha256']==cell.sha256 and
         type(x['actual_positive_write_calls']) is int and 0<x['actual_positive_write_calls']<=len(cell.stream) and
         type(x['actual_positive_stdout_read_calls']) is int and 0<x['actual_positive_stdout_read_calls']<=len(stdout) and x['writer_closed'] is True,
         'actual exact completed immutable writes and nonempty reads')
    ready=disk['positive_preexec'];exe=disk['positive_exec']
    need(type(ready) is dict and type(exe) is dict and ready['identity']==exe['identity'] and ready['limits']==exe['limits']==[256*1024**2,1024**3] and
         ready['pidfd_positive'] is True and exe['pidfd_positive'] is True and exe['exec_status_eof'] is True,'positive actual identity/PIDFD/limits')
    rd=ready['observed_fds'];ed=exe['observed_fds']
    need(rd==ready['expected_fds'] and ed==exe['expected_fds'] and len(rd)==6 and set(ed)=={'0','1','2'} and ed=={k:rd[k] for k in ('0','1','2')},'exact positive actual child FD inventory')
    f=x['child_stdin_fd_identity'];w=x['parent_writer_fd_identity']
    need(type(f) is list and type(w) is list and len(f)==len(w)==4 and all(type(v) is int and v>=0 for v in f+w) and f[:3]==w[:3] and f[2:]==[stat.S_IFIFO,0] and w[3]==os.O_CLOEXEC and rd['0']==ed['0']==f and
         all(v[:2]!=[pin['dev'],pin['ino']] for v in rd.values()),'actual same FIFO ends, no inherited input file FD')
    need(disk['stdout_sha256']==a.sha(stdout) and disk['stdout_bytes']==len(stdout) and disk['stderr_sha256']==a.sha(stderr) and disk['stderr_bytes']==len(stderr)==0 and len(stdout)<=a.OUTPUT_LIMIT,'same actual bounded raw output')
    if cell==echo.EchoCell():
        need(x['schedule_wall_s'] is None and validate_echo(stdout,stderr,p) and x['actual_positive_write_calls']==p['actual_positive_write_calls'] and x['actual_positive_stdout_read_calls']==p['actual_positive_read_calls'],'exact benign echo accounting')
    else:
        need(validate_a0(cell,p['mode'],stdout,stderr,p),'independent complete A0 protocol')
        wall=x['schedule_wall_s'];need(type(wall) in (float,int) and math.isfinite(wall) and 0<wall<175 and math.fsum(z['elapsed_s'] for z in p['samples'])<=wall,'actual complete nonoverlapping first-write-to-END wall')
    return True
