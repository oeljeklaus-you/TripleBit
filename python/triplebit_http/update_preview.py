"""Strict native staged preview response decoding (no commit receipt)."""
from dataclasses import dataclass
import json

from .auth import valid_export_graph_iri
from .shacl import ShaclReport, decode_shacl_report


@dataclass(frozen=True)
class UpdatePreview:
    """A successful staged preview, not proof or receipt of a commit."""
    version: str
    staged_inserted: int
    staged_deleted: int
    registered_graphs: tuple[str, ...]
    removed_graphs: tuple[str, ...]
    shacl_conforms: bool | None

    @property
    def status(self) -> str:
        return "preview"


@dataclass(frozen=True)
class UpdatePreviewRejection:
    """A staged SHACL rejection; no successful staging counts or commit."""
    report: ShaclReport

    @property
    def status(self) -> str:
        return "rejected"

    @property
    def version(self) -> str:
        return self.report.version

    @property
    def shacl_conforms(self) -> bool:
        return False


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate update preview field")
        result[key] = value
    return result


def decode_update_preview(content, *, version, data_graph=None, shapes_graph=None, exit_code=0):
    doc = json.loads(content, object_pairs_hook=_unique)
    if not isinstance(doc, dict):
        raise ValueError("invalid update preview")
    if exit_code == 3:
        if shapes_graph is None or set(doc) != {"conforms", "results"}:
            raise ValueError("unexpected staged validation report")
        report = {**doc, "version": version, "data_graph": data_graph, "shapes_graph": shapes_graph}
        if decode_shacl_report(json.dumps(report), data_graph=data_graph,
                               shapes_graph=shapes_graph, version=version).conforms:
            raise ValueError("unexpected conforming rejection")
        return {"status": "rejected", "version": version, "shacl_conforms": False,
                "data_graph": data_graph, "shapes_graph": shapes_graph, "results": doc["results"]}
    keys = {"status", "version", "staged_inserted", "staged_deleted", "registered_graphs", "removed_graphs"}
    if shapes_graph is not None:
        keys.add("shacl_conforms")
    if (exit_code != 0 or set(doc) != keys or doc["status"] != "preview"
            or doc["version"] != version or (shapes_graph is not None and doc["shacl_conforms"] is not True)
            or not all(type(doc[k]) is int and 0 <= doc[k] < 2**64
                       for k in ("staged_inserted", "staged_deleted"))):
        raise ValueError("unexpected update preview response")
    for field in ("registered_graphs", "removed_graphs"):
        terms = doc[field]
        if (not isinstance(terms, list) or not all(isinstance(t, str) and valid_export_graph_iri(t) for t in terms)
                or len(set(terms)) != len(terms)):
            raise ValueError("invalid update preview graph names")
    if set(doc["registered_graphs"]) & set(doc["removed_graphs"]):
        raise ValueError("overlapping update preview graph changes")
    return doc

def decode_preview_response(content, *, version, data_graph=None, shapes_graph=None):
    """Decode the public response; distinguish rejection from success."""
    doc = json.loads(content, object_pairs_hook=_unique)
    if not isinstance(doc, dict):
        raise ValueError("invalid update preview response")
    if doc.get("status") == "rejected":
        if (shapes_graph is None or set(doc) != {"status", "version", "shacl_conforms",
                "data_graph", "shapes_graph", "results"} or doc["version"] != version
                or doc["data_graph"] != data_graph or doc["shapes_graph"] != shapes_graph
                or doc["shacl_conforms"] is not False):
            raise ValueError("unexpected staged validation scope or result")
        report = decode_shacl_report(json.dumps({"version": doc["version"], "conforms": False,
            "data_graph": doc["data_graph"], "shapes_graph": doc["shapes_graph"], "results": doc["results"]}),
            version=version, data_graph=data_graph, shapes_graph=shapes_graph)
        return UpdatePreviewRejection(report)
    doc = decode_update_preview(json.dumps(doc), version=version, data_graph=data_graph,
                                shapes_graph=shapes_graph)
    return UpdatePreview(doc["version"], doc["staged_inserted"], doc["staged_deleted"],
                         tuple(doc["registered_graphs"]), tuple(doc["removed_graphs"]),
                         doc.get("shacl_conforms"))
