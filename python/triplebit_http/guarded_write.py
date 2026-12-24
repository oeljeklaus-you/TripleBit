"""Bounded isolated guarded-write process, distinct from the managed read path.

A killed, failed or malformed process response is an unknown write outcome.
The durable receipt is the only recoverable confirmation of publication.
"""
import json
import os
import re
import selectors
import subprocess
import tempfile
import time

from .auth import valid_export_graph_iri
from .shacl import SHACL_REPORT_MAX_BYTES, decode_shacl_report

RECEIPT_MAX_BYTES = 8192
_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")


class GuardedWriteUnknown(RuntimeError):
    """A started write may have published; the caller must inspect its ID."""


class GuardedWriteDeadline(GuardedWriteUnknown):
    """Deadline elapsed; publication may already have happened."""


class GuardedWriteStorageRefused(RuntimeError):
    """Native fresh-write reserve check refused before application."""
    def __init__(self, reason):
        super().__init__("guarded recorded storage refusal")
        self.reason = reason


class GuardedWriteStale(RuntimeError):
    """The fresh attempt was refused at the original catalog fence."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate guarded write response field")
        result[key] = value
    return result


def decode_guarded_result(code, stdout, stderr, *, request_id, version, data_graph, shapes_graph):
    if code == 4 and not stdout:
        raise GuardedWriteStale("guarded write version is stale")
    if not stdout and code == 5 and stderr == b"guarded recorded write refused: storage reserve reached\n":
        raise GuardedWriteStorageRefused("reserve")
    if not stdout and code == 6 and stderr == b"guarded recorded write refused: storage probe unavailable\n":
        raise GuardedWriteStorageRefused("probe_unavailable")
    try:
        if code == 0 and not stderr:
            doc = json.loads(stdout, object_pairs_hook=_object)
            if (not isinstance(doc, dict) or set(doc) != {"status", "request_id", "previous_version",
                    "committed_version", "inserted", "deleted"} or doc["status"] != "committed"
                    or doc["request_id"] != request_id or doc["previous_version"] != version
                    or not isinstance(doc["committed_version"], str)
                    or not _VERSION.fullmatch(doc["committed_version"])
                    or doc["committed_version"] == version
                    or not all(type(doc[k]) is int and 0 <= doc[k] < 2**64 for k in ("inserted", "deleted"))):
                raise ValueError("invalid committed receipt")
            return doc
        if code == 3 and not stdout:
            doc = json.loads(stderr, object_pairs_hook=_object)
            if not isinstance(doc, dict) or set(doc) != {"conforms", "results"}:
                raise ValueError("invalid guarded rejection")
            report = {**doc, "version": version, "data_graph": data_graph, "shapes_graph": shapes_graph}
            decoded = decode_shacl_report(json.dumps(report), version=version,
                                          data_graph=data_graph, shapes_graph=shapes_graph)
            if decoded.conforms:
                raise ValueError("unexpected conforming rejection")
            return {"status": "rejected", "request_id": request_id, "version": version,
                    "data_graph": data_graph, "shapes_graph": shapes_graph,
                    "shacl_conforms": False, "results": doc["results"]}
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise GuardedWriteUnknown("invalid guarded write result; inspect receipt") from exc
    # Even an allocation failure may occur during or after publication.
    # Do not interpret arbitrary native diagnostic strings as a safe retry.
    raise GuardedWriteUnknown("guarded write outcome unknown; inspect receipt")


def run_guarded_write(binary, dataset, body, deadline, *, request_id, version, data_graph, shapes_graph, address_space_mib, minimum_available_bytes=None):
    """Run only the explicit guarded CLI command, bound both result streams.

    The caller owns write/admission authorization. The publishing command
    and arguments are constructed here, never accepted from the caller.
    The service may terminate the child on a deadline; that is never
    interpreted as proof the transaction failed.
    """
    if (not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id)
            or not isinstance(version, str) or not _VERSION.fullmatch(version)
            or (data_graph is not None and (not isinstance(data_graph, str) or not valid_export_graph_iri(data_graph)))
            or not isinstance(shapes_graph, str) or not valid_export_graph_iri(shapes_graph)
            or data_graph == shapes_graph or type(address_space_mib) is not int
            or not 32 <= address_space_mib <= 4096 or not isinstance(body, bytes)
            or not 1 <= len(body) <= 1024 * 1024
            or minimum_available_bytes is not None and (type(minimum_available_bytes) is not int
                or not 1 <= minimum_available_bytes <= 2**63 - 1)):
        raise ValueError("invalid guarded write parameters")
    args = ["--expect-version", version, "--validate", "DEFAULT" if data_graph is None else "<" + data_graph + ">",
            "<" + shapes_graph + ">", "--request-id", request_id, "--address-space-mib", str(address_space_mib)]
    if minimum_available_bytes is not None:
        args.extend(("--recorded-min-free-bytes", str(minimum_available_bytes)))
    child = None

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("guarded write deadline exceeded")
        return seconds

    try:
        remaining()
        with tempfile.TemporaryFile() as input_file, selectors.DefaultSelector() as selector:
            input_file.write(body)
            input_file.seek(0)
            remaining()
            child = subprocess.Popen([binary, "dataset-update", dataset, "-", *args],
                                     stdin=input_file, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            buffers = {child.stdout.fileno(): (bytearray(), RECEIPT_MAX_BYTES),
                       child.stderr.fileno(): (bytearray(), SHACL_REPORT_MAX_BYTES)}
            for fd in buffers:
                selector.register(fd, selectors.EVENT_READ)
            while selector.get_map():
                events = selector.select(remaining())
                if not events:
                    raise TimeoutError("guarded write deadline exceeded")
                for key, _ in events:
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fd)
                        continue
                    target, maximum = buffers[key.fd]
                    if len(target) + len(chunk) > maximum:
                        raise GuardedWriteUnknown("guarded write result exceeds response limit; inspect receipt")
                    target.extend(chunk)
            code = child.wait(timeout=remaining())
            return decode_guarded_result(code, buffers[child.stdout.fileno()][0],
                buffers[child.stderr.fileno()][0], request_id=request_id, version=version,
                data_graph=data_graph, shapes_graph=shapes_graph)
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        raise GuardedWriteDeadline("guarded write deadline elapsed; inspect receipt") from exc
    except (OSError, MemoryError) as exc:
        raise GuardedWriteUnknown("guarded write process outcome unknown; inspect receipt") from exc
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()
