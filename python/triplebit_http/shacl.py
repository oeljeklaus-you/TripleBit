"""Immutable version-pinned reports from TripleBit's supported SHACL subset."""
from dataclasses import dataclass
import json
import re

_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
SHACL_REPORT_MAX_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class ShaclViolation:
    """One native validation finding; terms retain the engine's RDF lexical form."""

    shape: str
    focus: str
    path: str | None
    constraint: str
    inverse_predicate: str | None = None
    count: int | None = None
    bound: int | None = None
    value: str | None = None
    length: int | None = None
    language: str | None = None
    expected: str | None = None
    comparison_value: str | None = None
    messages: tuple[str, ...] = ()
    severity: str | None = None


@dataclass(frozen=True)
class ShaclReport:
    """A complete read-only result for a pair of graphs at a catalog version."""

    conforms: bool
    version: str
    data_graph: str | None
    shapes_graph: str
    results: tuple[ShaclViolation, ...]


def decode_shacl_report(content, *, data_graph, shapes_graph, version):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate SHACL report field")
            obj[key] = value
        return obj

    def unsigned(value):
        return type(value) is int and 0 <= value < 2**64

    doc = json.loads(content, object_pairs_hook=unique)
    if (not isinstance(doc, dict)
            or set(doc) != {"conforms", "version", "data_graph", "shapes_graph", "results"}
            or doc["data_graph"] != data_graph or doc["shapes_graph"] != shapes_graph
            or not isinstance(doc["version"], str) or not _VERSION.fullmatch(doc["version"])
            or (version is not None and doc["version"] != version)
            or type(doc["conforms"]) is not bool or not isinstance(doc["results"], list)
            or doc["conforms"] != (not doc["results"])):
        raise ValueError("unexpected SHACL report scope or result")
    rows = []
    common = {"shape", "focus", "path", "constraint"}
    value_expected = {"pattern", "minInclusive", "maxInclusive", "minExclusive", "maxExclusive",
                      "equals", "disjoint", "lessThan", "lessThanOrEquals", "languageIn", "in",
                      "nodeKind", "datatype", "class", "or", "and", "xone", "not", "node"}
    for row in doc["results"]:
        if (not isinstance(row, dict) or not common <= row.keys()
                or not all(isinstance(row[k], str) and row[k] for k in ("shape", "focus", "constraint"))
                or (row["path"] is not None and not isinstance(row["path"], str))):
            raise ValueError("invalid SHACL finding")
        kind = row["constraint"]
        optional = {"inverse_predicate", "messages", "severity"}
        if kind in {"minCount", "maxCount"}:
            required = {"count", "bound"}
        elif kind in {"qualifiedMinCount", "qualifiedMaxCount"}:
            required = {"count", "bound", "expected"}
        elif kind in {"minLength", "maxLength"}:
            required = {"value", "length", "bound"}
        elif kind == "uniqueLang":
            required = {"language", "count"}
        elif kind == "hasValue":
            required = {"expected"}
        elif kind == "closed":
            required = {"value"}
        elif kind in value_expected:
            required = {"value", "expected"}
            if kind in {"lessThan", "lessThanOrEquals"}:
                required.add("comparison_value")
        else:
            raise ValueError("unknown SHACL constraint")
        if not (common | required) <= row.keys() or row.keys() - common - required - optional:
            raise ValueError("unexpected SHACL finding fields")
        for key in row.keys() - common:
            value = row[key]
            if key in {"count", "bound", "length"}:
                if not (unsigned(value) or (key == "length" and value is None)):
                    raise ValueError("invalid SHACL finding count")
            elif key == "severity":
                if not isinstance(value, str) or not re.fullmatch(r"<[^<>\s]+>", value):
                    raise ValueError("invalid SHACL finding severity")
            elif key == "messages":
                if (not isinstance(value, list) or not value
                        or not all(isinstance(message, str) and message for message in value)
                        or len(set(value)) != len(value)):
                    raise ValueError("invalid SHACL finding messages")
                row[key] = tuple(value)
            elif not isinstance(value, str):
                raise ValueError("invalid SHACL finding value")
        if kind in {"or", "and", "xone", "not", "node"} and not re.fullmatch(r"(?:<[^<>\s]+>|_:[^<>\s]+)", row["expected"]):
            raise ValueError("invalid SHACL disjunction list head" if kind == "or" else
                             "invalid SHACL negated shape resource" if kind == "not" else
                             "invalid SHACL nested shape resource" if kind == "node" else "invalid SHACL logical list head")
        if kind in {"qualifiedMinCount", "qualifiedMaxCount"}:
            if not re.fullmatch(r"(?:<[^<>\s]+>|_:[^<>\s]+)", row["expected"]):
                raise ValueError("invalid SHACL qualified shape resource")
            if not (row["count"] < row["bound"] if kind == "qualifiedMinCount" else row["count"] > row["bound"]):
                raise ValueError("invalid SHACL qualified cardinality result")
        rows.append(ShaclViolation(**row))
    return ShaclReport(doc["conforms"], doc["version"], data_graph, shapes_graph, tuple(rows))
