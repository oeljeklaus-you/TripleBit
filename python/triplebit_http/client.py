"""Synchronous client for direct SPARQL POST requests."""
from dataclasses import dataclass
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class ServiceError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple[str | None, ...], ...]


class Client:
    def __init__(self, base_url: str, timeout: float = 35):
        self.endpoint = base_url.rstrip("/") + "/v1/sparql"
        self.timeout = timeout

    def _post(self, command: str, sparql: str):
        request = Request(self.endpoint, data=sparql.encode("utf-8"),
                          headers={"Content-Type": "application/sparql-" + command})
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
            return response.headers.get_content_type(), response.read().decode("utf-8")

    def query(self, sparql: str) -> Table | bool | str:
        media, text = self._post("query", sparql)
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
