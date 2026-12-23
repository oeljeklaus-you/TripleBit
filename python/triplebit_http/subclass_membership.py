"""Strict typed receipts for explicit bounded type membership profiles."""
from dataclasses import dataclass
import json
import re

from .auth import valid_export_graph_iri
from .neighborhood import VERSION_TOKEN

MEMBERSHIP_MAX_BYTES = 1024 * 1024
MEMBERSHIP_MAX_PAIRS = 10000
_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True)
class MembershipPair:
    entity: str
    class_iri: str


@dataclass(frozen=True)
class SubclassMembership:
    version: str
    data_graph: str
    schema_graph: str
    pairs: tuple[MembershipPair, ...]


@dataclass(frozen=True)
class DomainRangeMembership(SubclassMembership):
    profile: str = "domain_range_subclass"


def membership_graph(value):
    return valid_export_graph_iri(value) and len(value.encode("utf-8")) <= 2046


def _term(value):
    if type(value) is not str or not value.startswith("<") or not value.endswith(">"):
        raise ValueError("invalid RDF IRI term")
    inner = value[1:-1]
    if (not _IRI_SCHEME.match(inner) or any(
            c.isspace() or ord(c) <= 32 or ord(c) == 127 or c in '<>"{}|^`\\' for c in inner)):
        raise ValueError("invalid RDF IRI term")
    value.encode("utf-8")
    return value


def parse_subclass_membership(content, data, schema, version):
    return _parse_membership(content, data, schema, version, domain_range=False)


def parse_domain_range_membership(content, data, schema, version):
    return _parse_membership(content, data, schema, version, domain_range=True)


def _parse_membership(content, data, schema, version, *, domain_range):
    def fields(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("duplicate membership field")
            result[k] = v
        return result
    if len(content) > MEMBERSHIP_MAX_BYTES:
        raise ValueError("membership result exceeds budget")
    raw = json.loads(content, object_pairs_hook=fields)
    required = {"version", "data_graph", "schema_graph", "pairs"} | ({"profile"} if domain_range else set())
    if (type(raw) is not dict or raw.keys() != required
            or (domain_range and raw["profile"] != "domain_range_subclass")
            or not isinstance(raw["version"],str) or not VERSION_TOKEN.fullmatch(raw["version"])
            or raw["version"] != version or raw["data_graph"] != f"<{data}>"
            or raw["schema_graph"] != f"<{schema}>" or type(raw["pairs"]) is not list
            or len(raw["pairs"]) > MEMBERSHIP_MAX_PAIRS):
        raise ValueError("invalid membership receipt")
    seen, result = set(), []
    for row in raw["pairs"]:
        if type(row) is not dict or row.keys() != {"entity", "class"}:
            raise ValueError("invalid membership pair")
        pair = MembershipPair(_term(row["entity"]), _term(row["class"]))
        if pair in seen:
            raise ValueError("duplicate membership pair")
        seen.add(pair)
        result.append(pair)
    cls = DomainRangeMembership if domain_range else SubclassMembership
    return cls(version, data, schema, tuple(result))
