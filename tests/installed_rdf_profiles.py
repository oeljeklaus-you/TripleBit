"""Probe the installed service outside the source tree, with and without its RDF extra."""
import argparse
from contextlib import contextmanager
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


NTRIPLES = "application/n-triples"
XML = "application/rdf+xml"
JSON_LD = "application/ld+json"
DOCS = (
    ("urn:example:xml", XML, "xml", b'''<?xml version="1.0"?>
    <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:e="urn:test:">
      <rdf:Description rdf:about="urn:test:a"><e:label xml:lang="fr">bonjour</e:label>
        <e:next rdf:nodeID="shared"/></rdf:Description>
      <rdf:Description rdf:nodeID="shared">
        <e:amount rdf:datatype="http://www.w3.org/2001/XMLSchema#integer">42</e:amount>
      </rdf:Description>
    </rdf:RDF>'''),
    ("urn:example:json", JSON_LD, "json-ld", b'''{
      "@context":{"n":"urn:test:", "next":{"@id":"urn:test:next","@type":"@id"}},
      "@id":"urn:test:j","n:label":{"@value":"hola","@language":"es"},
      "next":{"@id":"_:join","n:amount":{"@value":"42","@type":"http://www.w3.org/2001/XMLSchema#integer"}}
    }'''),
)


def cli(binary, *args):
    return subprocess.run([binary, *args], capture_output=True, check=True, timeout=30).stdout


@contextmanager
def serve(binary, db, *, writes):
    from triplebit_http.server import Endpoint

    with Endpoint(binary, db, dataset=True, updates=writes, memory_mib=1) as endpoint:
        thread = Thread(target=endpoint.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield f"http://127.0.0.1:{endpoint.server_port}"
        finally:
            endpoint.shutdown()
            thread.join()


def graph_call(root, graph, *, method="GET", media=NTRIPLES, data=None):
    key = "Accept" if method == "GET" else "Content-Type"
    url = root + "/v1/data?" + urlencode({"graph": graph})
    try:
        response = urlopen(Request(url, data=data, method=method, headers={key: media}), timeout=8)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers.get_content_type(), response.read()


def bare_profile(binary, db, old_python):
    triple = b'<urn:test:a> <urn:test:label> "bonjour"@fr .\n'
    graph = "urn:example:bare"
    with serve(binary, db, writes=True) as root:
        assert graph_call(root, graph, method="PUT", data=triple)[0] == 201
        assert graph_call(root, graph) == (200, NTRIPLES, triple)
        before = (db / "HEAD").read_bytes()
        for _, media, _, document in DOCS:
            for method, status, code, body in (("PUT", 415, "rdf_dependency", document),
                                               ("GET", 406, "not_acceptable", None)):
                actual, mtype, details = graph_call(root, graph, media=media, method=method, data=body)
                assert (actual, mtype, json.loads(details)["code"]) == (status, "application/json", code)
        assert (db / "HEAD").read_bytes() == before
        if old_python is not None:
            script = """
from pathlib import Path
import sys
from triplebit_http import Client, __file__
assert Path(__file__).is_relative_to(sys.prefix)
table = Client(sys.argv[1]).query('SELECT ?s { GRAPH <urn:example:bare> { ?s <urn:test:label> "bonjour"@fr } }')
assert table.columns == ("s",) and table.rows == (("<urn:test:a>",),), table
print("Separately installed v0.1.0 SDK queries the candidate service")
"""
            subprocess.run([old_python, "-I", "-c", script, root], check=True, cwd=db.parent, timeout=20)
    with serve(binary, db, writes=False) as root:
        assert graph_call(root, graph) == (200, NTRIPLES, triple)
    assert cli(binary, "dataset-list", db) == b"DEFAULT\n<urn:example:bare>\n"


def extras_profile(binary, db):
    from rdflib import Graph
    from rdflib.compare import isomorphic

    with serve(binary, db, writes=True) as root:
        for graph, media, _, document in DOCS:
            actual, _, reason = graph_call(root, graph, method="PUT", media=media, data=document)
            assert actual == 201, (graph, media, actual, reason)
    cli(binary, "dataset-checkpoint", db)
    assert b"verified" in cli(binary, "dataset-verify", db)
    assert cli(binary, "dataset-list", db) == b"DEFAULT\n<urn:example:json>\n<urn:example:xml>\n"
    # The installed entry point must pair with the shipped native CLI and
    # must work without starting the service or importing the source checkout.
    tool = Path(sys.executable).with_name("triplebit-rdf-export")
    token = json.loads(cli(binary, "dataset-list", db, "--json"))["version"]
    for graph, _, syntax, document in DOCS:
        fmt = "rdfxml" if syntax == "xml" else "jsonld"
        result = cli(tool, db, fmt, "--binary", binary, "--graph", graph, "--expect-version", token)
        assert isomorphic(Graph().parse(data=result, format=syntax), Graph().parse(data=document, format=syntax))
        stale = subprocess.run([tool, db, fmt, "--binary", binary, "--graph", graph,
                                "--expect-version", "old-token"], capture_output=True, timeout=30)
        assert stale.returncode == 4 and not stale.stdout and b"choose a current version" in stale.stderr
    print("Installed RDF serializers export a pinned version and reject stale catalogs")
    with serve(binary, db, writes=False) as root:
        for graph, _, syntax, document in DOCS:
            expected = Graph().parse(data=document, format=syntax)
            assert len(expected) == 3
            for media, wire_format in ((NTRIPLES, "nt"), (XML, "xml"), (JSON_LD, "json-ld")):
                actual, mtype, result = graph_call(root, graph, media=media)
                assert (actual, mtype) == (200, media), (graph, actual, mtype, result)
                assert isomorphic(Graph().parse(data=result, format=wire_format), expected), (graph, media, result)


def installed_migration_profile(binary, root, *, extras):
    # Run packaged launchers from a directory that contains no source modules.
    source, target, document = (root / name for name in ("source", "target", "transfer.trig"))
    cli(binary, "dataset-create", source)
    cli(binary, "dataset-create", target)
    update = root / "seed.ru"
    update.write_text('CREATE GRAPH <urn:migration:empty>; INSERT DATA { '
                      '<urn:s> <urn:p> "default" . GRAPH <urn:migration:named> { <urn:s> <urn:p> "named" } }')
    cli(binary, "dataset-update", source, update)
    source_version = json.loads(cli(binary, "dataset-list", source, "--json"))["version"]
    cli(binary, "dataset-export", source, "trig", "--expect-version", source_version,
        "--graph-memory-mib", "1", "--sequential-graphs", "--output", document)
    target_version = json.loads(cli(binary, "dataset-list", target, "--json"))["version"]
    launcher = Path(sys.executable).with_name("triplebit-rdf-import")
    command = [launcher, target, "trig", document, "--binary", binary, "--expect-version", target_version]
    pristine = (target / "HEAD").read_bytes()
    preview = subprocess.run([*command, "--dry-run"], cwd=root, capture_output=True, timeout=30)
    assert (target / "HEAD").read_bytes() == pristine
    if not extras:
        assert preview.returncode == 2 and not preview.stdout and b"install triplebit-http[rdf]" in preview.stderr
        print("Installed bare profile refuses RDF import without touching the target")
        return
    assert preview.returncode == 0, preview.stderr
    receipt = json.loads(preview.stdout)
    assert (receipt["status"], receipt["version"], receipt["staged_inserted"]) == ("preview", target_version, 2)
    command.extend(("--expect-input-id", receipt["input_id"]))
    reviewed = document.read_bytes()
    document.write_bytes(reviewed + b"# a later edit\n")
    different = subprocess.run(command, cwd=root, capture_output=True, timeout=30)
    assert different.returncode == 5 and not different.stdout
    assert (target / "HEAD").read_bytes() == pristine
    document.write_bytes(reviewed)
    subprocess.run(command, cwd=root, check=True, capture_output=True, timeout=30)
    assert cli(binary, "dataset-export", target, "trig") == document.read_bytes()
    assert b"<urn:migration:empty>" in cli(binary, "dataset-list", target)
    committed = (target / "HEAD").read_bytes()
    assert committed != pristine
    stale = subprocess.run(command, cwd=root, capture_output=True, timeout=30)
    assert stale.returncode == 4 and not stale.stdout and (target / "HEAD").read_bytes() == committed
    print("Installed RDF import verifies the reviewed input and refuses stale destination replay")


def multipart_profile(binary, db, *, extras):
    """Exercise the shipped parser as a separate process from the installed service."""
    graph = "urn:installed:multipart"
    purpose = "multipart/form-data; boundary=installed-multipart"
    document = (b'--installed-multipart\r\n'
                b'Content-Disposition: form-data; name="first"\r\n'
                b'Content-Type: text/turtle; charset=utf-8\r\n\r\n'
                b'<urn:one> <urn:p> "first" .\r\n'
                b'--installed-multipart\r\n'
                b'Content-Disposition: form-data; name="second"\r\n'
                b'Content-Type: application/n-triples\r\n\r\n'
                b'<urn:two> <urn:p> "second" .\r\n'
                b'--installed-multipart--\r\n')
    head = db / "HEAD"
    before = head.read_bytes()
    with serve(binary, db, writes=True) as root:
        status, _, body = graph_call(root, graph, method="POST", media=purpose, data=document)
        if not extras:
            assert status == 415 and json.loads(body)["code"] == "rdf_dependency"
            assert head.read_bytes() == before
            return
        assert status == 201 and head.read_bytes() != before
        from rdflib import Graph
        from rdflib.compare import isomorphic
        status, media, body = graph_call(root, graph)
        expected = Graph().parse(data='<urn:one> <urn:p> "first" .\n<urn:two> <urn:p> "second" .', format="nt")
        assert status == 200 and media == NTRIPLES
        assert isomorphic(Graph().parse(data=body, format="nt"), expected)
    assert b"verified" in cli(binary, "dataset-verify", db)
    print("Installed Graph Store merges multipart RDF into one graph")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--profile", choices=("bare", "rdf"), required=True)
    parser.add_argument("--old-python", type=Path)
    args = parser.parse_args()
    from triplebit_http import server

    assert Path(server.__file__).is_relative_to(sys.prefix), ("not an isolated wheel install", server.__file__)
    extras = args.profile == "rdf"
    assert bool(find_spec("rdflib")) == extras
    revision = hashlib.sha256(args.wheel.read_bytes()).hexdigest()
    binary = args.binary.resolve()
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "data"
        cli(binary, "dataset-create", db)
        if extras:
            extras_profile(binary, db)
        else:
            bare_profile(binary, db, args.old_python.absolute() if args.old_python else None)
        multipart_profile(binary, db, extras=extras)
        installed_migration_profile(binary, Path(tmp), extras=extras)
    print(f"Installed wheel {args.profile} profile verified against {binary.name}; wheel SHA256={revision}")
