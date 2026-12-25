"""Optional TLS for the authenticated numeric-loopback HTTP listener."""
from contextlib import contextmanager
import os
import ssl
import stat


@contextmanager
def _pem_descriptor(path, *, private):
    # Open the exact object checked below, never reopen the supplied pathname.
    # O_NONBLOCK also prevents a substituted FIFO from blocking startup.
    label = "private key" if private else "certificate"
    if not all(hasattr(os, name) for name in ("geteuid", "O_NOFOLLOW", "O_NONBLOCK")):
        raise ValueError("local TLS requires POSIX descriptor-based PEM files")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError:
        raise ValueError(f"TLS {label} must be a regular service-owned file") from None
    try:
        info = os.fstat(fd)
        limit = 64 * 1024 if private else 1024 * 1024
        forbidden = 0o077 if private else 0o022
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & forbidden or not 0 < info.st_size <= limit):
            raise ValueError(f"TLS {label} has invalid ownership, permissions or size")
        # OpenSSL's PEM loader only accepts paths. Pass a descriptor alias
        # rather than the original (potentially changed) filesystem path.
        alias = f"/dev/fd/{fd}"
        selected = os.stat(alias)
        if (selected.st_dev, selected.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError(f"TLS {label} descriptor path is unavailable")
        yield alias
    except OSError:
        raise ValueError(f"TLS {label} cannot be loaded from its verified descriptor") from None
    finally:
        os.close(fd)


def local_tls_context(certificate, private_key, *, authenticated, direct_graph_store=False):
    if certificate is None and private_key is None:
        return None
    if certificate is None or private_key is None:
        raise ValueError("local TLS requires both --tls-certificate and --tls-private-key")
    if not authenticated:
        raise ValueError("local TLS requires --auth-config")
    # Direct Graph Store names embed the existing http origin. Do not
    # silently reinterpret existing RDF identities on the HTTPS listener.
    if direct_graph_store:
        raise ValueError("local TLS does not support direct Graph Store HTTP identities")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.options |= ssl.OP_NO_COMPRESSION
    with _pem_descriptor(certificate, private=False) as cert, _pem_descriptor(private_key, private=True) as key:
        try:
            # Never trigger OpenSSL's interactive password prompt.
            context.load_cert_chain(cert, key, password=lambda: "")
        except (OSError, ssl.SSLError, ValueError):
            raise ValueError("TLS certificate and unencrypted private key must form a usable PEM pair") from None
    return context
