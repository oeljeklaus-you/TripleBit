"""Offline structural verification of a closed authorization decision journal."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat

from .auth_audit import AuthorizationAudit

_DEFAULT_LIMIT = 256 * 1024 * 1024
_LINE_LIMIT = 4096


class VerificationFailure(Exception):
    def __init__(self, reason, line=None):
        self.reason = reason
        self.line = line


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate field")
        obj[key] = value
    return obj


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_mode,
            info.st_uid, info.st_nlink)


def verify_audit(path: Path, max_bytes: int = _DEFAULT_LIMIT):
    """Scan a closed owner-only regular file; return counts and SHA-256, not record contents."""
    if type(max_bytes) is not int or not 1 <= max_bytes <= 2**63 - 1:
        raise ValueError("invalid maximum bytes")
    if (not path.is_absolute() or not path.name
            or not all(hasattr(os, flag) for flag in ("geteuid", "O_DIRECTORY", "O_NOFOLLOW", "O_NONBLOCK"))):
        raise VerificationFailure("unsafe_file")
    directory = descriptor = None
    try:
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        d = os.fstat(directory)
        if d.st_uid != os.geteuid() or d.st_mode & 0o022:
            raise VerificationFailure("unsafe_file")
        current = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        if not stat.S_ISREG(current.st_mode) or current.st_uid != os.geteuid() or current.st_mode & 0o077 or current.st_nlink != 1:
            raise VerificationFailure("unsafe_file")
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        initial = os.fstat(descriptor)
        if (not stat.S_ISREG(initial.st_mode) or initial.st_uid != os.geteuid()
                or initial.st_mode & 0o077 or initial.st_nlink != 1 or _identity(initial) != _identity(current)):
            raise VerificationFailure("unsafe_file")
        if initial.st_size > max_bytes:
            raise VerificationFailure("size_limit")
        digest = hashlib.sha256()
        size = count = allows = denies = 0
        version = None
        with os.fdopen(descriptor, "rb", closefd=False) as source:
            while True:
                line = source.readline(_LINE_LIMIT + 1)
                if not line:
                    break
                number = count + 1
                if len(line) > _LINE_LIMIT:
                    raise VerificationFailure("record_too_large", number)
                if not line.endswith(b"\n"):
                    raise VerificationFailure("partial_record", number)
                size += len(line)
                if size > max_bytes or size > initial.st_size:
                    raise VerificationFailure("file_changed")
                try:
                    record = json.loads(line.decode("ascii"), object_pairs_hook=_unique)
                except (ValueError, RecursionError):
                    raise VerificationFailure("invalid_record", number) from None
                if not isinstance(record, dict) or type(record.get("version")) is not int:
                    raise VerificationFailure("invalid_record", number)
                record_version = record["version"]
                if record_version not in (1, 2) or version not in (None, record_version):
                    raise VerificationFailure("invalid_version", number)
                fields = {"version", "event", "sequence", "unix_ms", "action", "role", "decision", "reason"}
                if record_version == 2:
                    fields.add("principal_id")
                if (set(record) != fields or record["event"] != "authorization"
                        or type(record["unix_ms"]) is not int or record["unix_ms"] <= 0
                        or not AuthorizationAudit.valid_event(record_version, record["action"], record["role"],
                            record["decision"], record["reason"], record.get("principal_id"))):
                    raise VerificationFailure("invalid_record", number)
                if type(record["sequence"]) is not int or record["sequence"] != number:
                    raise VerificationFailure("invalid_sequence", number)
                version = record_version
                count += 1
                allows += record["decision"] == "allow"
                denies += record["decision"] == "deny"
                digest.update(line)
        latest = os.fstat(descriptor)
        path_info = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        d = os.fstat(directory)
        if (size != initial.st_size or _identity(initial) != _identity(latest)
                or _identity(initial) != _identity(path_info) or d.st_uid != os.geteuid() or d.st_mode & 0o022):
            raise VerificationFailure("file_changed")
        return {"status": "valid", "version": version, "records": count, "allowed": allows,
                "denied": denies, "bytes": size, "sha256": digest.hexdigest()}
    except OSError:
        raise VerificationFailure("unavailable_file") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)


def main():
    parser = argparse.ArgumentParser(description="Verify a closed TripleBit authorization journal without modifying it")
    parser.add_argument("journal", type=Path, metavar="ABSOLUTE_FILE")
    parser.add_argument("--max-bytes", type=int, default=_DEFAULT_LIMIT, metavar="N",
                        help="refuse to scan more than N bytes (default 268435456)")
    args = parser.parse_args()
    if not 1 <= args.max_bytes <= 2**63 - 1:
        parser.error("--max-bytes must be in 1..9223372036854775807")
    try:
        report = verify_audit(args.journal, args.max_bytes)
    except VerificationFailure as error:
        report = {"status": "invalid", "reason": error.reason}
        if error.line is not None:
            report["line"] = error.line
        print(json.dumps(report, separators=(",", ":")))
        raise SystemExit(1) from None
    print(json.dumps(report, separators=(",", ":")))


if __name__ == "__main__":
    main()
