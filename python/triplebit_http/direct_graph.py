"""Canonical numeric-loopback direct Graph Store graph identifiers."""
import re
from urllib.parse import urlsplit

DIRECT_GRAPH_PREFIX = "/v1/data/named/"
_SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,127}")


def valid_direct_path(path):
    if not path.startswith(DIRECT_GRAPH_PREFIX):
        return False
    name = path.removeprefix(DIRECT_GRAPH_PREFIX)
    components = name.split("/")
    return (len(name) <= 512 and 1 <= len(components) <= 8
            and all(_SEGMENT.fullmatch(component) for component in components))


def direct_graph_base(graph):
    """Validate the HTTP process's internal RDF target; never fetch it."""
    if not isinstance(graph, str) or not graph.startswith("<") or not graph.endswith(">"):
        raise ValueError("expected a direct graph IRI")
    base = graph[1:-1]
    parsed = urlsplit(base)
    port = parsed.port
    if (port is None or not 1 <= port <= 65535 or not valid_direct_path(parsed.path)
            or base != f"http://127.0.0.1:{port}{parsed.path}"):
        raise ValueError("expected a canonical numeric-loopback direct graph IRI")
    return base
