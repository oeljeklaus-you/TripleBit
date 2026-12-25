"""Bounded process-local staging for one fenced, atomic SPARQL Update.

The registry never executes native writes. The HTTP handler owns admission
and the one commit lease, and explicitly invokes the existing native T frame.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
import json
import re
from secrets import token_urlsafe
from threading import Lock
import time

from .auth import valid_principal_id

ROUTE = "/v1/transactions"
TOKEN_HEADER = "X-TripleBit-Transaction-Token"
SEQUENCE_HEADER = "X-TripleBit-Transaction-Sequence"
TTL_SECONDS = 300
MAX_SESSIONS = 64
MAX_OWNER_SESSIONS = 8
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_SCRIPT_BYTES = 1024 * 1024
MAX_CHUNKS = 32
MAX_CHUNK_BYTES = 64 * 1024
MAX_JSON_BYTES = 1024

_ID = re.compile(r"[0-9a-f]{32}")
_HASH = re.compile(r"[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
_VERSION = re.compile(r"(0|[1-9][0-9]{0,19})-(0|[1-9][0-9]{0,19})")
_ITEM_ROUTE = re.compile(r"/v1/transactions/([0-9a-f]{32})(?:/(operations|commit))?")
_SEQUENCE = re.compile(r"0|[1-9][0-9]{0,9}")


class SessionError(Exception):
    def __init__(self, status, code, message, *, write_outcome=None):
        super().__init__(message)
        self.status, self.code, self.write_outcome = status, code, write_outcome


def valid_version(version):
    if type(version) is not str:
        return False
    match = _VERSION.fullmatch(version)
    if not match:
        return False
    high, low = map(int, match.groups())
    return (high or low) != 0 and high < 2**64 and low < 2**64


def route(path):
    if path == ROUTE:
        return None, "begin"
    match = _ITEM_ROUTE.fullmatch(path)
    if match:
        return match[1], match[2] or "item"
    raise SessionError(404, "not_found", "unknown endpoint")


def parse_sequence(value):
    if not isinstance(value, str) or not _SEQUENCE.fullmatch(value):
        raise SessionError(400, "transaction_sequence", "expected one canonical operation sequence")
    return int(value)


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def parse_json(body, action):
    try:
        if not 1 <= len(body) <= MAX_JSON_BYTES:
            raise ValueError
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
        if type(data) is not dict:
            raise ValueError
        if action == "begin":
            if (set(data) != {"request_id", "expected_version"}
                    or type(data["request_id"]) is not str or not _ID.fullmatch(data["request_id"])
                    or not valid_version(data["expected_version"])):
                raise ValueError
        elif action == "commit":
            if (set(data) != {"operations", "script_sha256"}
                    or type(data["operations"]) is not int or not 1 <= data["operations"] <= MAX_CHUNKS
                    or type(data["script_sha256"]) is not str or not _HASH.fullmatch(data["script_sha256"])):
                raise ValueError
        else:
            raise ValueError
        return data
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise SessionError(400, "transaction_parameters", "invalid transaction manifest") from None


def _framed_hash(domain, *fields):
    digest = sha256(domain + b"\x00")
    for value in fields:
        digest.update(len(value).to_bytes(8, "big"))
        digest.update(value)
    return digest.hexdigest()


@dataclass
class Session:
    owner: str
    request_id: str
    version: str
    token: str
    deadline: float
    chunks: list[bytes] = field(default_factory=list)
    hasher: object = field(default_factory=sha256)
    size: int = 0
    frozen: bool = False
    leased: bool = False
    ever_submitted: bool = False

    def manifest(self, now):
        return {"request_id": self.request_id, "expected_version": self.version,
                "operations": len(self.chunks), "script_sha256": self.hasher.hexdigest(),
                "bytes": self.size, "state": "committing" if self.leased else "frozen" if self.frozen else "staging",
                "ever_submitted": self.ever_submitted,
                "expires_in_ms": max(0, int((self.deadline - now) * 1000))}


@dataclass(frozen=True)
class CommitLease:
    session: Session
    request_id: str
    digest: str
    script: bytes

    def frame(self):
        return (self.request_id + self.digest + self.session.version + "\n").encode("ascii") + self.script


class Registry:
    def __init__(self, *, clock=time.monotonic):
        self._clock = clock
        self._lock = Lock()
        self._sessions = {}
        self._bytes = 0

    def _remove(self, key, session):
        del self._sessions[key]
        self._bytes -= session.size

    def _expire(self, now):
        for key, session in list(self._sessions.items()):
            if not session.leased and session.deadline <= now:
                self._remove(key, session)

    def _get(self, owner, request_id, token, now):
        self._expire(now)
        session = self._sessions.get((owner, request_id))
        if (session is None or session.deadline <= now
                or type(token) is not str or not _TOKEN.fullmatch(token)
                or not compare_digest(token, session.token)):
            raise SessionError(404, "not_found", "unknown transaction")
        return session

    def begin(self, owner, request_id, version):
        if (not valid_principal_id(owner) or type(request_id) is not str
                or not _ID.fullmatch(request_id) or not valid_version(version)):
            raise SessionError(400, "transaction_parameters", "invalid transaction manifest")
        with self._lock:
            now = self._clock()
            self._expire(now)
            key = (owner, request_id)
            session = self._sessions.get(key)
            if session is not None:
                if session.deadline <= now or session.version != version:
                    raise SessionError(409, "transaction_conflict", "transaction is expired or uses another version")
                return False, {**session.manifest(now), "token": session.token}
            if (len(self._sessions) >= MAX_SESSIONS
                    or sum(s.owner == owner for s in self._sessions.values()) >= MAX_OWNER_SESSIONS):
                raise SessionError(503, "transaction_capacity", "transaction staging capacity reached")
            session = Session(owner, request_id, version, token_urlsafe(32), now + TTL_SECONDS)
            self._sessions[key] = session
            return True, {**session.manifest(now), "token": session.token}

    def inspect(self, owner, request_id, token):
        with self._lock:
            now = self._clock()
            return self._get(owner, request_id, token, now).manifest(now)

    def append(self, owner, request_id, token, sequence, body):
        with self._lock:
            now = self._clock()
            session = self._get(owner, request_id, token, now)
            if type(sequence) is not int or sequence < 0:
                raise SessionError(400, "transaction_sequence", "expected one canonical operation sequence")
            if type(body) is not bytes or not 1 <= len(body) <= MAX_CHUNK_BYTES:
                raise SessionError(413, "transaction_capacity", "operation chunk must be 1..64 KiB")
            try:
                body.decode("utf-8")
            except UnicodeError:
                raise SessionError(400, "encoding", "expected UTF-8 operation bytes") from None
            if sequence < len(session.chunks):
                if body != session.chunks[sequence]:
                    raise SessionError(409, "transaction_conflict", "operation sequence already has other bytes")
                return session.manifest(now)
            if sequence != len(session.chunks) or session.frozen:
                raise SessionError(409, "transaction_conflict", "operation sequence or transaction state does not allow append")
            if (len(session.chunks) >= MAX_CHUNKS or session.size + len(body) > MAX_SCRIPT_BYTES
                    or self._bytes + len(body) > MAX_TOTAL_BYTES):
                raise SessionError(413, "transaction_capacity", "transaction byte or operation limit reached")
            session.chunks.append(body)
            session.hasher.update(body)
            session.size += len(body)
            self._bytes += len(body)
            return session.manifest(now)

    def lease(self, owner, request_id, token, operations, script_sha256):
        with self._lock:
            now = self._clock()
            session = self._get(owner, request_id, token, now)
            if (type(operations) is not int or not 1 <= operations <= MAX_CHUNKS
                    or operations != len(session.chunks) or script_sha256 != session.hasher.hexdigest()):
                raise SessionError(409, "transaction_manifest", "operation count or script hash differs")
            if session.leased:
                raise SessionError(503, "busy", "transaction commit already in flight")
            # Freeze before admission. If no native submission is possible,
            # the exact manifest may be retried or the session rolled back.
            session.frozen = True
            script = b"".join(session.chunks)
            identity = owner.encode("ascii"), request_id.encode("ascii")
            native_id = _framed_hash(b"TripleBit:staged-transaction-id:v1", *identity)[:32]
            fingerprint = _framed_hash(b"TripleBit:staged-transaction-digest:v1", *identity,
                                       session.version.encode("ascii"), script)
            session.leased = True
            return CommitLease(session, native_id, fingerprint, script)

    def submitted(self, lease):
        with self._lock:
            assert lease.session.leased
            previous = lease.session.ever_submitted
            lease.session.ever_submitted = True
            return previous

    def release(self, lease):
        with self._lock:
            session = lease.session
            assert session.leased
            session.leased = False
            self._expire(self._clock())

    def rollback(self, owner, request_id, token):
        with self._lock:
            now = self._clock()
            session = self._get(owner, request_id, token, now)
            if session.leased or session.ever_submitted:
                raise SessionError(409, "transaction_conflict", "cannot roll back a submitted or in-flight commit")
            self._remove((owner, request_id), session)
