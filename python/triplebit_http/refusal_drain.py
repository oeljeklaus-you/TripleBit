"""Bounded nonblocking connection-level busy responses.

A refusal owns no HTTP handler or engine/admission slot. The single
selector briefly leaves its read half open after the complete 503 so a
client already sending a small POST can receive the response instead of
hitting a write-side disconnect. All input is discarded; it is never
parsed, logged, retained or executed. On capacity exhaustion the caller
retains ownership and uses the bounded immediate-close fallback.
"""
from dataclasses import dataclass
from queue import Empty, Full, Queue
import selectors
import socket
from threading import BoundedSemaphore, Event, Lock, Thread
from time import monotonic

CAPACITY = 16
DEADLINE_SECONDS = .100
MAX_DRAIN_BYTES = 64 * 1024
READ_CHUNK = 8 * 1024

_BODY = b'{"code":"busy","message":"service queue is full"}'
BUSY_RESPONSE = (b"HTTP/1.0 503 Service Unavailable\r\nConnection: close\r\n"
                 b"Content-Type: application/json\r\nX-TripleBit-API-Version: 1\r\n"
                 b"Cache-Control: no-store\r\nRetry-After: 1\r\nContent-Length: " + str(len(_BODY)).encode() + b"\r\n\r\n" + _BODY)


@dataclass
class _Refusal:
    connection: socket.socket
    deadline: float
    written: int = 0
    drained: int = 0
    released: bool = False


class RefusalDrain:
    def __init__(self):
        self._slots = BoundedSemaphore(CAPACITY)
        self._pending = Queue(maxsize=CAPACITY)
        self._closing = Event()
        self._lifecycle = Lock()
        self._selector = selectors.DefaultSelector()
        self._wake_read = self._wake_write = None
        try:
            self._wake_read, self._wake_write = socket.socketpair()
            self._wake_read.setblocking(False)
            self._wake_write.setblocking(False)
            self._selector.register(self._wake_read, selectors.EVENT_READ)
            self._thread = Thread(target=self._run, name="triplebit-refusal-drain", daemon=True)
            self._thread.start()
        except (OSError, RuntimeError):
            self._close_resources()
            raise

    def offer(self, connection):
        """Transfer ownership only on success; no blocking socket I/O."""
        deadline = monotonic() + DEADLINE_SECONDS
        if not self._lifecycle.acquire(blocking=False):
            return False
        try:
            if self._closing.is_set() or not self._slots.acquire(blocking=False):
                return False
            try:
                connection.setblocking(False)
                self._pending.put_nowait(_Refusal(connection, deadline))
            except (OSError, Full):
                self._slots.release()
                return False
            self._wake()
            return True
        finally:
            self._lifecycle.release()

    def close(self):
        with self._lifecycle:
            self._closing.set()
            self._wake()
        # All socket operations on the drain thread are nonblocking and
        # the wake socket interrupts the selector; finally closes every
        # pending/active connection before shutdown returns.
        self._thread.join()

    def _wake(self):
        try:
            self._wake_write.send(b"\0")
        except OSError:
            # A full wake buffer already signals pending work; the
            # selector also uses a bounded wait if a signal is lost.
            pass

    def _close_resources(self):
        self._selector.close()
        for sock in (self._wake_read, self._wake_write):
            if sock is not None:
                sock.close()

    def _release(self, state, active):
        if state.released:
            return
        state.released = True
        connection = state.connection
        if active.pop(connection, None) is not None:
            try:
                self._selector.unregister(connection)
            except (KeyError, OSError, ValueError):
                pass
        try:
            connection.close()
        except OSError:
            pass
        finally:
            self._slots.release()

    def _register_pending(self, active):
        while True:
            try:
                state = self._pending.get_nowait()
            except Empty:
                return
            if self._closing.is_set() or monotonic() >= state.deadline:
                self._release(state, active)
                continue
            try:
                self._selector.register(state.connection, selectors.EVENT_WRITE, state)
            except (KeyError, ValueError, OSError):
                self._release(state, active)
            else:
                active[state.connection] = state

    def _advance(self, state, active):
        if self._closing.is_set() or monotonic() >= state.deadline:
            self._release(state, active)
            return
        connection = state.connection
        try:
            if state.written < len(BUSY_RESPONSE):
                count = connection.send(BUSY_RESPONSE[state.written:])
                if not count:
                    self._release(state, active)
                    return
                state.written += count
                if state.written == len(BUSY_RESPONSE):
                    connection.shutdown(socket.SHUT_WR)
                    self._selector.modify(connection, selectors.EVENT_READ, state)
            else:
                # One small transient chunk per readiness event. No
                # request body allocation/accumulation, parsing or log.
                data = connection.recv(min(READ_CHUNK, MAX_DRAIN_BYTES-state.drained))
                state.drained += len(data)
                if not data or state.drained >= MAX_DRAIN_BYTES:
                    self._release(state, active)
        except BlockingIOError:
            pass
        except OSError:
            self._release(state, active)

    def _run(self):
        active = {}
        try:
            while not self._closing.is_set():
                self._register_pending(active)
                now = monotonic()
                for state in list(active.values()):
                    if now >= state.deadline:
                        self._release(state, active)
                # Even if the wake signal is lost, no unbounded sleep
                # can keep a pending refusal beyond its intended budget.
                timeout = min([DEADLINE_SECONDS] + [
                    max(0, state.deadline-monotonic()) for state in active.values()])
                for key, _mask in self._selector.select(timeout):
                    if key.data is None:  # wake socket
                        try:
                            self._wake_read.recv(4096)
                        except BlockingIOError:
                            pass
                    elif key.fileobj in active:
                        self._advance(key.data, active)
        finally:
            with self._lifecycle:
                self._closing.set()
            for state in list(active.values()):
                self._release(state, active)
            self._register_pending(active)  # closing: only release queued sockets
            self._close_resources()
