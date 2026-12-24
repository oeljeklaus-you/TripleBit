"""Isolated, fenced, credential-bound ground append process."""
import hashlib
import json
import os
import re
import selectors
import subprocess
import tempfile
import time

from .auth import valid_export_graph_iri, valid_principal_id

_ID = re.compile(r"[0-9a-f]{32}")
_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_MAX_RESPONSE = 8192


class RecordedAppendUnknown(RuntimeError):
    """A started append may have been published."""


class RecordedAppendDeadline(RecordedAppendUnknown):
    """Deadline passed; the original request may already be committed."""


class RecordedAppendRefused(RuntimeError):
    """Typed pre-publication refusal for this attempt only."""

    def __init__(self, reason):
        super().__init__("recorded append refused")
        self.reason = reason


def scoped_receipt_id(principal, graph, client_id):
    """Stable, operation-separated ID namespace; never expose this ID to a client."""
    if not (valid_principal_id(principal) and valid_export_graph_iri(graph)
            and isinstance(client_id, str) and _ID.fullmatch(client_id)):
        raise ValueError("invalid recorded append identity")
    digest = hashlib.sha256(b"TripleBit:bound-recorded-append:v1")
    for value in (principal, graph, client_id):
        field = value.encode("utf-8")
        digest.update(len(field).to_bytes(4, "big"))
        digest.update(field)
    return digest.hexdigest()[:32]


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate recorded append response field")
        result[key] = value
    return result


_REFUSALS = {
    2: (b"recorded ground append refused: invalid batch\n", "invalid_batch"),
    5: (b"recorded ground append refused: storage reserve reached\n", "reserve"),
    6: (b"recorded ground append refused: storage probe unavailable\n", "probe"),
    7: (b"recorded ground append refused: request ID conflict\n", "conflict"),
    8: (b"recorded ground append refused: graph unavailable\n", "graph"),
    9: (b"recorded ground append refused: receipt capacity reached\n", "capacity"),
}


def decode_recorded_append(code, stdout, stderr, *, internal_id, client_id, version):
    if not stdout and code == 4 and stderr in (
            b"triplebit: recorded write catalog version is stale\n",
            b"triplebit: dataset changed before the transaction could commit\n"):
        raise RecordedAppendRefused("stale")
    if not stdout and code in _REFUSALS and stderr == _REFUSALS[code][0]:
        raise RecordedAppendRefused(_REFUSALS[code][1])
    try:
        if code == 0 and not stderr:
            doc = json.loads(stdout, object_pairs_hook=_object)
            if (type(doc) is not dict or set(doc) != {"status", "request_id", "previous_version",
                    "committed_version", "inserted", "deleted"} or doc["status"] != "committed"
                    or doc["request_id"] != internal_id or doc["previous_version"] != version
                    or type(doc["committed_version"]) is not str or not _VERSION.fullmatch(doc["committed_version"])
                    or doc["committed_version"] == version
                    or type(doc["inserted"]) is not int or not 0 <= doc["inserted"] <= 65536
                    or type(doc["deleted"]) is not int or doc["deleted"] != 0):
                raise ValueError("invalid append receipt")
            return {**doc, "request_id": client_id}
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise RecordedAppendUnknown("invalid recorded append receipt") from exc
    raise RecordedAppendUnknown("recorded append acknowledgement unknown")


def run_recorded_append(binary, dataset, body, deadline, *, principal, graph, client_id, version,
                        memory_mib, address_space_mib, minimum_available_bytes=None):
    internal_id = scoped_receipt_id(principal, graph, client_id)
    if (not isinstance(version, str) or not _VERSION.fullmatch(version)
            or type(body) is not bytes or not 1 <= len(body) <= 65536
            or type(memory_mib) is not int or memory_mib < 1
            or type(address_space_mib) is not int or not 32 <= address_space_mib <= 4096
            or minimum_available_bytes is not None and (type(minimum_available_bytes) is not int
                or not 1 <= minimum_available_bytes <= 2**63 - 1)):
        raise ValueError("invalid recorded append parameters")
    child = None

    def remaining():
        budget = deadline - time.monotonic()
        if budget <= 0:
            raise TimeoutError
        return budget

    try:
        remaining()
        with tempfile.TemporaryFile() as source, selectors.DefaultSelector() as selector:
            source.write(body)
            source.seek(0)
            args = [binary, "dataset-append-graph", str(dataset), graph,
                    "--graph-memory-mib", str(memory_mib), "--expect-version", version,
                    "--request-id", internal_id, "--address-space-mib", str(address_space_mib),
                    "--timeout-ms", str(max(1, int(remaining() * 1000)))]
            if minimum_available_bytes is not None:
                args.extend(("--recorded-min-free-bytes", str(minimum_available_bytes)))
            child = subprocess.Popen(args, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            buffers = {child.stdout.fileno(): bytearray(), child.stderr.fileno(): bytearray()}
            for fd in buffers:
                selector.register(fd, selectors.EVENT_READ)
            while selector.get_map():
                events = selector.select(remaining())
                if not events:
                    raise TimeoutError
                for key, _ in events:
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        selector.unregister(key.fd)
                        continue
                    target = buffers[key.fd]
                    if len(target) + len(chunk) > _MAX_RESPONSE:
                        raise RecordedAppendUnknown("recorded append response limit exceeded")
                    target.extend(chunk)
            code = child.wait(timeout=remaining())
            return decode_recorded_append(code, buffers[child.stdout.fileno()], buffers[child.stderr.fileno()],
                                          internal_id=internal_id, client_id=client_id, version=version)
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        raise RecordedAppendDeadline("recorded append deadline exceeded") from exc
    except (OSError, MemoryError) as exc:
        raise RecordedAppendUnknown("recorded append process outcome unknown") from exc
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()
