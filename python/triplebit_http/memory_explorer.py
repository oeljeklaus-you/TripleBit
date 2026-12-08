"""Opt-in owner of a version-pinned, read-only traversal helper."""

from pathlib import Path
from threading import Lock
import os
import selectors
import subprocess
import time


class MemoryExplorer:
    MAX_FRAME = 8192
    MAX_RESULT = 1024 * 1024

    def __init__(self, executable, dataset, predicate, index_mib):
        binary = str(Path(executable).resolve(strict=True))
        self.predicate = predicate
        self.lock = Lock()
        self.buffer = bytearray()
        self.ready = False
        # A failed warm-up (including an over-budget or overlay snapshot) leaves all reads on disk.
        self.child = subprocess.Popen([binary, str(dataset), predicate, str(index_mib)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, bufsize=0)
        os.set_blocking(self.child.stdin.fileno(), False)
        os.set_blocking(self.child.stdout.fileno(), False)

    def _request(self, args):
        # Inputs come from exploration_args, which validates syntax and numeric limits.
        if len(args) < 3:
            return None
        opts = {}
        it = iter(args[2:])
        for flag in it:
            if flag == "--with-version":
                continue
            if flag not in ("--predicate", "--direction", "--max-edges", "--max-hops", "--expect-version"):
                return None  # named graph, all graphs, or a new option: never broaden it
            opts[flag] = next(it, None)
        if opts.get("--predicate") != self.predicate:
            return None
        fields = [*args[:2], opts["--direction"], opts["--max-edges"], opts["--max-hops"],
                  opts.get("--expect-version", "-")]
        if any(not f or any(c in f for c in "\t\r\n\0") for f in fields):
            return None
        frame = "\t".join(fields).encode("utf-8") + b"\n"
        return frame if len(frame) <= self.MAX_FRAME else None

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

    def query(self, args, deadline, control):
        frame = self._request(args)
        if frame is None or not self.lock.acquire(blocking=False):
            return None  # existing HTTP admission controls bound fallback; don't queue behind the worker
        attached = False
        try:
            if self.child.poll() is not None:
                return None
            if not self.ready:
                # Try again on the next request. Never add index build time to the request deadline.
                handshake = self._read_frame(deadline, 32, poll=True)
                if handshake is None:
                    return None
                if handshake != b"READY":
                    raise OSError("bad worker handshake")
                self.ready = True
            if control is not None:
                control.attach(self.child)
                attached = True
            self._write_frame(frame, deadline)
            value = self._read_frame(deadline, self.MAX_RESULT - 1)
            if value == b"FALLBACK":
                return None
            if not value.startswith(b"{") or not value.endswith(b"}"):
                raise OSError("bad worker response")
            return value + b"\n"
        except TimeoutError:
            # A timed-out response must never become the next request's response.
            self.close()
            raise
        except OSError:
            self.close()
            return None
        finally:
            if attached:
                control.detach()
            self.lock.release()

    def close(self):
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait()
        self.child.stdin.close()
        self.child.stdout.close()
