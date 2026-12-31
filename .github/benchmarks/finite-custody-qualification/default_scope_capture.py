"""Read-only exact additional default16 owned scope witness, no added ptrace or process."""
import dataclasses,os,resource,select,time
import recovery_guard as g
import default_scope_observer as o
def supervisor():
    lim=resource.getrlimit(resource.RLIMIT_STACK)
    g.need(lim==(o.STACK,resource.RLIM_INFINITY),'actual supervisor same Release stack policy')
    names=sorted(os.environ);o.names_ok(names);return {'stack':[lim[0],'unlimited'],'env_names':names}
def capture(d,stage):
    g.need(stage in ('preexec','live-before-grant','kernel-exit-stop') and len(d.default_scope_records)==('preexec','live-before-grant','kernel-exit-stop').index(stage),'exact ordered scope observation')
    pid=d.pid;parent=os.getpid()
    g.need(type(pid) is int and pid>0 and d.identity.pid==pid and not d.reaped,'exact current owned child')
    begin=time.monotonic()-d.state.start
    def identity():
        observed=g.proc_identity(pid,d.identity.dev,d.identity.ino)
        info=g.proc_bytes(f'/proc/self/fdinfo/{d.pidfd}').decode('ascii')
        g.exit_pidfd_binding(info.encode('ascii'),pid)
        pol=select.poll();pol.register(d.pidfd,select.POLLIN);ev=pol.poll(0)
        tasks=sorted(int(t) for t in os.listdir(f'/proc/{pid}/task'));owned=sorted(g.proc_children(parent));desc=sorted(g.proc_children(pid))
        g.need(observed==d.identity and g.check_pidfd(d.pidfd,pid) and ev==[] and tasks==owned==[pid] and desc==[],'same exact live owned PIDFD before/after scope read')
        if stage!='preexec':
            exe=os.stat(f'/proc/{pid}/exe');g.need((exe.st_dev,exe.st_ino)==(observed.dev,observed.ino),'same actual postexec inode for scope')
        return {'identity':dataclasses.asdict(observed),'parent':parent,'pidfd':d.pidfd,'fdinfo':info,'events':[],'tasks':tasks,'owned':owned,'descendants':desc}
    a=identity()
    limits=o.parse_limits(g.proc_bytes(f'/proc/{pid}/limits'))
    raw=g.proc_bytes(f'/proc/{pid}/environ');names=o.parse_env(raw)
    b=identity();g.need(a==b and time.monotonic()<d.state.end-g.CLEANUP_RESERVE,'unchanged scope identity and original deadline')
    # Persist only names, length and digest; never actual environment values.
    d.default_scope_records.append({'stage':stage,**a,**limits,'env_names':names,'env_bytes':len(raw),'env_sha256':g.sha(raw),'begin_elapsed_s':begin,'end_elapsed_s':time.monotonic()-d.state.start})
def witness(d):
    return {'kind':o.KIND,'supervisor_before':d.default_scope_before,'supervisor_after':d.default_scope_after,'records':d.default_scope_records}
