"""Single fixed U-S-diagnostic evidence recorder. No process or native actions."""
import math, os, pathlib, stat, time
import recovery_guard as g
import finite_admission as c
ROLE='U-S-diagnostic'
INDEX=0
CHILD_LIMIT=16*1024
CHILD_TOTAL=96*1024
OUTER_LIMIT=4*1024
OUTER_TOTAL=8*1024
STAGES=('guard-entry','driver-ready','grant-eof','kernel-exit-stop')
def owner_directory(path):
    path=pathlib.Path(path)
    z=path.lstat()
    g.need(path.resolve(strict=True)==path and stat.S_ISDIR(z.st_mode) and z.st_uid==os.getuid() and stat.S_IMODE(z.st_mode)==0o700,'exact owned diagnostic directory')
    return path
def bounded_bytes(record,limit):
    raw=g.canon(record)+b'\n'
    g.need(0<len(raw)<=limit,'bounded canonical diagnostic record')
    return raw
def observed_identity(d):
    i=d.identity
    return None if i is None else {'pid':i.pid,'start':i.start,'sid':i.sid,'pgid':i.pgid,'dev':i.dev,'ino':i.ino}
def driver_snapshot(d):
    # All values below are already observed by the unchanged guard. No proc,
    # signal, wait, descriptor, clock-domain, or native query is performed.
    st=d.state
    return {'guard_start_s':st.start,'guard_end_s':st.end,
        'phase':st.phase,'executed':st.executed,'work_granted':st.work_granted,
        'identity':observed_identity(d),'pid':d.pid,'pidfd_number':d.pidfd,
        'reaped':d.reaped,'exitcode':d.code,
        'last_wait_event':d.diagnostic_wait_event,
        'stream_sizes':[len(x) for x in (d.out,d.err,d.status)],
        'stream_sha256':[g.sha(x) for x in (d.out,d.err,d.status)],
        'maps_samples':d.maps_samples,
        'maps_sha256':[None if x is None else g.sha(g.canon(x)) for x in (d.maps_initial,d.maps_last,d.maps_stop)],
        'peak_aggregate_rss':st.peak,'workspace_free_min':st.min_work,
        'tmp_free_min':st.min_tmp,'scratch_peak':st.peak_scratch}
def error_detail(e):
    # Keep exact observed OS detail; no raw proc/maps/stream or traceback.
    detail=g.os_error_detail(e)
    message=repr(e)
    g.need(len(message)<=4096 and (detail is None or detail['path'] is None or len(detail['path'])<=4096),'bounded exact primary exception')
    return {'type':type(e).__name__,'repr':message,'os_error':detail}
class Recorder:
    def __init__(self,proof,output,binding,parent_start_s,initial_scratch):
        self.proof=owner_directory(proof)
        self.output=pathlib.Path(output)
        self.inner=self.output/'first-error-diagnostic'
        self.binding=binding
        self.parent_start=parent_start_s;self.initial_scratch=initial_scratch
        g.need(type(initial_scratch) is int and 0<=initial_scratch<=g.SCRATCH_MAX-CHILD_TOTAL-OUTER_TOTAL,'existing observed workspace and reserved diagnostic bytes')
        g.need(binding['role']==ROLE and binding['index']==INDEX and type(parent_start_s) in (int,float) and math.isfinite(parent_start_s) and parent_start_s>0,'fixed role and outer monotonic clock')
        self.driver=None
        self.last=None;self.stage_index=0;self.total=0
        self.error_attempted=False;self.io_failed=False
    def _admit_time(self):
        now=time.monotonic()
        end=self.parent_start+g.DEADLINE
        if self.driver is not None:end=min(end,self.driver.state.end)
        g.need(now<end-g.CLEANUP_RESERVE,'unchanged diagnostic deadline and cleanup reserve')
        return now
    def _write(self,name,payload,where):
        # Explicitly no retries or grace if a deadline or write fails.
        now=self._admit_time()
        record={'kind':'finite-first-error-child-v1','binding':self.binding,
            'stage':name,'observed_monotonic_s':now,'outer_elapsed_s':now-self.parent_start,
            'previous_sha256':self.last,'payload':payload}
        raw=bounded_bytes(record,CHILD_LIMIT)
        observed=self.initial_scratch if self.driver is None else max(self.initial_scratch,self.driver.state.peak_scratch)
        g.need(self.total+len(raw)<=CHILD_TOTAL and observed+self.total+len(raw)+OUTER_TOTAL<=g.SCRATCH_MAX,'whole child diagnostic cap inside original observed scratch bound')
        self._admit_time()
        self.total+=len(raw)
        c.write_sealed(where/f'first-error-{name}.json',raw,CHILD_LIMIT)
        self.last=g.sha(raw)
        self._admit_time()
    def stage(self,name,d=None,payload=None):
        g.need(self.stage_index<len(STAGES) and name==STAGES[self.stage_index] and not self.error_attempted and not self.io_failed,'exact ordered diagnostic stage')
        try:
            if name=='driver-ready':self.driver=d
            self._admit_time()
            if name=='driver-ready':
                self.inner.mkdir(mode=0o700)
                owner_directory(self.inner)
            self._admit_time()
            if name!='guard-entry':
                g.need(d is self.driver and d is not None,'one actual driver')
                snap=driver_snapshot(d)
            else:snap=None
            self._write(name,{'driver':snap,'event':payload},self.proof if name=='guard-entry' else self.inner)
            self.stage_index+=1
        except BaseException:
            self.io_failed=True
            raise
    def first_error(self,e,location,d=None):
        # Best effort once; original exception remains in original caller.
        # Any partial/unsealed/missing evidence is HOLD, never absence proof.
        if self.error_attempted or self.io_failed:return
        self.error_attempted=True
        try:
            d=self.driver if d is None else d
            self._admit_time()
            snap=None if d is None else driver_snapshot(d)
            where=self.proof if self.driver is None else self.inner
            self._write('first-error',{'driver':snap,'event':{'location':location,'error':error_detail(e)}},where)
        except BaseException:self.io_failed=True
def outer_record(directory,name,binding,payload):
    # The caller uses this only before the unchanged subprocess.run and in
    # its actual TimeoutExpired handler after kill/reap. No process actions.
    g.need(name in ('launch','timeout'),'exact outer stage')
    owner_directory(directory)
    raw=bounded_bytes({'kind':'finite-first-error-outer-v1','stage':name,'binding':binding,'payload':payload},OUTER_LIMIT)
    c.write_sealed(directory/f'{name}.json',raw,OUTER_LIMIT)
    return g.sha(raw)
def timeout_payload(exc,requested_s,started_s,dispatch_s,end_s,expected_argv):
    # subprocess.run returns/raises only after its existing timeout handling.
    # No raw controller output is stored or interpreted as native output.
    out=exc.stdout or b'';err=exc.stderr or b''
    g.need(type(out) is bytes and type(err) is bytes and all(type(x) in (int,float) and math.isfinite(x) for x in (requested_s,started_s,dispatch_s,end_s)) and 0<started_s<=dispatch_s<end_s==started_s+g.DEADLINE and requested_s==min(g.DEADLINE,end_s-dispatch_s) and exc.timeout==requested_s and exc.cmd==expected_argv,'actual bounded subprocess timeout with original absolute dispatch deadline')
    g.need(len(out)<=g.MIB and len(err)<=g.MIB,'bounded controller timeout evidence')
    now=time.monotonic()
    g.need(now>=end_s,'actual observation no earlier than original absolute timeout')
    return {'kind':type(exc).__name__,'requested_s':requested_s,'started_monotonic_s':started_s,
            'dispatch_monotonic_s':dispatch_s,'absolute_deadline_s':end_s,'actual_argv_sha256':g.sha(g.canon(exc.cmd)),
            'observed_monotonic_s':now,'elapsed_s':now-started_s,
            'controller_stream_sizes':[len(out),len(err)],'controller_stream_sha256':[g.sha(out),g.sha(err)]}
