"""Normalize a bounded, flat Graph Store POST before opening its write transaction."""
from email import policy
from email.parser import BytesHeaderParser
import re
import sys

MAX_BODY = 64 * 1024
MAX_HEADER = 2048
MAX_PARTS = 8
MAX_TRIPLES = 8192
MAX_UPDATE = 1024 * 1024
# A narrow MIME boundary profile: ASCII bchars with no embedded spaces.
_BOUNDARY = re.compile(r"[A-Za-z0-9'()+_,./:=?-]{1,70}")
_SYNTAX = {"application/n-triples": "nt", "text/turtle": "turtle"}
_BASE = "http://localhost/v1/data"
BAD_DOCUMENT, UNSUPPORTED, TOO_LARGE, RDF_EXTRA_REQUIRED = 2, 3, 4, 5


class Unsupported(ValueError):
    pass


class TooLarge(ValueError):
    pass


def _headers(raw):
    if len(raw) > MAX_HEADER:
        raise TooLarge
    if not raw or not raw.isascii() or b"\0" in raw:
        raise ValueError
    # Parse headers only; never delegate the body or allow MIME recursion.
    parser = BytesHeaderParser(policy=policy.default)
    message = parser.parsebytes(raw + b"\r\n\r\n")
    if message.defects or any(header.defects for header in message.values()):
        raise ValueError
    return message


def _documents(content_type, body):
    if len(body) > MAX_BODY:
        raise TooLarge
    outer = content_type.encode("ascii")
    if b"\r" in outer or b"\n" in outer:
        raise ValueError
    media = _headers(b"Content-Type: " + outer)["Content-Type"]
    if media.content_type != "multipart/form-data":
        raise Unsupported
    boundary = media.params.get("boundary", "")
    if set(media.params) != {"boundary"} or not _BOUNDARY.fullmatch(boundary):
        raise ValueError
    delimiter = re.compile(rb"(?:\A|\r\n)--" + re.escape(boundary.encode("ascii"))
                           + rb"(?P<end>--)?[ \t]*(?:\r\n|\Z)")
    boundaries = delimiter.finditer(body)
    first = next(boundaries, None)
    if first is None or first.start() != 0 or first["end"] is not None:
        raise ValueError
    begin = first.end()
    for count, marker in enumerate(boundaries, 1):
        if count > MAX_PARTS:
            raise TooLarge
        part = body[begin:marker.start()]
        header, sep, payload = part.partition(b"\r\n\r\n")
        if not sep:
            raise ValueError
        fields = _headers(header)
        if set(k.lower() for k in fields.keys()) - {"content-type", "content-disposition"}:
            raise Unsupported
        if len(fields.get_all("Content-Type", ())) != 1 or len(fields.get_all("Content-Disposition", ())) != 1:
            raise ValueError
        kind, disposition = fields["Content-Type"], fields["Content-Disposition"]
        if disposition.content_disposition != "form-data" or not disposition.params.get("name"):
            raise ValueError
        # Attachment names are labels, never paths, sources, or format hints.
        if (kind.content_type not in _SYNTAX or set(kind.params) - {"charset"}
                or kind.params.get("charset", "utf-8").lower() not in {"utf-8", "utf8"}):
            raise Unsupported
        yield _SYNTAX[kind.content_type], payload.decode("utf-8")
        if marker["end"] is not None:
            if body[marker.end():].strip(b" \t\r\n"):
                raise ValueError
            return
        begin = marker.end()
    raise ValueError


def normalize(content_type, body, destination, *, create_only=False, base=_BASE):
    import rdflib
    from rdflib import BNode, Graph, Literal, URIRef

    from .auth import valid_export_graph_iri
    from .rdf_import import write_graph_update

    # Limit aggregate work before retaining RDF terms, not just final output.
    # The worker process also has a parent-enforced wall-clock deadline.
    triples, term_bytes = 0, 0

    class BoundedGraph(Graph):
        def add(self, triple):
            nonlocal triples, term_bytes
            triples += 1
            for term in triple:
                # Only validated RDF terms reach the existing update writer.
                # The request does not supply any text interpreted as SPARQL.
                if isinstance(term, URIRef) and not valid_export_graph_iri(str(term)):
                    raise ValueError
                if isinstance(term, Literal):
                    if term.datatype and not valid_export_graph_iri(str(term.datatype)):
                        raise ValueError
                    if term.language and not re.fullmatch(r"[A-Za-z]+(?:-[A-Za-z0-9]+)*", term.language):
                        raise ValueError
                    term_bytes += len(str(term.language or term.datatype or "").encode("utf-8"))
                term_bytes += len(str(term).encode("utf-8")) + 8
            if triples > MAX_TRIPLES or term_bytes > MAX_UPDATE:
                raise TooLarge
            return super().add(triple)

        def addN(self, quads):
            for subject, predicate, obj, graph in quads:
                if graph.identifier != self.identifier:
                    raise Unsupported
                self.add((subject, predicate, obj))
            return self

    class Output:
        def __init__(self):
            self.data = bytearray()

        def write(self, line):
            raw = line.encode("utf-8")
            if len(self.data) + len(raw) > MAX_UPDATE:
                raise TooLarge
            self.data.extend(raw)

    rdflib.NORMALIZE_LITERALS = False
    union = Graph()
    for syntax, document in _documents(content_type, body):
        graph = BoundedGraph().parse(data=document, format=syntax, publicID=base)
        blanks = {}

        def scope(term):
            return blanks.setdefault(term, BNode()) if isinstance(term, BNode) else term

        for subject, predicate, obj in graph:
            union.add((scope(subject), predicate, scope(obj)))
    output = Output()
    write_graph_update(union, output, destination, False, create_only=create_only)
    return output.data


def main():
    # Called only by the HTTP process with its already validated graph target.
    # Paths, filenames and external RDF sources are not accepted by this worker.
    try:
        media, destination, *options = sys.argv[1:]
        if options not in ([], ["--create-only"], ["--direct-base"]):
            raise ValueError
        base = _BASE
        if options == ["--direct-base"]:
            if not re.fullmatch(r"<http://127\.0\.0\.1:[0-9]{1,5}/v1/data/named/[A-Za-z0-9][A-Za-z0-9._~-]{0,127}>", destination):
                raise ValueError
            base = destination[1:-1]
        result = normalize(media, sys.stdin.buffer.read(MAX_BODY + 1), destination or None,
                           create_only=options == ["--create-only"], base=base)
    except ImportError:
        return RDF_EXTRA_REQUIRED
    except Unsupported:
        return UNSUPPORTED
    except TooLarge:
        return TOO_LARGE
    except Exception:
        # Parser diagnostics can contain submitted RDF and must stay internal.
        return BAD_DOCUMENT
    sys.stdout.buffer.write(result)
    return 0
