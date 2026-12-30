"""Optional read-only outer-parent native VM observations for synthetic CI.

Never modifies the pinned guard, native environment, FD inventory or result
criteria. Not a performance observer or substitute for the gate. Only retains
identity-bound aggregate counters; never records raw proc text/environment.
"""
from __future__ import annotations
import os, pathlib, re, selectors, stat, subprocess, time
import recovery_guard as g

SAMPLE_INTERVAL=.2
STATUS_MAX=65536
ENV_MAX=65536
STDOUT_MAX=8*g.MIB
STDERR_MAX=g.MIB
KEYS=('VmSize','VmPeak','VmRSS','Threads','PPid')
EXACT_ENV=b'GLIBC_TUNABLES=glibc.malloc.arena_max=1'

def stat_fields(raw,pid):
    pos=raw.rfind(b')')
    g.need(pos>=0 and int(raw.split(b' ',1)[0])==pid,'exact proc stat PID')
    f=raw[pos+2:].split()
    g.need(len(f)>19,'bounded proc stat shape')
    return (int(f[1]),int(f[19])) # parent PID, start ticks

def status_fields(raw):
    g.need(type(raw) is bytes and 0<len(raw)<=STATUS_MAX,'bounded actual status')
    rows={}
    for line in raw.decode('ascii').splitlines():
      k,sep,val=line.partition(':')
      if sep and k in KEYS:
        g.need(k not in rows,'unique status fields')
        x=val.split()
        if k.startswith('Vm'):
          g.need(len(x)==2 and x[0].isdigit() and x[1]=='kB','exact native memory units')
          rows[k]=int(x[0])*1024
        else:
          g.need(len(x)==1 and x[0].isdigit(),'exact native status count')
          rows[k]=int(x[0])
    g.need(set(rows)==set(KEYS) and 0<rows['VmSize']<=rows['VmPeak'] and rows['VmRSS']>=0 and rows['Threads']>0 and rows['PPid']>0,'complete actual memory/thread sample')
    return rows

def env_result(raw):
    g.need(type(raw) is bytes and 0<len(raw)<=ENV_MAX and raw.endswith(b'\0'),'bounded complete actual exec environment')
    items=raw.split(b'\0')[:-1]
    sensitive=[v for v in items if v.startswith((b'GLIBC_',b'MALLOC_',b'LD_'))]
    # No raw environment content ever enters a log/result.
    return 'match' if sensitive==[EXACT_ENV] else 'mismatch'

def read_bounded(path,limit,allow_empty=False):
    with open(path,'rb',buffering=0) as f:raw=f.read(limit+1)
    g.need(len(raw)<=limit and (allow_empty or raw),'bounded proc read')
    return raw

class Observer:
    def __init__(self,controller_pid,binary):
        self.controller_pid=controller_pid; self.controller_start=None
        st=pathlib.Path(binary).stat()
        g.need(stat.S_ISREG(st.st_mode),'admitted expected native binary')
        self.binary_identity=(st.st_dev,st.st_ino)
        self.identity=None;self.count=0;self.unavailable=0;self.identity_mismatch=False
        self.env_counts={'match':0,'mismatch':0,'unavailable':0}
        self.maxima={k:0 for k in ('VmSize','VmPeak','VmRSS','Threads')}
    def controller_bound(self):
        pp,start=stat_fields(read_bounded(f'/proc/{self.controller_pid}/stat',STATUS_MAX),self.controller_pid)
        g.need(pp==os.getpid() and start>0,'exact owned parent-side controller')
        if self.controller_start is None:self.controller_start=start
        g.need(start==self.controller_start,'unchanged exact owned controller PID start')
    def one_child(self):
        raw=read_bounded(f'/proc/{self.controller_pid}/task/{self.controller_pid}/children',STATUS_MAX,allow_empty=True)
        fields=raw.split()
        g.need(len(fields)==1 and fields[0].isdigit() and int(fields[0])>0,'exact single native descendant')
        return int(fields[0])
    def child_identity(self,pid):
        pp,start=stat_fields(read_bounded(f'/proc/{pid}/stat',STATUS_MAX),pid)
        st=os.stat(f'/proc/{pid}/exe')
        i=g.proc_identity(pid,st.st_dev,st.st_ino)
        g.need(pp==self.controller_pid and start==i.start and i.sid==i.pgid==i.pid==pid and (st.st_dev,st.st_ino)==self.binary_identity,'exact positively executable owned native descendant')
        g.need(g.proc_limits(pid)==(g.AS_SOFT,g.AS_HARD),'actual same 256MiB soft /1GiB hard AS at sample')
        return {'pid':i.pid,'start':i.start,'sid':i.sid,'pgid':i.pgid,'dev':i.dev,'ino':i.ino}
    def poll(self):
        try:
            self.controller_bound();pid=self.one_child()
            identity=self.child_identity(pid)
            rows=status_fields(read_bounded(f'/proc/{pid}/status',STATUS_MAX))
            g.need(rows['PPid']==self.controller_pid,'actual exact native status parent')
            try:er=env_result(read_bounded(f'/proc/{pid}/environ',ENV_MAX))
            except (OSError,ValueError,UnicodeError,g.Hold):er='unavailable'
            end=self.child_identity(pid);self.controller_bound()
            g.need(end==identity and self.one_child()==pid,'same native and controller identity before/after sample')
            if self.identity is not None and self.identity!=identity:
                self.identity_mismatch=True;self.unavailable+=1;return
            self.identity=identity;self.count+=1;self.env_counts[er]+=1
            for k in self.maxima:self.maxima[k]=max(self.maxima[k],rows[k])
        except (OSError,ValueError,UnicodeError,g.Hold,IndexError):self.unavailable+=1
    def report(self,terminal=None):
        # Only samples tied to the guard's actual positive exec identity may
        # be summarized. No sample is ever needed to turn a HOLD into PASS.
        actual=terminal.get('positive_exec') if type(terminal) is dict else None
        bound=type(actual) is dict and actual.get('identity')==self.identity and self.identity is not None and not self.identity_mismatch and self.count>0
        return {'kind':'samegraph-single-arena-parent-observation-v1',
                'scope':'diagnostic only; sampled by outer CI parent; no native FD, guard or performance claim',
                'allocator_requested':'single-arena',
                'native_live_allocator_env_verified':bound and self.env_counts['match']>0 and self.env_counts['mismatch']==0,
                'native_live_allocator_env_mismatch':bound and self.env_counts['mismatch']>0,
                'supported':bound,'verified_samples':self.count if bound else 0,
                'unavailable_attempts':self.unavailable,
                'native_identity':self.identity if bound else None,
                'sampled_vm_size_max_bytes':self.maxima['VmSize'] if bound else None,
                'sampled_vm_peak_max_bytes':self.maxima['VmPeak'] if bound else None,
                'sampled_native_rss_max_bytes':self.maxima['VmRSS'] if bound else None,
                'sampled_native_threads_max':self.maxima['Threads'] if bound else None,
                'environment_sample_counts':self.env_counts.copy() if bound else None,
                'not_full_peak_measurement':True}

def capture(args,env,cwd,binary):
    """Equivalent owned controller capture, with bounded read-only outer-parent sampling.
    No new child inside guarded controller, no observer thread or native FD.
    Guard's exact capture, deadline, identity and cleanup checks are unchanged.
    """
    start=time.monotonic();deadline=start+g.DEADLINE
    with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,cwd=cwd,close_fds=True) as p, selectors.DefaultSelector() as sel:
        obs=Observer(p.pid,binary)
        buffers={'stdout':bytearray(),'stderr':bytearray()}
        for stream,name in ((p.stdout,'stdout'),(p.stderr,'stderr')):
            fd=stream.fileno();os.set_blocking(fd,False);sel.register(fd,selectors.EVENT_READ,name)
        next_sample=start
        try:
            while sel.get_map() or p.poll() is None:
                now=time.monotonic()
                if now>=deadline:raise subprocess.TimeoutExpired(args,g.DEADLINE)
                if p.poll() is None and now>=next_sample:
                    obs.poll();next_sample=now+SAMPLE_INTERVAL
                for key,_ in sel.select(min(.05,max(0.,deadline-time.monotonic()))):
                    try:b=os.read(key.fd,65536)
                    except BlockingIOError:continue
                    if not b:sel.unregister(key.fd);continue
                    d=buffers[key.data];limit=STDOUT_MAX if key.data=='stdout' else STDERR_MAX
                    g.need(len(d)+len(b)<=limit,'bounded outer controller capture')
                    d.extend(b)
            rc=p.wait(timeout=max(0.,deadline-time.monotonic()))
            g.need(time.monotonic()<deadline,'whole observed controller arm same 180s ceiling')
            return subprocess.CompletedProcess(args,rc,bytes(buffers['stdout']),bytes(buffers['stderr'])),obs
        except BaseException:
            # Same ownership principle as prior subprocess.run timeout:
            # terminate only the direct controller, no guessed native PID,
            # then abandon job; never attempt another arm after failure.
            if p.poll() is None:p.kill()
            p.wait()
            raise
