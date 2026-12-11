"""Immutable first-witness edges from a versioned neighborhood read."""
from dataclasses import dataclass
import re


VERSION_TOKEN = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
_BLANK = re.compile(r"_:[^\s<>\x00-\x1f\x7f]{1,2046}")


@dataclass(frozen=True)
class NeighborhoodEdge:
    graph: str | None
    subject: str
    predicate: str
    object: str
    neighbor: str
    direction: str
    hop: int


@dataclass(frozen=True)
class NeighborhoodResult:
    root: str
    version: str
    examined_edges: int
    truncated: bool
    edges: tuple[NeighborhoodEdge, ...]


def resource(term: str, *, blank: bool = False) -> str:
    if not isinstance(term, str):
        raise TypeError("expected an RDF term string")
    if len(term.encode("utf-8")) > 2048:
        raise ValueError("RDF term exceeds 2048 bytes")
    if blank and _BLANK.fullmatch(term):
        return term
    value = term[1:-1] if term.startswith("<") and term.endswith(">") else term
    if not _IRI_SCHEME.match(value) or any(
            ch.isspace() or ord(ch) <= 32 or ord(ch) == 127 or ch in '<>"{}|^\x60\\' for ch in value):
        raise ValueError("expected an absolute IRI or a versioned blank node" if blank else "expected an absolute IRI")
    return f"<{value}>"


def _term(value):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError("invalid RDF term")
    value.encode("utf-8")
    return value


def decode_neighborhood(payload, *, root, version, graph, all_graphs, predicates, direction, max_hops, max_edges):
    actual = payload["version"]
    examined, truncated = payload["examined_edges"], payload["truncated"]
    edges = payload["edges"]
    if (payload["root"] != root or not isinstance(actual, str) or not VERSION_TOKEN.fullmatch(actual)
            or (version is not None and actual != version)):
        raise ValueError("unexpected neighborhood root or version")
    if (type(examined) is not int or not 0 <= examined <= max_edges or type(truncated) is not bool
            or (truncated and examined != max_edges) or not isinstance(edges, list) or len(edges) > examined):
        raise ValueError("invalid neighborhood bounds")
    seen = {root: 0}
    last_hop = 0
    result = []
    for row in edges:
        name, sense, hop = row["graph"], row["direction"], row["hop"]
        subject, predicate, obj, neighbor = (_term(row[k]) for k in ("subject", "predicate", "object", "neighbor"))
        if ((name is not None and not (isinstance(name, str) and name.startswith("<") and name.endswith(">")))
                or (not all_graphs and name != graph)
                or (predicates and predicate not in predicates)
                or sense not in ("out", "in") or (direction != "both" and sense != direction)
                or type(hop) is not int or not max(1, last_hop) <= hop <= max_hops):
            raise ValueError("invalid neighborhood witness")
        parent, child = (subject, obj) if sense == "out" else (obj, subject)
        if (neighbor != child or neighbor in seen or seen.get(parent) != hop - 1
                or not parent.startswith(("<", "_:"))):
            raise ValueError("discontinuous neighborhood witness")
        last_hop = hop
        seen[neighbor] = hop
        result.append(NeighborhoodEdge(name, subject, predicate, obj, neighbor, sense, hop))
    return NeighborhoodResult(root, actual, examined, truncated, tuple(result))
