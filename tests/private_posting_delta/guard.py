"""Validation-only Linux friend test. Direct child, no small AS cap on ASan."""
import hashlib
import os
import pathlib
import resource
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

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def rss(pid):
    status = pathlib.Path(f"/proc/{pid}/status").read_text()
    fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
    return max(int(fields[k].split()[0])*1024 for k in ("VmRSS", "VmHWM"))

def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (WALL, WALL))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16*1024*1024, 16*1024*1024))
    # ASan requires a very large virtual address space; bound actual RSS instead.
    require(resource.getrlimit(resource.RLIMIT_AS)[0] == resource.RLIM_INFINITY,
            "unexpected address-space cap in ASan runner")

def main():
    binary = pathlib.Path(sys.argv[1]).resolve(strict=True)
    before = hashlib.sha256(binary.read_bytes()).hexdigest()
    start = time.monotonic()
    p = subprocess.Popen([str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, bufsize=0, start_new_session=True,
                         preexec_fn=limits)
    fd = None
    peak = 0
    streams = {}
    try:
        fd = os.pidfd_open(p.pid, 0)
        require(os.getpgid(p.pid) == p.pid and
                pathlib.Path(f"/proc/{p.pid}/exe").samefile(binary),
                "direct process identity")
        require(p.poll() is None, "direct test exited before START")
        require(rss(p.pid) <= CAP, "initial RSS cap")
        p.stdin.write(b"START\n")
        p.stdin.close()
        with selectors.DefaultSelector() as sel:
            for fp in (p.stdout, p.stderr):
                streams[fp] = bytearray()
                sel.register(fp, selectors.EVENT_READ)
            while sel.get_map() or p.poll() is None:
                require(time.monotonic()-start <= WALL, "wall cap")
                if p.poll() is None:
                    try:
                        peak = max(peak, rss(p.pid))
                    except (FileNotFoundError, KeyError):
                        require(p.poll() is not None, "RSS identity lost")
                    require(peak <= CAP, "RSS cap")
                    children = pathlib.Path(f"/proc/{p.pid}/task/{p.pid}/children")
                    try:
                        require(not children.read_text().strip(), "unexpected child process")
                    except FileNotFoundError:
                        require(p.poll() is not None, "child identity lost")
                for key, _ in sel.select(0.05):
                    fp=key.fileobj
                    data=os.read(fp.fileno(), 4096)
                    if not data:
                        sel.unregister(fp)
                    else:
                        streams[fp].extend(data)
                        require(len(streams[fp]) <= OUTPUT, "output cap")
                        if fp is p.stdout and b"\n" in streams[fp]:
                            require(streams[fp].startswith(READY), "wrong first READY")
        require(p.wait(timeout=1)==0, "native return code")
        peak = max(peak, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss*1024)
        require(peak <= CAP, "reaped process peak RSS cap")
        require(bytes(streams[p.stdout]) == READY+PASS, "exact protocol output")
        require(bytes(streams[p.stderr]) == b"", "sanitizer or test stderr")
        require(hashlib.sha256(binary.read_bytes()).hexdigest()==before, "binary changed")
        print((READY+PASS).decode(), end="")
        print(f"guard: sha256={before} peak_rss={peak} wall_seconds={time.monotonic()-start:.3f}")
    finally:
        if p.poll() is None:
            if fd is not None:
                try:
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
                except ProcessLookupError:
                    require(p.poll() is not None, "kill identity lost")
            else:
                p.kill()
        p.wait(timeout=5)
        if fd is not None:
            os.close(fd)
        for fp,data in streams.items():
            if fp is p.stderr and data:
                print(bytes(data[:OUTPUT]).decode(errors="replace"), file=sys.stderr)

if __name__=="__main__":
    main()
