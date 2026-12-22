"""Import a local RDF graph or dataset document into an existing managed TripleBit dataset."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from xml.parsers import expat
from xml.sax import SAXException


def _check_xml(text):
    # Parse only for XML framing before handing bytes to the RDF/XML parser.
    # Reject DTDs before entity processing (including external resources).
    def reject(*_):
        raise ValueError("RDF/XML DTDs are not allowed")

    checker = expat.ParserCreate()
    checker.StartDoctypeDeclHandler = reject
    try:
        checker.Parse(text, True)
    except expat.ExpatError as error:
        raise ValueError(str(error)) from error


def _check_jsonld(value):
    # The RDF library resolves string-valued contexts and @import URLs.
    # Keep local RDF ingestion local; plain IRI strings outside context
    # values are data, not sources, and still work.
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            for name, child in item.items():
                if name == "@import":
                    raise ValueError("JSON-LD context imports are not allowed")
                if name == "@context":
                    contexts = child if isinstance(child, list) else [child]
                    if any(context is not None and not isinstance(context, dict) for context in contexts):
                        raise ValueError("JSON-LD requires inline contexts")
                pending.append(child)


def parse_document(source, syntax, base, *, store=None):
    import rdflib
    from rdflib.plugins.parsers.notation3 import RDFSink
    from rdflib.plugins.parsers.trig import TrigSinkParser

    # Use a fresh default graph identifier so a legal named IRI can never
    # collide with RDFLib's conventional default graph URI.
    default = rdflib.Graph(store=store if store is not None else "default", identifier=rdflib.BNode())
    if syntax == "trig":
        class GraphSink(RDFSink):
            def newGraph(self, identifier):
                graph = super().newGraph(identifier)
                graph.store.add_graph(graph)  # Empty TriG blocks have no triples to register them.
                return graph

        union = rdflib.ConjunctiveGraph(store=default.store, identifier=default.identifier)
        union.default_context = default
        TrigSinkParser(GraphSink(union), baseURI=base, turtle=True).loadStream(source)
    elif syntax == "xml":
        data = source.read().decode("utf-8-sig")
        _check_xml(data)
        try:
            default.parse(data=data, format=syntax, publicID=base)
        except SAXException as error:
            raise ValueError(str(error)) from error
    elif syntax == "json-ld":
        from rdflib.plugins.parsers.jsonld import to_rdf

        data = json.loads(source.read().decode("utf-8-sig"))
        _check_jsonld(data)
        # Explicitly keep the parser on our memory store with no URL source.
        dataset = rdflib.ConjunctiveGraph(store=default.store, identifier=default.identifier)
        dataset.default_context = default
        to_rdf(data, dataset, base=base, version=1.1)
        if any(graph.identifier != default.identifier for graph in default.store.contexts()):
            raise ValueError("JSON-LD named graphs are not supported by graph import; use TriG or N-Quads")
    else:
        if isinstance(source, tempfile.SpooledTemporaryFile):
            # A rolled temporary file has a descriptor as its name, not
            # a document IRI. Resolve references against the reviewed base.
            from rdflib.parser import InputSource
            local = InputSource(system_id=base)
            local.setByteStream(source)
            source = local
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


def write_graph_update(graph, target, graph_name, replace, *, create_only=False):
    """Write one atomic graph creation, replacement or append as SPARQL Update."""
    if create_only and (graph_name is None or replace):
        raise ValueError("strict creation requires a new named graph")
    term = _term_writer()
    if graph_name is None:
        if replace:
            target.write("CLEAR DEFAULT;\n")
        prefix = suffix = ""
    else:
        create = "CREATE" if create_only else "CREATE SILENT"
        target.write(f"{create} GRAPH {graph_name};\n")
        if replace:
            target.write(f"CLEAR GRAPH {graph_name};\n")
        prefix, suffix = f"GRAPH {graph_name} {{\n", "}\n"
    target.write("INSERT DATA {\n" + prefix)
    for subject, predicate, obj in graph:
        target.write(f"{term(subject)} {term(predicate)} {term(obj)} .\n")
    target.write(suffix + "}\n")


def import_input_digest(syntax, base):
    # Include the parser settings: relative IRIs can resolve to different
    # values even when the document bytes have not changed.
    digest = hashlib.sha256()
    for field in ("triplebit rdf import input v1", syntax, base):
        encoded = field.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    formats = {"trig": "trig", "nquads": "nquads", "turtle": "turtle", "ntriples": "nt",
               "rdfxml": "xml", "jsonld": "json-ld"}
    parser.add_argument("format", choices=formats)
    parser.add_argument("document", help="a local file, or - for standard input")
    parser.add_argument("--base", help="base IRI for relative references")
    parser.add_argument("--expect-version", metavar="TOKEN",
                        help="import only into this committed catalog version")
    parser.add_argument("--expect-input-id", metavar="ID",
                        help="require the document bytes, syntax and base IRI reviewed in preview")
    parser.add_argument("--dry-run", action="store_true",
                        help="return a staged changes report without committing; requires --expect-version")
    parser.add_argument("--binary", default=shutil.which("triplebit") or "triplebit")
    args = parser.parse_args()
    if args.expect_version is not None and (not args.expect_version or args.expect_version.startswith("--")):
        parser.error("--expect-version requires a nonempty version token")
    if args.dry_run and args.expect_version is None:
        parser.error("--dry-run requires --expect-version")
    if args.expect_input_id is not None:
        if args.expect_version is None:
            parser.error("--expect-input-id requires --expect-version")
        if not re.fullmatch(r"[0-9a-f]{64}", args.expect_input_id):
            parser.error("--expect-input-id requires the 64-character lowercase ID from preview")
    try:
        import rdflib
    except ImportError:
        parser.exit(2, "install triplebit-http[rdf] to use RDF import\n")
    # Preserve lexical spellings of typed literals in this standalone process.
    rdflib.NORMALIZE_LITERALS = False
    base = args.base or (Path.cwd() / "stdin" if args.document == "-" else Path(args.document)).resolve().as_uri()
    try:
        syntax = formats[args.format]
        input_id = None

        def parse_input(source):
            nonlocal input_id
            if not args.dry_run and args.expect_input_id is None:
                return parse_document(source, syntax, base)
            # Copy once to a private stream: keep input bytes bounded in
            # RAM while hashing, never reopen the user's mutable path.
            digest = import_input_digest(syntax, base)
            with tempfile.SpooledTemporaryFile(max_size=256 * 1024, mode="w+b") as captured:
                for block in iter(lambda: source.read(64 * 1024), b""):
                    digest.update(block)
                    captured.write(block)
                input_id = digest.hexdigest()
                if args.expect_input_id is not None and args.expect_input_id != input_id:
                    parser.exit(5, "RDF import input changed; preview the document again\n")
                captured.seek(0)
                return parse_document(captured, syntax, base)

        if args.document == "-":
            graph = parse_input(sys.stdin.buffer)
        else:
            with open(args.document, "rb") as source:
                graph = parse_input(source)
        with tempfile.TemporaryFile("w+", encoding="utf-8") as request:
            write_update(graph, request)
            request.seek(0)
            command = [args.binary, "dataset-update", args.dataset, "-"]
            if args.expect_version is not None:
                command.extend(("--expect-version", args.expect_version))
            if args.dry_run:
                command.append("--dry-run")
            result = subprocess.run(command, stdin=request, stdout=subprocess.PIPE if args.dry_run else None)
            if args.expect_version is not None and result.returncode == 4:
                parser.exit(4)
            result.check_returncode()
            if args.dry_run:
                report = json.loads(result.stdout)
                if not isinstance(report, dict) or report.get("status") != "preview" or not input_id:
                    raise ValueError("invalid native import preview")
                report["input_id"] = input_id
                print(json.dumps(report))
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"RDF import failed: {error}\n")


if __name__ == "__main__":
    main()
