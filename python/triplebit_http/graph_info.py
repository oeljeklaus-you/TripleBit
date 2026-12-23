"""Bounded selected-graph count receipts shared by the service and SDK."""
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class GraphInfo:
    graph: str | None
    version: str
    triples: int
    wal_segments: int


def parse_graph_info(output, graph, version):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate graph info field")
            result[key] = value
        return result

    result = json.loads(output, object_pairs_hook=unique_fields)
    if (type(result) is not dict or result.keys() != {"scope", "graph", "version", "triples", "wal_segments"}
            or result["scope"] != "single_graph" or result["version"] != version
            or result["graph"] != (None if graph == "DEFAULT" else graph)
            or any(type(result[k]) is not int or not 0 <= result[k] < 2**64
                   for k in ("triples", "wal_segments"))):
        raise ValueError("invalid graph info receipt")
    return result
