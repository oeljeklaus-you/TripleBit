"""Synchronous client for the TripleBit v1 HTTP service."""
from collections.abc import Sequence
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPSConnection, HTTPException, IncompleteRead
from itertools import islice
import json
import re
import ssl
from typing import TYPE_CHECKING
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener, urlopen
from urllib.parse import quote, urlencode


from .auth import valid_api_token, valid_export_graph_iri
from .verified_bulk_export import VerifiedBulkExport, export_query as _bulk_export_query, _Failure as _BulkExportFailure
from .evidence import EvidenceResult, decode_evidence
from .neighborhood import NeighborhoodResult, VERSION_TOKEN, decode_neighborhood, resource
from .shortest_path import ShortestPathResult, decode_shortest_path
from .personalized_rank import (PersonalizedRankResult, RANK_ROUTE, RANK_MAX_RESULT_BYTES,
                                rank_request, decode_rank)
from .shacl import ShaclReport, SHACL_REPORT_MAX_BYTES, decode_shacl_report
from .update_preview import UpdatePreview, UpdatePreviewRejection, decode_preview_response
from .verification import DatasetVerification, parse_verification_receipt
from .receipt_preflight import ReceiptPreflight, parse_receipt_preflight
from .receipt_segment_status import ReceiptSegmentStatus, parse_receipt_segment_status
from .active_receipts import ACTIVE_RECEIPT_PAGE_MAX_BYTES, parse_active_receipts
from .graph_info import GraphInfo, parse_graph_info
from .subclass_membership import (SubclassMembership, DomainRangeMembership, SubpropertyMembership, EquivalentClassMembership, MEMBERSHIP_MAX_BYTES, membership_graph, parse_subclass_membership, parse_domain_range_membership, parse_subproperty_membership, parse_equivalent_class_membership)

if TYPE_CHECKING:
    from .staged_client import StagedUpdatePlan, StagedTransaction

_AUTH_ORIGIN = re.compile(r"(http://127[.]0[.]0[.]1:([1-9][0-9]{0,4}))/?")
_AUTH_TLS_ORIGIN = re.compile(r"(https://127[.]0[.]0[.]1:([1-9][0-9]{0,4}))/?")
_CATALOG_MAX_BYTES = 1024 * 1024
_READINESS_MAX_BYTES = 8192
_NOT_READY_REASONS = frozenset({
    "stale_dataset", "metadata_unavailable", "probe_busy", "probe_timeout", "probe_failed",
})
_GRAPH_STORE_MAX_BYTES = 16 * 1024 * 1024
_GRAPH_CREATE_MAX_BYTES = 1024 * 1024
_GRAPH_CREATE_MEDIA = frozenset({"application/n-triples", "text/turtle",
                                 "application/rdf+xml", "application/ld+json"})
_GENERATED_GRAPH_IRI = re.compile(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
# Only these documented pre-publication errors establish rejection; even
# a syntactically valid unrecognized error may be a lost commit acknowledgment.
_GRAPH_CREATE_REJECTIONS = frozenset({
    (400, "invalid_rdf"), (400, "encoding"), (400, "truncated"),
    (400, "invalid_sparql"), (400, "graph_target"), (400, "graph_version"),
    (401, "unauthenticated"), (403, "forbidden"), (403, "read_only"),
    (403, "host"), (403, "origin"), (404, "not_found"),
    (411, "length_required"), (413, "request_too_large"),
    (415, "content_type"), (415, "rdf_dependency"),
    (503, "busy"), (503, "audit_unavailable"), (504, "write_admission_timeout"),
})
_WRITE_EXPECT_VERSION = "X-TripleBit-Write-Expect-Version"
_GRAPH_EXPECT_VERSION = "X-TripleBit-Expect-Version"
_GRAPH_RESPONSE_VERSION = "X-TripleBit-Dataset-Version"
_BOUND_GRAPH_MAX_BYTES = 1024 * 1024
_BOUND_QUERY_MAX_REQUEST_BYTES = 64 * 1024
_BOUND_QUERY_PROBLEMS = frozenset({
    (400, "scoped_query"), (400, "encoding"), (400, "truncated"),
    (401, "unauthenticated"), (403, "forbidden"), (403, "host"), (403, "origin"),
    (404, "not_found"), (411, "length_required"), (413, "request_too_large"),
    (413, "result_too_large"), (415, "content_type"), (503, "busy"),
    (503, "graph_unavailable"), (503, "audit_unavailable"), (504, "timeout"),
})
_EXPLAIN_MAX_BYTES = 1024 * 1024
_EXPLAIN_PROBLEMS = frozenset({
    (400, "invalid_sparql"), (400, "encoding"), (400, "truncated"),
    (400, "protocol_parameters"), (400, "request_target"), (401, "unauthenticated"),
    (403, "forbidden"), (403, "host"), (403, "origin"), (404, "not_found"),
    (411, "length_required"), (413, "request_too_large"), (413, "result_too_large"),
    (415, "content_type"), (422, "memory_budget"), (500, "engine_error"),
    (503, "busy"), (503, "audit_unavailable"), (504, "timeout"),
})
_CATALOG_MAX_OFFSET = 10**19 - 1
_CATALOG_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_WRITE_ID = re.compile(r"[0-9a-f]{32}")
_WRITE_RECEIPT_MAX_BYTES = 4096
_GUARDED_WRITE_REJECTIONS = frozenset({
    (400, "write_request_id"), (400, "write_catalog_version"), (400, "guarded_write_target"),
    (400, "guarded_write_parameters"), (400, "shacl_parameters"), (400, "encoding"),
    (400, "invalid_sparql"), (400, "truncated"), (401, "unauthenticated"),
    (403, "forbidden"), (403, "host"), (403, "origin"), (403, "read_only"),
    (404, "not_found"), (411, "length_required"), (413, "request_too_large"),
    (415, "content_type"), (503, "busy"), (503, "audit_unavailable"),
    (504, "timeout"), (504, "write_admission_timeout"),
})
_CATALOG_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


class ServiceError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, *, write_outcome: str | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.write_outcome = write_outcome


class RecordedWriteConflict(ServiceError):
    """The server rejected this attempt before publication; the SDK did not retry."""

    def __init__(self, request_id: str, message: str):
        super().__init__(409, "conflict", message, write_outcome="not_committed")
        self.request_id = request_id


class WriteOutcomeUnknown(ServiceError):
    """The update may have committed; query request_id instead of replaying it."""

    def __init__(self, request_id: str, status: int = 0, cause_code: str = "transport_error"):
        super().__init__(status, "write_outcome_unknown", "write result unknown; look up the original request ID")
        self.request_id = request_id
        self.cause_code = cause_code


class GraphCreationOutcomeUnknown(ServiceError):
    """A graph may have been created. There is no idempotent replay or receipt ID."""

    def __init__(self, status: int = 0, cause_code: str = "transport_error"):
        super().__init__(status, "graph_creation_outcome_unknown",
                         "graph creation result unknown; inspect the graph catalog, do not automatically resubmit",
                         write_outcome="unknown")
        self.cause_code = cause_code



class GraphAppendOutcomeUnknown(ServiceError):
    """The operation may have committed. Ask the local operator to read it back."""

    def __init__(self, status: int = 0, cause_code: str = "transport_error"):
        super().__init__(status, "graph_append_outcome_unknown",
                         "graph append result unknown; have the operator inspect the graph before retrying",
                         write_outcome="unknown")
        self.cause_code = cause_code


class RecordedGraphAppendOutcomeUnknown(ServiceError):
    """The bound append may have published; retry only the exact original request."""

    def __init__(self, request_id: str, expected_version: str, status: int = 0,
                 cause_code: str = "transport_error"):
        super().__init__(status, "recorded_append_outcome_unknown",
                         "recorded append result unknown; retry only the original ID, RDF and version",
                         write_outcome="unknown")
        self.request_id = request_id
        self.expected_version = expected_version
        self.cause_code = cause_code


class RecordedGraphAppendRejected(ServiceError):
    """This attempt was refused before publication, not evidence about prior attempts."""

    def __init__(self, request_id: str, expected_version: str, status: int, code: str):
        super().__init__(status, code, "recorded append rejected by the service", write_outcome="not_committed")
        self.request_id = request_id
        self.expected_version = expected_version


_GRAPH_APPEND_MAX_BYTES = 64 * 1024
_GRAPH_APPEND_REJECTIONS = frozenset({
    (400, "invalid_ground_batch"), (400, "encoding"), (400, "truncated"),
    (401, "unauthenticated"), (403, "forbidden"), (403, "host"), (403, "origin"),
    (404, "not_found"), (411, "length_required"), (413, "request_too_large"),
    (415, "content_type"), (503, "busy"), (503, "audit_unavailable"), (504, "timeout"),
})


def _graph_append_reply(response) -> int:
    status, headers = response.status, response.headers
    if headers.get_all("X-TripleBit-API-Version") != ["1"]:
        raise GraphAppendOutcomeUnknown(status, "version_mismatch")
    if 300 <= status < 400:
        raise GraphAppendOutcomeUnknown(status, "redirect_refused")
    if status != 200 and status < 400:
        raise GraphAppendOutcomeUnknown(status, "unexpected_status")
    lengths = headers.get_all("Content-Length") or []
    if (headers.get_all("Transfer-Encoding") or headers.get_all("Content-Encoding")
            or headers.get_all("Location") or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
            or int(lengths[0]) > 8192 or len(headers.get_all("Content-Type") or []) != 1
            or headers.get_content_type() != "application/json"):
        raise GraphAppendOutcomeUnknown(status, "response_format")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("ambiguous response")
            result[key] = value
        return result

    try:
        body = response.read(int(lengths[0]) + 1)
        if len(body) != int(lengths[0]):
            raise ValueError("incomplete response")
        obj = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(obj, dict):
            raise ValueError("invalid response object")
        if status == 200:
            count = obj.get("inserted")
            if (set(obj) != {"inserted"} or type(count) is not int
                    or not 0 <= count < 2**64):
                raise ValueError("invalid append count")
            return count
        code, message = obj["code"], obj["message"]
        if (not isinstance(code, str) or not isinstance(message, str)
                or not set(obj) <= {"code", "message", "write_outcome"}):
            raise ValueError("invalid error fields")
        outcome = obj.get("write_outcome")
    except (ValueError, KeyError, TypeError, RecursionError):
        raise GraphAppendOutcomeUnknown(status, "response_format") from None
    if (status, code) in _GRAPH_APPEND_REJECTIONS and outcome in (None, "not_committed"):
        raise ServiceError(status, code, "graph append rejected by the service", write_outcome="not_committed")
    if status == 503 and code == "append_outcome_unknown":
        raise GraphAppendOutcomeUnknown(status, "append_outcome_unknown")
    raise GraphAppendOutcomeUnknown(status, "server_error" if status >= 500 else "unconfirmed_rejection")



def _graph_creation_reply(response) -> str:
    status = response.status
    headers = response.headers
    if headers.get_all("X-TripleBit-API-Version") != ["1"]:
        raise GraphCreationOutcomeUnknown(status, "version_mismatch")
    if 300 <= status < 400:
        raise GraphCreationOutcomeUnknown(status, "redirect_refused")
    if headers.get_all("Transfer-Encoding") or headers.get_all("Content-Encoding"):
        raise GraphCreationOutcomeUnknown(status, "response_format")
    lengths = headers.get_all("Content-Length") or []
    locations = headers.get_all("Location") or []
    if status == 201:
        # Exactly one canonical RFC 4122-variant UUIDv4 URN, no payload.
        # Content-Length frames the response; never reuse the connection.
        if (lengths != ["0"] or len(locations) != 1
                or not _GENERATED_GRAPH_IRI.fullmatch(locations[0]) or response.read(1)):
            raise GraphCreationOutcomeUnknown(status, "response_format")
        return locations[0]
    if status < 400:
        raise GraphCreationOutcomeUnknown(status, "unexpected_status")
    # A generic HTTP failure is not proof that a transaction was rejected.
    if (locations or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
            or int(lengths[0]) > 8192 or len(headers.get_all("Content-Type") or []) != 1
            or headers.get_content_type() != "application/json"):
        raise GraphCreationOutcomeUnknown(status, "response_format")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("ambiguous error response")
            result[key] = value
        return result

    try:
        body = response.read(int(lengths[0]) + 1)
        if len(body) != int(lengths[0]):
            raise ValueError("truncated error response")
        error = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
        code, message = error["code"], error["message"]
        if not isinstance(code, str) or not isinstance(message, str):
            raise ValueError("invalid error fields")
        outcome = error.get("write_outcome")
    except (ValueError, KeyError, TypeError, RecursionError):
        raise GraphCreationOutcomeUnknown(status, "response_format") from None
    if ((status, code) in _GRAPH_CREATE_REJECTIONS and outcome in (None, "not_committed")
            or status == 409 and code in ("graph_exists", "conflict") and outcome == "not_committed"):
        # The allowlisted code is safe to expose; the message is not.
        raise ServiceError(status, code, "graph creation rejected by the service", write_outcome="not_committed")
    raise GraphCreationOutcomeUnknown(status, "server_error" if status >= 500 else "unconfirmed_rejection")


@dataclass(frozen=True)
class WriteReceipt:
    request_id: str
    previous_version: str
    committed_version: str
    inserted: int
    deleted: int


_RECORDED_APPEND_PRE_DISPATCH = frozenset({
    (400, "write_request_id"), (400, "write_catalog_version"), (401, "unauthenticated"),
    (403, "forbidden"), (403, "host"), (403, "origin"), (404, "not_found"),
    (503, "audit_unavailable"),
})
_RECORDED_APPEND_REFUSALS = frozenset({
    (400, "invalid_ground_batch"), (400, "encoding"), (400, "truncated"),
    (400, "write_request_id"), (400, "write_catalog_version"),
    (404, "graph_unavailable"), (409, "write_request_conflict"), (409, "stale_write_catalog"),
    (411, "length_required"), (413, "request_too_large"), (415, "content_type"),
    (503, "busy"), (503, "storage_probe_unavailable"), (504, "timeout"),
    (504, "write_admission_timeout"), (507, "storage_reserve"), (507, "receipt_capacity"),
})


def _recorded_bound_append_reply(response, request_id: str, expected_version: str) -> WriteReceipt:
    status, headers = response.status, response.headers

    def unknown(cause):
        return RecordedGraphAppendOutcomeUnknown(request_id, expected_version, status, cause)

    if headers.get_all("X-TripleBit-API-Version") != ["1"]:
        raise unknown("version_mismatch")
    if 300 <= status < 400:
        raise unknown("redirect_refused")
    if status != 200 and status < 400:
        raise unknown("unexpected_status")
    lengths = headers.get_all("Content-Length") or []
    if (headers.get_all("Transfer-Encoding") or headers.get_all("Content-Encoding")
            or headers.get_all("Location") or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
            or int(lengths[0]) > 8192 or len(headers.get_all("Content-Type") or []) != 1
            or headers.get_content_type() != "application/json"):
        raise unknown("response_format")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate recorded append field")
            result[key] = value
        return result

    try:
        body = response.read(int(lengths[0]) + 1)
        if len(body) != int(lengths[0]):
            raise ValueError("incomplete response")
        obj = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
        if type(obj) is not dict:
            raise ValueError("invalid response")
        if status == 200:
            if (set(obj) != {"status", "request_id", "previous_version", "committed_version", "inserted", "deleted"}
                    or obj["status"] != "committed" or obj["request_id"] != request_id
                    or obj["previous_version"] != expected_version
                    or type(obj["committed_version"]) is not str
                    or not _CATALOG_VERSION.fullmatch(obj["committed_version"])
                    or obj["committed_version"] == expected_version
                    or type(obj["inserted"]) is not int or not 0 <= obj["inserted"] <= _GRAPH_APPEND_MAX_BYTES
                    or type(obj["deleted"]) is not int or obj["deleted"] != 0):
                raise ValueError("invalid append receipt")
            return WriteReceipt(request_id, expected_version, obj["committed_version"], obj["inserted"], 0)
        code, message = obj["code"], obj["message"]
        if (type(code) is not str or type(message) is not str or not set(obj) <= {"code","message","write_outcome"}):
            raise ValueError("invalid error fields")
        outcome = obj.get("write_outcome")
    except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        raise unknown("response_format") from None
    if ((status, code) in _RECORDED_APPEND_REFUSALS and outcome == "not_committed"
            or (status, code) in _RECORDED_APPEND_PRE_DISPATCH and outcome in (None, "not_committed")):
        raise RecordedGraphAppendRejected(request_id, expected_version, status, code)
    if status in (503, 504) and code == "recorded_append_outcome_unknown":
        raise unknown("recorded_append_outcome_unknown")
    raise unknown("server_error" if status >= 500 else "unconfirmed_rejection")


@dataclass(frozen=True)
class GuardedWriteRejection:
    """The guarded attempt was rejected by SHACL; no successful receipt."""
    request_id: str
    report: ShaclReport

    @property
    def status(self) -> str:
        return "rejected"

    @property
    def version(self) -> str:
        return self.report.version


@dataclass(frozen=True)
class WriteReceiptUsage:
    """Read-only capacity snapshot taken from one committed catalog."""
    version: str
    used: int
    limit: int
    remaining: int


@dataclass(frozen=True)
class ActiveReceiptPage:
    """Active write receipts from one committed catalog, not cold archive entries."""
    usage: WriteReceiptUsage
    receipts: tuple[WriteReceipt, ...]
    next_after: str | None


def _bound_query_unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate bound graph response field")
        result[key] = value
    return result


def _validate_write_id(request_id: str):
    if not isinstance(request_id, str) or not _WRITE_ID.fullmatch(request_id):
        raise ValueError("write request ID must have 32 lowercase hex characters")


class _RejectRedirects(HTTPRedirectHandler):
    def __init__(self, label="authenticated API requests"):
        self.label = label

    # Refuse all redirects, even same-origin redirects, before handling Location.
    def http_error_302(self, request, response, status, message, headers):
        response.close()
        raise ServiceError(status, "redirect_refused", f"{self.label} cannot follow redirects")

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]


@dataclass(frozen=True)
class ActiveQuery:
    id: str
    state: str
    elapsed_ms: int


@dataclass(frozen=True)
class DatasetReadiness:
    """Metadata readiness; counts and an optional version only accompany success."""
    ready: bool
    reason: str | None = None
    graphs: int | None = None
    named_graphs: int | None = None
    wal_segments: int | None = None
    version: str | None = None


@dataclass(frozen=True)
class GraphCatalogCursor:
    """The catalog version and offset needed together for a subsequent page."""
    version: str
    offset: int

    def __post_init__(self):
        if not isinstance(self.version, str) or not _CATALOG_VERSION.fullmatch(self.version):
            raise ValueError("invalid graph catalog version")
        if type(self.offset) is not int or not 1 <= self.offset <= _CATALOG_MAX_OFFSET:
            raise ValueError("invalid graph catalog offset")


@dataclass(frozen=True)
class GraphCatalogPage:
    """A slice of registered graph IRIs; None denotes the default graph."""
    version: str
    graphs: tuple[str | None, ...]
    next_cursor: GraphCatalogCursor | None


@dataclass(frozen=True)
class GraphReadiness:
    """A metadata-only probe of one graph, not full-dataset or RDF integrity."""
    graph: str | None
    ready: bool
    reason: str | None = None
    version: str | None = None
    wal_segments: int | None = None


@dataclass(frozen=True)
class GraphWalEntry:
    """Committed graph WAL inventory; None denotes the default graph."""
    graph: str | None
    wal_segments: int
    wal_logical_bytes: int


@dataclass(frozen=True)
class GraphWalPage:
    """One pinned page of logical segment sizes (not allocated disk space)."""
    version: str
    graphs: tuple[GraphWalEntry, ...]
    next_cursor: GraphCatalogCursor | None


@dataclass(frozen=True)
class CheckpointCandidate:
    """One graph selected by a metadata-only preview; None is the default graph."""
    graph: str | None
    wal_segments: int


@dataclass(frozen=True)
class CheckpointPlan:
    """One pinned maintenance preview. It does not execute or validate compaction."""
    version: str
    mode: str
    min_wal_segments: int
    eligible_graphs: tuple[CheckpointCandidate, ...]
    skipped_graphs: int
    eligible_graph_limit: int | None = None
    graph_limit_exceeded: bool | None = None


class Client:
    def __init__(self, base_url: str, timeout: float = 35, *, token: str | None = None,
                 tls: bool = False, ca_file=None):
        self._token = token
        self._auth_origin = None
        self._auth_opener = None
        self._tls_context = None
        if type(tls) is not bool or (ca_file is not None and not tls):
            raise ValueError("CA trust requires explicit local TLS")
        if tls and token is None:
            raise ValueError("local TLS requires an API credential")
        if token is not None:
            if not valid_api_token(token):
                raise ValueError("expected a TripleBit API credential")
            pattern = _AUTH_TLS_ORIGIN if tls else _AUTH_ORIGIN
            match = pattern.fullmatch(base_url) if isinstance(base_url, str) else None
            if not match or int(match[2]) > 65535:
                raise ValueError("credentials require the selected HTTP(S) numeric loopback origin with an explicit port")
            self._auth_origin = match[1]
            handlers = [ProxyHandler({}), _RejectRedirects()]
            if tls:
                # Only the standard verifying client context is supported.
                # Explicit CA replaces default trust; no insecure context or
                # caller-provided hostname override.
                context = ssl.create_default_context(cafile=ca_file)
                context.minimum_version = max(context.minimum_version, ssl.TLSVersion.TLSv1_2)
                context.check_hostname = True
                context.verify_mode = ssl.CERT_REQUIRED
                self._tls_context = context
                handlers.append(HTTPSHandler(context=context))
            self._auth_opener = build_opener(*handlers)
        self.endpoint = base_url.rstrip("/") + "/v1/sparql"
        self.timeout = timeout

    def _local_origin_match(self, origin):
        # Keep historical uncredentialed local-only helpers HTTP-only. Only
        # explicit authenticated TLS can select the HTTPS transport, and a
        # mutated endpoint may never change its original scheme or authority.
        if self._tls_context is not None:
            return _AUTH_TLS_ORIGIN.fullmatch(origin) if origin == self._auth_origin else None
        return _AUTH_ORIGIN.fullmatch(origin)

    def _one_shot_connection(self, port):
        if self._tls_context is not None:
            return HTTPSConnection("127.0.0.1", port, timeout=self.timeout, context=self._tls_context)
        return HTTPConnection("127.0.0.1", port, timeout=self.timeout)

    def _post(self, command: str, sparql: str, query_id: str | None = None, *,
              parameters: Sequence[tuple[str, str]] = ()):
        headers = {"Content-Type": "application/sparql-" + command}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        url = self.endpoint + ("?" + urlencode(parameters) if parameters else "")
        return self._request(Request(url, data=sparql.encode("utf-8"), headers=headers))

    def get_graph(self, iri: str | None = None, *, version: str | None = None) -> str:
        """Read one managed graph as N-Triples, not a union or an external URL.

        Omit iri for the default graph. For a named graph use the raw absolute
        IRI without angle brackets. An empty graph returns an empty string;
        a missing named graph raises ServiceError with status 404. Set version
        to a graph catalog page's version to require that exact catalog. A
        stale version is never retried and a missing confirmation is an error.
        """
        if version is not None and (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)):
            raise ValueError("invalid dataset version")
        if iri is None:
            selector = "default"
        else:
            if not isinstance(iri, str):
                raise TypeError("expected a named graph IRI string or None")
            if resource(iri)[1:-1] != iri:
                raise ValueError("expected an unbracketed absolute named graph IRI")
            selector = urlencode({"graph": iri})
        url = self.endpoint.removesuffix("/sparql") + "/data?" + selector
        return self._read_graph_document(url, "application/n-triples", _GRAPH_STORE_MAX_BYTES, version=version)

    def create_graph(self, rdf: str | bytes, *, content_type: str = "application/n-triples") -> str:
        """Create one new managed named graph, returning its server-assigned IRI.

        Send one UTF-8 RDF document (including empty N-Triples) of at most
        1 MiB to the exact local Graph Store endpoint. N-Triples, Turtle,
        RDF/XML and JSON-LD are supported; the latter three require the
        server's RDF extra. The returned URN is a name, not a URL to follow.
        This non-idempotent write is never automatically retried; an
        unconfirmed result raises GraphCreationOutcomeUnknown.
        """
        if not isinstance(content_type, str) or content_type not in _GRAPH_CREATE_MEDIA:
            raise ValueError("unsupported graph creation content type")
        if not isinstance(rdf, (str, bytes)):
            raise TypeError("expected a UTF-8 RDF document as str or bytes")
        if len(rdf) > _GRAPH_CREATE_MAX_BYTES:
            raise ValueError("graph creation document exceeds 1 MiB")
        try:
            body = rdf.encode("utf-8") if isinstance(rdf, str) else rdf
            if len(body) > _GRAPH_CREATE_MAX_BYTES:
                raise ValueError("graph creation document exceeds 1 MiB")
            if isinstance(rdf, bytes):
                body.decode("utf-8")
        except UnicodeError:
            raise ValueError("expected valid UTF-8 RDF") from None

        route = "/v1/sparql"
        origin = self.endpoint.removesuffix(route) if isinstance(self.endpoint, str) else ""
        match = self._local_origin_match(origin)
        if (not match or match[1] != origin or int(match[2]) > 65535
                or self.endpoint != origin + route
                or self._auth_origin is not None and self._auth_origin != origin):
            raise ValueError("graph creation requires the original numeric loopback API with an explicit port")
        headers = {"Content-Type": content_type, "Content-Length": str(len(body)),
                   "Connection": "close"}
        if self._token is not None:
            headers["Authorization"] = "Bearer " + self._token

        # Direct numeric loopback connection: no redirects, environment
        # proxies, URL supplied by the peer, authentication negotiation or
        # automatic retries. Never expose the peer's header/body in errors.
        connection = self._one_shot_connection(int(match[2]))
        try:
            connection.request("POST", "/v1/data", body=body, headers=headers)
            with connection.getresponse() as response:
                return _graph_creation_reply(response)
        except (OSError, HTTPException, UnicodeError):
            raise GraphCreationOutcomeUnknown() from None
        finally:
            connection.close()


    def append_bound_graph(self, rdf: str | bytes) -> int:
        """Append ground N-Triples to the dedicated credential's registered graph.

        The caller cannot select a graph. No automatic retry: an unknown
        outcome must be checked by the local operator before retrying.
        """
        origin = self._auth_origin
        if origin is None or self.endpoint != origin + "/v1/sparql":
            raise ValueError("bound graph append requires the original local API credential")
        match = self._local_origin_match(origin)
        if not match or match[1] != origin or int(match[2]) > 65535:
            raise ValueError("bound graph append requires the selected numeric loopback origin with an explicit port")
        if not isinstance(rdf, (str, bytes)):
            raise TypeError("expected a UTF-8 N-Triples document as str or bytes")
        if len(rdf) > _GRAPH_APPEND_MAX_BYTES:
            raise ValueError("graph append document exceeds 64 KiB")
        try:
            body = rdf.encode("utf-8") if isinstance(rdf, str) else rdf
            if len(body) > _GRAPH_APPEND_MAX_BYTES:
                raise ValueError("graph append document exceeds 64 KiB")
            if isinstance(rdf, bytes):
                body.decode("utf-8")
        except UnicodeError:
            raise ValueError("expected valid UTF-8 RDF") from None
        headers = {"Content-Type": "application/n-triples", "Content-Length": str(len(body)),
                   "Connection": "close", "Authorization": "Bearer " + self._token}
        connection = self._one_shot_connection(int(match[2]))
        try:
            connection.request("POST", "/v1/append-graph", body=body, headers=headers)
            with connection.getresponse() as response:
                return _graph_append_reply(response)
        except (OSError, HTTPException, UnicodeError):
            raise GraphAppendOutcomeUnknown() from None
        finally:
            connection.close()

    def append_bound_graph_recorded_at(self, rdf: str | bytes, *, request_id: str,
                                       expected_version: str) -> WriteReceipt:
        """Append ground RDF using the recorded-only bound graph route.

        Persist the exact original bytes, request ID and operator-reviewed
        version before dispatch. No graph selector, redirect, retry, or
        fallback to the unrecorded route. The scoped credential cannot query
        dataset-wide receipts; submit only the exact original request again
        after an unknown outcome.
        """
        _validate_write_id(request_id)
        if not isinstance(expected_version, str) or not _CATALOG_VERSION.fullmatch(expected_version):
            raise ValueError("expected an original catalog version")
        origin = self._auth_origin
        if origin is None or self.endpoint != origin + "/v1/sparql":
            raise ValueError("recorded bound graph append requires the original local API credential")
        match = self._local_origin_match(origin)
        if not match or match[1] != origin or int(match[2]) > 65535:
            raise ValueError("recorded bound graph append requires the selected numeric loopback origin with an explicit port")
        if not isinstance(rdf, (str, bytes)):
            raise TypeError("expected a UTF-8 N-Triples document as str or bytes")
        if not 1 <= len(rdf) <= _GRAPH_APPEND_MAX_BYTES:
            raise ValueError("recorded append requires 1..65536 UTF-8 bytes")
        try:
            body = rdf.encode("utf-8") if isinstance(rdf, str) else rdf
            if len(body) > _GRAPH_APPEND_MAX_BYTES:
                raise ValueError("recorded append requires 1..65536 UTF-8 bytes")
            if isinstance(rdf, bytes):
                body.decode("utf-8")
        except UnicodeError:
            raise ValueError("expected valid UTF-8 RDF") from None
        headers = {"Content-Type": "application/n-triples", "Content-Length": str(len(body)),
                   "Connection": "close", "Authorization": "Bearer " + self._token,
                   "X-TripleBit-Write-ID": request_id, _WRITE_EXPECT_VERSION: expected_version}
        connection = self._one_shot_connection(int(match[2]))
        try:
            connection.request("POST", "/v1/recorded-append-graph", body=body, headers=headers)
            with connection.getresponse() as response:
                return _recorded_bound_append_reply(response, request_id, expected_version)
        except (OSError, HTTPException, UnicodeError):
            raise RecordedGraphAppendOutcomeUnknown(request_id, expected_version) from None
        finally:
            connection.close()

    def ask_bound_graph(self, sparql: str) -> bool:
        """Run ASK on the named graph chosen by a v4 read-only credential.

        The credential fixes the graph. Use the original authenticated
        numeric-loopback origin (HTTP or explicitly verified HTTPS).
        No graph selector, redirect, fallback or automatic retry is used.
        """
        text = self._query_bound_graph(sparql, "application/sparql-results+json")
        try:
            obj = json.loads(text, object_pairs_hook=_bound_query_unique_object)
            if (type(obj) is not dict or set(obj) != {"head", "boolean"}
                    or type(obj["head"]) is not dict or type(obj["boolean"]) is not bool):
                raise ValueError("invalid ASK result")
            return obj["boolean"]
        except (ValueError, TypeError, KeyError, RecursionError):
            raise ServiceError(200, "response_format", "invalid bound graph ASK response") from None

    def select_bound_graph_tsv(self, sparql: str) -> str:
        """Return SELECT TSV for the single named graph chosen by a v4 credential.

        Preserves escaped RDF terms, row multiplicity and unbound cells.
        The result is the server's TSV, not JSON or a graph export.
        """
        text = self._query_bound_graph(sparql, "text/tab-separated-values")
        if not text.endswith("\n") or "\r" in text or "\x00" in text:
            raise ServiceError(200, "response_format", "invalid bound graph TSV response")
        lines = text[:-1].split("\n")
        columns = lines[0].split("\t") if lines[0] else []
        if (any(not re.fullmatch(r"\?[^\s?]+", name) for name in columns)
                or any((len(line.split("\t")) != len(columns) if columns else bool(line))
                       for line in lines[1:])):
            raise ServiceError(200, "response_format", "invalid bound graph TSV response")
        return text

    def _query_bound_graph(self, sparql: str, media: str) -> str:
        if not isinstance(sparql, str):
            raise TypeError("expected a SPARQL query string")
        if not 1 <= len(sparql) <= _BOUND_QUERY_MAX_REQUEST_BYTES:
            raise ValueError("bound graph query must be 1..65536 UTF-8 bytes")
        try:
            body = sparql.encode("utf-8")
        except UnicodeError:
            raise ValueError("expected valid UTF-8 SPARQL query") from None
        if len(body) > _BOUND_QUERY_MAX_REQUEST_BYTES:
            raise ValueError("bound graph query must be 1..65536 UTF-8 bytes")
        origin = self._auth_origin
        if origin is None or self.endpoint != origin + "/v1/sparql":
            raise ValueError("bound graph query requires the original local API credential")
        match = self._local_origin_match(origin)
        if not match or match[1] != origin or int(match[2]) > 65535:
            raise ValueError("bound graph query requires the original numeric loopback origin")
        headers = {"Accept": media, "Content-Type": "application/sparql-query; charset=utf-8",
                   "Content-Length": str(len(body)), "Connection": "close",
                   "Authorization": "Bearer " + self._token}
        # Same direct one-shot transport as bound writes: no caller URL,
        # proxy discovery, redirect, negotiation, retry, or plaintext fallback.
        connection = self._one_shot_connection(int(match[2]))
        status = 0
        try:
            connection.request("POST", "/v1/query-graph", body=body, headers=headers)
            with connection.getresponse() as response:
                status, fields = response.status, response.headers
                if fields.get_all("X-TripleBit-API-Version") != ["1"]:
                    raise ServiceError(status, "version_mismatch", "expected TripleBit HTTP API v1")
                if 300 <= status < 400:
                    raise ServiceError(status, "redirect_refused", "bound graph query cannot follow redirects")
                if status != 200 and not any(code == status for code, _ in _BOUND_QUERY_PROBLEMS):
                    raise ServiceError(status, "http_status", f"unexpected HTTP status {status}")
                lengths = fields.get_all("Content-Length") or []
                expected = media + "; charset=utf-8" if status == 200 else "application/json"
                cache = fields.get_all("Cache-Control")
                if (fields.get_all("Location") or fields.get_all("Transfer-Encoding")
                        or fields.get_all("Content-Encoding") or fields.get_all(_GRAPH_RESPONSE_VERSION)
                        or len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
                        or fields.get_all("Content-Type") != [expected]
                        or (cache != ["no-store"] and not (status == 503 and cache is None))):
                    raise ServiceError(status, "response_format", "invalid bound graph query response")
                length = int(lengths[0])
                if length > (_BOUND_GRAPH_MAX_BYTES if status == 200 else 8192):
                    raise ServiceError(status, "response_too_large", "bound graph query response exceeds its byte limit")
                raw = response.read(length + 1)
                if len(raw) != length:
                    raise ServiceError(status, "response_format", "incomplete bound graph query response")
                text = raw.decode("utf-8")
                if status == 200:
                    return text
                try:
                    problem = json.loads(text, object_pairs_hook=_bound_query_unique_object)
                    if (type(problem) is not dict or set(problem) != {"code", "message"}
                            or type(problem["code"]) is not str or type(problem["message"]) is not str):
                        raise ValueError("invalid bound graph problem")
                except (ValueError, TypeError, KeyError, RecursionError):
                    raise ServiceError(status, "response_format", "invalid bound graph query problem") from None
                code = problem["code"]
                if cache is None and (status, code) != (503, "busy"):
                    raise ServiceError(status, "response_format", "invalid bound graph query problem")
                if (status, code) in _BOUND_QUERY_PROBLEMS:
                    raise ServiceError(status, code, f"bound graph query failed: {code}")
                raise ServiceError(status, "http_status", f"unexpected HTTP status {status}")
        except TimeoutError:
            raise ServiceError(status, "timeout", "bound graph query timed out") from None
        except (UnicodeError, IncompleteRead):
            raise ServiceError(status, "response_format", "incomplete or malformed bound graph query response") from None
        except (OSError, HTTPException):
            raise ServiceError(status, "transport", "bound graph query connection failed") from None
        finally:
            connection.close()

    def export_bound_graph(self) -> str:
        """Fetch Turtle chosen by a loopback graph-export-only credential.

        The server selects the graph; the request never accepts a selector.
        Use a Client constructed with the dedicated credential token.
        """
        if self._auth_origin is None:
            raise ValueError("bound graph export requires a local API credential")
        # Pin the exact authenticated origin and route, not the mutable endpoint.
        return self._read_graph_document(self._auth_origin + "/v1/export-graph", "text/turtle",
                                         _BOUND_GRAPH_MAX_BYTES)

    def _read_graph_document(self, url: str, accept: str, maximum: int, *, version: str | None = None) -> str:
        headers = {"Accept": accept}
        options = {}
        if version is not None:
            headers[_GRAPH_EXPECT_VERSION] = version
            options["graph_version"] = version
        request = Request(url, method="GET", headers=headers)
        try:
            media, content = self._request(request, maximum=maximum, response_kind="RDF document",
                                           expected_status=200, strict_document=True, **options)
        except (UnicodeDecodeError, IncompleteRead):
            raise ServiceError(200, "response_format", "malformed RDF document response") from None
        if media != accept:
            raise ServiceError(200, "response_format", "unexpected RDF document media type")
        return content

    def list_graphs(self, *, limit: int = 50,
                    cursor: GraphCatalogCursor | None = None) -> GraphCatalogPage:
        """List a page from a managed service, without opening graph data.

        Pass the returned next_cursor to continue on the same catalog version.
        A stale cursor raises ServiceError(409, "stale_dataset", ...); callers
        must discard the previous pages before starting over.
        """
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("graph catalog limit must be in 1..100")
        if cursor is not None and not isinstance(cursor, GraphCatalogCursor):
            raise TypeError("cursor must be a GraphCatalogCursor or None")
        params: dict[str, int | str] = {"limit": limit}
        offset = 0
        if cursor is not None:
            offset = cursor.offset
            params.update(offset=offset, version=cursor.version)
        url = self.endpoint.removesuffix("/sparql") + "/graphs?" + urlencode(params)
        try:
            media, content = self._request(Request(url, method="GET"), maximum=_CATALOG_MAX_BYTES,
                                           response_kind="graph catalog")
            if media != "application/json":
                raise ValueError("expected application/json")
            page = json.loads(content)
            version, graphs, next_offset = page["version"], page["graphs"], page["next_offset"]
            if (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)
                    or (cursor is not None and version != cursor.version)):
                raise ValueError("unexpected graph catalog version")
            if not isinstance(graphs, list) or len(graphs) > limit:
                raise ValueError("invalid graph catalog entries")
            if not offset and (not graphs or graphs[0] is not None):
                raise ValueError("missing default graph")
            for graph in graphs[1 if offset == 0 else 0:]:
                # Accept raw absolute names without decoding or dereferencing them.
                if not isinstance(graph, str) or not _CATALOG_IRI_SCHEME.match(graph):
                    raise ValueError("invalid named graph")
                graph.encode("utf-8", errors="strict")
            next_cursor = None
            if next_offset is not None:
                if (type(next_offset) is not int
                        or len(graphs) != limit or next_offset != offset + len(graphs)):
                    raise ValueError("invalid graph catalog continuation")
                next_cursor = GraphCatalogCursor(version, next_offset)
            return GraphCatalogPage(version, tuple(graphs), next_cursor)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid graph catalog response") from cause

    def neighborhood(self, node: str, *, graph: str | None = None, all_graphs: bool = False,
                     predicates: Sequence[str] = (), direction: str = "out", max_hops: int = 8,
                     max_edges: int = 200, version: str | None = None,
                     query_id: str | None = None) -> NeighborhoodResult:
        """Discover original witness edges on one committed managed dataset version.

        To re-center the same view pass its version; blank nodes require it.
        Never retry a stale version automatically. graph=None selects the default
        graph unless all_graphs=True; graph IRIs are identifiers, not fetch URLs.
        """
        if type(all_graphs) is not bool or (all_graphs and graph is not None):
            raise ValueError("pass one named graph or all_graphs=True, not both")
        if version is not None and (not isinstance(version, str) or not VERSION_TOKEN.fullmatch(version)):
            raise ValueError("invalid dataset version")
        root = resource(node, blank=version is not None)
        graph_term = None if graph is None else resource(graph)
        if direction not in ("out", "in", "both"):
            raise ValueError("expected direction out, in or both")
        if type(max_hops) is not int or not 1 <= max_hops <= 64:
            raise ValueError("max_hops must be in 1..64")
        if type(max_edges) is not int or not 1 <= max_edges <= 1000:
            raise ValueError("max_edges must be in 1..1000")
        if isinstance(predicates, (str, bytes, bytearray)):
            raise TypeError("pass a sequence of predicate IRI strings")
        selected = [resource(p) for p in islice(predicates, 9)]
        if len(selected) > 8 or len(set(selected)) != len(selected):
            raise ValueError("expected at most eight distinct predicate IRIs")
        params = [("node", root), ("direction", direction), ("max_hops", str(max_hops)),
                  ("max_edges", str(max_edges))]
        if graph_term is not None:
            params.append(("graph", graph_term))
        elif all_graphs:
            params.append(("scope", "all"))
        if version is not None:
            params.append(("version", version))
        params.extend(("predicate", predicate) for predicate in selected)
        query = urlencode(params)
        if len(query) > 8192:
            raise ValueError("neighborhood parameters exceed 8192 bytes")
        headers = {"X-TripleBit-Query-ID": query_id} if query_id is not None else {}
        url = self.endpoint.removesuffix("/sparql") + "/neighborhood?" + query
        try:
            media, content = self._request(Request(url, headers=headers, method="GET"),
                                           maximum=1024 * 1024, response_kind="neighborhood")
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_neighborhood(json.loads(content), root=root, version=version, graph=graph_term,
                                       all_graphs=all_graphs, predicates=frozenset(selected), direction=direction,
                                       max_hops=max_hops, max_edges=max_edges)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid neighborhood response") from cause

    def shortest_path(self, source: str, target: str, *, graph: str | None = None,
                      all_graphs: bool = False, predicates: Sequence[str] = (), direction: str = "out",
                      max_hops: int = 8, max_edges: int = 200, version: str | None = None) -> ShortestPathResult:
        """Read original witnesses over numeric loopback without proxy or redirects.

        A broad read credential may be used on the original local service.
        Keep the returned version to reuse blank RDF terms. A stale version
        raises ServiceError(409, "stale_dataset", ...), without retrying.
        """
        origin = self.endpoint.removesuffix("/v1/sparql")
        local = self._local_origin_match(origin)
        if not local or int(local[2]) > 65535:
            raise ValueError("shortest path requires the selected numeric loopback origin with an explicit port")
        if self._auth_origin is not None and local[1] != self._auth_origin:
            raise ValueError("authenticated shortest path must stay on the original local API")
        if type(all_graphs) is not bool or (all_graphs and graph is not None):
            raise ValueError("pass one named graph or all_graphs=True, not both")
        if version is not None and (not isinstance(version, str) or not VERSION_TOKEN.fullmatch(version)):
            raise ValueError("invalid dataset version")

        def wire(term, *, blank=False):
            value = resource(term, blank=blank)
            if len(value.encode("utf-8")) > 2048:
                raise ValueError("RDF term exceeds 2048 bytes")
            return value

        start = wire(source, blank=version is not None)
        end = wire(target, blank=version is not None)
        name = None if graph is None else wire(graph)
        if direction not in ("out", "in", "both"):
            raise ValueError("expected direction out, in or both")
        if type(max_hops) is not int or not 1 <= max_hops <= 64:
            raise ValueError("max_hops must be in 1..64")
        if type(max_edges) is not int or not 1 <= max_edges <= 1000:
            raise ValueError("max_edges must be in 1..1000")
        if isinstance(predicates, (str, bytes, bytearray)):
            raise TypeError("pass a sequence of predicate IRI strings")
        selected = tuple(wire(p) for p in islice(predicates, 9))
        if len(selected) > 8 or len(set(selected)) != len(selected):
            raise ValueError("expected at most eight distinct predicate IRIs")
        params = [("source", start), ("target", end), ("direction", direction),
                  ("max_hops", str(max_hops)), ("max_edges", str(max_edges))]
        if name is not None:
            params.append(("graph", name))
        elif all_graphs:
            params.append(("scope", "all"))
        if version is not None:
            params.append(("version", version))
        params.extend(("predicate", p) for p in selected)
        query = urlencode(params)
        if len(query) > 8192:
            raise ValueError("shortest path parameters exceed 8192 bytes")
        url = local[1] + "/v1/shortest-path?" + query
        request = Request(url, headers={"Accept": "application/json"}, method="GET")
        try:
            media, content = self._request(request, maximum=1024 * 1024,
                                           response_kind="shortest path", local_read=True,
                                           strict_document=True, expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            def unique_fields(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("duplicate shortest path field")
                    result[key] = value
                return result
            return decode_shortest_path(json.loads(content, object_pairs_hook=unique_fields), source=start, target=end, version=version,
                                        graph=name, all_graphs=all_graphs, predicates=frozenset(selected),
                                        direction=direction, max_hops=max_hops, max_edges=max_edges)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid shortest path response") from cause

    def personalized_rank(self, seed: str, *, predicates: Sequence[str], graph: str | None = None,
                          max_hops: int = 3, max_nodes: int = 512, max_edges: int = 1000,
                          iterations: int = 20, top_k: int = 20, version: str | None = None,
                          query_id: str | None = None) -> PersonalizedRankResult:
        """Read bounded local IRI scores on an opted-in authenticated service.

        One graph and explicit predicates only; a limit response has no ranks.
        The original numeric-loopback credential origin is mandatory (HTTP
        or explicitly verified TLS); stale, cancelled or duplicate query IDs
        are never retried automatically.
        """
        if self._auth_origin is None or self._token is None:
            raise ValueError("personalized rank requires a broad local read or operator credential")
        if self.endpoint != self._auth_origin + "/v1/sparql":
            raise ValueError("personalized rank must stay on the original authenticated local API")
        if query_id is not None and (type(query_id) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", query_id)):
            raise ValueError("expected a valid rank query identifier")
        rank = rank_request(seed, graph=graph, predicates=predicates, max_hops=max_hops, max_nodes=max_nodes,
                            max_edges=max_edges, iterations=iterations, top_k=top_k, version=version)
        headers = {"Accept": "application/json"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        url = self._auth_origin + RANK_ROUTE + "?" + rank.query()
        try:
            media, content = self._request(Request(url, headers=headers, method="GET"),
                                           maximum=RANK_MAX_RESULT_BYTES, response_kind="personalized rank",
                                           local_read=True, strict_document=True, expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_rank(content, rank)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, IncompleteRead):
            raise ServiceError(200, "response_format", "invalid personalized rank response") from None

    def verify_dataset(self, *, version: str, graph: str | None = None,
                       query_id: str | None = None, with_triple_count: bool = False) -> DatasetVerification:
        """Verify a pinned catalog via the opt-in Linux operator endpoint.

        Omit graph for a whole dataset, or use DEFAULT/the raw named IRI.
        with_triple_count requests the exact count from the same selected-graph proof.
        A timeout, cancellation, resource refusal or integrity failure raises
        an error; no partial success is returned.
        """
        if self._token is None:
            raise ValueError("dataset verification requires an operator credential")
        if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("expected an exact catalog version")
        if graph is not None and graph != "DEFAULT" and not valid_export_graph_iri(graph):
            raise ValueError("expected DEFAULT or a named graph IRI")
        if type(with_triple_count) is not bool or (with_triple_count and graph is None):
            raise ValueError("with_triple_count requires a single graph and a boolean flag")
        if query_id is not None and (not isinstance(query_id, str)
                                     or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", query_id)):
            raise ValueError("invalid query identifier")
        params = {"version": version}
        if graph is not None:
            params["graph"] = graph
        if with_triple_count:
            params["with_triple_count"] = "true"
        url = self.endpoint.removesuffix("/sparql") + "/maintenance/verify?" + urlencode(params)
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        try:
            media, content = self._request(Request(url, method="GET", headers=headers),
                maximum=8192, response_kind="verification", strict_document=True, expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            result = parse_verification_receipt(content, graph, version, with_triple_count)
            return DatasetVerification(version, result["scope"], result.get("graph"), result.get("graphs"), result.get("triples"))
        except (ValueError, TypeError, KeyError, RecursionError, IncompleteRead):
            raise ServiceError(200, "response_format", "invalid verification receipt") from None

    def receipt_preflight(self, *, version: str, query_id: str | None = None) -> ReceiptPreflight:
        """Inspect receipt integrity at an exact catalog without authorizing rotation.

        Requires the opt-in bounded verification endpoint and an operator
        credential. This neither creates archive evidence nor modifies receipts.
        """
        if self._token is None:
            raise ValueError("receipt preflight requires an operator credential")
        if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("expected an exact catalog version")
        if query_id is not None and (not isinstance(query_id, str)
                                     or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", query_id)):
            raise ValueError("invalid query identifier")
        url = self.endpoint.removesuffix("/sparql") + "/maintenance/receipt-preflight?" + urlencode({"version": version})
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        try:
            media, content = self._request(Request(url, method="GET", headers=headers),
                maximum=8192, response_kind="receipt preflight", strict_document=True, expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            result = parse_receipt_preflight(content, version)
            usage = result["receipt_usage"]
            return ReceiptPreflight(version, usage["used"], usage["limit"], usage["remaining"],
                                    result["verified_pages"], result["verified_inline"], result["permanent_reader_lock"])
        except (ValueError, TypeError, KeyError, RecursionError, IncompleteRead):
            raise ServiceError(200, "response_format", "invalid receipt preflight result") from None

    def receipt_segment_status(self, *, version: str, query_id: str | None = None) -> ReceiptSegmentStatus:
        """Verify active and archived receipt counts at an exact catalog (operator only)."""
        if self._token is None:
            raise ValueError("receipt segment status requires an operator credential")
        if not isinstance(version,str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("expected an exact catalog version")
        if query_id is not None and (not isinstance(query_id,str)
                                     or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",query_id)):
            raise ValueError("invalid query identifier")
        url = self.endpoint.removesuffix("/sparql") + "/maintenance/receipt-segment-status?" + urlencode({"version":version})
        headers = {"Accept":"application/json","Cache-Control":"no-cache"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        try:
            media, content = self._request(Request(url,method="GET",headers=headers),
                maximum=8192,response_kind="receipt segment status",strict_document=True,expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            result = parse_receipt_segment_status(content,version)
            u,cold = result["receipt_usage"],result["cold_usage"]
            return ReceiptSegmentStatus(version,u["used"],u["limit"],u["remaining"],tuple(result["segment_ids"]),
                cold["segments_used"],cold["segments_limit"],cold["segments_remaining"],
                cold["archived_receipts"],cold["entries_per_segment_limit"])
        except (ValueError,TypeError,KeyError,RecursionError,IncompleteRead):
            raise ServiceError(200,"response_format","invalid receipt segment status result") from None

    def graph_info(self, graph: str = "DEFAULT", *, version: str,
                   query_id: str | None = None) -> GraphInfo:
        """Count only the selected graph after WAL replay at the exact version."""
        if self._token is None:
            raise ValueError("graph info requires an operator credential")
        if graph != "DEFAULT" and not valid_export_graph_iri(graph):
            raise ValueError("expected DEFAULT or a named graph IRI")
        if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("expected an exact catalog version")
        if query_id is not None and (not isinstance(query_id, str)
                                     or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", query_id)):
            raise ValueError("invalid query identifier")
        url = self.endpoint.removesuffix("/sparql") + "/maintenance/info?" + urlencode({"graph": graph, "version": version})
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        try:
            media, content = self._request(Request(url, method="GET", headers=headers),
                maximum=8192, response_kind="graph info", strict_document=True, expected_status=200)
            if media != "application/json":
                raise ValueError("expected application/json")
            result = parse_graph_info(content, graph, version)
            return GraphInfo(result["graph"], version, result["triples"], result["wal_segments"])
        except (ValueError, TypeError, KeyError, RecursionError, IncompleteRead):
            raise ServiceError(200, "response_format", "invalid graph info receipt") from None

    def subclass_membership(self, data_graph: str, schema_graph: str, *, version: str,
                            query_id: str | None = None) -> SubclassMembership:
        """Read explicit IRI subclass membership from two named graphs at an exact catalog."""
        return self._membership_query(data_graph,schema_graph,version,query_id,route="subclass-membership",decode=parse_subclass_membership)

    def domain_range_membership(self, data_graph: str, schema_graph: str, *, version: str,
                                query_id: str | None = None) -> DomainRangeMembership:
        """Read direct-property domain/range types and subclass closure at an exact catalog."""
        return self._membership_query(data_graph,schema_graph,version,query_id,route="domain-range-membership",decode=parse_domain_range_membership)

    def subproperty_membership(self, data_graph: str, schema_graph: str, *, version: str,
                               query_id: str | None = None) -> SubpropertyMembership:
        """Read inherited domain/range types and subclass closure at an exact catalog."""
        return self._membership_query(data_graph,schema_graph,version,query_id,route="subproperty-membership",decode=parse_subproperty_membership)

    def equivalent_class_membership(self, data_graph: str, schema_graph: str, *, version: str,
                                   query_id: str | None = None) -> EquivalentClassMembership:
        """Read explicit named-class equivalence and subclass closure at an exact catalog."""
        return self._membership_query(data_graph,schema_graph,version,query_id,route="equivalent-class-membership",decode=parse_equivalent_class_membership)

    def _membership_query(self, data_graph, schema_graph, version, query_id, *, route, decode):
        if self._token is None:
            raise ValueError("subclass membership requires an operator credential")
        if not membership_graph(data_graph) or not membership_graph(schema_graph) or data_graph == schema_graph:
            raise ValueError("expected distinct named graph IRIs")
        if not isinstance(version,str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("expected an exact catalog version")
        if query_id is not None and (not isinstance(query_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",query_id)):
            raise ValueError("invalid query identifier")
        url=self.endpoint.removesuffix("/sparql")+"/maintenance/"+route+"?"+urlencode({
            "data":data_graph,"schema":schema_graph,"version":version})
        headers={"Accept":"application/json","Cache-Control":"no-cache"}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"]=query_id
        try:
            media,content=self._request(Request(url,method="GET",headers=headers),maximum=MEMBERSHIP_MAX_BYTES,
                response_kind="subclass membership",strict_document=True,expected_status=200)
            if media!="application/json":
                raise ValueError("expected application/json")
            return decode(content,data_graph,schema_graph,version)
        except (ValueError,TypeError,KeyError,RecursionError,IncompleteRead):
            raise ServiceError(200,"response_format","invalid subclass membership receipt") from None


    def graph_health(self, graph: str = "DEFAULT", *, version: str | None = None) -> GraphReadiness:
        """Probe one graph with an operator credential; pin an optional version.

        A stale version raises ServiceError(409, "stale_dataset", ...).
        Not-ready metadata results never carry a successful version or count.
        """
        if self._token is None:
            raise ValueError("graph health requires an operator credential")
        if graph != "DEFAULT" and not valid_export_graph_iri(graph):
            raise ValueError("expected DEFAULT or a named graph IRI")
        if version is not None and (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)):
            raise ValueError("invalid dataset version")
        params = {"graph": graph}
        if version is not None:
            params["version"] = version
        url = self.endpoint.removesuffix("/sparql") + "/maintenance/health?" + urlencode(params)
        name = None if graph == "DEFAULT" else graph
        def unique_fields(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError("duplicate graph readiness field")
                obj[key] = value
            return obj

        status = 0
        try:
            status, media, content = self._request(Request(url, method="GET", headers={"Accept": "application/json"}),
                maximum=_READINESS_MAX_BYTES, response_kind="graph readiness", readiness_probe=True)
            if media != "application/json":
                raise ValueError("expected application/json")
            data = json.loads(content, object_pairs_hook=unique_fields)
            if (not isinstance(data, dict) or data.get("scope") != "single_graph" or data.get("check") != "metadata"
                    or "graph" not in data or data["graph"] != name):
                raise ValueError("unexpected graph health scope")
            if status == 200:
                actual, count = data.get("version"), data.get("wal_segments")
                if (set(data) != {"status", "scope", "check", "graph", "version", "wal_segments"}
                        or data["status"] != "ready" or not isinstance(actual, str) or not _CATALOG_VERSION.fullmatch(actual)
                        or version is not None and actual != version or type(count) is not int or not 0 <= count < 2**64):
                    raise ValueError("invalid graph readiness")
                return GraphReadiness(name, True, version=actual, wal_segments=count)
            reason = data.get("reason")
            if (status != 503 or set(data) != {"status", "scope", "check", "graph", "reason"}
                    or data["status"] != "not_ready"
                    or reason not in {"metadata_unavailable", "probe_timeout", "probe_busy", "probe_failed"}):
                raise ValueError("invalid graph not-ready metadata")
            return GraphReadiness(name, False, reason=reason)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, IncompleteRead) as cause:
            raise ServiceError(status, "response_format", "invalid graph readiness response") from cause

    def validate_shacl(self, data_graph: str, shapes_graph: str, *,
                       version: str | None = None) -> ShaclReport:
        """Read-only validation as an operator; nonconformance is a report, not an error.

        Use DEFAULT for the default data graph and a distinct named shapes IRI.
        Supply a catalog version to reject intervening changes (409).
        """
        if self._token is None:
            raise ValueError("SHACL validation requires an operator credential")
        if ((data_graph != "DEFAULT" and not valid_export_graph_iri(data_graph))
                or not valid_export_graph_iri(shapes_graph) or data_graph == shapes_graph):
            raise ValueError("expected distinct data and named shapes graphs")
        if version is not None and (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)):
            raise ValueError("invalid dataset version")
        params = {"data": data_graph, "shapes": shapes_graph}
        if version is not None:
            params["version"] = version
        target = self.endpoint.removesuffix("/sparql") + "/maintenance/validate?" + urlencode(params)
        request = Request(target, method="GET", headers={"Accept": "application/json"})
        try:
            media, content = self._request(request, maximum=SHACL_REPORT_MAX_BYTES,
                                           response_kind="SHACL validation", expected_status=200,
                                           strict_document=True)
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_shacl_report(content, data_graph=None if data_graph == "DEFAULT" else data_graph,
                                       shapes_graph=shapes_graph, version=version)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, IncompleteRead) as cause:
            raise ServiceError(200, "response_format", "invalid SHACL validation response") from cause

    def preview_update(self, sparql: str, *, version: str, data_graph: str | None = None,
                       shapes_graph: str | None = None) -> UpdatePreview | UpdatePreviewRejection:
        """Preview a version-pinned update as an operator without publication.

        Requires the opt-in bounded Linux preview endpoint. Supply DEFAULT
        or a named data graph together with a separate named shapes graph
        to check the staged changes. A SHACL rejection is an explicit
        result without success counts; nothing is committed or retried.
        """
        if self._token is None:
            raise ValueError("update preview requires an operator credential")
        if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
            raise ValueError("invalid dataset version")
        if (data_graph is None) != (shapes_graph is None) or (
                shapes_graph is not None and ((data_graph != "DEFAULT" and not valid_export_graph_iri(data_graph))
                    or not valid_export_graph_iri(shapes_graph) or data_graph == shapes_graph)):
            raise ValueError("expected distinct data and named shapes graphs, or neither")
        if not isinstance(sparql, str) or not sparql.strip():
            raise ValueError("expected a nonempty SPARQL update")
        body = sparql.encode("utf-8")
        if len(body) > 1024 * 1024:
            raise ValueError("update preview request exceeds 1 MiB")
        params = {"version": version}
        if shapes_graph is not None:
            params.update(data=data_graph, shapes=shapes_graph)
        target = self.endpoint.removesuffix("/sparql") + "/maintenance/update-preview?" + urlencode(params)
        request = Request(target, data=body, method="POST",
                          headers={"Accept": "application/json", "Content-Type": "application/sparql-update; charset=utf-8"})
        try:
            media, content = self._request(request, maximum=SHACL_REPORT_MAX_BYTES,
                response_kind="update preview", expected_status=200, strict_document=True)
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_preview_response(content, version=version,
                data_graph=None if data_graph == "DEFAULT" else data_graph, shapes_graph=shapes_graph)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, IncompleteRead) as cause:
            raise ServiceError(200, "response_format", "invalid update preview response") from cause

    def wal_inventory(self, *, limit: int = 50,
                      cursor: GraphCatalogCursor | None = None) -> GraphWalPage:
        """Read WAL backlog as an operator, without opening or replaying graphs.

        Continue with next_cursor; discard prior pages on stale_dataset (409).
        Sizes are logical bytes of referenced segments, not disk allocation or
        a proof of recovery integrity. No maintenance is initiated.
        """
        if self._token is None:
            raise ValueError("WAL inventory requires an operator credential")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("graph catalog limit must be in 1..100")
        if cursor is not None and not isinstance(cursor, GraphCatalogCursor):
            raise TypeError("cursor must be a GraphCatalogCursor or None")
        offset = 0 if cursor is None else cursor.offset
        params: dict[str, int | str] = {"limit": limit}
        if cursor is not None:
            params.update(offset=offset, version=cursor.version)
        target = self.endpoint.removesuffix("/sparql") + "/maintenance/wal?" + urlencode(params)
        request = Request(target, method="GET", headers={"Accept": "application/json"})
        def unique_fields(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError("duplicate WAL inventory field")
                obj[key] = value
            return obj

        try:
            media, content = self._request(request, maximum=_CATALOG_MAX_BYTES,
                                           response_kind="WAL inventory", expected_status=200,
                                           strict_document=True)
            if media != "application/json":
                raise ValueError("expected application/json")
            page = json.loads(content, object_pairs_hook=unique_fields)
            if set(page) != {"version", "graphs", "wal_segments", "wal_logical_bytes", "next_offset"}:
                raise ValueError("unexpected WAL inventory fields")
            version, graphs, next_offset = page["version"], page["graphs"], page["next_offset"]
            segments, sizes = page["wal_segments"], page["wal_logical_bytes"]
            if (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)
                    or cursor is not None and version != cursor.version):
                raise ValueError("unexpected graph catalog version")
            if (not all(isinstance(v, list) for v in (graphs, segments, sizes))
                    or len(graphs) > limit or len(graphs) != len(segments) or len(graphs) != len(sizes)):
                raise ValueError("invalid WAL inventory entries")
            if not offset and (not graphs or graphs[0] is not None):
                raise ValueError("missing default graph")
            names = set()
            entries = []
            for i, (graph, count, size) in enumerate(zip(graphs, segments, sizes)):
                if i or offset:
                    if not isinstance(graph, str) or not _CATALOG_IRI_SCHEME.match(graph):
                        raise ValueError("invalid named graph")
                    graph.encode("utf-8", errors="strict")
                if (graph in names or type(count) is not int or not 0 <= count < 2**64
                        or type(size) is not int or not 0 <= size < 2**64
                        or count == 0 and size != 0):
                    raise ValueError("invalid WAL inventory entry")
                names.add(graph)
                entries.append(GraphWalEntry(graph, count, size))
            next_cursor = None
            if next_offset is not None:
                if type(next_offset) is not int or len(graphs) != limit or next_offset != offset + len(graphs):
                    raise ValueError("invalid graph catalog continuation")
                next_cursor = GraphCatalogCursor(version, next_offset)
            return GraphWalPage(version, tuple(entries), next_cursor)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid WAL inventory response") from cause

    def checkpoint_plan(self, *, mode: str = "full", min_wal_segments: int | None = None,
                        graph: str | None = None, version: str | None = None) -> CheckpointPlan:
        """Fetch an operator-only preview, not a maintenance operation.

        Omit graph for the whole catalog; use "DEFAULT" for the default graph.
        Supply version to reject an intervening catalog change.
        """
        if self._token is None:
            raise ValueError("checkpoint preview requires an operator credential")
        if mode not in ("full", "wal"):
            raise ValueError("checkpoint mode must be full or wal")
        floor = 2 if mode == "wal" else 1
        params: dict[str, int | str] = {"mode": mode}
        if min_wal_segments is not None:
            if type(min_wal_segments) is not int or not floor <= min_wal_segments <= 2147483647:
                raise ValueError("invalid minimum WAL segment count")
            params["min_wal_segments"] = floor = min_wal_segments
        if graph is not None:
            if graph != "DEFAULT" and not valid_export_graph_iri(graph):
                raise ValueError("expected DEFAULT or a named graph IRI")
            params["graph"] = graph
        if version is not None:
            if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
                raise ValueError("invalid dataset version")
            params["version"] = version
        target = self.endpoint.removesuffix("/sparql") + "/maintenance/checkpoint?" + urlencode(params)
        request = Request(target, method="GET", headers={"Accept": "application/json"})
        try:
            media, content = self._request(request, maximum=_CATALOG_MAX_BYTES,
                                           response_kind="checkpoint plan", expected_status=200, strict_document=True)
            if media != "application/json":
                raise ValueError("expected application/json")
            data = json.loads(content)
            scope = "wal_compaction_plan" if mode == "wal" else "checkpoint_plan"
            actual_version, count = data["version"], data["skipped_graphs"]
            if (data["scope"] != scope or not isinstance(actual_version, str)
                    or not _CATALOG_VERSION.fullmatch(actual_version)
                    or version is not None and actual_version != version
                    or type(data["min_wal_segments"]) is not int or data["min_wal_segments"] != floor
                    or type(count) is not int or count < 0):
                raise ValueError("unexpected checkpoint catalog, mode or threshold")
            selected = []
            names = set()
            entries = data["eligible_graphs"]
            if not isinstance(entries, list):
                raise ValueError("invalid checkpoint candidates")
            for entry in entries:
                name, segments = entry["graph"], entry["wal_segments"]
                if (name is not None and not valid_export_graph_iri(name)
                        or name in names or type(segments) is not int or segments < floor):
                    raise ValueError("invalid checkpoint candidate")
                if graph is not None and name != (None if graph == "DEFAULT" else graph):
                    raise ValueError("checkpoint candidate does not match requested graph")
                names.add(name)
                selected.append(CheckpointCandidate(name, segments))
            if graph is not None and len(selected) + count != 1:
                raise ValueError("invalid scoped graph count")
            limit = exceeded = None
            if mode == "wal":
                limit, exceeded = data["eligible_graph_limit"], data["graph_limit_exceeded"]
                if (type(limit) is not int or limit < 1 or type(exceeded) is not bool
                        or exceeded != (len(selected) > limit)):
                    raise ValueError("invalid WAL-only graph limit")
            elif "eligible_graph_limit" in data or "graph_limit_exceeded" in data:
                raise ValueError("unexpected WAL-only graph limit")
            return CheckpointPlan(actual_version, mode, floor, tuple(selected), count, limit, exceeded)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError, IncompleteRead) as cause:
            raise ServiceError(200, "response_format", "invalid checkpoint plan response") from cause

    def dataset_readiness(self) -> DatasetReadiness:
        """Probe managed metadata readiness without performing a query or write.

        A structured HTTP 503 is returned as a not-ready result. Authentication,
        authorization, transport and malformed responses remain errors.
        """
        url = self.endpoint.removesuffix("/sparql") + "/ready"
        request = Request(url, method="GET", headers={"Accept": "application/json"})
        try:
            status, media, content = self._request(request, maximum=_READINESS_MAX_BYTES,
                                                   response_kind="dataset readiness", readiness_probe=True)
        except (UnicodeDecodeError, IncompleteRead):
            raise ServiceError(0, "response_format", "incomplete or malformed dataset readiness response") from None
        keys = ("graphs", "named_graphs", "wal_segments")
        try:
            data = json.loads(content) if media == "application/json" else None
            if not isinstance(data, dict) or data.get("check") != "metadata":
                raise ValueError("expected a metadata readiness probe")
            if status == 503:
                reason = data.get("reason")
                if (data.get("status") != "not_ready" or not isinstance(reason, str)
                        or reason not in _NOT_READY_REASONS or any(k in data for k in (*keys, "version"))):
                    raise ValueError("invalid not-ready result")
                return DatasetReadiness(False, reason=reason)
            counts = {k: data.get(k) for k in keys}
            if (data.get("status") != "ready" or "reason" in data
                    or any(type(v) is not int or v < 0 for v in counts.values())
                    or counts["graphs"] != counts["named_graphs"] + 1):
                raise ValueError("invalid ready result")
            version = data.get("version")
            if "version" in data and (not isinstance(version, str) or not VERSION_TOKEN.fullmatch(version)):
                raise ValueError("invalid ready version")
            return DatasetReadiness(True, **counts, version=version)
        except (ValueError, RecursionError):
            raise ServiceError(status, "response_format", "invalid dataset readiness response") from None

    def list_queries(self) -> tuple[ActiveQuery, ...]:
        url = self.endpoint.removesuffix("/sparql") + "/queries"
        media, text = self._request(Request(url, method="GET"))
        if media != "application/json":
            raise ServiceError(200, "response_format", "expected a JSON query list")
        return tuple(ActiveQuery(**entry) for entry in json.loads(text)["queries"])

    def cancel(self, query_id: str) -> None:
        url = self.endpoint.removesuffix("/sparql") + "/queries/" + quote(query_id, safe="")
        self._request(Request(url, method="DELETE"))

    def retrieve(self, *, graph: str | None, text: str = "", vector: Sequence[float] | None = None,
                 filter_name: str | None = None, expand: str | None = None, limit: int = 10,
                 candidates: int = 32, vector_budget: int = 0, edges: int = 16, depth: int = 1,
                 query_id: str | None = None) -> EvidenceResult:
        """Request same-generation evidence from an explicitly configured graph.

        Use graph=None for the default graph and filter_name for a server
        registered alias, never a SPARQL query or a local file path.
        """
        if graph is not None and not isinstance(graph, str):
            raise TypeError("graph must be an absolute IRI or None")
        payload = {"graph": graph, "text": text, "limit": limit, "candidates": candidates,
                   "vector_budget": vector_budget, "edges": edges, "depth": depth}
        if vector is not None:
            values = list(islice(vector, 4097))
            if len(values) > 4096:
                raise ValueError("evidence vector exceeds 4096 dimensions")
            payload["vector"] = values
        if filter_name is not None:
            payload["filter"] = filter_name
        if expand is not None:
            payload["expand"] = expand
        h = {"Content-Type": "application/json"}
        if query_id is not None:
            h["X-TripleBit-Query-ID"] = query_id
        url = self.endpoint.removesuffix("/sparql") + "/retrieve"
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(body) > 128 * 1024:
            raise ValueError("evidence request exceeds 128 KiB")
        request = Request(url, data=body, headers=h)
        try:
            media, content = self._request(request, maximum=1024 * 1024, response_kind="evidence")
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_evidence(json.loads(content), None if graph is None else f"<{graph}>")
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid evidence response") from cause

    def _request(self, request, *, maximum=None, response_kind="response", local_read=False,
                 local_receipt=False, expected_status=None, strict_document=False, readiness_probe=False,
                 graph_version=None):
        send = urlopen
        if self._auth_opener is not None:
            # Recheck at send time: the existing endpoint attribute is mutable.
            if not request.full_url.startswith(self._auth_origin + "/v1/"):
                raise ValueError("authenticated requests must stay on their original local API")
            request.add_unredirected_header("Authorization", "Bearer " + self._token)
            send = self._auth_opener.open
        elif local_read:
            send = build_opener(ProxyHandler({}), _RejectRedirects("local reads")).open
        elif local_receipt:
            send = build_opener(ProxyHandler({}), _RejectRedirects("write receipt requests")).open
        elif readiness_probe:
            send = build_opener(_RejectRedirects("readiness probes")).open
        elif graph_version is not None:
            send = build_opener(_RejectRedirects("version-pinned graph reads")).open
        try:
            response = send(request, timeout=self.timeout)
        except HTTPError as exc:
            if readiness_probe and exc.code == 503:
                response = exc
            else:
                with exc:
                    if local_read or local_receipt or strict_document or readiness_probe:
                        # A generic HTTP error is not a typed problem from the API.
                        if (exc.headers.get("X-TripleBit-API-Version") != "1"
                                or exc.headers.get_content_type() != "application/json"):
                            raise ServiceError(exc.code, "response_format", "invalid local API error") from None
                        try:
                            body = exc.read(8193)
                            if len(body) > 8192:
                                raise ValueError("local API error exceeds 8192 bytes")
                            def unique_error_fields(pairs):
                                result = {}
                                for key, value in pairs:
                                    if key in result:
                                        raise ValueError("ambiguous error response")
                                    result[key] = value
                                return result
                            error = json.loads(body.decode("utf-8"), object_pairs_hook=unique_error_fields)
                            code, message = error["code"], error["message"]
                            if response_kind == "personalized rank":
                                # The existing connection-refusal drain's busy
                                # response precedes route authorization.
                                cache = exc.headers.get_all("Cache-Control")
                                length = exc.headers.get_all("Content-Length")
                                if (set(error) != {"code", "message"}
                                        or exc.headers.get_all("X-TripleBit-API-Version") != ["1"]
                                        or exc.headers.get_all("Content-Type") != ["application/json"]
                                        or length != [str(len(body))]
                                        or exc.headers.get_all("Transfer-Encoding")
                                        or exc.headers.get_all("Content-Encoding")
                                        or exc.headers.get_all("Location")
                                        or (cache != ["no-store"] and not (exc.code == 503 and code == "busy" and cache is None))):
                                    raise ValueError("invalid rank problem framing")
                            if not isinstance(code, str) or not isinstance(message, str):
                                raise ValueError("invalid error fields")
                            conflict_codes = ({"stale_dataset", "query_cancelled", "duplicate_query"}
                                              if response_kind == "personalized rank" else {"stale_dataset"})
                            if local_read and (exc.code == 409) != (code in conflict_codes):
                                raise ValueError("unexpected error status/code")
                        except (ValueError, KeyError, TypeError, RecursionError):
                            raise ServiceError(exc.code, "response_format", "invalid local API error") from None
                        if self._token is not None:
                            if local_read and response_kind in ("shortest path", "personalized rank"):
                                if "write_outcome" in error:
                                    raise ServiceError(exc.code, "response_format", f"invalid {response_kind} problem") from None
                                known = {
                                    400: {"exploration_parameters", "query_id"},
                                    401: {"unauthenticated"},
                                    403: {"forbidden", "host", "origin"},
                                    404: {"not_found", "graph_not_found"},
                                    409: {"stale_dataset"},
                                    413: {"result_too_large"},
                                    422: {"memory_budget"},
                                    500: {"engine_error"},
                                    503: {"busy", "audit_unavailable"},
                                    504: {"timeout"},
                                }
                                if response_kind == "personalized rank":
                                    known[400] = {"rank_parameters", "query_id"}
                                    known[409] = {"stale_dataset", "query_cancelled", "duplicate_query"}
                                if code not in known.get(exc.code, ()):
                                    raise ServiceError(exc.code, "http_error", f"HTTP {exc.code}") from None
                                message = f"{response_kind.capitalize()} failed: {code}"
                            else:
                                code = code.replace(self._token, "[redacted]")
                                message = message.replace(self._token, "[redacted]")
                        outcome = ("not_committed" if local_receipt and response_kind == "recorded write"
                                   and (exc.code, code) in ((409, "conflict"), (409, "stale_write_catalog"),
                                                           (409, "fenced_receipts_required"), (507, "storage_reserve"),
                                                           (503, "storage_probe_unavailable"))
                                   and error.get("write_outcome") == "not_committed" else None)
                        if local_receipt and response_kind == "guarded recorded write":
                            outcome = error.get("write_outcome")
                            if outcome not in (None, "not_committed", "unknown"):
                                raise ServiceError(exc.code, "response_format", "invalid guarded write error") from None
                        raise ServiceError(exc.code, code, message, write_outcome=outcome) from None
                    try:
                        error = json.load(exc)
                        code, message = error["code"], error["message"]
                    except (ValueError, KeyError, TypeError):
                        code, message = "http_error", exc.reason
                    if self._auth_opener is not None:
                        # A peer can echo a header in an error response; don't surface it.
                        code = str(code).replace(self._token, "[redacted]")
                        message = str(message).replace(self._token, "[redacted]")
                        raise ServiceError(exc.code, code, message) from None
                    raise ServiceError(exc.code, code, str(message)) from exc
        with response:
            if response.headers.get("X-TripleBit-API-Version") != "1":
                raise ServiceError(response.status, "version_mismatch", "expected TripleBit HTTP API v1")
            if (expected_status is not None and response.status != expected_status
                    or readiness_probe and response.status not in (200, 503)):
                raise ServiceError(response.status, "unexpected_status", "unexpected API response status")
            if graph_version is not None and response.headers.get_all(_GRAPH_RESPONSE_VERSION) != [graph_version]:
                raise ServiceError(response.status, "response_format", "missing or mismatched graph dataset version")
            content = response.read() if maximum is None else response.read(maximum + 1)
            if maximum is not None and len(content) > maximum:
                raise ServiceError(response.status, "response_too_large",
                                   f"{response_kind} response exceeds {maximum} bytes")
            if (strict_document or readiness_probe) and response.headers.get("Content-Length") is not None:
                # A bounded http.client read can return short bytes when a
                # fixed-length peer closes prematurely; never accept an incomplete document.
                declared = response.headers["Content-Length"]
                if not re.fullmatch(r"[0-9]{1,20}", declared) or int(declared) != len(content):
                    raise ServiceError(response.status, "response_format", f"truncated or invalid {response_kind} response")
            if response_kind == "personalized rank" and (
                    response.headers.get_all("X-TripleBit-API-Version") != ["1"]
                    or response.headers.get_all("Content-Type") != ["application/json"]
                    or response.headers.get_all("Content-Length") != [str(len(content))]
                    or response.headers.get_all("Transfer-Encoding")
                    or response.headers.get_all("Content-Encoding")
                    or response.headers.get_all("Location")
                    or response.headers.get_all("Cache-Control") != ["no-store"]):
                raise ServiceError(response.status, "response_format", "invalid personalized rank response framing")
            decoded = response.headers.get_content_type(), content.decode("utf-8")
            return (response.status, *decoded) if readiness_probe else decoded

    def explain(self, sparql: str) -> str:
        """Return a managed dataset's estimated SPARQL query plan without executing it.

        The plan is bounded UTF-8 text, not an execution profile or a pinned
        snapshot. Use the original local API, optionally with its credential.
        The SDK sends a single POST, without proxy, redirect or fallback to
        query execution.
        """
        if not isinstance(sparql, str):
            raise TypeError("expected a SPARQL query string")
        if not 1 <= len(sparql) <= _EXPLAIN_MAX_BYTES:
            raise ValueError("EXPLAIN query must be 1..1048576 UTF-8 bytes")
        try:
            body = sparql.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("expected valid UTF-8 SPARQL query") from None
        if len(body) > _EXPLAIN_MAX_BYTES:
            raise ValueError("EXPLAIN query must be 1..1048576 UTF-8 bytes")
        if not self.endpoint.endswith("/v1/sparql"):
            raise ValueError("EXPLAIN requires the original local SPARQL endpoint")
        origin = self.endpoint.removesuffix("/v1/sparql")
        match = self._local_origin_match(origin)
        if (not match or match[1] != origin or int(match[2]) > 65535
                or self._auth_origin is not None and self._auth_origin != origin):
            raise ValueError("EXPLAIN requires the selected numeric loopback origin with the original explicit port")
        headers = {"Accept": "text/plain", "Content-Type": "application/sparql-query; charset=utf-8",
                   "Content-Length": str(len(body)), "Connection": "close", "Cache-Control": "no-cache"}
        if self._token is not None:
            headers["Authorization"] = "Bearer " + self._token
        connection = self._one_shot_connection(int(match[2]))
        status = 0
        try:
            connection.request("POST", "/v1/explain", body=body, headers=headers)
            with connection.getresponse() as response:
                status, fields = response.status, response.headers
                if fields.get_all("X-TripleBit-API-Version") != ["1"]:
                    raise ServiceError(status, "version_mismatch", "expected TripleBit HTTP API v1")
                if status != 200 and not any(code == status for code, _ in _EXPLAIN_PROBLEMS):
                    raise ServiceError(status, "http_status", f"unexpected HTTP status {status}")
                lengths = fields.get_all("Content-Length") or []
                expected = "text/plain" if status == 200 else "application/json"
                if (fields.get_all("Location") or fields.get_all("Transfer-Encoding")
                        or fields.get_all("Content-Encoding") or len(lengths) != 1
                        or not re.fullmatch(r"[0-9]{1,10}", lengths[0])
                        or len(fields.get_all("Content-Type") or []) != 1
                        or fields.get_content_type() != expected):
                    raise ServiceError(status, "response_format", "invalid query plan response")
                length = int(lengths[0])
                if status == 200 and length == 0:
                    raise ServiceError(status, "response_format", "empty query plan response")
                if length > (_EXPLAIN_MAX_BYTES if status == 200 else 8192):
                    raise ServiceError(status, "response_too_large", "query plan response exceeds its byte limit")
                raw = response.read(length + 1)
                if len(raw) != length:
                    raise ServiceError(status, "response_format", "invalid query plan response")
                text = raw.decode("utf-8")
                if status == 200:
                    return text

                def unique_object(pairs):
                    result = {}
                    for key, value in pairs:
                        if key in result:
                            raise ValueError("duplicate query plan problem field")
                        result[key] = value
                    return result

                try:
                    problem = json.loads(text, object_pairs_hook=unique_object)
                    if (type(problem) is not dict or set(problem) != {"code", "message"}
                            or type(problem["code"]) is not str or type(problem["message"]) is not str):
                        raise ValueError("invalid query plan problem")
                except (ValueError, TypeError, KeyError, RecursionError):
                    raise ServiceError(status, "response_format", "invalid query plan problem") from None
                code = problem["code"]
                if (status, code) in _EXPLAIN_PROBLEMS:
                    raise ServiceError(status, code, f"query plan failed: {code}")
                raise ServiceError(status, "http_status", f"unexpected HTTP status {status}")
        except TimeoutError:
            raise ServiceError(status, "timeout", "query plan request timed out") from None
        except (UnicodeError, IncompleteRead):
            raise ServiceError(status, "response_format", "incomplete or malformed query plan response") from None
        except (OSError, HTTPException):
            raise ServiceError(status, "transport", "query plan connection failed") from None
        finally:
            connection.close()

    def export_default_query_tsv(self, sparql: str, *, version: str,
                                 query_id: str | None = None) -> VerifiedBulkExport:
        """Return a verified, bounded TSV stream for the physical default graph.

        Requires the opt-in managed export profile and broad local read or
        operator credential. Use the returned result as a context manager.
        No automatic retries or query scope changes.
        """
        return self._export_query_tsv(None, sparql, version, query_id)

    def export_named_query_tsv(self, iri: str, sparql: str, *, version: str,
                               query_id: str | None = None) -> VerifiedBulkExport:
        """Like the default export, but for exactly one registered named graph."""
        if not valid_export_graph_iri(iri):
            raise ValueError("expected one raw registered named graph IRI")
        return self._export_query_tsv(iri, sparql, version, query_id)

    def _export_query_tsv(self, graph, sparql, version, query_id):
        origin = self._auth_origin
        if origin is None or not valid_api_token(self._token) or self.endpoint != origin + "/v1/sparql":
            raise ValueError("bulk export requires the original broad local read or operator credential")
        match = self._local_origin_match(origin)
        if not match or match[1] != origin or int(match[2]) > 65535:
            raise ValueError("bulk export requires the selected numeric loopback origin")
        try:
            return _bulk_export_query(int(match[2]), self._token, self._tls_context,
                                      self.timeout, graph, sparql, version, query_id)
        except _BulkExportFailure as exc:
            raise ServiceError(exc.status, exc.code, "Bulk export failed: " + exc.code) from None

    def query(self, sparql: str, *, query_id: str | None = None,
              default_graph_uris: Sequence[str] = (),
              named_graph_uris: Sequence[str] = ()) -> Table | bool | str:
        """Run a read, optionally scoped to registered graph IRIs on a managed service.

        Nonempty selectors replace any FROM or FROM NAMED clauses in sparql.
        They are graph names, not URLs to fetch. With no selectors the full
        existing query behavior and result types are unchanged.
        """
        parameters = []
        for key, graph_uris in (("default-graph-uri", default_graph_uris),
                                ("named-graph-uri", named_graph_uris)):
            if isinstance(graph_uris, (str, bytes, bytearray)):
                raise TypeError("pass a sequence of graph IRI strings, not a single string")
            for uri in graph_uris:
                if not isinstance(uri, str):
                    raise TypeError("graph selectors must be IRI strings")
                if len(parameters) == 16:
                    raise ValueError("expected at most 16 graph selectors")
                parameters.append((key, uri))
        if parameters:
            media, text = self._post("query", sparql, query_id, parameters=parameters)
        else:
            media, text = self._post("query", sparql, query_id)
        if media == "application/sparql-results+json":
            return json.loads(text)["boolean"]
        if media == "application/n-triples":
            return text
        if media != "text/tab-separated-values":
            raise ServiceError(200, "response_format", "unknown query response format")
        lines = text.removesuffix("\n").split("\n")
        columns = tuple(word[1:] for word in lines[0].split("\t")) if lines[0] else ()
        rows = tuple(tuple(value or None for value in line.split("\t")) if columns else () for line in lines[1:])
        return Table(columns, rows)

    def update(self, sparql: str) -> None:
        self._post("update", sparql)


    def _receipt_origin(self) -> str:
        if not self.endpoint.endswith("/v1/sparql"):
            raise ValueError("write receipts require the original local SPARQL endpoint")
        origin = self.endpoint.removesuffix("/v1/sparql")
        match = self._local_origin_match(origin)
        if not match or match[1] != origin or int(match[2]) > 65535:
            raise ValueError("write receipts require the selected numeric loopback origin with an explicit port")
        return origin

    def begin_staged_transaction(self, plan: "StagedUpdatePlan", *, reconcile: bool = False) -> "StagedTransaction":
        """Start or explicitly restage an immutable SPARQL update plan.

        This issues one BEGIN only. Append each pinned sequence, commit
        and rollback explicitly on the returned session. Set reconcile=True
        after a previously uncertain commit; no refusal can resolve that
        earlier ambiguity. The SDK never automatically retries or rebases.
        """
        from .staged_client import begin_staged_transaction
        return begin_staged_transaction(self, plan, reconcile=reconcile)

    def update_recorded(self, sparql: str, *, request_id: str) -> None:
        """Submit a recorded write once. Keep request_id before calling.

        A confirmed pre-publication conflict raises RecordedWriteConflict.
        A network failure or unverified response raises WriteOutcomeUnknown.
        The SDK never retries the POST. Retain the same ID and exact body.
        """
        self._send_recorded_update(sparql, request_id=request_id)

    def update_recorded_at(self, sparql: str, *, request_id: str, expected_version: str) -> None:
        """Replay an existing receipt or submit once at the exact original catalog version.

        Obtain the version from write_receipt_usage before the first attempt.
        Persist it with the ID and exact request body. Never refresh the version or
        fall back to update_recorded merely because the earlier outcome is unknown.
        A stale_write_catalog response rejects this attempt; it does not establish
        whether the request was committed on the history preceding a restore.
        """
        if not isinstance(expected_version, str) or not _CATALOG_VERSION.fullmatch(expected_version):
            raise ValueError("expected the original dataset catalog version")
        self._send_recorded_update(sparql, request_id=request_id, expected_version=expected_version)

    def update_recorded_validated_at(self, sparql: str, *, request_id: str, expected_version: str,
                                     data_graph: str, shapes_graph: str) -> WriteReceipt | GuardedWriteRejection:
        """Submit one guarded recorded write to the opt-in local Linux service.

        Preserve the exact original update, version, scope and request ID.
        A SHACL rejection returns a structured finding, not a commit receipt.
        Lost or unverified outcomes raise WriteOutcomeUnknown. The SDK never
        retries the write; use the original ID to inspect its stored receipt.
        """
        if self._token is None:
            raise ValueError("guarded recorded write requires a write credential")
        _validate_write_id(request_id)
        if not isinstance(expected_version, str) or not _CATALOG_VERSION.fullmatch(expected_version):
            raise ValueError("expected the original dataset catalog version")
        if ((data_graph != "DEFAULT" and not valid_export_graph_iri(data_graph))
                or not valid_export_graph_iri(shapes_graph) or data_graph == shapes_graph):
            raise ValueError("expected distinct data and named shapes graphs")
        if not isinstance(sparql, str) or not sparql.strip():
            raise ValueError("expected a nonempty SPARQL update")
        body = sparql.encode("utf-8")
        if len(body) > 1024 * 1024:
            raise ValueError("guarded update request exceeds 1 MiB")
        origin = self._receipt_origin()
        if origin != self._auth_origin:
            raise ValueError("guarded write requires the original authenticated local API")
        params = urlencode({"data": data_graph, "shapes": shapes_graph})
        request = Request(origin + "/v1/guarded-recorded-sparql?" + params, data=body, method="POST",
                          headers={"Accept": "application/json", "Content-Type": "application/sparql-update; charset=utf-8",
                                   "X-TripleBit-Write-ID": request_id, _WRITE_EXPECT_VERSION: expected_version})
        try:
            media, content = self._request(request, maximum=SHACL_REPORT_MAX_BYTES, local_receipt=True,
                response_kind="guarded recorded write", expected_status=200, strict_document=True)
        except ServiceError as error:
            if ((error.status, error.code) in _GUARDED_WRITE_REJECTIONS and error.write_outcome in (None, "not_committed")
                    or (error.status, error.code, error.write_outcome) in (
                        (409, "stale_write_catalog", "not_committed"),
                        (507, "storage_reserve", "not_committed"),
                        (503, "storage_probe_unavailable", "not_committed"))):
                raise ServiceError(error.status, error.code, "guarded write rejected by the service",
                                   write_outcome="not_committed") from None
            cause = error.code if error.code in ("guarded_write_timeout", "guarded_write_unknown", "redirect_refused",
                "response_format", "version_mismatch", "unexpected_status", "response_too_large") else "unconfirmed_rejection"
            raise WriteOutcomeUnknown(request_id, error.status, cause) from None
        except (OSError, HTTPException, UnicodeError) as error:
            raise WriteOutcomeUnknown(request_id) from error
        try:
            def unique(pairs):
                obj = {}
                for key, value in pairs:
                    if key in obj:
                        raise ValueError("duplicate guarded result field")
                    obj[key] = value
                return obj
            if media != "application/json":
                raise ValueError("expected application/json")
            doc = json.loads(content, object_pairs_hook=unique)
            if not isinstance(doc, dict) or doc.get("request_id") != request_id:
                raise ValueError("unexpected guarded request ID")
            if doc.get("status") == "rejected":
                data = None if data_graph == "DEFAULT" else data_graph
                if (set(doc) != {"status", "request_id", "version", "data_graph", "shapes_graph",
                                "shacl_conforms", "results"} or doc["version"] != expected_version
                        or doc["data_graph"] != data or doc["shapes_graph"] != shapes_graph
                        or doc["shacl_conforms"] is not False):
                    raise ValueError("unexpected guarded rejection")
                report = decode_shacl_report(json.dumps({"version": expected_version, "conforms": False,
                    "data_graph": data, "shapes_graph": shapes_graph, "results": doc["results"]}),
                    version=expected_version, data_graph=data, shapes_graph=shapes_graph)
                return GuardedWriteRejection(request_id, report)
            if (set(doc) != {"status", "request_id", "previous_version", "committed_version", "inserted", "deleted"}
                    or doc["status"] != "committed" or doc["previous_version"] != expected_version
                    or not isinstance(doc["committed_version"], str) or not _CATALOG_VERSION.fullmatch(doc["committed_version"])
                    or doc["committed_version"] == expected_version
                    or not all(type(doc[k]) is int and 0 <= doc[k] < 2**64 for k in ("inserted", "deleted"))):
                raise ValueError("unexpected guarded write receipt")
            return WriteReceipt(request_id, expected_version, doc["committed_version"], doc["inserted"], doc["deleted"])
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as error:
            raise WriteOutcomeUnknown(request_id, 200, "response_format") from None

    def _send_recorded_update(self, sparql: str, *, request_id: str, expected_version: str | None = None) -> None:
        _validate_write_id(request_id)
        origin = self._receipt_origin()
        body = sparql.encode("utf-8")
        if not body or len(body) > 1024 * 1024:
            raise ValueError("recorded update must contain 1 to 1048576 UTF-8 bytes")
        route = "/v1/sparql" if expected_version is None else "/v1/recorded-sparql"
        headers = {"Content-Type": "application/sparql-update", "X-TripleBit-Write-ID": request_id}
        if expected_version is not None:
            headers[_WRITE_EXPECT_VERSION] = expected_version
        request = Request(origin + route, data=body, method="POST", headers=headers)
        try:
            _, content = self._request(request, maximum=_WRITE_RECEIPT_MAX_BYTES, local_receipt=True,
                                       response_kind="recorded write", expected_status=204)
            if content:
                raise ServiceError(204, "response_format", "unexpected recorded write response body")
        except ServiceError as error:
            if (error.status, error.code, error.write_outcome) == (409, "conflict", "not_committed"):
                raise RecordedWriteConflict(request_id, str(error)) from error
            reserve_refusal = (error.write_outcome == "not_committed" and
                               (error.status, error.code) in ((507, "storage_reserve"),
                                                              (503, "storage_probe_unavailable")))
            if ((error.status >= 500 and not reserve_refusal and (error.status, error.code) not in (
                    (503, "busy"), (504, "write_admission_timeout"), (507, "write_receipt_capacity")))
                    or error.code in ("redirect_refused", "response_format", "version_mismatch",
                                      "unexpected_status", "response_too_large")):
                raise WriteOutcomeUnknown(request_id, error.status, error.code) from error
            raise
        except (OSError, HTTPException, UnicodeError) as error:
            raise WriteOutcomeUnknown(request_id) from error

    def write_receipt(self, request_id: str) -> WriteReceipt | None:
        """Return a committed receipt, or None if one was not observed.

        None is not evidence that the update failed or will not commit later.
        Authorization, protocol errors and a disabled endpoint raise normally.
        """
        _validate_write_id(request_id)
        origin = self._receipt_origin()
        request = Request(origin + "/v1/write-receipts/" + request_id,
                          headers={"Accept": "application/json", "Cache-Control": "no-cache"}, method="GET")
        try:
            media, content = self._request(request, maximum=_WRITE_RECEIPT_MAX_BYTES, local_receipt=True,
                                           response_kind="write receipt", expected_status=200)
        except ServiceError as error:
            if (error.status, error.code) == (404, "receipt_not_observed"):
                return None
            raise
        try:
            if media != "application/json":
                raise ValueError("expected application/json")
            data = json.loads(content)
            if data["status"] != "committed" or data["request_id"] != request_id:
                raise ValueError("unexpected receipt status or ID")
            previous, committed = data["previous_version"], data["committed_version"]
            if (not all(isinstance(v, str) and _CATALOG_VERSION.fullmatch(v) for v in (previous, committed))
                    or previous == committed):
                raise ValueError("invalid receipt catalog version")
            inserted, deleted = data["inserted"], data["deleted"]
            if not all(type(count) is int and 0 <= count < (1 << 64) for count in (inserted, deleted)):
                raise ValueError("invalid receipt change counters")
            return WriteReceipt(request_id, previous, committed, inserted, deleted)
        except (ValueError, TypeError, KeyError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid write receipt response") from cause


    def active_receipts(self, *, limit: int = 50, after: str | None = None,
                        version: str | None = None) -> ActiveReceiptPage:
        """Read an operator-only page. Continue using next_after and usage.version.

        A stale catalog raises ServiceError; no implicit restart or data change.
        Cold receipts, bodies and digests are not included.
        """
        if self._token is None:
            raise ValueError("active receipt listing requires an operator credential")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be in 1..100")
        if version is not None and (not isinstance(version,str) or not _CATALOG_VERSION.fullmatch(version)):
            raise ValueError("invalid catalog version")
        if after is not None:
            _validate_write_id(after)
            if version is None:
                raise ValueError("receipt cursor requires an exact catalog version")
        params={"limit": str(limit)}
        if after is not None: params["after"]=after
        if version is not None: params["version"]=version
        url=self._receipt_origin()+"/v1/maintenance/active-receipts?"+urlencode(params)
        request=Request(url,method="GET",headers={"Accept":"application/json","Cache-Control":"no-cache"})
        try:
            media,content=self._request(request,maximum=ACTIVE_RECEIPT_PAGE_MAX_BYTES,local_receipt=True,
                response_kind="active receipt page",strict_document=True,expected_status=200)
            if media!="application/json":
                raise ValueError("expected application/json")
            data=parse_active_receipts(content,limit,after,version)
            u=data["receipt_usage"]
            return ActiveReceiptPage(WriteReceiptUsage(u["version"],u["used"],u["limit"],u["remaining"]),
                tuple(WriteReceipt(r["request_id"],r["previous_version"],r["committed_version"],
                                   r["inserted"],r["deleted"]) for r in data["receipts"]),data["next_after"])
        except (ValueError,TypeError,KeyError,RecursionError,IncompleteRead) as cause:
            raise ServiceError(200,"response_format","invalid active receipt page") from cause

    def write_receipt_usage(self) -> WriteReceiptUsage:
        """Get the live committed usage using an authorized local service.

        A receipt-monitor credential is sufficient; it does not need write
        access. The admission limit can be below usage after a quota reset or
        restore, in which case remaining is zero. Authorization and a disabled
        endpoint raise normally; neither is interpreted as empty capacity.
        """
        origin = self._receipt_origin()
        request = Request(origin + "/v1/write-receipts",
                          headers={"Accept": "application/json", "Cache-Control": "no-cache"}, method="GET")
        media, content = self._request(request, maximum=_WRITE_RECEIPT_MAX_BYTES, local_receipt=True,
                                       response_kind="write receipt usage", expected_status=200)
        try:
            if media != "application/json":
                raise ValueError("expected application/json")
            data = json.loads(content)
            version = data["version"]
            if not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version):
                raise ValueError("invalid receipt catalog version")
            used, limit, remaining = data["used"], data["limit"], data["remaining"]
            if not all(type(n) is int and 0 <= n < (1 << 64) for n in (used, limit, remaining)):
                raise ValueError("invalid receipt usage counters")
            if not limit or remaining != max(limit - used, 0):
                raise ValueError("inconsistent receipt usage")
            return WriteReceiptUsage(version, used, limit, remaining)
        except (ValueError, TypeError, KeyError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid write receipt usage response") from cause
