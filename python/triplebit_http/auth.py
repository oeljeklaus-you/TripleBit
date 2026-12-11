"""Opt-in credentials for the loopback API. No plaintext credentials on disk."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat

_CONFIG_LIMIT = 16 * 1024
_TOKEN_LIMIT = 64
_DIGEST = re.compile(r"[0-9a-f]{64}")
# 32 random bytes encoded as unpadded base64url.
_TOKEN_SHAPE = r"[A-Za-z0-9_-]{43}"
_TOKEN = re.compile(_TOKEN_SHAPE)
_BEARER = re.compile(rf"(?i:Bearer) ({_TOKEN_SHAPE})")
_ROLES = frozenset(("read", "write", "operator"))


def valid_api_token(value: str) -> bool:
    return isinstance(value, str) and _TOKEN.fullmatch(value) is not None


def _unique_fields(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError
        obj[key] = value
    return obj


@dataclass(frozen=True)
class AuthPolicy:
    credentials: tuple[tuple[bytes, str], ...]

    @classmethod
    def load(cls, path: str | Path):
        # Use one descriptor from permission check through read. Refuse
        # symlinks and never block on a FIFO substituted for the config.
        if not all(hasattr(os, key) for key in ("geteuid", "O_NOFOLLOW", "O_NONBLOCK")):
            raise ValueError("API credentials require a POSIX owner-only file")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as source:
                info = os.fstat(source.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or info.st_mode & 0o077):
                    raise ValueError
                raw = source.read(_CONFIG_LIMIT + 1)
        except (OSError, ValueError):
            raise ValueError("API credentials must be a regular owner-only file") from None
        try:
            if len(raw) > _CONFIG_LIMIT:
                raise ValueError
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
            if (type(data) is not dict or set(data) != {"version", "tokens"}
                    or type(data["version"]) is not int or data["version"] != 1
                    or type(data["tokens"]) is not list or not 1 <= len(data["tokens"]) <= _TOKEN_LIMIT):
                raise ValueError
            roles = {}
            for entry in data["tokens"]:
                if type(entry) is not dict or set(entry) != {"role", "sha256"}:
                    raise ValueError
                role, digest = entry["role"], entry["sha256"]
                if (type(role) is not str or role not in _ROLES or type(digest) is not str
                        or not _DIGEST.fullmatch(digest)):
                    raise ValueError
                key = bytes.fromhex(digest)
                if key in roles:
                    raise ValueError
                roles[key] = role
            return cls(tuple(roles.items()))
        except (UnicodeError, ValueError, RecursionError):
            # Do not print configuration content, field values, or secrets.
            raise ValueError("invalid API credentials configuration") from None

    def authenticate(self, headers) -> str | None:
        if len(headers) != 1:
            return None
        matched = _BEARER.fullmatch(headers[0])
        if not matched:
            return None
        digest = hashlib.sha256(matched[1].encode("ascii")).digest()
        role = None
        # Scan all configured digests; matching position cannot short-circuit.
        for configured, candidate in self.credentials:
            if hmac.compare_digest(digest, configured):
                role = candidate
        return role
