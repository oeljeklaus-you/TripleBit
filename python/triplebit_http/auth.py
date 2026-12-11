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
_PRINCIPAL = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")


def valid_api_token(value: str) -> bool:
    return isinstance(value, str) and _TOKEN.fullmatch(value) is not None


def valid_principal_id(value: str) -> bool:
    return type(value) is str and _PRINCIPAL.fullmatch(value) is not None


def _unique_fields(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError
        obj[key] = value
    return obj


@dataclass(frozen=True)
class Credential:
    role: str
    principal_id: str | None = None


@dataclass(frozen=True)
class AuthPolicy:
    version: int
    credentials: tuple[tuple[bytes, Credential], ...]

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
                    or type(data["version"]) is not int or data["version"] not in (1, 2)
                    or type(data["tokens"]) is not list or not 1 <= len(data["tokens"]) <= _TOKEN_LIMIT):
                raise ValueError
            version = data["version"]
            fields = {"role", "sha256"} if version == 1 else {"role", "sha256", "principal_id"}
            credentials = {}
            principals = set()
            for entry in data["tokens"]:
                if type(entry) is not dict or set(entry) != fields:
                    raise ValueError
                role, digest = entry["role"], entry["sha256"]
                if (type(role) is not str or role not in _ROLES or type(digest) is not str
                        or not _DIGEST.fullmatch(digest)):
                    raise ValueError
                key = bytes.fromhex(digest)
                if key in credentials:
                    raise ValueError
                principal_id = None
                if version == 2:
                    principal_id = entry["principal_id"]
                    # A named credential has one local identity per config;
                    # replacing a digest during restart preserves that identity.
                    if not valid_principal_id(principal_id) or principal_id in principals:
                        raise ValueError
                    principals.add(principal_id)
                credentials[key] = Credential(role, principal_id)
            return cls(version, tuple(credentials.items()))
        except (UnicodeError, ValueError, RecursionError):
            # Do not print configuration content, field values, or secrets.
            raise ValueError("invalid API credentials configuration") from None

    def authenticate(self, headers) -> Credential | None:
        if len(headers) != 1:
            return None
        matched = _BEARER.fullmatch(headers[0])
        if not matched:
            return None
        digest = hashlib.sha256(matched[1].encode("ascii")).digest()
        credential = None
        # Scan all configured digests; matching position cannot short-circuit.
        for configured, candidate in self.credentials:
            if hmac.compare_digest(digest, configured):
                credential = candidate
        return credential
