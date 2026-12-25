"""Explicit, immutable staged SPARQL update plans for the local HTTP API."""
from dataclasses import dataclass, field
from hashlib import sha256
from http.client import HTTPException
import json
import re
import ssl

from .auth import valid_api_token
from .client import ServiceError
from . import staged_transactions as stage

_RESPONSE_LIMIT = 8192
_ID = re.compile(r"[0-9a-f]{32}")
_LENGTH = re.compile(r"0|[1-9][0-9]{0,9}")


@dataclass(frozen=True)
class StagedUpdatePlan:
    """The exact original byte fragments and catalog fence, with no credentials.

    Keep the plan before sending any requests. Every fragment is transmitted
    as supplied: the SDK inserts no separator and performs no normalization.
    """
    request_id: str
    expected_version: str
    fragments: tuple[str | bytes, ...] | list[str | bytes] = field(repr=False)
    script_sha256: str = field(init=False)
    byte_count: int = field(init=False)
    _prefixes: tuple = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if type(self.request_id) is not str or not _ID.fullmatch(self.request_id):
            raise ValueError("expected a lowercase 32-hex transaction ID")
        if not stage.valid_version(self.expected_version):
            raise ValueError("expected the original canonical catalog version")
        if type(self.fragments) not in (list, tuple):
            raise ValueError("expected 1..32 UTF-8 update fragments")
        source = tuple(self.fragments[:stage.MAX_CHUNKS + 1])
        if not 1 <= len(source) <= stage.MAX_CHUNKS:
            raise ValueError("expected 1..32 UTF-8 update fragments")
        digest, fragments, size = sha256(), [], 0
        prefixes = [(0, digest.hexdigest())]
        for fragment in source:
            valid = False
            try:
                if type(fragment) is str and 1 <= len(fragment) <= stage.MAX_CHUNK_BYTES:
                    fragment = fragment.encode("utf-8")
                if type(fragment) is bytes and 1 <= len(fragment) <= stage.MAX_CHUNK_BYTES:
                    fragment.decode("utf-8")
                    valid = True
            except UnicodeError:
                pass
            if not valid:
                # Do not retain UnicodeError's original input in an
                # exception chain, even if a caller inspects its context.
                raise ValueError("each fragment must be 1..65536 valid UTF-8 bytes")
            size += len(fragment)
            if size > stage.MAX_SCRIPT_BYTES:
                raise ValueError("complete transaction script exceeds 1 MiB")
            digest.update(fragment)
            fragments.append(fragment)
            prefixes.append((size, digest.hexdigest()))
        object.__setattr__(self, "fragments", tuple(fragments))
        object.__setattr__(self, "script_sha256", digest.hexdigest())
        object.__setattr__(self, "byte_count", size)
        object.__setattr__(self, "_prefixes", tuple(prefixes))


@dataclass(frozen=True)
class StagedTransactionStatus:
    """Volatile staging metadata, not a native receipt or commit proof."""
    request_id: str
    expected_version: str
    operations: int
    script_sha256: str
    bytes: int
    state: str
    ever_submitted: bool
    expires_in_ms: int


class _StagedError(ServiceError):
    def __init__(self, plan, phase, status, code, message, *, write_outcome=None, sequence=None):
        super().__init__(status, code, message, write_outcome=write_outcome)
        self.request_id = plan.request_id
        self.expected_version = plan.expected_version
        self.script_sha256 = plan.script_sha256
        self.phase = phase
        self.sequence = sequence


class StagedTransactionRejected(_StagedError):
    """The service refused this specific request, not necessarily earlier attempts."""
    def __init__(self, plan, phase, status, code, *, sequence=None):
        super().__init__(plan, phase, status, code, "staged transaction request refused",
                         write_outcome="not_committed" if phase == "commit" else None, sequence=sequence)


class StagedTransactionStateUnknown(_StagedError):
    """A staging response was unverified; no native write was requested by this action."""
    def __init__(self, plan, phase, status=0, cause_code="transport_error", *, sequence=None):
        super().__init__(plan, phase, status, "transaction_state_unknown",
                         "staging state unknown; preserve the exact plan and inspect or repeat that action",
                         sequence=sequence)
        self.cause_code = cause_code


class StagedTransactionOutcomeUnknown(_StagedError):
    """A commit may have published. Reconcile only the exact original plan."""
    def __init__(self, plan, status=0, cause_code="transport_error"):
        super().__init__(plan, "commit", status, "transaction_outcome_unknown",
                         "transaction outcome unknown; explicitly replay only the original ID, version and exact fragments",
                         write_outcome="unknown")
        self.cause_code = cause_code


# Only these recognized pre-dispatch failures can prove that a request was
# refused. Generic HTTP errors and unrecognized native outcomes are unknown.
_PRE_DISPATCH = frozenset({
    (400, "transaction_parameters"), (400, "transaction_sequence"), (400, "encoding"),
    (400, "truncated"), (400, "write_request_id"), (401, "unauthenticated"),
    (403, "forbidden"), (403, "host"), (403, "origin"), (403, "read_only"),
    (404, "not_found"), (409, "transaction_conflict"), (409, "transaction_manifest"),
    (411, "length_required"), (413, "request_too_large"), (413, "transaction_capacity"),
    (415, "content_type"), (503, "transaction_capacity"), (503, "audit_unavailable"),
    (503, "busy"), (504, "timeout"),
})
_NATIVE_REFUSALS = frozenset({
    (400, "invalid_sparql"), (409, "write_request_mismatch"), (409, "stale_write_catalog"),
    (409, "conflict"), (409, "fenced_receipts_required"), (409, "graph_exists"),
    (503, "storage_probe_unavailable"), (504, "write_admission_timeout"),
    (507, "storage_reserve"), (507, "write_receipt_capacity"),
})
_FIELDS = {"request_id", "expected_version", "operations", "script_sha256", "bytes",
           "state", "ever_submitted", "expires_in_ms"}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _manifest(plan, obj, phase, status, sequence=None):
    fields = _FIELDS | ({"token"} if phase == "begin" else set())
    if type(obj) is not dict or set(obj) != fields:
        raise ValueError
    if (obj["request_id"] != plan.request_id or obj["expected_version"] != plan.expected_version
            or type(obj["operations"]) is not int or not 0 <= obj["operations"] <= len(plan.fragments)
            or type(obj["bytes"]) is not int or not isinstance(obj["script_sha256"], str)
            or (obj["bytes"], obj["script_sha256"]) != plan._prefixes[obj["operations"]]
            or obj["state"] not in ("staging", "frozen", "committing")
            or type(obj["ever_submitted"]) is not bool
            or type(obj["expires_in_ms"]) is not int or not 0 <= obj["expires_in_ms"] <= stage.TTL_SECONDS * 1000):
        raise ValueError
    if (obj["state"] == "staging" and obj["ever_submitted"]
            or obj["state"] in ("frozen", "committing") and obj["operations"] != len(plan.fragments)
            or phase == "begin" and status == 201 and (
                obj["operations"] != 0 or obj["state"] != "staging")
            or phase == "append" and obj["operations"] <= sequence):
        raise ValueError
    token = obj.get("token")
    if phase == "begin" and not valid_api_token(token):
        raise ValueError
    return token, StagedTransactionStatus(**{name: obj[name] for name in _FIELDS})


def _origin(client):
    if client._token is None or not valid_api_token(client._token):
        raise ValueError("staged transactions require the original authenticated local API")
    origin = client._receipt_origin()
    if origin != client._auth_origin:
        raise ValueError("staged transactions require the original authenticated local API")
    context = client._tls_context
    if origin.startswith("https://"):
        if (context is None or not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED
                or context.minimum_version < ssl.TLSVersion.TLSv1_2):
            raise ValueError("staged transactions require verified local TLS")
    elif context is not None:
        raise ValueError("staged transactions cannot change their original HTTP(S) transport")
    return origin


class StagedTransaction:
    """Opaque local staging session; all actions are explicit, single-shot calls.

    This handle is intended for sequential use. There is no automatic
    transaction context manager, retry, refreshing a catalog fence, or
    independent receipt query.
    """
    __slots__ = ("_client", "_origin", "_bearer", "_tls_context", "_session_token", "_plan",
                 "_uncertain", "_acknowledged")

    def __init__(self, client, origin, plan, reconcile):
        self._client = client
        self._origin = origin
        self._bearer = client._token
        self._tls_context = client._tls_context
        self._plan = plan
        self._session_token = None
        self._uncertain = reconcile
        self._acknowledged = False

    @property
    def plan(self):
        return self._plan

    def __repr__(self):
        return f"StagedTransaction(request_id={self.plan.request_id!r}, expected_version={self.plan.expected_version!r})"

    def _unknown(self, phase, status=0, cause="transport_error", sequence=None):
        if phase == "commit":
            return StagedTransactionOutcomeUnknown(self.plan, status, cause)
        return StagedTransactionStateUnknown(self.plan, phase, status, cause, sequence=sequence)

    def _error(self, response, phase, obj, sequence):
        status = response.status
        if (type(obj) is not dict or set(obj) not in ({"code", "message"}, {"code", "message", "write_outcome"})
                or type(obj["code"]) is not str or type(obj["message"]) is not str
                or "write_outcome" in obj and obj["write_outcome"] not in ("not_committed", "unknown")):
            raise self._unknown(phase, status, "response_format", sequence)
        code, outcome = obj["code"], obj.get("write_outcome")
        known = ((status, code) in _PRE_DISPATCH and outcome in (None, "not_committed")
                 or phase == "commit" and (status, code) in _NATIVE_REFUSALS and outcome == "not_committed")
        if (status, code) == (503, "busy") and response.headers.get_all("Retry-After") != ["1"]:
            known = False
        if known:
            if phase == "commit" and (self._uncertain or
                    (status, code) == (503, "busy") and obj["message"] == "transaction commit already in flight"):
                # Another holder of the same session may have dispatched.
                # An explicit busy acknowledgement refuses this attempt,
                # not the competing attempt on the identical plan.
                raise self._unknown(phase, status, code)
            raise StagedTransactionRejected(self.plan, phase, status, code, sequence=sequence)
        cause = ("transaction_outcome_unknown" if (status, code) == (503, "transaction_outcome_unknown")
                 else code if (status, code) in _NATIVE_REFUSALS and outcome == "unknown"
                 else "unconfirmed_rejection")
        raise self._unknown(phase, status, cause, sequence)

    def _exchange(self, phase, *, data=None, sequence=None):
        # Recheck the public endpoint and private credential/transport at
        # dispatch. Never redirect, use a proxy or fall back to HTTP.
        if (_origin(self._client) != self._origin or self._client._token != self._bearer
                or self._client._tls_context is not self._tls_context):
            raise ValueError("staged transaction cannot change its original local origin or credential")
        path = stage.ROUTE
        method = "POST"
        headers = {"Authorization": "Bearer " + self._bearer, "Accept": "application/json"}
        if phase != "begin":
            path += "/" + self.plan.request_id
            headers[stage.TOKEN_HEADER] = self._session_token
        if phase == "append":
            path += "/operations"
            headers[stage.SEQUENCE_HEADER] = str(sequence)
            headers["Content-Type"] = "application/sparql-update"
        elif phase == "commit":
            path += "/commit"
        elif phase == "status":
            method = "GET"
        elif phase == "rollback":
            method = "DELETE"
        if phase in ("begin", "commit"):
            headers["Content-Type"] = "application/json"
        expected = (200, 201) if phase == "begin" else (204,) if phase in ("commit", "rollback") else (200,)
        status = 0
        connection = None
        failure = None
        try:
            connection = self._client._one_shot_connection(int(self._origin.rsplit(":", 1)[1]))
            connection.request(method, path, body=data, headers=headers)
            with connection.getresponse() as response:
                status = response.status
                headers = response.headers
                if headers.get_all("X-TripleBit-API-Version") != ["1"]:
                    raise self._unknown(phase, status, "version_mismatch", sequence)
                if 300 <= status < 400:
                    raise self._unknown(phase, status, "redirect_refused", sequence)
                if any(headers.get_all(name) for name in ("Transfer-Encoding", "Content-Encoding", "Location")):
                    raise self._unknown(phase, status, "response_format", sequence)
                lengths = headers.get_all("Content-Length") or []
                no_store = headers.get_all("Cache-Control") == ["no-store"]
                if status == 204 and status in expected:
                    if (not no_store or lengths not in ([], ["0"])
                            or headers.get_all("Content-Type") or response.read(1)):
                        raise self._unknown(phase, status, "response_format", sequence)
                    return None
                if status not in expected and status < 400:
                    raise self._unknown(phase, status, "unexpected_status", sequence)
                if (len(lengths) != 1 or not _LENGTH.fullmatch(lengths[0])
                        or not 1 <= int(lengths[0]) <= _RESPONSE_LIMIT
                        or headers.get_all("Content-Type") != ["application/json"]):
                    raise self._unknown(phase, status, "response_format", sequence)
                raw = response.read(int(lengths[0]) + 1)
                if len(raw) != int(lengths[0]):
                    raise ValueError
                obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
                # The connection-level explicit busy response has no handler
                # or cache header. Recognize only its exact documented body.
                if not no_store and not (
                        status == 503 and not headers.get_all("Cache-Control")
                        and headers.get_all("Retry-After") == ["1"]
                        and obj == {"code": "busy", "message": "service queue is full"}):
                    raise ValueError
                if status >= 400:
                    self._error(response, phase, obj, sequence)
                token, snapshot = _manifest(self.plan, obj, phase, status, sequence)
                if phase == "begin" and token == self._bearer:
                    raise ValueError
                return (token, snapshot)
        except _StagedError:
            raise
        except (OSError, HTTPException):
            failure = self._unknown(phase, status, "transport_error", sequence)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            failure = self._unknown(phase, status, "response_format", sequence)
        finally:
            if connection is not None:
                try:
                    connection.close()
                except OSError:
                    pass
        # Raise outside the caught exception's context. Peer-controlled
        # transport/JSON exceptions can contain credentials or response data.
        if failure is not None:
            raise failure

    def _observe_status(self, snapshot):
        # A reused session may have been submitted by another handle. This
        # is not cached commit proof or automatic recovery; it only prevents
        # a later refusal from claiming to resolve unobserved submission.
        if not self._acknowledged and (snapshot.ever_submitted or snapshot.state == "committing"):
            self._uncertain = True

    def append(self, sequence: int) -> StagedTransactionStatus:
        """Append/repeat exactly one zero-based pinned fragment, once."""
        if type(sequence) is not int or not 0 <= sequence < len(self.plan.fragments):
            raise ValueError("operation sequence must index the pinned plan")
        _, status = self._exchange("append", data=self.plan.fragments[sequence], sequence=sequence)
        self._observe_status(status)
        return status

    def status(self) -> StagedTransactionStatus:
        """Inspect only current volatile staging metadata."""
        _, status = self._exchange("status")
        self._observe_status(status)
        return status

    def commit(self) -> None:
        """Submit or explicitly replay the entire exact original plan once."""
        body = json.dumps({"operations": len(self.plan.fragments), "script_sha256": self.plan.script_sha256},
                          separators=(",", ":")).encode("ascii")
        try:
            self._exchange("commit", data=body)
        except (StagedTransactionOutcomeUnknown, KeyboardInterrupt, SystemExit):
            self._uncertain = True
            raise
        self._uncertain = False
        self._acknowledged = True  # never used to skip or satisfy a request

    def rollback(self) -> None:
        """Discard an unsubmitted staging session; never undo a native commit."""
        if self._uncertain:
            raise StagedTransactionOutcomeUnknown(self.plan, cause_code="reconciliation_required")
        self._exchange("rollback")


def begin_staged_transaction(client, plan: StagedUpdatePlan, *, reconcile=False) -> StagedTransaction:
    if type(plan) is not StagedUpdatePlan:
        raise TypeError("expected a StagedUpdatePlan")
    if type(reconcile) is not bool:
        raise TypeError("reconcile must be boolean")
    transaction = StagedTransaction(client, _origin(client), plan, reconcile)
    body = json.dumps({"request_id": plan.request_id, "expected_version": plan.expected_version},
                      separators=(",", ":")).encode("ascii")
    token, snapshot = transaction._exchange("begin", data=body)
    transaction._session_token = token
    transaction._observe_status(snapshot)
    return transaction
