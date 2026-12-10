"""Opt-in owner of a version-pinned, read-only traversal helper."""

from collections import Counter
from pathlib import Path
from threading import Event, Lock, Thread
import os
import re
import selectors
import subprocess
import time


class _IndexBudgetExceeded(OSError):
    pass


class _Worker:
    MAX_RESULT = 1024 * 1024

    def __init__(self, command):
        self.lease = Lock()
        self.buffer = bytearray()
        self.version = None
        self.started = time.monotonic()
        self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, bufsize=0)
        try:
            os.set_blocking(self.child.stdin.fileno(), False)
            os.set_blocking(self.child.stdout.fileno(), False)
        except BaseException:
            self.close()
            raise

    def warmed(self):
        frame = self._read_frame(0, 64, poll=True)
        if frame is None:
            return False
        if frame == b"UNAVAILABLE\tINDEX_BUDGET":
            raise _IndexBudgetExceeded
        if not re.fullmatch(rb"READY\t[0-9]+-[0-9]+", frame):
            raise OSError("bad worker handshake")
        self.version = frame[6:]
        return True

    def _read_frame(self, deadline, limit, *, poll=False):
        stream = self.child.stdout.fileno()
        with selectors.DefaultSelector() as sel:
            sel.register(stream, selectors.EVENT_READ)
            while True:
                end = self.buffer.find(b"\n")
                if end >= 0:
                    if end > limit or end + 1 != len(self.buffer):
                        raise OSError("invalid worker frame")
                    value = bytes(self.buffer[:end])
                    self.buffer.clear()
                    return value
                if len(self.buffer) > limit:
                    raise OSError("oversized worker frame")
                remaining = deadline - time.monotonic()
                if not poll and remaining <= 0:
                    raise TimeoutError
                if not sel.select(0 if poll else remaining):
                    if poll:
                        return None
                    raise TimeoutError
                try:
                    chunk = os.read(stream, min(65536, limit + 1 - len(self.buffer)))
                except BlockingIOError:
                    continue
                if not chunk:
                    raise OSError("worker pipe closed")
                self.buffer.extend(chunk)

    def _write_frame(self, frame, deadline):
        stream = self.child.stdin.fileno()
        with selectors.DefaultSelector() as sel:
            sel.register(stream, selectors.EVENT_WRITE)
            while frame:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not sel.select(remaining):
                    raise TimeoutError
                try:
                    n = os.write(stream, frame)
                except BlockingIOError:
                    continue
                frame = frame[n:]

    def query(self, frame, deadline, control):
        attached = False
        try:
            if self.child.poll() is not None:
                return None, "helper_error"
            if control is not None:
                control.attach(self.child)
                attached = True
            self._write_frame(frame, deadline)
            value = self._read_frame(deadline, self.MAX_RESULT - 1)
            if value == b"FALLBACK":
                return None, "helper_declined"
            if not value.startswith(b"{") or not value.endswith(b',"version":"' + self.version + b'"}'):
                raise OSError("bad worker response or version")
            return value + b"\n", "memory"
        except TimeoutError:
            # No later query can consume a response whose deadline has expired.
            self.stop()
            raise
        except OSError:
            self.stop()
            return None, "helper_error"
        finally:
            if attached:
                control.detach()

    def stop(self):
        if self.child.poll() is None:
            self.child.kill()

    def close(self):
        self.stop()
        self.child.wait()
        self.child.stdin.close()
        self.child.stdout.close()


class MemoryExplorer:
    """Warm and swap helpers off the request path; keep admitted reads pinned."""

    MAX_FRAME = 8192
    POLL_SECONDS = 0.1
    WARMUP_SECONDS = 120
    MAX_WORKERS = 2

    def __init__(self, executable, dataset, predicates, index_mib, graph=None):
        binary = str(Path(executable).resolve(strict=True))
        self.predicates = tuple(sorted(predicates))
        self.graph = graph
        self.head = dataset / "HEAD"
        self.command = [binary, str(dataset), self.predicates[0], str(index_mib)]
        if graph is not None or len(self.predicates) > 1:
            self.command.append(graph or "")  # Existing singleton worker argv stays unchanged.
        self.command.extend(self.predicates[1:])
        self._lock = Lock()
        self._stop = Event()
        self._active = None
        self._building = None
        self._retired = []
        self._generation = None
        self._retry_at = 0
        self._retry_delay = 1
        self._index_budget = index_mib * 1024 * 1024
        self._builds = Counter()
        self._retirements = Counter()
        self._supervisor = Thread(target=self._supervise, name="triplebit-memory", daemon=True)
        self._supervisor.start()

    def _request(self, args):
        # Inputs come from exploration_args, which validates syntax and numeric limits.
        if len(args) < 3 or args[0] == args[1]:
            return None
        opts = {}
        predicates = []
        it = iter(args[2:])
        for flag in it:
            if flag == "--with-version":
                continue
            if flag not in ("--graph", "--predicate", "--direction", "--max-edges", "--max-hops", "--expect-version"):
                return None  # Never reinterpret an all-graph or unsupported request.
            value = next(it, None)
            if value is None:
                return None
            if flag == "--predicate":
                predicates.append(value)
                continue
            if flag in opts:
                return None
            opts[flag] = value
        if opts.get("--graph") != self.graph or tuple(sorted(predicates)) != self.predicates:
            return None
        fields = [*args[:2], opts["--direction"], opts["--max-edges"], opts["--max-hops"],
                  opts.get("--expect-version", "-")]
        if any(not f or any(c in f for c in "\t\r\n\0") for f in fields):
            return None
        frame = "\t".join(fields).encode("utf-8") + b"\n"
        return frame if len(frame) <= self.MAX_FRAME else None

    def _fingerprint(self):
        # HEAD is atomically replaced by the engine; its identity is only a
        # rebuild signal, not a version token. The helper still pins and
        # validates the actual catalog version for every request.
        try:
            st = self.head.stat()
            return (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_ctime_ns, st.st_size)
        except OSError:
            return None

    def _back_off(self, now):
        self._retry_at = now + self._retry_delay
        self._retry_delay = min(30, self._retry_delay * 2)

    def _retire_active(self, reason):
        # Count removal from admission once, even if no scrape observes this
        # helper draining. An already-admitted read still owns its lease.
        self._retired.append(self._active)
        self._active = None
        self._retirements[reason] += 1

    def _tick(self, now):
        generation = self._fingerprint()
        if generation != self._generation:
            self._generation = generation
            if self._active is not None:
                self._retire_active("version_changed")
            if self._building is not None:
                self._builds["superseded"] += 1
                self._building.close()
                self._building = None
            self._retry_at = 0
            self._retry_delay = 1

        if self._active is not None and self._active.child.poll() is not None:
            self._retire_active("helper_exited")
            self._back_off(now)

        draining = []
        for worker in self._retired:
            if worker.lease.acquire(blocking=False):
                try:
                    # No new query can discover a retired helper.
                    worker.close()
                finally:
                    worker.lease.release()
            else:
                draining.append(worker)
        self._retired = draining

        if self._building is not None:
            failed = None
            try:
                code = self._building.child.poll()
                if code == 3:
                    raise _IndexBudgetExceeded
                if code is not None:
                    raise OSError("worker exited during warm-up")
                if now - self._building.started >= self.WARMUP_SECONDS:
                    raise TimeoutError
                if self._building.warmed():
                    # If a new HEAD arrived while opening the graph, discard
                    # this build at the next tick, never advertise it.
                    if self._fingerprint() == generation:
                        self._active, self._building = self._building, None
                        self._retry_at = 0
                        self._retry_delay = 1
                        self._builds["ready"] += 1
                    return
            except _IndexBudgetExceeded:
                failed = "budget_rejected"
            except TimeoutError:
                failed = "timeout"
            except OSError:
                failed = "budget_rejected" if self._building.child.poll() == 3 else "failed"
            if failed is not None:
                self._builds[failed] += 1
                self._building.close()
                self._building = None
                self._back_off(now)

        # Two helper processes maximum, including every draining or
        # warming generation. Sustained commits can fall back indefinitely.
        if (generation is not None and self._active is None and self._building is None
                and len(self._retired) < self.MAX_WORKERS and now >= self._retry_at):
            try:
                self._building = _Worker(self.command)
            except OSError:
                self._builds["failed"] += 1
                self._back_off(now)

    def status(self):
        with self._lock:
            live = self._active is not None and self._active.child.poll() is None
            state = ("ready" if live else "building" if self._building is not None else
                     "backoff" if time.monotonic() < self._retry_at else "waiting")
            return {"state": state, "budget": self._index_budget, "builds": dict(self._builds),
                    "retirements": dict(self._retirements),
                    "helpers": {"active": int(live), "building": int(self._building is not None),
                                "retired": len(self._retired)}}

    def _supervise(self):
        while not self._stop.is_set():
            with self._lock:
                self._tick(time.monotonic())
            self._stop.wait(self.POLL_SECONDS)

    def query(self, args, deadline, control):
        frame = self._request(args)
        if frame is None:
            return None, "request_ineligible"
        if not self._lock.acquire(blocking=False):
            return None, "helper_busy"
        try:
            worker = self._active
            if worker is None:
                return None, "not_ready"
            if not worker.lease.acquire(blocking=False):
                return None, "helper_busy"  # Do not wait for a helper or a rebuild.
        finally:
            self._lock.release()
        try:
            return worker.query(frame, deadline, control)
        finally:
            worker.lease.release()

    def close(self):
        self._stop.set()
        self._supervisor.join()
        # Endpoint closes its request pools before closing the supervisor.
        for worker in (self._active, self._building, *self._retired):
            if worker is not None:
                worker.close()
        self._active = self._building = None
        self._retired.clear()
