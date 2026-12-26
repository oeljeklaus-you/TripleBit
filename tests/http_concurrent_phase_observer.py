"""Private synthetic-only observer for the unchanged loopback HTTP server.

Never deploy this wrapper. Record only fixed phase labels, generated
diagnostic IDs and monotonic timestamps. No request content or peer fields.
"""
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar, copy_context
from functools import wraps
import json
import os
import re
from time import perf_counter_ns

from triplebit_http import server

current = ContextVar("private_trace", default=None)
TRACE = re.compile(r"diag-[0-9]{8}")
MAX_EVENTS = 48


def event(label):
    trace = current.get()
    if trace is not None:
        if len(trace["events"]) < MAX_EVENTS:
            trace["events"].append([label, perf_counter_ns()])
        else:
            trace["overflow"] = True


class ObservedExecutor(ThreadPoolExecutor):
    """Propagate the same bounded trace through only the server's executors."""
    def submit(self, fn, /, *args, **kwargs):
        trace = current.get()
        label = {
            "_handle_connection": "handler",
            "_dispatch": "dispatch",
            "_run_managed_read": "managed",
        }.get(fn.__name__)
        if trace is None or label is None:
            return super().submit(fn, *args, **kwargs)
        event(label + "_submit")
        context = copy_context()

        def invoke():
            event(label + "_enter")
            try:
                return fn(*args, **kwargs)
            finally:
                event(label + "_leave")
        return super().submit(context.run, invoke)


def span(owner, name, label):
    original = getattr(owner, name)

    @wraps(original)
    def wrapped(*args, **kwargs):
        event(label + "_start")
        try:
            return original(*args, **kwargs)
        finally:
            event(label + "_end")
    setattr(owner, name, wrapped)


class ObservedGate:
    def __init__(self, gate, label):
        self.gate = gate
        self.label = label

    def acquire(self, *args, **kwargs):
        event(self.label + "_acquire")
        result = self.gate.acquire(*args, **kwargs)
        event(self.label + ("_acquired" if result else "_refused"))
        return result

    def release(self):
        self.gate.release()
        event(self.label + "_released")

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.release()


def install():
    server.ThreadPoolExecutor = ObservedExecutor
    original_init = server.Endpoint.__init__

    @wraps(original_init)
    def initialize(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.admission = ObservedGate(self.admission, "admission")
        self._writers = ObservedGate(self._writers, "writer_gate")

    server.Endpoint.__init__ = initialize
    original_process = server.Endpoint.process_request

    @wraps(original_process)
    def process(self, request, address):
        # Context copied by the connection executor even if parsing happens
        # later. If admission rejects, this bounded object is discarded.
        trace = {"events": [], "overflow": False, "id": None, "status": None}
        token = current.set(trace)
        event("accepted")
        try:
            return original_process(self, request, address)
        finally:
            current.reset(token)

    server.Endpoint.process_request = process
    original_connection = server.Endpoint._handle_connection

    @wraps(original_connection)
    def connection(self, request, address):
        try:
            return original_connection(self, request, address)
        finally:
            trace = current.get()
            if trace is not None and trace["id"] is not None:
                event("connection_finished")
                # One small line; private synthetic IDs only. No route,
                # request, header, native error text or peer metadata.
                os.write(2, ("TB_CONCURRENT_PHASE " + json.dumps(trace,
                    separators=(",", ":")) + "\n").encode("ascii"))

    server.Endpoint._handle_connection = connection
    original_parse = server.Handler.parse_request

    @wraps(original_parse)
    def parse(self):
        status = original_parse(self)
        trace = current.get()
        if status and trace is not None:
            ids = self.headers.get_all("X-TB-Private-Diagnostic") or []
            if len(ids) == 1 and TRACE.fullmatch(ids[0]):
                trace["id"] = ids[0]
                event("headers_parsed")
        return status

    server.Handler.parse_request = parse
    original_response = server.Handler.send_response

    @wraps(original_response)
    def respond(self, code, message=None):
        trace = current.get()
        if trace is not None:
            trace["status"] = int(code)
        event("response_headers_start")
        return original_response(self, code, message)

    server.Handler.send_response = respond
    span(server.Handler, "read_body", "body")
    span(server.Handler, "sparql_execute", "sparql")
    span(server.Endpoint, "execute", "execute")
    span(server.Endpoint, "_execute_measured", "protocol_measure")
    span(server.Endpoint, "_execute", "protocol")
    span(server.Endpoint, "_execute_recorded_once", "oneshot")
    span(server, "run_recorded_worker", "recorded_child")
    span(server.Endpoint, "_managed_read", "managed_request")
    span(server.Handler, "reply", "reply")


if __name__ == "__main__":
    install()
    server.main()
