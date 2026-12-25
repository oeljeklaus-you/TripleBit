"""Private loopback-only stage observer, never a production server entrypoint.

Only synthetic diagnostic request IDs/timestamps/PIDs are emitted. No query
body, header credentials or addresses are logged. The stock Endpoint still
owns all admission, worker, frame, deadline and response semantics. A fixed
trace is associated with each admitted synthetic connection/output object;
no thread-wide current request assumption (concurrent control is supported).
"""
import json
import os
import re
import threading
import time

from triplebit_http import server

CLOCK = time.perf_counter_ns
LOCK = threading.Lock()
CONNECTIONS = {}
OUTPUTS = {}
TRACE_HEADER = "X-TB-Socket-Diagnostic"
IDENT = re.compile(r"[a-f0-9]{32}\Z")


def get_trace(handler):
    with LOCK:
        return CONNECTIONS.get(id(getattr(handler, "connection", handler.request)))


def mark(trace, field):
    if trace is not None:
        trace[field] = CLOCK()


def handler_span(method, field):
    original = getattr(server.Handler, method)

    def call(self, *args, **kwargs):
        trace = get_trace(self)
        mark(trace, field + "_start")
        try:
            return original(self, *args, **kwargs)
        finally:
            mark(trace, field + "_end")

    setattr(server.Handler, method, call)


original_accept = server.Endpoint.get_request


def accept(self):
    request, address = original_accept(self)
    with LOCK:
        assert len(CONNECTIONS) < 64, "diagnostic connection limit"
        CONNECTIONS[id(request)] = {"accept_return": CLOCK(), "server_pid": os.getpid(),
                                "accept_tid": threading.get_native_id()}
    return request, address


server.Endpoint.get_request = accept
original_admit = server.Endpoint.process_request


def admit(self, request, address):
    with LOCK:
        trace = CONNECTIONS[id(request)]
    mark(trace, "admission_start")
    try:
        return original_admit(self, request, address)
    finally:
        mark(trace, "admission_return")
        # Early rejection has no handler; do not retain a dead socket key.
        if request.fileno() < 0:
            with LOCK:
                CONNECTIONS.pop(id(request), None)


server.Endpoint.process_request = admit
original_connection = server.Endpoint._handle_connection


def connection(self, request, address):
    with LOCK:
        trace = CONNECTIONS[id(request)]
    mark(trace, "handler_start")
    trace["handler_tid"] = threading.get_native_id()
    try:
        return original_connection(self, request, address)
    finally:
        mark(trace, "connection_done")
        with LOCK:
            CONNECTIONS.pop(id(request), None)
        if "id" in trace:
            os.write(2, ("TB_SOCKET_DIAG " + json.dumps(trace, separators=(",", ":")) + "\n").encode())


server.Endpoint._handle_connection = connection
original_parse = server.Handler.parse_request


def parse(self):
    trace = get_trace(self)
    mark(trace, "parse_headers_start")
    try:
        accepted = original_parse(self)
        if accepted and trace is not None:
            identifier = self.headers.get(TRACE_HEADER)
            if identifier and IDENT.fullmatch(identifier):
                trace["id"] = identifier
        return accepted
    finally:
        mark(trace, "parse_headers_end")


server.Handler.parse_request = parse
for method, field in (("setup", "setup"), ("read_body", "body"),
                      ("sparql_execute", "sparql"), ("reply", "reply"),
                      ("end_headers", "headers_send")):
    handler_span(method, field)

# The response body copy occurs synchronously inside the same handler.
# Instrument the handler-local wfile only around admitted execution to avoid
# affecting stdlib buffered-header/request parsing.
original_sparql = server.Handler.sparql_execute


class WriteObserver:
    def __init__(self, original, trace):
        self.original, self.trace = original, trace

    def write(self, data):
        if "response_first_write_start" not in self.trace:
            mark(self.trace, "response_first_write_start")
        mark(self.trace, "response_last_write_start")
        try:
            return self.original.write(data)
        finally:
            mark(self.trace, "response_last_write_end")

    def __getattr__(self, name):
        return getattr(self.original, name)


def sparql(self, *args, **kwargs):
    trace = get_trace(self)
    if trace is None or "id" not in trace:
        return original_sparql(self, *args, **kwargs)
    original = self.wfile
    self.wfile = WriteObserver(original, trace)
    try:
        return original_sparql(self, *args, **kwargs)
    finally:
        self.wfile = original


server.Handler.sparql_execute = sparql
original_execute = server.Endpoint.execute

# Match by output object's identity; this output is held by execute until
# the synchronous native future returns. Concurrent probes cannot cross.
LOCAL = threading.local()
original_inner = server.Handler._sparql_execute


def inner(self, *args, **kwargs):
    LOCAL.trace = get_trace(self)
    try:
        return original_inner(self, *args, **kwargs)
    finally:
        LOCAL.trace = None


server.Handler._sparql_execute = inner


def execute(self, update, body, output, *args, **kwargs):
    trace = getattr(LOCAL, "trace", None)
    if trace is None or "id" not in trace:
        return original_execute(self, update, body, output, *args, **kwargs)
    with LOCK:
        OUTPUTS[id(output)] = trace
    mark(trace, "engine_execute_start")
    try:
        return original_execute(self, update, body, output, *args, **kwargs)
    finally:
        mark(trace, "engine_execute_end")
        with LOCK:
            OUTPUTS.pop(id(output), None)


server.Endpoint.execute = execute
original_dispatch = server.Endpoint._dispatch


def dispatch(self, update, body, output, *args, **kwargs):
    with LOCK:
        trace = OUTPUTS.get(id(output))
    mark(trace, "engine_dispatch_start")
    if trace is not None:
        trace["engine_tid"] = threading.get_native_id()
    try:
        return original_dispatch(self, update, body, output, *args, **kwargs)
    finally:
        mark(trace, "engine_dispatch_end")


server.Endpoint._dispatch = dispatch
original_protocol = server.Endpoint._execute


class PipeObserver:
    def __init__(self, original, trace):
        self.original, self.trace = original, trace

    def flush(self):
        mark(self.trace, "native_flush_start")
        try:
            return self.original.flush()
        finally:
            mark(self.trace, "native_flush_end")

    def readline(self, *args):
        mark(self.trace, "native_header_read_start")
        try:
            return self.original.readline(*args)
        finally:
            mark(self.trace, "native_header_read_end")

    def read(self, *args):
        if "native_body_read_start" not in self.trace:
            mark(self.trace, "native_body_read_start")
        try:
            return self.original.read(*args)
        finally:
            mark(self.trace, "native_body_read_end")

    def __getattr__(self, name):
        return getattr(self.original, name)


def protocol(self, update, body, output, *args, **kwargs):
    with LOCK:
        trace = OUTPUTS.get(id(output))
    if trace is None:
        return original_protocol(self, update, body, output, *args, **kwargs)
    mark(trace, "native_protocol_start")
    owner = threading.get_ident()
    child = self._children.get(owner)
    streams = None
    if child is not None and child.poll() is None:
        streams = child.stdin, child.stdout
        child.stdin, child.stdout = (PipeObserver(stream, trace) for stream in streams)
    try:
        return original_protocol(self, update, body, output, *args, **kwargs)
    finally:
        if streams is not None:
            child.stdin, child.stdout = streams
        after = self._children.get(owner)
        trace["child_pid"] = after.pid if after is not None else None
        trace["child_created"] = after is not child
        mark(trace, "native_protocol_end")


server.Endpoint._execute = protocol

if __name__ == "__main__":
    server.main()
