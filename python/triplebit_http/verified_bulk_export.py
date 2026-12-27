"""Client-only bounded, pinned TSV transport; independent of server spool state."""
import codecs
import hashlib
import json
import math
import os
import re
import socket
import stat
import tempfile
import time
from urllib.parse import quote

from .auth import valid_export_graph_iri

_MAX = 64 * 1024 * 1024
_CHUNK = 64 * 1024
_REQUEST = 64 * 1024
_ERROR = 8192
_HEADER_LIMIT = 65536
_LINE_LIMIT = 8192
_FIELD = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_STATUS = re.compile(rb"HTTP/1\.[01] ([1-5][0-9]{2})(?: [\x20-\x7e]*)?")
_REFUSALS = frozenset({
    (400, "invalid_sparql"), (400, "encoding"), (400, "truncated"), (400, "graph_target"),
    (400, "export_parameters"), (400, "dataset_version"), (400, "query_id"),
    (401, "unauthenticated"), (403, "forbidden"), (403, "host"), (403, "origin"),
    (404, "not_found"), (404, "graph_not_found"), (406, "accept"),
    (409, "stale_dataset"), (409, "duplicate_query"), (409, "query_cancelled"),
    (411, "length_required"), (413, "request_too_large"), (413, "result_too_large"),
    (415, "content_type"), (422, "memory_budget"), (500, "engine_error"),
    (503, "busy"), (503, "audit_unavailable"), (504, "timeout"), (507, "export_storage"),
})


class _Failure(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code


class VerifiedBulkExport:
    """Fully received, verified UTF-8 TSV bytes, owned until close.

    Use as a context manager. open_stream() returns one read-only binary
    stream; the result owns it and closes it on exit. No spool path is exposed.
    """
    def __init__(self, stream, version, byte_count, digest):
        self._stream = stream
        self._opened = False
        self._dataset_version = version
        self._byte_count = byte_count
        self._sha256 = digest

    @property
    def dataset_version(self):
        return self._dataset_version

    @property
    def byte_count(self):
        return self._byte_count

    @property
    def sha256(self):
        return self._sha256

    def open_stream(self):
        if self._opened or self._stream.closed:
            raise ValueError("bulk result closed or already opened")
        self._opened = True
        return self._stream

    def close(self):
        self._stream.close()

    def __enter__(self):
        if self._stream.closed:
            raise ValueError("bulk result closed")
        return self

    def __exit__(self, *exc):
        self.close()


class _PrivateSpool:
    """Owner-only temporary directory, unlink after reopening read-only.

    The POSIX file remains accessible solely via owned descriptors. A process
    crash during initial named allocation may leave a private orphan.
    """
    def __init__(self):
        self.directory = None
        self.path = None
        self.output = None
        self.reader = None

    def __enter__(self):
        if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
            raise OSError("owner-only spool unsupported")
        try:
            self.directory = tempfile.mkdtemp(prefix="triplebit-bulk-")
            d = os.stat(self.directory, follow_symlinks=False)
            if (not stat.S_ISDIR(d.st_mode) or stat.S_IMODE(d.st_mode) != 0o700
                    or d.st_uid != os.geteuid()):
                raise OSError("bulk directory permissions")
            path = os.path.join(self.directory, "result.tsv")
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            self.path = path
            try:
                w = os.fstat(fd)
                if (not stat.S_ISREG(w.st_mode) or stat.S_IMODE(w.st_mode) != 0o600
                        or w.st_uid != os.geteuid() or w.st_nlink != 1):
                    raise OSError("bulk file permissions")
                self.output = os.fdopen(fd, "wb")
                fd = None
            finally:
                if fd is not None:
                    os.close(fd)
            rd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                r = os.fstat(rd)
                if (r.st_dev, r.st_ino, r.st_mode, r.st_uid) != (w.st_dev, w.st_ino, w.st_mode, w.st_uid):
                    raise OSError("bulk file identity mismatch")
                # fdopen with an integer gives a descriptor number, not a path.
                self.reader = os.fdopen(rd, "rb")
                rd = None
            finally:
                if rd is not None:
                    os.close(rd)
            os.unlink(self.path)
            self.path = None
            os.rmdir(self.directory)
            self.directory = None
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def verified(self, version, length, digest):
        self.output.close()
        self.output = None
        self.reader.seek(0)
        return VerifiedBulkExport(self.reader, version, length, digest)

    def __exit__(self, *exc):
        failed = False
        for stream in (self.output, self.reader):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    failed = True
        for path, remove in ((self.path, os.unlink), (self.directory, os.rmdir)):
            if path is not None:
                try:
                    remove(path)
                except OSError:
                    failed = True
        if failed:
            raise OSError("bulk spool cleanup failed")


class _Exchange:
    def __init__(self, timeout):
        self.deadline = time.monotonic() + timeout
        self.sock = None
        self.status = 0
        self.pending = bytearray()

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise _Failure(self.status, "timeout")
        return left

    def receive(self, limit):
        try:
            self.sock.settimeout(self.remaining())
            return self.sock.recv(limit)
        except OSError as exc:
            raise _Failure(self.status, "timeout" if isinstance(exc, socket.timeout)
                           or time.monotonic() >= self.deadline else "transport_error") from None

    def line(self):
        while True:
            pos = self.pending.find(b"\r\n")
            if pos >= 0:
                if pos > _LINE_LIMIT:
                    raise _Failure(self.status, "response_format")
                line = bytes(self.pending[:pos])
                del self.pending[:pos + 2]
                return line
            if len(self.pending) > _LINE_LIMIT + 1:
                raise _Failure(self.status, "response_format")
            b = self.receive(min(4096, _LINE_LIMIT + 2 - len(self.pending)))
            if not b:
                raise _Failure(self.status, "response_format")
            self.pending.extend(b)

    def headers(self):
        line = self.line()
        match = _STATUS.fullmatch(line)
        if not match:
            raise _Failure(0, "response_format")
        self.status = int(match[1])
        total = len(line) + 2
        fields = {}
        while True:
            line = self.line()
            total += len(line) + 2
            if total > _HEADER_LIMIT:
                raise _Failure(self.status, "response_format")
            if not line:
                break
            key, sep, value = line.partition(b":")
            if not sep or not _FIELD.fullmatch(key) or any(
                    c < 32 and c != 9 or c >= 127 for c in value):
                raise _Failure(self.status, "response_format")
            key = key.lower().decode("ascii")
            fields.setdefault(key, []).append(value.strip(b" \t").decode("ascii"))
        return fields

    def chunk(self, limit):
        self.remaining()
        if self.pending:
            b = bytes(self.pending[:limit])
            del self.pending[:len(b)]
            return b
        return self.receive(limit)

    def end(self):
        # Single request/connection: reject trailing bytes even if the
        # declared length and digest of the prefix were correct.
        if self.pending or self.receive(1):
            raise _Failure(self.status, "response_format")
        self.remaining()


class _TSV:
    """Incremental strict UTF-8 and TSV record framing, not RDF cell parsing."""
    def __init__(self):
        self.decoder = codecs.getincrementaldecoder("utf-8")("strict")
        self.header = ""
        self.width = None
        self.tabs = 0
        self.nonempty = False
        self.newline = False

    def feed(self, data, final=False):
        text = self.decoder.decode(data, final=final)
        # Split only one bounded chunk at once; don't accumulate a huge row.
        if "\r" in text or "\0" in text:
            raise ValueError("invalid TSV control")
        parts = text.split("\n")
        for index, part in enumerate(parts):
            newline = index < len(parts) - 1
            if self.width is None:
                if len(self.header) + len(part) > _REQUEST:
                    raise ValueError("oversized TSV header")
                self.header += part
                if newline:
                    names = self.header.split("\t") if self.header else []
                    if (len(set(names)) != len(names) or any(
                        len(name) <= 1 or not name.startswith("?") or any(
                            c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 for c in name)
                        for name in names)):
                        raise ValueError("invalid TSV columns")
                    self.width = len(names)
                    self.header = ""
                    self.newline = True
            else:
                if part:
                    self.nonempty = True
                    self.tabs += part.count("\t")
                    if self.tabs and self.tabs >= self.width:
                        raise ValueError("invalid TSV record width")
                    self.newline = False
                if newline:
                    if (self.nonempty if self.width == 0 else self.tabs != self.width - 1):
                        raise ValueError("invalid TSV record width")
                    self.tabs = 0
                    self.nonempty = False
                    self.newline = True
        if final and (self.width is None or not self.newline):
            raise ValueError("incomplete TSV record")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate error field")
        result[key] = value
    return result


def _read_reply(exchange, version):
    headers = exchange.headers()
    status = exchange.status

    def only(name):
        values = headers.get(name, [])
        if len(values) != 1:
            raise _Failure(status, "response_format")
        return values[0]

    if only("x-triplebit-api-version") != "1":
        raise _Failure(status, "version_mismatch")
    if 300 <= status < 400:
        raise _Failure(status, "redirect_refused")
    if (any(n in headers for n in ("transfer-encoding", "content-encoding", "location", "content-range"))
            or only("connection").lower() != "close"):
        raise _Failure(status, "response_format")
    length = only("content-length")
    if not re.fullmatch(r"[1-9][0-9]{0,9}", length):
        raise _Failure(status, "response_format")
    length = int(length)
    if status != 200:
        if (status < 400 or length > _ERROR or only("content-type") != "application/json"
                or "x-triplebit-dataset-version" in headers or "x-triplebit-result-sha256" in headers):
            raise _Failure(status, "http_status")
        data = bytearray()
        while len(data) < length:
            b = exchange.chunk(length - len(data))
            if not b:
                raise _Failure(status, "response_format")
            data.extend(b)
        exchange.end()
        try:
            error = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
            if (not isinstance(error, dict) or set(error) != {"code", "message"}
                    or not all(type(error[k]) is str for k in error)):
                raise ValueError
        except (ValueError, RecursionError):
            raise _Failure(status, "response_format") from None
        code = error["code"]
        busy = (status, code) == (503, "busy")
        if (headers.get("cache-control") != ["no-store"] and not (busy and "cache-control" not in headers)
                or busy and headers.get("retry-after") != ["1"]):
            raise _Failure(status, "response_format")
        raise _Failure(status, code if (status, code) in _REFUSALS else "http_status")
    if only("x-triplebit-dataset-version") != version:
        raise _Failure(status, "version_mismatch")
    digest = only("x-triplebit-result-sha256")
    if (only("cache-control") != "no-store"
            or only("content-type") != "text/tab-separated-values; charset=utf-8"
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise _Failure(status, "response_format")
    if length > _MAX:
        raise _Failure(status, "response_too_large")
    sha = hashlib.sha256()
    validator = _TSV()
    try:
        with _PrivateSpool() as spool:
            left = length
            while left:
                b = exchange.chunk(min(_CHUNK, left))
                if not b:
                    raise _Failure(status, "response_format")
                sha.update(b)
                try:
                    validator.feed(b)
                except (ValueError, UnicodeError):
                    raise _Failure(status, "response_format") from None
                if spool.output.write(b) != len(b):
                    raise _Failure(status, "export_storage")
                left -= len(b)
            exchange.end()
            if sha.hexdigest() != digest:
                raise _Failure(status, "digest_mismatch")
            try:
                validator.feed(b"", final=True)
            except (ValueError, UnicodeError):
                raise _Failure(status, "response_format") from None
            result = spool.verified(version, length, digest)
            exchange.remaining()
            # Transfer read-only descriptor ownership only on success.
            spool.reader = None
            return result
    except OSError:
        # _Exchange.receive translates transport errors separately.
        raise _Failure(status, "export_storage") from None


def export_query(port, token, tls_context, timeout, graph, sparql, version, query_id):
    """Private transport. Caller validates the original credential origin."""
    if (type(sparql) is not str or not sparql or len(sparql) > _REQUEST
            or type(version) is not str or not re.fullmatch(r"[0-9]{1,20}-[0-9]{1,20}", version)
            or query_id is not None and (type(query_id) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", query_id))):
        raise ValueError("expected a bounded SELECT request, exact version and optional valid query ID")
    try:
        body = sparql.encode("utf-8")
    except UnicodeError:
        raise ValueError("expected valid UTF-8 SPARQL") from None
    if len(body) > _REQUEST:
        raise ValueError("bulk query exceeds 64 KiB")
    if graph is None:
        target = "/v1/export-query?default"
    else:
        if not valid_export_graph_iri(graph):
            raise ValueError("expected one raw named graph IRI")
        selector = "graph=" + quote(graph, safe="")
        if len(selector) > 6144:
            raise ValueError("named graph selector exceeds wire limit")
        target = "/v1/export-query?" + selector
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 86400:
        raise ValueError("expected a finite positive bulk export timeout (at most one day)")
    exchange = _Exchange(timeout)
    request = (f"POST {target} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
               f"Authorization: Bearer {token}\r\nContent-Type: application/sparql-query\r\n"
               f"Accept: text/tab-separated-values\r\nContent-Length: {len(body)}\r\n"
               f"X-TripleBit-Expect-Version: {version}\r\n"
               + (f"X-TripleBit-Query-ID: {query_id}\r\n" if query_id is not None else "")
               + "Connection: close\r\n\r\n").encode("ascii")
    result = None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(exchange.remaining())
            sock.connect(("127.0.0.1", port))
            exchange.sock = sock
            if tls_context is not None:
                sock.settimeout(exchange.remaining())
                with tls_context.wrap_socket(sock, server_hostname="127.0.0.1") as secure:
                    exchange.sock = secure
                    secure.settimeout(exchange.remaining())
                    secure.sendall(request + body)
                    result = _read_reply(exchange, version)
            else:
                sock.settimeout(exchange.remaining())
                sock.sendall(request + body)
                result = _read_reply(exchange, version)
        exchange.remaining()
        return result
    except BaseException as exc:
        if result is not None:
            result.close()
        if isinstance(exc, _Failure):
            raise
        if isinstance(exc, OSError):
            raise _Failure(exchange.status, "timeout" if isinstance(exc, socket.timeout)
                           or time.monotonic() >= exchange.deadline else "transport_error") from None
        raise
