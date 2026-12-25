"""Exact, bounded full-integrity verification receipts shared by client and service."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class DatasetVerification:
    """One verified catalog generation, whole dataset or one selected graph."""
    version: str
    scope: str
    graph: str | None = None
    graphs: int | None = None
    triples: int | None = None


def parse_verification_receipt(output, graph, version, with_triple_count=False):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate verification receipt field")
            result[key] = value
        return result

    result = json.loads(output, object_pairs_hook=unique_fields)
    common = {"status": "verified", "version": version}
    if graph is None:
        if with_triple_count:
            raise ValueError("triple count requires a single graph")
        if (type(result) is not dict or result.keys() != {"status", "scope", "version", "graphs"}
                or result["scope"] != "dataset" or type(result["graphs"]) is not int
                or not 1 <= result["graphs"] < 2**64
                or any(result[k] != v for k, v in common.items())):
            raise ValueError("invalid whole-dataset verification receipt")
    else:
        expected = {**common, "scope": "single_graph", "graph": None if graph == "DEFAULT" else graph}
        if with_triple_count:
            if (type(result) is not dict or result.keys() != expected.keys() | {"triples"}
                    or type(result["triples"]) is not int or not 0 <= result["triples"] < 2**64
                    or any(result[k] != v for k, v in expected.items())):
                raise ValueError("invalid single-graph count verification receipt")
        elif result != expected:
            raise ValueError("invalid single-graph verification receipt")
    return result
