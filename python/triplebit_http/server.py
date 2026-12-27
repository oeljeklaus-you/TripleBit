"""Optional loopback HTTP endpoint backed by the installed TripleBit CLI."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, nullcontext
from threading import BoundedSemaphore, Event, Lock, Thread, get_ident
import argparse
from hashlib import sha256
from importlib.resources import files
from importlib.util import find_spec
import json
import os
import re
import selectors
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import time
from io import BufferedReader, RawIOBase, BytesIO
from urllib.parse import parse_qsl, urlsplit
from uuid import uuid4

from . import __version__
from .auth import AuthPolicy, valid_export_graph_iri
from .transport_tls import local_tls_context
from .shacl import SHACL_REPORT_MAX_BYTES, decode_shacl_report
from .update_preview import decode_update_preview
from .guarded_write import GuardedWriteDeadline, GuardedWriteStale, GuardedWriteStorageRefused, GuardedWriteUnknown, run_guarded_write
from .recorded_append import RecordedAppendDeadline, RecordedAppendRefused, RecordedAppendUnknown, run_recorded_append
from .recorded_worker import RecordedWorkerDeadline, RecordedWorkerUnknown, run_recorded_worker
from .verification import parse_verification_receipt
from .graph_info import parse_graph_info
from .subclass_membership import membership_graph, parse_subclass_membership, parse_domain_range_membership, parse_subproperty_membership, parse_equivalent_class_membership
from .receipt_preflight import parse_receipt_preflight
from .receipt_segment_status import parse_receipt_segment_status
from .active_receipts import ACTIVE_RECEIPT_PAGE_MAX_BYTES, parse_active_receipts
from .auth_audit import AuditUnavailable, AuthorizationAudit
from .metrics import Metrics
from .refusal_drain import RefusalDrain, BUSY_RESPONSE
from .wal_maintenance import WalMaintenance, validate_wal_maintenance
from .memory_explorer import MemoryExplorer
from .personalized_rank import RANK_ROUTE, RANK_MAX_TIMEOUT_MS, RANK_MAX_RESULT_BYTES, parse_rank_query, decode_rank
from . import bulk_export, multipart_graph, staged_transactions
from .direct_graph import DIRECT_GRAPH_PREFIX, valid_direct_path
from .rdf_export import GRAPH_SYNTAX
from .results import CSV, JSON_RESULTS, XML_RESULTS, UnrepresentableXml, encode_bindings, encode_csv, encode_xml, preferred_type
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import TCPServer


class Problem(Exception):
    def __init__(self, status, code, message, *, write_outcome=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.write_outcome = write_outcome


def native_workspace_refusal(message):
    # Exact native storage/lexer budget diagnostics are not RDF syntax
    # errors or evidence of corruption. Never echo these paths to clients.
    return (message in (
        "committed WAL exceeds disk query budget; increase the budget or checkpoint",
        "disk write memory budget exceeded; increase the budget or checkpoint",
        "disk statistics overlay ordering workspace exceeded",
        "disk query memory budget exceeded",
        "disk query memory budget exceeded by join state",
        "disk query memory budget exceeded by projection",
        "query algebra memory budget exceeded",
        "query algebra memory budget exceeded by cursors",
    ) or re.fullmatch(r"line [0-9]+: disk write memory budget exceeded by input term", message) is not None)


def engine_problem(message, *, managed_update=False):
    if native_workspace_refusal(message):
        return Problem(422, "memory_budget", "operation exceeded its workspace")
    if message.startswith("line "):
        return Problem(400, "invalid_sparql", message)
    if message == "write receipt not observed":
        return Problem(404, "receipt_not_observed", "no committed receipt observed; the request may still be pending")
    if message == "write request ID is already bound to a different digest":
        return Problem(409, "write_request_mismatch", "request ID already used for a different update")
    if message == "managed write receipt capacity reached":
        return Problem(507, "write_receipt_capacity", "receipt storage is full; this update was not committed")
    if managed_update and message == "recorded writes require the original catalog version":
        return Problem(409, "fenced_receipts_required", "new recorded writes require the original catalog version",
                       write_outcome="not_committed")
    if managed_update and message == "recorded write catalog version is stale":
        return Problem(409, "stale_write_catalog", "no receipt and the original catalog version is no longer current",
                       write_outcome="not_committed")
    if message == "fixed catalog version is stale":
        return Problem(409, "stale_dataset", "fixed catalog version is no longer available")
    if message == "fixed catalog requires SELECT or ASK":
        return Problem(400, "query_form", message)
    # These exact native managed conflict paths are checked before publication.
    # A generic error that merely contains these words does not prove an outcome.
    if managed_update and (message in (
            "dataset transaction conflict: head changed after begin",
            "dataset transaction conflict: dataset identity changed after begin",
    ) or message.startswith("dataset transaction conflict: edited graph changed after begin: ")):
        return Problem(409, "conflict", "snapshot changed during update", write_outcome="not_committed")
    if managed_update and message.startswith("dataset graph already exists: "):
        # Strict CREATE is evaluated inside the managed transaction. Never
        # retry it as CREATE SILENT or append to the conflicting graph.
        return Problem(409, "graph_exists", "named graph already exists", write_outcome="not_committed")
    if "transaction conflict" in message:
        return Problem(409, "conflict", "snapshot changed during update")
    if message == "managed write admission timed out before transaction":
        return Problem(504, "write_admission_timeout", "write did not start before its admission deadline")
    if message in ("query cancelled", "query timed out"):
        return Problem(504, "timeout", "query exceeded its time budget")
    if message == "unregistered protocol dataset graph":
        return Problem(400, "unregistered_dataset_graph", "dataset selection requires locally registered graphs")
    if message == "protocol update selectors conflict with WITH or USING":
        return Problem(400, "dataset_conflict", message)
    if message == "HTTP result exceeds 16 MiB":
        return Problem(413, "result_too_large", "result exceeds 16 MiB")
    if "budget exceeded" in message or "exceeds its parser workspace" in message:
        return Problem(422, "memory_budget", "operation exceeded its workspace")
    return Problem(500, "engine_error", "database operation failed")


WRITE_RECEIPT_USAGE_ROUTE = "/v1/write-receipts"
WRITE_RECEIPT_ROUTE = WRITE_RECEIPT_USAGE_ROUTE + "/"
FENCED_WRITE_ROUTE = "/v1/recorded-sparql"
GUARDED_WRITE_ROUTE = "/v1/guarded-recorded-sparql"
WRITE_EXPECT_VERSION = "X-TripleBit-Write-Expect-Version"
WRITE_REQUEST_HEADER = "X-TripleBit-Write-ID"
WRITE_REQUEST_ID = re.compile(r"[0-9a-f]{32}")
MAX_REQUEST_BYTES = 1024 * 1024
GRAPH_EXPORT_ROUTE = "/v1/export-graph"
GRAPH_EXPORT_MAX_BYTES = 1024 * 1024
GRAPH_STORE_MAX_BYTES = 16 * 1024 * 1024
GRAPH_STORE_VERSION_HEADER = "X-TripleBit-Expect-Version"
GRAPH_STORE_RESPONSE_VERSION = "X-TripleBit-Dataset-Version"
GRAPH_QUERY_ROUTE = "/v1/query-graph"
GRAPH_QUERY_MAX_REQUEST_BYTES = 64 * 1024
GRAPH_QUERY_MAX_RESULT_BYTES = 1024 * 1024
GRAPH_APPEND_ROUTE = "/v1/append-graph"
RECORDED_APPEND_ROUTE = "/v1/recorded-append-graph"
GRAPH_APPEND_MAX_REQUEST_BYTES = 64 * 1024
READINESS_TIMEOUT_SECONDS = 2
METRICS_METADATA_MIN_INTERVAL_SECONDS = 1.0
QUERY_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
_BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")
_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
_IRI_FORBIDDEN = '<>"{}|^`\\'
_QUERY_DATASET_PARAMETERS = ("default-graph-uri", "named-graph-uri")
_UPDATE_DATASET_PARAMETERS = ("using-graph-uri", "using-named-graph-uri")
_MAX_QUERY_GRAPHS = 16


def service_base_prologue(iri):
    if iri is None:
        return b""
    error = "SPARQL service base must be an absolute HTTP(S) IRI without credentials or a fragment (up to 2048 bytes)"
    try:
        encoded = iri.encode("utf-8")
        if (not encoded or len(encoded) > 2048 or "#" in iri or _BAD_PERCENT.search(iri)
                or any(c.isspace() or ord(c) <= 32 or ord(c) == 127 or c in _IRI_FORBIDDEN for c in iri)):
            raise ValueError
        parsed = urlsplit(iri)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or (parsed.port is not None and parsed.port < 1)):
            raise ValueError
    except (ValueError, AttributeError):
        raise ValueError(error) from None
    # This is a validated operator constant, not a value derived from Host,
    # Forwarded or query parameters. Emit a complete BASE declaration.
    return b"BASE <" + encoded + b">\n"


def parse_protocol_parameters(text):
    try:
        if _BAD_PERCENT.search(text):
            raise ValueError("malformed percent escape")
        parameters = parse_qsl(text, keep_blank_values=True, strict_parsing=True, errors="strict",
                               max_num_fields=128)
    except UnicodeDecodeError:
        raise Problem(400, "encoding", "expected UTF-8 in request parameters") from None
    except ValueError:
        raise Problem(400, "protocol_parameters", "invalid protocol parameters") from None
    return ([(name, value) for name, value in parameters if name in ("query", "update")],
            [(name, value) for name, value in parameters if name in _QUERY_DATASET_PARAMETERS],
            [(name, value) for name, value in parameters if name in _UPDATE_DATASET_PARAMETERS])


def scoped_protocol_frame(selectors, body):
    if len(selectors) > _MAX_QUERY_GRAPHS:
        raise Problem(400, "dataset_parameters", "expected at most 16 graph selectors")
    defaults, named = {}, {}
    for key, value in selectors:
        # URI values are RDF names, never paths, fetch targets or SPARQL text.
        encoded = value.encode("utf-8")
        if (len(encoded) > 2048 or not _IRI_SCHEME.match(value)
                or any(c.isspace() or ord(c) <= 32 or ord(c) == 127 or c in _IRI_FORBIDDEN for c in value)):
            raise Problem(400, "dataset_parameters", "expected an absolute graph IRI up to 2048 bytes")
        (defaults if key in ("default-graph-uri", "using-graph-uri") else named)[encoded] = None
    frame = (f"{len(defaults)} {len(named)}\n".encode("ascii")
             + b"".join(iri + b"\n" for iri in (*defaults, *named)) + body)
    if len(frame) > MAX_REQUEST_BYTES:
        raise Problem(413, "request_too_large", "request and dataset selection exceed 1 MiB")
    return frame


GRAPH_CATALOG_ROUTE = "/v1/graphs"
CHECKPOINT_PLAN_ROUTE = "/v1/maintenance/checkpoint"
WAL_INVENTORY_ROUTE = "/v1/maintenance/wal"
GRAPH_HEALTH_ROUTE = "/v1/maintenance/health"
GRAPH_INFO_ROUTE = "/v1/maintenance/info"
SUBCLASS_MEMBERSHIP_ROUTE = "/v1/maintenance/subclass-membership"
DOMAIN_RANGE_MEMBERSHIP_ROUTE = "/v1/maintenance/domain-range-membership"
SUBPROPERTY_MEMBERSHIP_ROUTE = "/v1/maintenance/subproperty-membership"
EQUIVALENT_CLASS_MEMBERSHIP_ROUTE = "/v1/maintenance/equivalent-class-membership"
VERIFY_ROUTE = "/v1/maintenance/verify"
RECEIPT_PREFLIGHT_ROUTE = "/v1/maintenance/receipt-preflight"
RECEIPT_SEGMENT_STATUS_ROUTE = "/v1/maintenance/receipt-segment-status"
ACTIVE_RECEIPT_ROUTE = "/v1/maintenance/active-receipts"
SHACL_VALIDATE_ROUTE = "/v1/maintenance/validate"
UPDATE_PREVIEW_ROUTE = "/v1/maintenance/update-preview"
EXPLORATION_ROUTES = {"/v1/neighbors": "dataset-neighbors", "/v1/neighborhood": "dataset-neighbors",
                      "/v1/shortest-path": "dataset-shortest-path"}
EXPLORATION_MAX_BYTES = 1024 * 1024
WORKBENCH_ROUTES = {
    "/workbench": ("workbench.html", "text/html"),
    "/workbench/style.css": ("workbench.css", "text/css"),
    "/workbench/explore.js": ("workbench.js", "text/javascript"),
}
WORKBENCH_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                 "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_BLANK = re.compile(r"_:[^\s<>\x00-\x1f\x7f]{1,2046}")
_MAX_TRAVERSAL_PREDICATES = 8


def graph_catalog_args(query):
    def invalid(message):
        raise Problem(400, "graph_catalog_parameters", message)

    try:
        if len(query) > 256 or _BAD_PERCENT.search(query):
            raise ValueError
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=3)
    except ValueError:
        invalid("invalid graph catalog parameters")
    options = dict(pairs)
    if (len(options) != len(pairs) or options.keys() - {"limit", "offset", "version"}
            or not all(options.values())):
        invalid("unknown, repeated, or empty graph catalog parameter")
    limit, offset, version = options.get("limit", "50"), options.get("offset", "0"), options.get("version")
    if not re.fullmatch(r"[0-9]{1,3}", limit) or not 1 <= int(limit) <= 100:
        invalid("limit must be in 1..100")
    if not re.fullmatch(r"[0-9]{1,19}", offset):
        invalid("offset must be a nonnegative integer with at most 19 digits")
    if version is not None and not _VERSION.fullmatch(version):
        invalid("invalid dataset version")
    if int(offset) and version is None:
        invalid("offset requires a dataset version")
    args = ["--json", "--limit", limit, "--offset", offset]
    if version is not None:
        args.extend(("--expect-version", version))
    return args


def active_receipt_args(query):
    def invalid():
        raise Problem(400, "active_receipt_parameters", "expected limit 1..100 and optional exclusive receipt cursor with exact version")
    try:
        if len(query)>256 or _BAD_PERCENT.search(query):
            invalid()
        pairs=parse_qsl(query,keep_blank_values=True,strict_parsing=True,errors="strict",max_num_fields=3)
    except ValueError:
        invalid()
    options=dict(pairs)
    if len(options)!=len(pairs) or options.keys()-{"limit","after","version"} or not all(options.values()):
        invalid()
    limit,after,version=options.get("limit","50"),options.get("after"),options.get("version")
    if (not re.fullmatch(r"[0-9]{1,3}",limit) or not 1<=int(limit)<=100
            or (after is not None and (not WRITE_REQUEST_ID.fullmatch(after) or version is None))
            or (version is not None and not _VERSION.fullmatch(version))):
        invalid()
    args=["--limit",limit]
    if after is not None:args.extend(("--after",after))
    if version is not None:args.extend(("--expect-version",version))
    return args,int(limit),after,version


def graph_health_args(query):
    def invalid():
        raise Problem(400, "graph_health_parameters", "expected a graph and optional catalog version")

    try:
        if len(query) > 8192 or _BAD_PERCENT.search(query):
            invalid()
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=2)
    except ValueError:
        invalid()
    options = dict(pairs)
    if (len(options) != len(pairs) or options.keys() - {"graph", "version"}
            or "graph" not in options or not all(options.values())):
        invalid()
    graph, version = options["graph"], options.get("version")
    if graph != "DEFAULT" and not valid_export_graph_iri(graph):
        invalid()
    if version is not None and not _VERSION.fullmatch(version):
        invalid()
    return graph, version


def graph_info_args(query):
    # Both fields required. Do not silently refresh a version or count the
    # entire dataset when the caller omitted the graph selector.
    try:
        graph, version = graph_health_args(query)
    except Problem:
        raise Problem(400, "graph_info_parameters", "expected a graph and exact catalog version") from None
    if version is None:
        raise Problem(400, "graph_info_parameters", "expected a graph and exact catalog version")
    return ["--graph", "DEFAULT" if graph == "DEFAULT" else "<" + graph + ">",
            "--expect-version", version], graph, version


def subclass_membership_args(query):
    def invalid():
        raise Problem(400, "membership_parameters", "expected distinct data and schema graphs and exact catalog version")
    try:
        if len(query)>16384 or _BAD_PERCENT.search(query):
            invalid()
        pairs=parse_qsl(query,keep_blank_values=True,strict_parsing=True,errors="strict",max_num_fields=3)
    except ValueError:
        invalid()
    o=dict(pairs)
    if len(pairs)!=3 or o.keys()!={"data","schema","version"}:
        invalid()
    data,schema,version=(o[k] for k in ("data","schema","version"))
    if not membership_graph(data) or not membership_graph(schema) or data==schema or not _VERSION.fullmatch(version):
        invalid()
    return ["<"+data+">","<"+schema+">","--expect-version",version],data,schema,version


def verification_args(query, *, allow_triple_count=False):
    def invalid():
        raise Problem(400, "verification_parameters", "expected an exact catalog version and optional graph/count")

    try:
        if len(query) > 8192 or _BAD_PERCENT.search(query):
            invalid()
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=3 if allow_triple_count else 2)
    except ValueError:
        invalid()
    options = dict(pairs)
    allowed = {"graph", "version", "with_triple_count"} if allow_triple_count else {"graph", "version"}
    if (len(options) != len(pairs) or options.keys() - allowed
            or "version" not in options or not all(options.values())):
        invalid()
    version, graph = options["version"], options.get("graph")
    with_triple_count = "with_triple_count" in options
    if with_triple_count and (graph is None or options["with_triple_count"] != "true"):
        invalid()
    if not _VERSION.fullmatch(version) or (graph is not None and graph != "DEFAULT" and not valid_export_graph_iri(graph)):
        invalid()
    args = [] if graph is None else ["--graph", "DEFAULT" if graph == "DEFAULT" else "<" + graph + ">"]
    args.extend(("--expect-version", version))
    if with_triple_count:
        args.append("--with-triple-count")
    return args, graph, version, with_triple_count


def decode_verification_receipt(output, graph, version, with_triple_count=False):
    try:
        return parse_verification_receipt(output, graph, version, with_triple_count)
    except (ValueError, TypeError, KeyError, RecursionError):
        raise Problem(500, "engine_error", "invalid verification receipt") from None


def shacl_validate_args(query):
    def invalid():
        raise Problem(400, "shacl_parameters", "expected distinct data and shapes graphs, and optional catalog version")

    try:
        if len(query) > 16384 or _BAD_PERCENT.search(query):
            invalid()
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=3)
    except ValueError:
        invalid()
    options = dict(pairs)
    if (len(options) != len(pairs) or options.keys() - {"data", "shapes", "version"}
            or not {"data", "shapes"} <= options.keys() or not all(options.values())):
        invalid()
    data, shapes, version = options["data"], options["shapes"], options.get("version")
    if ((data != "DEFAULT" and not valid_export_graph_iri(data)) or not valid_export_graph_iri(shapes)
            or data == shapes or (version is not None and not _VERSION.fullmatch(version))):
        invalid()
    args = ["DEFAULT" if data == "DEFAULT" else "<" + data + ">", "<" + shapes + ">"]
    args.extend(("--expect-version", version) if version is not None else ("--with-version",))
    return args, None if data == "DEFAULT" else data, shapes, version


def update_preview_args(query):
    def invalid():
        raise Problem(400, "update_preview_parameters", "expected an exact catalog version and optional data/shapes pair")
    try:
        if len(query) > 16384 or _BAD_PERCENT.search(query):
            invalid()
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, errors="strict", max_num_fields=3)
    except ValueError:
        invalid()
    options = dict(pairs)
    if len(options) != len(pairs) or options.keys() not in ({"version"}, {"version", "data", "shapes"}):
        invalid()
    version = options["version"]
    if not _VERSION.fullmatch(version):
        invalid()
    args = ["-", "--expect-version", version, "--dry-run"]
    if "shapes" not in options:
        return args, version, None, None
    data, shapes = options["data"], options["shapes"]
    if ((data != "DEFAULT" and not valid_export_graph_iri(data)) or not valid_export_graph_iri(shapes)
            or data == shapes):
        invalid()
    args.extend(("--validate", "DEFAULT" if data == "DEFAULT" else "<" + data + ">", "<" + shapes + ">"))
    return args, version, None if data == "DEFAULT" else data, shapes


def checkpoint_plan_args(query):
    def invalid():
        raise Problem(400, "checkpoint_plan_parameters", "invalid checkpoint preview parameters")

    try:
        if len(query) > 8192 or _BAD_PERCENT.search(query):
            invalid()
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                          errors="strict", max_num_fields=4)
    except ValueError:
        invalid()
    options = dict(pairs)
    if (len(options) != len(pairs) or options.keys() - {"mode", "min_wal_segments", "graph", "version"}
            or not all(options.values())):
        invalid()
    mode = options.get("mode", "full")
    if mode not in ("full", "wal"):
        invalid()
    minimum = options.get("min_wal_segments")
    if minimum is not None and (not re.fullmatch(r"[0-9]{1,10}", minimum)
            or not (2 if mode == "wal" else 1) <= int(minimum) <= 2147483647):
        invalid()
    graph, version = options.get("graph"), options.get("version")
    if graph is not None and graph != "DEFAULT" and not valid_export_graph_iri(graph):
        invalid()
    if version is not None and not _VERSION.fullmatch(version):
        invalid()
    args = ["--wal-only"] if mode == "wal" else []
    args.append("--dry-run")
    if minimum is not None:
        args.extend(("--min-wal-segments", minimum))
    if graph is not None:
        args.extend(("--graph", graph if graph == "DEFAULT" else "<" + graph + ">"))
    if version is not None:
        args.extend(("--expect-version", version))
    return args


def exploration_args(path, query):
    shortest = path == "/v1/shortest-path"
    positional = ("source", "target") if shortest else ("node",)
    allowed = {*positional, "graph", "scope", "predicate", "direction", "max_edges", "version"}
    multi_hop = shortest or path == "/v1/neighborhood"
    if multi_hop:
        allowed.add("max_hops")

    def invalid(message):
        raise Problem(400, "exploration_parameters", message)

    try:
        if len(query) > 8192 or _BAD_PERCENT.search(query):
            raise ValueError
        pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, errors="strict",
                          max_num_fields=8 + _MAX_TRAVERSAL_PREDICATES)
    except ValueError:
        invalid("invalid exploration parameters")
    opts = [(name, value) for name, value in pairs if name != "predicate"]
    predicates = [value for name, value in pairs if name == "predicate"]
    options = dict(opts)
    if len(options) != len(opts) or options.keys() - allowed or not all(value for _, value in pairs):
        invalid("unknown, repeated, or empty exploration parameter")
    if len(predicates) > _MAX_TRAVERSAL_PREDICATES:
        invalid("expected at most eight distinct predicate IRIs")
    if not all(name in options for name in positional):
        invalid("missing exploration endpoint")
    version = options.get("version")
    if version and not _VERSION.fullmatch(version):
        invalid("invalid dataset version")

    def term(value, *, resource=False):
        if len(value.encode("utf-8")) > 2048:
            invalid("RDF term exceeds 2048 bytes")
        if resource and _BLANK.fullmatch(value):
            if version is None:
                invalid("blank nodes require a dataset version")
            return value
        if value.startswith("<") and value.endswith(">"):
            value = value[1:-1]
        if not _IRI_SCHEME.match(value) or any(
                c.isspace() or ord(c) <= 0x20 or ord(c) == 0x7f or c in '<>"{}|^`\\' for c in value):
            invalid("expected an absolute IRI")
        return "<" + value + ">"

    args = [term(options[name], resource=True) for name in positional]
    scope = options.get("scope", "default")
    if scope not in ("default", "all") or ("scope" in options and "graph" in options):
        invalid("pass one of scope=default, scope=all or graph")
    if scope == "all":
        args.append("--all-graphs")
    if "graph" in options:
        args.extend(("--graph", term(options["graph"])))
    predicates = [term(value) for value in predicates]
    if len(set(predicates)) != len(predicates):
        invalid("expected distinct predicate IRIs")
    for predicate in predicates:
        args.extend(("--predicate", predicate))
    direction = options.get("direction", "out")
    if direction not in ("out", "in", "both"):
        invalid("expected direction out, in or both")
    args.extend(("--direction", direction))
    for key, default, maximum in (("max_edges", "200", 1000), ("max_hops", "8", 64)):
        if key == "max_hops" and not multi_hop:
            continue
        value = options.get(key, default)
        if not re.fullmatch(r"[0-9]{1,4}", value) or not 1 <= int(value) <= maximum:
            invalid(f"{key} must be in 1..{maximum}")
        args.extend(("--" + key.replace("_", "-"), value))
    args.extend(("--expect-version", version) if version else ("--with-version",))
    return args


EVIDENCE_REQUEST_BYTES = 128 * 1024
EVIDENCE_MAX_RESULT_BYTES = 1024 * 1024
_EVIDENCE_SIZES = {"limit": (32, "--limit"), "candidates": (128, "--candidates"),
                   "vector_budget": (100000, "--vector-budget"), "depth": (2, "--depth"),
                   "edges": (16, "--edges")}


def bounded_evidence_string(value, maximum):
    if type(value) is not str or "\x00" in value or len(value.encode("utf-8")) > maximum:
        raise ValueError("invalid evidence string")
    return value


def evidence_iri(value):
    value = bounded_evidence_string(value, 2048)
    if not _IRI_SCHEME.match(value) or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '<>"{}|^`\\' for c in value):
        raise ValueError("expected an absolute graph or predicate IRI")
    return "<" + value + ">"


def evidence_config(dataset, indexes, filters):
    if (indexes or filters) and not dataset:
        raise ValueError("evidence indexes require a managed dataset")
    registered = {}
    selections = {}

    def graph_arg(name):
        return "-" if name == "-" else evidence_iri(name)

    def require_file(name):
        path = Path(name).resolve(strict=True)
        if not path.is_file():
            raise ValueError("evidence inputs must be files")
        return path

    for graph, text, vector in indexes:
        term = graph_arg(graph)
        if term in registered:
            raise ValueError("duplicate evidence graph")
        registered[term] = (require_file(text), require_file(vector))
    for graph, alias, query in filters:
        term = graph_arg(graph)
        if term not in registered or not QUERY_ID.fullmatch(alias) or (term, alias) in selections:
            raise ValueError("invalid or duplicate evidence filter registration")
        selections[term, alias] = require_file(query)
    return registered, selections


def evidence_args(body, indexes, filters):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("duplicate key")
        return result

    def nonfinite(_value):
        raise ValueError("nonfinite number")

    def integer(token):
        if len(token) > 64:
            raise ValueError("oversized integer")
        return int(token)

    def real(token):
        if len(token) > 128:
            raise ValueError("oversized number")
        return float(token)

    try:
        obj = json.loads(body.decode("utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite,
                         parse_int=integer, parse_float=real)
        keys = {"graph", "text", "vector", "filter", "expand"} | _EVIDENCE_SIZES.keys()
        if type(obj) is not dict or "graph" not in obj or obj.keys() - keys:
            raise ValueError("unknown field or missing graph")
        graph = "-" if obj["graph"] is None else evidence_iri(obj["graph"])
        text = bounded_evidence_string(obj.get("text", ""), 8192)
        vector = obj.get("vector")
        if vector is not None:
            if (type(vector) is not list or not 1 <= len(vector) <= 4096 or
                    any(type(v) not in (int, float) or not -3.4028234663852886e38 <= v <= 3.4028234663852886e38
                        for v in vector) or not any(vector)):
                raise ValueError("invalid vector")
        vector_arg = "-" if vector is None else json.dumps(vector, separators=(",", ":"), allow_nan=False)
        if len(vector_arg) > 120 * 1024 or obj.get("limit", 10) > obj.get("candidates", 32):
            raise ValueError("inconsistent sizes")
        options = []
        for name, (maximum, flag) in _EVIDENCE_SIZES.items():
            if name in obj:
                n = obj[name]
                if type(n) is not int or not 0 <= n <= maximum:
                    raise ValueError("invalid size")
                options.extend((flag, str(n)))
        if "expand" in obj:
            options.extend(("--expand", evidence_iri(obj["expand"])))
        alias = obj.get("filter")
        if alias is not None and (type(alias) is not str or not QUERY_ID.fullmatch(alias)):
            raise ValueError("invalid filter name")
    except (ValueError, TypeError, RecursionError):
        raise Problem(400, "evidence_request", "invalid evidence request shape or bounds") from None
    if graph not in indexes:
        raise Problem(404, "evidence_graph", "graph is not registered for evidence retrieval")
    if alias is not None:
        if (graph, alias) not in filters:
            raise Problem(400, "evidence_filter", "filter is not registered for this graph")
        options.extend(("--filter", filters[graph, alias]))
    return [*indexes[graph], graph, vector_arg, text, *options]


class CancellableRead:
    def __init__(self):
        self.lock = Lock()
        self.cancelled = False
        self.child = None
        self.running = False
        self.registered = time.monotonic()

    def start(self):
        with self.lock:
            if self.cancelled:
                raise Problem(409, "query_cancelled", "query was cancelled")
            self.running = True

    def check(self):
        with self.lock:
            if self.cancelled:
                raise Problem(409, "query_cancelled", "query was cancelled")

    def snapshot(self, now):
        with self.lock:
            state = "cancelling" if self.cancelled else "running" if self.running else "queued"
            return state, max(0, int((now - self.registered) * 1000))

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.child is not None:
                self.child.terminate()

    def attach(self, child):
        with self.lock:
            if self.cancelled:
                raise Problem(409, "query_cancelled", "query was cancelled")
            self.child = child

    def detach(self):
        with self.lock:
            if self.cancelled and self.child is not None:
                self.child.wait()
            self.child = None


class Endpoint(HTTPServer):
    request_queue_size = 64

    def __init__(self, binary, snapshot, port=0, updates=False, memory_mib=64, timeout_ms=30000,
                 workers=4, queue_size=16, dataset=False, dataset_disk_reads=False,
                 evidence_indexes=(), evidence_filters=(),
                 memory_explorer=None, memory_predicate=None, memory_index_mib=256,
                 memory_graph=None, *, service_base=None, auth_policy=None, dataset_bounded_data_writes=False,
                 auth_audit=None, fixed_catalog_version=None, dataset_coordinate_writes=False, dataset_scope_default_reads=False,
                 dataset_reuse_default_reads=False, dataset_write_receipts=False, fixed_catalog_readiness=False,
                 dataset_scope_named_reads=False,
                 dataset_auto_wal_compact_segments=None,
                 dataset_auto_wal_compact_interval_ms=None,
                 dataset_auto_wal_compact_timeout_ms=None, dataset_direct_graph_store=False,
                 request_header_timeout_ms=10000, dataset_reuse_named_reads=False,
                 dataset_verify_address_space_mib=None, dataset_update_preview_address_space_mib=None, dataset_guarded_write_address_space_mib=None, recorded_min_free_bytes=None, recorded_receipt_warning_slots=None,
                 recorded_cold_warning_segments=None, dataset_recorded_append_address_space_mib=None,
                 recorded_append_min_free_bytes=None,
                 dataset_auto_wal_publication_retry_ms=None, dataset_auto_wal_max_graphs_per_pass=None, dataset_auto_wal_allow_budget_skip=False, dataset_auto_wal_rotate_graphs=False,
                 tls_context=None, dataset_staged_transactions=False, dataset_personalized_rank=False,
                 recorded_write_execution_timeout_ms=None, dataset_bulk_export_mib=None):
        if tls_context is not None and (auth_policy is None or dataset_direct_graph_store
                                        or not isinstance(tls_context, ssl.SSLContext)
                                        or tls_context.protocol != ssl.PROTOCOL_TLS_SERVER
                                        or tls_context.minimum_version < ssl.TLSVersion.TLSv1_2):
            raise ValueError("local TLS requires authenticated server TLS 1.2+ without direct Graph Store")
        self.tls_context = tls_context
        self.scheme = "https" if tls_context is not None else "http"
        self.binary = str(Path(binary).resolve(strict=True))
        self.snapshot = Path(snapshot).resolve(strict=True)
        self.updates = updates
        self.auth_policy = auth_policy
        self.fixed_catalog_version = fixed_catalog_version
        if type(dataset_personalized_rank) is not bool:
            raise ValueError("personalized rank requires an explicit boolean opt-in")
        if dataset_personalized_rank:
            if (not (dataset and dataset_disk_reads) or auth_policy is None
                    or auth_policy.version not in (1, 2) or auth_policy.graph_scoped
                    or fixed_catalog_version is not None
                    or not any(credential.role in ("read", "operator") for _, credential in auth_policy.credentials)):
                raise ValueError("personalized rank requires authenticated unrestricted managed disk reads "
                                 "and a broad read or operator credential")
            try:
                native_help = subprocess.run([self.binary, "--help"], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             timeout=READINESS_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                raise ValueError("native personalized rank support is unavailable") from None
            if native_help.returncode or not any(
                    line.startswith(b"  triplebit dataset-personalized-rank ") and b"--expect-version" in line
                    and b"--timeout-ms" in line and b"--max-nodes" in line
                    for line in native_help.stdout.splitlines()):
                raise ValueError("native personalized rank support is unavailable")
        self.dataset_personalized_rank = dataset_personalized_rank
        if dataset_bulk_export_mib is not None:
            if (type(dataset_bulk_export_mib) is not int or not 1 <= dataset_bulk_export_mib <= 64
                    or not (dataset and dataset_disk_reads) or auth_policy is None
                    or auth_policy.version not in (1, 2) or auth_policy.graph_scoped
                    or fixed_catalog_version is not None or service_base is not None
                    or not any(credential.role in ("read", "operator") for _, credential in auth_policy.credentials)):
                raise ValueError("bulk export requires authenticated unrestricted managed disk reads, "
                                 "a broad read or operator credential, and 1..64 MiB")
            try:
                native_support = subprocess.run([self.binary, "dataset-bulk-tsv-query", "--capabilities"], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             timeout=READINESS_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                raise ValueError("native bulk TSV support is unavailable") from None
            if native_support.returncode or native_support.stdout != b"bulk-tsv-query-v1\n":
                raise ValueError("native bulk TSV support is unavailable")
        self.bulk_export_limit = None if dataset_bulk_export_mib is None else dataset_bulk_export_mib * 1024 * 1024
        self._bulk_export_slot = BoundedSemaphore(1) if self.bulk_export_limit is not None else None
        if dataset_verify_address_space_mib is not None:
            if not sys.platform.startswith("linux"):
                raise ValueError("bounded dataset verification requires Linux")
            if (type(dataset_verify_address_space_mib) is not int
                    or not 32 <= dataset_verify_address_space_mib <= 4096):
                raise ValueError("dataset verification address-space limit must be in 32..4096 MiB")
            if not dataset or auth_policy is None or auth_policy.graph_scoped or fixed_catalog_version is not None:
                raise ValueError("bounded dataset verification requires an authenticated unrestricted managed catalog")
        self.dataset_verify_address_space_mib = dataset_verify_address_space_mib
        if dataset_update_preview_address_space_mib is not None:
            if not sys.platform.startswith("linux"):
                raise ValueError("bounded update preview requires Linux")
            if (type(dataset_update_preview_address_space_mib) is not int
                    or not 32 <= dataset_update_preview_address_space_mib <= 4096):
                raise ValueError("update preview address-space limit must be in 32..4096 MiB")
            if not dataset or auth_policy is None or auth_policy.graph_scoped or fixed_catalog_version is not None:
                raise ValueError("bounded update preview requires an authenticated unrestricted managed catalog")
        self.dataset_update_preview_address_space_mib = dataset_update_preview_address_space_mib
        if dataset_guarded_write_address_space_mib is not None:
            if not sys.platform.startswith("linux"):
                raise ValueError("bounded guarded recorded writes require Linux")
            if (type(dataset_guarded_write_address_space_mib) is not int
                    or not 32 <= dataset_guarded_write_address_space_mib <= 4096):
                raise ValueError("guarded write address-space limit must be in 32..4096 MiB")
            if (not (dataset and updates and dataset_coordinate_writes and dataset_write_receipts)
                    or auth_policy is None or auth_policy.graph_scoped or fixed_catalog_version is not None
                    or not any(credential.role == "write" for _, credential in auth_policy.credentials)):
                raise ValueError("guarded recorded writes require authenticated unrestricted coordinated managed writes and receipts")
            if service_base is not None:
                raise ValueError("guarded recorded writes do not support a service base")
            # Older CLI packages have only the publishing-unaware preview
            # limit. Fail startup before enabling this write route.
            try:
                help_result = subprocess.run([self.binary, "--help"], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=READINESS_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                raise ValueError("native bounded guarded recorded write support is unavailable") from None
            if help_result.returncode or not any(line.startswith(b"  triplebit dataset-update ")
                    and b"--request-id" in line and b"dry-run or guarded ID" in line
                    and (recorded_min_free_bytes is None or b"--recorded-min-free-bytes" in line)
                    for line in help_result.stdout.splitlines()):
                raise ValueError("native bounded guarded recorded write support is unavailable")
        self.dataset_guarded_write_address_space_mib = dataset_guarded_write_address_space_mib
        if dataset_recorded_append_address_space_mib is not None:
            if not sys.platform.startswith("linux"):
                raise ValueError("bounded recorded graph append requires Linux")
            if (type(dataset_recorded_append_address_space_mib) is not int
                    or not 32 <= dataset_recorded_append_address_space_mib <= 4096
                    or not (dataset and updates) or auth_policy is None or not auth_policy.graph_append_only
                    or auth_audit is None or fixed_catalog_version is not None
                    or dataset_coordinate_writes or dataset_write_receipts):
                raise ValueError("recorded graph append requires audited version-5 graph-scoped writes and 32..4096 MiB")
            try:
                native_help = subprocess.run([self.binary, "--help"], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=READINESS_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                raise ValueError("native recorded graph append support is unavailable") from None
            if native_help.returncode or not any(line.startswith(b"  triplebit dataset-append-graph ")
                    and b"--request-id" in line and b"--address-space-mib" in line
                    and (recorded_append_min_free_bytes is None or b"--recorded-min-free-bytes" in line)
                    for line in native_help.stdout.splitlines()):
                raise ValueError("native recorded graph append support is unavailable")
        if recorded_append_min_free_bytes is not None and (
                dataset_recorded_append_address_space_mib is None or type(recorded_append_min_free_bytes) is not int
                or not 1 <= recorded_append_min_free_bytes <= 2**63 - 1):
            raise ValueError("recorded append storage reserve requires opt-in recorded graph append")
        self.dataset_recorded_append_address_space_mib = dataset_recorded_append_address_space_mib
        self.recorded_append_min_free_bytes = recorded_append_min_free_bytes
        if dataset_direct_graph_store and not dataset:
            raise ValueError("direct Graph Store requires a managed dataset")
        self.dataset_direct_graph_store = dataset_direct_graph_store
        if fixed_catalog_readiness and fixed_catalog_version is None:
            raise ValueError("fixed-catalog readiness requires a fixed catalog version")
        self.fixed_catalog_readiness = fixed_catalog_readiness
        validate_default_read_scope(dataset_scope_default_reads, dataset=dataset, disk=dataset_disk_reads,
                                    auth_policy=auth_policy)
        if dataset_reuse_default_reads and not dataset_scope_default_reads:
            raise ValueError("default read reuse requires --dataset-scope-default-reads")
        validate_named_read_scope(dataset_scope_named_reads, dataset=dataset, disk=dataset_disk_reads,
                                  auth_policy=auth_policy)
        if dataset_reuse_named_reads and not dataset_scope_named_reads:
            raise ValueError("named read reuse requires --dataset-scope-named-reads")
        self.dataset_reuse_named_reads = dataset_reuse_named_reads
        self.dataset_scope_named_reads = dataset_scope_named_reads
        self.dataset_scope_default_reads = dataset_scope_default_reads
        self.dataset_reuse_default_reads = dataset_reuse_default_reads
        validate_fixed_catalog_mode(fixed_catalog_version, dataset=dataset, disk=dataset_disk_reads,
                                    updates=updates,
                                    other_features=(evidence_indexes or evidence_filters or
                                                    memory_explorer or memory_predicate or memory_graph or
                                                    dataset_bounded_data_writes or dataset_direct_graph_store),
                                    graph_scoped=bool(auth_policy is not None and auth_policy.graph_scoped))
        check_graph_scoped_profile(auth_policy, dataset=dataset, updates=updates,
                                   other_features=bool(service_base or evidence_indexes or evidence_filters
                                                       or memory_explorer or dataset_direct_graph_store),
                                   bounded_data_writes=dataset_bounded_data_writes)
        if auth_policy is not None and auth_policy.graph_append_only and auth_audit is None:
            raise ValueError("graph append credentials require a local authorization audit log")
        if auth_audit is not None and auth_policy is None:
            raise ValueError("authorization audit requires local API credentials")
        if auth_audit is not None and auth_audit.version != auth_policy.audit_version:
            raise ValueError("authorization audit version must match the credentials configuration")
        self.auth_audit = auth_audit
        self.dataset = dataset
        self._service_base = service_base_prologue(service_base)
        self.evidence_indexes, self.evidence_filters = evidence_config(dataset, evidence_indexes, evidence_filters)
        if dataset_disk_reads and not dataset:
            raise ValueError("dataset disk reads require a managed dataset")
        self.dataset_disk_reads = dataset_disk_reads
        if dataset_bounded_data_writes and not (dataset and updates):
            raise ValueError("bounded data writes require a writable managed dataset")
        self.dataset_bounded_data_writes = dataset_bounded_data_writes
        if dataset_coordinate_writes and (not (dataset and updates)
                                          or (auth_policy is not None and auth_policy.graph_scoped)):
            raise ValueError("coordinated writes require a writable managed dataset without graph-scoped credentials")
        self.dataset_coordinate_writes = dataset_coordinate_writes
        if dataset_write_receipts and (not dataset_coordinate_writes or fixed_catalog_version is not None):
            raise ValueError("write receipts require coordinated managed updates")
        self.dataset_write_receipts = dataset_write_receipts
        if recorded_write_execution_timeout_ms is not None and (
                not dataset_write_receipts or type(recorded_write_execution_timeout_ms) is not int
                or not 100 <= recorded_write_execution_timeout_ms <= 600000):
            raise ValueError("recorded write execution timeout requires receipts and 100..600000 ms")
        self.recorded_write_execution_timeout_ms = recorded_write_execution_timeout_ms
        if dataset_staged_transactions and (
                not (dataset and updates and dataset_coordinate_writes and dataset_write_receipts)
                or auth_policy is None or auth_policy.version != 2
                or not any(credential.role == "write" for _, credential in auth_policy.credentials)
                or fixed_catalog_version is not None or service_base is not None):
            raise ValueError("staged transactions require named version-2 write credentials, "
                             "coordinated managed recorded writes and no service base")
        self.staged_transactions = staged_transactions.Registry() if dataset_staged_transactions else None
        if recorded_receipt_warning_slots is not None:
            if (type(recorded_receipt_warning_slots) is not int or not 1 <= recorded_receipt_warning_slots <= 4096
                    or not dataset_write_receipts or auth_policy is None
                    or not any(credential.role == "operator" for _, credential in auth_policy.credentials)):
                raise ValueError("receipt warning requires authenticated recorded writes, an operator credential and 1..4096 slots")
        if recorded_cold_warning_segments is not None:
            if (type(recorded_cold_warning_segments) is not int or not 1 <= recorded_cold_warning_segments <= 64
                    or not dataset_write_receipts or auth_policy is None
                    or not any(credential.role == "operator" for _, credential in auth_policy.credentials)):
                raise ValueError("cold receipt warning requires authenticated recorded writes, an operator credential and 1..64 segments")
        self.recorded_cold_warning_segments = recorded_cold_warning_segments
        if recorded_min_free_bytes is not None:
            if not dataset_write_receipts or type(recorded_min_free_bytes) is not int or not 1 <= recorded_min_free_bytes <= 2**63 - 1:
                raise ValueError("recorded storage reserve requires write receipts and 1..9223372036854775807 bytes")
            # Fail startup if an older native worker cannot enforce the
            # requested protection. No frame is sent and no data is written.
            try:
                probe = subprocess.run(
                    [self.binary, "dataset-protocol-worker", str(self.snapshot), "--coordinate-writes",
                     "--write-receipts", "--recorded-min-free-bytes", str(recorded_min_free_bytes),
                     "--memory-mib", "1"], input=b"", capture_output=True, timeout=READINESS_TIMEOUT_SECONDS)
            except (OSError, subprocess.TimeoutExpired):
                raise ValueError("native recorded storage reserve is unavailable") from None
            if probe.returncode != 0 or probe.stdout:
                raise ValueError("native recorded storage reserve is unavailable")
        self.recorded_min_free_bytes = recorded_min_free_bytes
        maintenance = validate_wal_maintenance(
            dataset_auto_wal_compact_segments, dataset_auto_wal_compact_interval_ms,
            dataset_auto_wal_compact_timeout_ms, dataset=dataset, updates=updates,
            coordinated=dataset_coordinate_writes,
            graph_scoped=bool(auth_policy is not None and auth_policy.graph_scoped),
            resident=bool(memory_explorer), publication_retry_ms=dataset_auto_wal_publication_retry_ms,
            max_graphs_per_pass=dataset_auto_wal_max_graphs_per_pass,
            allow_budget_skip=dataset_auto_wal_allow_budget_skip, rotate_graphs=dataset_auto_wal_rotate_graphs)
        self.wal_maintenance = None
        self.memory_explorer = None
        if bool(memory_explorer) != bool(memory_predicate) or (memory_explorer and not dataset):
            raise ValueError("memory explorer requires a managed dataset, worker binary and explicit predicates")
        if memory_graph is not None:
            if not memory_explorer:
                raise ValueError("memory explorer graph requires a worker and predicate")
            memory_graph = evidence_iri(memory_graph)
        if memory_explorer:
            if not 1 <= memory_index_mib <= 4096:
                raise ValueError("memory explorer budget must be in 1..4096 MiB")
            selected = (memory_predicate,) if isinstance(memory_predicate, str) else memory_predicate
            if not isinstance(selected, (list, tuple)) or not 1 <= len(selected) <= _MAX_TRAVERSAL_PREDICATES:
                raise ValueError("expected one to eight explicit memory explorer predicates")
            memory_predicate = tuple(evidence_iri(p) for p in selected)
            if len(set(memory_predicate)) != len(memory_predicate):
                raise ValueError("duplicate memory explorer predicates")
        self.metrics = Metrics(self.recorded_min_free_bytes, recorded_receipt_warning_slots, recorded_cold_warning_segments)
        if type(request_header_timeout_ms) is not int or not 100 <= request_header_timeout_ms <= 60000:
            raise ValueError("request header timeout must be in 100..60000 ms")
        self.request_header_timeout_ms = request_header_timeout_ms
        if memory_mib < 1 or timeout_ms < 1:
            raise ValueError("memory and time budgets must be positive")
        self.memory_mib = memory_mib
        self.timeout_ms = timeout_ms
        if maintenance is not None:
            self.wal_maintenance = WalMaintenance(self.binary, self.snapshot, self.memory_mib,
                                                  maintenance, self.metrics)
        if fixed_catalog_version is not None:
            # Startup preflight is not the request guard; the native worker
            # reopens the versioned disk snapshot on each query.
            try:
                pinned = subprocess.run(
                    [self.binary, "dataset-list", self.snapshot, "--json", "--limit", "1",
                     "--expect-version", fixed_catalog_version], stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=READINESS_TIMEOUT_SECONDS)
                if pinned.returncode == 4:
                    raise ValueError("fixed catalog version is no longer available")
                if pinned.returncode or json.loads(pinned.stdout).get("version") != fixed_catalog_version:
                    raise ValueError("cannot open the fixed catalog version")
            except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, AttributeError) as error:
                raise ValueError("cannot open the fixed catalog version") from error
        if workers < 1 or queue_size < 0:
            raise ValueError("workers must be positive and queue size nonnegative")
        # Keep two bounded control connections available while every query
        # slot is occupied, so consecutive cancellation requests do not race
        # the first handler's connection teardown.
        self._slots = BoundedSemaphore(workers + queue_size + 2)
        self.admission = BoundedSemaphore(workers + queue_size)
        self._queries = {}
        self._query_lock = Lock()
        self._readiness_lock = Lock()
        self._metrics_metadata_lock = Lock()
        self._metrics_metadata_next = 0.0
        self._verification_lock = Lock()
        self._writers = Lock()
        self._children = {}
        self._child_lock = Lock()
        self._pool = ThreadPoolExecutor(max_workers=workers + queue_size + 2, thread_name_prefix="triplebit-http")
        # Both storage modes serialize updates and can wait behind file
        # locks. Reserve reader execution capacity instead of filling the
        # shared engine pool with updates waiting for the service writer.
        split = updates and workers > 1
        self._write_slots = BoundedSemaphore(1 + queue_size) if split else None
        self._write_engine = ThreadPoolExecutor(max_workers=1, thread_name_prefix="triplebit-writer") if split else None
        self._engines = ThreadPoolExecutor(max_workers=workers - int(split), thread_name_prefix="triplebit-engine")
        self._refusal_drain = None
        self._stop_accepting = False
        super().__init__(("127.0.0.1", port), Handler)
        try:
            if self.tls_context is None:
                self._refusal_drain = RefusalDrain()
        except (OSError, RuntimeError):
            # No optional drain resources: retain immediate bounded
            # refusal behavior rather than failing service startup.
            pass
        if memory_explorer:
            try:
                self.memory_explorer = MemoryExplorer(memory_explorer, self.snapshot, memory_predicate,
                                                      memory_index_mib, memory_graph)
            except Exception:
                self.server_close()
                raise
        if self.wal_maintenance is not None:
            try:
                self.wal_maintenance.start()
            except Exception:
                self.server_close()
                raise

    def server_bind(self):
        # HTTPServer otherwise does a reverse hostname lookup during bind.
        # This endpoint is always numeric loopback and needs no DNS to start.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        # SIGTERM can arrive after the main accept loop checks its stop flag.
        # Do not admit a connection observed after the stop request.
        if self._stop_accepting:
            self.shutdown_request(request)
            return
        if not self._slots.acquire(blocking=False):
            self.metrics.reject_connection()
            if self.tls_context is not None:
                # No plaintext busy response before a verified TLS handshake.
                # Do not admit extra handshakes on the accept thread.
                self.shutdown_request(request)
                return
            drain = self._refusal_drain
            if drain is not None and drain.offer(request):
                return
            # Bounded drain unavailable/full: best effort nonblocking
            # response and immediate resource release. No accept-thread
            # wait, unbounded refusal queue or engine/handler admission.
            try:
                request.setblocking(False)
                request.sendall(BUSY_RESPONSE)
            except OSError:
                pass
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
            if self.tls_context is not None:
                try:
                    request = self.tls_context.wrap_socket(request, server_side=True,
                                                           do_handshake_on_connect=False)
                    # Python's do_handshake uses a total socket timeout.
                    request.settimeout(min(10, self.request_header_timeout_ms / 1000))
                    request.do_handshake()
                    request.settimeout(10)
                except OSError:
                    # No HTTP parsing, peer text or plaintext error on
                    # incomplete/invalid TLS. Always release this slot.
                    return
            self.finish_request(request, address)
        except (ConnectionError, TimeoutError, ssl.SSLError):
            if self.tls_context is None:
                self.handle_error(request, address)
            # A TLS peer can disconnect just after negotiating, including
            # while OpenSSL writes session tickets. No HTTP reply is owed.
        except Exception:
            self.handle_error(request, address)
        finally:
            try:
                self.shutdown_request(request)
            finally:
                self._slots.release()

    def server_close(self):
        # Stop listening before waiting for maintenance or admitted work.
        super().server_close()
        if self.wal_maintenance is not None:
            self.wal_maintenance.close()
            self.wal_maintenance = None
        if self._refusal_drain is not None:
            self._refusal_drain.close()
            self._refusal_drain = None
        self._pool.shutdown(wait=True)
        self._engines.shutdown(wait=True)
        if self._write_engine is not None:
            self._write_engine.shutdown(wait=True)
        for child in self._children.values():
            self._close_child(child)
        self._children.clear()
        if self.memory_explorer is not None:
            self.memory_explorer.close()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def _metadata_probe(self, with_receipts=False):
        command = [self.binary, "dataset-health", self.snapshot]
        if self.fixed_catalog_readiness:
            command.extend(("--expect-version", self.fixed_catalog_version))
        if with_receipts:
            command.append("--with-receipt-headroom" if self.recorded_cold_warning_segments is not None
                           else "--with-receipt-usage")
        return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=READINESS_TIMEOUT_SECONDS)

    def readiness(self, *, with_receipts=False):
        def unavailable(reason):
            return 503, {"status": "not_ready", "check": "metadata", "reason": reason}

        # Health probes neither consume engine slots nor queue up subprocesses.
        if not self._readiness_lock.acquire(blocking=False):
            return unavailable("probe_busy")
        try:
            try:
                probe = self._metadata_probe(with_receipts=True) if with_receipts else self._metadata_probe()
                if self.fixed_catalog_readiness and probe.returncode == 4 and not probe.stdout.strip():
                    return unavailable("stale_dataset")
                result = json.loads(probe.stdout)
            except subprocess.TimeoutExpired:
                return unavailable("probe_timeout")
            except (OSError, ValueError):
                return unavailable("probe_failed")
            if not isinstance(result, dict) or result.get("check") != "metadata":
                return unavailable("probe_failed")
            if probe.returncode == 1 and result.get("status") == "not_ready":
                return unavailable("metadata_unavailable")
            counts = {key: result.get(key) for key in ("graphs", "named_graphs", "wal_segments")}
            if (probe.returncode != 0 or result.get("status") != "ready"
                    or any(type(value) is not int or value < 0 for value in counts.values())
                    or counts["graphs"] != counts["named_graphs"] + 1):
                return unavailable("probe_failed")
            if self.fixed_catalog_readiness:
                if result.get("version") != self.fixed_catalog_version:
                    return unavailable("probe_failed")
                counts["version"] = self.fixed_catalog_version
            if with_receipts:
                usage = result.get("receipt_usage")
                if (not isinstance(usage, dict) or set(usage) != {"version", "used", "limit", "remaining"}
                        or not isinstance(result.get("version"), str) or not result["version"]
                        or usage["version"] != result["version"]
                        or type(usage["used"]) is not int or not 0 <= usage["used"] <= 4096
                        or type(usage["limit"]) is not int or usage["limit"] not in (1024,4096)
                        or type(usage["remaining"]) is not int
                        or usage["remaining"] != max(0, usage["limit"] - usage["used"])):
                    return unavailable("probe_failed")
                counts["receipt_usage"] = usage
                if self.recorded_cold_warning_segments is not None:
                    cold = result.get("cold_headroom")
                    # A malformed/missing cold observation does not invalidate
                    # independently valid active usage. Never report zero or
                    # a healthy warning from an unobserved cold catalog.
                    if (isinstance(cold, dict) and set(cold) == {"segments_used", "segments_limit", "segments_remaining", "verified"}
                            and type(cold["segments_used"]) is int and 0 <= cold["segments_used"] <= 64
                            and type(cold["segments_limit"]) is int and cold["segments_limit"] == 64
                            and type(cold["segments_remaining"]) is int
                            and cold["segments_remaining"] == 64-cold["segments_used"] and cold["verified"] is False):
                        counts["cold_headroom"] = cold
            return 200, {"status": "ready", "check": "metadata", **counts}
        finally:
            self._readiness_lock.release()

    def metrics_metadata(self):
        # Limit only metrics-triggered probes, not explicit readiness or
        # selected-graph diagnostics. Never attribute old counts to a new scrape.
        with self._metrics_metadata_lock:
            now = time.monotonic()
            if now < self._metrics_metadata_next:
                return {"status": "not_ready", "reason": "scrape_throttled"}
            self._metrics_metadata_next = now + METRICS_METADATA_MIN_INTERVAL_SECONDS
        return self.readiness(with_receipts=self.dataset_write_receipts and self.auth_policy is not None)[1]

    def graph_health(self, graph, expected):
        name = None if graph == "DEFAULT" else graph
        context = {"check": "metadata", "scope": "single_graph", "graph": name}

        def unavailable(reason):
            return 503, {"status": "not_ready", **context, "reason": reason}

        # Share a single probe slot with ordinary readiness. No graph replay,
        # query worker, writer lock, or unbounded sequence of probes.
        if not self._readiness_lock.acquire(blocking=False):
            return unavailable("probe_busy")
        try:
            args = [self.binary, "dataset-health", self.snapshot, "--graph",
                    "DEFAULT" if name is None else "<" + name + ">"]
            if expected is not None:
                args.extend(("--expect-version", expected))
            try:
                probe = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                       timeout=READINESS_TIMEOUT_SECONDS)
                if expected is not None and probe.returncode == 4 and not probe.stdout.strip():
                    raise Problem(409, "stale_dataset", "dataset changed; refresh the graph health probe")
                if len(probe.stdout) > 8192:
                    return unavailable("probe_failed")
                result = json.loads(probe.stdout)
            except subprocess.TimeoutExpired:
                return unavailable("probe_timeout")
            except (OSError, ValueError):
                return unavailable("probe_failed")
            if not isinstance(result, dict) or any(k not in result or result[k] != v for k, v in context.items()):
                return unavailable("probe_failed")
            if probe.returncode == 1 and result == {"status": "not_ready", **context}:
                return unavailable("metadata_unavailable")
            version, count = result.get("version"), result.get("wal_segments")
            if (probe.returncode != 0 or result.get("status") != "ready"
                    or result.keys() != {"status", "check", "scope", "graph", "version", "wal_segments"}
                    or not isinstance(version, str) or not _VERSION.fullmatch(version)
                    or expected is not None and version != expected
                    or type(count) is not int or not 0 <= count < 2**64):
                return unavailable("probe_failed")
            return 200, {"status": "ready", **context, "version": version, "wal_segments": count}
        finally:
            self._readiness_lock.release()

    def admit_writer(self):
        if self._write_slots is None:
            return False
        if not self._write_slots.acquire(blocking=False):
            self.metrics.reject_connection()
            raise Problem(503, "busy", "write queue is full")
        return True

    def release_writer(self):
        self._write_slots.release()

    def execute(self, update, body, output, query_id=None, *, scoped=False, receipt_opcode=None):
        control = None
        if query_id is not None:
            if update or not QUERY_ID.fullmatch(query_id):
                raise Problem(400, "query_id", "expected a read query and a valid query identifier")
            control = CancellableRead()
            with self._query_lock:
                if query_id in self._queries:
                    raise Problem(409, "duplicate_query", "query identifier is already active")
                self._queries[query_id] = control
        try:
            pool = self._write_engine if update and self._write_engine is not None else self._engines
            queued_at = time.monotonic()
            if receipt_opcode is not None:
                return pool.submit(self._dispatch, update, body, output, control, scoped, queued_at, receipt_opcode).result()
            return pool.submit(self._dispatch, update, body, output, control, scoped, queued_at).result()
        finally:
            if control is not None:
                with self._query_lock:
                    del self._queries[query_id]
                    if control.cancelled:
                        raise Problem(409, "query_cancelled", "query was cancelled")

    def explore(self, command, args, started, query_id=None):
        return self._managed_read(command, args, started, query_id=query_id, report_backend=True)

    def graph_catalog(self, args, started, query_id=None):
        return self._managed_read("dataset-list", args, started, query_id=query_id)

    def export_named_graph(self, graph, started):
        # The caller supplies only the server-configured graph string, not
        # RDF syntax. Keep the regular read queue and a capped response.
        return self._managed_read("dataset-export",
                                  ["turtle", "--graph", graph, "--graph-memory-mib", str(self.memory_mib)],
                                  started)

    def read_graph_store(self, graph, started, version=None):
        selector = "DEFAULT" if graph is None else graph[1:-1]
        args = ["turtle", "--graph", selector, "--graph-memory-mib", str(self.memory_mib)]
        if version is not None:
            args.extend(("--expect-version", version))
        return bytes(self._managed_read("dataset-export", args, started, graph_store=True))

    def query_named_graph(self, graph, body, started):
        # Native admission accepts only ASK/SELECT over one physical Store.
        # The configured IRI is an argument, never included in the query.
        envelope = self._managed_read("dataset-bound-graph-query",
                                      [graph, "--graph-memory-mib", str(self.memory_mib),
                                       "--timeout-ms", str(self.timeout_ms)], started, body)
        media, newline, result = envelope.partition(b"\n")
        if (not newline or media not in (b"text/tab-separated-values", b"application/sparql-results+json")
                or len(result) > GRAPH_QUERY_MAX_RESULT_BYTES):
            raise Problem(503, "graph_unavailable", "configured graph query is unavailable")
        return media.decode("ascii"), result

    def submit_graph_append(self, graph, body, deadline):
        if deadline <= time.monotonic():
            raise Problem(504, "timeout", "graph append was not started")
        pool = self._write_engine if self._write_engine is not None else self._engines
        job = pool.submit(self._run_graph_append, graph, body, deadline)
        # Keep the admission slot through cleanup even if the response or
        # caller goes away first. A queued job rechecks its deadline before
        # launching native code; leave its slot reserved until then.
        job.add_done_callback(lambda _: self.admission.release())
        return job

    def submit_recorded_append(self, principal, graph, body, client_id, version, deadline):
        if deadline <= time.monotonic():
            raise Problem(504, "write_admission_timeout", "append did not start before its deadline",
                          write_outcome="not_committed")
        pool = self._write_engine if self._write_engine is not None else self._engines
        job = pool.submit(self._run_recorded_append, principal, graph, body, client_id, version, deadline)
        job.add_done_callback(lambda _: self.admission.release())
        return job

    @staticmethod
    def recorded_append_unknown(status=503):
        return Problem(status, "recorded_append_outcome_unknown",
                       "recorded append outcome unknown; retry only the original request",
                       write_outcome="unknown")

    def _run_recorded_append(self, principal, graph, body, client_id, version, deadline):
        if deadline <= time.monotonic():
            raise Problem(504, "write_admission_timeout", "append did not start before its deadline",
                          write_outcome="not_committed")
        try:
            return run_recorded_append(self.binary, self.snapshot, body, deadline,
                principal=principal, graph=graph, client_id=client_id, version=version,
                memory_mib=self.memory_mib, address_space_mib=self.dataset_recorded_append_address_space_mib,
                minimum_available_bytes=self.recorded_append_min_free_bytes)
        except RecordedAppendRefused as error:
            status, code, message = {
                "invalid_batch": (400, "invalid_ground_batch", "expected ground N-Triples without blank nodes"),
                "stale": (409, "stale_write_catalog", "fresh attempt refused at original catalog version"),
                "reserve": (507, "storage_reserve", "recorded append refused before application: storage reserve reached"),
                "probe": (503, "storage_probe_unavailable", "recorded append refused before application: capacity unavailable"),
                "conflict": (409, "write_request_conflict", "request ID already bound to another append"),
                "graph": (404, "graph_unavailable", "configured graph is unavailable"),
                "capacity": (507, "receipt_capacity", "recorded append receipt capacity reached"),
            }[error.reason]
            raise Problem(status, code, message, write_outcome="not_committed") from None
        except RecordedAppendDeadline:
            raise self.recorded_append_unknown(504) from None
        except (RecordedAppendUnknown, ValueError):
            raise self.recorded_append_unknown() from None

    @staticmethod
    def append_unknown():
        return Problem(503, "append_outcome_unknown", "graph append outcome could not be confirmed")

    def _run_graph_append(self, graph, body, deadline):
        def remaining():
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise TimeoutError
            return budget

        try:
            with tempfile.TemporaryFile() as source:
                source.write(body)
                source.seek(0)
                try:
                    remaining()
                except TimeoutError:
                    raise Problem(504, "timeout", "graph append was not started") from None
                # The configured graph is argv, never SPARQL text. Child
                # stderr could contain store paths and must not be logged.
                with selectors.DefaultSelector() as ready, subprocess.Popen(
                    [self.binary, "dataset-append-graph", self.snapshot, graph,
                     "--graph-memory-mib", str(self.memory_mib)],
                    stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
                ) as child:
                    try:
                        response = bytearray()
                        fd = child.stdout.fileno()
                        ready.register(fd, selectors.EVENT_READ)
                        while True:
                            if not ready.select(remaining()):
                                raise TimeoutError
                            chunk = os.read(fd, 32)
                            if not chunk:
                                break
                            response.extend(chunk)
                            if len(response) > 21:
                                raise self.append_unknown()
                        code = child.wait(timeout=remaining())
                        if code == 0 and re.fullmatch(rb"(?:0|[1-9][0-9]{0,19})\n", response):
                            return int(response)
                        # The native typed CLI reserves 2 exclusively for a
                        # rejected ground batch, before opening a transaction.
                        if code == 2 and not response:
                            raise Problem(400, "invalid_ground_batch", "expected ground N-Triples without blank nodes")
                        raise self.append_unknown()
                    finally:
                        if child.poll() is None:
                            child.kill()
        except (OSError, TimeoutError, subprocess.TimeoutExpired):
            raise self.append_unknown() from None

    def with_service_base(self, operation):
        if not self._service_base:
            return operation
        if len(self._service_base) + len(operation) > MAX_REQUEST_BYTES:
            raise Problem(413, "request_too_large", "request and service base exceed 1 MiB")
        # The request's own leading BASE, if any, follows this one and
        # retains precedence according to the parser's prologue rules.
        return self._service_base + operation

    def explain_query(self, body, started):
        return self._managed_read("dataset-explain", ["-", "--graph-memory-mib", "1"], started,
                                  self.with_service_base(body))

    def retrieve(self, body, started, query_id):
        args = evidence_args(body, self.evidence_indexes, self.evidence_filters)
        return self._managed_read("dataset-retrieve", args, started, query_id=query_id)

    def _managed_read(self, command, args, started, body=None, query_id=None, report_backend=False, *, graph_store=False):
        timeout = min(self.timeout_ms, RANK_MAX_TIMEOUT_MS) if command == "dataset-personalized-rank" else self.timeout_ms
        deadline = started + timeout / 1000
        control = None
        if query_id is not None:
            if not QUERY_ID.fullmatch(query_id):
                raise Problem(400, "query_id", "expected a valid query identifier")
            control = CancellableRead()
            with self._query_lock:
                if query_id in self._queries:
                    raise Problem(409, "duplicate_query", "query identifier is already active")
                self._queries[query_id] = control
        try:
            return self._engines.submit(self._run_managed_read, command, args, deadline,
                                        body, control, report_backend, graph_store).result()
        finally:
            if control is not None:
                with self._query_lock:
                    del self._queries[query_id]
                    if control.cancelled:
                        raise Problem(409, "query_cancelled", "query was cancelled")

    def _run_managed_read(self, command, args, deadline, body, control=None, report_backend=False, graph_store=False):
        personalized_rank = command == "dataset-personalized-rank"
        evidence = command == "dataset-retrieve"
        catalog = command == "dataset-list"
        checkpoint_plan = command == "dataset-checkpoint"
        validation = command == "dataset-validate"
        update_preview = command == "dataset-update" and "--dry-run" in args
        if command == "dataset-update" and not update_preview:
            raise Problem(500, "engine_error", "refusing a publishing update in the managed read path")
        verification = command == "dataset-verify"
        receipt_preflight = command == "dataset-write-receipt-preflight"
        receipt_segment_status = command == "dataset-write-receipt-segment-status"
        active_receipts = command == "dataset-write-receipt-list"
        graph_info = command == "dataset-info"
        subclass_membership = command in ("dataset-subclass-membership", "dataset-domain-range-membership", "dataset-subproperty-membership", "dataset-equivalent-class-membership")
        wal_inventory = catalog and "--with-wal-bytes" in args
        export = command == "dataset-export"
        bound_query = command == "dataset-bound-graph-query"
        operation = {"dataset-personalized-rank": "personalized rank",
                     "dataset-retrieve": "evidence retrieval", "dataset-explain": "query plan",
                     "dataset-list": "graph catalog", "dataset-export": "graph export",
                     "dataset-checkpoint": "checkpoint preview",
                     "dataset-validate": "SHACL validation",
                     "dataset-update": "update preview",
                     "dataset-verify": "dataset verification",
                     "dataset-write-receipt-preflight": "receipt preflight",
                     "dataset-write-receipt-segment-status": "receipt segment status",
                     "dataset-write-receipt-list": "active receipt listing",
                     "dataset-info": "graph info",
                     "dataset-subclass-membership": "subclass membership",
                     "dataset-domain-range-membership": "domain/range membership",
                     "dataset-subproperty-membership": "subproperty membership",
                     "dataset-equivalent-class-membership": "equivalent class membership",
                     "dataset-bound-graph-query": "graph query"}.get(command, "graph exploration")
        if wal_inventory:
            operation = "WAL inventory"
        maximum = (GRAPH_STORE_MAX_BYTES if graph_store else ACTIVE_RECEIPT_PAGE_MAX_BYTES if active_receipts else 8192 if verification or graph_info or receipt_preflight or receipt_segment_status else SHACL_REPORT_MAX_BYTES if validation else
                   GRAPH_QUERY_MAX_RESULT_BYTES + 64 if bound_query else GRAPH_EXPORT_MAX_BYTES if export
                   else EVIDENCE_MAX_RESULT_BYTES if evidence else RANK_MAX_RESULT_BYTES if personalized_rank else EXPLORATION_MAX_BYTES)

        def remaining():
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise subprocess.TimeoutExpired(command, self.timeout_ms / 1000)
            return budget

        try:
            remaining()
            if control is not None:
                control.start()
            if command == "dataset-shortest-path":
                if self.memory_explorer is None:
                    self.metrics.memory_decision("disabled")
                else:
                    try:
                        fast, result = self.memory_explorer.query(args, deadline, control)
                    except TimeoutError:
                        self.metrics.memory_decision("helper_timeout")
                        raise subprocess.TimeoutExpired(command, self.timeout_ms / 1000) from None
                    self.metrics.memory_decision(result)
                    if fast is not None:
                        return (fast, "memory") if report_backend else fast
            if personalized_rank:
                # Recalculate after queueing. The parent deadline still
                # kills/reaps a child blocked in native filesystem I/O.
                args = [*args, "--timeout-ms", str(max(1, int(remaining() * 1000)))]
            input_stream = tempfile.TemporaryFile() if body is not None else nullcontext(subprocess.DEVNULL)
            # A restricted read must not preserve or expose native diagnostics,
            # which may include graph identifiers or filesystem information.
            errors_out = (nullcontext(subprocess.DEVNULL) if (export and not graph_store) or bound_query
                          else tempfile.TemporaryFile())
            with input_stream as query, errors_out as errors:
                if body is not None:
                    query.write(body)
                    query.seek(0)
                with selectors.DefaultSelector() as selector, subprocess.Popen(
                    [self.binary, command, self.snapshot, *args],
                    stdin=query,
                    stdout=subprocess.PIPE, stderr=errors
                ) as child:
                    output = bytearray()
                    stream = child.stdout.fileno()
                    try:
                        if control is not None:
                            control.attach(child)
                        selector.register(stream, selectors.EVENT_READ)
                        while True:
                            if not selector.select(remaining()):
                                raise subprocess.TimeoutExpired(command, self.timeout_ms / 1000)
                            chunk = os.read(stream, 65536)
                            if not chunk:
                                break
                            if len(output) + len(chunk) > maximum:
                                if verification or graph_info or receipt_preflight or receipt_segment_status:
                                    raise Problem(413, "result_too_large", f"{operation} response exceeds 8 KiB")
                                size = 16 if graph_store else 8 if validation else 1
                                raise Problem(413, "result_too_large", f"{operation} result exceeds {size} MiB")
                            output.extend(chunk)
                        code = child.wait(timeout=remaining())
                        if update_preview and code == 3:
                            errors.seek(0)
                            rejection = errors.read(SHACL_REPORT_MAX_BYTES + 1)
                            if len(rejection) > SHACL_REPORT_MAX_BYTES:
                                raise Problem(413, "result_too_large", "staged validation result exceeds 8 MiB")
                            if output:
                                raise Problem(500, "engine_error", "invalid staged validation result")
                            return rejection, code
                        if update_preview and code == 0:
                            return output, code
                        if validation and code in (0, 3):
                            return output, code
                        if code == 0:
                            return (output, "disk") if report_backend else output
                        if graph_store:
                            if code == 4:
                                raise Problem(409, "stale_dataset", "dataset changed; refresh the graph catalog")
                            errors.seek(0)
                            error = errors.read(1024).strip()
                            if code == 1 and error.startswith(b"triplebit: unknown dataset graph: "):
                                raise Problem(404, "graph_not_found", "named graph does not exist")
                            if code == 1 and error.startswith(b"triplebit: ") and native_workspace_refusal(
                                    error.removeprefix(b"triplebit: ").decode("utf-8", "replace")):
                                raise Problem(422, "memory_budget", "operation exceeded its workspace")
                            raise Problem(500, "engine_error", "graph export failed")
                        if export:
                            raise Problem(503, "graph_unavailable", "configured graph export is unavailable")
                        if bound_query:
                            if code == 2:
                                raise Problem(400, "scoped_query", "expected ASK or SELECT without dataset clauses")
                            if code == 5:
                                raise Problem(413, "result_too_large", "graph query result exceeds 1 MiB")
                            if code == 6:
                                raise Problem(504, "timeout", "graph query exceeded its time budget")
                            raise Problem(503, "graph_unavailable", "configured graph query is unavailable")
                        if code == 4 and evidence:
                            raise Problem(409, "stale_evidence", "evidence indexes do not match the committed dataset")
                        if code == 4 and catalog:
                            raise Problem(409, "stale_dataset", "dataset changed; restart graph listing")
                        if code == 4 and checkpoint_plan:
                            raise Problem(409, "stale_dataset", "dataset changed; refresh the checkpoint preview")
                        if code == 4 and update_preview:
                            raise Problem(409, "stale_dataset", "dataset changed; refresh the preview version")
                        if code == 4 and validation:
                            raise Problem(409, "stale_dataset", "dataset changed; refresh SHACL validation")
                        if code == 4 and verification:
                            raise Problem(409, "stale_dataset", "dataset changed; select the current verification version")
                        if code == 4 and receipt_preflight:
                            raise Problem(409, "stale_dataset", "dataset changed; select the current receipt preflight version")
                        if code == 4 and receipt_segment_status:
                            raise Problem(409, "stale_dataset", "dataset changed; select the current receipt segment status version")
                        if code == 4 and active_receipts:
                            raise Problem(409, "stale_dataset", "dataset changed; restart active receipt listing")
                        if code == 4 and graph_info:
                            raise Problem(409, "stale_dataset", "dataset changed; select the current graph info version")
                        if code == 4 and body is None:
                            raise Problem(409, "stale_dataset", "dataset changed; restart exploration")
                        errors.seek(0)
                        error = errors.read(1024).strip()
                        if verification:
                            if code == 1 and error == b"triplebit: unknown scoped graph":
                                raise Problem(404, "graph_not_found", "named graph does not exist")
                            if code == 1 and error == b"triplebit: dataset verification timed out":
                                raise Problem(504, "timeout", "dataset verification exceeded its time budget")
                            if code == 1 and error in (
                                    b"triplebit: dataset verification allocation failed under address-space limit",
                                    b"triplebit: verification address-space limit is below current process mappings"):
                                raise Problem(422, "memory_budget", "dataset verification exceeded its process memory boundary")
                            raise Problem(500, "verification_failed", "dataset verification did not complete")
                        if receipt_preflight:
                            if code == 1 and error == b"triplebit: receipt preflight timed out":
                                raise Problem(504, "timeout", "receipt preflight exceeded its time budget")
                            if code == 1 and error in (
                                    b"triplebit: receipt preflight allocation failed under address-space limit",
                                    b"triplebit: verification address-space limit is below current process mappings"):
                                raise Problem(422, "memory_budget", "receipt preflight exceeded its process memory boundary")
                            raise Problem(500, "verification_failed", "receipt preflight did not complete")
                        if receipt_segment_status:
                            if code == 1 and error == b"triplebit: receipt segment status timed out":
                                raise Problem(504, "timeout", "receipt segment status exceeded its time budget")
                            if code == 1 and error in (
                                    b"triplebit: receipt segment status allocation failed under address-space limit",
                                    b"triplebit: verification address-space limit is below current process mappings"):
                                raise Problem(422, "memory_budget", "receipt segment status exceeded its process memory boundary")
                            raise Problem(500, "verification_failed", "receipt segment status did not complete")
                        if code == 1 and subclass_membership:
                            if error == b"triplebit: both selected graphs must be registered":
                                raise Problem(404,"graph_not_found","both selected graphs must exist")
                            if error in (b"triplebit: subclass schema contains a non-IRI edge",
                                         b"triplebit: domain/range/subclass schema contains a non-IRI edge",
                                         b"triplebit: domain/range/subclass/subproperty schema contains a non-IRI edge",
                                         b"triplebit: equivalent-class/subclass schema contains a non-IRI edge"):
                                raise Problem(400,"invalid_subclass_schema","selected type schema contains a non-IRI edge")
                            if error == b"triplebit: subclass membership timed out":
                                raise Problem(504,"timeout","subclass membership exceeded its time budget")
                            if error in (b"triplebit: subclass membership exceeds 10000 pairs",
                                         b"triplebit: subclass membership exceeds 1 MiB output"):
                                raise Problem(413,"result_too_large","subclass membership exceeded its result budget")
                        if personalized_rank and code == 1 and error == b"triplebit: personalized rank timed out":
                            raise Problem(504, "timeout", "personalized rank exceeded its time budget")
                        if code == 1 and active_receipts and error == b"triplebit: active receipt listing timed out":
                            raise Problem(504, "timeout", "active receipt listing exceeded its time budget")
                        if code == 1 and graph_info and error == b"triplebit: dataset info timed out":
                            raise Problem(504, "timeout", "graph info exceeded its time budget")
                        if code == 1 and update_preview:
                            if error == b"triplebit: SHACL data or shapes graph does not exist":
                                raise Problem(404, "graph_not_found", "SHACL data or shapes graph does not exist")
                            if error in (b"triplebit: dataset update preview allocation failed under address-space limit",
                                         b"triplebit: verification address-space limit is below current process mappings"):
                                raise Problem(422, "memory_budget", "update preview exceeded its process memory boundary")
                            if error.startswith(b"triplebit: unsupported or invalid SHACL shapes: ") or error == b"triplebit: cannot change the shapes graph in a validated transaction":
                                raise Problem(400, "invalid_shacl", "unsupported, invalid or modified shapes graph")
                            if error.startswith(b"triplebit: SHACL ") and b"exceed" in error and b"supported" in error:
                                raise Problem(422, "validation_budget", "SHACL validation exceeded its supported budget")
                            if error.startswith((b"triplebit: unmapped LOAD source:", b"triplebit: line ")):
                                raise Problem(400, "invalid_sparql", "invalid or unsupported update preview request")
                            raise Problem(500, "engine_error", "update preview did not complete")
                        if code == 1 and validation:
                            if error == b"triplebit: SHACL data or shapes graph does not exist":
                                raise Problem(404, "graph_not_found", "SHACL data or shapes graph does not exist")
                            if error == b"triplebit: SHACL validation timed out":
                                raise Problem(504, "timeout", "SHACL validation exceeded its time budget")
                            if error.startswith(b"triplebit: unsupported or invalid SHACL shapes: "):
                                raise Problem(400, "invalid_shacl", "unsupported or invalid SHACL shapes")
                            if error.startswith(b"triplebit: SHACL ") and b"exceed" in error and b"supported" in error:
                                raise Problem(422, "validation_budget", "SHACL validation exceeded its supported budget")
                        if code == 1 and evidence and error in (
                            b"triplebit: query vector dimension differs from index",
                            b"triplebit: candidate budget is smaller than requested hits",
                            b"triplebit: cosine search requires a nonzero vector",
                            b"triplebit: vector component must be a finite float",
                        ):
                            raise Problem(400, "evidence_request", "vector or candidate budget does not match the index")
                        if (code == 1 and body is None and
                                (error in (b"triplebit: unknown neighbor graph", b"triplebit: unknown scoped graph")
                                 or checkpoint_plan and error == b"triplebit: unknown scoped checkpoint graph")):
                            raise Problem(404, "graph_not_found", "named graph does not exist")
                        if code == 1 and error.startswith(b"triplebit: ") and native_workspace_refusal(
                                error.removeprefix(b"triplebit: ").decode("utf-8", "replace")):
                            raise Problem(422, "memory_budget", "operation exceeded its workspace")
                        if code == 1 and body is not None and error.startswith(b"triplebit: line "):
                            raise engine_problem(error.removeprefix(b"triplebit: ").decode("utf-8", "replace"))
                        raise Problem(500, "engine_error", f"{operation} failed")
                    finally:
                        if child.poll() is None:
                            child.kill()
                        if control is not None:
                            child.wait()
                            control.detach()
        except subprocess.TimeoutExpired:
            raise Problem(504, "timeout", f"{operation} exceeded its time budget") from None
        except OSError:
            raise Problem(500, "engine_error", f"could not run {operation}") from None

    def cancel(self, query_id):
        with self._query_lock:
            control = self._queries.get(query_id)
            if control is None:
                raise Problem(404, "unknown_query", "query identifier is not active")
            control.cancel()

    def list_queries(self):
        with self._query_lock:
            now = time.monotonic()
            queries = []
            for query_id, control in sorted(self._queries.items()):
                state, elapsed_ms = control.snapshot(now)
                queries.append({"id": query_id, "state": state, "elapsed_ms": elapsed_ms})
            return queries

    def _dispatch(self, update, body, output, control, scoped, queued_at, receipt_opcode=None):
        if self.fixed_catalog_version is not None:
            if update:
                raise Problem(403, "read_only", "fixed catalog service is read only")
            if scoped:
                raise Problem(400, "unsupported_dataset", "fixed catalog does not accept protocol dataset selectors")
        if update:
            with self._writers:
                return self._execute_measured(True, body, output, None, scoped, queued_at, receipt_opcode)
        if control is not None:
            control.start()
        return self._execute_measured(False, body, output, control, scoped, queued_at, receipt_opcode)

    def _execute_measured(self, update, body, output, control, scoped, queued_at, receipt_opcode=None):
        observation = self.metrics.protocol_worker_start()
        try:
            if receipt_opcode:
                return self._execute(update, body, output, control, receipt_opcode=receipt_opcode)
            if scoped:
                return self._execute(update, body, output, control, scoped=True)
            return self._execute(update, body, output, control)
        finally:
            self.metrics.protocol_worker_stats(update, queued_at, observation)

    def _protocol_worker_args(self):
        args = [self.binary, "dataset-protocol-worker" if self.dataset else "protocol-worker",
                str(self.snapshot)]
        if self.dataset_bounded_data_writes:
            args.append("--bounded-data-writes")
        if self.dataset_coordinate_writes:
            args.append("--coordinate-writes")
        if self.dataset_write_receipts:
            args.append("--write-receipts")
        if self.recorded_min_free_bytes is not None:
            args.extend(("--recorded-min-free-bytes", str(self.recorded_min_free_bytes)))
        if self.fixed_catalog_version is not None:
            args.extend(("--expect-version", self.fixed_catalog_version))
        if self.dataset_scope_default_reads:
            args.append("--scope-default-reads")
        if self.dataset_reuse_default_reads:
            args.append("--reuse-default-reads")
        if self.dataset_scope_named_reads:
            args.append("--scope-named-reads")
        if self.dataset_reuse_named_reads:
            args.append("--reuse-named-reads")
        args.extend(("--memory-mib", str(self.memory_mib), "--timeout-ms", str(self.timeout_ms)))
        if self.dataset_disk_reads:
            args.extend(("--graph-memory-mib", str(self.memory_mib)))
        return args

    def _execute_recorded_once(self, body, output, receipt_opcode):
        # The writer owns a dedicated child, not a pooled pipe. Never make
        # the result visible before the process is reaped, even on timeout.
        deadline = time.monotonic() + self.recorded_write_execution_timeout_ms / 1000
        try:
            frame = receipt_opcode + b" " + str(len(body)).encode() + b"\n" + body
            reply = run_recorded_worker(self._protocol_worker_args(), frame, deadline)
            return self._read_worker_response(BytesIO(reply), True, output, receipt_opcode, strict=True)
        except RecordedWorkerDeadline:
            raise Problem(504, "recorded_write_execution_timeout",
                          "recorded write deadline elapsed; inspect receipt and use the identical request",
                          write_outcome="unknown") from None
        except (RecordedWorkerUnknown, OSError, ValueError, EOFError):
            raise Problem(503, "recorded_write_outcome_unknown",
                          "recorded write outcome unknown; inspect receipt and use the identical request",
                          write_outcome="unknown") from None

    def _execute(self, update, body, output, control, *, scoped=False, receipt_opcode=None):
        if receipt_opcode in (b"R", b"T") and self.recorded_write_execution_timeout_ms is not None:
            return self._execute_recorded_once(body, output, receipt_opcode)
        # Each HTTP pool thread owns its pipe exclusively for the life of a request.
        owner = get_ident()
        with self._child_lock:
            child = self._children.get(owner)
            if child is None or child.poll() is not None:
                if child is not None:
                    self._close_child(child)
                args = self._protocol_worker_args()
                child = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                self._children[owner] = child
        if control is not None:
            control.attach(child)
        try:
            opcode = receipt_opcode or ((b"W" if scoped else b"U") if update else (b"D" if scoped else b"Q"))
            child.stdin.write(opcode + b" " + str(len(body)).encode() + b"\n")
            child.stdin.write(body)
            child.stdin.flush()
            return self._read_worker_response(child.stdout, update, output, receipt_opcode)
        except (OSError, ValueError, EOFError) as exc:
            with self._child_lock:
                del self._children[owner]
            self._close_child(child, terminate=True)
            raise Problem(500, "engine_error", "engine connection lost; check any update before retrying") from exc
        finally:
            if control is not None:
                control.detach()

    def _read_worker_response(self, stream, update, output, receipt_opcode, *, strict=False):
        header = stream.readline(192)
        if header in (b"ERR STORAGE_RESERVE 0\n", b"ERR STORAGE_PROBE_UNAVAILABLE 0\n"):
            if strict and stream.read(1):
                raise ValueError("trailing engine frame")
            # Only a native, pre-application recorded-write refusal
            # proves this attempt did not commit. Unexpected frames
            # are a protocol failure, never a safe retry.
            if not update or receipt_opcode not in (b"R", b"T") or self.recorded_min_free_bytes is None:
                raise ValueError("unexpected engine reserve response")
            if header == b"ERR STORAGE_RESERVE 0\n":
                self.metrics.recorded_storage_refusal("reserve")
                raise Problem(507, "storage_reserve", "recorded write refused before application: storage reserve reached",
                              write_outcome="not_committed")
            self.metrics.recorded_storage_refusal("probe_unavailable")
            raise Problem(503, "storage_probe_unavailable", "recorded write refused before application: capacity unavailable",
                          write_outcome="not_committed")
        if header == b"ERR STORAGE_FULL 0\n":
            if strict and stream.read(1):
                raise ValueError("trailing engine frame")
            # The worker reports ENOSPC by its native error code, not a
            # localized exception message. The error may occur around
            # publication; never promise that a write did not commit.
            raise Problem(507, "storage_full", "database storage capacity exhausted; free space and check the write result",
                          write_outcome="unknown" if update else None)
        error = re.fullmatch(rb"ERR ([0-9]{1,4})\n", header)
        if error:
            length = int(error[1])
            detail = stream.read(length)
            if len(detail) != length or strict and stream.read(1):
                raise EOFError
            raise engine_problem(detail.decode("utf-8", "replace"), managed_update=self.dataset and update)
        reply = re.fullmatch(rb"OK ([a-z+/.-]+) (\d+) (\d+) (\d+) (\d+)\n", header)
        if not reply or int(reply[5]) > 16 * 1024 * 1024:
            raise ValueError("invalid engine frame")
        media = reply[1].decode("ascii")
        if (media == "-") != update:
            raise ValueError("unexpected engine response")
        remaining = int(reply[5])
        if strict and (remaining or stream.read(1)):
            raise ValueError("unexpected recorded engine body")
        while remaining:
            chunk = stream.read(min(65536, remaining))
            if not chunk:
                raise EOFError
            output.write(chunk)
            remaining -= len(chunk)
        self.metrics.query_stats(int(reply[2]), int(reply[3]), int(reply[4]))
        return None if update else media

    @staticmethod
    def _close_child(child, terminate=False):
        if terminate and child.poll() is None:
            child.kill()
        try:
            child.stdin.close()
        except BrokenPipeError:
            pass
        child.stdout.close()
        child.wait()


def validate_default_read_scope(enabled, *, dataset, disk, auth_policy):
    if enabled and (not dataset or not disk or (auth_policy is not None and auth_policy.graph_scoped)):
        raise ValueError("default graph read scoping requires managed disk reads without graph-scoped credentials")


def validate_named_read_scope(enabled, *, dataset, disk, auth_policy):
    if enabled and (not dataset or not disk or (auth_policy is not None and auth_policy.graph_scoped)):
        raise ValueError("named graph read scoping requires managed disk reads without graph-scoped credentials")


def validate_fixed_catalog_mode(version, *, dataset, disk, updates, other_features, graph_scoped):
    if version is None:
        return
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", version):
        raise ValueError("invalid fixed catalog version")
    if not dataset or not disk or updates or other_features or graph_scoped:
        raise ValueError("fixed catalog requires read-only managed disk queries without other data modes")


def check_graph_scoped_profile(policy, *, dataset, updates, other_features, bounded_data_writes=False):
    if policy is None or not policy.graph_scoped:
        return
    if policy.graph_append_only:
        if not dataset or not updates or other_features or bounded_data_writes:
            raise ValueError("graph append credentials require a writable managed dataset without other API features")
    elif not dataset or updates or other_features:
        raise ValueError("graph-scoped credentials require a read-only managed dataset without other API features")


class HeaderDeadlineReader(RawIOBase):
    """Non-owning raw socket reader with one absolute header budget.

    BufferedReader retains any body bytes read with the final header chunk.
    No extra thread or timer is created per connection. Once parsing is done
    the normal idle timeout and per-body deadlines take over.
    """

    def __init__(self, connection, timeout_ms, metrics):
        super().__init__()
        self.connection = connection
        self.deadline = time.monotonic() + timeout_ms / 1000
        self.metrics = metrics
        self.expired = False

    def readable(self):
        return True

    def _expire(self):
        if not self.expired:
            self.expired = True
            self.metrics.header_timeout()

    def readinto(self, buffer):
        if self.deadline is None:
            return self.connection.recv_into(buffer)
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            self._expire()
            raise TimeoutError("request header deadline exceeded")
        idle = self.connection.gettimeout()
        deadline_is_limit = idle is None or remaining <= idle
        self.connection.settimeout(remaining if deadline_is_limit else idle)
        try:
            return self.connection.recv_into(buffer)
        except TimeoutError:
            if deadline_is_limit or time.monotonic() >= self.deadline:
                self._expire()
            raise
        finally:
            self.connection.settimeout(idle)

    def complete_header(self):
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self._expire()
        self.deadline = None
        return not self.expired


class Handler(BaseHTTPRequestHandler):
    server_version = f"TripleBit/{__version__}"

    def setup(self):
        super().setup()
        # The base handler has not read from its makefile yet; replace it
        # without closing the server-owned connection.
        self.rfile.close()
        self.header_reader = HeaderDeadlineReader(self.connection, self.server.request_header_timeout_ms,
                                                   self.server.metrics)
        self.rfile = BufferedReader(self.header_reader)

    def parse_request(self):
        self.export_graph_iri = self.query_graph_iri = self.append_graph_iri = None
        parsed = super().parse_request()
        if not self.header_reader.complete_header():
            self.close_connection = True
            return False
        if not parsed:
            return False
        stage_path = self.path.partition("?")[0]
        stage_route = stage_path == staged_transactions.ROUTE or stage_path.startswith(staged_transactions.ROUTE + "/")
        if not stage_route and (self.headers.get_all(staged_transactions.TOKEN_HEADER)
                                or self.headers.get_all(staged_transactions.SEQUENCE_HEADER)):
            # A misdirected staged operation must never become a direct
            # SPARQL mutation just because those headers would be ignored.
            self.close_connection = True
            self.problem(Problem(400, "transaction_parameters", "transaction headers require a transaction route"),
                         no_store=True)
            return False
        if stage_route:
            if self.command not in ("GET", "POST", "DELETE"):
                self.close_connection = True
                self.problem(Problem(404, "not_found", "unknown endpoint"), no_store=True)
                return False
        if self.path.partition("?")[0] == bulk_export.ROUTE and self.command != "POST":
            self.close_connection = True
            self.problem(Problem(404, "not_found", "unknown endpoint"), no_store=True)
            return False
        if self.path.partition("?")[0] in (RANK_ROUTE, WRITE_RECEIPT_USAGE_ROUTE, ACTIVE_RECEIPT_ROUTE, RECEIPT_SEGMENT_STATUS_ROUTE) and self.command != "GET":
            self.close_connection = True
            self.problem(Problem(404, "not_found", "unknown endpoint"), no_store=True)
            return False
        recorded_append_enabled = self.server.dataset_recorded_append_address_space_mib is not None
        write_paths = ("/v1/sparql", FENCED_WRITE_ROUTE, GUARDED_WRITE_ROUTE)
        if recorded_append_enabled:
            write_paths += (RECORDED_APPEND_ROUTE,)
        if self.headers.get_all(WRITE_REQUEST_HEADER) and (
                self.command != "POST" or self.path.partition("?")[0] not in write_paths):
            self.close_connection = True
            self.problem(Problem(400, "write_request_id", "write ID requires a direct SPARQL update"), no_store=True)
            return False
        policy = self.server.auth_policy
        if policy is None:
            return self.fixed_query_route()
        self.role = self.principal_id = None
        try:
            self.check_origin()
            # The bare liveness response contains no graph or operational data.
            if self.command == "GET" and self.path == "/v1/live":
                return True
            credential = policy.authenticate(self.headers.get_all("Authorization") or [])
            if credential is None:
                raise Problem(401, "unauthenticated", "a valid API credential is required")
            self.role, self.principal_id = credential.role, credential.principal_id
            if self.role == "receipt_monitor":
                if self.command != "GET" or not self.exact_receipt_usage_request():
                    self.audit_authorization("receipt_usage", "deny", "receipt_scope_required")
                    raise Problem(403, "forbidden", "credential permits only write receipt capacity")
                if not self.server.dataset_write_receipts:
                    self.audit_authorization("receipt_usage", "deny", "route_disabled")
                    raise Problem(404, "not_found", "unknown endpoint")
                self.audit_authorization("receipt_usage", "allow", "authorized")
                return True
            if policy.graph_scoped:
                # The literal target excludes all selectors and normalized
                # aliases. None of these profiles reaches generic dispatch.
                if policy.graph_export_only:
                    route, method, action, operation = GRAPH_EXPORT_ROUTE, "GET", "read", "export"
                elif policy.graph_append_only:
                    route = RECORDED_APPEND_ROUTE if recorded_append_enabled else GRAPH_APPEND_ROUTE
                    method, action, operation = "POST", "write", "append"
                else:
                    route, method, action, operation = GRAPH_QUERY_ROUTE, "POST", "read", "query"
                lengths = self.headers.get_all("Content-Length") or []
                body_shape = lengths in ([], ["0"]) if policy.graph_export_only else len(lengths) == 1
                if (self.command != method or self.path != route or self.requestline.split()[1] != route
                        or not body_shape or self.headers.get_all("Transfer-Encoding")
                        or (policy.graph_append_only and self.headers.get_all("Expect"))
                        or self.role != action or not valid_export_graph_iri(credential.graph_iri)):
                    self.audit_authorization(action, "deny", "graph_scope_required")
                    raise Problem(403, "forbidden", f"credential permits only the configured graph {operation}")
                self.audit_authorization(action, "allow", "authorized")
                if policy.graph_export_only:
                    self.export_graph_iri = credential.graph_iri
                elif policy.graph_append_only:
                    self.append_graph_iri = credential.graph_iri
                else:
                    self.query_graph_iri = credential.graph_iri
                return True
            try:
                path = urlsplit(self.path).path
            except ValueError:
                raise Problem(400, "request_target", "invalid request target") from None
            if path == bulk_export.ROUTE:
                if (self.server.bulk_export_limit is None or self.command != "POST"
                        or self.path.partition("?")[0] != bulk_export.ROUTE
                        or self.requestline.split()[1] != self.path):
                    self.audit_authorization("authenticate", "deny", "route_disabled")
                    raise Problem(404, "not_found", "unknown endpoint")
                if self.role not in ("read", "operator"):
                    self.audit_authorization("read", "deny", "bulk_export_read_required")
                    raise Problem(403, "forbidden", "a broad read or operator credential is required")
                self.audit_authorization("read", "allow", "authorized")
                return True
            if path == RANK_ROUTE:
                if (not self.server.dataset_personalized_rank or self.server.fixed_catalog_version is not None
                        or self.command != "GET" or self.path.partition("?")[0] != RANK_ROUTE
                        or self.requestline.split()[1] != self.path):
                    self.audit_authorization("authenticate", "deny", "route_disabled")
                    raise Problem(404, "not_found", "unknown endpoint")
                if self.role not in ("read", "operator"):
                    self.audit_authorization("read", "deny", "rank_read_required")
                    raise Problem(403, "forbidden", "a broad read or operator credential is required")
                self.audit_authorization("read", "allow", "authorized")
                return True
            # No browser token handling in this API-only profile.
            if path in WORKBENCH_ROUTES:
                self.audit_authorization("authenticate", "deny", "route_disabled")
                raise Problem(404, "not_found", "unknown endpoint")
            if (path in ("/v1/ready", "/v1/metrics", "/v1/queries", CHECKPOINT_PLAN_ROUTE, WAL_INVENTORY_ROUTE, GRAPH_HEALTH_ROUTE, GRAPH_INFO_ROUTE, SUBCLASS_MEMBERSHIP_ROUTE, DOMAIN_RANGE_MEMBERSHIP_ROUTE, SUBPROPERTY_MEMBERSHIP_ROUTE, EQUIVALENT_CLASS_MEMBERSHIP_ROUTE, SHACL_VALIDATE_ROUTE, UPDATE_PREVIEW_ROUTE, VERIFY_ROUTE, RECEIPT_PREFLIGHT_ROUTE, ACTIVE_RECEIPT_ROUTE, RECEIPT_SEGMENT_STATUS_ROUTE)
                    or path.startswith("/v1/queries/")):
                if self.role != "operator":
                    self.audit_authorization("operator", "deny", "operator_required")
                    raise Problem(403, "forbidden", "an operator credential is required")
                self.audit_authorization("operator", "allow", "authorized")
            elif (self.command == "GET"
                  and (path in ("/v1/sparql", GRAPH_CATALOG_ROUTE) or self.graph_store_path(path) or path in EXPLORATION_ROUTES)
                  or self.command == "HEAD" and self.graph_store_path(path)
                  or self.command == "POST" and path in ("/v1/explain", "/v1/retrieve")):
                self.audit_authorization("read", "allow", "authorized")
            # Mutations and SPARQL POSTs record their decision only once
            # their specific operation has been classified.
            return self.fixed_query_route()
        except Problem as err:
            denial = {"host": "invalid_host", "origin": "invalid_origin", "unauthenticated": "unauthenticated"}
            if err.code in denial:
                try:
                    self.audit_authorization("authenticate", "deny", denial[err.code])
                except Problem as audit_error:
                    err = audit_error
            self.close_connection = True
            self.server.metrics.record(0, err.status)
            self.problem(err, no_store=(self.role == "receipt_monitor" or self.path.partition("?")[0] == WRITE_RECEIPT_USAGE_ROUTE
                                        or self.path.startswith(WRITE_RECEIPT_ROUTE)
                                        or self.path.partition("?")[0] in (bulk_export.ROUTE, RANK_ROUTE, GUARDED_WRITE_ROUTE, RECORDED_APPEND_ROUTE, WAL_INVENTORY_ROUTE, GRAPH_HEALTH_ROUTE, GRAPH_INFO_ROUTE, SUBCLASS_MEMBERSHIP_ROUTE, DOMAIN_RANGE_MEMBERSHIP_ROUTE, SUBPROPERTY_MEMBERSHIP_ROUTE, EQUIVALENT_CLASS_MEMBERSHIP_ROUTE, SHACL_VALIDATE_ROUTE, UPDATE_PREVIEW_ROUTE, VERIFY_ROUTE, RECEIPT_PREFLIGHT_ROUTE, ACTIVE_RECEIPT_ROUTE, RECEIPT_SEGMENT_STATUS_ROUTE)))
            return False

    def fixed_query_route(self):
        if self.server.fixed_catalog_version is None:
            return True
        # Do not expose a data route that bypasses the pinned native worker.
        if ((self.command in ("GET", "POST") and self.path.partition("?")[0] == "/v1/sparql")
                or (self.command == "GET" and self.path == "/v1/live")
                or (self.server.fixed_catalog_readiness and self.command == "GET" and self.path == "/v1/ready")):
            return True
        self.close_connection = True
        self.problem(Problem(404, "not_found", "unknown endpoint"), no_store=True)
        return False

    def audit_authorization(self, action, decision, reason):
        sink = self.server.auth_audit
        if sink is None:
            return
        try:
            sink.record(action, self.role, decision, reason, principal_id=self.principal_id)
        except AuditUnavailable:
            raise Problem(503, "audit_unavailable", "authorization audit is unavailable") from None

    def require_write(self):
        if not self.server.updates:
            self.audit_authorization("write", "deny", "read_only")
            raise Problem(403, "read_only", "updates are disabled")
        if self.server.auth_policy is not None and self.role != "write":
            self.audit_authorization("write", "deny", "write_required")
            raise Problem(403, "forbidden", "a write credential is required")
        self.audit_authorization("write", "allow", "authorized")

    def log_request(self, code="-", size="-"):
        if self.server.auth_policy is not None:
            # Do not leak SPARQL/identifiers in URLs or untrusted request lines.
            self.log_message("API request status=%s bytes=%s", code, size)
        else:
            super().log_request(code, size)

    def log_error(self, format, *args):
        if self.server.auth_policy is not None:
            self.log_message("API request failed")
        else:
            super().log_error(format, *args)

    def reply(self, status, media, length, *, no_store=False, retry_after=None, workbench=False, backend=None,
              graph_version=None, graph_location=None, bulk_sha256=None):
        self.send_response(status)
        # This handler serves one request per connection. Tell pooled HTTP/1.1
        # clients not to reuse the socket while the HTTP/1.0 handler closes it.
        self.send_header("Connection", "close")
        self.send_header("X-TripleBit-API-Version", "1")
        if media:
            self.send_header("Content-Type", media)
        if no_store or self.server.auth_policy is not None or self.server.fixed_catalog_version is not None:
            self.send_header("Cache-Control", "no-store")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="TripleBit"')
        if retry_after is not None:
            self.send_header("Retry-After", str(retry_after))
        if backend is not None:
            self.send_header("X-TripleBit-Exploration-Backend", backend)
        if graph_version is not None:
            self.send_header(GRAPH_STORE_RESPONSE_VERSION, graph_version)
        if graph_location is not None:
            self.send_header("Location", graph_location)
        if bulk_sha256 is not None:
            self.send_header(bulk_export.DIGEST_HEADER, bulk_sha256)
        if workbench:
            self.send_header("Content-Security-Policy", WORKBENCH_CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
        if status != 204:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def problem(self, err, *, no_store=False):
        problem = {"code": err.code, "message": str(err)}
        if err.write_outcome is not None:
            problem["write_outcome"] = err.write_outcome
        data = json.dumps(problem).encode()
        self.reply(err.status, "application/json", len(data), no_store=no_store,
                   retry_after=1 if err.code == "busy" else None)
        if self.command != "HEAD":
            self.wfile.write(data)

    def check_origin(self):
        hosts = self.headers.get_all("Host") or []
        if hosts not in ([f"localhost:{self.server.server_port}"], [f"127.0.0.1:{self.server.server_port}"]):
            raise Problem(403, "host", "use the local service address")
        origins = self.headers.get_all("Origin") or []
        if origins not in ([], [self.server.scheme + "://" + hosts[0]]):
            raise Problem(403, "origin", "cross-origin requests are disabled")

    def graph_store_path(self, path):
        return path == "/v1/data" or (self.server.dataset_direct_graph_store
                                     and path.startswith(DIRECT_GRAPH_PREFIX))

    def graph_target(self):
        # Graph selection must be lossless before decoding the URI. Raw
        # fragments are never HTTP request-target components, and the
        # request line has been decoded as ISO-8859-1 by the HTTP handler.
        # An unescaped UTF-8 byte sequence must not select a mojibake IRI.
        raw_target = self.requestline.split()[1]
        if ("#" in raw_target or not raw_target.isascii()
                or any(ord(c) <= 32 or ord(c) == 127 for c in raw_target)):
            raise Problem(400, "graph_target", "expected an encoded graph request target")
        try:
            parsed = urlsplit(self.path)
        except ValueError:
            raise Problem(400, "graph_target", "invalid graph request target") from None
        if not self.graph_store_path(parsed.path) or not self.server.dataset:
            raise Problem(404, "not_found", "unknown endpoint")
        if parsed.path.startswith(DIRECT_GRAPH_PREFIX):
            # One exact, canonical, origin-form request URL identifies one
            # graph; never decode aliases or derive authority from Host.
            if self.path != parsed.path or self.requestline.split()[1] != parsed.path or not valid_direct_path(parsed.path):
                raise Problem(400, "graph_target", "expected a canonical direct graph path")
            authority = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get_all("Host") != [authority]:
                raise Problem(403, "host", "use the numeric loopback graph address")
            return f"<http://{authority}{parsed.path}>"

        if parsed.query == "default":
            return None
        try:
            if _BAD_PERCENT.search(parsed.query):
                raise ValueError
            parameters = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True,
                                   errors="strict", max_num_fields=1)
        except ValueError:
            raise Problem(400, "graph_target", "expected exactly one default or graph parameter") from None
        if len(parameters) != 1 or parameters[0][0] != "graph" or not parameters[0][1]:
            raise Problem(400, "graph_target", "expected exactly one default or graph parameter")
        iri = parameters[0][1]
        # Only the URL parameter is decoded. Percent escapes in the IRI
        # itself remain literal, including a valid encoded percent sign.
        try:
            if _BAD_PERCENT.search(iri) or not urlsplit(iri).scheme or any(
                character.isspace() or ord(character) < 32 or ord(character) == 127
                or character in _IRI_FORBIDDEN for character in iri
            ):
                raise ValueError
        except ValueError:
            raise Problem(400, "graph_iri", "graph name must be an absolute IRI") from None
        return "<" + iri + ">"

    def read_body(self, limit=MAX_REQUEST_BYTES, deadline=None, *, operation="request body"):
        if self.headers.get_all("Transfer-Encoding") or len(self.headers.get_all("Content-Length") or []) != 1:
            raise Problem(411, "length_required", "a single Content-Length is required")
        value = self.headers["Content-Length"]
        if not re.fullmatch(r"[0-9]{1,10}", value) or int(value) > limit:
            message = ("request exceeds 1 MiB" if limit == MAX_REQUEST_BYTES
                       else f"{operation} exceeds {limit // 1024} KiB")
            raise Problem(413, "request_too_large", message)
        length = int(value)
        # An idle socket timeout alone is reset by every successful read:
        # a dripping client could hold both request and write admission forever.
        if deadline is None:
            deadline = time.monotonic() + self.server.timeout_ms / 1000
        previous = self.connection.gettimeout()
        body = bytearray()
        try:
            while len(body) < length:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                self.connection.settimeout(min(remaining, previous) if previous is not None else remaining)
                chunk = self.rfile.read1(min(65536, length - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
            if time.monotonic() >= deadline:
                raise TimeoutError
        except TimeoutError:
            self.close_connection = True
            raise Problem(504, "timeout", f"{operation} exceeded its time budget") from None
        finally:
            self.connection.settimeout(previous)
        if len(body) != length:
            raise Problem(400, "truncated", "incomplete request")
        return bytes(body)

    def engine(self, update, body):
        with tempfile.TemporaryFile() as output:
            media = self.server.execute(update, body, output)
            output.seek(0)
            return media, output.read()

    def graph_mutation(self, graph, mode, update, *, create_only=False):
        if graph is None or create_only:
            # Default graph is permanent; server-assigned names are created
            # strictly. Neither needs the explicit named-graph status frame.
            self.engine(True, update)
            return 201 if create_only else 204
        name = graph.encode("utf-8")
        if len(name) > 65536 or len(update) > MAX_REQUEST_BYTES:
            raise Problem(413, "request_too_large", "normalized graph update exceeds its budget")
        frame = mode + b"\n" + name + b"\n" + update
        with tempfile.TemporaryFile() as output:
            self.server.execute(True, frame, output, receipt_opcode=b"G")
            output.seek(0)
            result = output.read(4)
        if mode == b"D" and result == b"404":
            raise Problem(404, "graph_not_found", "named graph does not exist")
        if result not in ((b"204",) if mode == b"D" else (b"201", b"204")):
            raise Problem(500, "engine_error", "invalid graph mutation response; check any update before retrying")
        return int(result)

    def graph_get(self, graph, *, started, head_only=False, version=None):
        # Check graph existence and export from the same native catalog view,
        # even when the caller does not require an exact catalog version.
        body = self.server.read_graph_store(graph, started, version)
        accept = ",".join(self.headers.get_all("Accept") or [])
        offers = ("text/turtle", "application/n-triples")
        if find_spec("rdflib") is not None:
            offers += tuple(GRAPH_SYNTAX)
        media = preferred_type(accept, "text/turtle", offers)
        if media is None:
            raise Problem(406, "not_acceptable", "no acceptable RDF graph format")
        if media in GRAPH_SYNTAX:
            # The native query already captured a single catalog version.
            # Convert only its bounded serialized RDF, in a disk-independent
            # process, within the same request deadline.
            remaining = started + self.server.timeout_ms / 1000 - time.monotonic()
            if remaining <= 0:
                raise Problem(504, "timeout", "RDF graph encoding exceeded its time budget")
            command = [sys.executable, "-I", "-c",
                       "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                       "from triplebit_http.graph_encoding import main; raise SystemExit(main())",
                       str(Path(__file__).resolve().parents[1]), GRAPH_SYNTAX[media]]
            try:
                worker = subprocess.run(command, input=body, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, timeout=remaining)
            except subprocess.TimeoutExpired:
                raise Problem(504, "timeout", "RDF graph encoding exceeded its time budget") from None
            except OSError:
                raise Problem(503, "graph_unavailable", "RDF graph encoder is unavailable") from None
            if worker.returncode in (2, 5):
                raise Problem(406, "not_acceptable", "graph cannot be encoded in the requested RDF format")
            if worker.returncode == 4 or len(worker.stdout) > GRAPH_STORE_MAX_BYTES:
                raise Problem(413, "result_too_large", "result exceeds 16 MiB")
            if worker.returncode or not worker.stdout:
                raise Problem(503, "graph_unavailable", "RDF graph encoder is unavailable")
            body = worker.stdout
        self.reply(200, media + "; charset=utf-8", len(body), no_store=version is not None,
                   graph_version=version)
        if not head_only:
            self.wfile.write(body)

    def graph_write(self, graph, replace, *, create_only=False, started=None, direct=False):
        if create_only and (len(self.headers.get_all("Content-Type") or []) != 1
                            or self.headers.get_all("Content-Encoding")
                            or self.headers.get_content_charset() not in (None, "utf-8", "utf8")):
            raise Problem(415, "content_type", "expected unencoded UTF-8 RDF graph media type")
        media = self.headers.get_content_type()
        formats = {"application/n-triples": "nt", "text/turtle": "turtle",
                   "application/rdf+xml": "xml", "application/ld+json": "json-ld"}
        syntax = formats.get(media)
        if syntax is None:
            raise Problem(415, "content_type", "expected an RDF graph media type")
        deadline = started + self.server.timeout_ms / 1000
        body = self.read_body(deadline=deadline, operation="graph creation" if create_only else "graph update")
        try:
            body.decode("utf-8")
        except UnicodeDecodeError:
            raise Problem(400, "encoding", "expected UTF-8") from None
        if syntax == "nt":
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                raise Problem(504, "timeout", "RDF graph parsing exceeded its time budget")
            try:
                normalized = subprocess.run([self.server.binary, "protocol-normalize-nt"], input=body,
                                            capture_output=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                raise Problem(504, "timeout", "RDF graph parsing exceeded its time budget") from None
            except OSError:
                raise Problem(500, "engine_error", "could not start the RDF parser") from None
            if normalized.returncode != 0:
                reason = normalized.stderr.decode("utf-8", "replace")
                if reason.startswith("triplebit: line "):
                    raise Problem(400, "invalid_rdf", "invalid N-Triples document")
                raise Problem(500, "engine_error", "could not normalize the RDF document")
            prefix = "" if graph is None else f"GRAPH {graph} {{\n"
            suffix = "" if graph is None else "}\n"
            operations = []
            if graph is None:
                if replace:
                    operations.append("CLEAR DEFAULT;")
            else:
                create = "CREATE" if create_only else "CREATE SILENT"
                operations.append(f"{create} GRAPH {graph};")
                if replace:
                    operations.append(f"CLEAR GRAPH {graph};")
            operations.append("INSERT DATA {\n" + prefix + normalized.stdout.decode("utf-8") + suffix + "}")
            update = "\n".join(operations)
            encoded = update.encode("utf-8")
        else:
            # Optional RDF parsing can be computationally expensive. Like
            # multipart normalization, keep it outside the HTTP process and
            # the native publication path, with the same absolute deadline.
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Problem(504, "timeout", "RDF graph parsing exceeded its time budget")
            command = [sys.executable, "-I", "-c",
                       "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                       "from triplebit_http.graph_document import main; raise SystemExit(main())",
                       str(Path(__file__).resolve().parents[1]), syntax, graph or "",
                       "C" if create_only else "P" if replace else "A"]
            if direct:
                command.append("--direct-base")
            try:
                worker = subprocess.run(command, input=body, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, timeout=remaining)
            except subprocess.TimeoutExpired:
                raise Problem(504, "timeout", "RDF graph parsing exceeded its time budget") from None
            except OSError:
                raise Problem(503, "graph_unavailable", "RDF graph parser is unavailable") from None
            if worker.returncode == multipart_graph.RDF_EXTRA_REQUIRED:
                raise Problem(415, "rdf_dependency", "install triplebit-http[rdf] for this RDF syntax")
            if worker.returncode == multipart_graph.BAD_DOCUMENT:
                raise Problem(400, "invalid_rdf", "invalid RDF graph document")
            if worker.returncode == multipart_graph.TOO_LARGE or len(worker.stdout) > MAX_REQUEST_BYTES:
                raise Problem(413, "request_too_large", "RDF graph exceeds the normalization budget")
            if worker.returncode or not worker.stdout:
                raise Problem(503, "graph_unavailable", "RDF graph parser is unavailable")
            encoded = worker.stdout
        if len(encoded) > MAX_REQUEST_BYTES:
            raise Problem(413, "request_too_large", "normalized graph update exceeds 1 MiB")
        if deadline <= time.monotonic():
            raise Problem(504, "timeout", "RDF graph parsing exceeded its time budget")
        status = self.graph_mutation(graph, b"P" if replace else b"A", encoded, create_only=create_only)
        self.reply(status, None, 0, graph_location=graph[1:-1] if create_only else None,
                   no_store=create_only)
        return status

    def graph_write_multipart(self, graph, started, *, create_only=False, direct=False):
        fields = self.headers.get_all("Content-Type") or []
        if len(fields) != 1 or self.headers.get_all("Content-Encoding"):
            raise Problem(415, "content_type", "expected unencoded multipart RDF")
        deadline = started + self.server.timeout_ms / 1000
        body = self.read_body(limit=multipart_graph.MAX_BODY, deadline=deadline, operation="multipart graph")
        budget = deadline - time.monotonic()
        if budget <= 0:
            raise Problem(504, "timeout", "multipart graph parsing exceeded its time budget")
        # Parse all documents without store access. Import the same package as
        # this service, even when tests select a wheel via an explicit path.
        command = [sys.executable, "-I", "-c",
                   "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                   "from triplebit_http.multipart_graph import main; raise SystemExit(main())",
                   str(Path(__file__).resolve().parents[1]), fields[0], graph or ""]
        if create_only:
            command.append("--create-only")
        if direct:
            command.append("--direct-base")
        try:
            worker = subprocess.run(command, input=body, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=budget)
        except subprocess.TimeoutExpired:
            raise Problem(504, "timeout", "multipart graph parsing exceeded its time budget") from None
        except OSError:
            raise Problem(503, "graph_unavailable", "multipart graph parser is unavailable") from None
        if worker.returncode == multipart_graph.RDF_EXTRA_REQUIRED:
            raise Problem(415, "rdf_dependency", "install triplebit-http[rdf] for multipart RDF")
        if worker.returncode == multipart_graph.UNSUPPORTED:
            raise Problem(415, "content_type", "expected flat UTF-8 Turtle or N-Triples parts")
        if worker.returncode == multipart_graph.BAD_DOCUMENT:
            raise Problem(400, "invalid_rdf", "invalid multipart RDF")
        if worker.returncode == multipart_graph.TOO_LARGE or len(worker.stdout) > multipart_graph.MAX_UPDATE:
            raise Problem(413, "request_too_large", "multipart graph exceeds the normalization budget")
        if worker.returncode or not worker.stdout:
            raise Problem(503, "graph_unavailable", "multipart graph parser is unavailable")
        if deadline <= time.monotonic():
            raise Problem(504, "timeout", "multipart graph parsing exceeded its time budget")
        status = self.graph_mutation(graph, b"A", worker.stdout, create_only=create_only)
        self.reply(status, None, 0, graph_location=graph[1:-1] if create_only else None,
                   no_store=create_only)
        return status

    def graph_delete(self, graph):
        if graph is None:
            update = "CLEAR DEFAULT"
        else:
            update = f"DROP GRAPH {graph}"
        self.graph_mutation(graph, b"D", update.encode())
        self.reply(204, None, 0)

    def graph_request(self, action):
        started, status, admitted, writer = time.monotonic(), 500, False, False
        versions = self.headers.get_all(GRAPH_STORE_VERSION_HEADER) or []
        try:
            self.check_origin()
            read = action in ("get", "head")
            if not read:
                self.require_write()
            if versions and (not read or len(versions) != 1 or not _VERSION.fullmatch(versions[0])):
                raise Problem(400, "graph_version", "expected one dataset version header on GET or HEAD")
            if not read:
                writer = self.server.admit_writer()
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            # Only the literal, selector-free POST creates an assigned
            # name. /v1/data?, an empty graph=, duplicated parameters,
            # normalized/absolute-form aliases and every other method
            # still take the ordinary strict selector validation.
            create_only = (action == "post" and self.server.dataset
                           and self.path == "/v1/data"
                           and self.requestline.split()[1] == "/v1/data")
            graph = f"<urn:uuid:{uuid4()}>" if create_only else self.graph_target()
            direct = self.server.dataset_direct_graph_store and self.path.startswith(DIRECT_GRAPH_PREFIX)
            if action in ("get", "head"):
                self.graph_get(graph, head_only=action == "head", version=versions[0] if versions else None,
                               started=started)
                status = 200
            elif action == "delete":
                self.graph_delete(graph)
                status = 204
            else:
                if action == "post" and self.headers.get_content_type() == "multipart/form-data":
                    status = self.graph_write_multipart(graph, started, create_only=create_only, direct=direct)
                else:
                    status = self.graph_write(graph, action == "put", create_only=create_only, started=started, direct=direct)
        except Problem as error:
            status = error.status
            self.problem(error, no_store=bool(versions) or error.code in ("graph_target", "graph_iri"))
        finally:
            if admitted:
                self.server.admission.release()
            if writer:
                self.server.release_writer()
            self.server.metrics.record(time.monotonic() - started, status)

    def sparql_execute(self, update, body, selectors=(), *, request_id=None, write_version=None):
        # Measure only admitted SPARQL execution, not transport/header errors,
        # auth or admission refusals. All outcomes are fixed service enums.
        started = time.monotonic()
        outcome = "internal_error"
        try:
            status = self._sparql_execute(update, body, selectors,
                                          request_id=request_id, write_version=write_version)
            outcome = "success"
            return status
        except Problem as error:
            if error.code == "query_cancelled":
                outcome = "cancelled"
            elif error.status == 504:
                outcome = "timeout"
            elif error.code in ("memory_budget", "result_too_large"):
                outcome = error.code
            elif error.status == 409:
                outcome = "conflict"
            elif error.status in (503, 507):
                outcome = "unavailable"
            elif 400 <= error.status < 500:
                outcome = "invalid_request"
            raise
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            outcome = "disconnect"
            raise
        finally:
            self.server.metrics.sparql_completion(update, outcome, time.monotonic() - started)

    def _sparql_execute(self, update, body, selectors=(), *, request_id=None, write_version=None):
        if selectors and not self.server.dataset:
            raise Problem(400, "unsupported_dataset", "protocol selection requires a managed dataset")
        body = self.server.with_service_base(body)
        if selectors:
            body = scoped_protocol_frame(selectors, body)
        query_id = self.headers.get("X-TripleBit-Query-ID")
        if not update and query_id is None:
            query_id = uuid4().hex
        with tempfile.TemporaryFile() as output:
            if request_id is not None:
                digest = sha256(b"TripleBit direct managed SPARQL update v1\x00" + body).hexdigest()
                prefix = request_id + digest
                if write_version is not None:
                    prefix += write_version + "\n"
                frame = prefix.encode("ascii") + body
                self.server.execute(True, frame, output, receipt_opcode=b"T" if write_version is not None else b"R")
                self.reply(204, None, 0, no_store=True)
                return 204
            if selectors:
                media = self.server.execute(update, body, output, query_id, scoped=True)
            else:
                media = self.server.execute(update, body, output, query_id)
            status = 204 if update else 200
            if media:
                selected = preferred_type(",".join(self.headers.get_all("Accept") or []), media)
                if selected is None:
                    raise Problem(406, "not_acceptable", "no acceptable query result format")
                if selected != media:
                    output.seek(0)
                    with tempfile.TemporaryFile() as encoded:
                        try:
                            if selected == XML_RESULTS:
                                encode_xml(output, encoded, 16 * 1024 * 1024, boolean=media == JSON_RESULTS)
                            else:
                                encoder = encode_csv if selected == CSV else encode_bindings
                                encoder(output, encoded, 16 * 1024 * 1024)
                        except UnrepresentableXml as error:
                            raise Problem(406, "not_acceptable", str(error)) from None
                        except OverflowError:
                            raise Problem(413, "result_too_large", "result exceeds 16 MiB") from None
                        response_type = "text/csv; charset=utf-8; header=present" if selected == CSV else selected
                        self.reply(status, response_type, encoded.tell())
                        encoded.seek(0)
                        shutil.copyfileobj(encoded, self.wfile)
                    return status
            self.reply(status, media, output.tell())
            output.seek(0)
            shutil.copyfileobj(output, self.wfile)
            return status

    def personalized_rank_get(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            policy = self.server.auth_policy
            if (not self.server.dataset_personalized_rank or not self.server.dataset
                    or not self.server.dataset_disk_reads or policy is None or policy.graph_scoped
                    or self.server.fixed_catalog_version is not None):
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role not in ("read", "operator"):
                raise Problem(403, "forbidden", "a broad read or operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None, ["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400, "rank_parameters", "expected a bodyless personalized rank GET")
            try:
                rank = parse_rank_query(parsed.query)
            except (ValueError, TypeError, UnicodeError):
                raise Problem(400, "rank_parameters", "invalid personalized rank parameters") from None
            identifiers = self.headers.get_all("X-TripleBit-Query-ID") or []
            if len(identifiers) > 1 or identifiers and not QUERY_ID.fullmatch(identifiers[0]):
                raise Problem(400, "query_id", "expected a valid query identifier")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            output = self.server._managed_read("dataset-personalized-rank", rank.native_args(), started,
                                               query_id=identifiers[0] if identifiers else None)
            try:
                decode_rank(output, rank)
            except (ValueError, TypeError, UnicodeError, KeyError, OverflowError, RecursionError):
                raise Problem(500, "engine_error", "invalid native personalized rank result") from None
            if time.monotonic() >= started + min(self.server.timeout_ms, RANK_MAX_TIMEOUT_MS) / 1000:
                raise Problem(504, "timeout", "personalized rank exceeded its time budget")
            status = 200
            self.reply(status, "application/json", len(output), no_store=True)
            self.wfile.write(output)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def managed_graph_get(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            if not self.server.dataset:
                raise Problem(404, "not_found", "unknown endpoint")
            catalog = parsed.path == GRAPH_CATALOG_ROUTE
            args = graph_catalog_args(parsed.query) if catalog else exploration_args(parsed.path, parsed.query)
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            query_id = self.headers.get("X-TripleBit-Query-ID")
            if catalog:
                output = self.server.graph_catalog(args, started, query_id)
                backend = None
            else:
                output, backend = self.server.explore(EXPLORATION_ROUTES[parsed.path], args, started, query_id)
            status = 200
            self.reply(status, "application/json", len(output), no_store=True, backend=backend)
            self.wfile.write(output)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def maintenance_get(self, parsed):
        wal = parsed.path == WAL_INVENTORY_ROUTE
        health = parsed.path == GRAPH_HEALTH_ROUTE
        validation = parsed.path == SHACL_VALIDATE_ROUTE
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            if not self.server.dataset or self.server.auth_policy is None:
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role != "operator":
                raise Problem(403, "forbidden", "an operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None, ["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400, "graph_health_parameters" if health else "shacl_parameters" if validation else
                              "graph_catalog_parameters" if wal else "checkpoint_plan_parameters",
                              "expected a bodyless graph health GET" if health else
                              "expected a bodyless SHACL validation GET" if validation else
                              "expected a bodyless WAL inventory GET" if wal else
                              "expected a bodyless checkpoint preview GET")
            if health:
                graph, version = graph_health_args(parsed.query)
                status, result = self.server.graph_health(graph, version)
                output = json.dumps(result, separators=(",", ":")).encode("utf-8")
                self.reply(status, "application/json", len(output), no_store=True)
                self.wfile.write(output)
                return
            if validation:
                args, data, shapes, expected = shacl_validate_args(parsed.query)
                args.extend(("--timeout-ms", str(self.server.timeout_ms)))
                args.extend(("--graph-memory-mib", str(self.server.memory_mib)))
            else:
                args = ([*graph_catalog_args(parsed.query), "--with-wal-bytes"] if wal
                        else checkpoint_plan_args(parsed.query))
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            if validation:
                output, code = self.server._managed_read("dataset-validate", args, started)
                try:
                    report = decode_shacl_report(output.decode("utf-8"), data_graph=data, shapes_graph=shapes, version=expected)
                    if report.conforms != (code == 0):
                        raise ValueError("unexpected SHACL validation exit code")
                except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    raise Problem(500, "engine_error", "invalid SHACL validation receipt") from None
            else:
                output = self.server._managed_read("dataset-list" if wal else "dataset-checkpoint", args, started)
            status = 200
            self.reply(status, "application/json", len(output), no_store=True)
            self.wfile.write(output)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def graph_info_get(self, parsed):
        started, status, admitted, inspecting = time.monotonic(), 500, False, False
        def release_execution():
            nonlocal admitted, inspecting
            if admitted:
                self.server.admission.release()
                admitted = False
            if inspecting:
                self.server._verification_lock.release()
                inspecting = False
        try:
            self.check_origin()
            if not self.server.dataset or self.server.auth_policy is None:
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role != "operator":
                raise Problem(403, "forbidden", "an operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None, ["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400, "graph_info_parameters", "expected a bodyless graph info GET")
            args, graph, version = graph_info_args(parsed.query)
            identifiers = self.headers.get_all("X-TripleBit-Query-ID") or []
            if len(identifiers) > 1:
                raise Problem(400, "query_id", "expected a single query identifier")
            query_id = identifiers[0] if identifiers else uuid4().hex
            if not QUERY_ID.fullmatch(query_id):
                raise Problem(400, "query_id", "expected a valid query identifier")
            inspecting = self.server._verification_lock.acquire(blocking=False)
            if not inspecting:
                raise Problem(503, "busy", "another integrity or graph info inspection is active")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            args.extend(("--graph-memory-mib", str(self.server.memory_mib),
                         "--timeout-ms", str(self.server.timeout_ms)))
            output = self.server._managed_read("dataset-info", args, started, query_id=query_id)
            try:
                result = parse_graph_info(output, graph, version)
            except (ValueError, TypeError, KeyError, RecursionError):
                raise Problem(500, "engine_error", "invalid graph info receipt") from None
            body = json.dumps(result, separators=(",", ":")).encode("utf-8")
            # The native child and bounded JSON receipt are complete.
            # Release execution leases before the terminal socket response:
            # a fast serial client must not race the previous handler's
            # post-send cleanup. Connection admission still bounds sends.
            release_execution()
            status = 200
            self.reply(status, "application/json", len(body), no_store=True)
            self.wfile.write(body)
        except Problem as err:
            status = err.status
            release_execution()
            self.problem(err, no_store=True)
        finally:
            release_execution()
            self.server.metrics.record(time.monotonic() - started, status)

    def subclass_membership_get(self, parsed):
        command, decode = {
            SUBCLASS_MEMBERSHIP_ROUTE: ("dataset-subclass-membership", parse_subclass_membership),
            DOMAIN_RANGE_MEMBERSHIP_ROUTE: ("dataset-domain-range-membership", parse_domain_range_membership),
            SUBPROPERTY_MEMBERSHIP_ROUTE: ("dataset-subproperty-membership", parse_subproperty_membership),
            EQUIVALENT_CLASS_MEMBERSHIP_ROUTE: ("dataset-equivalent-class-membership", parse_equivalent_class_membership),
        }[parsed.path]
        started, status, admitted, inspecting = time.monotonic(), 500, False, False
        def release_execution():
            nonlocal admitted, inspecting
            if admitted:
                self.server.admission.release()
                admitted = False
            if inspecting:
                self.server._verification_lock.release()
                inspecting = False
        try:
            self.check_origin()
            if not self.server.dataset or self.server.auth_policy is None:
                raise Problem(404,"not_found","unknown endpoint")
            if self.role != "operator":
                raise Problem(403,"forbidden","an operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None,["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400,"membership_parameters","expected a bodyless subclass membership GET")
            args,data,schema,version=subclass_membership_args(parsed.query)
            identifiers=self.headers.get_all("X-TripleBit-Query-ID") or []
            if len(identifiers)>1:
                raise Problem(400,"query_id","expected a single query identifier")
            query_id=identifiers[0] if identifiers else uuid4().hex
            if not QUERY_ID.fullmatch(query_id):
                raise Problem(400,"query_id","expected a valid query identifier")
            inspecting=self.server._verification_lock.acquire(blocking=False)
            if not inspecting:
                raise Problem(503,"busy","another integrity or graph inspection is active")
            admitted=self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503,"busy","service queue is full")
            args.extend(("--graph-memory-mib",str(min(64,self.server.memory_mib)),
                         "--timeout-ms",str(min(30000,self.server.timeout_ms))))
            output=self.server._managed_read(command,args,started,query_id=query_id)
            try:
                decode(output,data,schema,version)
            except (ValueError,TypeError,KeyError,RecursionError):
                raise Problem(500,"engine_error","invalid subclass membership receipt") from None
            # Native work and bounded result validation are complete.
            # Release execution leases before the terminal response, just as
            # graph_info_get does; connection admission still bounds sends.
            release_execution()
            status=200
            self.reply(status,"application/json",len(output),no_store=True)
            self.wfile.write(output)
        except Problem as err:
            status=err.status
            release_execution()
            self.problem(err,no_store=True)
        finally:
            release_execution()
            self.server.metrics.record(time.monotonic()-started,status)


    def verification_get(self, parsed):
        receipt_preflight = parsed.path == RECEIPT_PREFLIGHT_ROUTE
        receipt_segment_status = parsed.path == RECEIPT_SEGMENT_STATUS_ROUTE
        started, status, admitted, verifying = time.monotonic(), 500, False, False
        def release_execution():
            nonlocal admitted, verifying
            if admitted:
                self.server.admission.release()
                admitted = False
            if verifying:
                self.server._verification_lock.release()
                verifying = False
        try:
            self.check_origin()
            if not self.server.dataset or self.server.auth_policy is None or self.server.dataset_verify_address_space_mib is None:
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role != "operator":
                raise Problem(403, "forbidden", "an operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None, ["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400, "verification_parameters", "expected a bodyless verification GET")
            args, graph, version, with_triple_count = verification_args(
                parsed.query, allow_triple_count=not (receipt_preflight or receipt_segment_status))
            if (receipt_preflight or receipt_segment_status) and graph is not None:
                raise Problem(400, "verification_parameters", "receipt inspection requires an exact catalog version only")
            identifiers = self.headers.get_all("X-TripleBit-Query-ID") or []
            if len(identifiers) > 1:
                raise Problem(400, "query_id", "expected a single query identifier")
            query_id = identifiers[0] if identifiers else uuid4().hex
            if not QUERY_ID.fullmatch(query_id):
                raise Problem(400, "query_id", "expected a valid query identifier")
            verifying = self.server._verification_lock.acquire(blocking=False)
            if not verifying:
                raise Problem(503, "busy", "another verification is active")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            args.extend(("--address-space-mib", str(self.server.dataset_verify_address_space_mib),
                         "--timeout-ms", str(self.server.timeout_ms)))
            command = ("dataset-write-receipt-preflight" if receipt_preflight else
                       "dataset-write-receipt-segment-status" if receipt_segment_status else "dataset-verify")
            output = self.server._managed_read(command, args, started, query_id=query_id)
            if receipt_preflight:
                try:
                    result = parse_receipt_preflight(output, version)
                except (ValueError, TypeError, KeyError, RecursionError):
                    raise Problem(500, "engine_error", "invalid receipt preflight result") from None
            elif receipt_segment_status:
                try:
                    result = parse_receipt_segment_status(output, version)
                except (ValueError, TypeError, KeyError, RecursionError):
                    raise Problem(500, "engine_error", "invalid receipt segment status result") from None
            else:
                result = decode_verification_receipt(output, graph, version, with_triple_count)
            body = json.dumps(result, separators=(",", ":")).encode("utf-8")
            # The native child and bounded JSON receipt are complete.
            # Release execution leases before the terminal socket response:
            # a fast serial client must not race the previous handler's
            # post-send cleanup. Connection admission still bounds sends.
            release_execution()
            status = 200
            self.reply(status, "application/json", len(body), no_store=True)
            self.wfile.write(body)
        except Problem as err:
            status = err.status
            release_execution()
            self.problem(err, no_store=True)
        finally:
            release_execution()
            self.server.metrics.record(time.monotonic() - started, status)

    def active_receipt_get(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            if (not self.server.dataset or self.server.auth_policy is None
                    or not self.server.dataset_write_receipts):
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role != "operator":
                raise Problem(403, "forbidden", "an operator credential is required")
            if (self.headers.get_all("Content-Length") not in (None, ["0"])
                    or self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect")):
                self.close_connection = True
                raise Problem(400, "active_receipt_parameters", "expected a bodyless active receipt GET")
            args, limit, after, version = active_receipt_args(parsed.query)
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            args.extend(("--timeout-ms",str(self.server.timeout_ms)))
            output = self.server._managed_read("dataset-write-receipt-list",args,started)
            try:
                result = parse_active_receipts(output,limit,after,version)
            except (ValueError,TypeError,KeyError,RecursionError):
                raise Problem(500,"engine_error","invalid active receipt page") from None
            body = json.dumps(result,separators=(",",":")).encode("utf-8")
            status = 200
            self.reply(status,"application/json",len(body),no_store=True)
            self.wfile.write(body)
        except Problem as err:
            status = err.status
            self.problem(err,no_store=True)
        finally:
            if admitted:self.server.admission.release()
            self.server.metrics.record(time.monotonic()-started,status)

    def exact_receipt_usage_request(self):
        return (self.path == WRITE_RECEIPT_USAGE_ROUTE
                and self.requestline.split()[1] == WRITE_RECEIPT_USAGE_ROUTE
                and (self.headers.get_all("Content-Length") or []) in ([], ["0"])
                and not self.headers.get_all("Transfer-Encoding")
                and not self.headers.get_all("Expect"))

    def write_receipt_get(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            usage = parsed.path == WRITE_RECEIPT_USAGE_ROUTE
            if not self.server.dataset_write_receipts or (usage and self.server.auth_policy is None):
                raise Problem(404, "not_found", "unknown endpoint")
            if not (usage and self.role == "receipt_monitor"):
                self.require_write()
            if usage:
                if not self.exact_receipt_usage_request():
                    self.close_connection = True
                    raise Problem(400, "receipt_usage_request", "expected a bodyless GET without selectors")
                opcode, body = b"S", b""
            else:
                request_id = parsed.path[len(WRITE_RECEIPT_ROUTE):]
                if parsed.query or not WRITE_REQUEST_ID.fullmatch(request_id):
                    raise Problem(400, "write_request_id", "expected one lowercase 32-hex write ID")
                opcode, body = b"K", request_id.encode("ascii")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            with tempfile.TemporaryFile() as output:
                media = self.server.execute(False, body, output, receipt_opcode=opcode)
                status = 200
                self.reply(status, media, output.tell(), no_store=True)
                output.seek(0)
                shutil.copyfileobj(output, self.wfile)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def is_staged_transaction_route(self):
        path = self.path.partition("?")[0]
        return path == staged_transactions.ROUTE or path.startswith(staged_transactions.ROUTE + "/")

    def staged_transaction_request(self):
        started, status = time.monotonic(), 500
        registry = self.server.staged_transactions
        admitted = writer = False
        lease = None
        try:
            if registry is None:
                raise Problem(404, "not_found", "unknown endpoint")
            self.check_origin()
            self.require_write()
            if self.path != self.requestline.split()[1]:
                raise Problem(404, "not_found", "unknown endpoint")
            request_id, action = staged_transactions.route(self.path)
            if self.command not in (("GET", "DELETE") if action == "item" else ("POST",)):
                raise Problem(404, "not_found", "unknown endpoint")
            if any(self.headers.get_all(header) for header in (
                    "Content-Encoding", "Transfer-Encoding", "Expect", WRITE_REQUEST_HEADER,
                    WRITE_EXPECT_VERSION, "X-TripleBit-Query-ID")):
                raise Problem(400, "transaction_parameters", "unexpected transaction request headers")
            tokens = self.headers.get_all(staged_transactions.TOKEN_HEADER) or []
            sequences = self.headers.get_all(staged_transactions.SEQUENCE_HEADER) or []
            if action == "begin":
                if tokens or sequences:
                    raise Problem(400, "transaction_parameters", "unexpected transaction request headers")
                token = None
            else:
                if len(tokens) != 1:
                    raise Problem(404, "not_found", "unknown transaction")
                token = tokens[0]
                # Check ownership and expiry before processing an untrusted
                # chunk or manifest; all operations recheck atomically.
                registry.inspect(self.principal_id, request_id, token)
                if action != "operations" and sequences:
                    raise Problem(400, "transaction_parameters", "unexpected operation sequence")
            if action == "item":
                # Bodyless status/rollback are bounded registry-only control
                # operations. The fixed HTTP connection slots still apply,
                # including the two reserved control slots.
                if (self.headers.get_all("Content-Length") or []) not in ([], ["0"]):
                    raise Problem(400, "transaction_parameters", "expected a bodyless transaction request")
                if self.command == "DELETE":
                    registry.rollback(self.principal_id, request_id, token)
                    status = 204
                    self.reply(status, None, 0, no_store=True)
                    return
                response = registry.inspect(self.principal_id, request_id, token)
                status = 200
            else:
                media = "application/sparql-update" if action == "operations" else "application/json"
                types = self.headers.get_all("Content-Type") or []
                if len(types) != 1 or self.headers.get_content_type() != media:
                    raise Problem(415, "content_type", "unexpected transaction content type")
                if self.headers.get_content_charset() not in (None, "utf-8", "utf8"):
                    raise Problem(400, "encoding", "expected UTF-8")
                # This private route has no content-type extensions or
                # duplicate charset parameters to interpret differently.
                if not re.fullmatch(re.escape(media) + r'(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|utf8|"utf-8"|"utf8"))?',
                                    types[0], re.IGNORECASE):
                    raise Problem(400, "transaction_parameters", "unexpected content-type parameters")
                limit = (staged_transactions.MAX_CHUNK_BYTES if action == "operations"
                         else staged_transactions.MAX_JSON_BYTES)
                body = self.read_body(limit, deadline=started + self.server.timeout_ms / 1000,
                                      operation="transaction request")
                if action == "operations":
                    if len(sequences) != 1:
                        raise Problem(400, "transaction_sequence", "expected one operation sequence")
                    sequence = staged_transactions.parse_sequence(sequences[0])
                else:
                    data = staged_transactions.parse_json(body, action)
                # Staged request bodies have their own absolute deadline and
                # already occupy one bounded HTTP connection. A dripping
                # client must not hold scarce native/query admission while
                # sending a bounded fragment or manifest.
                if action != "commit":
                    admitted = self.server.admission.acquire(blocking=False)
                    if not admitted:
                        self.server.metrics.reject_connection()
                        raise Problem(503, "busy", "service queue is full")
                if action == "operations":
                    response = registry.append(self.principal_id, request_id, token, sequence, body)
                    status = 200
                elif action == "begin":
                    created, response = registry.begin(self.principal_id, data["request_id"], data["expected_version"])
                    status = 201 if created else 200
                else:
                    lease = registry.lease(self.principal_id, request_id, token, **data)
                    # Freeze the exact manifest before native admission;
                    # refusal here is safe to roll back or explicitly retry.
                    writer = self.server.admit_writer()
                    admitted = self.server.admission.acquire(blocking=False)
                    if not admitted:
                        self.server.metrics.reject_connection()
                        raise Problem(503, "busy", "service queue is full")
                    with tempfile.TemporaryFile() as output:
                        frame = lease.frame()
                        prior_submission = registry.submitted(lease)
                        try:
                            result = self.server.execute(True, frame, output, receipt_opcode=b"T")
                            if result is not None or output.tell():
                                raise Problem(500, "engine_error", "unexpected staged update response")
                        except Problem as error:
                            # Only the typed native refusal paths prove this
                            # attempt did not publish. A previous uncertain
                            # submission may still have committed. Never echo
                            # parser diagnostics or a native ID.
                            if (error.write_outcome == "not_committed"
                                    or error.code in ("invalid_sparql", "write_receipt_capacity",
                                                      "write_request_mismatch", "write_admission_timeout")):
                                raise Problem(error.status, error.code, "staged transaction refused",
                                              write_outcome="unknown" if prior_submission else "not_committed") from None
                            raise Problem(503, "transaction_outcome_unknown",
                                          "staged transaction outcome unknown; use the identical commit",
                                          write_outcome="unknown") from None
                        except Exception:
                            raise Problem(503, "transaction_outcome_unknown",
                                          "staged transaction outcome unknown; use the identical commit",
                                          write_outcome="unknown") from None
                    # Native T either committed or recovered a receipt with
                    # the exact digest. No independent digestless lookup and
                    # no cached HTTP success: explicit replay invokes T again.
                    status = 204
                    # Release completed execution before the acknowledgement
                    # is visible; an exact replay may immediately acquire its lease.
                    registry.release(lease)
                    lease = None
                    self.server.admission.release()
                    admitted = False
                    if writer:
                        self.server.release_writer()
                        writer = False
                    self.reply(status, None, 0, no_store=True)
                    return
            data = json.dumps(response, separators=(",", ":")).encode("utf-8")
            if admitted:
                self.server.admission.release()
                admitted = False
            self.reply(status, "application/json", len(data), no_store=True)
            self.wfile.write(data)
        except (Problem, staged_transactions.SessionError) as error:
            status = error.status
            if admitted:
                self.server.admission.release()
                admitted = False
            if writer:
                self.server.release_writer()
                writer = False
            if lease is not None:
                registry.release(lease)
                lease = None
            self.close_connection = True
            self.problem(error, no_store=True)
        finally:
            if lease is not None:
                registry.release(lease)
            if admitted:
                self.server.admission.release()
            if writer:
                self.server.release_writer()
            self.server.metrics.record(time.monotonic() - started, status)

    def do_GET(self):
        if self.is_staged_transaction_route():
            self.staged_transaction_request()
            return
        if self.export_graph_iri is not None:
            # Reaching this path requires a successful scoped authorization.
            # No other route can call the restricted export handler.
            self.serve_graph_export()
            return
        parsed = urlsplit(self.path)
        if parsed.path == ACTIVE_RECEIPT_ROUTE:
            self.active_receipt_get(parsed)
            return
        if parsed.path == WRITE_RECEIPT_USAGE_ROUTE or parsed.path.startswith(WRITE_RECEIPT_ROUTE):
            self.write_receipt_get(parsed)
            return
        if parsed.path in (SUBCLASS_MEMBERSHIP_ROUTE,DOMAIN_RANGE_MEMBERSHIP_ROUTE,SUBPROPERTY_MEMBERSHIP_ROUTE,EQUIVALENT_CLASS_MEMBERSHIP_ROUTE):
            self.subclass_membership_get(parsed)
            return
        if parsed.path == GRAPH_INFO_ROUTE:
            self.graph_info_get(parsed)
            return
        if parsed.path in (VERIFY_ROUTE, RECEIPT_PREFLIGHT_ROUTE, RECEIPT_SEGMENT_STATUS_ROUTE):
            self.verification_get(parsed)
            return
        if parsed.path in (CHECKPOINT_PLAN_ROUTE, WAL_INVENTORY_ROUTE, GRAPH_HEALTH_ROUTE, SHACL_VALIDATE_ROUTE):
            self.maintenance_get(parsed)
            return
        if parsed.path == RANK_ROUTE:
            self.personalized_rank_get(parsed)
            return
        if parsed.path == GRAPH_CATALOG_ROUTE or parsed.path in EXPLORATION_ROUTES:
            self.managed_graph_get(parsed)
            return
        if parsed.path == "/v1/sparql":
            started, status, admitted = time.monotonic(), 500, False
            try:
                self.check_origin()
                operations, selectors, using = parse_protocol_parameters(parsed.query)
                if using:
                    raise Problem(400, "unsupported_dataset", "USING selectors require a SPARQL update")
                if len(operations) != 1 or operations[0][0] != "query" or not operations[0][1]:
                    raise Problem(400, "protocol_parameters", "expected exactly one query parameter for GET")
                admitted = self.server.admission.acquire(blocking=False)
                if not admitted:
                    self.server.metrics.reject_connection()
                    raise Problem(503, "busy", "service queue is full")
                status = self.sparql_execute(False, operations[0][1].encode("utf-8"), selectors)
            except Problem as error:
                status = error.status
                self.problem(error)
            finally:
                if admitted:
                    self.server.admission.release()
                self.server.metrics.record(time.monotonic() - started, status)
            return
        try:
            self.check_origin()
            if parsed.path in WORKBENCH_ROUTES and self.server.dataset:
                filename, media = WORKBENCH_ROUTES[parsed.path]
                data = files("triplebit_http").joinpath("static", filename).read_bytes()
                self.reply(200, media + "; charset=utf-8", len(data), no_store=True, workbench=True)
                self.wfile.write(data)
                return
            if self.graph_store_path(parsed.path):
                self.graph_request("get")
                return
            if self.path == "/v1/live" or (self.path == "/v1/ready" and self.server.dataset):
                status, result = (200, {"status": "alive"}) if self.path == "/v1/live" else self.server.readiness()
                body = json.dumps(result).encode("utf-8")
                self.reply(status, "application/json", len(body), no_store=True)
                self.wfile.write(body)
                return
            if self.path == "/v1/queries":
                body = json.dumps({"queries": self.server.list_queries()}).encode("utf-8")
                self.reply(200, "application/json", len(body), no_store=True)
                self.wfile.write(body)
                return
            if self.path != "/v1/metrics":
                raise Problem(404, "not_found", "unknown endpoint")
            explorer = self.server.memory_explorer
            audit = self.server.auth_audit
            # The existing bounded, single-slot metadata probe pins the live
            # catalog. Physical directory scanning is only for standalone WAL.
            metadata = self.server.metrics_metadata() if self.server.dataset else None
            body = self.server.metrics.render(self.server.snapshot, explorer.status() if explorer else None,
                                              audit.capacity_status() if audit else None, metadata,
                                              receipt_capacity=self.server.dataset_write_receipts and self.server.auth_policy is not None)
            self.reply(200, "text/plain; version=0.0.4", len(body), no_store=audit is not None or self.server.recorded_min_free_bytes is not None or (self.server.dataset_write_receipts and self.server.auth_policy is not None))
            self.wfile.write(body)
        except Problem as err:
            self.problem(err)

    def serve_graph_append(self):
        started, status, admitted = time.monotonic(), 500, False
        try:
            content = self.headers.get_all("Content-Type") or []
            if (len(content) != 1 or content[0].strip().lower() != "application/n-triples"
                    or self.headers.get_all("Content-Encoding")):
                raise Problem(415, "content_type", "expected unencoded application/n-triples")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(limit=GRAPH_APPEND_MAX_REQUEST_BYTES,
                                  deadline=started + self.server.timeout_ms / 1000, operation="graph append")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            deadline = started + self.server.timeout_ms / 1000
            job = self.server.submit_graph_append(self.append_graph_iri, body, deadline)
            admitted = False  # The worker owns this slot now.
            try:
                inserted = job.result(timeout=max(0, deadline - time.monotonic()))
            except TimeoutError:
                # A dispatched operation may already have published even
                # when the caller cannot receive its native acknowledgement.
                raise self.server.append_unknown() from None
            result = json.dumps({"inserted": inserted}).encode("ascii")
            status = 200
            self.reply(status, "application/json", len(result), no_store=True)
            self.wfile.write(result)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        except (BrokenPipeError, ConnectionResetError):
            # The caller disconnected; this cannot reverse a published commit.
            pass
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def serve_recorded_append(self):
        started, status, admitted, dispatched = time.monotonic(), 500, False, False
        deadline = started + self.server.timeout_ms / 1000
        try:
            ids = self.headers.get_all(WRITE_REQUEST_HEADER) or []
            versions = self.headers.get_all(WRITE_EXPECT_VERSION) or []
            if len(ids) != 1 or not WRITE_REQUEST_ID.fullmatch(ids[0]):
                raise Problem(400, "write_request_id", "expected one lowercase 32-hex write ID")
            if len(versions) != 1 or not _VERSION.fullmatch(versions[0]):
                raise Problem(400, "write_catalog_version", "expected one original catalog version")
            content = self.headers.get_all("Content-Type") or []
            if (len(content) != 1 or content[0].strip().lower() != "application/n-triples"
                    or self.headers.get_all("Content-Encoding")):
                raise Problem(415, "content_type", "expected unencoded application/n-triples")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(limit=GRAPH_APPEND_MAX_REQUEST_BYTES, deadline=deadline, operation="recorded graph append")
            if not body:
                raise Problem(400, "invalid_ground_batch", "expected a nonempty ground batch")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            job = self.server.submit_recorded_append(self.principal_id, self.append_graph_iri, body,
                                                     ids[0], versions[0], deadline)
            admitted = False
            dispatched = True
            try:
                doc = job.result(timeout=max(0, deadline - time.monotonic()))
            except TimeoutError:
                raise self.server.recorded_append_unknown(504) from None
            result = json.dumps(doc, separators=(",", ":"), ensure_ascii=True).encode("ascii")
            status = 200
            self.reply(status, "application/json", len(result), no_store=True)
            self.wfile.write(result)
        except Problem as err:
            if not dispatched and err.write_outcome is None:
                err.write_outcome = "not_committed"
            status = err.status
            self.close_connection = True
            self.problem(err, no_store=True)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def serve_bulk_export(self, parsed):
        started, status = time.monotonic(), 500
        deadline = started + self.server.timeout_ms / 1000
        admitted = slot = registered = headers_started = False
        control = CancellableRead()
        query_id = None
        self.close_connection = True
        try:
            if (self.server.bulk_export_limit is None or getattr(self, "role", None) not in ("read", "operator")
                    or parsed.scheme or parsed.netloc or parsed.fragment or "#" in self.path or parsed.path != bulk_export.ROUTE
                    or self.path.partition("?")[0] != bulk_export.ROUTE
                    or self.requestline.split()[1] != self.path):
                raise Problem(404, "not_found", "unknown endpoint")
            if (self.headers.get_all("Host") not in ([f"127.0.0.1:{self.server.server_port}"],
                                                      [f"localhost:{self.server.server_port}"])
                    or len(self.headers.get_all("Origin") or []) > 1):
                raise Problem(403, "host", "use the local service address")
            if self.headers.get_all("Content-Type") != ["application/sparql-query"]:
                raise Problem(415, "content_type", "expected application/sparql-query")
            if self.headers.get_all("Accept") != [bulk_export.MEDIA]:
                raise Problem(406, "accept", "bulk export requires text/tab-separated-values")
            if any(self.headers.get_all(name) for name in (
                    "Expect", "Transfer-Encoding", "Content-Encoding", "Range", "If-Range",
                    "If-Match", "If-None-Match", "If-Modified-Since", "If-Unmodified-Since",
                    WRITE_EXPECT_VERSION)):
                raise Problem(400, "export_parameters", "unexpected bulk export request header")
            versions = self.headers.get_all(GRAPH_STORE_VERSION_HEADER) or []
            if len(versions) != 1 or not _VERSION.fullmatch(versions[0]):
                raise Problem(400, "dataset_version", "bulk export requires one exact catalog version")
            version = versions[0]
            identifiers = self.headers.get_all("X-TripleBit-Query-ID") or []
            if len(identifiers) > 1 or identifiers and not QUERY_ID.fullmatch(identifiers[0]):
                raise Problem(400, "query_id", "expected at most one valid query identifier")
            query_id = identifiers[0] if identifiers else None
            graph = bulk_export.selector(parsed.query)
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            slot = self.server._bulk_export_slot.acquire(blocking=False)
            if not slot:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "another bulk export is active")
            body = self.read_body(limit=bulk_export.REQUEST_LIMIT, deadline=deadline, operation="bulk export query")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            bulk_export.remaining(deadline)
            if query_id is not None:
                with self.server._query_lock:
                    if query_id in self.server._queries:
                        raise Problem(409, "duplicate_query", "query identifier is already active")
                    self.server._queries[query_id] = control
                    registered = True
            with tempfile.TemporaryFile(mode="w+b", buffering=0) as output:
                job = self.server._engines.submit(
                    bulk_export.run, self.server.binary, self.server.snapshot, graph, version,
                    self.server.memory_mib, self.server.bulk_export_limit, body, output, deadline, control)
                size, digest = bulk_export.await_spool(job, self.connection, deadline, control)
                control.check()
                # Commit headers only for an exact, complete, successful
                # child spool. A cancellation after this point aborts the
                # transport instead of attempting a second HTTP response.
                previous = self.connection.gettimeout()
                try:
                    left = bulk_export.remaining(deadline)
                    self.connection.settimeout(min(left, previous) if previous is not None else left)
                    # Linearize commitment with operator cancel under the
                    # same lock, without holding it across socket I/O.
                    with control.lock:
                        if control.cancelled:
                            raise Problem(409, "query_cancelled", "query was cancelled")
                        bulk_export.remaining(deadline)
                        headers_started = True
                    status = 200
                    self.reply(status, bulk_export.MEDIA + "; charset=utf-8", size,
                               no_store=True, graph_version=version, bulk_sha256=digest)
                finally:
                    self.connection.settimeout(previous)
                bulk_export.send_spool(self, output, size, deadline, control)
        except bulk_export.PeerGone:
            status = 499  # local accounting only; no HTTP response
        except (Problem, bulk_export.ExportError) as error:
            status = error.status
            if not headers_started:
                bulk_export.best_effort_problem(self, Problem(error.status, error.code, str(error)), deadline)
        except (ConnectionError, TimeoutError, ssl.SSLError):
            status = 499
        except OSError as error:
            err = bulk_export.io_error(error)
            status = err.status
            if not headers_started:
                bulk_export.best_effort_problem(self, Problem(err.status, err.code, str(err)), deadline)
        finally:
            if registered:
                with self.server._query_lock:
                    del self.server._queries[query_id]
            if slot:
                self.server._bulk_export_slot.release()
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def serve_graph_query(self):
        started, status, admitted = time.monotonic(), 500, False
        try:
            if (len(self.headers.get_all("Content-Type") or []) != 1
                    or self.headers.get_content_type() != "application/sparql-query"):
                raise Problem(415, "content_type", "expected application/sparql-query")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(limit=GRAPH_QUERY_MAX_REQUEST_BYTES,
                                  deadline=started + self.server.timeout_ms / 1000, operation="graph query")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            media, result = self.server.query_named_graph(self.query_graph_iri, body, started)
            status = 200
            self.reply(status, media + "; charset=utf-8", len(result), no_store=True)
            self.wfile.write(result)
        except Problem as err:
            status = err.status
            self.problem(err)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def serve_graph_export(self):
        started, status, admitted = time.monotonic(), 500, False
        try:
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.server.export_named_graph(self.export_graph_iri, started)
            status = 200
            self.reply(status, "text/turtle; charset=utf-8", len(body), no_store=True)
            self.wfile.write(body)
        except Problem as err:
            status = err.status
            self.problem(err)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def do_HEAD(self):
        if self.graph_store_path(urlsplit(self.path).path):
            self.graph_request("head")
        else:
            self.problem(Problem(404, "not_found", "unknown endpoint"))

    def do_DELETE(self):
        if self.is_staged_transaction_route():
            self.staged_transaction_request()
            return
        if self.graph_store_path(urlsplit(self.path).path):
            self.graph_request("delete")
            return
        try:
            self.check_origin()
            prefix = "/v1/queries/"
            ident = self.path.removeprefix(prefix)
            if not self.path.startswith(prefix) or not QUERY_ID.fullmatch(ident):
                raise Problem(404, "not_found", "unknown endpoint")
            self.server.cancel(ident)
            self.reply(204, None, 0)
        except Problem as err:
            self.problem(err)

    def update_preview_request(self, parsed):
        started, status, admitted, inspecting = time.monotonic(), 500, False, False
        try:
            self.check_origin()
            if self.server.dataset_update_preview_address_space_mib is None:
                raise Problem(404, "not_found", "unknown endpoint")
            if self.role != "operator":
                raise Problem(403, "forbidden", "an operator credential is required")
            if self.headers.get_all(WRITE_EXPECT_VERSION) or self.headers.get_all("Expect"):
                raise Problem(400, "update_preview_parameters", "use only the preview version parameter")
            args, version, data, shapes = update_preview_args(parsed.query)
            if self.headers.get_content_type() != "application/sparql-update":
                raise Problem(415, "content_type", "expected application/sparql-update")
            if self.headers.get_content_charset() not in (None, "utf-8", "utf8"):
                raise Problem(400, "encoding", "expected UTF-8")
            inspecting = self.server._verification_lock.acquire(blocking=False)
            if not inspecting:
                raise Problem(503, "busy", "another bounded inspection is active")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(deadline=started + self.server.timeout_ms / 1000, operation="update preview")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            args.extend(("--address-space-mib", str(self.server.dataset_update_preview_address_space_mib)))
            output, code = self.server._managed_read("dataset-update", args, started, self.server.with_service_base(body))
            try:
                result = decode_update_preview(output, version=version, data_graph=data, shapes_graph=shapes, exit_code=code)
            except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                raise Problem(500, "engine_error", "invalid update preview result") from None
            body = json.dumps(result, separators=(",", ":")).encode("utf-8")
            status = 200
            self.reply(status, "application/json", len(body), no_store=True)
            self.wfile.write(body)
        except Problem as err:
            status = err.status
            self.close_connection = True
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            if inspecting:
                self.server._verification_lock.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def guarded_write_request(self, parsed):
        started, status = time.monotonic(), 500
        deadline = started + self.server.timeout_ms / 1000
        admitted = writer = inspecting = locked = False
        try:
            self.check_origin()
            if self.server.dataset_guarded_write_address_space_mib is None:
                raise Problem(404, "not_found", "unknown endpoint")
            # The exact local origin-form route admits only two selectors.
            if (self.path != self.requestline.split()[1] or parsed.fragment
                    or not self.path.startswith(GUARDED_WRITE_ROUTE + "?")
                    or self.headers.get_all("Expect")):
                raise Problem(400, "guarded_write_target", "use the exact guarded recorded SPARQL endpoint")
            ids = self.headers.get_all(WRITE_REQUEST_HEADER) or []
            versions = self.headers.get_all(WRITE_EXPECT_VERSION) or []
            if len(ids) != 1 or not WRITE_REQUEST_ID.fullmatch(ids[0]):
                raise Problem(400, "write_request_id", "expected one lowercase 32-hex write ID")
            if len(versions) != 1 or not _VERSION.fullmatch(versions[0]):
                raise Problem(400, "write_catalog_version", "expected one original catalog version")
            _, data, shapes, query_version = shacl_validate_args(parsed.query)
            if query_version is not None:
                raise Problem(400, "guarded_write_parameters", "supply the original version only in the write header")
            if (len(self.headers.get_all("Content-Type") or []) != 1
                    or self.headers.get_content_type() != "application/sparql-update"):
                raise Problem(415, "content_type", "expected application/sparql-update")
            if self.headers.get_content_charset() not in (None, "utf-8", "utf8"):
                raise Problem(400, "encoding", "expected UTF-8")
            self.require_write()
            # A single eager guarded write shares the inspection cap with
            # previews and verification. Existing writer admission and the
            # service writer lock still coordinate it with ordinary writes.
            inspecting = self.server._verification_lock.acquire(blocking=False)
            if not inspecting:
                raise Problem(503, "busy", "another bounded inspection or guarded write is active")
            writer = self.server.admit_writer()
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(deadline=deadline, operation="guarded write")
            if not body:
                raise Problem(400, "invalid_sparql", "expected a nonempty guarded update")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not self.server._writers.acquire(timeout=remaining):
                raise Problem(504, "write_admission_timeout", "write did not start before its admission deadline",
                              write_outcome="not_committed")
            locked = True
            try:
                doc = run_guarded_write(self.server.binary, self.server.snapshot, body, deadline,
                    request_id=ids[0], version=versions[0], data_graph=data, shapes_graph=shapes,
                    address_space_mib=self.server.dataset_guarded_write_address_space_mib,
                    minimum_available_bytes=self.server.recorded_min_free_bytes)
            except GuardedWriteStale:
                raise Problem(409, "stale_write_catalog", "fresh attempt refused at the original catalog version; inspect receipt",
                              write_outcome="not_committed") from None
            except GuardedWriteStorageRefused as refusal:
                self.server.metrics.recorded_storage_refusal(refusal.reason)
                if refusal.reason == "reserve":
                    raise Problem(507, "storage_reserve", "recorded write refused before application: storage reserve reached",
                                  write_outcome="not_committed") from None
                raise Problem(503, "storage_probe_unavailable", "recorded write refused before application: capacity unavailable",
                              write_outcome="not_committed") from None
            except GuardedWriteDeadline:
                raise Problem(504, "guarded_write_timeout", "guarded write outcome unknown; inspect receipt",
                              write_outcome="unknown") from None
            except (GuardedWriteUnknown, ValueError):
                raise Problem(500, "guarded_write_unknown", "guarded write outcome unknown; inspect receipt",
                              write_outcome="unknown") from None
            try:
                payload = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                if len(payload) > SHACL_REPORT_MAX_BYTES:
                    raise ValueError("guarded response exceeds configured limit")
            except (ValueError, TypeError, MemoryError, RecursionError):
                raise Problem(500, "guarded_write_unknown", "guarded write outcome unknown; inspect receipt",
                              write_outcome="unknown") from None
            status = 200
            self.reply(status, "application/json", len(payload), no_store=True)
            self.wfile.write(payload)
        except Problem as err:
            status = err.status
            self.close_connection = True
            self.problem(err, no_store=True)
        finally:
            if locked:
                self.server._writers.release()
            if admitted:
                self.server.admission.release()
            if writer:
                self.server.release_writer()
            if inspecting:
                self.server._verification_lock.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def explain_request(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            if not self.server.dataset:
                raise Problem(404, "not_found", "unknown endpoint")
            if parsed.query:
                raise Problem(400, "protocol_parameters", "pass the query only in the request body")
            if self.headers.get_content_type() != "application/sparql-query":
                raise Problem(415, "content_type", "expected application/sparql-query")
            if self.headers.get_content_charset() not in (None, "utf-8", "utf8"):
                raise Problem(400, "encoding", "expected UTF-8")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(deadline=started + self.server.timeout_ms / 1000, operation="explain request")
            try:
                body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            output = self.server.explain_query(body, started)
            status = 200
            self.reply(status, "text/plain; charset=utf-8", len(output), no_store=True)
            self.wfile.write(output)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def evidence_request(self, parsed):
        started, status, admitted = time.monotonic(), 500, False
        try:
            self.check_origin()
            if not self.server.evidence_indexes:
                raise Problem(404, "not_found", "unknown endpoint")
            if parsed.query:
                raise Problem(400, "evidence_request", "pass evidence parameters only in the request body")
            if self.headers.get_content_type() != "application/json":
                raise Problem(415, "content_type", "expected application/json")
            if self.headers.get_content_charset() not in (None, "utf-8", "utf8"):
                raise Problem(400, "encoding", "expected UTF-8")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            deadline = started + self.server.timeout_ms / 1000
            body = self.read_body(EVIDENCE_REQUEST_BYTES, deadline, operation="evidence request")
            output = self.server.retrieve(body, started, self.headers.get("X-TripleBit-Query-ID"))
            status = 200
            self.reply(status, "application/json", len(output), no_store=True)
            self.wfile.write(output)
        except Problem as err:
            status = err.status
            self.problem(err, no_store=True)
        finally:
            if admitted:
                self.server.admission.release()
            self.server.metrics.record(time.monotonic() - started, status)

    def do_POST(self):
        if self.is_staged_transaction_route():
            self.staged_transaction_request()
            return
        if self.append_graph_iri is not None:
            if self.server.dataset_recorded_append_address_space_mib is not None:
                self.serve_recorded_append()
            else:
                self.serve_graph_append()
            return
        if self.query_graph_iri is not None:
            self.serve_graph_query()
            return
        parsed = urlsplit(self.path)
        if parsed.path == bulk_export.ROUTE:
            self.serve_bulk_export(parsed)
            return
        if parsed.path == "/v1/retrieve":
            self.evidence_request(parsed)
            return
        if parsed.path == "/v1/explain":
            self.explain_request(parsed)
            return
        if parsed.path == UPDATE_PREVIEW_ROUTE:
            self.update_preview_request(parsed)
            return
        if parsed.path == GUARDED_WRITE_ROUTE:
            self.guarded_write_request(parsed)
            return
        if self.graph_store_path(parsed.path):
            self.graph_request("post")
            return
        started = time.monotonic()
        status = 500
        admitted = writer = False
        request_ids = self.headers.get_all(WRITE_REQUEST_HEADER) or []
        request_id = write_version = None
        fenced = parsed.path == FENCED_WRITE_ROUTE
        try:
            self.check_origin()
            if parsed.path != "/v1/sparql" and not fenced:
                raise Problem(404, "not_found", "unknown endpoint")
            versions = self.headers.get_all(WRITE_EXPECT_VERSION) or []
            if fenced:
                if not self.server.dataset_write_receipts:
                    raise Problem(404, "not_found", "unknown endpoint")
                if self.path != FENCED_WRITE_ROUTE or self.requestline.split()[1] != FENCED_WRITE_ROUTE:
                    raise Problem(400, "fenced_write_target", "use the exact recorded SPARQL endpoint")
                if len(versions) != 1 or not _VERSION.fullmatch(versions[0]):
                    raise Problem(400, "write_catalog_version", "expected one original catalog version")
                if not request_ids:
                    raise Problem(400, "write_request_id", "fenced writes require a write ID")
                write_version = versions[0]
            elif versions:
                raise Problem(400, "fenced_write_target", "use the recorded SPARQL endpoint for versioned writes")
            operations, selectors, using = parse_protocol_parameters(parsed.query)
            if operations:
                raise Problem(400, "protocol_parameters", "POST operation must be in the request body")
            media = self.headers.get_content_type()
            form = media == "application/x-www-form-urlencoded"
            if media not in ("application/sparql-query", "application/sparql-update") and not form:
                raise Problem(415, "content_type", "expected a SPARQL query or update media type")
            charset = self.headers.get_content_charset()
            if charset not in (None, "utf-8", "utf8"):
                raise Problem(400, "encoding", "expected UTF-8")
            update = None if form else media == "application/sparql-update"
            if using and not update:
                raise Problem(400, "unsupported_dataset", "USING selectors must accompany a direct update or be in its form body")
            if request_ids:
                if not self.server.dataset_write_receipts:
                    raise Problem(400, "write_receipts_disabled", "write receipts are not enabled")
                if update is not True or selectors or using or form:
                    raise Problem(400, "write_request_id", "write ID requires a direct update without protocol selectors")
                if len(request_ids) != 1 or not WRITE_REQUEST_ID.fullmatch(request_ids[0]):
                    raise Problem(400, "write_request_id", "expected one lowercase 32-hex write ID")
                request_id = request_ids[0]
            if update:
                if selectors or (using and not self.server.dataset):
                    raise Problem(400, "unsupported_dataset", "updates use USING selectors on a managed dataset only")
                selectors = using
                self.require_write()
                writer = self.server.admit_writer()
            elif update is False:
                self.audit_authorization("read", "allow", "authorized")
            admitted = self.server.admission.acquire(blocking=False)
            if not admitted:
                self.server.metrics.reject_connection()
                raise Problem(503, "busy", "service queue is full")
            body = self.read_body(deadline=started + self.server.timeout_ms / 1000, operation="SPARQL request")
            try:
                text = body.decode("utf-8")
            except UnicodeDecodeError:
                raise Problem(400, "encoding", "expected UTF-8") from None
            if form:
                operations, body_selectors, body_using = parse_protocol_parameters(text)
                if len(operations) != 1 or not operations[0][1]:
                    raise Problem(400, "protocol_parameters", "expected exactly one query or update parameter")
                update = operations[0][0] == "update"
                if update:
                    if selectors or body_selectors or (body_using and not self.server.dataset):
                        raise Problem(400, "unsupported_dataset", "updates use USING selectors on a managed dataset only")
                    selectors = body_using
                    self.require_write()
                    writer = self.server.admit_writer()
                else:
                    if body_using:
                        raise Problem(400, "unsupported_dataset", "USING selectors require a SPARQL update")
                    # Accept URL-only graph selectors for clients following
                    # the W3C query_post_form fixture. Never silently merge
                    # two sources (which could broaden the selected dataset).
                    if selectors and body_selectors:
                        raise Problem(400, "protocol_parameters", "put all graph selectors in the URL or the form body")
                    selectors = selectors or body_selectors
                    self.audit_authorization("read", "allow", "authorized")
                body = operations[0][1].encode("utf-8")
            if fenced:
                status = self.sparql_execute(update, body, selectors, request_id=request_id, write_version=write_version)
            elif request_id is not None:
                status = self.sparql_execute(update, body, selectors, request_id=request_id)
            else:
                status = self.sparql_execute(update, body, selectors)
        except Problem as err:
            status = err.status
            # A refused form update may have reserved a general slot
            # before parsing revealed that the write queue is full.
            # Release completed/rejected work before the response becomes visible.
            if admitted:
                self.server.admission.release()
                admitted = False
            if writer:
                self.server.release_writer()
                writer = False
            self.problem(err, no_store=fenced or bool(request_ids))
        finally:
            if admitted:
                self.server.admission.release()
            if writer:
                self.server.release_writer()
            self.server.metrics.record(time.monotonic() - started, status)

    def do_PUT(self):
        self.graph_request("put")


def require_receipt_headroom(binary, dataset, minimum=None, expected_version=None):
    """Check the native catalog before opening the listener; do not reserve slots."""
    unavailable = ("cannot verify recorded-write catalog at startup" if expected_version is not None
                   else "cannot verify write receipt headroom at startup")
    try:
        result = subprocess.run([binary, "dataset-write-receipts", dataset], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=READINESS_TIMEOUT_SECONDS)
        usage = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:
        raise ValueError(unavailable) from error
    if not isinstance(usage, dict) or type(usage.get("remaining")) is not int or usage["remaining"] < 0:
        raise ValueError(unavailable)
    if expected_version is not None:
        version = usage.get("version")
        if not isinstance(version, str) or not _VERSION.fullmatch(version):
            raise ValueError(unavailable)
        if version != expected_version:
            raise ValueError("recorded-write catalog version does not match the expected startup version")
    remaining = usage["remaining"]
    if minimum is not None and remaining < minimum:
        raise ValueError(f"insufficient write receipt headroom at startup: {remaining} available, {minimum} required")


def serve_cli(server):
    """Gracefully stop the CLI listener on SIGTERM and drain admitted work.

    The main-thread signal handler only records the stop request; another
    thread owns the ordinary persistent-selector accept loop. Therefore the
    main thread can use BaseServer.shutdown() without deadlocking or adding
    a new selector per accepted connection. Existing server_close retains
    ownership of admitted work and native subprocess cleanup.
    """
    def stop(_signum, _frame):
        server._stop_accepting = True

    finished = Event()
    failures = []

    def accept_connections():
        try:
            server.serve_forever(poll_interval=0.1)
        except BaseException as error:
            failures.append(error)
        finally:
            finished.set()

    previous = signal.signal(signal.SIGTERM, stop)
    try:
        with server:
            acceptor = Thread(target=accept_connections, name="triplebit-accept")
            acceptor.start()
            try:
                if not server._stop_accepting:
                    print(f"{server.scheme}://127.0.0.1:{server.server_port}", flush=True)
                while not server._stop_accepting and not finished.wait(0.1):
                    pass
            finally:
                # BaseServer.shutdown must be called from a different thread
                # while serve_forever is active; it also returns after normal
                # or exceptional completion of that loop.
                server.shutdown()
                acceptor.join()
            if failures:
                raise failures[0]
    finally:
        signal.signal(signal.SIGTERM, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("--binary", default=shutil.which("triplebit") or "triplebit")
    parser.add_argument("--port", type=int, default=7878)
    parser.add_argument("--allow-update", action="store_true")
    parser.add_argument("--dataset-write-receipts", action="store_true",
                        help="enable recorded SPARQL updates with --dataset-coordinate-writes")
    parser.add_argument("--dataset-staged-transactions", action="store_true",
                        help="opt in to bounded owner-scoped staged recorded SPARQL update sessions")
    parser.add_argument("--recorded-write-execution-timeout-ms", type=int, metavar="N",
                        help="opt in to a dedicated recorded-write child deadline after dispatch (100..600000 ms)")
    parser.add_argument("--recorded-min-free-bytes", type=int, metavar="N",
                        help="refuse fresh recorded writes below N service-available bytes; exact receipt replay still works")
    parser.add_argument("--recorded-receipt-warning-slots", type=int, metavar="N",
                        help="operator metrics warning at or below N observed free receipt slots (1..4096); advisory only")
    parser.add_argument("--recorded-cold-warning-segments", type=int, metavar="N",
                        help="operator metadata warning at or below N free cold segment references (1..64); advisory only")
    parser.add_argument("--require-receipt-headroom", type=int, metavar="N",
                        help="refuse to start a recorded-write service unless N receipt slots are free")
    parser.add_argument("--expect-startup-version", metavar="TOKEN",
                        help="refuse to start recorded writes unless the native catalog matches TOKEN")
    parser.add_argument("--tls-certificate", type=Path, metavar="PEM",
                        help="opt in to authenticated local HTTPS; requires a private key and --auth-config")
    parser.add_argument("--tls-private-key", type=Path, metavar="PEM",
                        help="service-owned owner-only unencrypted PEM TLS key")
    parser.add_argument("--auth-config", type=Path, metavar="FILE",
                        help="require API credentials from an owner-only role and digest file")
    parser.add_argument("--auth-audit-log", type=Path, metavar="NEW_FILE",
                        help="sync authorization decisions to a new owner-only local file; requires --auth-config")
    parser.add_argument("--auth-audit-max-bytes", type=int, metavar="N",
                        help="fail closed before the audit would exceed N bytes; requires --auth-audit-log")
    parser.add_argument("--auth-audit-max-segments", type=int, metavar="N",
                        help="opt in to bounded audit rollover (2..64 segments); requires --auth-audit-max-bytes")
    parser.add_argument("--service-base", metavar="IRI",
                        help="optional HTTP(S) base for relative SPARQL IRIs; never fetched")
    parser.add_argument("--memory-mib", type=int, default=64)
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--request-header-timeout-ms", type=int, default=10000,
                        help="absolute request-line and header admission deadline (100..60000 ms)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--queue-size", type=int, default=16)
    parser.add_argument("--dataset", action="store_true", help="open a managed dataset catalog")
    parser.add_argument("--dataset-verify-address-space-mib", type=int, metavar="N",
                        help="opt in to one bounded Linux operator verification at a time (32..4096 MiB)")
    parser.add_argument("--dataset-update-preview-address-space-mib", type=int, metavar="N",
                        help="opt in to one bounded Linux operator update preview at a time (32..4096 MiB)")
    parser.add_argument("--dataset-guarded-write-address-space-mib", type=int, metavar="N",
                        help="opt in to authenticated bounded Linux guarded recorded writes (32..4096 MiB)")
    parser.add_argument("--dataset-recorded-append-address-space-mib", type=int, metavar="N",
                        help="opt in to recorded-only version-5 graph append on Linux (32..4096 MiB)")
    parser.add_argument("--recorded-append-min-free-bytes", type=int, metavar="N",
                        help="fresh recorded graph append free-space reserve (bytes)")
    parser.add_argument("--dataset-direct-graph-store", action="store_true",
                        help="opt in to canonical numeric-loopback direct named graph URLs")
    parser.add_argument("--dataset-disk-reads", action="store_true",
                        help="for --dataset, apply --memory-mib separately to each disk-indexed graph")
    parser.add_argument("--dataset-scope-default-reads", action="store_true",
                        help="open only the default graph for eligible simple SELECT/ASK with --dataset-disk-reads")
    parser.add_argument("--dataset-scope-named-reads", action="store_true",
                        help="open only required constant graphs for eligible basic SELECT/ASK with --dataset-disk-reads")
    parser.add_argument("--dataset-reuse-default-reads", action="store_true",
                        help="opt in to verified replay reuse for scoped default graph disk reads")
    parser.add_argument("--dataset-reuse-named-reads", action="store_true",
                        help="opt in to verified replay reuse for one constant named graph disk read")
    parser.add_argument("--fixed-catalog-version", metavar="TOKEN",
                        help="only serve local managed disk SELECT/ASK at this exact read-only version")
    parser.add_argument("--fixed-catalog-readiness", action="store_true",
                        help="enable an exact-version /v1/ready in fixed-catalog mode")
    parser.add_argument("--dataset-bulk-export-mib", type=int, metavar="N",
                        help="opt in to one authenticated managed disk TSV export, 1..64 MiB maximum")
    parser.add_argument("--dataset-personalized-rank", action="store_true",
                        help="opt in to authenticated bounded local IRI ranking on managed disk reads")
    parser.add_argument("--dataset-bounded-data-writes", action="store_true",
                        help="opt in to bounded disk views for simple single-graph DATA writes")
    parser.add_argument("--dataset-coordinate-writes", action="store_true",
                        help="opt in to serializing managed SPARQL writes across local service processes")
    parser.add_argument("--dataset-auto-wal-compact-segments", type=int, metavar="N",
                        help="opt in to yielding background WAL compaction at N segments per graph")
    parser.add_argument("--dataset-auto-wal-compact-interval-ms", type=int, metavar="MS",
                        help="delay between maintenance passes (default 5000)")
    parser.add_argument("--dataset-auto-wal-compact-timeout-ms", type=int, metavar="MS",
                        help="native per-pass time budget (default 30000)")
    parser.add_argument("--dataset-auto-wal-publication-retry-ms", type=int, metavar="MS",
                        help="optional bounded nonblocking WAL publication retries (1..1000 ms)")
    parser.add_argument("--dataset-auto-wal-max-graphs-per-pass", type=int, metavar="N",
                        help="optional deepest-first WAL graph cap per maintenance pass (1..32)")
    parser.add_argument("--dataset-auto-wal-allow-budget-skip", action="store_true",
                        help="opt in to skipping capped-pass graphs exceeding the remaining net WAL byte budget")
    parser.add_argument("--dataset-auto-wal-rotate-graphs", action="store_true",
                        help="opt in to rotating canonical graph windows instead of deepest-first graph selection")
    parser.add_argument("--evidence-index", action="append", nargs=3, default=[],
                        metavar=("GRAPH", "TEXT_INDEX", "VECTOR_INDEX"),
                        help="register a graph (or - for default) for read-only evidence lookup")
    parser.add_argument("--evidence-filter", action="append", nargs=3, default=[],
                        metavar=("GRAPH", "NAME", "SELECT_FILE"),
                        help="register a server-owned read-only filter alias for a configured graph")
    parser.add_argument("--memory-explorer", help="optional path to the experimental resident helper")
    parser.add_argument("--memory-explorer-predicate", metavar="IRI", action="append",
                        help="repeat for an exact set of 1 to 8 predicates for resident shortest paths")
    parser.add_argument("--memory-explorer-graph", metavar="IRI",
                        help="index this named graph instead of the default graph")
    parser.add_argument("--memory-explorer-mib", type=int, default=256,
                        help="index allocation budget; total helper RSS can exceed this")
    args = parser.parse_args()
    if not 100 <= args.request_header_timeout_ms <= 60000:
        parser.error("--request-header-timeout-ms must be in 100..60000")
    if args.dataset_direct_graph_store and not args.dataset:
        parser.error("--dataset-direct-graph-store requires --dataset")
    if args.dataset_disk_reads and not args.dataset:
        parser.error("--dataset-disk-reads requires --dataset")
    if args.fixed_catalog_readiness and args.fixed_catalog_version is None:
        parser.error("--fixed-catalog-readiness requires --fixed-catalog-version")
    if args.dataset_bounded_data_writes and not (args.dataset and args.allow_update):
        parser.error("--dataset-bounded-data-writes requires --dataset and --allow-update")
    if args.dataset_coordinate_writes and not (args.dataset and args.allow_update):
        parser.error("--dataset-coordinate-writes requires --dataset and --allow-update")
    if args.dataset_write_receipts and (not args.dataset_coordinate_writes or args.fixed_catalog_version is not None):
        parser.error("--dataset-write-receipts requires coordinated managed updates")
    if args.recorded_write_execution_timeout_ms is not None and (
            not args.dataset_write_receipts or not 100 <= args.recorded_write_execution_timeout_ms <= 600000):
        parser.error("--recorded-write-execution-timeout-ms requires --dataset-write-receipts and 100..600000")
    if args.recorded_min_free_bytes is not None:
        if not args.dataset_write_receipts or not 1 <= args.recorded_min_free_bytes <= 2**63 - 1:
            parser.error("--recorded-min-free-bytes requires --dataset-write-receipts and 1..9223372036854775807 bytes")
    if args.recorded_receipt_warning_slots is not None:
        if (not args.dataset_write_receipts or args.auth_config is None or not 1 <= args.recorded_receipt_warning_slots <= 4096):
            parser.error("--recorded-receipt-warning-slots requires authenticated --dataset-write-receipts and 1..4096 slots")
    if args.recorded_cold_warning_segments is not None:
        if (not args.dataset_write_receipts or args.auth_config is None or not 1 <= args.recorded_cold_warning_segments <= 64):
            parser.error("--recorded-cold-warning-segments requires authenticated --dataset-write-receipts and 1..64 segments")
    if args.require_receipt_headroom is not None:
        if not args.dataset_write_receipts:
            parser.error("--require-receipt-headroom requires --dataset-write-receipts")
        if args.require_receipt_headroom < 0:
            parser.error("--require-receipt-headroom must be nonnegative")
    if args.expect_startup_version is not None:
        if not args.dataset_write_receipts:
            parser.error("--expect-startup-version requires --dataset-write-receipts")
        if not _VERSION.fullmatch(args.expect_startup_version):
            parser.error("invalid startup catalog version")
    if args.auth_audit_log is not None and args.auth_config is None:
        parser.error("--auth-audit-log requires --auth-config")
    if args.auth_audit_max_bytes is not None:
        if args.auth_audit_log is None:
            parser.error("--auth-audit-max-bytes requires --auth-audit-log")
        if not 1 <= args.auth_audit_max_bytes <= 2**63 - 1:
            parser.error("--auth-audit-max-bytes must be in 1..9223372036854775807")
    if args.auth_audit_max_segments is not None:
        if (args.auth_audit_max_bytes is None or not 2 <= args.auth_audit_max_segments <= 64
                or args.auth_audit_max_segments * args.auth_audit_max_bytes > 2**63 - 1):
            parser.error("--auth-audit-max-segments requires a byte cap and 2..64 segments within the cumulative limit")
    with ExitStack() as resources:
        try:
            service_base_prologue(args.service_base)
            policy = AuthPolicy.load(args.auth_config) if args.auth_config is not None else None
            tls_context = local_tls_context(args.tls_certificate, args.tls_private_key,
                                            authenticated=policy is not None,
                                            direct_graph_store=args.dataset_direct_graph_store)
            validate_default_read_scope(args.dataset_scope_default_reads, dataset=args.dataset,
                                        disk=args.dataset_disk_reads, auth_policy=policy)
            validate_named_read_scope(args.dataset_scope_named_reads, dataset=args.dataset,
                                      disk=args.dataset_disk_reads, auth_policy=policy)
            check_graph_scoped_profile(policy, dataset=args.dataset, updates=args.allow_update,
                                       other_features=bool(args.service_base or args.evidence_index
                                                           or args.evidence_filter or args.memory_explorer
                                                           or args.dataset_direct_graph_store),
                                       bounded_data_writes=args.dataset_bounded_data_writes)
            validate_fixed_catalog_mode(args.fixed_catalog_version, dataset=args.dataset,
                                        disk=args.dataset_disk_reads, updates=args.allow_update,
                                        other_features=(args.evidence_index or args.evidence_filter or
                                                        args.memory_explorer or args.memory_explorer_predicate or
                                                        args.memory_explorer_graph or args.dataset_bounded_data_writes
                                                        or args.dataset_direct_graph_store),
                                        graph_scoped=bool(policy is not None and policy.graph_scoped))
            if args.dataset_coordinate_writes and policy is not None and policy.graph_scoped:
                parser.error("--dataset-coordinate-writes does not support graph-scoped credentials")
            validate_wal_maintenance(args.dataset_auto_wal_compact_segments,
                                     args.dataset_auto_wal_compact_interval_ms,
                                     args.dataset_auto_wal_compact_timeout_ms,
                                     dataset=args.dataset, updates=args.allow_update,
                                     coordinated=args.dataset_coordinate_writes,
                                     graph_scoped=bool(policy is not None and policy.graph_scoped),
                                     resident=bool(args.memory_explorer),
                                     publication_retry_ms=args.dataset_auto_wal_publication_retry_ms,
                                     max_graphs_per_pass=args.dataset_auto_wal_max_graphs_per_pass,
                                     allow_budget_skip=args.dataset_auto_wal_allow_budget_skip,
                                     rotate_graphs=args.dataset_auto_wal_rotate_graphs)
            if policy is not None and policy.graph_append_only and args.auth_audit_log is None:
                parser.error("graph append credentials require --auth-audit-log")
            if args.require_receipt_headroom is not None or args.expect_startup_version is not None:
                require_receipt_headroom(args.binary, args.snapshot, args.require_receipt_headroom,
                                         args.expect_startup_version)
            audit = (resources.enter_context(AuthorizationAudit(args.auth_audit_log, version=policy.audit_version,
                                                                  max_bytes=args.auth_audit_max_bytes,
                                                                  max_segments=args.auth_audit_max_segments))
                     if args.auth_audit_log is not None else None)
        except ValueError as error:
            parser.error(str(error))
        try:
            endpoint = Endpoint(args.binary, args.snapshot, args.port, args.allow_update, args.memory_mib,
                                args.timeout_ms, args.workers, args.queue_size, args.dataset, args.dataset_disk_reads,
                                args.evidence_index, args.evidence_filter, args.memory_explorer,
                                args.memory_explorer_predicate, args.memory_explorer_mib,
                                args.memory_explorer_graph, service_base=args.service_base, auth_policy=policy,
                                auth_audit=audit, dataset_bounded_data_writes=args.dataset_bounded_data_writes,
                                fixed_catalog_version=args.fixed_catalog_version,
                                fixed_catalog_readiness=args.fixed_catalog_readiness,
                                dataset_coordinate_writes=args.dataset_coordinate_writes,
                                dataset_scope_default_reads=args.dataset_scope_default_reads,
                                dataset_scope_named_reads=args.dataset_scope_named_reads,
                                dataset_reuse_default_reads=args.dataset_reuse_default_reads,
                                dataset_reuse_named_reads=args.dataset_reuse_named_reads,
                                dataset_write_receipts=args.dataset_write_receipts,
                                dataset_staged_transactions=args.dataset_staged_transactions,
                                dataset_auto_wal_compact_segments=args.dataset_auto_wal_compact_segments,
                                dataset_auto_wal_compact_interval_ms=args.dataset_auto_wal_compact_interval_ms,
                                dataset_auto_wal_compact_timeout_ms=args.dataset_auto_wal_compact_timeout_ms,
                                dataset_auto_wal_publication_retry_ms=args.dataset_auto_wal_publication_retry_ms,
                                dataset_auto_wal_max_graphs_per_pass=args.dataset_auto_wal_max_graphs_per_pass,
                                dataset_auto_wal_allow_budget_skip=args.dataset_auto_wal_allow_budget_skip,
                                dataset_auto_wal_rotate_graphs=args.dataset_auto_wal_rotate_graphs,
                                dataset_direct_graph_store=args.dataset_direct_graph_store,
                                request_header_timeout_ms=args.request_header_timeout_ms,
                                dataset_verify_address_space_mib=args.dataset_verify_address_space_mib,
                                dataset_update_preview_address_space_mib=args.dataset_update_preview_address_space_mib,
                                dataset_guarded_write_address_space_mib=args.dataset_guarded_write_address_space_mib,
                                dataset_recorded_append_address_space_mib=args.dataset_recorded_append_address_space_mib,
                                recorded_append_min_free_bytes=args.recorded_append_min_free_bytes,
                                recorded_min_free_bytes=args.recorded_min_free_bytes,
                                recorded_write_execution_timeout_ms=args.recorded_write_execution_timeout_ms,
                                recorded_receipt_warning_slots=args.recorded_receipt_warning_slots,
                                recorded_cold_warning_segments=args.recorded_cold_warning_segments,
                                dataset_personalized_rank=args.dataset_personalized_rank,
                                dataset_bulk_export_mib=args.dataset_bulk_export_mib,
                                tls_context=tls_context)
        except ValueError as error:
            if (args.fixed_catalog_version is None and args.dataset_auto_wal_compact_segments is None
                    and args.dataset_verify_address_space_mib is None and args.dataset_update_preview_address_space_mib is None
                    and args.dataset_guarded_write_address_space_mib is None
                    and args.dataset_recorded_append_address_space_mib is None
                    and not args.dataset_staged_transactions and not args.dataset_personalized_rank
                    and args.dataset_bulk_export_mib is None
                    and args.recorded_append_min_free_bytes is None
                    and args.recorded_min_free_bytes is None
                    and args.recorded_write_execution_timeout_ms is None
                    and args.recorded_receipt_warning_slots is None and args.recorded_cold_warning_segments is None):
                raise
            parser.error(str(error))
        serve_cli(endpoint)


if __name__ == "__main__":
    main()
