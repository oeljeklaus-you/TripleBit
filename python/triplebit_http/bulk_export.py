"""Opt-in single-graph TSV export: one bounded, anonymous, completed spool."""
from concurrent.futures import TimeoutError as FutureTimeout
import errno
from hashlib import sha256
import os
import re
import select
import selectors
import socket
import ssl
import subprocess
import tempfile
import time
from urllib.parse import parse_qsl

from .auth import valid_export_graph_iri

ROUTE = "/v1/export-query"
REQUEST_LIMIT = 64 * 1024
MEDIA = "text/tab-separated-values"
DIGEST_HEADER = "X-TripleBit-Result-SHA256"
_CHUNK = 64 * 1024


class ExportError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


class PeerGone(Exception):
    """The one-request connection was closed or supplied unexpected trailing input."""


def remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise ExportError(504, "timeout", "bulk export exceeded its time budget")
    return left


def selector(query):
    if query == "default":
        return "DEFAULT"
    try:
        if not query or len(query) > 6144 or re.search(r"%(?![0-9A-Fa-f]{2})", query):
            raise ValueError
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=1)
        if len(pairs) != 1 or pairs[0][0] != "graph" or not valid_export_graph_iri(pairs[0][1]):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ExportError(400, "graph_target", "expected exactly one default or registered graph selector") from None
    return "<" + pairs[0][1] + ">"


def io_error(error):
    if error.errno in (errno.ENOSPC, errno.EFBIG, getattr(errno, "EDQUOT", -1)):
        return ExportError(507, "export_storage", "bulk export spool storage is unavailable")
    return ExportError(500, "engine_error", "bulk export failed")


def _write_exact(output, data, deadline):
    # FileIO.write is allowed to return a short count. Never publish a
    # digest or length for more bytes than were actually stored.
    view = memoryview(data)
    while view:
        remaining(deadline)
        written = output.write(view)
        if written is None or written <= 0 or written > len(view):
            raise OSError("incomplete bulk spool write")
        view = view[written:]


def run(binary, dataset, graph, version, memory_mib, maximum, body, output, deadline, control):
    """Executed on shared read pool. Caller holds all admission through completion."""
    digest = sha256()
    size = 0
    try:
        remaining(deadline)
        control.start()
        with tempfile.TemporaryFile(mode="w+b", buffering=0) as request:
            _write_exact(request, body, deadline)
            request.seek(0)
            timeout_ms = max(1, int(remaining(deadline) * 1000))
            args = [binary, "dataset-bulk-tsv-query", dataset, "-", "--graph", graph,
                    "--expect-version", version, "--graph-memory-mib", str(memory_mib),
                    "--timeout-ms", str(timeout_ms)]
            with selectors.DefaultSelector() as ready, subprocess.Popen(
                    args, stdin=request, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
                try:
                    control.attach(child)
                    fd = child.stdout.fileno()
                    ready.register(fd, selectors.EVENT_READ)
                    while True:
                        control.check()
                        if not ready.select(min(remaining(deadline), 0.1)):
                            continue
                        chunk = os.read(fd, _CHUNK)
                        if not chunk:
                            break
                        if len(chunk) > maximum - size:
                            raise ExportError(413, "result_too_large", "bulk export exceeds its configured result limit")
                        _write_exact(output, chunk, deadline)
                        digest.update(chunk)
                        size += len(chunk)
                    code = child.wait(timeout=remaining(deadline))
                    control.check()
                    if code == 2:
                        raise ExportError(400, "invalid_sparql", "bulk export requires SELECT over one selected graph")
                    if code == 4:
                        raise ExportError(409, "stale_dataset", "fixed catalog version is no longer available")
                    if code == 6:
                        raise ExportError(504, "timeout", "bulk export exceeded its time budget")
                    if code == 7:
                        raise ExportError(404, "graph_not_found", "named graph does not exist")
                    if code == 8:
                        raise ExportError(422, "memory_budget", "bulk export exceeded its workspace")
                    if code != 0:
                        raise ExportError(500, "engine_error", "bulk export failed")
                    # A successful SELECT always writes its TSV header, even
                    # for zero bindings. No partial spool is accepted.
                    output.flush()
                    if not size or os.fstat(output.fileno()).st_size != size:
                        raise ExportError(500, "engine_error", "bulk export spool is incomplete")
                    output.seek(0)
                    remaining(deadline)
                    return size, digest.hexdigest()
                finally:
                    if child.poll() is None:
                        child.kill()
                    # Reap before detach(): detach may wait on a cancelled
                    # child. Never relinquish the slot while native work lives.
                    child.wait()
                    control.detach()
    except subprocess.TimeoutExpired:
        raise ExportError(504, "timeout", "bulk export exceeded its time budget") from None
    except OSError as error:
        raise io_error(error) from None


def peer_gone(connection):
    # After a complete request, this handler accepts no pipelined request.
    # Observe EOF or any extra input without blocking. TLS recv may need
    # additional record data; in that case the absolute deadline still holds.
    try:
        tls = isinstance(connection, ssl.SSLSocket)
        if not (tls and connection.pending()) and not select.select([connection], [], [], 0)[0]:
            return False
        previous = connection.gettimeout()
        try:
            connection.setblocking(False)
            if tls:
                connection.recv(1)
            else:
                connection.recv(1, socket.MSG_PEEK)
            return True
        except (BlockingIOError, ssl.SSLWantReadError, ssl.SSLWantWriteError):
            return False
        finally:
            connection.settimeout(previous)
    except (OSError, ValueError):
        return True


def await_spool(job, connection, deadline, control):
    """Wait without losing ownership on cancellation, expiry or disconnect."""
    try:
        while True:
            control.check()
            if peer_gone(connection):
                raise PeerGone
            try:
                result = job.result(timeout=min(remaining(deadline), 0.1))
            except FutureTimeout:
                continue
            control.check()
            remaining(deadline)
            return result
    finally:
        if not job.done():
            control.cancel()
            job.cancel()
            # A queued future can be cancelled without launch. A running
            # future rechecks the deadline and reaps its child before return.
            try:
                job.result()
            except Exception:
                pass


def send_spool(handler, output, size, deadline, control):
    """Headers have been committed. Any failure aborts the connection."""
    connection = handler.connection
    previous = connection.gettimeout()
    try:
        left = size
        while left:
            control.check()
            remaining(deadline)
            chunk = output.read(min(_CHUNK, left))
            if not chunk:
                raise OSError("bulk export spool ended early")
            control.check()
            limit = remaining(deadline)
            connection.settimeout(min(limit, previous) if previous is not None else limit)
            handler.wfile.write(chunk)
            left -= len(chunk)
        remaining(deadline)
    finally:
        connection.settimeout(previous)


def best_effort_problem(handler, problem, deadline):
    # Timeout refusal may be due exactly at the deadline. Attempt the
    # small error response without extending it; a blocked peer is closed.
    connection = handler.connection
    previous = connection.gettimeout()
    try:
        left = max(0.0, deadline - time.monotonic())
        connection.settimeout(min(left, previous) if previous is not None else left)
        handler.problem(problem, no_store=True)
    except OSError:
        pass
    finally:
        connection.settimeout(previous)
