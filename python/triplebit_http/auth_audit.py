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
        ("read", "deny"): {"graph_scope_required", "rank_read_required", "bulk_export_read_required"},
        ("receipt_usage", "allow"): {"authorized"},
        ("receipt_usage", "deny"): {"receipt_scope_required", "route_disabled"},
        ("operator", "allow"): {"authorized"},
        ("operator", "deny"): {"operator_required"},
        ("write", "allow"): {"authorized"},
        ("write", "deny"): {"write_required", "read_only", "graph_scope_required"},
    }
    _roles = frozenset((None, "read", "write", "operator", "receipt_monitor"))

    def __init__(self, path: Path, *, version: int = 1, max_bytes: int | None = None, max_segments: int | None = None):
        if type(version) is not int or version not in (1, 2):
            raise ValueError("invalid authorization audit version")
        if max_bytes is not None and (type(max_bytes) is not int or not 1 <= max_bytes <= 2**63 - 1):
            raise ValueError("authorization audit maximum bytes must be in 1..9223372036854775807")
        if max_segments is not None and (type(max_segments) is not int or not 2 <= max_segments <= 64
                                         or max_bytes is None or max_segments * max_bytes > 2**63 - 1):
            raise ValueError("authorization audit rollover requires 2..64 segments and a bounded total byte limit")
        self._version = version
        self._max_bytes = max_bytes
        self._max_segments = max_segments
        self._segments = 1
        self._total_bytes = self._total_records = 0
        self._sealed = []
        self._active_stamp = None
        self._parent = path.parent
        self._base_name = path.name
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
            if self._max_segments is not None:
                os.fsync(self._fd)
                initial = self._check_file(0)
                if stat.S_IMODE(initial.st_mode) != 0o600:
                    raise OSError("invalid initial audit segment mode")
                self._active_stamp = self._stamp(initial)
                self._check_directory()
            # Make the new name durable before the service begins using it.
            os.fsync(self._directory)
            if self._max_segments is not None:
                self._check_directory()
                self._check_rollover_files()
        except OSError:
            self.close()
            raise ValueError(error) from None

    @property
    def version(self):
        return self._version

    def capacity_status(self):
        """Snapshot only completed, synced audit records; do not reopen the file."""
        with self._lock:
            if self._max_segments is None:
                return {"records": self._sequence, "bytes": self._size,
                        "limit": self._max_bytes}
            # An unfinished sealed segment is never reused. Remaining is an
            # upper bound on bytes available to future complete records.
            return {"records": self._total_records, "bytes": self._total_bytes,
                    "limit": self._max_bytes * self._max_segments,
                    "segments": self._segments, "segment_limit": self._max_segments,
                    "segment_bytes": self._size, "segment_byte_limit": self._max_bytes,
                    "remaining": (self._max_segments - self._segments + 1) * self._max_bytes - self._size}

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
        if self._max_segments is not None:
            current = os.stat(self._parent, follow_symlinks=False)
            if ((current.st_dev, current.st_ino) != (directory.st_dev, directory.st_ino)
                    or not stat.S_ISDIR(current.st_mode) or current.st_uid != os.geteuid()
                    or current.st_mode & 0o022):
                raise OSError("unsafe audit directory identity")

    @staticmethod
    def _stamp(info):
        return (info.st_dev, info.st_ino, info.st_uid, info.st_mode, info.st_nlink,
                info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def _check_file(self, expected_size):
        return self._checked_file(self._fd, self._name, expected_size)

    def _checked_file(self, fd, name, expected_size):
        info = os.fstat(fd)
        current = os.stat(name, dir_fd=self._directory, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077
                or info.st_nlink != 1 or (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino)
                or info.st_size != expected_size or current.st_size != expected_size):
            raise OSError("unsafe audit file")
        if self._max_segments is not None and self._stamp(info) != self._stamp(current):
            raise OSError("audit file metadata changed")
        return info

    def _check_sealed(self):
        # At most 63 previously sealed names; no scanning arbitrary files.
        for name, expected in self._sealed:
            current = os.stat(name, dir_fd=self._directory, follow_symlinks=False)
            if self._stamp(current) != expected:
                raise OSError("sealed audit segment changed")

    def _check_rollover_files(self):
        self._check_sealed()
        if self._stamp(self._check_file(self._size)) != self._active_stamp:
            raise OSError("active audit segment changed")

    def _rollover(self):
        if self._segments >= self._max_segments or self._size == 0:
            raise OSError("authorization audit segment limit reached")
        self._check_directory()
        self._check_rollover_files()
        # Seal only the old complete, synced evidence. The service never
        # opens it for append again. Owner/root can still alter local files.
        os.fchmod(self._fd, 0o400)
        os.fsync(self._fd)
        old = self._check_file(self._size)
        if stat.S_IMODE(old.st_mode) != 0o400:
            raise OSError("invalid sealed audit mode")
        sealed = self._stamp(old)
        # Sealing intentionally changes mode and ctime, not the identity,
        # ownership, link count, byte size or content-modification time.
        if sealed[:3] != self._active_stamp[:3] or sealed[4:7] != self._active_stamp[4:7]:
            raise OSError("old audit segment changed during sealing")
        name = self._base_name + f".{self._segments + 1:06d}"
        fd = None
        try:
            fd = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=self._directory)
            fresh = self._checked_file(fd, name, 0)
            if stat.S_IMODE(fresh.st_mode) != 0o600:
                raise OSError("invalid new audit segment mode")
            os.fsync(fd)
            os.fsync(self._directory)
            self._check_directory()
            self._check_sealed()
            if self._stamp(self._check_file(self._size)) != sealed:
                raise OSError("sealed audit segment changed")
            if self._stamp(self._checked_file(fd, name, 0)) != self._stamp(fresh):
                raise OSError("new audit segment changed")
            # All checks and syncs precede the switch, and no failure path
            # unlinks an old or new name (even an empty failed segment).
            os.close(self._fd)
            self._fd, fd = fd, None
            self._sealed.append((self._name, sealed))
            self._name = name
            self._active_stamp = self._stamp(fresh)
            self._segments += 1
            self._size = self._sequence = 0
        finally:
            if fd is not None:
                os.close(fd)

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
                if self._max_segments is not None:
                    self._check_rollover_files()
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
                    if self._max_segments is None:
                        raise OSError("authorization audit maximum bytes reached")
                    # Sequence is per-file; validate the complete next record
                    # against an empty segment before creating any new path.
                    body["sequence"] = 1
                    line = json.dumps(body, separators=(",", ":")).encode("ascii") + b"\n"
                    if len(line) > self._max_bytes:
                        raise OSError("authorization audit record exceeds segment limit")
                    self._rollover()
                    next_size = len(line)
                # Append exactly one record; never follow a short write with
                # another event or silently allow unaudited protected work.
                if os.write(self._fd, line) != len(line):
                    raise OSError("short authorization audit write")
                os.fsync(self._fd)
                self._check_directory()
                current = self._check_file(next_size)
                if self._max_segments is not None:
                    self._check_sealed()
                    self._active_stamp = self._stamp(current)
                    self._total_bytes += len(line)
                    self._total_records += 1
                self._size = next_size
                self._sequence += 1
            except OSError:
                self._broken = True
                raise AuditUnavailable() from None
