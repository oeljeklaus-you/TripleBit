"""Immutable values from the read-only evidence endpoint."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class EvidenceEdge:
    subject: str
    predicate: str
    object: str
    depth: int


@dataclass(frozen=True)
class EvidencePath:
    target: str
    edge_indices: tuple[int, ...]
    edges: tuple[EvidenceEdge, ...]


@dataclass(frozen=True)
class EvidenceSource:
    state: str
    reason: str | None
    document: str | None
    revision: str | None
    representation: str | None
    start: int | None
    end: int | None
    quote: str | None


@dataclass(frozen=True)
class EvidenceHit:
    resource: str
    score: float
    text_rank: int
    vector_rank: int
    cosine: float | None
    text: EvidenceEdge | None
    embedding: EvidenceEdge | None
    edges: tuple[EvidenceEdge, ...]
    paths: tuple[EvidencePath, ...]
    source: EvidenceSource


@dataclass(frozen=True)
class EvidenceResult:
    version: str
    graph: str | None
    hits: tuple[EvidenceHit, ...]


def _string(value):
    if type(value) is not str:
        raise ValueError("invalid evidence string")
    return value


def _integer(value):
    if type(value) is not int or value < 0:
        raise ValueError("invalid evidence integer")
    return value


def _number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("invalid evidence score")
    return float(value)


def _nullable(parser, value):
    return None if value is None else parser(value)


def _array(value):
    if type(value) is not list:
        raise ValueError("invalid evidence array")
    return value


def _edge(obj):
    return EvidenceEdge(_string(obj["subject"]), _string(obj["predicate"]),
                        _string(obj["object"]), _integer(obj["depth"]))


def _source(obj):
    source = EvidenceSource(
        _string(obj["state"]), _nullable(_string, obj["reason"]),
        _nullable(_string, obj["document"]), _nullable(_string, obj["revision"]),
        _nullable(_string, obj["representation"]), _nullable(_integer, obj["start"]),
        _nullable(_integer, obj["end"]), _nullable(_string, obj["quote"]),
    )
    if source.state == "complete":
        if (source.reason is not None or not source.document or not source.revision or not source.representation
                or source.start is None or source.end is None or not source.quote
                or source.end - source.start != len(source.quote)):
            raise ValueError("invalid evidence source span")
    elif source.state not in ("partial", "missing", "invalid") or not source.reason or any(
            item is not None for item in (source.start, source.end, source.quote)):
        raise ValueError("invalid evidence source state")
    return source


def _hit(obj):
    resource = _string(obj["resource"])
    edges = tuple(_edge(edge) for edge in _array(obj["edges"]))
    targets = set()
    paths = []
    for wire_path in _array(obj["paths"]):
        target = _string(wire_path["target"])
        indices = tuple(_integer(i) for i in _array(wire_path["edge_indices"]))
        if not indices or target in targets or any(i >= len(edges) for i in indices):
            raise ValueError("invalid evidence path")
        chain = tuple(edges[i] for i in indices)
        seen = {resource}
        last = resource
        for depth, edge in enumerate(chain, 1):
            if edge.subject != last or edge.depth != depth or edge.object in seen:
                raise ValueError("discontinuous evidence path")
            last = edge.object
            seen.add(last)
        if last != target:
            raise ValueError("wrong evidence target")
        paths.append(EvidencePath(target, indices, chain))
        targets.add(target)
    text = _nullable(_edge, obj["text"])
    embedding = _nullable(_edge, obj["embedding"])
    text_rank = _integer(obj["text_rank"])
    vector_rank = _integer(obj["vector_rank"])
    cosine = _nullable(_number, obj["cosine"])
    if (bool(text_rank) != (text is not None) or bool(vector_rank) != (embedding is not None)
            or bool(vector_rank) != (cosine is not None)
            or any(edge.subject != resource or edge.depth != 0 for edge in (text, embedding) if edge is not None)):
        raise ValueError("invalid ranked evidence")
    return EvidenceHit(resource, _number(obj["score"]), text_rank, vector_rank, cosine, text,
                       embedding, edges, tuple(paths), _source(obj["source"]))


def decode_evidence(obj, expected_graph):
    graph = _nullable(_string, obj["graph"])
    version = _string(obj["version"])
    if graph != expected_graph or not version:
        raise ValueError("evidence scope or version mismatch")
    return EvidenceResult(version, graph, tuple(_hit(hit) for hit in _array(obj["hits"])))
