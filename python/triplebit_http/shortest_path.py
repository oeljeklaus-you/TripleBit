"""Immutable witnesses from one versioned managed shortest-path read."""
from dataclasses import dataclass
import re
from typing import Literal

from .neighborhood import VERSION_TOKEN

PathStatus = Literal["found", "unreachable", "hop_limit", "edge_limit"]
PathDirection = Literal["out", "in"]
_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True)
class ShortestPathEdge:
    graph: str | None
    subject: str
    predicate: str
    object: str
    neighbor: str
    direction: PathDirection


@dataclass(frozen=True)
class ShortestPathResult:
    source: str
    target: str
    status: PathStatus
    version: str
    examined_edges: int
    edges: tuple[ShortestPathEdge, ...]


def _stored_resource(term, *, blank=True):
    """Validate the original term without reformatting it or applying request length limits."""
    if not isinstance(term, str):
        raise ValueError("missing RDF resource")
    term.encode("utf-8")
    if blank and term.startswith("_:") and len(term) > 2:
        value, forbidden = term[2:], "<>"
    elif term.startswith("<") and term.endswith(">") and _IRI_SCHEME.match(term[1:-1]):
        value, forbidden = term[1:-1], '<>"{}|^`\\'
    else:
        raise ValueError("expected original RDF resource")
    if any(ch.isspace() or ord(ch) <= 0x20 or 0x7f <= ord(ch) <= 0x85 or ch in forbidden for ch in value):
        raise ValueError("invalid RDF resource")
    return term


def decode_shortest_path(payload, *, source, target, version, graph, all_graphs,
                         predicates, direction, max_hops, max_edges):
    status, actual, examined, edges = (payload[k] for k in ("status", "version", "examined_edges", "edges"))
    if (status not in ("found", "unreachable", "hop_limit", "edge_limit")
            or not isinstance(actual, str) or not VERSION_TOKEN.fullmatch(actual)
            or (version is not None and actual != version)
            or type(examined) is not int or not 0 <= examined <= max_edges
            or not isinstance(edges, list) or len(edges) > min(max_hops, examined)):
        raise ValueError("invalid shortest path status, version or bounds")
    same = source == target
    if status != "found":
        if (edges or (same and status != "unreachable") or (status == "edge_limit" and examined != max_edges)
                or (status == "hop_limit" and examined < max_hops)):
            raise ValueError("invalid bounded or unreachable path")
        return ShortestPathResult(source, target, status, actual, examined, ())
    if same != (not edges):
        raise ValueError("unexpected zero-edge path")

    current, visited = source, {source}
    witnesses = []
    for row in edges:
        name, sense = row["graph"], row["direction"]
        if name is not None:
            _stored_resource(name, blank=False)
        subject = _stored_resource(row["subject"])
        predicate = _stored_resource(row["predicate"], blank=False)
        obj = _stored_resource(row["object"])
        if ((not all_graphs and name != graph) or (predicates and predicate not in predicates)
                or sense not in ("out", "in") or (direction != "both" and sense != direction)):
            raise ValueError("unexpected path graph, predicate or direction")
        prior, neighbor = (subject, obj) if sense == "out" else (obj, subject)
        if prior != current or row["neighbor"] != neighbor or neighbor in visited:
            raise ValueError("discontinuous or cyclic path")
        visited.add(neighbor)
        current = neighbor
        witnesses.append(ShortestPathEdge(name, subject, predicate, obj, neighbor, sense))
    if current != target:
        raise ValueError("path does not reach the requested endpoint")
    return ShortestPathResult(source, target, status, actual, examined, tuple(witnesses))
