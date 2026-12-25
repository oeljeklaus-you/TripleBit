"""Strict bounded personalized rank wire contract, shared by the server and client.

Result IRIs are RDF data, never interpreted as selectors, URLs or code.
"""
from dataclasses import dataclass
from itertools import islice
import json
import math
import re
from urllib.parse import parse_qsl, urlencode

from .auth import valid_export_graph_iri
from .neighborhood import VERSION_TOKEN, resource

RANK_ROUTE = "/v1/personalized-rank"
RANK_MAX_QUERY_BYTES = 8192
RANK_MAX_RESULT_BYTES = 1024 * 1024
RANK_MAX_NATIVE_TERM_BYTES = 4096
RANK_MAX_PREDICATES = 8
RANK_MAX_TIMEOUT_MS = 30000
RANK_DAMPING = 0.85
_BOUNDS = {
    "max_hops": (3, 8),
    "max_nodes": (512, 1024),
    "max_edges": (1000, 1000),
    "iterations": (20, 32),
    "top_k": (20, 32),
}
_BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")
_LEXICAL_ESCAPE = re.compile(r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8})")
_LIMITS = {"node_limit", "edge_limit", "term_limit", "label_limit", "workspace_limit"}
_MASS_TOLERANCE = 1e-9
_FIELDS = {
    "status", "seed", "graph", "predicates", "max_hops", "max_nodes", "max_edges",
    "top_k", "requested_iterations", "damping", "examined_edges", "transition_edges",
    "discovered_nodes", "expanded_nodes", "iterations", "total_mass", "ranks", "version",
}


def _iri(value):
    term = resource(value)
    if len(term.encode("utf-8")) > 2048 or not valid_export_graph_iri(term[1:-1]):
        raise ValueError("expected an absolute rank IRI up to 2048 bytes")
    return term


def _counter(value, maximum, minimum=0):
    return type(value) is int and minimum <= value <= maximum


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


@dataclass(frozen=True)
class RankRequest:
    seed: str
    graph: str | None
    predicates: tuple[str, ...]
    max_hops: int
    max_nodes: int
    max_edges: int
    iterations: int
    top_k: int
    version: str | None

    def query(self):
        params = [("seed", self.seed)]
        if self.graph is not None:
            params.append(("graph", self.graph))
        params.extend(("predicate", p) for p in self.predicates)
        params.extend((key, str(getattr(self, key))) for key in _BOUNDS)
        if self.version is not None:
            params.append(("version", self.version))
        encoded = urlencode(params)
        if len(encoded) > RANK_MAX_QUERY_BYTES:
            raise ValueError("personalized rank parameters exceed 8192 bytes")
        return encoded

    def native_args(self):
        args = [self.seed]
        if self.graph is not None:
            args.extend(("--graph", self.graph))
        for p in self.predicates:
            args.extend(("--predicate", p))
        for key in _BOUNDS:
            args.extend(("--" + key.replace("_", "-"), str(getattr(self, key))))
        if self.version is not None:
            args.extend(("--expect-version", self.version))
        # The service owns the native deadline, not the request.
        return args


def rank_request(seed, *, graph=None, predicates=(), max_hops=3, max_nodes=512,
                 max_edges=1000, iterations=20, top_k=20, version=None):
    seed = _iri(seed)
    graph = None if graph is None else _iri(graph)
    if isinstance(predicates, (str, bytes, bytearray)):
        raise TypeError("pass a sequence of predicate IRI strings")
    selected = tuple(sorted(_iri(p) for p in islice(predicates, RANK_MAX_PREDICATES + 1)))
    if not 1 <= len(selected) <= RANK_MAX_PREDICATES or len(set(selected)) != len(selected):
        raise ValueError("expected one to eight distinct rank predicate IRIs")
    values = (max_hops, max_nodes, max_edges, iterations, top_k)
    for (key, (_, maximum)), value in zip(_BOUNDS.items(), values):
        if not _counter(value, maximum, 1):
            raise ValueError(f"{key} must be in 1..{maximum}")
    if version is not None and (type(version) is not str or not VERSION_TOKEN.fullmatch(version)):
        raise ValueError("invalid dataset version")
    return RankRequest(seed, graph, selected, *values, version)


def parse_rank_query(query):
    if len(query) > RANK_MAX_QUERY_BYTES or _BAD_PERCENT.search(query):
        raise ValueError("invalid personalized rank parameters")
    pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True, errors="strict",
                      max_num_fields=len(_BOUNDS) + 3 + RANK_MAX_PREDICATES)
    scalar = [(k, v) for k, v in pairs if k != "predicate"]
    options = dict(scalar)
    if (options.keys() - {"seed", "graph", "version", *_BOUNDS}
            or len(options) != len(scalar) or "seed" not in options
            or not all(v for _, v in pairs)):
        raise ValueError("unknown, repeated or empty rank parameter")
    limits = {}
    for key, (default, _) in _BOUNDS.items():
        text = options.get(key, str(default))
        if not re.fullmatch(r"[0-9]{1,4}", text):
            raise ValueError("invalid rank bound")
        limits[key] = int(text)
    return rank_request(options["seed"], graph=options.get("graph"),
                        predicates=(v for k, v in pairs if k == "predicate"),
                        version=options.get("version"), **limits)


@dataclass(frozen=True)
class PersonalizedRankNode:
    iri: str
    hop: int
    score: float


@dataclass(frozen=True)
class PersonalizedRankResult:
    status: str
    seed: str
    graph: str | None
    predicates: tuple[str, ...]
    version: str
    max_hops: int
    max_nodes: int
    max_edges: int
    top_k: int
    requested_iterations: int
    damping: float
    examined_edges: int
    transition_edges: int
    discovered_nodes: int
    expanded_nodes: int
    iterations: int
    total_mass: float
    ranks: tuple[PersonalizedRankNode, ...]


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("ambiguous rank response")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("non-finite rank number")


def _iri_token(value):
    # Native graphs can contain lexical relative or escaped IRI tokens.
    # They are output data only; accepting a lexical token as evidence
    # does not allow it as an absolute request selector.
    if (type(value) is not str or len(value) < 3 or not value.startswith("<") or not value.endswith(">")
            or len(value.encode("utf-8")) > RANK_MAX_NATIVE_TERM_BYTES):
        raise ValueError("invalid rank IRI token")
    content = value[1:-1]
    pos = 0
    while pos < len(content):
        ch = content[pos]
        if ch == "\\":
            escape = _LEXICAL_ESCAPE.match(content, pos)
            if escape is None:
                raise ValueError("invalid rank IRI escape")
            cp = int(escape.group()[2:], 16)
            if cp > 0x10ffff or 0xd800 <= cp <= 0xdfff:
                raise ValueError("invalid rank IRI code point")
            pos = escape.end()
        else:
            if ch.isspace() or ord(ch) <= 32 or 0x7f <= ord(ch) <= 0x9f or ch in '<>"{}|^`':
                raise ValueError("invalid rank IRI character")
            pos += 1
    return value


def decode_rank(content, request):
    if isinstance(content, (bytes, bytearray)):
        if len(content) > RANK_MAX_RESULT_BYTES:
            raise ValueError("rank response exceeds 1 MiB")
        content = content.decode("utf-8", errors="strict")
    elif not isinstance(content, str) or len(content.encode("utf-8")) > RANK_MAX_RESULT_BYTES:
        raise ValueError("invalid rank response size")
    payload = json.loads(content, object_pairs_hook=_unique_fields, parse_constant=_reject_constant)
    if type(payload) is not dict or set(payload) != _FIELDS:
        raise ValueError("unexpected rank response fields")
    status, version = payload["status"], payload["version"]
    if (type(status) is not str or status not in {"complete", "unknown_seed", *_LIMITS}
            or type(version) is not str or not VERSION_TOKEN.fullmatch(version)
            or request.version is not None and version != request.version
            or payload["seed"] != request.seed or payload["graph"] != request.graph
            or payload["predicates"] != list(request.predicates)):
        raise ValueError("unexpected rank status, scope or version")
    for key in ("max_hops", "max_nodes", "max_edges", "top_k", "requested_iterations"):
        value = getattr(request, "iterations" if key == "requested_iterations" else key)
        if type(payload[key]) is not int or payload[key] != value:
            raise ValueError("rank response disagrees with requested bounds")
    if not _number(payload["damping"]) or payload["damping"] != RANK_DAMPING:
        raise ValueError("unexpected rank damping")
    examined, transitions = payload["examined_edges"], payload["transition_edges"]
    discovered, expanded = payload["discovered_nodes"], payload["expanded_nodes"]
    iterations, mass, rows = payload["iterations"], payload["total_mass"], payload["ranks"]
    if (not _counter(examined, request.max_edges) or not _counter(transitions, examined)
            or not _counter(discovered, request.max_nodes) or not _counter(expanded, discovered)
            or not _counter(iterations, request.iterations) or not _number(mass)
            or not isinstance(rows, list)):
        raise ValueError("invalid rank counters")
    result = []
    if status != "complete":
        if rows or iterations != 0 or mass != 0:
            raise ValueError("incomplete rank exposed partial scores")
        if (status == "unknown_seed" and any((examined, transitions, discovered, expanded))
                or status == "edge_limit" and examined != request.max_edges
                or status == "node_limit" and discovered != request.max_nodes):
            raise ValueError("rank refusal counter disagrees with limit")
    else:
        if (iterations != request.iterations or not 1 <= expanded <= discovered
                or transitions < discovered - 1 or abs(mass - 1) > _MASS_TOLERANCE
                or len(rows) != min(request.top_k, discovered)):
            raise ValueError("incomplete successful rank response")
        seen = set()
        previous = None
        for row in rows:
            if type(row) is not dict or set(row) != {"iri", "hop", "score"}:
                raise ValueError("invalid rank result row")
            iri = _iri_token(row["iri"])
            hop, score = row["hop"], row["score"]
            if (iri in seen or not _counter(hop, request.max_hops)
                    or (hop == 0) != (iri == request.seed)
                    or not _number(score) or not 0 <= score <= 1 + _MASS_TOLERANCE):
                raise ValueError("invalid rank result vertex")
            key = (-score, iri[1:-1])
            if previous is not None and key < previous:
                raise ValueError("unexpected rank result ordering")
            previous = key
            seen.add(iri)
            result.append(PersonalizedRankNode(iri, hop, float(score)))
        returned_mass = math.fsum(node.score for node in result)
        if returned_mass > mass + _MASS_TOLERANCE:
            raise ValueError("rank result mass exceeds full graph")
        if len(result) == discovered:
            if (request.seed not in seen or abs(returned_mass - mass) > _MASS_TOLERANCE
                    or sum(node.hop < request.max_hops for node in result) != expanded):
                raise ValueError("inconsistent complete rank result")
    return PersonalizedRankResult(status, request.seed, request.graph, request.predicates, version,
                                  request.max_hops, request.max_nodes, request.max_edges, request.top_k,
                                  request.iterations, RANK_DAMPING, examined, transitions, discovered,
                                  expanded, iterations, float(mass), tuple(result))
