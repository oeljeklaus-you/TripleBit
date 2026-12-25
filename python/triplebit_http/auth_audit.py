"""Optional role-based authorization decisions for the local HTTP service."""
import json
import os
from pathlib import Path
import stat
from threading import Lock
import time

from .auth import valid_principal_id


class AuditUnavailable(Exception):
    """Do not continue to a protected operation when its record cannot be synced."""


class AuthorizationAudit:
    """A fresh, owner-only JSON Lines file, owned by the service caller.

    This records decisions, not query text, credentials or execution results.
    Only version 2 logs may carry an operator-assigned local principal ID.
    The fixed event vocabulary keeps caller-supplied data out of the sink.
    """

    _reasons = {
        ("authenticate", "deny"): {"invalid_host", "invalid_origin", "unauthenticated", "route_disabled"},
        ("read", "allow"): {"authorized"},
        ("read", "deny"): {"graph_scope_required", "rank_read_required"},
        ("receipt_usage", "allow"): {"authorized"},
        ("receipt_usage", "deny"): {"receipt_scope_required", "route_disabled"},
        ("operator", "allow"): {"authorized"},
        ("operator", "deny"): {"operator_required"},
        ("write", "allow"): {"authorized"},
        ("write", "deny"): {"write_required", "read_only", "graph_scope_required"},
    }
    _roles = frozenset((None, "read", "write", "operator", "receipt_monitor"))

    def __init__(self, path: Path, *, version: int = 1, max_bytes: int | None = None):
        if type(version) is not int or version not in (1, 2):
            raise ValueError("invalid authorization audit version")
        if max_bytes is not None and (type(max_bytes) is not int or not 1 <= max_bytes <= 2**63 - 1):
            raise ValueError("authorization audit maximum bytes must be in 1..9223372036854775807")
        self._version = version
        self._max_bytes = max_bytes
        self._size = 0
        self._name = path.name
        self._directory = self._fd = None
        self._lock = Lock()
        self._sequence = 0
        self._broken = False
        error = "authorization audit requires a new file in an absolute, owner-controlled directory"
        if (not path.is_absolute() or not self._name
                or not all(hasattr(os, key) for key in ("geteuid", "O_DIRECTORY", "O_NOFOLLOW"))):
            raise ValueError(error)
        try:
            self._directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            self._check_directory()
            self._fd = os.open(self._name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                               0o600, dir_fd=self._directory)
            self._check_file(0)
            # Make the new name durable before the service begins using it.
            os.fsync(self._directory)
        except OSError:
            self.close()
            raise ValueError(error) from None

    @property
    def version(self):
        return self._version

    def capacity_status(self):
        """Snapshot only completed, synced audit records; do not reopen the file."""
        with self._lock:
            return {"records": self._sequence, "bytes": self._size,
                    "limit": self._max_bytes}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        with self._lock:
            self._broken = True
            for name in ("_fd", "_directory"):
                fd = getattr(self, name)
                if fd is not None:
                    os.close(fd)
                    setattr(self, name, None)

    def _check_directory(self):
        directory = os.fstat(self._directory)
        if directory.st_uid != os.geteuid() or directory.st_mode & 0o022:
            raise OSError("unsafe audit directory")

    def _check_file(self, expected_size):
        info = os.fstat(self._fd)
        current = os.stat(self._name, dir_fd=self._directory, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077
                or info.st_nlink != 1 or (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino)
                or info.st_size != expected_size or current.st_size != expected_size):
            raise OSError("unsafe audit file")

    @classmethod
    def valid_event(cls, version, action, role, decision, reason, principal_id):
        if (type(version) is not int or version not in (1, 2)
                or not all(type(value) is str for value in (action, decision, reason))
                or role is not None and type(role) is not str):
            return False
        return (role in cls._roles and reason in cls._reasons.get((action, decision), ())
                and not (version == 1 and (role == "receipt_monitor" or action == "receipt_usage"))
                and not ((version == 1 or role is None) and principal_id is not None)
                and not (version == 2 and role is not None and not valid_principal_id(principal_id)))

    def record(self, action: str, role: str | None, decision: str, reason: str,
               *, principal_id: str | None = None):
        if not self.valid_event(self._version, action, role, decision, reason, principal_id):
            raise ValueError("invalid authorization audit event")
        with self._lock:
            if self._broken:
                raise AuditUnavailable()
            try:
                self._check_directory()
                self._check_file(self._size)
                body = {
                    "version": self._version, "event": "authorization", "sequence": self._sequence + 1,
                    "unix_ms": time.time_ns() // 1_000_000,
                    "action": action, "role": role, "decision": decision, "reason": reason,
                }
                if self._version == 2:
                    body["principal_id"] = principal_id
                line = json.dumps(body, separators=(",", ":")).encode("ascii") + b"\n"
                next_size = self._size + len(line)
                if self._max_bytes is not None and next_size > self._max_bytes:
                    # A full audit never overwrites, rotates or appends a partial record.
                    raise OSError("authorization audit maximum bytes reached")
                # Append exactly one record; never follow a short write with
                # another event or silently allow unaudited protected work.
                if os.write(self._fd, line) != len(line):
                    raise OSError("short authorization audit write")
                os.fsync(self._fd)
                self._check_directory()
                self._check_file(next_size)
                self._size = next_size
                self._sequence += 1
            except OSError:
                self._broken = True
                raise AuditUnavailable() from None
