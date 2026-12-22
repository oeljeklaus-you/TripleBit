"""Export one graph of a local managed dataset as RDF/XML or JSON-LD."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys

from .rdf_import import _check_xml, parse_document

GRAPH_SYNTAX = {"application/rdf+xml": "xml", "application/ld+json": "json-ld"}


class GraphOutputTooLarge(ValueError):
    pass


class _BoundedOutput(BytesIO):
    def __init__(self, maximum, *, xml=False):
        super().__init__()
        self.maximum = maximum
        self.xml = xml

    def write(self, value):
        if self.xml:
            value = value.replace(b"\r", b"&#13;")
        if len(value) > self.maximum - self.tell():
            raise GraphOutputTooLarge
        return super().write(value)


def encode_graph(triples, syntax, *, max_bytes=None):
    import rdflib

    # The adapter does not normalize lexical forms of typed literals.
    rdflib.NORMALIZE_LITERALS = False
    graph = parse_document(BytesIO(triples), "nt", None)
    if syntax == "json-ld":
        # Emit expanded JSON-LD. Do not convert lexical values to JSON
        # numbers or compact RDF lists: two resources may share a list node.
        def identifier(term):
            return term.n3() if isinstance(term, rdflib.BNode) else str(term)

        nodes = {}
        for subject, predicate, obj in graph:
            name = identifier(subject)
            values = nodes.setdefault(name, {"@id": name}).setdefault(str(predicate), [])
            if isinstance(obj, rdflib.Literal):
                value = {"@value": str(obj)}
                if obj.language:
                    value["@language"] = obj.language
                elif obj.datatype:
                    value["@type"] = str(obj.datatype)
                values.append(value)
            else:
                values.append({"@id": identifier(obj)})
        if max_bytes is None:
            return json.dumps(list(nodes.values()), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        output = _BoundedOutput(max_bytes)
        encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"))
        for chunk in encoder.iterencode(list(nodes.values())):
            output.write(chunk.encode("utf-8"))
        return output.getvalue()
    if syntax == "xml":
        # XML normalizes literal carriage returns unless escaped. The
        # serializer only uses LF for markup line endings.
        if max_bytes is None:
            document = graph.serialize(format=syntax, encoding="utf-8").replace(b"\r", b"&#13;")
        else:
            output = _BoundedOutput(max_bytes, xml=True)
            graph.serialize(destination=output, format=syntax, encoding="utf-8")
            document = output.getvalue()
        _check_xml(document.decode("utf-8"))
        return document
    raise ValueError("unsupported graph output syntax")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("format", choices=("rdfxml", "jsonld"))
    parser.add_argument("--graph", metavar="DEFAULT|ABSOLUTE-IRI", action="append",
                        help="open only the default graph or the specified named graph")
    parser.add_argument("--expect-version", metavar="TOKEN", action="append",
                        help="require a catalog version from dataset-list --json; needs --graph")
    parser.add_argument("--binary", default=shutil.which("triplebit") or "triplebit")
    args = parser.parse_args()
    if args.graph is not None and len(args.graph) != 1:
        parser.error("--graph may be specified only once")
    if args.expect_version is not None and (len(args.expect_version) != 1 or not args.expect_version[0]):
        parser.error("--expect-version requires one nonempty catalog version")
    if args.expect_version is not None and args.graph is None:
        parser.error("--expect-version requires an explicit --graph")
    try:
        import rdflib  # Required only for the optional graph adapter.
    except ImportError:
        parser.exit(2, "install triplebit-http[rdf] to use RDF export\n")
    try:
        # Native Turtle export emits an N-Triples-compatible subset from
        # one committed graph. Pass the selector as data, not SPARQL.
        command = [args.binary, "dataset-export", args.dataset, "turtle"]
        if args.graph is not None:
            command.extend(("--graph", args.graph[0]))
        if args.expect_version is not None:
            # The native read holds one catalog pin across the check and graph
            # acquisition. A separate Python preflight could race with a writer.
            command.extend(("--expect-version", args.expect_version[0]))
        triples = subprocess.check_output(command)
        document = encode_graph(triples, "xml" if args.format == "rdfxml" else "json-ld")
        sys.stdout.buffer.write(document)
    except subprocess.CalledProcessError as error:
        if args.expect_version is not None and error.returncode == 4:
            # The native diagnostic is already on stderr; do not encode partial
            # input or retry without the version the caller asked for.
            parser.exit(4)
        parser.exit(1, f"RDF export failed: {error}\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"RDF export failed: {error}\n")


if __name__ == "__main__":
    main()
