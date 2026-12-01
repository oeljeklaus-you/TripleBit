"""Optional loopback HTTP endpoint backed by the installed TripleBit CLI."""
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Lock
import argparse
import json
import re
import shutil
import subprocess
import tempfile
import time

from .metrics import Metrics
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


class Endpoint(HTTPServer):
    request_queue_size = 64

    def __init__(self, binary, snapshot, port=0, updates=False, memory_mib=64, timeout_ms=30000,
                 workers=4, queue_size=16):
        self.binary = str(Path(binary).resolve(strict=True))
        self.snapshot = Path(snapshot).resolve(strict=True)
        self.updates = updates
        self.metrics = Metrics()
        if memory_mib < 1 or timeout_ms < 1:
            raise ValueError("memory and time budgets must be positive")
        self.memory_mib = memory_mib
        self.timeout_ms = timeout_ms
        if workers < 1 or queue_size < 0:
            raise ValueError("workers must be positive and queue size nonnegative")
        self._slots = BoundedSemaphore(workers + queue_size)
        self._writers = Lock()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="triplebit-http")
        super().__init__(("127.0.0.1", port), Handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.metrics.reject_connection()
            body = b'{"code":"busy","message":"service queue is full"}'
            try:
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nConnection: close\r\n"
                                b"Content-Type: application/json\r\nX-TripleBit-API-Version: 1\r\n"
                                b"Retry-After: 1\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
            finally:
                self.shutdown_request(request)
            return
        try:
            self._pool.submit(self._handle_connection, request, client_address)
        except RuntimeError:
            self._slots.release()
            raise

    def _handle_connection(self, request, address):
        try:
            self.finish_request(request, address)
        except Exception:
            self.handle_error(request, address)
        finally:
            try:
                self.shutdown_request(request)
            finally:
                self._slots.release()

    def server_close(self):
        super().server_close()
        self._pool.shutdown(wait=True)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def execute(self, update, body, output):
        if update:
            with self._writers:
                return self._execute(update, body, output)
        return self._execute(update, body, output)

    def _execute(self, update, body, output):
        command = "sparql-update" if update else "protocol-query"
        argv = [self.binary, command, str(self.snapshot), "-", "--memory-mib", str(self.memory_mib)]
        if not update:
            argv.extend(["--timeout-ms", str(self.timeout_ms)])
        with tempfile.TemporaryFile() as request, tempfile.TemporaryFile() as diagnostics:
            request.write(body)
            request.seek(0)
            with subprocess.Popen(argv, stdin=request, stdout=subprocess.PIPE, stderr=diagnostics) as proc:
                try:
                    while chunk := proc.stdout.read(65536):
                        if output.tell() + len(chunk) > 16 * 1024 * 1024:
                            raise Problem(413, "result_too_large", "result exceeds 16 MiB")
                        output.write(chunk)
                    status = proc.wait()
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            diagnostics.seek(0)
            log = diagnostics.read(8192).decode("utf-8", "replace")
        if status:
            message = log.removeprefix("triplebit: ").strip()
            if message.startswith("line "):
                raise Problem(400, "invalid_sparql", message)
            if "transaction conflict" in message:
                raise Problem(409, "conflict", "snapshot changed during update")
            if "query cancelled" in message:
                raise Problem(504, "timeout", "query exceeded its time budget")
            if "budget exceeded" in message or "exceeds its parser workspace" in message:
                raise Problem(422, "memory_budget", "operation exceeded its workspace")
            raise Problem(500, "engine_error", "database operation failed")
        if update:
            return None
        media = re.search(r"^response_type=(\S+)$", log, re.MULTILINE)
        if not media:
            raise Problem(500, "engine_protocol", "incompatible TripleBit executable")
        stats = re.search(r"^workspace=(\d+) spill=(\d+)$", log, re.MULTILINE)
        if not stats:
            raise Problem(500, "engine_protocol", "missing query metrics")
        self.metrics.query_stats(int(stats[1]), int(stats[2]))
        return media.group(1)


class Handler(BaseHTTPRequestHandler):
    server_version = "TripleBit/0.1.0"

    def reply(self, status, media, length):
        self.send_response(status)
        self.send_header("X-TripleBit-API-Version", "1")
        if media:
            self.send_header("Content-Type", media)
        if status != 204:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def problem(self, err):
        data = json.dumps({"code": err.code, "message": str(err)}).encode()
        self.reply(err.status, "application/json", len(data))
        self.wfile.write(data)

    def check_origin(self):
        host = self.headers.get("Host", "")
        if host not in (f"localhost:{self.server.server_port}", f"127.0.0.1:{self.server.server_port}"):
            raise Problem(403, "host", "use the local service address")
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + host:
            raise Problem(403, "origin", "cross-origin requests are disabled")

    def do_GET(self):
        try:
            self.check_origin()
            if self.path != "/v1/metrics":
                raise Problem(404, "not_found", "unknown endpoint")
            body = self.server.metrics.render(self.server.snapshot)
            self.reply(200, "text/plain; version=0.0.4", len(body))
            self.wfile.write(body)
        except Problem as err:
            self.problem(err)

    def do_POST(self):
        started = time.monotonic()
        status = 500
        try:
            self.check_origin()
            if self.path != "/v1/sparql":
                raise Problem(404, "not_found", "unknown endpoint")
            media = self.headers.get_content_type()
            if media not in ("application/sparql-query", "application/sparql-update"):
                raise Problem(415, "content_type", "expected a SPARQL query or update media type")
            update = media == "application/sparql-update"
            if update and not self.server.updates:
                raise Problem(403, "read_only", "updates are disabled")
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length") or []) != 1:
                raise Problem(411, "length_required", "a single Content-Length is required")
            value = self.headers["Content-Length"]
            if not re.fullmatch(r"[0-9]{1,10}", value) or int(value) > 1024 * 1024:
                raise Problem(413, "request_too_large", "request exceeds 1 MiB")
            size = int(value)
            body = self.rfile.read(size)
            if len(body) != size:
                raise Problem(400, "truncated", "incomplete request")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            with tempfile.TemporaryFile() as output:
                media = self.server.execute(update, body, output)
                status = 204 if update else 200
                self.reply(status, media, output.tell())
                output.seek(0)
                shutil.copyfileobj(output, self.wfile)
        except Problem as err:
            status = err.status
            self.problem(err)
        finally:
            self.server.metrics.record(time.monotonic() - started, status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("--binary", default=shutil.which("triplebit") or "triplebit")
    parser.add_argument("--port", type=int, default=7878)
    parser.add_argument("--allow-update", action="store_true")
    parser.add_argument("--memory-mib", type=int, default=64)
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--queue-size", type=int, default=16)
    args = parser.parse_args()
    with Endpoint(args.binary, args.snapshot, args.port, args.allow_update, args.memory_mib,
                  args.timeout_ms, args.workers, args.queue_size) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
