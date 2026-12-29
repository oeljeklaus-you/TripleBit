"""Validation-only Linux posting-index fixtures. Fail-closed ASan/UBSan + LSan helper proof."""
import hashlib
import json
import os
import pathlib
import resource
import select
import selectors
import signal
import subprocess
import sys
import time

CAP = 1024 * 1024 * 1024
WALL = 120
OUTPUT = 64 * 1024
READY = b"READY posting-delta-test-v1\n"
PASS = b"PASS exact posting delta caps, reseal, SO/OS, stage/fallback, pinned, blank, numeric and errors\n"
TICKS = os.sysconf("SC_CLK_TCK")

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def fields(pid):
    status = pathlib.Path(f"/proc/{pid}/status").read_text()
    return dict(line.split(":", 1) for line in status.splitlines() if ":" in line)

def details(pid):
    status = fields(pid)
    raw = pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
    inode = pathlib.Path(f"/proc/{pid}/exe").stat()
    return {
        "pid": pid, "ppid": int(status["PPid"]), "tgid": int(status["Tgid"]),
        "pgid": int(raw[2]), "session": int(raw[3]), "start": int(raw[19]),
        "uid": tuple(map(int, status["Uid"].split())),
        "tracer": int(status["TracerPid"]), "exe": (inode.st_dev,inode.st_ino),
        "rss": int(status["VmRSS"].split()[0])*1024,
        "hwm": int(status["VmHWM"].split()[0])*1024,
        "cpu": sum(int(raw[i]) for i in (11,12,13,14))/TICKS,
    }

def children(pid):
    result = set()
    for task in pathlib.Path(f"/proc/{pid}/task").iterdir():
        try:
            result.update(int(x) for x in (task/"children").read_text().split())
        except FileNotFoundError:
            # A disappearing task is not allowed to hide a discovered child.
            require(not task.exists(), "child inventory lost")
    return result

def terminal(fd):
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    return bool(poll.poll(0))

def reaped(fd):
    info = pathlib.Path(f"/proc/self/fdinfo/{fd}").read_text()
    return any(line.split() == ["Pid:", "-1"] for line in info.splitlines())

def validate_helper(parent, helper, observed, descendants, output, pidfd_bound):
    # Only the pinned Clang LSan tracer's exit-phase semantics qualify:
    # same shared executable, one direct child tracing its actual owner.
    require(output == READY+PASS, "child before exact flushed PASS")
    require(observed == {helper["pid"]}, "multiple/unknown children")
    require(pidfd_bound, "missing helper pidfd")
    require(helper["ppid"] == parent["pid"] and helper["tgid"] == helper["pid"],
            "helper owner/thread identity")
    require(helper["pgid"] == parent["pgid"] == parent["pid"] and
            helper["session"] == parent["session"] == parent["pid"], "helper session identity")
    require(helper["uid"] == parent["uid"], "helper UID identity")
    require(helper["exe"] == parent["exe"], "helper executable identity")
    require(parent["tracer"] == helper["pid"], "missing live tracer identity")
    require(not descendants, "helper has descendants")
    require(max(parent["rss"],parent["hwm"])+max(helper["rss"],helper["hwm"]) <= CAP,
            "aggregate RSS cap")
    require(parent["cpu"]+helper["cpu"] <= WALL, "aggregate CPU cap")

def terminal_transition_eligible(output, bound, observed, helper_pid, direct_fd, helper_fd, missing_direct):
    require(output == READY+PASS, "terminal transition before exact PASS")
    require(bound and helper_pid is not None and observed == {helper_pid},
            "terminal transition without sole positive helper identity")
    require(direct_fd and helper_fd and missing_direct,
            "terminal transition without bound pidfds and missing direct proc entry")

def terminal_transition_complete(helper_terminal, helper_reaped, direct_terminal,
                                 direct_reaped, rc, inside_wall):
    require(helper_terminal and helper_reaped and direct_terminal and direct_reaped and
            rc == 0 and inside_wall, "incomplete terminal proof")

def wait_terminal(fd, absolute_deadline):
    # A short fail-closed readiness observation, not a new wall allowance.
    limit = min(absolute_deadline, time.monotonic()+0.05)
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    while not terminal(fd):
        remaining = limit-time.monotonic()
        require(remaining > 0, "direct terminal pidfd readiness timeout")
        poll.poll(int(remaining*1000))
    require(time.monotonic()<=absolute_deadline, "terminal transition wall cap")

def authorize_exit(output, error, active, already_sent):
    require(output==READY+PASS and not error and not active and not already_sent,
            "EXIT gate requires exact PASS, empty stderr, no child and unsent gate")

def self_test():
    parent = dict(pid=11,ppid=1,tgid=11,pgid=11,session=11,start=10,
                  uid=(1,1,1,1),tracer=12,exe=(2,3),rss=100,hwm=100,cpu=1)
    helper = dict(pid=12,ppid=11,tgid=12,pgid=11,session=11,start=11,
                  uid=(1,1,1,1),tracer=0,exe=(2,3),rss=100,hwm=100,cpu=1)
    validate_helper(parent,helper,{12},set(),READY+PASS,True)
    invalid = [
        (parent,helper,{12},set(),READY,True),
        (parent,helper,{12,13},set(),READY+PASS,True),
        (parent,dict(helper,ppid=10),{12},set(),READY+PASS,True),
        (parent,dict(helper,pgid=12),{12},set(),READY+PASS,True),
        (parent,dict(helper,session=12),{12},set(),READY+PASS,True),
        (parent,dict(helper,uid=(2,2,2,2)),{12},set(),READY+PASS,True),
        (parent,dict(helper,exe=(2,4)),{12},set(),READY+PASS,True),
        (dict(parent,tracer=0),helper,{12},set(),READY+PASS,True),
        (parent,helper,{12},{13},READY+PASS,True),
        (parent,helper,{12},set(),READY+PASS,False),
        (parent,dict(helper,hwm=CAP),{12},set(),READY+PASS,True),
        (parent,dict(helper,cpu=WALL),{12},set(),READY+PASS,True),
    ]
    for args in invalid:
        try:
            validate_helper(*args)
        except RuntimeError:
            continue
        raise AssertionError("adverse helper identity accepted")
    print("guard identity controls: 1 positive, 12 rejected")
    eligibility = (READY+PASS, True, {12}, 12, True, True, True)
    terminal_transition_eligible(*eligibility)
    terminal_transition_complete(True,True,True,True,0,True)
    adverse_eligible = [
        (READY,True,{12},12,True,True,True),
        (READY+PASS,False,{12},12,True,True,True),
        (READY+PASS,True,{12,13},12,True,True,True),
        (READY+PASS,True,set(),None,True,True,True),
        (READY+PASS,True,{12},12,False,True,True),
        (READY+PASS,True,{12},12,True,False,True),
        (READY+PASS,True,{12},12,True,True,False),
    ]
    adverse_terminal = [
        (False,True,True,True,0,True),
        (True,False,True,True,0,True),
        (True,True,False,True,0,True),
        (True,True,True,False,0,True),
        (True,True,True,True,1,True),
        (True,True,True,True,0,False),
    ]
    for fn, cases in ((terminal_transition_eligible,adverse_eligible),
                      (terminal_transition_complete,adverse_terminal)):
        for args in cases:
            try:
                fn(*args)
            except RuntimeError:
                continue
            raise AssertionError("adverse terminal transition accepted")
    print("guard terminal controls: 2 positive, 13 rejected")
    authorize_exit(READY+PASS,b"",set(),False)
    for args in ((READY,b"",set(),False),(READY+PASS,b"failure",set(),False),
                 (READY+PASS,b"",{12},False),(READY+PASS,b"",set(),True)):
        try:
            authorize_exit(*args)
        except RuntimeError:
            continue
        raise AssertionError("adverse EXIT gate accepted")
    print("guard EXIT controls: 1 positive, 4 rejected")


def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (WALL, WALL))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16*1024*1024, 16*1024*1024))
    # ASan requires a large virtual address space; actual RSS is bounded.
    require(resource.getrlimit(resource.RLIMIT_AS)[0] == resource.RLIM_INFINITY,
            "unexpected address-space cap in ASan runner")

def main():
    global READY,PASS
    require(len(sys.argv)==3,"usage: guard.py fixture caps|degree")
    mode=sys.argv[2]
    require(mode in ("caps","degree"),"unexpected fixture mode")
    if mode=="degree":
        READY=b"READY posting-degree-test-v1\n"
        PASS=b"PASS exact degree-only posting, buffers, generic fallback and invariants\n"
    self_test()
    binary = pathlib.Path(sys.argv[1]).resolve(strict=True)
    before = hashlib.sha256(binary.read_bytes()).hexdigest()
    inode = binary.stat()
    start = time.monotonic()
    p = subprocess.Popen([str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, bufsize=0, start_new_session=True,
                         preexec_fn=limits)
    fd = hfd = None
    helper_pid = helper_start = None
    bound = False
    exit_sent = False
    peak = helper_peak = 0
    streams = {}
    observed = set()
    diagnostic = {}
    try:
        fd = os.pidfd_open(p.pid, 0)
        direct = details(p.pid)
        require(direct["ppid"] == os.getpid() and direct["tgid"] == p.pid and
                direct["pgid"] == direct["session"] == p.pid and
                direct["exe"] == (inode.st_dev,inode.st_ino) and
                direct["uid"] == tuple(map(int,fields(os.getpid())["Uid"].split())),
                "direct process identity")
        require(p.poll() is None and not terminal(fd), "direct test exited before START")
        require(max(direct["rss"],direct["hwm"])<=CAP and direct["cpu"]<=WALL and
                not children(p.pid), "initial process guard")
        p.stdin.write(b"START\n")
        with selectors.DefaultSelector() as sel:
            for fp in (p.stdout, p.stderr):
                streams[fp] = bytearray()
                os.set_blocking(fp.fileno(), False)
                sel.register(fp, selectors.EVENT_READ)
            def drain(timeout):
                for key,_ in sel.select(timeout):
                    fp=key.fileobj
                    while True:
                        try:
                            data=os.read(fp.fileno(),4096)
                        except BlockingIOError:
                            break
                        if not data:
                            sel.unregister(fp)
                            break
                        streams[fp].extend(data)
                        require(len(streams[fp])<=OUTPUT,"output cap")
                        if fp is p.stdout:
                            require((READY+PASS).startswith(streams[fp]),"unexpected protocol output")
            while sel.get_map() or p.poll() is None:
                require(time.monotonic()-start<=WALL,"wall cap")
                # Drain the flushed terminal marker before inspecting descendants.
                drain(0.001 if bytes(streams[p.stdout])==READY+PASS else 0.02)
                if p.poll() is not None:
                    break
                try:
                    parent=details(p.pid)
                    active=children(p.pid)
                except (FileNotFoundError,KeyError,ProcessLookupError) as exc:
                    if p.poll() is not None:
                        break
                    # Observed hosted exit race: /proc/<owned PID>/exe can
                    # vanish during teardown before the direct wait is ready.
                    # ONLY that exact disappearing proc entry after positive
                    # helper proof and flushed PASS can enter terminal wait.
                    missing_direct = (isinstance(exc, FileNotFoundError) and
                        exc.filename in (f"/proc/{p.pid}/exe",f"/proc/{p.pid}/status"))
                    require(exit_sent,"terminal transition without observer-authorized EXIT")
                    terminal_transition_eligible(bytes(streams[p.stdout]),bound,observed,
                        helper_pid,fd is not None,hfd is not None,missing_direct)
                    require(terminal(hfd) and reaped(hfd),"helper not terminal and owner-reaped")
                    wait_terminal(fd,start+WALL)
                    remaining=start+WALL-time.monotonic()
                    require(remaining>0,"terminal transition wall cap")
                    rc=p.wait(timeout=min(remaining,0.05))
                    terminal_transition_complete(terminal(hfd),reaped(hfd),
                        terminal(fd),reaped(fd),rc,time.monotonic()<=start+WALL)
                    diagnostic["direct_exit_race"]="bound pidfds terminal/reaped, rc=0"
                    # The common final checks below are still mandatory.
                    break
                require(parent["start"]==direct["start"] and parent["exe"]==direct["exe"] and
                        parent["pgid"]==direct["pgid"] and parent["uid"]==direct["uid"],
                        "direct identity changed")
                peak=max(peak,parent["hwm"],parent["rss"])
                require(peak+helper_peak<=CAP and parent["cpu"]<=WALL,"direct aggregate guard")
                if active:
                    observed.update(active)
                    diagnostic={"observed":sorted(observed),"parent":parent,
                                "postpass":bytes(streams[p.stdout])==READY+PASS,
                                "exit_sent":exit_sent}
                    require(len(observed)==len(active)==1,"multiple/unknown children")
                    require(exit_sent,"child before observer-authorized EXIT")
                    require(bytes(streams[p.stdout])==READY+PASS,"child before exact flushed PASS")
                    pid=next(iter(active))
                    if hfd is None:
                        hfd=os.pidfd_open(pid,0)
                        helper_pid=pid
                    require(pid==helper_pid,"helper identity changed")
                    # A newly cloned tracer may not yet have attached. Require
                    # positive live tracer identity within a short bounded window;
                    # disappearance before proof remains HOLD, not a pass.
                    proof_deadline=min(start+WALL,time.monotonic()+0.05)
                    while True:
                        require(time.monotonic()<=proof_deadline,"helper live proof deadline")
                        if terminal(hfd):
                            require(bound,"helper exited before live proof")
                            # A verified tracer may be a zombie briefly before
                            # its owner calls waitpid. No live identity is waived.
                            break
                        try:
                            h=details(pid)
                            parent=details(p.pid)
                            descendants=children(pid)
                        except (FileNotFoundError,KeyError,ProcessLookupError):
                            require(bound and terminal(hfd),"helper live identity lost")
                            break
                        diagnostic={"observed":sorted(observed),"parent":parent,
                                    "helper":h,"descendants":sorted(descendants),"postpass":True}
                        require(h["ppid"]==p.pid and h["pgid"]==p.pid and
                                h["session"]==p.pid and h["exe"]==direct["exe"] and
                                h["uid"]==direct["uid"] and not descendants,
                                "unverified helper identity")
                        require(helper_start is None or h["start"]==helper_start,
                                "helper PID rebound")
                        helper_start=h["start"]
                        helper_peak=max(helper_peak,h["hwm"],h["rss"])
                        peak=max(peak,parent["hwm"],parent["rss"])
                        require(peak+helper_peak<=CAP and parent["cpu"]+h["cpu"]<=WALL,
                                "aggregate process guard")
                        if parent["tracer"]==pid:
                            validate_helper(parent,h,active,descendants,bytes(streams[p.stdout]),True)
                            bound=True
                            break
                        if bound:
                            # The positively identified tracer detaches before
                            # its owner waits. No new identity is accepted.
                            break
                        time.sleep(0.001)
                elif hfd is not None:
                    require(bound and terminal(hfd),"helper escaped owned child inventory")
                    # Final acceptance below checks that the exact pidfd was
                    # owner-reaped rather than merely exited.
                elif not exit_sent and bytes(streams[p.stdout])==READY+PASS:
                    # No timing inference: the test has to wait on stdin until
                    # we record PASS, see no child, and authorize native exit.
                    authorize_exit(bytes(streams[p.stdout]),bytes(streams[p.stderr]),active,exit_sent)
                    require(p.stdin.write(b"EXIT\n")==5,"EXIT gate write")
                    exit_sent=True
                    p.stdin.close()
            # A very fast or ambiguously observed helper is NOT certified.
            require(exit_sent and bound and hfd is not None and terminal(hfd) and reaped(hfd),
                    "no positively bound and owner-reaped LSan helper")
            drain(0)
            require(not sel.get_map(),"unclosed native output streams")
        require(p.wait(timeout=1)==0 and terminal(fd) and reaped(fd),"native return/reap")
        usage=resource.getrusage(resource.RUSAGE_CHILDREN)
        peak=max(peak,usage.ru_maxrss*1024)
        require(peak+helper_peak<=CAP and usage.ru_utime+usage.ru_stime<=WALL,
                "reaped aggregate RSS/CPU cap")
        require(bytes(streams[p.stdout])==READY+PASS,"exact protocol output")
        require(bytes(streams[p.stderr])==b"","sanitizer or test stderr")
        require(hashlib.sha256(binary.read_bytes()).hexdigest()==before,"binary changed")
        require(time.monotonic()-start<=WALL,"final wall cap")
        print((READY+PASS).decode(),end="")
        print(f"guard: sha256={before} aggregate_peak_rss={peak+helper_peak} "
              f"cpu_seconds={usage.ru_utime+usage.ru_stime:.3f} wall_seconds={time.monotonic()-start:.3f} "
              "positively_bound_owner_reaped_tracer=1 observer_authorized_exit=1")
    except BaseException:
        print("guard HOLD evidence:",json.dumps(diagnostic,sort_keys=True)[:4096],file=sys.stderr)
        raise
    finally:
        if p.poll() is None:
            # Session was created exclusively for this owned test; never signal
            # an unrelated process group or a guessed numeric helper PID.
            try:
                if fd is not None and os.getpgid(p.pid)==p.pid:
                    os.killpg(p.pid,signal.SIGKILL)
                elif fd is not None:
                    signal.pidfd_send_signal(fd,signal.SIGKILL)
                else:
                    p.kill()
            except ProcessLookupError:
                require(p.poll() is not None,"owned direct exit identity lost")
        p.wait(timeout=5)
        if hfd is not None and not terminal(hfd):
            # Only a previously positively bound, exact pidfd can be signalled
            # if the direct owner is already gone. The run remains HOLD.
            require(bound,"live unverified helper after direct termination")
            signal.pidfd_send_signal(hfd,signal.SIGKILL)
            poll=select.poll();poll.register(hfd,select.POLLIN)
            require(bool(poll.poll(5000)),"owned helper failed bounded termination")
        for owned in (hfd,fd):
            if owned is not None:
                os.close(owned)
        if p.stdin and not p.stdin.closed:
            p.stdin.close()
        # Drain bounded evidence only after failure/termination; this cannot
        # turn a rejected execution into a pass or supply helper identity.
        for fp,data in streams.items():
            if fp is p.stderr:
                while len(data)<OUTPUT:
                    try:
                        chunk=os.read(fp.fileno(),min(4096,OUTPUT-len(data)))
                    except (BlockingIOError,OSError,ValueError):
                        break
                    if not chunk:break
                    data.extend(chunk)
                if data:
                    print(bytes(data[:OUTPUT]).decode(errors="replace"),file=sys.stderr)

if __name__=="__main__":
    if sys.argv[1:]==["--self-test"]:
        self_test()
    else:
        main()
