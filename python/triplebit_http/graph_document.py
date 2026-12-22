"""Bounded normalization of a single optional RDF Graph Store document.

The HTTP parent owns the deadline and the catalog. This worker never opens
a database, and emits at most one normalized SPARQL update.
"""
from io import BytesIO
import sys

from .direct_graph import direct_graph_base
from .multipart_graph import BAD_DOCUMENT, RDF_EXTRA_REQUIRED, TOO_LARGE, TooLarge

MAX_BODY = MAX_UPDATE = 1024 * 1024
MAX_TRIPLES = 131072
MAX_TERM_BYTES = 8 * MAX_UPDATE
_BASE = "http://localhost/v1/data"


def normalize(syntax, body, graph, mode, *, direct=False):
    import rdflib
    from rdflib.plugins.stores.memory import Memory
    from .rdf_import import parse_document, write_graph_update

    if syntax not in ("turtle", "xml", "json-ld") or mode not in ("P", "A", "C"):
        raise ValueError("unsupported graph normalization mode")
    if len(body) > MAX_BODY:
        raise TooLarge
    base = direct_graph_base(graph) if direct else _BASE
    triples = term_bytes = 0

    class BoundedMemory(Memory):
        def add(self, triple, context, quoted=False):
            nonlocal triples, term_bytes
            triples += 1
            for term in triple:
                term_bytes += len(str(term).encode("utf-8")) + 8
                if isinstance(term, rdflib.Literal):
                    term_bytes += len(str(term.language or term.datatype or "").encode("utf-8"))
            if triples > MAX_TRIPLES or term_bytes > MAX_TERM_BYTES:
                raise TooLarge
            return super().add(triple, context, quoted)

    class Output:
        def __init__(self):
            self.data = bytearray()

        def write(self, line):
            raw = line.encode("utf-8")
            if len(self.data) + len(raw) > MAX_UPDATE:
                raise TooLarge
            self.data.extend(raw)

    rdflib.NORMALIZE_LITERALS = False
    parsed = parse_document(BytesIO(body), syntax, base, store=BoundedMemory())
    output = Output()
    write_graph_update(parsed, output, graph, mode == "P", create_only=mode == "C")
    return output.data


def main():
    try:
        syntax, graph, mode, *options = sys.argv[1:]
        if options not in ([], ["--direct-base"]):
            raise ValueError
        result = normalize(syntax, sys.stdin.buffer.read(MAX_BODY + 1),
                           graph or None, mode, direct=bool(options))
    except ImportError:
        return RDF_EXTRA_REQUIRED
    except TooLarge:
        return TOO_LARGE
    except Exception:
        # Do not expose parser or local resource diagnostics over HTTP.
        return BAD_DOCUMENT
    sys.stdout.buffer.write(result)
    return 0
