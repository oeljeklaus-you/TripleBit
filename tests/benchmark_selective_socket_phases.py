"""Controlled local diagnostic, not a production benchmark or SLA.

Identical raw HTTP/1.1 requests are sent to unmodified and observed server
processes. Both use the same native binary/snapshot, one connection per
query, no retries. perf_counter_ns is a shared monotonic clock on this
same Linux host. Retain raw client and server timestamps, not subtraction
of unrelated p50s. The JSON parse and exact RDF bag check are outside
wire timing; they serve as correctness gates. Run only synthetic data.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep
from uuid import uuid4

from benchmark_http_phases import QUERY, expected, JSON_MEDIA
from benchmark_reference_reads import data_file
from bsbm_reads import result, COUNT_QUERY
from lubm_scale import digest

ROOT = Path(__file__).resolve().parents[1]
SHAPES = ("point", "properties", "three_hop")
CLOCK = perf_counter_ns
REQUIRED = ("accept_return", "admission_start", "handler_start", "setup_start", "setup_end",
            "parse_headers_start", "parse_headers_end", "body_start", "body_end", "sparql_start",
            "engine_execute_start", "engine_dispatch_start", "native_protocol_start", "native_flush_end",
            "native_header_read_end", "native_body_read_end", "native_protocol_end", "engine_dispatch_end",
            "engine_execute_end", "reply_start", "headers_send_start", "headers_send_end", "reply_end",
            "response_last_write_start", "response_last_write_end", "sparql_end", "connection_done")


@contextmanager
def service(binary, snapshot, workers, observed, path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "python"))
    entry = [str(ROOT / "tests/selective_socket_diagnostic_server.py")] if observed else ["-m", "triplebit_http.server"]
    with path.open("wb") as stderr:
        p = subprocess.Popen([sys.executable, *entry, str(snapshot), "--binary", str(binary), "--workers", str(workers),
                              "--queue-size", str(workers), "--memory-mib", "64", "--timeout-ms", "30000",
                              "--port", "0"], env=env, stdout=subprocess.PIPE, stderr=stderr, start_new_session=True)
        try:
            with selectors.DefaultSelector() as selection:
                selection.register(p.stdout, selectors.EVENT_READ)
                if not selection.select(60):
                    raise RuntimeError("server startup timed out")
                line = p.stdout.readline(128).decode("ascii").strip()
            prefix = "http://127.0.0.1:"
            if not line.startswith(prefix):
                raise RuntimeError("unexpected startup: " + repr(line))
            yield int(line.removeprefix(prefix)), p.pid
        finally:
            # Synthetic client consumed exact body and connection EOF;
            # allow the observer to emit the terminal connection trace.
            if observed:
                sleep(.10)
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
            p.stdout.close()


def request(port, query, truth):
    identifier = uuid4().hex
    body = query.encode() if isinstance(query, str) else query
    raw = (f"POST /v1/sparql HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
           f"Content-Type: application/sparql-query\r\nAccept: {JSON_MEDIA}\r\nConnection: close\r\n"
           f"X-TB-Socket-Diagnostic: {identifier}\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body
    stamps = {"id": identifier, "client_start": CLOCK()}
    with socket.socket() as sock:
        sock.settimeout(35)
        stamps["connect_start"] = CLOCK()
        sock.connect(("127.0.0.1", port))
        stamps["connect_end"] = CLOCK()
        stamps["send_start"] = CLOCK()
        sock.sendall(raw)
        stamps["send_end"] = CLOCK()
        data = sock.recv(65536)
        stamps["first_recv_end"] = CLOCK()
        assert data, "no response"
        while b"\r\n\r\n" not in data:
            assert len(data) < 65536, "oversized headers"
            chunk = sock.recv(4096)
            assert chunk, "truncated header"
            data += chunk
        stamps["header_delimiter_seen"] = CLOCK()
        head, payload = data.split(b"\r\n\r\n", 1)
        lines = head.split(b"\r\n")
        assert lines[0].split()[1] == b"200", (identifier, lines[0], payload[:512])
        headers = {}
        for line in lines[1:]:
            key, value = line.split(b":", 1)
            headers.setdefault(key.lower(), []).append(value.strip())
        assert headers[b"content-type"] == [JSON_MEDIA.encode()]
        assert headers[b"connection"] == [b"close"]
        assert headers[b"x-triplebit-api-version"] == [b"1"]
        assert b"transfer-encoding" not in headers
        length, = headers[b"content-length"]
        size = int(length)
        assert 0 <= size <= 16 * 1024 * 1024
        stamps["header_parse_done"] = CLOCK()
        while len(payload) < size:
            chunk = sock.recv(min(65536, size - len(payload)))
            assert chunk, "truncated response"
            payload += chunk
        stamps["body_complete"] = CLOCK()
        assert len(payload) == size
        assert sock.recv(1) == b"", "unexpected response suffix"
    assert result(json.loads(payload)) == truth, identifier
    stamps["response_bytes"] = size
    stamps["semantic_check_end"] = CLOCK()
    return stamps


def traces(path):
    records = {}
    for line in path.read_text().splitlines():
        if line.startswith("TB_SOCKET_DIAG "):
            record = json.loads(line.removeprefix("TB_SOCKET_DIAG "))
            assert record["id"] not in records
            records[record["id"]] = record
    return records


def sequence(port, truth, samples, warmup, clients, observe):
    result_rows = []
    def append(row):
        result_rows.append(row)
        observe(row)
    for i in range(warmup):
        for shape in SHAPES:
            append({"shape": shape, "warm": True, "client": request(port, QUERY[shape], truth[shape])})
    if clients == 1:
        for i in range(samples):
            for shape in SHAPES:
                append({"shape": shape, "warm": False, "client": request(port, QUERY[shape], truth[shape])})
    else:
        # Separate 4-client qualification, not mixed into serial attribution.
        def lane(lane_id):
            return [{"shape": SHAPES[(i + lane_id) % len(SHAPES)], "warm": False,
                     "client": request(port, QUERY[SHAPES[(i + lane_id) % len(SHAPES)]],
                                       truth[SHAPES[(i + lane_id) % len(SHAPES)]])}
                    for i in range(samples)]
        with ThreadPoolExecutor(max_workers=clients) as pool:
            for rows in pool.map(lane, range(clients)):
                for row in rows:
                    append(row)
    return result_rows


def attach(records, by_id, server_pid, observed, clients):
    if not observed:
        return
    assert len(by_id) == len(records), (len(by_id), len(records))
    seen_children = set()
    for row in records:
        c = row["client"]
        trace = by_id[c["id"]]
        assert trace["server_pid"] == server_pid
        assert trace["id"] == c["id"]
        # There is one deliberate cold creation per engine worker. In a
        # concurrent qualification this may occur after serial warmup.
        if trace["child_created"]:
            assert row["warm"] or clients > 1
            seen_children.add(trace["child_pid"])
        else:
            assert all(key in trace for key in REQUIRED), trace
            # The server accept may occur before client connect() returns.
            assert c["connect_start"] <= trace["accept_return"] <= trace["handler_start"]
            assert trace["native_flush_end"] <= trace["native_header_read_end"] <= trace["native_body_read_end"]
            assert trace["response_first_write_start"] <= c["first_recv_end"]
        row["server"] = trace
    assert 1 <= len(seen_children) <= clients, seen_children


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--items", nargs="+", type=int, default=[65536, 222222])
    parser.add_argument("--samples", type=int, default=100)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--concurrent-samples", type=int, default=20)
    parser.add_argument("--max-seconds", type=int, default=240)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--logs", required=True, type=Path)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    assert args.binary.is_file() and all(46 <= n <= 222222 for n in args.items)
    assert 1 <= args.samples <= 500 and 1 <= args.warmup <= 20 and 0 <= args.concurrent_samples <= 100
    assert 10 <= args.max_seconds <= 600
    def deadline(*_):
        raise TimeoutError("diagnostic wall-time guard exceeded")
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(args.max_seconds)
    args.logs.mkdir(parents=True, exist_ok=False)
    with args.output.open("x", buffering=1) as out:
        def emit(item):
            out.write(json.dumps(item, separators=(",", ":")) + "\n")
        emit({"type": "machine", "binary_sha": digest(args.binary), "source": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "cpus": sorted(os.sched_getaffinity(0)),
            "python": sys.version, "clock": "perf_counter_ns", "argv": sys.argv})
        with TemporaryDirectory(prefix="tb-selective-socket-") as temporary:
            for items in args.items:
                work = Path(temporary) / str(items)
                work.mkdir()
                source, snapshot = work / "data.nt", work / "snapshot.tb"
                triples = data_file(source, items)
                subprocess.run([str(args.binary), "build", str(source), str(snapshot)], check=True, timeout=180)
                original = digest(source), digest(snapshot)
                truth = expected(items)
                emit({"type": "fixture", "items": items, "triples": triples, "source_sha": original[0],
                      "snapshot_sha": original[1], "query_sha": {shape: hashlib.sha256(QUERY[shape].encode()).hexdigest()
                                                                         for shape in SHAPES}})
                for order, arms in enumerate(((False, True), (True, False))):
                    paths = {observed: args.logs / f"{items}-{order}-{int(observed)}.log" for observed in arms}
                    rows = {observed: [] for observed in arms}
                    def append(observed, row):
                        rows[observed].append(row)
                        emit(dict(type="client_raw", items=items, workers=1, clients=1, order=order, observed=observed, **row))
                    with ExitStack() as stack:
                        endpoints = {observed: stack.enter_context(service(args.binary, snapshot, 1, observed, paths[observed]))
                                     for observed in arms}
                        for observed in arms:
                            append(observed, {"shape": "count", "warm": True,
                                                   "client": request(endpoints[observed][0], COUNT_QUERY, truth["count"])})
                        for i in range(args.warmup + args.samples):
                            for shape in SHAPES:
                                for observed in (arms if i % 2 == 0 else arms[::-1]):
                                    append(observed, {"shape": shape, "warm": i < args.warmup,
                                                           "client": request(endpoints[observed][0], QUERY[shape], truth[shape])})
                        for observed in arms:
                            append(observed, {"shape": "count", "warm": True,
                                                   "client": request(endpoints[observed][0], COUNT_QUERY, truth["count"])})
                    for observed in arms:
                        attach(rows[observed], traces(paths[observed]), endpoints[observed][1], observed, 1)
                        for row in rows[observed]:
                            emit(dict(type="sample", items=items, workers=1, clients=1, order=order, observed=observed, **row))
                    assert (digest(source), digest(snapshot)) == original
                if args.concurrent_samples:
                    for observed in (False, True):
                        path = args.logs / f"{items}-concurrent-{int(observed)}.log"
                        with service(args.binary, snapshot, 4, observed, path) as (port, pid):
                            rows = sequence(port, truth, args.concurrent_samples, args.warmup, 4,
                                            lambda row: emit(dict(type="client_raw", items=items, workers=4, clients=4,
                                                                  order=0, observed=observed, **row)))
                        attach(rows, traces(path), pid, observed, 4)
                        for row in rows:
                            emit(dict(type="sample", items=items, workers=4, clients=4, order=0, observed=observed, **row))
                    assert (digest(source), digest(snapshot)) == original
                emit({"type": "verified", "items": items, "source_sha": original[0], "snapshot_sha": original[1]})
    signal.alarm(0)


if __name__ == "__main__":
    main()
