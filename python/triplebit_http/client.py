"""Synchronous client for direct SPARQL POST requests."""
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import islice
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode


from .evidence import EvidenceResult, decode_evidence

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
            media, content = self._request(request, maximum=1024 * 1024)
            if media != "application/json":
                raise ValueError("expected application/json")
            return decode_evidence(json.loads(content), None if graph is None else f"<{graph}>")
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as cause:
            raise ServiceError(200, "response_format", "invalid evidence response") from cause

    def _request(self, request, *, maximum=None):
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
                raise ServiceError(response.status, "response_too_large", "evidence response exceeds 1 MiB")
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
