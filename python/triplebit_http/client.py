"""Synchronous client for the TripleBit v1 HTTP service."""
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import islice
import json
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode


from .evidence import EvidenceResult, decode_evidence

_CATALOG_MAX_BYTES = 1024 * 1024
_CATALOG_MAX_OFFSET = 10**19 - 1
_CATALOG_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_CATALOG_IRI_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")


class ServiceError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]


@dataclass(frozen=True)
class ActiveQuery:
    id: str
    state: str
    elapsed_ms: int


@dataclass(frozen=True)
class GraphCatalogCursor:
    """The catalog version and offset needed together for a subsequent page."""
    version: str
    offset: int

    def __post_init__(self):
        if not isinstance(self.version, str) or not _CATALOG_VERSION.fullmatch(self.version):
            raise ValueError("invalid graph catalog version")
        if type(self.offset) is not int or not 1 <= self.offset <= _CATALOG_MAX_OFFSET:
            raise ValueError("invalid graph catalog offset")


@dataclass(frozen=True)
class GraphCatalogPage:
    """A slice of registered graph IRIs; None denotes the default graph."""
    version: str
    graphs: tuple[str | None, ...]
    next_cursor: GraphCatalogCursor | None


class Client:
    def __init__(self, base_url: str, timeout: float = 35):
        self.endpoint = base_url.rstrip("/") + "/v1/sparql"
        self.timeout = timeout

    def _post(self, command: str, sparql: str, query_id: str | None = None, *,
              parameters: Sequence[tuple[str, str]] = ()):
        headers = {"Content-Type": "application/sparql-" + command}
        if query_id is not None:
            headers["X-TripleBit-Query-ID"] = query_id
        url = self.endpoint + ("?" + urlencode(parameters) if parameters else "")
        return self._request(Request(url, data=sparql.encode("utf-8"), headers=headers))

    def list_graphs(self, *, limit: int = 50,
                    cursor: GraphCatalogCursor | None = None) -> GraphCatalogPage:
        """List a page from a managed service, without opening graph data.

        Pass the returned next_cursor to continue on the same catalog version.
        A stale cursor raises ServiceError(409, "stale_dataset", ...); callers
        must discard the previous pages before starting over.
        """
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("graph catalog limit must be in 1..100")
        if cursor is not None and not isinstance(cursor, GraphCatalogCursor):
            raise TypeError("cursor must be a GraphCatalogCursor or None")
        params: dict[str, int | str] = {"limit": limit}
        offset = 0
        if cursor is not None:
            offset = cursor.offset
            params.update(offset=offset, version=cursor.version)
        url = self.endpoint.removesuffix("/sparql") + "/graphs?" + urlencode(params)
        try:
            media, content = self._request(Request(url, method="GET"), maximum=_CATALOG_MAX_BYTES,
                                           response_kind="graph catalog")
            if media != "application/json":
                raise ValueError("expected application/json")
            page = json.loads(content)
            version, graphs, next_offset = page["version"], page["graphs"], page["next_offset"]
            if (not isinstance(version, str) or not _CATALOG_VERSION.fullmatch(version)
                    or (cursor is not None and version != cursor.version)):
                raise ValueError("unexpected graph catalog version")
            if not isinstance(graphs, list) or len(graphs) > limit:
                raise ValueError("invalid graph catalog entries")
            if not offset and (not graphs or graphs[0] is not None):
                raise ValueError("missing default graph")
            for graph in graphs[1 if offset == 0 else 0:]:
                # Accept raw absolute names without decoding or dereferencing them.
                if not isinstance(graph, str) or not _CATALOG_IRI_SCHEME.match(graph):
                    raise ValueError("invalid named graph")
                graph.encode("utf-8", errors="strict")
            next_cursor = None
            if next_offset is not None:
                if (type(next_offset) is not int
                        or len(graphs) != limit or next_offset != offset + len(graphs)):
                    raise ValueError("invalid graph catalog continuation")
                next_cursor = GraphCatalogCursor(version, next_offset)
            return GraphCatalogPage(version, tuple(graphs), next_cursor)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid graph catalog response") from cause

    def list_queries(self) -> tuple[ActiveQuery, ...]:
        url = self.endpoint.removesuffix("/sparql") + "/queries"
        media, text = self._request(Request(url, method="GET"))
        if media != "application/json":
            raise ServiceError(200, "response_format", "expected a JSON query list")
        return tuple(ActiveQuery(**entry) for entry in json.loads(text)["queries"])

    def cancel(self, query_id: str) -> None:
        url = self.endpoint.removesuffix("/sparql") + "/queries/" + quote(query_id, safe="")
        self._request(Request(url, method="DELETE"))

    def retrieve(self, *, graph: str | None, text: str = "", vector: Sequence[float] | None = None,
                 filter_name: str | None = None, expand: str | None = None, limit: int = 10,
                 candidates: int = 32, vector_budget: int = 0, edges: int = 16, depth: int = 1,
                 query_id: str | None = None) -> EvidenceResult:
        """Request same-generation evidence from an explicitly configured graph.

        Use graph=None for the default graph and filter_name for a server
        registered alias, never a SPARQL query or a local file path.
        """
        if graph is not None and not isinstance(graph, str):
            raise TypeError("graph must be an absolute IRI or None")
        payload = {"graph": graph, "text": text, "limit": limit, "candidates": candidates,
                   "vector_budget": vector_budget, "edges": edges, "depth": depth}
        if vector is not None:
            values = list(islice(vector, 4097))
            if len(values) > 4096:
                raise ValueError("evidence vector exceeds 4096 dimensions")
            payload["vector"] = values
        if filter_name is not None:
            payload["filter"] = filter_name
        if expand is not None:
            payload["expand"] = expand
        h = {"Content-Type": "application/json"}
        if query_id is not None:
            h["X-TripleBit-Query-ID"] = query_id
        url = self.endpoint.removesuffix("/sparql") + "/retrieve"
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(body) > 128 * 1024:
            raise ValueError("evidence request exceeds 128 KiB")
        request = Request(url, data=body, headers=h)
        try:
            media, content = self._request(request, maximum=1024 * 1024, response_kind="evidence")
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_evidence(json.loads(content), None if graph is None else f"<{graph}>")
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid evidence response") from cause

    def _request(self, request, *, maximum=None, response_kind="response"):
        try:
            response = urlopen(request, timeout=self.timeout)
        except HTTPError as exc:
            with exc:
                try:
                    error = json.load(exc)
                    code, message = error["code"], error["message"]
                except (ValueError, KeyError, TypeError):
                    code, message = "http_error", exc.reason
                raise ServiceError(exc.code, code, str(message)) from exc
        with response:
            if response.headers.get("X-TripleBit-API-Version") != "1":
                raise ServiceError(response.status, "version_mismatch", "expected TripleBit HTTP API v1")
            content = response.read() if maximum is None else response.read(maximum + 1)
            if maximum is not None and len(content) > maximum:
                raise ServiceError(response.status, "response_too_large",
                                   f"{response_kind} response exceeds 1 MiB")
            return response.headers.get_content_type(), content.decode("utf-8")

    def query(self, sparql: str, *, query_id: str | None = None,
              default_graph_uris: Sequence[str] = (),
              named_graph_uris: Sequence[str] = ()) -> Table | bool | str:
        """Run a read, optionally scoped to registered graph IRIs on a managed service.

        Nonempty selectors replace any FROM or FROM NAMED clauses in sparql.
        They are graph names, not URLs to fetch. With no selectors the full
        existing query behavior and result types are unchanged.
        """
        parameters = []
        for key, graph_uris in (("default-graph-uri", default_graph_uris),
                                ("named-graph-uri", named_graph_uris)):
            if isinstance(graph_uris, (str, bytes, bytearray)):
                raise TypeError("pass a sequence of graph IRI strings, not a single string")
            for uri in graph_uris:
                if not isinstance(uri, str):
                    raise TypeError("graph selectors must be IRI strings")
                if len(parameters) == 16:
                    raise ValueError("expected at most 16 graph selectors")
                parameters.append((key, uri))
        if parameters:
            media, text = self._post("query", sparql, query_id, parameters=parameters)
        else:
            media, text = self._post("query", sparql, query_id)
        if media == "application/sparql-results+json":
            return json.loads(text)["boolean"]
        if media == "application/n-triples":
            return text
        if media != "text/tab-separated-values":
            raise ServiceError(200, "response_format", "unknown query response format")
        lines = text.removesuffix("\n").split("\n")
        columns = tuple(word[1:] for word in lines[0].split("\t")) if lines[0] else ()
        rows = tuple(tuple(value or None for value in line.split("\t")) if columns else () for line in lines[1:])
        return Table(columns, rows)

    def update(self, sparql: str) -> None:
        self._post("update", sparql)
