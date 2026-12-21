"""Round-trip RDF documents through the importer and native dataset exporter."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def exercise(binary, directory):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "python"), os.environ.get("PYTHONPATH", "")]))
    def cli(*args, data=None):
        return subprocess.run([binary, *args], input=data, text=True, check=True, capture_output=True).stdout

    def load(db, fmt, text, *flags, check=True):
        return subprocess.run([sys.executable, "-m", "triplebit_http.rdf_import", db, fmt, "-", "--binary", binary,
                               "--base", "https://example.org/base/", *flags], env=env, input=text, text=True,
                              capture_output=True, check=check, timeout=20)

    def export_graph(db, fmt, *args):
        return subprocess.run([sys.executable, "-m", "triplebit_http.rdf_export", db, fmt,
                               "--binary", binary, *args], env=env, text=True, capture_output=True, timeout=20)

    def dump(db):
        query = "SELECT ?g ?s ?p ?o { { ?s ?p ?o } UNION { GRAPH ?g { ?s ?p ?o } } }"
        rows = [line.split("\t") for line in cli("dataset-query", db, "-", data=query).splitlines()]
        labels = {value for row in rows for value in row if value.startswith("_:")}
        assert len(labels) == 1
        return Counter(tuple("_:blank" if value in labels else value for value in row) for row in rows)

    original = directory / "original"
    cli("dataset-create", original)
    trig = r"""
        @prefix ex: <urn:test:> .
        @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
        _:shared ex:label "北京\n地铁"@zh .
        <relative> ex:also _:shared .
        GRAPH ex:named { _:shared ex:number "001"^^xsd:integer ; ex:label "alpha" . }
        ex:empty {}
        <urn:x-rdflib:default> { ex:q ex:r ex:s . }
    """
    load(original, "trig", trig)
    expected = dump(original)
    assert sum(expected.values()) == 5
    assert ("", "<https://example.org/base/relative>", "<urn:test:also>", "_:blank") in expected
    assert any(row[-1] == '"001"^^<http://www.w3.org/2001/XMLSchema#integer>' for row in expected)
    names = "SELECT ?g { GRAPH ?g {} } ORDER BY ?g"
    assert "<urn:test:empty>" in cli("dataset-query", original, "-", data=names)
    version = json.loads(cli("dataset-list", original, "--json"))["version"]
    staged_file = directory / "staged.trig"
    cli("dataset-export", original, "trig", "--expect-version", version, "--graph-memory-mib", "1",
        "--sequential-graphs", "--output", staged_file)
    guarded = directory / "guarded-restore"
    cli("dataset-create", guarded)
    target_pin = json.loads(cli("dataset-list", guarded, "--json"))["version"]
    baseline = (guarded / "HEAD").read_bytes()
    data = staged_file.read_text(encoding="utf-8")
    missing = load(guarded, "trig", data, "--dry-run", check=False)
    assert missing.returncode == 2 and not missing.stdout and "requires --expect-version" in missing.stderr
    args = ("--expect-version", target_pin)
    preview = json.loads(load(guarded, "trig", data, *args, "--dry-run").stdout)
    assert preview["status"] == "preview" and preview["version"] == target_pin
    assert preview["staged_inserted"] == 5 and preview["staged_deleted"] == 0
    token = preview["input_id"]
    assert len(token) == 64 and set(token) <= set("0123456789abcdef")
    assert json.loads(load(guarded, "trig", data, *args, "--dry-run").stdout)["input_id"] == token
    confirm = (*args, "--expect-input-id", token)
    for payload, fmt, extra in ((data + "# changed bytes", "trig", ()),
                                (data, "nquads", ()),
                                (data, "trig", ("--base", "https://example.org/another/"))):
        changed = load(guarded, fmt, payload, *confirm, *extra, check=False)
        assert changed.returncode == 5 and not changed.stdout and "preview the document again" in changed.stderr
    assert (guarded / "HEAD").read_bytes() == baseline and cli("dataset-list", guarded) == "DEFAULT\n"
    load(guarded, "trig", data, *confirm)
    print("RDF import confirmation refuses changed bytes, syntax or base while preserving the target")
    assert dump(guarded) == expected and "<urn:test:empty>" in cli("dataset-query", guarded, "-", data=names)
    advanced = (guarded / "HEAD").read_bytes()
    for flags in (args, confirm, (*args, "--dry-run")):
        stale = load(guarded, "trig", data, *flags, check=False)
        assert stale.returncode == 4 and not stale.stdout and stale.stderr, stale
    assert (guarded / "HEAD").read_bytes() == advanced and dump(guarded) == expected
    print("Sequential TriG migration previews without writing, then refuses to replay on a stale target pin")
    for fmt in ("trig", "nquads", "turtle"):
        for reader, flags in (("eager", ()), ("disk", ("--graph-memory-mib", "1"))):
            copy = directory / f"{fmt}-{reader}"
            cli("dataset-create", copy)
            load(copy, fmt, cli("dataset-export", original, fmt, *flags))
            actual = dump(copy)
            want = Counter({row: n for row, n in expected.items() if not row[0]}) if fmt == "turtle" else expected
            assert actual == want, (fmt, reader)
            result = cli("dataset-query", copy, "-", data=names)
            assert ("<urn:test:empty>" in result) == (fmt == "trig"), (fmt, reader)
    streamed = directory / "large-reviewed-input"
    cli("dataset-create", streamed)
    stream_pin = json.loads(cli("dataset-list", streamed, "--json"))["version"]
    stream_args = ("--expect-version", stream_pin)
    # Force the guarded input to roll to disk. A relative subject after
    # the buffer crosses that limit must still resolve against --base,
    # not the temporary file's location.
    prefix = "# " + ("x" * 1024) + "\n"
    tail = '<late> <urn:test:label> "last" .\n'
    large = prefix * 1024 + tail
    stream_preview = json.loads(load(streamed, "turtle", large, *stream_args, "--dry-run").stdout)
    assert stream_preview["staged_inserted"] == 1
    stream_confirm = (*stream_args, "--expect-input-id", stream_preview["input_id"])
    altered = load(streamed, "turtle", large.replace('"last"', '"changed"'), *stream_confirm, check=False)
    assert altered.returncode == 5 and not altered.stdout
    assert not cli("dataset-export", streamed, "turtle")
    load(streamed, "turtle", large, *stream_confirm)
    assert cli("dataset-export", streamed, "turtle") == (
        '<https://example.org/base/late> <urn:test:label> "last" .\n')
    print("Large reviewed input spills its copied bytes and preserves the explicit base IRI")
    import resource
    import signal

    def file_capacity():
        # Limit only this disposable importer, not the host filesystem.
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024, 32 * 1024))

    limited = directory / "limited-reviewed-input"
    scratch = directory / "limited-import-scratch"
    scratch.mkdir()
    cli("dataset-create", limited)
    limit_pin = json.loads(cli("dataset-list", limited, "--json"))["version"]
    original_files = {p.name: p.read_bytes() for p in limited.iterdir() if p.is_file()}
    limit_flags = ("--expect-version", limit_pin)
    reviewed = json.loads(load(limited, "turtle", large, *limit_flags, "--dry-run").stdout)
    args = [sys.executable, "-m", "triplebit_http.rdf_import", limited, "turtle", "-", "--binary", binary,
            "--base", "https://example.org/base/", *limit_flags, "--expect-input-id", reviewed["input_id"]]
    bounded = subprocess.run(args, env={**env, "TMPDIR": str(scratch)}, input=large, text=True,
                             capture_output=True, timeout=20, preexec_fn=file_capacity)
    assert bounded.returncode == 1 and not bounded.stdout and "File too large" in bounded.stderr, bounded
    assert {p.name: p.read_bytes() for p in limited.iterdir() if p.is_file()} == original_files
    assert len(list(scratch.iterdir())) == 0 and not cli("dataset-export", limited, "turtle")
    assert not load(limited, "turtle", large, *limit_flags, "--expect-input-id", reviewed["input_id"]).returncode
    assert cli("dataset-export", limited, "turtle") == (
        '<https://example.org/base/late> <urn:test:label> "last" .\n')
    print("RDF import scratch file exhaustion leaves the destination unchanged and permits re-confirmation")
    assert load(original, "trig", trig + " !", check=False).returncode != 0
    assert dump(original) == expected
    xml = """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
           xmlns:p="urn:test:"><rdf:Description rdf:about="relative">
           <p:label xml:lang="zh">北京</p:label>
           <p:number rdf:datatype="http://www.w3.org/2001/XMLSchema#integer">001</p:number>
           </rdf:Description></rdf:RDF>"""
    jsonld = """{"@context":{"p":"urn:test:", "xsd":"http://www.w3.org/2001/XMLSchema#"},
        "@id":"relative", "p:label":{"@language":"zh","@value":"北京"},
        "p:number":{"@type":"xsd:integer","@value":"001"}}"""
    nt = ('<https://example.org/base/relative> <urn:test:label> "北京"@zh .\n'
          '<https://example.org/base/relative> <urn:test:number> "001"^^<http://www.w3.org/2001/XMLSchema#integer> .\n')
    for fmt, graph in (("rdfxml", xml), ("jsonld", jsonld), ("ntriples", nt), ("turtle", nt)):
        db = directory / fmt
        cli("dataset-create", db)
        pin = json.loads(cli("dataset-list", db, "--json"))["version"]
        guarded_path = ("--expect-version", pin)
        staged = json.loads(load(db, fmt, graph, *guarded_path, "--dry-run").stdout)
        assert staged["staged_inserted"] == 2 and len(staged["input_id"]) == 64
        load(db, fmt, graph, *guarded_path, "--expect-input-id", staged["input_id"])
        assert set(cli("dataset-export", db, "turtle").splitlines()) == set(nt.splitlines()), fmt
        assert cli("dataset-list", db) == "DEFAULT\n"
    export_db = directory / "export-roundtrip"
    cli("dataset-create", export_db)
    source = nt + '<urn:line> <urn:test:label> "a\\rb" .\n'
    load(export_db, "ntriples", source)
    cli("dataset-update", export_db, "-", data="INSERT DATA { GRAPH <urn:private> { <urn:s> <urn:p> <urn:o> } }")
    load(export_db, "ntriples", """
        <urn:first> <urn:test:list> _:head .
        <urn:second> <urn:test:list> _:head .
        _:head <http://www.w3.org/1999/02/22-rdf-syntax-ns#first> "item" .
        _:head <http://www.w3.org/1999/02/22-rdf-syntax-ns#rest> <http://www.w3.org/1999/02/22-rdf-syntax-ns#nil> .
    """)
    for fmt in ("rdfxml", "jsonld"):
        response = export_graph(export_db, fmt)
        assert response.returncode == 0, response.stderr
        roundtrip = directory / ("roundtrip-" + fmt)
        cli("dataset-create", roundtrip)
        load(roundtrip, fmt, response.stdout)
        from rdflib import Graph
        from rdflib.compare import isomorphic
        out = cli("dataset-export", roundtrip, "turtle")
        original_out = cli("dataset-export", export_db, "turtle")
        assert set(source.splitlines()).issubset(out.splitlines()), fmt
        assert isomorphic(Graph().parse(data=original_out, format="nt"), Graph().parse(data=out, format="nt")), fmt
        assert cli("dataset-list", roundtrip) == "DEFAULT\n"
    # Compare against an independent single-graph fixture, not just the native
    # export output. One graph has checkpointed triples plus a committed WAL.
    scoped = directory / "scoped"
    cli("dataset-create", scoped)
    iri = "https://example.test/报价?v=2&unit=usd#revision"
    base = ('<urn:first> <urn:test:next> _:label .\n'
            '<urn:second> <urn:test:next> _:label .\n'
            '_:label <urn:test:amount> "001"^^<http://www.w3.org/2001/XMLSchema#integer> .\n')
    tail = '<urn:later> <urn:test:label> "北京"@zh .\n'
    load(scoped, "trig", f"<{iri}> {{ {base} }} <urn:empty> {{}} "
         '<urn:default-only> <urn:test:label> "default" . '
         '<urn:other> { <urn:other-only> <urn:test:label> "other" . }')
    cli("dataset-checkpoint", scoped)
    cli("dataset-update", scoped, "-", data=f"INSERT DATA {{ GRAPH <{iri}> {{ {tail} }} }}")
    scoped_head = (scoped / "HEAD").read_bytes()

    import rdflib
    from rdflib.compare import isomorphic
    rdflib.NORMALIZE_LITERALS = False
    wanted = rdflib.Graph().parse(data=base + tail, format="nt")
    for flags in (("--graph", iri), ("--graph-memory-mib", "1", "--graph", iri)):
        actual = cli("dataset-export", scoped, "turtle", *flags)
        assert isomorphic(rdflib.Graph().parse(data=actual, format="nt"), wanted)
    for fmt, syntax in (("rdfxml", "xml"), ("jsonld", "json-ld")):
        named = export_graph(scoped, fmt, "--graph", iri)
        assert named.returncode == 0, named.stderr
        assert isomorphic(rdflib.Graph().parse(data=named.stdout, format=syntax), wanted), fmt
        restored = directory / f"named-restore-{fmt}"
        cli("dataset-create", restored)
        load(restored, fmt, named.stdout)
        restored_graph = cli("dataset-export", restored, "turtle")
        assert isomorphic(rdflib.Graph().parse(data=restored_graph, format="nt"), wanted), fmt
        empty = export_graph(scoped, fmt, "--graph", "urn:empty")
        assert empty.returncode == 0 and len(rdflib.Graph().parse(data=empty.stdout, format=syntax)) == 0
        missing = export_graph(scoped, fmt, "--graph", "https://example.invalid/missing")
        assert missing.returncode == 1 and not missing.stdout and "unknown dataset graph" in missing.stderr
        bad = export_graph(scoped, fmt, "--graph", "relative/path")
        assert bad.returncode == 1 and not bad.stdout and "absolute-IRI" in bad.stderr
    for args in (("nquads", "--graph", iri), ("turtle", "--graph"),
                 ("turtle", "--graph", iri, "--graph", "urn:other"), ("turtle", "--graph", ""),
                 ("turtle", "--graph", "<urn:empty>")):
        rejected = subprocess.run([binary, "dataset-export", scoped, *args], text=True, capture_output=True)
        assert rejected.returncode != 0 and not rejected.stdout, args
    assert (scoped / "HEAD").read_bytes() == scoped_head

    first = json.loads(cli("dataset-list", scoped, "--json"))["version"]
    cli("dataset-update", scoped, "-", data='INSERT DATA { <urn:updated> <urn:test:label> "latest" }')
    current = json.loads(cli("dataset-list", scoped, "--json"))["version"]
    assert current != first
    committed = (scoped / "HEAD").read_bytes()
    for fmt, syntax in (("rdfxml", "xml"), ("jsonld", "json-ld")):
        for selection in (iri, "DEFAULT", "urn:empty", "urn:missing"):
            stale = export_graph(scoped, fmt, "--expect-version", first, "--graph", selection)
            assert stale.returncode == 4 and not stale.stdout and "choose a current version" in stale.stderr
        current_graph = export_graph(scoped, fmt, "--expect-version", current, "--graph", iri)
        assert current_graph.returncode == 0 and isomorphic(
            rdflib.Graph().parse(data=current_graph.stdout, format=syntax), wanted)
        checked_default = export_graph(scoped, fmt, "--graph", "DEFAULT", "--expect-version", current)
        assert checked_default.returncode == 0
        default_graph = rdflib.Graph().parse(data=checked_default.stdout, format=syntax)
        assert len(default_graph) == 2 and {str(obj) for _, _, obj in default_graph} == {"default", "latest"}
        empty = export_graph(scoped, fmt, "--graph", "urn:empty", "--expect-version", current)
        assert empty.returncode == 0 and not rdflib.Graph().parse(data=empty.stdout, format=syntax)
        missing = export_graph(scoped, fmt, "--graph", "urn:missing", "--expect-version", current)
        assert missing.returncode == 1 and not missing.stdout and "unknown dataset graph" in missing.stderr
        for args in (("--expect-version", current), ("--graph", "DEFAULT", "--expect-version", ""),
                     ("--graph", iri, "--expect-version", first, "--expect-version", current),
                     ("--graph", iri, "--graph", "DEFAULT", "--expect-version", current)):
            bad = export_graph(scoped, fmt, *args)
            assert bad.returncode == 2 and not bad.stdout, (args, bad.returncode, bad.stderr)
    assert (scoped / "HEAD").read_bytes() == committed
    print("RDF/XML and JSON-LD adapt an exact graph version and preserve stale exit status")

    # Moving the unrelated default component of a separate test database
    # proves the scoped read does not open it, rather than filtering its rows.
    isolated = directory / "isolated"
    cli("dataset-create", isolated)
    default, = isolated.glob("graph-*.tb")
    cli("dataset-update", isolated, "-", data=f"INSERT DATA {{ GRAPH <{iri}> {{ {tail} }} }}")
    default.rename(default.with_suffix(".hidden"))
    for flags in ((), ("--graph-memory-mib", "1")):
        assert cli("dataset-export", isolated, "turtle", "--graph", iri, *flags) == tail
    token = json.loads(cli("dataset-list", isolated, "--json"))["version"]
    isolated_graph = rdflib.Graph().parse(data=tail, format="nt")
    for fmt, syntax in (("rdfxml", "xml"), ("jsonld", "json-ld")):
        exported = export_graph(isolated, fmt, "--graph", iri, "--expect-version", token)
        assert exported.returncode == 0 and isomorphic(
            rdflib.Graph().parse(data=exported.stdout, format=syntax), isolated_graph)
    unrelated_control = subprocess.run([binary, "dataset-export", isolated, "trig"], capture_output=True)
    assert unrelated_control.returncode != 0

    before = (original / "HEAD").read_bytes()
    for fmt, malformed, note in (
        ("rdfxml", "<!DOCTYPE rdf:RDF>" + xml, "DTDs are not allowed"),
        ("rdfxml", xml[:90], "RDF import failed"),
        ("jsonld", '{"@context":"file:///missing-context.jsonld"}', "requires inline contexts"),
        ("jsonld", '{"@context":{"@import":"file:///missing-context.jsonld"}}', "imports are not allowed"),
        ("jsonld", '{"@id":"urn:g","@graph":[{"@id":"urn:s","urn:p":"o"}]}', "named graphs are not supported"),
    ):
        result = load(original, fmt, malformed, check=False)
        assert result.returncode == 1 and note in result.stderr, (fmt, result.stderr)
        assert (original / "HEAD").read_bytes() == before
    print("RDF graph and dataset format imports, scoped exports, shared blanks, empty graphs and atomic failure passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(sys.argv[1]).resolve(), Path(temp))
