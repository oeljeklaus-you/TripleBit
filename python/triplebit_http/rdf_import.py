"""Import a Turtle, N-Quads or TriG document into an existing managed TripleBit dataset."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def parse_document(source, syntax, base):
    import rdflib
    from rdflib.plugins.parsers.notation3 import RDFSink
    from rdflib.plugins.parsers.trig import TrigSinkParser

    # Use a fresh default graph identifier so a legal named IRI can never
    # collide with RDFLib's conventional default graph URI.
    default = rdflib.Graph(identifier=rdflib.BNode())
    if syntax == "trig":
        class GraphSink(RDFSink):
            def newGraph(self, identifier):
                graph = super().newGraph(identifier)
                graph.store.add_graph(graph)  # Empty TriG blocks have no triples to register them.
                return graph

        union = rdflib.ConjunctiveGraph(store=default.store, identifier=default.identifier)
        union.default_context = default
        TrigSinkParser(GraphSink(union), baseURI=base, turtle=True).loadStream(source)
    else:
        default.parse(source=source, format=syntax, publicID=base)
    return default


def _term_writer():
    from rdflib import BNode, Literal, URIRef

    blanks = {}
    def term(value):
        if isinstance(value, BNode):
            return blanks.setdefault(value, f"_:b{len(blanks)}")
        if isinstance(value, URIRef):
            return value.n3()
        if isinstance(value, Literal):
            spelling = json.dumps(str(value), ensure_ascii=False)
            if value.language:
                return spelling + "@" + value.language
            if value.datatype:
                return spelling + "^^" + value.datatype.n3()
            return spelling
        raise ValueError("unsupported RDF term")

    return term


def write_update(default, target):
    from rdflib import URIRef

    term = _term_writer()

    names = [graph for graph in default.store.contexts() if graph.identifier != default.identifier]
    for graph in names:
        if not isinstance(graph.identifier, URIRef):
            raise ValueError("managed named graphs require an IRI")
        target.write(f"CREATE SILENT GRAPH {term(graph.identifier)};\n")
    target.write("INSERT DATA {\n")
    for graph in [default, *names]:
        named = graph.identifier != default.identifier
        if named:
            target.write(f"GRAPH {term(graph.identifier)} {{\n")
        for subject, predicate, obj in graph:
            target.write(f"{term(subject)} {term(predicate)} {term(obj)} .\n")
        if named:
            target.write("}\n")
    target.write("}\n")


def write_graph_update(graph, target, graph_name, replace):
    """Write one atomic graph replacement or append as SPARQL Update."""
    term = _term_writer()
    if graph_name is None:
        if replace:
            target.write("CLEAR DEFAULT;\n")
        prefix = suffix = ""
    else:
        target.write(f"CREATE SILENT GRAPH {graph_name};\n")
        if replace:
            target.write(f"CLEAR GRAPH {graph_name};\n")
        prefix, suffix = f"GRAPH {graph_name} {{\n", "}\n"
    target.write("INSERT DATA {\n" + prefix)
    for subject, predicate, obj in graph:
        target.write(f"{term(subject)} {term(predicate)} {term(obj)} .\n")
    target.write(suffix + "}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("format", choices=("trig", "nquads", "turtle"))
    parser.add_argument("document", help="a local file, or - for standard input")
    parser.add_argument("--base", help="base IRI for relative references")
    parser.add_argument("--binary", default=shutil.which("triplebit") or "triplebit")
    args = parser.parse_args()
    try:
        import rdflib
    except ImportError:
        parser.exit(2, "install triplebit-http[rdf] to use RDF import\n")
    # Preserve lexical spellings of typed literals in this standalone process.
    rdflib.NORMALIZE_LITERALS = False
    base = args.base or (Path.cwd() / "stdin" if args.document == "-" else Path(args.document)).resolve().as_uri()
    try:
        if args.document == "-":
            graph = parse_document(sys.stdin.buffer, args.format, base)
        else:
            with open(args.document, "rb") as source:
                graph = parse_document(source, args.format, base)
        with tempfile.TemporaryFile("w+", encoding="utf-8") as request:
            write_update(graph, request)
            request.seek(0)
            subprocess.run([args.binary, "dataset-update", args.dataset, "-"], stdin=request, check=True)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"RDF import failed: {error}\n")


if __name__ == "__main__":
    main()
