"""Isolated HTTP graph representation encoder; never opens a dataset."""
import sys

from .rdf_export import GraphOutputTooLarge, encode_graph

MAX_BYTES = 16 * 1024 * 1024
BAD_DOCUMENT, TOO_LARGE, RDF_EXTRA_REQUIRED = 2, 4, 5


def main():
    try:
        syntax, = sys.argv[1:]
        triples = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(triples) > MAX_BYTES:
            raise GraphOutputTooLarge
        result = encode_graph(triples, syntax, max_bytes=MAX_BYTES)
    except ImportError:
        return RDF_EXTRA_REQUIRED
    except GraphOutputTooLarge:
        return TOO_LARGE
    except Exception:
        return BAD_DOCUMENT
    sys.stdout.buffer.write(result)
    return 0
