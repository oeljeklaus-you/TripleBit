"""Check the public CLI against a catalog containing default, named and empty graphs."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from shacl_calendar_reference import shacl_calendar
from shacl_floating_reference import shacl_floating
from shacl_timestamp_reference import shacl_timestamp
from shacl_or_reference import shacl_or
from shacl_and_xone_reference import shacl_and_xone
from shacl_not_reference import shacl_not
from shacl_qualified_reference import shacl_qualified
from shacl_qualified_disjoint_reference import shacl_qualified_disjoint
from shacl_node_reference import shacl_node


def exercise(binary, root):
    def call(command, sparql=None, *options, check=True):
        args = [binary, command, root]
        if sparql is not None:
            args.append("-")
        return subprocess.run(args + list(options), input=sparql, capture_output=True, text=True, check=check)

    call("dataset-create")
    call("dataset-update", """
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
          <urn:root> <urn:left> <urn:a> .
          GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> }
          GRAPH <urn:two> { <urn:b> <urn:q> <urn:c> }
        }""")
    query = """SELECT ?end WHERE {
        <urn:root> <urn:left> ?a .
        GRAPH <urn:one> { ?a <urn:p> ?b }
        GRAPH <urn:two> { ?b <urn:q> ?end }
    }"""
    assert call("dataset-query", query, "--threads", "2").stdout == "<urn:c>\n"
    assert call("dataset-create", check=False).returncode != 0
    assert call("dataset-query", "SELECT ?g { GRAPH ?g {} } ORDER BY ?g").stdout.splitlines() == [
        "<urn:empty>", "<urn:one>", "<urn:two>"]
    call("dataset-update", "CLEAR GRAPH <urn:two>; INSERT DATA { GRAPH <urn:two> { <urn:b> <urn:q> <urn:d> } }")
    assert call("dataset-query", query).stdout == "<urn:d>\n"
    assert call("dataset-query", "ASK { GRAPH <urn:one> { <urn:a> <urn:p> <urn:b> } }").stdout == "true\n"
    default = "<urn:root> <urn:left> <urn:a> ."
    assert call("dataset-export", None, "turtle").stdout.splitlines() == [default]
    quads = call("dataset-export", None, "nquads").stdout.splitlines()
    assert set(quads) == {default, "<urn:a> <urn:p> <urn:b> <urn:one> .", "<urn:b> <urn:q> <urn:d> <urn:two> ."}
    trig = call("dataset-export", None, "trig").stdout
    assert "<urn:empty> {\n}\n" in trig and "<urn:one> {\n<urn:a> <urn:p> <urn:b> .\n}\n" in trig
    call("dataset-update", 'INSERT DATA { _:shared <urn:title> "北京"@zh . GRAPH <urn:one> { _:shared <urn:age> 1 } }')
    quads = call("dataset-export", None, "nquads").stdout.splitlines()
    shared = [line.split(" ", 1)[0] for line in quads if line.startswith("_:")]
    assert len(shared) == 2 and len(set(shared)) == 1
    assert any('"北京"@zh' in line for line in quads)
    assert call("dataset-export", None, "unsupported", check=False).returncode != 0
    print("Managed CLI default/named join, empty graph and graph replacement passed")


def versioned_sparql_update(binary, root):
    def call(command, *options, input_=None, rc=0):
        result = subprocess.run([binary, command, root, *options], input=input_,
                                capture_output=True, text=True, timeout=15)
        assert result.returncode == rc, (options, result.returncode, result.stderr)
        return result.stdout

    def version():
        return json.loads(call("dataset-list", "--json"))["version"]

    call("dataset-create")
    reviewed = version()
    body = "INSERT DATA { GRAPH <urn:target> { <urn:s> <urn:p> <urn:o> } }"
    call("dataset-update", "-", "--expect-version", reviewed, input_=body)
    current = version()
    assert current != reviewed
    assert '<urn:s> <urn:p> <urn:o> <urn:target> .' in call("dataset-export", "nquads")
    head = (root / "HEAD").read_bytes()
    call("dataset-update", "-", "--expect-version", reviewed, input_=body, rc=4)
    call("dataset-update", "-", "--expect-version", reviewed, input_="not SPARQL", rc=4)
    call("dataset-update", "-", "--expect-version", current, input_=body)
    call("dataset-update", "-", "--expect-version", current, "--expect-version", current, input_=body, rc=1)
    assert version() == current and (root / "HEAD").read_bytes() == head
    print("Managed SPARQL Update CLI guards catalog versions with no publication on stale or matching no-op")


def preview_sparql_update(binary, root):
    def call(command, *options, input_=None, rc=0):
        r = subprocess.run([binary, command, root, *options], input=input_,
                           text=True, capture_output=True, timeout=15)
        assert r.returncode == rc, (options, r.returncode, r.stderr)
        if rc:
            assert not r.stdout, r.stdout
        return r.stdout

    def names():
        return sorted(q.name for q in root.iterdir())

    call("dataset-create")
    call("dataset-update", "-", input_="""CREATE GRAPH <urn:obsolete>;
        INSERT DATA { GRAPH <urn:obsolete> { <urn:old> <urn:p> <urn:o> }
                      <urn:seed> <urn:p> <urn:o> }""")
    inspected = json.loads(call("dataset-list", "--json"))["version"]
    base = (root / "HEAD").read_bytes()
    files_before = names()
    script = """DROP GRAPH <urn:obsolete>; CREATE GRAPH <urn:empty>;
      INSERT { GRAPH <urn:derived%2F北京> { <urn:result> <urn:p> ?o } }
        WHERE { <urn:seed> <urn:p> ?o };
      INSERT DATA { <urn:transient> <urn:p> <urn:o> };
      DELETE DATA { <urn:transient> <urn:p> <urn:o> }"""
    opts = ("--expect-version", inspected)
    preview = json.loads(call("dataset-update", "-", "--dry-run", *opts, input_=script))
    assert preview == {"status": "preview", "version": inspected, "staged_inserted": 2,
                       "staged_deleted": 2, "registered_graphs": ["urn:derived%2F北京", "urn:empty"],
                       "removed_graphs": ["urn:obsolete"]}, preview
    call("dataset-update", "-", "--dry-run", *opts,
         input_=script + "; DROP GRAPH <urn:absent>", rc=1)
    call("dataset-update", "-", "--dry-run", input_=script, rc=1)
    call("dataset-update", "-", "--dry-run", *opts, "--validate", "DEFAULT", "<urn:missing-shapes>",
         input_=script, rc=1)
    assert names() == files_before and (root / "HEAD").read_bytes() == base
    call("dataset-update", "-", *opts, input_=script)
    assert '<urn:result> <urn:p> <urn:o> <urn:derived%2F北京> .' in call("dataset-export", "nquads")
    assert "<urn:empty> {" in call("dataset-export", "trig")
    assert "<urn:obsolete>" not in call("dataset-export", "trig")
    call("dataset-update", "-", "--dry-run", *opts, input_=script, rc=4)
    print("Managed SPARQL Update preview shows staged edits and named graph changes without publication")


def preview_validated_sparql_update(binary, root):
    def call(command, *options, query=None, code=0):
        r = subprocess.run([binary, command, root, *options], input=query,
                           text=True, capture_output=True, timeout=15)
        assert r.returncode == code, (options, r.returncode, r.stderr)
        return r

    call("dataset-create")
    call("dataset-update", "-", query="""PREFIX sh: <http://www.w3.org/ns/shacl#>
      INSERT DATA { <urn:order> <urn:status> "open" .
        GRAPH <urn:shapes> { <urn:shape> sh:targetNode <urn:order> ;
            sh:path <urn:status> ; sh:minCount 1 . }
      }""")
    version = json.loads(call("dataset-list", "--json").stdout)["version"]
    flags = ("--expect-version", version, "--validate", "DEFAULT", "<urn:shapes>")
    before = {q.name: q.read_bytes() for q in root.iterdir() if q.is_file()}
    remove = 'DELETE DATA { <urn:order> <urn:status> "open" }'
    rejected_preview = call("dataset-update", "-", "--dry-run", *flags, query=remove, code=3)
    rejected_commit = call("dataset-update", "-", *flags, query=remove, code=3)
    assert not rejected_preview.stdout and not rejected_commit.stdout
    rejected_report = json.loads(rejected_preview.stderr)
    assert rejected_report == json.loads(rejected_commit.stderr) and not rejected_report["conforms"]
    valid = remove + '; INSERT DATA { <urn:order> <urn:status> "closed" }'
    report = json.loads(call("dataset-update", "-", "--dry-run", *flags, query=valid).stdout)
    assert report["shacl_conforms"] is True and report["staged_inserted"] == report["staged_deleted"] == 1
    assert {q.name: q.read_bytes() for q in root.iterdir() if q.is_file()} == before
    call("dataset-update", "-", *flags, query=valid)
    assert call("dataset-query", "-", query='ASK { <urn:order> <urn:status> "closed" }').stdout == "true\n"
    print("Managed SPARQL Update preview and commit enforce the same staged SHACL constraints")


def versioned_sparql_read(binary, root):
    def call(command, *options, query=None, code=0, path=None):
        r = subprocess.run([binary, command, path if path is not None else root, *options],
                           input=query, text=True, capture_output=True, timeout=20)
        assert r.returncode == code, (options, r.returncode, r.stderr)
        if code:
            assert not r.stdout, r.stdout
        return r

    call("dataset-create")
    call("dataset-update", "-", query="""INSERT DATA {
      <urn:root> <urn:left> <urn:node> .
      GRAPH <urn:named> { <urn:node> <urn:right> <urn:answer> }
    }""")
    initial = json.loads(call("dataset-list", "--json").stdout)["version"]
    plan = "SELECT ?end WHERE { <urn:root> <urn:left> ?n . GRAPH <urn:named> { ?n <urn:right> ?end } }"
    for disk in ((), ("--graph-memory-mib", "1")):
        flag = ("--expect-version", initial, *disk)
        plain = call("dataset-query", "-", *disk, "--format", "json", query=plan).stdout
        assert call("dataset-query", "-", *flag, "--format", "json", query=plan).stdout == plain
        assert json.loads(plain)["results"]["bindings"] == [{"end": {"type": "uri", "value": "urn:answer"}}]
        assert call("dataset-profile", "-", *flag, query=plan).stdout == "<urn:answer>\n"
        assert "scope=managed-dataset query_executed=false" in call("dataset-explain", "-", *flag, query=plan).stdout
    call("dataset-update", "-", query="CREATE GRAPH <urn:unrelated>")
    head = (root / "HEAD").read_bytes()
    payload = next(root.glob("graph-*.tb"))
    held = payload.with_suffix(".held")
    payload.rename(held)
    try:
        for command in ("dataset-query", "dataset-profile", "dataset-explain"):
            for disk in ((), ("--graph-memory-mib", "1")):
                call(command, "-", "--expect-version", initial, *disk, query="not SPARQL", code=4)
    finally:
        held.rename(payload)
    assert (root / "HEAD").read_bytes() == head
    for options in (("--expect-version",), ("--expect-version", ""), ("--expect-version", initial, "--expect-version", initial)):
        call("dataset-query", "-", *options, query=plan, code=1)
    ordinary = call("query", "-", "--expect-version", initial, query=plan,
                    code=1, path=root / "standalone-does-not-exist.tb")
    assert "unexpected or duplicate query option" in ordinary.stderr
    print("Managed CLI query, plan, and profile can read one checked catalog in eager and disk modes")


def scoped_cli_sparql_read(binary, root):
    def call(command, *options, query=None, code=0):
        r = subprocess.run([binary, command, root, *options], input=query,
                           text=True, capture_output=True, timeout=20)
        assert r.returncode == code, (options, r.returncode, r.stderr)
        if code:
            assert not r.stdout, r.stdout
        return r

    call("dataset-create")
    default, = root.glob("graph-*.tb")
    call("dataset-update", "-", query="""INSERT DATA {
        <urn:d> <urn:p> "default" .
        GRAPH <urn:g> { <urn:n> <urn:p> "selected" }
    }""")
    v = json.loads(call("dataset-list", "--json").stdout)["version"]
    q = "SELECT ?o WHERE { ?s <urn:p> ?o }"
    assert call("dataset-query", "-", "--graph", "DEFAULT", query=q).stdout == '"default"\n'
    head = (root / "HEAD").read_bytes()
    held = default.with_suffix(".held")
    default.rename(held)
    try:
        for disk in ((), ("--graph-memory-mib", "1")):
            args = ("-", "--graph", "<urn:g>", "--expect-version", v, *disk)
            assert call("dataset-query", *args, query=q).stdout == '"selected"\n'
            assert call("dataset-query", *args, query="ASK { GRAPH <urn:g> { ?s ?p ?o } }").stdout == "false\n"
            assert "scope=managed-single-graph query_executed=false" in call("dataset-explain", *args, query=q).stdout
            p = call("dataset-profile", *args, query=q)
            assert p.stdout == '"selected"\n' and "scope=managed-single-graph query_executed=true" in p.stderr
    finally:
        held.rename(default)
    assert (root / "HEAD").read_bytes() == head
    call("dataset-query", "-", "--graph", "<urn:unknown>", query=q, code=1)
    call("dataset-query", "-", "--graph", "<urn:g>", "--graph", "DEFAULT", query=q, code=1)
    call("dataset-update", "-", query="DROP GRAPH <urn:g>")
    call("dataset-query", "-", "--graph", "<urn:g>", "--expect-version", v, query=q, code=4)
    print("Managed CLI single-graph query and diagnostics read one graph's WAL without unrelated components")


def versioned_dataset_info(binary, root):
    def call(command, *options, body=None, code=0):
        r = subprocess.run([binary, command, root, *options], input=body,
                           text=True, capture_output=True, timeout=20)
        assert r.returncode == code, (options, r.returncode, r.stderr)
        if code:
            assert not r.stdout, r.stdout
        return r.stdout

    call("dataset-create")
    initial = json.loads(call("dataset-list", "--json"))["version"]
    call("dataset-update", "-", body="""CREATE GRAPH <urn:empty>;
       INSERT DATA { <urn:d> <urn:p> <urn:o> .
         GRAPH <urn:n%2F北京> { <urn:a> <urn:p> <urn:o> . <urn:b> <urn:p> <urn:o> } }""")
    current = json.loads(call("dataset-list", "--json"))["version"]
    tsv = [row.split("\t") for row in call("dataset-info").splitlines()[1:]]
    expected = {"scope": "dataset", "version": current, "graphs": [
        {"graph": None if name == "DEFAULT" else name[1:-1], "triples": int(triples), "wal_segments": int(wal)}
        for name, triples, wal in tsv]}
    got = json.loads(call("dataset-info", "--with-version"))
    assert got == expected and [g["triples"] for g in got["graphs"]] == [1, 0, 2]
    assert json.loads(call("dataset-info", "--expect-version", current)) == got
    assert json.loads(call("dataset-info", "--graph-memory-mib", "1", "--expect-version", current)) == got
    assert json.loads(call("dataset-info", "--graph-memory-mib", "1")) == got
    for flags in (("--graph-memory-mib", "0"), ("--graph-memory-mib", "1", "--graph-memory-mib", "1"),
                  ("--graph-memory-mib", "1", "--graph", "DEFAULT"), ("--expect-version", "--graph-memory-mib")):
        call("dataset-info", *flags, code=1)
    component = next(root.glob("graph-*.tb"))
    held = component.with_suffix(".held")
    component.rename(held)
    try:
        call("dataset-info", "--expect-version", initial, code=4)
        call("dataset-info", "--expect-version", current, code=1)
        call("dataset-info", "--graph-memory-mib", "1", "--expect-version", initial, code=4)
        call("dataset-info", "--graph-memory-mib", "1", "--expect-version", current, code=1)
    finally:
        held.rename(component)
    assert json.loads(call("dataset-info", "--with-version")) == got
    call("dataset-info", "--with-version", "--expect-version", current, code=1)
    print("Whole-dataset info reports all committed graph counts from one reviewed catalog")


def atomic_query_output(binary, root):
    import resource
    import signal

    def call(command, path, *options, query=None, code=0, limit=None):
        r = subprocess.run([binary, command, path, *options], input=query, text=True,
                           capture_output=True, timeout=25, preexec_fn=limit)
        assert r.returncode == code, (options, r.returncode, r.stderr)
        if code:
            assert not r.stdout, r.stdout
        return r

    call("dataset-create", root)
    stale = json.loads(call("dataset-list", root, "--json").stdout)["version"]
    call("dataset-update", root, "-", query='INSERT DATA { <urn:s> <urn:p> "verified-value" }')
    current = json.loads(call("dataset-list", root, "--json").stdout)["version"]
    head = (root / "HEAD").read_bytes()
    output = root.parent / "query-results"
    output.write_text("previous result\n")
    query = "SELECT ?o WHERE { <urn:s> <urn:p> ?o }"
    for flags in ((), ("--format", "csv"), ("--format", "json"), ("--format", "xml"), ("--format", "tsv")):
        plain = subprocess.run([binary, "dataset-query", root, "-", *flags], input=query.encode(),
                               capture_output=True, timeout=25, check=True).stdout
        assert plain and not call("dataset-query", root, "-", *flags, "--expect-version", current,
                                  "--output", output, query=query).stdout
        assert output.read_bytes() == plain
    saved = output.read_bytes()
    call("dataset-query", root, "-", "--expect-version", stale, "--output", output, query=query, code=4)
    call("dataset-query", root, "-", "--output", output, query="not SPARQL", code=1)
    call("dataset-query", root, "-", "--format", "csv", "--output", output, query="ASK {}", code=1)
    call("dataset-query", root, "-", "--output", root / "HEAD", query=query, code=1)
    linked = root.parent / "linked-results"
    linked.symlink_to(output)
    call("dataset-query", root, "-", "--output", linked, query=query, code=1)
    request = root.parent / "check.rq"
    request.write_text(query)
    call("dataset-query", root, request, "--output", request, code=1)
    assert request.read_text() == query

    def limit_file_size():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (32, 32))

    failed = call("dataset-query", root, "-", "--format", "json", "--output", output,
                  query=query, code=1, limit=limit_file_size)
    assert "output write failed" in failed.stderr and output.read_bytes() == saved
    assert not list(root.parent.glob(".triplebit-export-*"))
    assert (root / "HEAD").read_bytes() == head and linked.is_symlink()

    archive = root.parent / "query-backup"
    proof = json.loads(call("dataset-backup", root, archive, "--with-archive-id").stdout)
    flags = ("-", "--graph", "DEFAULT", "--format", "json", "--expect-archive-id", proof["archive_id"])
    raw = call("dataset-backup-query", archive, *flags, query=query).stdout
    assert not call("dataset-backup-query", archive, *flags, "--output", output, query=query).stdout
    assert output.read_text() == raw and "verified-value" in raw
    assert not list(root.parent.glob(".triplebit-export-*"))
    print("Managed and backup query files publish atomically and preserve old results when queries fail")


def backup_compare_counts(binary, root):
    source, archive, target = (root / n for n in ("source", "archive", "target"))
    root.mkdir()

    def call(*args, data=None, code=0):
        r = subprocess.run([binary, *args], input=data, text=True, capture_output=True, timeout=25)
        assert r.returncode == code, (args, r.returncode, r.stderr)
        return r.stdout

    def pin(path):
        return json.loads(call("dataset-list", path, "--json"))["version"]

    call("dataset-create", source)
    call("dataset-update", source, "-", data="""CREATE GRAPH <urn:empty>;
      INSERT DATA { <urn:s> <urn:p> <urn:o> . GRAPH <urn:n> { <urn:s> <urn:p> <urn:o> } }""")
    archive_id = json.loads(call("dataset-backup", source, archive, "--with-archive-id"))["archive_id"]
    call("dataset-restore", archive, target)
    baseline = pin(target)
    args = ("dataset-backup-compare-counts", archive, target, "--expect-archive-id", archive_id)
    receipt = {"status": "match", "check": "graph_triple_counts", "archive_id": archive_id,
               "dataset_version": baseline, "differences": []}
    assert json.loads(call(*args, "--expect-version", baseline)) == receipt
    assert json.loads(call(*args, "--expect-version", baseline, "--graph-memory-mib", "1")) == receipt
    scoped = (*args, "--expect-version", baseline, "--graph-memory-mib", "1", "--graph")
    single = {**receipt, "scope": "single_graph", "graph": "urn:n"}
    assert json.loads(call(*scoped, "<urn:n>")) == single
    assert json.loads(call(*scoped, "DEFAULT")) == {**single, "graph": None}
    assert json.loads(call(*scoped, "<urn:empty>")) == {**single, "graph": "urn:empty"}
    assert not call(*scoped, "<urn:does-not-exist>", code=1)
    assert not call(*scoped, "<urn:n>", "--graph", "DEFAULT", code=1)
    # Hide a component in the archive whose removal does not affect the
    # selected graph. Probe the test fixture's three components to avoid
    # relying on randomized snapshot filenames to indicate graph identity.
    proved = False
    for component in archive.glob("graph-*.tb"):
        held = component.with_suffix(".held")
        component.rename(held)
        try:
            trial = subprocess.run([binary, *scoped, "<urn:n>"], capture_output=True,
                                   text=True, timeout=25)
            if trial.returncode == 0:
                assert json.loads(trial.stdout) == single
                assert not call(*args, "--expect-version", baseline, code=1)
                proved = True
                break
        finally:
            held.rename(component)
    assert proved, "scoped comparison opened an unrelated archive graph"
    call("dataset-update", target, "-", data="""
      DROP GRAPH <urn:empty>; CREATE GRAPH <urn:new-empty>;
      INSERT DATA { <urn:t> <urn:p> <urn:o> . }""")
    current = pin(target)
    assert not call(*args, "--expect-version", baseline, code=4)
    mismatched = json.loads(call(*args, "--expect-version", current, code=1))
    assert mismatched == {**receipt, "status": "mismatch", "dataset_version": current, "differences": [
        {"graph": None, "archive_triples": 1, "dataset_triples": 2},
        {"graph": "urn:empty", "archive_triples": 0, "dataset_triples": None},
        {"graph": "urn:new-empty", "archive_triples": None, "dataset_triples": 0}]}
    assert not call("dataset-backup-compare-counts", archive, target, "--expect-archive-id", "other",
                    "--expect-version", current, code=4)
    assert pin(target) == current
    exact = ("dataset-backup-compare-graph", archive, target, "--expect-archive-id", archive_id)
    def ground(ver, graph="DEFAULT", code=0, **kw):
        return call(*exact, "--expect-version", ver, "--graph", graph,
                    "--graph-memory-mib", "1", code=code, **kw)

    assert json.loads(ground(current, "<urn:n>")) == {
        "status": "match", "check": "ground_rdf_triples", "archive_id": archive_id,
        "dataset_version": current, "scope": "single_graph", "graph": "urn:n",
        "archive_only": 0, "dataset_only": 0}
    assert not ground(baseline, code=4)
    assert not ground(current, "<urn:does-not-exist>", code=1)
    assert not call(*exact, "--expect-version", current, code=1)
    call("dataset-update", target, "-", data="""
      CREATE GRAPH <urn:empty>;
      DELETE DATA { GRAPH <urn:n> { <urn:s> <urn:p> <urn:o> } };
      INSERT DATA { GRAPH <urn:n> { <urn:s> <urn:p> <urn:changed> } }""")
    changed = pin(target)
    assert json.loads(ground(changed, "<urn:empty>"))["status"] == "match"
    assert json.loads(call(*args, "--expect-version", changed, "--graph", "<urn:n>"))["status"] == "match"
    mismatch = json.loads(ground(changed, "<urn:n>", code=1))
    assert (mismatch["status"], mismatch["archive_only"], mismatch["dataset_only"]) == ("mismatch", 1, 1)
    assert "samples" not in mismatch
    sample = ("--sample-limit", "1")
    def sample_of(ver, graph, *flags, code=0):
        return call(*exact, "--expect-version", ver, "--graph", graph,
                    *flags, code=code)
    samples = json.loads(sample_of(changed, "<urn:n>", *sample, code=1))["samples"]
    assert samples == {
        "archive_only": {"truncated": False, "triples": [["<urn:s>", "<urn:p>", "<urn:o>"]]},
        "dataset_only": {"truncated": False, "triples": [["<urn:s>", "<urn:p>", "<urn:changed>"]]}}
    assert not sample_of(baseline, "<urn:n>", *sample, code=4)
    for flags in [("--sample-limit", "0"), ("--sample-limit", "21"), (*sample, *sample)]:
        assert not sample_of(changed, "<urn:n>", *flags, code=1)
    assert not call(*args, "--expect-version", changed, *sample, code=1)
    assert json.loads(sample_of(changed, "<urn:empty>", *sample))["samples"]["dataset_only"] == {
        "truncated": False, "triples": []}
    call("dataset-update", target, "-", data="INSERT DATA { GRAPH <urn:n> { "
         '<urn:0> <urn:p> "' + "x" * (17 * 1024) + '" . <urn:z> <urn:p> <urn:o> . } }')
    more = pin(target)
    report = json.loads(sample_of(more, "<urn:n>", *sample, code=1))
    assert report["dataset_only"] == 3
    assert report["samples"]["dataset_only"] == {"truncated": True, "triples": []}
    # More than one small difference: keep the sorted prefix, count the rest.
    report = json.loads(sample_of(more, "DEFAULT", *sample, code=1))
    assert report["samples"]["dataset_only"] == {
        "truncated": False, "triples": [["<urn:t>", "<urn:p>", "<urn:o>"]]}
    call("dataset-update", target, "-", data="INSERT DATA { <urn:0> <urn:p> <urn:o> . }")
    report = json.loads(sample_of(pin(target), "DEFAULT", *sample, code=1))
    assert report["dataset_only"] == 2 and report["samples"]["dataset_only"] == {
        "truncated": True, "triples": [["<urn:0>", "<urn:p>", "<urn:o>"]]}
    print("Opt-in graph difference samples remain bounded and preserve full difference counts")
    call("dataset-update", target, "-", data="INSERT DATA { _:b <urn:p> <urn:o> . }")
    blank = pin(target)
    rejected = subprocess.run([binary, *exact, "--expect-version", blank, "--graph", "DEFAULT"],
                              capture_output=True, text=True, timeout=25)
    assert rejected.returncode == 1 and not rejected.stdout and "blank nodes" in rejected.stderr
    assert pin(target) == blank
    print("Exact ground graph comparison catches term changes even when counts match")
    print("Backup comparison reports versioned count differences and distinguishes empty and missing graphs")


def verify_one_graph(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code:
            assert not result.stdout, (args, result.stdout)
        return result

    call("dataset-create")
    default_base, = root.glob("graph-*.tb")
    iri = "https://example.test/verify%2F+&x#北京"
    named = f"<{iri}>"
    call("dataset-update", "-", sparql=f"CREATE GRAPH {named}")
    target_base, = set(root.glob("graph-*.tb")) - {default_base}
    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {named} {{ <urn:s> <urn:p> <urn:o> }} }}")
    target_wal, = root.glob("*.txn")
    head = root / "HEAD"
    original = {path.name: path.read_bytes() for path in root.iterdir() if path.is_file()}
    version = json.loads(call("dataset-list", "--json").stdout)["version"]

    def report(catalog_version, name):
        return {"status": "verified", "scope": "single_graph", "version": catalog_version, "graph": name}

    args = ("dataset-verify", "--graph", named)
    assert json.loads(call(*args, "--expect-version", version).stdout) == report(version, iri)
    assert json.loads(call("dataset-verify", "--graph", "DEFAULT").stdout) == report(version, None)
    assert call("dataset-verify").stdout == "verified\t2 graphs\n"
    assert "unknown scoped graph" in call("dataset-verify", "--graph", "<urn:not-registered>", code=1).stderr
    call("dataset-verify", "--graph", "relative", code=1)
    whole = ("dataset-verify",)
    def dataset_report(catalog_version, graphs):
        return {"status": "verified", "scope": "dataset", "version": catalog_version, "graphs": graphs}
    assert json.loads(call(*whole, "--with-version").stdout) == dataset_report(version, 2)
    assert json.loads(call(*whole, "--expect-version", version).stdout) == dataset_report(version, 2)
    for invalid in (("--expect-version", ""), ("--expect-version",), ("--with-version", "--graph", named),
                    ("--with-version", "--expect-version", version), ("--unknown",)):
        call(*whole, *invalid, code=1)
    call(*args, "--expect-version", "", code=1)
    call(*args, "--graph", "DEFAULT", code=1)

    # An unrelated damaged snapshot fails whole-dataset verification, but
    # cannot prevent verifying all of the selected graph's actual contents.
    default_base.write_bytes(original[default_base.name][:-8])
    try:
        assert json.loads(call(*args).stdout) == report(version, iri)
        call("dataset-verify", "--graph", "DEFAULT", code=1)
        call("dataset-verify", code=1)
        call(*whole, "--with-version", code=1)
    finally:
        default_base.write_bytes(original[default_base.name])

    wal = original[target_wal.name]
    target_wal.write_bytes(wal[:-1] + bytes([wal[-1] ^ 1]))
    try:
        call(*args, code=1)
        assert json.loads(call("dataset-verify", "--graph", "DEFAULT").stdout) == report(version, None)
        call("dataset-verify", code=1)
        call(*whole, "--expect-version", version, code=1)
    finally:
        target_wal.write_bytes(wal)
    assert {path.name: path.read_bytes() for path in root.iterdir() if path.is_file()} == original

    # A change to any graph invalidates the requested catalog version. A stale
    # expectation must be rejected before opening the selected missing file.
    call("dataset-update", "-", sparql="CREATE GRAPH <urn:later-empty>")
    newer = json.loads(call("dataset-list", "--json").stdout)["version"]
    assert newer != version
    assert json.loads(call("dataset-verify", "--graph", "<urn:later-empty>").stdout) == report(
        newer, "urn:later-empty")
    hidden = root / "held-target"
    target_base.rename(hidden)
    try:
        assert "dataset changed" in call(*args, "--expect-version", version, code=4).stderr
        call(*args, "--expect-version", newer, code=1)
        assert "dataset changed" in call(*whole, "--expect-version", version, code=4).stderr
        call(*whole, "--expect-version", newer, code=1)
    finally:
        hidden.rename(target_base)
    assert json.loads(call(*args, "--expect-version", newer).stdout) == report(newer, iri)
    assert head.read_bytes() != original["HEAD"]
    assert call("dataset-verify").stdout == "verified\t3 graphs\n"
    assert json.loads(call(*whole, "--with-version").stdout) == dataset_report(newer, 3)
    import fcntl
    before = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for mode in ((), ("--with-version",), ("--expect-version", newer),
                     ("--graph", named, "--expect-version", newer)):
            result = subprocess.run([binary, "dataset-verify", root, *mode, "--timeout-ms", "100"],
                                    text=True, capture_output=True, timeout=10)
            assert result.returncode == 1 and not result.stdout and "dataset verification timed out" in result.stderr, result
    assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == before
    assert call(*whole, "--timeout-ms", "10000").stdout == "verified\t3 graphs\n"
    assert json.loads(call(*whole, "--expect-version", newer, "--timeout-ms", "10000").stdout) == dataset_report(newer, 3)
    assert json.loads(call(*args, "--expect-version", newer, "--timeout-ms", "10000").stdout) == report(newer, iri)
    call(*args, "--expect-version", version, "--timeout-ms", "10000", code=4)
    for invalid in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "bad"),
                    ("--timeout-ms", "100", "--timeout-ms", "100")):
        call(*whole, *invalid, code=1)
    print("Live verification deadlines cover reader admission and preserve exact receipts on retry")
    print("Single-graph verification pins the catalog and checks only the selected snapshot and WAL")
    print("Whole-dataset verification receipts are versioned, read-only and absent on stale or damaged input")



def verify_address_space(binary, root):
    """The opt-in Linux process limit must reject large verification safely."""
    def call(*args, sparql=None, check=True, **options):
        return subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                              text=True, capture_output=True, timeout=60, check=check, **options)

    call("dataset-create")
    small = call("dataset-verify", "--with-version").stdout
    if not sys.platform.startswith("linux"):
        refused = call("dataset-verify", "--address-space-mib", "256", check=False)
        assert refused.returncode == 1 and not refused.stdout and "supported only on Linux" in refused.stderr
        assert call("dataset-verify", "--with-version").stdout == small
        archive = root.with_name(root.name + "-backup")
        call("dataset-backup", archive)
        refused = subprocess.run([binary, "dataset-backup-verify", archive, "--address-space-mib", "256"],
                                 text=True, capture_output=True, timeout=10)
        assert refused.returncode == 1 and not refused.stdout and "supported only on Linux" in refused.stderr
        return

    # A wide checkpoint plus small real WAL should now verify inside 40 MiB.
    # A much larger lexical WAL below exercises the eager fallback and cap.
    graph = "<urn:verify:large>"
    data = f"CREATE GRAPH {graph}; INSERT DATA {{ GRAPH {graph} {{ " + "".join(
        f"<urn:verify:s:{i}> <urn:verify:p> <urn:verify:o:{i}> .\n" for i in range(65536)
    ) + "} }"
    call("dataset-update", "-", sparql=data)
    call("dataset-checkpoint", "--memory-mib", "64")
    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {graph} {{ <urn:wal> <urn:p> <urn:o> }} }}")
    current = json.loads(call("dataset-verify", "--with-version").stdout)
    version = current["version"]
    scoped = json.loads(call("dataset-verify", "--graph", graph, "--expect-version", version).stdout)
    def snapshot():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    original = snapshot()

    # The unmodified whole and scoped verification success receipts match.
    for order in (("--address-space-mib", "256", "--timeout-ms", "10000"),
                  ("--timeout-ms", "10000", "--address-space-mib", "256")):
        assert json.loads(call("dataset-verify", "--expect-version", version, *order).stdout) == current
        assert json.loads(call("dataset-verify", "--graph", graph, "--expect-version", version, *order).stdout) == scoped
    for scope, expected in ((("--with-version",), current), (("--graph", graph, "--expect-version", version), scoped)):
        assert json.loads(call("dataset-verify", *scope, "--address-space-mib", "40").stdout) == expected
    assert json.loads(call("dataset-verify", "--graph", graph, "--expect-version", version, "--with-triple-count",
                           "--address-space-mib", "40").stdout) == {**scoped, "triples": 65537}
    default = json.loads(call("dataset-verify", "--graph", "DEFAULT", "--address-space-mib", "40").stdout)
    assert default["graph"] is None and default["version"] == version
    assert snapshot() == original

    # The option is a maximum, not an instruction to raise a supervisor's
    # existing tighter soft limit.
    import resource
    def lower_limit():
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        requested = 40 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (requested if soft == resource.RLIM_INFINITY else min(soft, requested), hard))
    # 12 MiB lexical input exceeds the bounded replay parser's 32 MiB
    # charged workspace. The valid-CRC segment uses the exact eager fallback;
    # its count and the inherited supervisor cap must both be preserved.
    from live_wal_verify import replace_batches
    wal, = root.glob("*.txn")
    old = wal.read_bytes()
    large = replace_batches(old, [(1, '<urn:large> <urn:p> "' + "x"*(12*1024*1024) + '" .\n')])
    try:
        wal.write_bytes(large)
        pinned = ("--graph", graph, "--expect-version", version, "--with-triple-count")
        assert json.loads(call("dataset-verify", *pinned, "--address-space-mib", "256").stdout) == {**scoped, "triples": 65537}
        inherited = call("dataset-verify", *pinned, "--address-space-mib", "256", check=False,
                         preexec_fn=lower_limit)
        assert inherited.returncode == 1 and not inherited.stdout and "allocation failed under address-space limit" in inherited.stderr, inherited
        wal.write_bytes(large[:-1] + bytes([large[-1] ^ 1]))
        corrupt = call("dataset-verify", *pinned, "--address-space-mib", "256", check=False)
        assert corrupt.returncode == 1 and not corrupt.stdout, corrupt
    finally:
        wal.write_bytes(old)
    assert snapshot() == original
    for invalid in (("--address-space-mib",), ("--address-space-mib", "0"),
                    ("--address-space-mib", "-1"), ("--address-space-mib", "18446744073709551615"),
                    ("--address-space-mib", "128", "--address-space-mib", "256"),
                    ("--timeout-ms", "100", "--address-space-mib", "256", "--timeout-ms", "100")):
        rejected = call("dataset-verify", *invalid, check=False)
        assert rejected.returncode == 1 and not rejected.stdout, rejected
    impossible = call("dataset-verify", "--graph", "DEFAULT", "--address-space-mib", "1", check=False)
    assert impossible.returncode == 1 and not impossible.stdout, impossible
    stale = call("dataset-verify", "--expect-version", "0-0", "--address-space-mib", "256", check=False)
    assert stale.returncode == 4 and not stale.stdout
    # Full verification still checks the index and WAL; a cap never turns the
    # command into metadata readiness or a partial successful scan.
    wal, = root.glob("*.txn")
    old = wal.read_bytes()
    wal.write_bytes(old[:-1] + bytes([old[-1] ^ 1]))
    try:
        bad = call("dataset-verify", "--graph", graph, "--address-space-mib", "256", check=False)
        assert bad.returncode == 1 and not bad.stdout, bad
        bad = call("dataset-verify", "--with-version", "--address-space-mib", "256", check=False)
        assert bad.returncode == 1 and not bad.stdout, bad
    finally:
        wal.write_bytes(old)
    base = max(root.glob("graph-*.tb"), key=lambda p: p.stat().st_size)
    base_bytes = original[base.name]
    base.write_bytes(base_bytes[:-8])
    try:
        rejected = call("dataset-verify", "--graph", graph, "--address-space-mib", "256", check=False)
        assert rejected.returncode == 1 and not rejected.stdout, rejected
        rejected = call("dataset-verify", "--with-version", "--address-space-mib", "256", check=False)
        assert rejected.returncode == 1 and not rejected.stdout, rejected
    finally:
        base.write_bytes(base_bytes)
    assert snapshot() == original
    assert json.loads(call("dataset-verify", "--with-version", "--address-space-mib", "256").stdout) == current
    print("Full Linux verification checks active WAL under 40 MiB, preserves exact fallback and inherited caps, and refuses corruption without writes")

    # Archive verification uses the same process cap, including count/receipt
    # report output. This archive intentionally includes the complete named
    # graph but keeps a separate empty default graph.
    archive = root.with_name(root.name + "-backup")
    archive_id = json.loads(call("dataset-backup", archive, "--with-archive-id").stdout)["archive_id"]
    def backup_verify(*flags, code=0, **kwargs):
        p = subprocess.run([binary, "dataset-backup-verify", archive, *flags],
                           text=True, capture_output=True, timeout=30, **kwargs)
        assert p.returncode == code, (flags,p.returncode,p.stderr)
        if code:
            assert not p.stdout, p
        return p
    archive_before = {p.name: p.read_bytes() for p in archive.iterdir() if p.is_file()}
    whole = ("--expect-archive-id", archive_id, "--with-graph-counts", "--with-receipt-usage")
    scoped_backup = ("--graph", graph, "--expect-archive-id", archive_id, "--with-triple-count")
    options = ("--address-space-mib", "256", "--timeout-ms", "10000")
    assert json.loads(backup_verify(*whole, *options).stdout) == json.loads(backup_verify(*whole).stdout)
    assert json.loads(backup_verify(*scoped_backup, *options).stdout) == json.loads(backup_verify(*scoped_backup).stdout)
    assert backup_verify("--address-space-mib", "256").stdout == "verified\t2 graphs\n"
    assert json.loads(backup_verify("--graph", "DEFAULT", "--address-space-mib", "40").stdout)["graph"] is None
    # The exact archive verifier no longer has to materialize these graphs.
    # Preserve the cap checks (including the shared inherited-limit refusal
    # on the live WAL path above), but require usable low-memory verification
    # here and an actual refusal for an impossible cap.
    for scope in (whole, scoped_backup, ()):
        assert backup_verify(*scope, "--address-space-mib", "40").stdout == backup_verify(*scope).stdout
        backup_verify(*scope, "--address-space-mib", "1", code=1)
    assert backup_verify(*whole, "--address-space-mib", "256", preexec_fn=lower_limit).stdout == backup_verify(*whole).stdout
    backup_verify("--expect-archive-id", "0-0", "--address-space-mib", "256", code=4)
    backup_verify("--address-space-mib", "256", "--address-space-mib", "256", code=1)
    backup_verify("--address-space-mib", "0", code=1)
    largest = max(archive.glob("graph-*.tb"), key=lambda p: p.stat().st_size)
    data = archive_before[largest.name]
    largest.write_bytes(data[:-8])
    try:
        backup_verify(*whole, *options, code=1)
        backup_verify(*scoped_backup, *options, code=1)
    finally:
        largest.write_bytes(data)
    assert {p.name: p.read_bytes() for p in archive.iterdir() if p.is_file()} == archive_before
    assert snapshot() == original
    assert json.loads(backup_verify(*whole, *options).stdout) == json.loads(backup_verify(*whole).stdout)
    print("Exact backup verification succeeds under the 40 MiB cap, preserves scoped counts and receipts, and refuses damage/impossible caps without partial success")


def analyze_one_graph(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code:
            assert not result.stdout, (args, result.stdout)
        return result

    def files():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    def version():
        return json.loads(call("dataset-list", "--json").stdout)["version"]

    def report(token, graph, predicates):
        return {"status": "analyzed", "scope": "single_graph", "version": token,
                "graph": graph, "predicates": predicates}

    iri = "https://example.test/stats%2F+&x#北京"
    named = f"<{iri}>"
    args = ("dataset-analyze", "--graph", named)
    call("dataset-create")
    default_base, = root.glob("graph-*.tb")
    call("dataset-update", "-", sparql=f"CREATE GRAPH {named}")
    target, = set(root.glob("graph-*.tb")) - {default_base}
    call("dataset-update", "-", sparql=f"""CREATE GRAPH <urn:empty>;
        INSERT DATA {{ <urn:d> <urn:p> <urn:default> .
        GRAPH {named} {{ <urn:s> <urn:p> <urn:o> . <urn:t> <urn:p> <urn:o> }} }}""")
    first = version()
    before = files()
    query = f"SELECT ?s ?o {{ GRAPH {named} {{ ?s <urn:p> ?o }} }} ORDER BY ?s"
    rows = call("dataset-query", "-", sparql=query).stdout
    assert rows == "<urn:s>\t<urn:o>\n<urn:t>\t<urn:o>\n"

    call("dataset-analyze", "--graph", "<urn:unknown>", code=1)
    call("dataset-analyze", "--graph", "relative", code=1)
    call("dataset-analyze", "--expect-version", first, code=1)
    call(*args, "--expect-version", "", code=1)
    call(*args, "--graph", "DEFAULT", code=1)
    assert files() == before

    # The scoped operation writes just the selected sidecar, even when the
    # unrelated default graph payload cannot be opened.
    hidden = default_base.with_suffix(".held")
    default_base.rename(hidden)
    try:
        assert json.loads(call(*args, "--expect-version", first).stdout) == report(first, iri, 1)
    finally:
        hidden.rename(default_base)
    after = files()
    sidecar = target.name + ".stats"
    assert set(after) - set(before) == {sidecar}
    assert {k: after[k] for k in before} == before
    assert version() == first
    assert call("dataset-query", "-", sparql=query).stdout == rows

    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {named} {{ <urn:z> <urn:new> <urn:o> }} }}")
    second = version()
    assert second != first
    newer_files = files()
    assert newer_files[sidecar] == after[sidecar]
    missing = target.with_suffix(".held")
    target.rename(missing)
    try:
        assert "dataset changed" in call(*args, "--expect-version", first, code=4).stderr
        call(*args, "--expect-version", second, code=1)
    finally:
        missing.rename(target)
    assert files() == newer_files
    assert json.loads(call(*args, "--expect-version", second).stdout) == report(second, iri, 2)
    refreshed = files()
    assert refreshed[sidecar] != newer_files[sidecar]
    assert {k: v for k, v in refreshed.items() if k != sidecar} == {
        k: v for k, v in newer_files.items() if k != sidecar}
    assert call("dataset-query", "-", sparql=query).stdout == rows
    # The explain CLI shows predicate estimates for simple default-graph
    # queries, but cannot expose them in the general GRAPH algebra plan.
    plain = "SELECT ?s ?o { ?s <urn:p> ?o }"
    assert "distinct_subjects=" not in call("dataset-explain", "-", sparql=plain).stdout
    assert json.loads(call("dataset-analyze", "--graph", "DEFAULT").stdout) == report(second, None, 1)
    assert "distinct_subjects=1" in call("dataset-explain", "-", sparql=plain).stdout
    assert json.loads(call("dataset-analyze", "--graph", "<urn:empty>").stdout) == report(second, "urn:empty", 0)
    assert call("dataset-analyze").stdout == "analyzed\t3 graph-predicate pairs\n"
    assert (root / sidecar).read_bytes() == refreshed[sidecar]
    assert version() == second
    import fcntl
    import os
    before_yield = files()
    # A competing publication lock does not block the opt-in scoped analysis.
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        busy = call(*args, "--expect-version", second, "--yield-to-writes", code=75)
        assert "publication lock busy" in busy.stderr
        assert files() == before_yield
    finally:
        os.close(fd)
    assert json.loads(call(*args, "--expect-version", second, "--yield-to-writes").stdout) == report(second, iri, 2)
    assert files() == before_yield
    assert json.loads(call("dataset-analyze", "--graph", "DEFAULT", "--yield-to-writes").stdout) == report(second, None, 1)
    call(*args, "--expect-version", first, "--yield-to-writes", code=4)
    call("dataset-analyze", "--yield-to-writes", code=1)
    call(*args, "--yield-to-writes", "--yield-to-writes", code=1)
    assert files() == before_yield
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for flags in ((), ("--yield-to-writes",)):
            timed = call(*args, "--expect-version", second, *flags, "--timeout-ms", "100", code=1)
            assert "graph statistics analysis timed out" in timed.stderr
            assert files() == before_yield
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        timed = call(*args, "--expect-version", second, "--timeout-ms", "100", code=1)
        assert "graph statistics analysis timed out" in timed.stderr
        assert files() == before_yield
    finally:
        os.close(fd)
    assert json.loads(call(*args, "--expect-version", second, "--timeout-ms", "10000").stdout) == report(second, iri, 2)
    assert json.loads(call(*args, "--yield-to-writes", "--timeout-ms", "10000").stdout) == report(second, iri, 2)
    call(*args, "--expect-version", first, "--yield-to-writes", "--timeout-ms", "10000", code=4)
    call("dataset-analyze", "--timeout-ms", "100", code=1)
    for invalid in (("--timeout-ms", "0"), ("--timeout-ms",), ("--timeout-ms", "bad"),
                    ("--timeout-ms", "100", "--timeout-ms", "100")):
        call(*args, *invalid, code=1)
    assert files() == before_yield
    disk_flags = ("--yield-to-writes", "--memory-mib", "1")
    assert json.loads(call(*args, *disk_flags).stdout) == report(second, iri, 2)
    assert files() == before_yield
    for invalid in (("--memory-mib", "1"), ("--yield-to-writes", "--memory-mib", "0"),
                    ("--yield-to-writes", "--memory-mib", "bad"),
                    (*disk_flags, "--memory-mib", "1")):
        call(*args, *invalid, code=1)
    call("dataset-analyze", "--memory-mib", "1", code=1)
    empty_base, = set(root.glob("graph-*.tb")) - {default_base, target}
    # Include multi-block runs, equal-frequency modes, blank nodes, and
    # enough distinct predicates to exercise streaming records.
    data = " ".join(f"<urn:run:{i}> <urn:p> <urn:mode:{i % 2}> ." for i in range(2200))
    data += " ".join(f"_:item <urn:pred:{i}> <urn:obj:{i}> ." for i in range(257))
    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {named} {{ {data} }} }}")
    call("dataset-checkpoint")
    compacted = version()
    assert compacted != second
    call("dataset-analyze")
    baseline = files()
    for graph, expected_graph, predicates in ((named, iri, 259), ("DEFAULT", None, 1),
                                              ("<urn:empty>", "urn:empty", 0)):
        scoped = ("dataset-analyze", "--graph", graph, "--expect-version", compacted, *disk_flags)
        assert json.loads(call(*scoped, "--timeout-ms", "10000").stdout) == report(
            compacted, expected_graph, predicates)
        assert files() == baseline
    # An unrelated graph's missing base is not opened during this analysis.
    held = empty_base.with_suffix(".held")
    empty_base.rename(held)
    try:
        assert json.loads(call(*args, *disk_flags).stdout) == report(compacted, iri, 259)
    finally:
        held.rename(empty_base)
    assert files() == baseline
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        limited = call(*args, *disk_flags, "--timeout-ms", "100", code=1)
        assert "graph statistics analysis timed out" in limited.stderr
        assert files() == baseline
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        assert "publication lock busy" in call(*args, *disk_flags, code=75).stderr
        assert files() == baseline
    finally:
        os.close(fd)
    call(*args, "--expect-version", second, *disk_flags, code=4)
    assert files() == baseline
    assert call("dataset-query", "-", sparql=query).stdout.endswith("<urn:t>\t<urn:o>\n")
    # Exercise both spilling change orders and both sorts of net-zero tags,
    # plus complete predicate deletion, new predicates and a new blank node.
    removed = " ".join(f"<urn:run:{i}> <urn:p> <urn:mode:{i % 2}> ." for i in range(100))
    restored = " ".join(f"<urn:run:{i}> <urn:p> <urn:mode:{i % 2}> ." for i in range(10))
    added = " ".join(f"<urn:add:{i}> <urn:added> <urn:shared:{i % 3}> ." for i in range(200))
    call("dataset-update", "-", sparql=f"""DELETE DATA {{ GRAPH {named} {{
        {removed} <urn:z> <urn:new> <urn:o> }} }}""")
    call("dataset-update", "-", sparql=f"""INSERT DATA {{ GRAPH {named} {{
        {restored} {added} _:wal <urn:wal-blank> <urn:o> .
        <urn:cancel> <urn:cancel-p> <urn:o> }} GRAPH <urn:empty> {{ <urn:temp> <urn:p> <urn:o> }} }}""")
    call("dataset-update", "-", sparql=f"""DELETE DATA {{ GRAPH {named} {{
        <urn:cancel> <urn:cancel-p> <urn:o> }} GRAPH <urn:empty> {{ <urn:temp> <urn:p> <urn:o> }} }}""")
    live = version()
    assert live != compacted
    assert json.loads(call(*args, "--expect-version", live).stdout) == report(live, iri, 260)
    assert json.loads(call("dataset-analyze", "--graph", "<urn:empty>").stdout) == report(live, "urn:empty", 0)
    live_files = files()
    assert json.loads(call(*args, "--expect-version", live, *disk_flags).stdout) == report(live, iri, 260)
    assert json.loads(call("dataset-analyze", "--graph", "<urn:empty>", *disk_flags).stdout) == report(live, "urn:empty", 0)
    assert files() == live_files
    # Unrelated missing data remains irrelevant even with a live overlay.
    held = empty_base.with_suffix(".held")
    empty_base.rename(held)
    try:
        assert json.loads(call(*args, *disk_flags).stdout) == report(live, iri, 260)
    finally:
        held.rename(empty_base)
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        assert "publication lock busy" in call(*args, *disk_flags, code=75).stderr
        assert files() == live_files
    finally:
        os.close(fd)
    call(*args, "--expect-version", compacted, *disk_flags, code=4)
    assert files() == live_files
    print("Live WAL disk statistics match eager bytes after spilled insert/delete, cancelled tags and predicate changes")
    print("Compacted disk statistics match eager sidecars byte-for-byte, including ties, blank nodes and empty graphs")
    print("Scoped statistics deadline covers writer and reader admission without sidecar changes")
    print("Single-graph analysis can defer a competing publication without replacing statistics")
    print("Single-graph analyze refreshes only the pinned graph's planner statistics")


def shacl_relationship_targets(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def files():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    call("dataset-create")
    call("dataset-update", "-", sparql=prefix + """
      INSERT DATA {
        <urn:defaultOrder> <urn:supplier> <urn:defaultVendor> .
        GRAPH <urn:live> {
          <urn:order> a <urn:Order> ; <urn:supplier> <urn:vendor1>, <urn:vendor2> ;
            <urn:altSupplier> <urn:vendor2> ; <urn:amount> 12, "bad"@en .
          <urn:good> <urn:date> "today" ; <urn:altSupplier> [ <urn:taxId> "valid" ] .
          [ <urn:date> "today" ; <urn:supplier> <urn:vendor2> ] .
          <urn:vendor1> <urn:taxId> "valid" .
        }
        GRAPH <urn:archive> {
          <urn:order> <urn:date> "old" .
          <urn:vendor2> <urn:taxId> "archived" .
          <urn:archivedOrder> <urn:supplier> <urn:archivedVendor> ; <urn:amount> "archived" .
        }
        GRAPH <urn:rules> {
          <urn:orderShape> sh:targetClass <urn:Order> ; sh:targetNode <urn:order> ;
            sh:targetSubjectsOf <urn:supplier>, <urn:altSupplier> ; sh:property <urn:date-rule> .
          <urn:date-rule> sh:path <urn:date> ; sh:minCount 1 .
          <urn:vendor-rule> sh:targetObjectsOf <urn:supplier>, <urn:altSupplier> ;
            sh:path <urn:taxId> ; sh:minCount 1 .
          <urn:amount-rule> sh:targetObjectsOf <urn:amount> ; sh:datatype xsd:integer .
        }
        GRAPH <urn:literal-rules> {
          <urn:literal-rule> sh:targetObjectsOf <urn:amount> ; sh:path <urn:taxId> ; sh:minCount 1 .
        }
      }""")
    scope = ("<urn:live>", "<urn:rules>")
    validation = ("dataset-validate", *scope)
    before = files()
    report = {"conforms": False, "results": [
        {"shape": "<urn:amount-rule>", "focus": '"bad"@en', "path": None,
         "constraint": "datatype", "value": '"bad"@en',
         "expected": "<http://www.w3.org/2001/XMLSchema#integer>"},
        {"shape": "<urn:date-rule>", "focus": "<urn:order>", "path": "<urn:date>",
         "constraint": "minCount", "count": 0, "bound": 1},
        {"shape": "<urn:vendor-rule>", "focus": "<urn:vendor2>", "path": "<urn:taxId>",
         "constraint": "minCount", "count": 0, "bound": 1},
    ]}
    assert json.loads(call(*validation, code=3).stdout) == report
    assert json.loads(call(*validation, "--graph-memory-mib", "1", code=3).stdout) == report
    version = json.loads(call("dataset-list", "--json").stdout)["version"]
    for flags in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call(*validation, *flags, "--timeout-ms", "10000", code=3).stdout) == report
    import fcntl
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for flags in ((), ("--graph-memory-mib", "1")):
            timed_out = call(*validation, "--expect-version", version, *flags, "--timeout-ms", "100", code=1)
            assert not timed_out.stdout and "SHACL validation timed out" in timed_out.stderr
    for flags in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "bad"),
                  ("--timeout-ms", "100", "--timeout-ms", "100")):
        assert not call(*validation, *flags, code=1).stdout
    stale = call(*validation, "--expect-version", "stale-version", "--timeout-ms", "10000", code=4)
    assert not stale.stdout
    assert files() == before
    assert json.loads(call(*validation, "--timeout-ms", "10000", code=3).stdout) == report
    literal = json.loads(call("dataset-validate", "<urn:live>", "<urn:literal-rules>", code=3).stdout)
    assert len(literal["results"]) == 2 and not literal["conforms"]
    assert all(r["constraint"] == "minCount" and r["count"] == 0 for r in literal["results"])
    assert any(r["focus"] == '"bad"@en' for r in literal["results"])
    assert files() == before

    guarded = ("dataset-update", "-", "--validate", *scope)
    call(*guarded, sparql="""DELETE DATA { GRAPH <urn:live> { <urn:order> <urn:amount> "bad"@en } };
        INSERT DATA { GRAPH <urn:live> { <urn:order> <urn:date> "current" .
          <urn:vendor2> <urn:taxId> "current" } }""")
    assert json.loads(call(*validation).stdout) == {"conforms": True, "results": []}

    pinned = files()
    new_target = """INSERT DATA {
      GRAPH <urn:live> { <urn:new> <urn:supplier> <urn:newVendor> ; <urn:date> "today" }
      GRAPH <urn:archive> { <urn:unpublished> <urn:p> <urn:q> }
    }"""
    result = call(*guarded, sparql=new_target, code=3)
    assert not result.stdout
    violation, = json.loads(result.stderr)["results"]
    assert violation["focus"] == "<urn:newVendor>" and violation["constraint"] == "minCount"
    assert files() == pinned
    call(*guarded, sparql=new_target + """; INSERT DATA {
      GRAPH <urn:live> { <urn:newVendor> <urn:taxId> "fixed" }
    }""")
    assert json.loads(call(*validation).stdout) == {"conforms": True, "results": []}

    for selector in ("targetSubjectsOf", "targetObjectsOf"):
        call("dataset-update", "-", sparql=prefix + f"""
          INSERT DATA {{ GRAPH <urn:invalid> {{
            <urn:invalid> sh:{selector} "not a predicate" ; sh:path <urn:p> ; sh:minCount 1
          }} }}
        """)
        failure = call("dataset-validate", "<urn:live>", "<urn:invalid>", code=1)
        assert not failure.stdout and f"sh:{selector} requires an IRI" in failure.stderr
        call("dataset-update", "-", sparql="DROP GRAPH <urn:invalid>")
    # Two hundred thousand distinct edges all point at one focus. The next
    # edge must still hit the scan limit, not hide behind focus deduplication.
    budget_source = root.parent / "relationship-budget.nt"
    with budget_source.open("w") as stream:
        for i in range(200_000):
            stream.write(f"<urn:row:{i}> <urn:budgetEdge> <urn:oneFocus> .\n")
    call("dataset-update", "-", "--load-source", "<urn:local:budget>", budget_source,
         sparql=prefix + """LOAD <urn:local:budget>;
         INSERT DATA {
           <urn:oneFocus> <urn:tag> "valid" .
           GRAPH <urn:budget-rules> {
             <urn:bounded> sh:targetObjectsOf <urn:budgetEdge> ; sh:path <urn:tag> ; sh:minCount 1 .
           }
         }""")
    budget_validation = ("dataset-validate", "DEFAULT", "<urn:budget-rules>")
    assert json.loads(call(*budget_validation).stdout) == {"conforms": True, "results": []}
    call("dataset-update", "-", sparql="INSERT DATA { <urn:overflow> <urn:budgetEdge> <urn:oneFocus> }")
    failure = call(*budget_validation, code=1)
    assert not failure.stdout and "relationship targets exceed" in failure.stderr
    print("SHACL relationship targets preserve RDF focus, graph scope and atomic guarded updates")



def shacl_node_kinds(binary, root):
    prefixes = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, query=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]],
                                input=prefixes + query if query else None,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def snapshot():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    call("dataset-create")
    call("dataset-update", "-", query="""
        INSERT DATA {
          <urn:default> <urn:value> <urn:resource> .
          GRAPH <urn:live> {
            <urn:focus> <urn:value> <urn:resource>, [], "word"@en,
              "not-a-number"^^xsd:integer, "custom"^^<urn:type> .
          }
          GRAPH <urn:archive> { <urn:focus> <urn:value> "archived" . }
        }
    """)
    expected = {
        "BlankNode": {"iri", "lang", "illTyped", "custom"},
        "IRI": {"blank", "lang", "illTyped", "custom"},
        "Literal": {"iri", "blank"},
        "BlankNodeOrIRI": {"lang", "illTyped", "custom"},
        "BlankNodeOrLiteral": {"iri"},
        "IRIOrLiteral": {"blank"},
    }
    direct_values = {"<urn:resource>": "iri", '"word"@en': "lang",
                     '"not-a-number"^^<http://www.w3.org/2001/XMLSchema#integer>': "illTyped",
                     '"custom"^^<urn:type>': "custom"}

    for kind in expected:
        call("dataset-update", "-", query=f"""
          INSERT DATA {{ GRAPH <urn:rules:{kind}> {{
            <urn:node> sh:targetObjectsOf <urn:value> ; sh:nodeKind sh:{kind} .
            <urn:property> sh:targetSubjectsOf <urn:value> ; sh:path <urn:value> ; sh:nodeKind sh:{kind} .
            <urn:empty> sh:targetNode <urn:absent> ; sh:path <urn:value> ; sh:nodeKind sh:{kind} .
          }} }}
        """)
    before = snapshot()
    for kind, wanted in expected.items():
        scope = ("dataset-validate", "<urn:live>", f"<urn:rules:{kind}>")
        report = json.loads(call(*scope, code=3).stdout)
        assert json.loads(call(*scope, "--graph-memory-mib", "1", code=3).stdout) == report
        assert not report["conforms"] and len(report["results"]) == 2 * len(wanted)
        seen = {"<urn:node>": set(), "<urn:property>": set()}
        for row in report["results"]:
            assert row["constraint"] == "nodeKind"
            assert row["expected"] == f"<http://www.w3.org/ns/shacl#{kind}>"
            if row["shape"] == "<urn:node>":
                assert row["focus"] == row["value"] and row["path"] is None
            else:
                assert row["focus"] == "<urn:focus>" and row["path"] == "<urn:value>"
            value = row["value"]
            seen[row["shape"]].add("blank" if value.startswith("_:") else direct_values[value])
        assert all(results == wanted for results in seen.values()), seen
    assert snapshot() == before
    assert json.loads(call("dataset-validate", "DEFAULT", "<urn:rules:IRI>").stdout)["conforms"]
    assert json.loads(call("dataset-validate", "<urn:archive>", "<urn:rules:Literal>").stdout)["conforms"]

    guard_scope = ("<urn:live>", "<urn:guard>")
    call("dataset-update", "-", query="""
      INSERT DATA { GRAPH <urn:guard> {
        <urn:rule> sh:targetNode <urn:new> ; sh:path <urn:value> ;
          sh:nodeKind sh:Literal ; sh:datatype xsd:integer ; sh:minCount 1 .
      } }
    """)
    guard = ("dataset-update", "-", "--validate", *guard_scope)
    pending = """INSERT DATA {
        GRAPH <urn:live> { <urn:new> <urn:value> <urn:incorrect> }
        GRAPH <urn:archive> { <urn:pending> <urn:value> "same transaction" }
    }"""
    before = snapshot()
    failure = call(*guard, query=pending, code=3)
    assert not failure.stdout
    report = json.loads(failure.stderr)
    assert not report["conforms"] and {r["constraint"] for r in report["results"]} == {"datatype", "nodeKind"}
    assert all(r["value"] == "<urn:incorrect>" for r in report["results"])
    assert snapshot() == before
    call(*guard, query=pending + """;
      DELETE DATA { GRAPH <urn:live> { <urn:new> <urn:value> <urn:incorrect> } };
      INSERT DATA { GRAPH <urn:live> { <urn:new> <urn:value> 42 } }
    """)
    assert json.loads(call("dataset-validate", *guard_scope).stdout) == {"conforms": True, "results": []}

    for index, invalid in enumerate(('sh:IRI, sh:Literal', '<urn:IRI>', '"IRI"', '[]')):
        name = f"<urn:malformed:{index}>"
        call("dataset-update", "-", query=f"""INSERT DATA {{ GRAPH {name} {{
          <urn:bad> sh:targetNode <urn:new> ; sh:nodeKind {invalid} .
        }} }}""")
        before = snapshot()
        failure = call("dataset-validate", "<urn:live>", name, code=1)
        assert not failure.stdout and "sh:nodeKind requires one" in failure.stderr
        assert snapshot() == before
    print("SHACL node kinds distinguish all six variants and preserve atomic guarded writes")



def shacl_allowlists(binary, root):
    prefixes = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
                "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> "
                "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, query=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]],
                                input=prefixes + query if query else None,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def snapshot():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    call("dataset-create")
    call("dataset-update", "-", query="""
      INSERT DATA {
        GRAPH <urn:data> {
          <urn:order> <urn:status> <urn:ready>, "open"@EN, "text"^^xsd:string, "04"^^xsd:byte,
            "4"^^xsd:byte, 4, "open"@fr, "bad", [] .
          <urn:other> <urn:empty> "must fail empty list" .
          <urn:head> rdf:first <urn:wrong> .
        }
        GRAPH <urn:archive> { <urn:order> <urn:status> <urn:outside> }
        GRAPH <urn:rules> {
          <urn:state> sh:targetNode <urn:order> ; sh:path <urn:status> ; sh:in <urn:head> .
          <urn:focus> sh:targetObjectsOf <urn:status> ; sh:in <urn:head> .
          <urn:empty> sh:targetNode <urn:other> ; sh:path <urn:empty> ; sh:in rdf:nil .
          <urn:absent> sh:targetNode <urn:absent> ; sh:path <urn:status> ; sh:in rdf:nil .
          <urn:head> rdf:first <urn:ready> ; rdf:rest <urn:tail> .
          <urn:tail> rdf:first "open"@en ; rdf:rest ( "text" "04"^^xsd:byte "text" ) .
        }
      }""")
    before = snapshot()
    scope = ("<urn:data>", "<urn:rules>")
    report = json.loads(call("dataset-validate", *scope, code=3).stdout)
    assert json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "1", code=3).stdout) == report
    assert not report["conforms"] and len(report["results"]) == 11
    bad = {'"4"^^<http://www.w3.org/2001/XMLSchema#byte>',
           '"4"^^<http://www.w3.org/2001/XMLSchema#integer>', '"open"@fr', '"bad"', "blank"}
    seen = {"<urn:state>": set(), "<urn:focus>": set()}
    for row in report["results"]:
        assert row["constraint"] == "in"
        if row["shape"] == "<urn:empty>":
            assert row["expected"].endswith("#nil>") and row["value"] == '"must fail empty list"'
            continue
        assert row["expected"] == "<urn:head>"
        assert (row["focus"], row["path"]) == (
            (row["value"], None) if row["shape"] == "<urn:focus>" else ("<urn:order>", "<urn:status>"))
        seen[row["shape"]].add("blank" if row["value"].startswith("_:") else row["value"])
    assert all(values == bad for values in seen.values()) and snapshot() == before, seen
    assert json.loads(call("dataset-validate", "DEFAULT", "<urn:rules>").stdout)["conforms"]

    call("dataset-update", "-", query="""
      INSERT DATA { GRAPH <urn:guard> {
        <urn:rule> sh:targetNode <urn:new> ; sh:path <urn:status> ; sh:in ("open" "closed") ; sh:minCount 1 .
      } }
    """)
    guard = ("dataset-update", "-", "--validate", "<urn:data>", "<urn:guard>")
    initial = snapshot()
    attempted = """INSERT DATA {
        GRAPH <urn:data> { <urn:new> <urn:status> "mystery" }
        GRAPH <urn:archive> { <urn:pending> <urn:status> "should not partially write" }
    }"""
    violation = call(*guard, query=attempted, code=3)
    result, = json.loads(violation.stderr)["results"]
    assert result["value"] == '"mystery"' and result["constraint"] == "in"
    assert result["expected"].startswith("_:") and not violation.stdout and snapshot() == initial
    call(*guard, query=attempted + """;
        DELETE DATA { GRAPH <urn:data> { <urn:new> <urn:status> "mystery" } };
        INSERT DATA { GRAPH <urn:data> { <urn:new> <urn:status> "open" } }
    """)
    assert json.loads(call("dataset-validate", "<urn:data>", "<urn:guard>").stdout)["conforms"]

    invalid = [
        ('"not a head"', "", "requires one RDF list"),
        ("<urn:h>, rdf:nil", "<urn:h> rdf:first 4 ; rdf:rest rdf:nil .", "requires one RDF list"),
        ("<urn:h>", "<urn:h> rdf:first 4 ; rdf:rest <urn:h> .", "cannot contain a cycle"),
        ("<urn:h>", "<urn:h> rdf:first 4 .", "require rdf:first and rdf:rest"),
        ("<urn:h>", "<urn:h> rdf:first 4 ; rdf:rest <urn:missing> .", "require rdf:first and rdf:rest"),
        ("<urn:h>", '<urn:h> rdf:first 4 ; rdf:rest "nil" .', "rdf:rest must refer"),
        ("<urn:h>", "<urn:h> rdf:first 4, 5 ; rdf:rest rdf:nil .", "require single"),
        ("rdf:nil", "rdf:nil rdf:first 4 .", "rdf:nil cannot have"),
        ("([])", "", "members must be IRIs or literals"),
        ("rdf:nil", "<urn:orphan> rdf:first 4 ; rdf:rest rdf:nil .", "must belong to a sh:in or sh:languageIn rule"),
    ]
    for i, (head, body, message) in enumerate(invalid):
        graph = f"<urn:malformed:{i}>"
        call("dataset-update", "-", query=f"""INSERT DATA {{ GRAPH {graph} {{
            <urn:bad> sh:targetNode <urn:noTarget> ; sh:in {head} . {body}
        }} }}""")
        before = snapshot()
        failure = call("dataset-validate", "<urn:data>", graph, code=1)
        assert not failure.stdout and message in failure.stderr
        assert snapshot() == before
    # 64 distinct heads with one shared 255-cell tail consume exactly
    # 16,384 visits. Reusing a compiled head adds no more traversal.
    bounded = []
    for i in range(255):
        rest = f"<urn:cell:{i + 1}>" if i + 1 < 255 else "rdf:nil"
        bounded.append(f"<urn:cell:{i}> rdf:first <urn:ready> ; rdf:rest {rest} .")
    for i in range(64):
        bounded.append(f"<urn:head:{i}> rdf:first <urn:ready> ; rdf:rest <urn:cell:0> .")
        bounded.append(f"<urn:rule:{i}> sh:targetNode <urn:ready> ; sh:in <urn:head:{i}> .")
    bounded.append("<urn:reuse> sh:targetNode <urn:ready> ; sh:in <urn:head:0> .")
    call("dataset-update", "-", query="INSERT DATA { GRAPH <urn:list-budget> { " + " ".join(bounded) + " } }")
    budget_scope = ("dataset-validate", "<urn:data>", "<urn:list-budget>")
    assert json.loads(call(*budget_scope).stdout)["conforms"]
    call("dataset-update", "-", query="""
      INSERT DATA { GRAPH <urn:list-budget> {
        <urn:extra> rdf:first <urn:ready> ; rdf:rest rdf:nil .
        <urn:extra-rule> sh:targetNode <urn:ready> ; sh:in <urn:extra> .
      } }
    """)
    error = call(*budget_scope, code=1)
    assert not error.stdout and "list traversal exceeds" in error.stderr
    print("SHACL allowlists use exact RDF identity and reject malformed lists and invalid transactions")


def export_one_graph(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code:
            assert not result.stdout, (args, result.stdout)
        return result

    def version():
        return json.loads(call("dataset-list", "--json").stdout)["version"]

    iri = "https://example.test/export%2F+&x#北京"
    name = f"<{iri}>"
    default = '<urn:default> <urn:p> "default" .\n'
    base = '<urn:named> <urn:p> "保存"@zh .\n'
    tail = '<urn:wal> <urn:p> "001"^^<http://www.w3.org/2001/XMLSchema#integer> .\n'
    call("dataset-create")
    call("dataset-update", "-", sparql=f"INSERT DATA {{ {default} }}")
    call("dataset-checkpoint")
    call("dataset-vacuum")
    default_path, = root.glob("graph-*.tb")
    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {name} {{ {base} }} }}")
    named_path, = set(root.glob("graph-*.tb")) - {default_path}
    call("dataset-update", "-", sparql=f"CREATE GRAPH <urn:empty>; INSERT DATA {{ GRAPH {name} {{ {tail} }} }}")
    first = version()
    graph_args = ("dataset-export", "turtle", "--graph", iri)
    assert set(call(*graph_args).stdout.splitlines()) == set((base + tail).splitlines())
    assert not call("dataset-export", "turtle", "--graph", "urn:empty", "--expect-version", first).stdout

    first_head = (root / "HEAD").read_bytes()
    for mode in ((), ("--graph-memory-mib", "1")):
        assert set(call(*graph_args, "--expect-version", first, *mode).stdout.splitlines()) == set((base + tail).splitlines())
        assert call("dataset-export", "turtle", "--expect-version", first, "--graph", "DEFAULT", *mode).stdout == default
        call("dataset-export", "turtle", "--graph", "urn:missing", "--expect-version", first, *mode, code=1)
    assert (root / "HEAD").read_bytes() == first_head

    # The named scoped export may read the committed WAL, but it must not
    # need an unrelated graph's base. The unscoped format remains unchanged.
    temporarily_hidden = default_path.with_suffix(".hidden")
    default_path.rename(temporarily_hidden)
    try:
        for mode in ((), ("--graph-memory-mib", "1")):
            assert set(call(*graph_args, "--expect-version", first, *mode).stdout.splitlines()) == set((base + tail).splitlines())
        call("dataset-export", "trig", code=1)
    finally:
        temporarily_hidden.rename(default_path)

    new_value = '<urn:later> <urn:p> "later" .\n'
    call("dataset-update", "-", sparql=f"INSERT DATA {{ {new_value} }}")
    second = version()
    assert second != first
    temporarily_hidden = named_path.with_suffix(".hidden")
    named_path.rename(temporarily_hidden)
    try:
        for mode in ((), ("--graph-memory-mib", "1")):
            error = call(*graph_args, "--expect-version", first, *mode, code=4)
            assert "choose a current version for export" in error.stderr
            call(*graph_args, "--expect-version", second, *mode, code=1)
            assert set(call("dataset-export", "turtle", "--graph", "DEFAULT", "--expect-version",
                            second, *mode).stdout.splitlines()) == set((default + new_value).splitlines())
    finally:
        temporarily_hidden.rename(named_path)

    for args in (("turtle", "--expect-version", second),
                 ("trig", "--graph", iri, "--expect-version", second),
                 ("turtle", "--graph", "DEFAULT", "--graph", iri),
                 ("turtle", "--graph", iri, "--expect-version", second, "--expect-version", first),
                 ("turtle", "--graph", iri, "--expect-version", ""),
                 ("turtle", "--graph", name, "--expect-version", second)):
        call("dataset-export", *args, code=1)
    assert set(call(*graph_args, "--expect-version", second).stdout.splitlines()) == set((base + tail).splitlines())
    assert version() == second
    print("Single-graph Turtle export checks a pinned catalog before emitting RDF")


def versioned_whole_dataset_export(binary, root):
    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=body,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout, result.stdout
        return result.stdout

    call("dataset-create")
    default, = root.glob("graph-*.tb")
    call("dataset-update", "-", body="""CREATE GRAPH <urn:empty>;
        INSERT DATA { _:b <urn:p> "default" . GRAPH <urn:portable> {
            _:b <urn:p> "shared" . <urn:dataset-export> <urn:p> "before" }}""")
    first = json.loads(call("dataset-list", "--json"))["version"]
    for mode in ((), ("--graph-memory-mib", "1")):
        for format in ("nquads", "trig"):
            plain = call("dataset-export", format, *mode)
            assert call("dataset-export", format, "--expect-version", first, *mode) == plain
            assert '"default"' in plain and '"before"' in plain and "<urn:portable>" in plain
            if format == "trig":
                assert "<urn:empty> {" in plain

    call("dataset-update", "-", body='INSERT DATA { GRAPH <urn:portable> { <urn:new> <urn:p> "later" } }')
    second = json.loads(call("dataset-list", "--json"))["version"]
    head = (root / "HEAD").read_bytes()
    output = root.parent / "transfer.rdf"
    output.write_text("prior good export\n")
    saved = output.read_bytes()
    def no_staging():
        assert not list(root.parent.glob(".triplebit-export-*"))
    moved = default.with_suffix(".held")
    default.rename(moved)
    try:
        for format in ("nquads", "trig"):
            for mode in ((), ("--graph-memory-mib", "1")):
                call("dataset-export", format, "--expect-version", first, *mode, code=4)
                call("dataset-export", format, "--expect-version", second, *mode, code=1)
                call("dataset-export", format, "--expect-version", first, *mode,
                     "--output", output, code=4)
                assert output.read_bytes() == saved
                call("dataset-export", format, "--expect-version", second, *mode,
                     "--output", output, code=1)
                assert output.read_bytes() == saved
                no_staging()
    finally:
        moved.rename(default)
    assert (root / "HEAD").read_bytes() == head
    for mode in ((), ("--graph-memory-mib", "1")):
        for format in ("nquads", "trig"):
            latest = call("dataset-export", format, "--expect-version", second, *mode)
            assert latest == call("dataset-export", format, *mode) and '"later"' in latest
            assert not call("dataset-export", format, "--expect-version", second, *mode, "--output", output)
            assert output.read_text() == latest
            no_staging()
    call("dataset-export", "trig", "--expect-version", "", code=1)
    call("dataset-export", "nquads", "--expect-version", first, "--expect-version", second, code=1)
    clean = output.read_bytes()
    linked = root.parent / "linked.rdf"
    linked.symlink_to(output)
    call("dataset-export", "trig", "--output", linked, code=1)
    call("dataset-export", "trig", "--output", root.parent, code=1)
    call("dataset-export", "trig", "--output", root / "HEAD", code=1)
    call("dataset-export", "trig", "--output", output, "--output", linked, code=1)
    assert (root / "HEAD").read_bytes() == head and output.read_bytes() == clean and linked.is_symlink()
    import resource
    import signal
    def limit_file_size():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (32, 32))
    limited = subprocess.run([binary, "dataset-export", root, "trig", "--output", output],
                             capture_output=True, timeout=30, preexec_fn=limit_file_size)
    assert limited.returncode == 1 and b"output write failed" in limited.stderr, limited
    assert output.read_bytes() == clean and not limited.stdout
    no_staging()
    turtle_args = ("turtle", "--graph", "urn:portable", "--expect-version", second)
    text = call("dataset-export", *turtle_args)
    assert text and not call("dataset-export", *turtle_args, "--output", output)
    assert output.read_text() == text
    no_staging()
    print("Atomic dataset export preserves previous output on stale versions, snapshot failure, and write failure")
    print("Whole-dataset N-Quads and TriG exports use the reviewed catalog or emit no RDF")


def sequential_whole_export(binary, root):
    import resource

    def capped_files():
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))

    def call(*args, body=None, code=0, capped=False):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=body,
                                text=True, capture_output=True, timeout=30,
                                preexec_fn=capped_files if capped else None)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout, result.stdout
        return result.stdout

    call("dataset-create")
    default, = root.glob("graph-*.tb")
    graphs = "".join(f'GRAPH <urn:g{i:03}> {{ _:shared <urn:p> "{i}" }} ' for i in range(96))
    call("dataset-update", "-", body=f'CREATE GRAPH <urn:empty>; INSERT DATA {{ _:shared <urn:p> "default" . {graphs} }}')
    current = json.loads(call("dataset-list", "--json"))["version"]
    path = root.parent / "transfer.trig"
    expected = ("--expect-version", current, "--graph-memory-mib", "1")
    seq = ("--sequential-graphs", *expected, "--output", path)
    # Uncapped reference and descriptor-starved export must preserve shared
    # blank identities and TriG empty graph registration byte-for-byte.
    for fmt in ("nquads", "trig"):
        control = call("dataset-export", fmt, *expected)
        assert not call("dataset-export", fmt, *seq, capped=True)
        assert path.read_text() == control
        assert control.count("<urn:p>") == 97
        if fmt == "trig":
            assert "<urn:empty> {\n}" in control
    if sys.platform.startswith("linux"):
        call("dataset-export", "trig", *expected, "--output", path, capped=True, code=1)
    old_file = path.read_bytes()
    call("dataset-update", "-", body='INSERT DATA { <urn:new> <urn:p> "new" }')
    latest = json.loads(call("dataset-list", "--json"))["version"]
    call("dataset-export", "trig", *seq, code=4)
    latest_seq = ("--sequential-graphs", "--expect-version", latest,
                  "--graph-memory-mib", "1", "--output", path)
    named = next(p for p in root.glob("graph-*.tb") if p != default)
    held = named.with_suffix(".held")
    named.rename(held)
    try:
        call("dataset-export", "trig", *latest_seq, code=1)
        assert path.read_bytes() == old_file
        assert not list(root.parent.glob(".triplebit-export-*"))
    finally:
        held.rename(named)
    for bad in (("trig", "--sequential-graphs", *expected),
                ("turtle", *latest_seq), ("trig", *latest_seq, "--sequential-graphs")):
        call("dataset-export", *bad, code=1)
    assert path.read_bytes() == old_file
    import fcntl
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        stopped = subprocess.run([binary, "dataset-export", root, "trig", *latest_seq,
                                  "--timeout-ms", "100"], capture_output=True, text=True, timeout=10)
        assert stopped.returncode == 1 and not stopped.stdout and "timed out" in stopped.stderr, stopped
        assert path.read_bytes() == old_file and not list(root.parent.glob(".triplebit-export-*"))
    call("dataset-export", "trig", *expected, "--output", path, "--timeout-ms", "100", code=1)
    assert path.read_bytes() == old_file
    no_limit = call("dataset-export", "trig", "--expect-version", latest)
    assert not call("dataset-export", "trig", *latest_seq, "--timeout-ms", "10000")
    assert path.read_text() == no_limit
    print("Sequential export deadline leaves an earlier file intact behind a busy reader pin")
    print("Sequential disk export preserves one pinned dataset under a 32-descriptor limit")


def full_checkpoint_yield(binary, root):
    import fcntl
    def call(*args, data=None, code=0):
        r = subprocess.run([binary, args[0], root, *args[1:]], input=data, text=True,
                           capture_output=True, timeout=20)
        assert r.returncode == code, (args, r.returncode, r.stderr)
        return r.stdout

    call("dataset-create")
    call("dataset-update", "-", data="CREATE GRAPH <urn:g>")
    stale = json.loads(call("dataset-list", "--json"))["version"]
    call("dataset-update", "-", data="""INSERT DATA {
      <urn:s> <urn:p> "default" . GRAPH <urn:g> { <urn:s> <urn:p> "named" }
    }""")
    pin = json.loads(call("dataset-list", "--json"))["version"]
    raw = (root / "HEAD").read_bytes()
    rdf = call("dataset-export", "trig")
    counts = json.loads(call("dataset-info", "--expect-version", pin))["graphs"]
    assert len(counts) == 2 and all(g["wal_segments"] == 1 for g in counts)
    file_set = sorted(p.name for p in root.iterdir())
    options = ("dataset-checkpoint", "--yield-to-writes", "--memory-mib", "1", "--timing")
    with (root / "WRITERS").open("rb") as gate:
        fcntl.flock(gate, fcntl.LOCK_SH)
        for scope in ((), ("--graph", "<urn:g>")):
            report = json.loads(call(*options, *scope, "--expect-version", pin, code=75))
            assert report["deferred"] and report["compacted_graphs"] == 0
            assert len(report["attempts"]) == 1 and not report["attempts"][0]["locked_rebuild"]
            assert not call(*options, *scope, "--expect-version", stale, code=4)
            assert raw == (root / "HEAD").read_bytes() and file_set == sorted(p.name for p in root.iterdir())
    report = json.loads(call(*options, "--graph", "<urn:g>", "--expect-version", pin))
    assert not report["deferred"] and report["compacted_graphs"] == 1
    report = json.loads(call(*options))
    assert not report["deferred"] and report["compacted_graphs"] == 1 and call("dataset-export", "trig") == rdf
    assert json.loads(call(*options))["compacted_graphs"] == 0
    assert not call(*options, "--no-locked-rebuild", code=1)
    print("Full checkpoint yields to a writer without publishing and resumes after admission clears")


def checkpoint_by_wal_depth(binary, root):
    import fcntl
    import os

    def call(*args, data=None, code=0, timeout=20):
        r = subprocess.run([binary, args[0], root, *args[1:]], input=data, text=True,
                           capture_output=True, timeout=timeout)
        assert r.returncode == code, (args, r.returncode, r.stderr)
        return r.stdout

    def report():
        return json.loads(call("dataset-info", "--with-version"))

    def depths():
        return {g["graph"]: g["wal_segments"] for g in report()["graphs"]}

    call("dataset-create")
    call("dataset-update", "-", data="CREATE GRAPH <urn:hot>; CREATE GRAPH <urn:empty>")
    stale = report()["version"]
    call("dataset-update", "-", data='INSERT DATA { <urn:default> <urn:p> "one" }')
    for n in range(3):
        call("dataset-update", "-", data=f'INSERT DATA {{ GRAPH <urn:hot> {{ <urn:hot:{n}> <urn:p> "{n}" }} }}')
    prior = (root / "HEAD").read_bytes()
    pin = report()["version"]
    base_files = {p.name for p in root.glob("graph-*.tb")}
    rdf = call("dataset-export", "nquads")
    assert depths() == {None: 1, "urn:empty": 0, "urn:hot": 3}

    threshold = ("--min-wal-segments", "3")
    for flags in (("--min-wal-segments", "0"), ("--min-wal-segments", "-1"),
                  (*threshold, *threshold), ("--wal-only", "--min-wal-segments", "1"),
                  (*threshold, "--graph", "<urn:missing>")):
        assert not call("dataset-checkpoint", *flags, code=1)
    assert not call("dataset-checkpoint", *threshold, "--graph", "DEFAULT", "--expect-version", stale, code=4)
    assert call("dataset-checkpoint", *threshold, "--graph", "DEFAULT", "--expect-version", pin) == "checkpointed\t0 graphs\n"
    assert call("dataset-checkpoint", "--min-wal-segments", "4") == "checkpointed\t0 graphs\n"
    components = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    directory_fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        for scope, staged in (((), 1), (("--graph", "DEFAULT"), 0)):
            stats = json.loads(call("dataset-checkpoint", *threshold, *scope, "--timing",
                                    "--yield-to-writes", "--expect-version", pin, code=75, timeout=3))
            assert stats["deferred"] and stats["compacted_graphs"] == 0
            attempt, = stats["attempts"]
            assert not attempt["locked_rebuild"] and attempt["writer_hold_ns"] == 0
            assert attempt["staged_graphs"] == staged
        assert not call("dataset-checkpoint", *threshold, "--yield-to-writes",
                        "--expect-version", stale, code=4, timeout=3)
    finally:
        os.close(directory_fd)
    assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == components
    with (root / "WRITERS").open("rb") as gate:
        fcntl.flock(gate, fcntl.LOCK_SH)
        stats = json.loads(call("dataset-checkpoint", *threshold, "--timing", "--yield-to-writes", code=75))
        assert stats["deferred"] and stats["compacted_graphs"] == 0
        assert len(stats["attempts"]) == 1 and stats["attempts"][0]["staged_graphs"] == 1
    assert (root / "HEAD").read_bytes() == prior
    assert {p.name for p in root.glob("graph-*.tb")} == base_files

    stats = json.loads(call("dataset-checkpoint", *threshold, "--memory-mib", "1", "--timing",
                            "--yield-to-writes", "--expect-version", pin))
    assert not stats["deferred"] and stats["compacted_graphs"] == 1
    assert len({p.name for p in root.glob("graph-*.tb")} - base_files) == 1
    assert depths() == {None: 1, "urn:empty": 0, "urn:hot": 0}
    assert call("dataset-export", "nquads") == rdf
    assert call("dataset-verify") == "verified\t3 graphs\n"
    assert call("dataset-checkpoint") == "checkpointed\t1 graphs\n"
    assert depths() == {None: 0, "urn:empty": 0, "urn:hot": 0}
    assert call("dataset-export", "nquads") == rdf
    print("WAL-depth checkpoint skips shallow graphs and preserves exact reopened RDF")


def checkpoint_plan_without_graph_payloads(binary, root):
    import fcntl
    import os

    def call(*args, data=None, code=0):
        r = subprocess.run([binary, args[0], root, *args[1:]], input=data, text=True,
                           capture_output=True, timeout=10)
        assert r.returncode == code, (args, r.returncode, r.stderr)
        if code:
            assert not r.stdout
        return r.stdout

    call("dataset-create")
    call("dataset-update", "-", data="CREATE GRAPH <urn:hot>; CREATE GRAPH <urn:empty>")
    call("dataset-update", "-", data='INSERT DATA { <urn:default> <urn:p> "one" }')
    for n in range(2):
        call("dataset-update", "-", data=f'INSERT DATA {{ GRAPH <urn:hot> {{ <urn:{n}> <urn:p> "{n}" }} }}')
    pin = json.loads(call("dataset-list", "--json"))["version"]
    head = (root / "HEAD").read_bytes()
    plan = ("dataset-checkpoint", "--dry-run", "--min-wal-segments", "2")
    report = {"scope": "checkpoint_plan", "version": pin, "min_wal_segments": 2,
              "eligible_graphs": [{"graph": "urn:hot", "wal_segments": 2}], "skipped_graphs": 2}
    assert json.loads(call(*plan, "--expect-version", pin)) == report
    assert json.loads(call(*plan, "--graph", "DEFAULT")) == {**report, "eligible_graphs": [], "skipped_graphs": 1}
    assert json.loads(call(*plan, "--graph", "<urn:hot>")) == {**report, "skipped_graphs": 0}
    for flags in (("--graph", "<urn:missing>"), ("--timing",), ("--memory-mib", "1"), ("--progress",),
                  ("--yield-to-writes",), ("--no-locked-rebuild",), ("--dry-run",)):
        call(*plan, *flags, code=1)
    call("dataset-checkpoint", "--wal-only", "--dry-run", "--memory-mib", "1", code=1)

    components = sorted([*root.glob("graph-*.tb"), *root.glob("delta-*.txn")])
    assert components
    for path in components:
        path.rename(path.with_suffix(path.suffix + ".held"))
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        moved = sorted(p.name for p in root.iterdir())
        assert json.loads(call(*plan, "--expect-version", pin)) == report
        assert (root / "HEAD").read_bytes() == head
        assert sorted(p.name for p in root.iterdir()) == moved
    finally:
        os.close(fd)
        for path in components:
            path.with_suffix(path.suffix + ".held").rename(path)

    rdf = call("dataset-export", "nquads")
    assert call("dataset-checkpoint", "--min-wal-segments", "2", "--expect-version", pin) == "checkpointed\t1 graphs\n"
    call(*plan, "--expect-version", pin, code=4)
    call("dataset-checkpoint", "--min-wal-segments", "2", "--expect-version", pin, code=4)
    assert json.loads(call(*plan))["eligible_graphs"] == []
    assert call("dataset-export", "nquads") == rdf
    print("Checkpoint preview pins one catalog without opening graph components or publishing")


def saturated_maintenance_progress(binary, root):
    import os

    def cli(*args, data=None):
        return subprocess.run([binary, args[0], root, *args[1:]], input=data,
                              text=True, capture_output=True, check=True, timeout=20).stdout

    cli("dataset-create")
    cli("dataset-update", "-", data='INSERT DATA { <urn:s> <urn:p> "saved" }')
    initial = cli("dataset-export", "trig")
    head = (root / "HEAD").read_bytes()
    def undrained(command, expected):
        reader, writer = os.pipe()
        running = None
        try:
            os.set_blocking(writer, False)
            while True:
                try:
                    os.write(writer, b"x" * 512)
                except BlockingIOError:
                    break
            os.set_blocking(writer, True)
            running = subprocess.Popen([binary, command, root, "--progress"],
                                       stdout=subprocess.PIPE, stderr=writer)
            out, _ = running.communicate(timeout=10)
            assert running.returncode == 0 and out.startswith(expected), (running.returncode, out)
            assert os.get_blocking(writer), "progress must restore inherited pipe flags"
        finally:
            if running is not None and running.poll() is None:
                running.kill()
                running.wait()
            os.close(writer)
            os.close(reader)

    undrained("dataset-checkpoint", b"checkpointed\t1 graphs")
    assert (root / "HEAD").read_bytes() != head and cli("dataset-export", "trig") == initial
    undrained("dataset-vacuum", b"removed\t")
    assert cli("dataset-export", "trig") == initial and "verified" in cli("dataset-verify")
    print("Checkpoint and vacuum finish while optional progress pipes remain full")


def dataset_copy_progress(binary, root):
    import os
    import shutil

    source, archive, restored = (root / n for n in ("source", "archive", "restored"))
    root.mkdir()

    def run(*args, body=None, code=0):
        out = subprocess.run([binary, *args], input=body, text=True, capture_output=True, timeout=20)
        assert out.returncode == code, (args, out.returncode, out.stderr)
        return out

    def expected_trace(operation):
        return [dict(operation=operation, phase=phase, copied_graphs=copied, total_graphs=2)
                for phase, copied in (("started", 0), ("graph_copied", 1), ("graph_copied", 2),
                                      ("publishing", 2), ("complete", 2))]

    run("dataset-create", source)
    stale = json.loads(run("dataset-list", source, "--json").stdout)["version"]
    run("dataset-update", source, "-", body="INSERT DATA { <urn:d> <urn:p> <urn:o> . "
        "GRAPH <urn:n> { <urn:s> <urn:p> <urn:o> } }")
    head = (source / "HEAD").read_bytes()
    rdf = run("dataset-export", source, "nquads").stdout
    pinned = json.loads(run("dataset-list", source, "--json").stdout)["version"]
    backup = run("dataset-backup", source, archive, "--expect-version", pinned, "--with-archive-id", "--progress")
    assert [json.loads(line) for line in backup.stderr.splitlines()] == expected_trace("backup")
    receipt = json.loads(backup.stdout)
    assert receipt["source_version"] == pinned and receipt["graphs"] == 2
    legacy = run("dataset-backup", source, root / "version-only", "--with-version", "--progress")
    assert json.loads(legacy.stdout) == {"status": "backed_up", "source_version": pinned, "graphs": 2}
    assert [json.loads(line) for line in legacy.stderr.splitlines()] == expected_trace("backup")
    for operation, input_path in (("dataset-backup", source), ("dataset-restore", archive)):
        for opts in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "1", "--timeout-ms", "2")):
            assert not run(operation, input_path, root / "bad-budget", *opts, code=1).stdout
            assert not (root / "bad-budget").exists()
    attempt = run("dataset-backup", source, root / "stale", "--expect-version", stale, "--progress", code=4)
    assert not attempt.stdout and not attempt.stderr.startswith("{") and not (root / "stale").exists()
    assert not run("dataset-backup", source, root / "duplicate", "--progress", "--progress", code=1).stdout
    assert not (root / "duplicate").exists()

    restore = run("dataset-restore", archive, restored, "--expect-archive-id", receipt["archive_id"],
                  "--with-receipt", "--progress", "--timeout-ms", "5000")
    assert [json.loads(line) for line in restore.stderr.splitlines()] == expected_trace("restore")
    assert json.loads(restore.stdout)["archive_id"] == receipt["archive_id"]
    assert run("dataset-export", restored, "nquads").stdout == rdf

    pipe_r, pipe_w = os.pipe()
    os.close(pipe_r)
    silent = root / "closed-observer"
    try:
        answer = subprocess.run([binary, "dataset-backup", source, silent, "--progress"],
                                stdout=subprocess.PIPE, stderr=pipe_w, timeout=10)
        assert answer.returncode == 0 and not answer.stdout
    finally:
        os.close(pipe_w)
    assert run("dataset-backup-verify", silent).stdout == "verified\t2 graphs\n"

    damaged = root / "damaged"
    shutil.copytree(archive, damaged)
    with next(damaged.glob("graph-*.tb")).open("ab") as out:
        out.write(b"corrupt")
    invalid = run("dataset-restore", damaged, root / "never-published", "--progress", "--with-receipt", code=1)
    events = [json.loads(line) for line in invalid.stderr.splitlines() if line.startswith("{")]
    assert events and all(e["phase"] not in ("publishing", "complete") for e in events)
    assert not invalid.stdout and not (root / "never-published").exists()
    assert not list(root.glob(".triplebit-copy-*")) and (source / "HEAD").read_bytes() == head
    print("Backup and restore progress remains advisory and completes only after durable publication")


def managed_query_open_deadline(binary, root):
    import fcntl

    def call(*args, sparql=None, code=0):
        r = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                           text=True, capture_output=True, timeout=10)
        assert r.returncode == code, (args, r.returncode, r.stderr)
        return r

    call("dataset-create")
    call("dataset-update", "-", sparql='INSERT DATA { <urn:s> <urn:p> <urn:o> }')
    version = json.loads(call("dataset-list", "--json").stdout)["version"]
    target = root.parent / "prior-query-result.json"
    target.write_bytes(b"previous verified results\n")
    query = "ASK { <urn:s> <urn:p> <urn:o> }"
    for memory in ((), ("--graph-memory-mib", "1")):
        base = ("-", *memory, "--expect-version", version)
        with (root / "READERS").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for command, scope in (("dataset-query", ()), ("dataset-query", ("--graph", "DEFAULT")),
                                   ("dataset-profile", ()), ("dataset-profile", ("--graph", "DEFAULT"))):
                flags = (*base, *scope, "--timeout-ms", "100")
                if command == "dataset-query":
                    flags += ("--output", target, "--format", "json")
                result = call(command, *flags, sparql=query, code=1)
                assert "query timed out" in result.stderr and not result.stdout
                assert "dataset_open_elapsed_ns=" not in result.stderr
                assert "query_parse_elapsed_ns=" not in result.stderr
                assert target.read_bytes() == b"previous verified results\n"
                assert not list(root.parent.glob(".triplebit-export-*"))
        for scope in ((), ("--graph", "DEFAULT")):
            result = call("dataset-query", *base, *scope, "--timeout-ms", "5000", sparql=query)
            assert result.stdout == "true\n" and "dataset_open_elapsed_ns=" not in result.stderr
            profile = call("dataset-profile", *base, *scope, "--timeout-ms", "5000", sparql=query)
            assert profile.stdout == result.stdout
            for label in ("dataset_open_elapsed_ns", "query_parse_elapsed_ns", "query_elapsed_ns"):
                assert len(re.findall(r"^" + label + r"=[0-9]+$", profile.stderr, re.MULTILINE)) == 1, profile.stderr
    print("Managed eager and disk query/profile deadlines cover reader admission before result publication")


def info_one_graph(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code:
            assert not result.stdout, (args, result.stdout)
        return result.stdout if not code else result.stderr

    def files():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    def version():
        return json.loads(call("dataset-list", "--json"))["version"]

    def report(token, iri, count, segments):
        return {"scope": "single_graph", "version": token, "graph": iri,
                "triples": count, "wal_segments": segments}

    iri = "https://example.test/count%2F+&x#北京"
    name = f"<{iri}>"
    args = ("dataset-info", "--graph", name)
    call("dataset-create")
    default, = root.glob("graph-*.tb")
    call("dataset-update", "-", sparql=f"CREATE GRAPH {name}")
    selected, = set(root.glob("graph-*.tb")) - {default}
    call("dataset-update", "-", sparql=f"""
        CREATE GRAPH <urn:empty>;
        INSERT DATA {{
          <urn:default> <urn:p> <urn:q> .
          GRAPH {name} {{ <urn:a> <urn:p> <urn:b> . <urn:c> <urn:p> "值"@zh }}
        }}""")
    call("dataset-update", "-", sparql=f"DELETE DATA {{ GRAPH {name} {{ <urn:a> <urn:p> <urn:b> }} }}")
    first = version()
    before = files()
    assert json.loads(call(*args)) == report(first, iri, 1, 2)
    assert json.loads(call(*args, "--expect-version", first)) == report(first, iri, 1, 2)
    assert json.loads(call("dataset-info", "--graph", "DEFAULT")) == report(first, None, 1, 1)
    assert json.loads(call("dataset-info", "--graph", "<urn:empty>")) == report(first, "urn:empty", 0, 0)
    assert call("dataset-info").splitlines() == [
        "graph\ttriples\twal_segments", "DEFAULT\t1\t1", f"{name}\t1\t2", "<urn:empty>\t0\t0"]
    full = json.loads(call("dataset-info", "--expect-version", first))
    assert full["scope"] == "dataset" and full["version"] == first
    assert {"graph": iri, "triples": 1, "wal_segments": 2} in full["graphs"]
    for flags in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call(*args, "--expect-version", first, *flags, "--timeout-ms", "10000")) == report(first, iri, 1, 2)
        assert json.loads(call("dataset-info", "--expect-version", first, *flags, "--timeout-ms", "10000")) == full
    assert json.loads(call("dataset-info", "--timeout-ms", "10000")) == full
    import fcntl
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for scope in (("dataset-info", "--expect-version", first), (*args, "--expect-version", first)):
            for flags in ((), ("--graph-memory-mib", "1")):
                err = call(*scope, *flags, "--timeout-ms", "100", code=1)
                assert "dataset info timed out" in err
                assert files() == before
    for scope in (("dataset-info",), args):
        for invalid in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "bad"),
                        ("--timeout-ms", "100", "--timeout-ms", "100")):
            call(*scope, *invalid, code=1)
    assert files() == before
    for bad_args in (("--graph", "<urn:missing>"), ("--graph", "relative"), ("--expect-version",),
                     ("--graph", name, "--expect-version", ""), ("--graph", name, "--graph", "DEFAULT")):
        call("dataset-info", *bad_args, code=1)
    hidden = default.with_suffix(".held")
    default.rename(hidden)
    try:
        assert json.loads(call(*args, "--expect-version", first)) == report(first, iri, 1, 2)
        assert json.loads(call(*args, "--graph-memory-mib", "1")) == report(first, iri, 1, 2)
        assert json.loads(call(*args, "--expect-version", first, "--graph-memory-mib", "1")) == report(first, iri, 1, 2)
        call("dataset-info", code=1)
        call("dataset-info", "--graph", "DEFAULT", "--graph-memory-mib", "1", code=1)
        call(*args, "--graph-memory-mib", "0", code=1)
        call(*args, "--graph-memory-mib", "1", "--graph-memory-mib", "1", code=1)
    finally:
        hidden.rename(default)
    assert files() == before

    call("dataset-update", "-", sparql="INSERT DATA { <urn:new> <urn:p> <urn:q> }")
    second = version()
    assert second != first
    before = files()
    hidden = selected.with_suffix(".held")
    selected.rename(hidden)
    try:
        assert "choose a current version for graph info" in call(*args, "--expect-version", first, code=4)
        call(*args, "--expect-version", first, "--graph-memory-mib", "1", code=4)
        call(*args, "--expect-version", first, "--graph-memory-mib", "1", "--timeout-ms", "10000", code=4)
        call("dataset-info", "--expect-version", first, "--timeout-ms", "10000", code=4)
        call(*args, "--expect-version", second, code=1)
        assert json.loads(call("dataset-info", "--graph", "DEFAULT", "--expect-version", second)) == report(
            second, None, 2, 2)
    finally:
        hidden.rename(selected)
    assert files() == before

    call("dataset-checkpoint")
    latest = version()
    assert latest != second
    assert json.loads(call(*args, "--expect-version", latest)) == report(latest, iri, 1, 0)
    print("Dataset and single-graph counts respect deadlines, workspace and exact catalog without partial output")
    print("Single-graph info counts committed triples and WAL on a pinned catalog")


def shacl_required_values(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def files():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    call("dataset-create")
    call("dataset-update", "-", sparql=prefix + r'''
        INSERT DATA {
          GRAPH <urn:live> {
            <urn:wrong> <urn:status> <urn:open>, "1"^^xsd:integer, "ready"@fr .
            <urn:valid> <urn:status> <urn:open>, "01"^^xsd:integer, "ready"@EN, "extra" .
            <urn:literal-source> <urn:label> "test", "other" .
          }
          GRAPH <urn:archive> {
            <urn:wrong> <urn:status> "01"^^xsd:integer, "ready"@en .
            <urn:absent> <urn:status> <urn:open>, "01"^^xsd:integer, "ready"@en .
          }
          GRAPH <urn:rules> {
            <urn:property> sh:targetNode <urn:absent>, <urn:wrong>, <urn:valid> ;
              sh:path <urn:status> ; sh:hasValue <urn:open>, "01"^^xsd:integer, "ready"@en .
            <urn:node> sh:targetObjectsOf <urn:label> ; sh:hasValue "test"^^xsd:string .
          }
          GRAPH <urn:invalid-rules> {
            <urn:rule> sh:targetNode <urn:wrong> ; sh:path <urn:status> ; sh:hasValue [ ] .
          }
        }''')
    scope = ("<urn:live>", "<urn:rules>")
    validate = ("dataset-validate", *scope)
    original = files()

    def missing(shape, focus, path, required):
        return {"shape": shape, "focus": focus, "path": path, "constraint": "hasValue", "expected": required}

    integer = '"01"^^<http://www.w3.org/2001/XMLSchema#integer>'
    report = {"conforms": False, "results": [
        missing("<urn:node>", '"other"', None, '"test"'),
        missing("<urn:property>", "<urn:absent>", "<urn:status>", integer),
        missing("<urn:property>", "<urn:absent>", "<urn:status>", '"ready"@en'),
        missing("<urn:property>", "<urn:absent>", "<urn:status>", "<urn:open>"),
        missing("<urn:property>", "<urn:wrong>", "<urn:status>", integer),
        missing("<urn:property>", "<urn:wrong>", "<urn:status>", '"ready"@en'),
    ]}
    assert json.loads(call(*validate, code=3).stdout) == report
    assert json.loads(call(*validate, "--graph-memory-mib", "1", code=3).stdout) == report
    invalid = call("dataset-validate", "<urn:live>", "<urn:invalid-rules>", code=1)
    assert not invalid.stdout and "sh:hasValue requires an IRI or literal" in invalid.stderr
    assert files() == original

    # Merely staged edits to another graph may neither satisfy the selected
    # graph nor survive rejection. Apply an incomplete fix first.
    partial = r'''
      INSERT DATA {
        GRAPH <urn:live> { <urn:wrong> <urn:status> "ready"@en }
        GRAPH <urn:other> { <urn:s> <urn:p> <urn:o> }
      }'''
    failed = call("dataset-update", "-", "--validate", *scope, sparql=partial, code=3)
    assert not failed.stdout
    assert json.loads(failed.stderr) == {"conforms": False, "results": report["results"][:-1]}
    assert files() == original

    fix = prefix + r'''
      DELETE DATA { GRAPH <urn:live> { <urn:literal-source> <urn:label> "other" } };
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:wrong> <urn:status> "01"^^xsd:integer, "ready"@en .
          <urn:absent> <urn:status> <urn:open>, "01"^^xsd:integer, "ready"@en .
        }
        GRAPH <urn:other> { <urn:s> <urn:p> <urn:o> }
      }'''
    call("dataset-update", "-", "--validate", *scope, sparql=fix)
    assert json.loads(call(*validate).stdout) == {"conforms": True, "results": []}
    assert call("dataset-query", "-", sparql="ASK { GRAPH <urn:other> { <urn:s> <urn:p> <urn:o> } }").stdout == "true\n"

    # The guard is still opt-in: an ordinary write is not rejected.
    call("dataset-update", "-", sparql="DELETE WHERE { GRAPH <urn:live> { <urn:absent> <urn:status> ?o } }")
    assert json.loads(call(*validate, code=3).stdout) == {"conforms": False, "results": report["results"][1:4]}
    print("SHACL required terms compare RDF identity and reject guarded writes atomically")


def shacl_string_lengths(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", sparql=prefix + r'''
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:order> <urn:sku> "", "汉"@zh, "汉\U0001F49A"@zh, "e\u0301",
            "a\n", "00"^^xsd:integer, "汉字测试"^^<urn:custom>, "ABC" .
          <urn:order> <urn:link> <urn:x>, [ ] .
        }
        GRAPH <urn:archive> { <urn:absent> <urn:sku> "" }
        GRAPH <urn:rules> {
          <urn:property> sh:targetNode <urn:order>, <urn:absent> ;
            sh:path <urn:sku> ; sh:minLength 2 ; sh:maxLength 3 .
          <urn:node> sh:targetObjectsOf <urn:link> ; sh:minLength 0 ; sh:maxLength 5 .
        }
        GRAPH <urn:negative> { <urn:r> sh:targetNode <urn:order> ; sh:minLength -1 }
        GRAPH <urn:typed> { <urn:r> sh:targetNode <urn:order> ; sh:maxLength "2" }
        GRAPH <urn:repeated> { <urn:r> sh:targetNode <urn:order> ; sh:minLength 0, 1 }
        GRAPH <urn:overflow> { <urn:r> sh:targetNode <urn:order> ; sh:maxLength 18446744073709551616 }
      }''')
    original = (root / "HEAD").read_bytes()
    scope = ("<urn:live>", "<urn:rules>")
    validate = ("dataset-validate", *scope)
    report = json.loads(call(*validate, code=3).stdout)
    assert not report["conforms"] and len(report["results"]) == 5, report

    exact = {
        ("<urn:property>", "<urn:order>", "<urn:sku>", "minLength", '""', 0, 2),
        ("<urn:property>", "<urn:order>", "<urn:sku>", "minLength", '"汉"@zh', 1, 2),
        ("<urn:property>", "<urn:order>", "<urn:sku>", "maxLength", '"汉字测试"^^<urn:custom>', 4, 3),
    }
    # A blank has no STR representation, including for a zero minimum.
    # <urn:x> is five characters, not seven, and at the maximum passes.
    for row in report["results"]:
        shape, focus, path, kind, value, length, bound = (
            row[k] for k in ("shape", "focus", "path", "constraint", "value", "length", "bound"))
        if shape == "<urn:node>":
            assert value == focus and value.startswith("_:") and path is None and length is None
            exact.add(("<urn:node>", value, None, "minLength", value, None, 0))
            exact.add(("<urn:node>", value, None, "maxLength", value, None, 5))
    rows = {tuple(r[k] for k in ("shape", "focus", "path", "constraint", "value", "length", "bound"))
            for r in report["results"]}
    assert rows == exact, rows
    assert json.loads(call(*validate, "--graph-memory-mib", "1", code=3).stdout) == report
    for name, message in (("negative", "non-negative 64-bit integer"), ("typed", "requires an xsd:integer"),
                          ("repeated", "bounds must be single values"), ("overflow", "non-negative 64-bit integer")):
        invalid = call("dataset-validate", scope[0], f"<urn:{name}>", code=1)
        assert not invalid.stdout and message in invalid.stderr, invalid
    assert (root / "HEAD").read_bytes() == original

    rejected = call("dataset-update", "-", "--validate", *scope, code=3, sparql='''
      INSERT DATA { GRAPH <urn:elsewhere> { <urn:a> <urn:p> <urn:b> } }
    ''')
    assert not rejected.stdout and json.loads(rejected.stderr) == report
    assert (root / "HEAD").read_bytes() == original
    query = "ASK { GRAPH <urn:elsewhere> { <urn:a> <urn:p> <urn:b> } }"
    assert call("dataset-query", "-", sparql=query).stdout == "false\n"
    call("dataset-update", "-", "--validate", *scope, sparql=r'''
      DELETE DATA { GRAPH <urn:live> {
        <urn:order> <urn:sku> "", "汉"@zh, "汉字测试"^^<urn:custom> .
      } };
      DELETE { GRAPH <urn:live> { <urn:order> <urn:link> ?v } }
      WHERE { GRAPH <urn:live> { <urn:order> <urn:link> ?v } FILTER(isBlank(?v)) };
      INSERT DATA { GRAPH <urn:elsewhere> { <urn:a> <urn:p> <urn:b> } }
    ''')
    assert json.loads(call(*validate).stdout) == {"conforms": True, "results": []}
    assert call("dataset-query", "-", sparql=query).stdout == "true\n"
    # Each 64 KiB RDF token is checked once even when both bounds
    # apply. Reusing the same term also tests accounting after RDF dedup.
    scope = ("<urn:budget>", "<urn:budget-rules>")
    at_limit = '"' + 'x' * 65_534 + '"'
    nodes = " ".join(f"<urn:budget:{i}>" for i in range(256))
    call("dataset-update", "-", sparql=prefix + f'''
      INSERT DATA {{ GRAPH <urn:budget-rules> {{
        <urn:rule> sh:targetSubjectsOf <urn:p> ; sh:path <urn:p> ;
          sh:minLength 0 ; sh:maxLength 70000 .
      }} }};
      INSERT {{ GRAPH <urn:budget> {{ ?focus <urn:p> {at_limit} }} }}
      WHERE {{ VALUES ?focus {{ {nodes} }} }}
    ''')
    assert json.loads(call("dataset-validate", *scope).stdout)["conforms"]
    original = (root / "HEAD").read_bytes()
    one_more = f"INSERT DATA {{ GRAPH <urn:budget> {{ <urn:extra> <urn:p> {at_limit} }} }}"
    over = call("dataset-update", "-", "--validate", *scope, sparql=one_more, code=1)
    assert not over.stdout and "string length checks exceed the supported byte budget" in over.stderr
    assert (root / "HEAD").read_bytes() == original
    call("dataset-update", "-", sparql=one_more)
    over = call("dataset-validate", *scope, code=1)
    assert not over.stdout and "string length checks exceed the supported byte budget" in over.stderr
    print("SHACL string bounds count Unicode scalars and guard commits across graphs")


def shacl_language_rules(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> "
              "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body=r"""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:label> "Name"@EN, "Name"@en, "British"@en-GB, "US"@en-US,
              "One"@en-GB, "Two"@en-gb, "名称"@zh-Hant, "No tag", "Plain",
              "False prefix"@eng, "Wrong range"@zh-Hans, <urn:iri>, [] .
          <urn:second> <urn:label> "One English"@en-GB .
          <urn:item> <urn:wild> "In any language"@es, "Untagged", 42 .
          <urn:item> <urn:yes> "语言"@zh, "Second"@zh .
          <urn:item> <urn:marker> "节点"@zh-Hant .
          <urn:item> <urn:forbidden> "Not allowed"@fr .
        }
        GRAPH <urn:archive> { <urn:item> <urn:label> "Archive"@en . }
        GRAPH <urn:rules> {
          <urn:label-rule> sh:targetNode <urn:item>, <urn:second>, <urn:missing> ;
              sh:path <urn:label> ; sh:languageIn <urn:en> ; sh:uniqueLang true .
          <urn:en> rdf:first "e\u004E"^^xsd:string ; rdf:rest <urn:zh> .
          <urn:zh> rdf:first "zh-Hant" ; rdf:rest rdf:nil .
          <urn:wild-rule> sh:targetNode <urn:item> ; sh:path <urn:wild> ; sh:languageIn ("*") .
          <urn:disabled> sh:targetNode <urn:item> ; sh:path <urn:yes> ; sh:uniqueLang " 0 "^^xsd:boolean .
          <urn:witness> sh:targetObjectsOf <urn:marker> ; sh:languageIn <urn:en> .
          <urn:empty> sh:targetNode <urn:item>, <urn:missing> ; sh:path <urn:forbidden> ; sh:languageIn () .
        }
      }
    """)
    scope = ("<urn:live>", "<urn:rules>")
    report = json.loads(call("dataset-validate", *scope, code=3).stdout)
    assert report == json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "1", code=3).stdout)
    assert not report["conforms"] and len(report["results"]) == 10, report
    allowed = [r for r in report["results"] if r["constraint"] == "languageIn"]
    rules = [r for r in allowed if r["shape"] == "<urn:label-rule>"]
    assert len(rules) == 6 and {r["expected"] for r in rules} == {"<urn:en>"}, rules
    assert all(r["focus"] == "<urn:item>" and r["path"] == "<urn:label>" for r in rules)
    assert sum(r["value"].startswith("_:") for r in rules) == 1, rules
    assert {r["value"] for r in rules if not r["value"].startswith("_:")} == {
        '"No tag"', '"Plain"', '"False prefix"@eng', '"Wrong range"@zh-hans', '<urn:iri>',
    }, rules
    assert {(r["shape"], r["value"]) for r in allowed if r not in rules} == {
        ("<urn:wild-rule>", '"Untagged"'),
        ("<urn:wild-rule>", '"42"^^<http://www.w3.org/2001/XMLSchema#integer>'),
        ("<urn:empty>", '"Not allowed"@fr'),
    }, allowed
    unique = [r for r in report["results"] if r["constraint"] == "uniqueLang"]
    assert unique == [{"shape": "<urn:label-rule>", "focus": "<urn:item>", "path": "<urn:label>",
                       "constraint": "uniqueLang", "language": "en-gb", "count": 3}], unique

    invalid = [
        ('sh:uniqueLang false', 'requires a property shape'),
        ('sh:path <urn:label> ; sh:uniqueLang "true"', 'requires an xsd:boolean literal'),
        ('sh:path <urn:label> ; sh:uniqueLang false, true', 'must be a single value'),
        ('sh:languageIn ("en"@en)', 'must be xsd:string literals'),
        ('sh:languageIn ("en-*")', 'requires a basic language range'),
        ('sh:languageIn ("")', 'requires a basic language range'),
        ('sh:languageIn (<urn:not-literal>)', 'must be xsd:string literals'),
        ('sh:languageIn <urn:cycle> . <urn:cycle> rdf:first "en" ; rdf:rest <urn:cycle>', 'cannot contain a cycle'),
    ]
    for i, (rule, message) in enumerate(invalid):
        graph = f"<urn:malformed:{i}>"
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {graph} {{ <urn:rule> {rule} . }} }}")
        before = (root / "HEAD").read_bytes()
        problem = call("dataset-validate", scope[0], graph, code=1)
        assert not problem.stdout and message in problem.stderr, problem
        assert (root / "HEAD").read_bytes() == before

    # An oversized read fails before parsing or retaining the extra tag.
    # The guard also leaves the prior HEAD untouched when this limit aborts.
    body = '"' + 'x' * 65531 + '"@en'
    assert len(body) == 65536
    items = " ".join(f"<urn:bulk:{i}>" for i in range(256))
    call("dataset-update", "-", body=f"""
      INSERT DATA {{ GRAPH <urn:limit-rule> {{
        <urn:rule> sh:targetSubjectsOf <urn:p> ; sh:path <urn:p> ; sh:languageIn ("en") ; sh:uniqueLang true .
      }} }};
      INSERT {{ GRAPH <urn:bulk> {{ ?focus <urn:p> {body} }} }} WHERE {{ VALUES ?focus {{ {items} }} }}
    """)
    boundary = ("<urn:bulk>", "<urn:limit-rule>")
    assert json.loads(call("dataset-validate", *boundary).stdout) == {"conforms": True, "results": []}
    before = (root / "HEAD").read_bytes()
    over_limit = f"INSERT DATA {{ GRAPH <urn:bulk> {{ <urn:extra> <urn:p> {body} }} }}"
    problem = call("dataset-update", "-", "--validate", *boundary, body=over_limit, code=1)
    assert not problem.stdout and "language checks exceed the supported byte budget" in problem.stderr
    assert (root / "HEAD").read_bytes() == before
    print("SHACL CLI language reports agree in eager/disk modes and enforce the guarded byte budget")


def versioned_checkpoint(binary, root):
    def call(command, *args, body=None, code=0):
        result = subprocess.run([binary, command, root, *args], input=body, text=True,
                                capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def version():
        return json.loads(call("dataset-list", "--json").stdout)["version"]

    call("dataset-create")
    before = version()
    call("dataset-update", "-", body="INSERT DATA { <urn:s> <urn:p> <urn:v> }")
    expected = version()
    head = (root / "HEAD").read_bytes()
    exported = call("dataset-export", "nquads").stdout
    graph = next(root.glob("*.tb"))
    moved = graph.with_suffix(".displaced")
    graph.rename(moved)
    try:
        stale = call("dataset-checkpoint", "--expect-version", before, "--timing", code=4)
        assert not stale.stdout and "current version for checkpoint" in stale.stderr
    finally:
        moved.rename(graph)
    for flags in (("--expect-version",), ("--expect-version", ""),
                  ("--expect-version", expected, "--expect-version", expected),
                  ("--wal-only", "--expect-version"), ("--wal-only", "--expect-version", ""),
                  ("--wal-only", "--expect-version", expected, "--expect-version", expected)):
        assert not call("dataset-checkpoint", *flags, code=1).stdout
    assert (root / "HEAD").read_bytes() == head
    out = call("dataset-checkpoint", "--memory-mib", "1", "--expect-version", expected,
               "--no-locked-rebuild", "--timing")
    timing = json.loads(out.stdout)
    assert timing["compacted_graphs"] == 1 and timing["deferred"] is False, timing
    current = version()
    assert current != expected and call("dataset-export", "nquads").stdout == exported
    head = (root / "HEAD").read_bytes()
    assert not call("dataset-checkpoint", "--expect-version", expected, code=4).stdout
    assert call("dataset-checkpoint", "--expect-version", current).stdout == "checkpointed\t0 graphs\n"
    assert (root / "HEAD").read_bytes() == head
    call("dataset-update", "-", body="INSERT DATA { <urn:w1> <urn:p> <urn:v> }")
    call("dataset-update", "-", body="INSERT DATA { <urn:w2> <urn:p> <urn:v> }")
    wal_token = version()
    head = (root / "HEAD").read_bytes()
    exported = call("dataset-export", "nquads").stdout
    stale = call("dataset-checkpoint", "--wal-only", "--expect-version", current, code=4)
    assert not stale.stdout and "current version for WAL compaction" in stale.stderr
    assert (root / "HEAD").read_bytes() == head
    assert call("dataset-checkpoint", "--wal-only", "--memory-mib", "1",
                "--expect-version", wal_token).stdout == "compacted WAL\t1 graphs\n"
    new_wal = version()
    assert new_wal != wal_token and call("dataset-export", "nquads").stdout == exported
    head = (root / "HEAD").read_bytes()
    assert call("dataset-checkpoint", "--wal-only", "--expect-version", new_wal,
                "--yield-to-writes").stdout == "compacted WAL\t0 graphs\n"
    assert (root / "HEAD").read_bytes() == head
    print("Version-pinned WAL compaction rejects stale catalogs, preserves RDF, and retains no-op HEAD")
    print("Version-pinned checkpoints reject stale catalogs, preserve RDF, and leave no-op HEAD unchanged")


def scoped_full_checkpoint(binary, root):
    import fcntl
    import os

    def call(command, *args, body=None, code=0):
        result = subprocess.run([binary, command, root, *args], input=body, text=True,
                                capture_output=True, timeout=30)
        assert result.returncode == code, (command, args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout
        return result

    def page():
        return json.loads(call("dataset-list", "--json", "--with-wal").stdout)

    call("dataset-create")
    default, = root.glob("graph-*.tb")
    name = "<urn:checkpoint-graph>"
    call("dataset-update", "-", body=f"CREATE GRAPH {name}")
    other, = set(root.glob("graph-*.tb")) - {default}
    for i in range(2):
        call("dataset-update", "-", body=f"""INSERT DATA {{
          <urn:d{i}> <urn:p> <urn:o> . GRAPH {name} {{ <urn:g{i}> <urn:p> <urn:o> }}
        }}""")
    before = page()
    assert before["graphs"] == [None, "urn:checkpoint-graph"] and before["wal_segments"] == [2, 2]
    rdf = call("dataset-export", "nquads").stdout
    default_bytes = default.read_bytes()
    before_head = (root / "HEAD").read_bytes()
    capture = lambda: {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    frozen = capture()
    held_directory = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(held_directory, fcntl.LOCK_EX)
        timed = call("dataset-checkpoint", "--timeout-ms", "250", "--timing", "--progress",
                     "--expect-version", before["version"], code=1)
        assert "checkpoint timed out before publication" in timed.stderr
        stages = [json.loads(line) for line in timed.stderr.splitlines() if line.startswith("{")]
        assert all(row["phase"] != "complete" for row in stages)
        diagnostic, = [row for row in stages if row.get("event") == "checkpoint_timeout_phase"]
        assert diagnostic["phase"] != "catalog_publish"
        if any(row["phase"] == "waiting_to_publish" for row in stages):
            assert diagnostic["phase"] == "writer_wait"
        phase_wall = diagnostic["phase_wall_ns"]
        assert diagnostic["phase"] in phase_wall and all(type(v) is int and v >= 0 for v in phase_wall.values())
        assert 0 <= diagnostic["partial_wall_ns"] - sum(phase_wall.values()) < 1000
        assert diagnostic["attempts"] <= 3 and diagnostic["staged_graphs"] <= 2
        read_pipe, write_pipe = os.pipe()
        try:
            pipe_atomic = os.fpathconf(write_pipe, "PC_PIPE_BUF")
        finally:
            os.close(read_pipe)
            os.close(write_pipe)
        event_line, = [line for line in timed.stderr.splitlines(keepends=True)
                       if line.startswith("{") and json.loads(line).get("event") == "checkpoint_timeout_phase"]
        assert len(event_line.encode()) <= pipe_atomic
        if pipe_atomic == 512:
            assert diagnostic["detail_truncated"] is True
            assert set(phase_wall) == {diagnostic["phase"], "other_phases"}
            assert sum(phase_wall.values()) == diagnostic["partial_wall_ns"]
        elif pipe_atomic >= 4096:
            assert "detail_truncated" not in diagnostic and len(phase_wall) == 26
        assert capture() == frozen
        # A regular-file stderr is not constrained by PIPE_BUF and retains
        # the full existing phase detail even on Darwin. No writes published.
        with tempfile.TemporaryFile(mode="w+t") as stderr:
            full = subprocess.run([binary, "dataset-checkpoint", root, "--timeout-ms", "250",
                                   "--timing", "--progress", "--expect-version", before["version"]],
                                  text=True, stdout=subprocess.PIPE, stderr=stderr, timeout=30)
            stderr.seek(0)
            full_stderr = stderr.read()
        assert full.returncode == 1 and not full.stdout
        assert "checkpoint timed out before publication" in full_stderr
        full_stages = [json.loads(line) for line in full_stderr.splitlines() if line.startswith("{")]
        full_diag, = [row for row in full_stages if row.get("event") == "checkpoint_timeout_phase"]
        assert "detail_truncated" not in full_diag and len(full_diag["phase_wall_ns"]) == 26
        assert full_diag["phase"] in full_diag["phase_wall_ns"] and full_diag["phase"] != "catalog_publish"
        assert 0 <= full_diag["partial_wall_ns"] - sum(full_diag["phase_wall_ns"].values()) < 1000
        assert all(row["phase"] != "complete" for row in full_stages)
        assert capture() == frozen
        untimed = call("dataset-checkpoint", "--timeout-ms", "20",
                       "--expect-version", before["version"], code=1)
        assert untimed.stderr == "triplebit: checkpoint timed out before publication\n"
        assert capture() == frozen
    finally:
        os.close(held_directory)
    assert "execution options" in call("dataset-checkpoint", "--dry-run", "--timeout-ms", "60000", code=1).stderr
    for flags in (("--graph",), ("--graph", "relative"), ("--graph", "<urn:missing>"),
                  ("--graph", "DEFAULT", "--graph", name)):
        call("dataset-checkpoint", *flags, code=1)
    assert (root / "HEAD").read_bytes() == before_head

    unneeded = default.with_suffix(".held")
    default.rename(unneeded)
    try:
        alias = r"<urn:checkpoint-\u0067raph>"
        result = call("dataset-checkpoint", "--graph", alias, "--expect-version", before["version"],
                      "--memory-mib", "1", "--timing", "--progress", "--no-locked-rebuild", "--timeout-ms", "60000")
        timing = json.loads(result.stdout)
        assert timing["compacted_graphs"] == 1 and timing["deferred"] is False
        stages = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        assert not any(row.get("event") == "checkpoint_timeout_phase" for row in stages)
        assert [row["graph"] for row in stages if row["phase"] == "graph_staged"] == [name]
    finally:
        unneeded.rename(default)
    middle = page()
    assert middle["version"] != before["version"] and middle["wal_segments"] == [2, 0]
    assert default.read_bytes() == default_bytes and call("dataset-export", "nquads").stdout == rdf
    stale = call("dataset-checkpoint", "--graph", "DEFAULT", "--expect-version", before["version"], code=4)
    assert "current version for checkpoint" in stale.stderr
    assert call("dataset-checkpoint", "--graph", "DEFAULT",
                "--expect-version", middle["version"]).stdout == "checkpointed\t1 graphs\n"
    after = page()
    assert after["wal_segments"] == [0, 0] and call("dataset-export", "nquads").stdout == rdf
    after_head = (root / "HEAD").read_bytes()
    assert call("dataset-checkpoint", "--graph", name,
                "--expect-version", after["version"]).stdout == "checkpointed\t0 graphs\n"
    assert (root / "HEAD").read_bytes() == after_head
    print("Single-graph full checkpoint rewrites only its selected graph and preserves all RDF")


def large_wal_batch_cache_boundary(binary, root):
    # The cache is selected by encoded batch bytes, not by RDF row count.
    # Generate real segments through the writer and read only the test header.
    root.mkdir()
    name = "<urn:cache-graph>"
    predicate = "<urn:cache-p>"
    known = "<urn:known>"
    new_term = "<urn:incoming>"
    base = f"<urn:base> {predicate} {known}"
    short_rows = [f"<urn:row:{n:02d}> {predicate} {known if n % 2 == 0 else new_term}" for n in range(26)]

    def call(db, command, *args, body=None, status=0):
        p = subprocess.run([binary, command, db, *args], input=body, text=True,
                           capture_output=True, timeout=30)
        assert p.returncode == status, (command, args, p.returncode, p.stderr)
        assert status == 0 or not p.stdout
        return p.stdout

    def write(db, padding):
        call(db, "dataset-create")
        call(db, "dataset-update", "-", body=f"CREATE GRAPH {name}; INSERT DATA {{ GRAPH {name} {{ {base} . }} }}")
        call(db, "dataset-checkpoint")
        padded = f'<urn:padding> <urn:cache-text> "{"x" * padding}"'
        rows = short_rows + [padded]
        call(db, "dataset-update", "-", body=f"INSERT DATA {{ GRAPH {name} {{ " +
             " . ".join(rows) + " . } }")
        return rows

    def active_batch_size(db):
        # The seed WAL from the checkpoint is obsolete. The active segment
        # is the one whose filename appears in the small fixture catalog.
        head = (db / "HEAD").read_bytes()
        path, = (p for p in db.glob("*.txn") if p.name.encode("ascii") in head)
        blob = path.read_bytes()
        assert blob.startswith(b"TBWAL002")
        generation_bytes = int.from_bytes(blob[8:16], "little")
        sequence = 16 + generation_bytes
        assert int.from_bytes(blob[sequence:sequence + 8], "little") == 1
        assert int.from_bytes(blob[sequence + 8:sequence + 16], "little") == 1
        tag = sequence + 16
        assert blob[tag] == 1
        length = int.from_bytes(blob[tag + 1:tag + 9], "little")
        assert tag + 9 + length + 4 == len(blob)
        return length

    control = root / "size-calibration"
    write(control, 1)
    per_fixture_overhead = active_batch_size(control) - 1
    for goal in (8191, 8192, 8193):
        db = root / f"batch-{goal}"
        rows = write(db, goal - per_fixture_overhead)
        assert active_batch_size(db) == goal
        report = json.loads(call(db, "dataset-list", "--json", "--with-wal"))
        pin = report["version"]
        assert report["wal_segments"] == [0, 1]
        before = {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()}
        expected = sorted(f"{row} {name} ." for row in [base, *rows])
        for flags in ((), ("--graph-memory-mib", "1")):
            assert sorted(call(db, "dataset-export", "nquads", "--expect-version", pin,
                               *flags).splitlines()) == expected
        query = f"SELECT ?s ?o WHERE {{ ?s {predicate} ?o }}"
        expected_bindings = sorted("\t".join((row.split(" ")[0], row.split(" ")[2]))
                                   for row in [base, *short_rows])
        bindings = call(db, "dataset-query", "-", "--expect-version", pin, "--graph", name,
                        "--graph-memory-mib", "1", body=query)
        assert sorted(bindings.splitlines()) == expected_bindings
        assert {p.name: p.read_bytes() for p in db.iterdir() if p.is_file()} == before
        call(db, "dataset-checkpoint", "--expect-version", pin)
        assert sorted(call(db, "dataset-export", "nquads", "--graph-memory-mib", "1").splitlines()) == expected
    print("Managed disk replay preserves exact RDF at 8191, 8192 and 8193 encoded WAL batch bytes")


def graph_wal_inventory(binary, root):
    def call(command, *args, body=None, code=0):
        result = subprocess.run([binary, command, root, *args], input=body, text=True,
                                capture_output=True, timeout=30)
        assert result.returncode == code, (command, args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout
        return result.stdout

    call("dataset-create")
    call("dataset-update", "-", body="CREATE GRAPH <urn:a-wal>; CREATE GRAPH <urn:b-empty>")
    for i in range(2):
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH <urn:a-wal> {{ <urn:g{i}> <urn:p> <urn:o> }} }}")
    named_files = set(root.glob("delta-*.txn"))
    call("dataset-update", "-", body="INSERT DATA { <urn:d> <urn:p> <urn:o> }")
    default_file, = set(root.glob("delta-*.txn")) - named_files
    named_bytes = sum(f.stat().st_size for f in named_files)
    default_bytes = default_file.stat().st_size
    head = (root / "HEAD").read_bytes()
    default = json.loads(call("dataset-list", "--json"))
    version = default["version"]
    assert default == {"version": version, "graphs": [None, "urn:a-wal", "urn:b-empty"], "next_offset": None}

    sizes = json.loads(call("dataset-list", "--json", "--with-wal-bytes"))
    assert sizes == dict(default, wal_segments=[1, 2, 0], wal_logical_bytes=[default_bytes, named_bytes, 0])
    assert json.loads(call("dataset-list", "--json", "--with-wal-bytes", "--timeout-ms", "10000")) == sizes
    assert json.loads(call("dataset-list", "--json", "--timeout-ms", "10000")) == default
    assert call("dataset-list", "--timeout-ms", "10000") == call("dataset-list")
    original = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    import fcntl
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for flags in ((), ("--json",), ("--json", "--with-wal"), ("--json", "--with-wal-bytes")):
            timed_out = subprocess.run([binary, "dataset-list", root, *flags, "--timeout-ms", "100"],
                                       text=True, capture_output=True, timeout=10)
            assert timed_out.returncode == 1 and not timed_out.stdout
            assert "dataset list timed out" in timed_out.stderr
    for flags in ((), ("--json", "--with-wal-bytes")):
        for invalid in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "bad"),
                        ("--timeout-ms", "100", "--timeout-ms", "100")):
            call("dataset-list", *flags, *invalid, code=1)
    assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == original
    assert json.loads(call("dataset-list", "--json", "--with-wal-bytes", "--timeout-ms", "10000")) == sizes
    missing = next(iter(named_files))
    moved = missing.with_suffix(".held")
    missing.rename(moved)
    try:
        first = json.loads(call("dataset-list", "--json", "--with-wal", "--limit", "1"))
        assert first == {"version": version, "graphs": [None], "wal_segments": [1], "next_offset": 1}
        second = json.loads(call("dataset-list", "--json", "--offset", "1",
                                 "--expect-version", version, "--with-wal", "--limit", "2"))
        assert second == {"version": version, "graphs": ["urn:a-wal", "urn:b-empty"],
                          "wal_segments": [2, 0], "next_offset": None}
        sized_first = json.loads(call("dataset-list", "--json", "--with-wal-bytes", "--limit", "1"))
        assert sized_first == dict(first, wal_logical_bytes=[default_bytes])
        call("dataset-list", "--json", "--with-wal-bytes", code=1)
    finally:
        moved.rename(missing)
    assert (root / "HEAD").read_bytes() == head
    beyond = json.loads(call("dataset-list", "--json", "--with-wal", "--offset", "3", "--expect-version", version))
    assert beyond == {"version": version, "graphs": [], "wal_segments": [], "next_offset": None}
    sized_second = json.loads(call("dataset-list", "--json", "--with-wal", "--with-wal-bytes",
                                   "--offset", "1", "--expect-version", version))
    assert sized_second == dict(second, wal_logical_bytes=[named_bytes, 0])
    sized_beyond = json.loads(call("dataset-list", "--json", "--with-wal-bytes",
                                  "--offset", "3", "--expect-version", version))
    assert sized_beyond == dict(beyond, wal_logical_bytes=[])
    for flags in (("--with-wal", "--with-wal"), ("--with-wal", "--offset", "1"),
                  ("--with-wal-bytes", "--with-wal-bytes"), ("--with-wal-bytes", "--offset", "1")):
        call("dataset-list", "--json", *flags, code=1)
    call("dataset-update", "-", body="INSERT DATA { <urn:d2> <urn:p> <urn:o> }")
    call("dataset-list", "--json", "--with-wal", "--offset", "1", "--expect-version", version, code=4)
    call("dataset-list", "--json", "--with-wal-bytes", "--offset", "1", "--expect-version", version,
         "--timeout-ms", "10000", code=4)
    segments_before_compact = set(root.glob("delta-*.txn"))
    call("dataset-checkpoint", "--wal-only", "--graph", "<urn:a-wal>")
    old_files = set(root.glob("delta-*.txn"))
    assert segments_before_compact < old_files
    compacted_file, = old_files - segments_before_compact
    after = json.loads(call("dataset-list", "--json", "--with-wal-bytes"))
    assert after["wal_segments"] == [2, 1, 0]
    assert after["wal_logical_bytes"][1:] == [compacted_file.stat().st_size, 0]
    print("Graph WAL inventory counts pinned active segments and optional live bytes, not retired files")


def scoped_wal_compaction(binary, root):
    def call(command, *args, body=None, code=0):
        result = subprocess.run([binary, command, root, *args], input=body, text=True,
                                capture_output=True, timeout=30)
        assert result.returncode == code, (command, args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout
        return result

    def info(name):
        report = json.loads(call("dataset-info", "--graph", name).stdout)
        return report["version"], report["wal_segments"]

    named = "<urn:wal-graph>"
    call("dataset-create")
    default, = root.glob("graph-*.tb")
    call("dataset-update", "-", body=f"CREATE GRAPH {named}")
    named_base, = set(root.glob("graph-*.tb")) - {default}
    for n in range(2):
        call("dataset-update", "-", body=f"""INSERT DATA {{
          <urn:d{n}> <urn:p> <urn:o> . GRAPH {named} {{ <urn:g{n}> <urn:p> <urn:o> }}
        }}""")
    version, segments = info("DEFAULT")
    assert segments == 2 and info(named) == (version, 2)
    before_rdf = call("dataset-export", "nquads").stdout
    before_head = (root / "HEAD").read_bytes()

    for flags in (("--graph",), ("--graph", "relative"), ("--graph", "<urn:none>"),
                  ("--graph", "DEFAULT", "--graph", named)):
        call("dataset-checkpoint", "--wal-only", *flags, code=1)
    assert (root / "HEAD").read_bytes() == before_head

    moved = named_base.with_suffix(".displaced")
    named_base.rename(moved)
    try:
        args = ("dataset-checkpoint", "--wal-only", "--graph", "DEFAULT", "--expect-version", version)
        assert call(*args).stdout == "compacted WAL\t1 graphs\n"
        call(*args, code=4)
    finally:
        moved.rename(named_base)
    next_version, segments = info("DEFAULT")
    assert next_version != version and segments == 1 and info(named) == (next_version, 2)
    # Use an escaped spelling to verify the same normalization as health/info.
    alias = r"<urn:wal-\u0067raph>"
    assert info(alias) == info(named)
    receipt = json.loads(call("dataset-checkpoint", "--wal-only", "--graph", alias,
                              "--expect-version", next_version, "--yield-to-writes", "--with-receipt").stdout)
    final_version, segments = info(named)
    assert receipt == {"status": "compacted", "captured_version": next_version,
                       "previous_version": next_version, "committed_version": final_version,
                       "compacted_graphs": 1, "preserved_tail_segments": 0}
    assert final_version != next_version and segments == 1 and info("DEFAULT") == (final_version, 1)
    assert call("dataset-export", "nquads").stdout == before_rdf
    final_head = (root / "HEAD").read_bytes()
    assert call("dataset-checkpoint", "--wal-only", "--graph", named).stdout == "compacted WAL\t0 graphs\n"
    no_op = json.loads(call("dataset-checkpoint", "--wal-only", "--graph", named, "--with-receipt").stdout)
    assert no_op == {"status": "no_op", "captured_version": final_version, "previous_version": None,
                     "committed_version": None, "compacted_graphs": 0, "preserved_tail_segments": 0}
    call("dataset-checkpoint", "--wal-only", "--graph", named, "--with-receipt", "--expect-version", version, code=4)
    call("dataset-checkpoint", "--wal-only", "--dry-run", "--with-receipt", code=1)
    call("dataset-checkpoint", "--wal-only", "--with-receipt", "--with-receipt", code=1)
    assert (root / "HEAD").read_bytes() == final_head
    print("Single-graph WAL compaction leaves unrelated graph files and WAL untouched")


def targeted_wal_compaction_by_depth(binary, root):
    import fcntl
    import os

    def call(*args, body=None, code=0, timeout=30):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=body, text=True,
                                capture_output=True, timeout=timeout)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout
        return result.stdout

    def state():
        report = json.loads(call("dataset-info", "--with-version"))
        return report["version"], {g["graph"]: g["wal_segments"] for g in report["graphs"]}

    call("dataset-create")
    stale, _ = state()
    call("dataset-update", "-", body="CREATE GRAPH <urn:hot>")
    for i in range(4):
        default = f'<urn:d:{i}> <urn:p> <urn:value> .' if i < 2 else ""
        call("dataset-update", "-", body=f'INSERT DATA {{ {default} GRAPH <urn:hot> {{ <urn:h:{i}> <urn:p> <urn:value> }} }}')

    version, counts = state()
    assert counts == {None: 2, "urn:hot": 4}
    head = (root / "HEAD").read_bytes()
    rdf = call("dataset-export", "nquads")
    bases = {p.name: p.read_bytes() for p in root.glob("graph-*.tb")}
    threshold = ("dataset-checkpoint", "--wal-only", "--min-wal-segments", "4")
    for opts in (("--min-wal-segments", "0"), ("--min-wal-segments", "1"),
                 ("--min-wal-segments",), ("--min-wal-segments", "4", "--min-wal-segments", "5")):
        call("dataset-checkpoint", "--wal-only", *opts, code=1)
    call(*threshold, "--graph", "DEFAULT", "--expect-version", stale, code=4)
    assert call(*threshold, "--graph", "DEFAULT", "--expect-version", version) == "compacted WAL\t0 graphs\n"
    components = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    directory_fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX)
        call(*threshold, "--yield-to-writes", "--expect-version", version, code=75, timeout=3)
        assert not call(*threshold, "--with-receipt", "--yield-to-writes", "--expect-version", version, code=75, timeout=3)
        assert not call(*threshold, "--with-receipt", "--expect-version", version, "--timeout-ms", "20",
                        code=1, timeout=3)
        call(*threshold, "--graph", "DEFAULT", "--yield-to-writes",
             "--expect-version", version, code=75, timeout=3)
        call(*threshold, "--yield-to-writes", "--expect-version", stale, code=4, timeout=3)
    finally:
        os.close(directory_fd)
    assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == components
    with (root / "WRITERS").open("rb") as gate:
        fcntl.flock(gate, fcntl.LOCK_SH)
        call(*threshold, "--yield-to-writes", "--expect-version", version, code=75)
        assert not call(*threshold, "--with-receipt", "--yield-to-writes", "--expect-version", version, code=75)
    assert (root / "HEAD").read_bytes() == head
    call(*threshold, "--dry-run", "--timeout-ms", "60000", code=1)
    call(*threshold, "--timeout-ms", "0", code=1)
    assert call(*threshold, "--yield-to-writes", "--expect-version", version,
                "--timeout-ms", "60000") == "compacted WAL\t1 graphs\n"
    current, counts = state()
    assert call(*threshold, "--yield-to-writes", "--expect-version", current) == "compacted WAL\t0 graphs\n"
    assert current != version and counts == {None: 2, "urn:hot": 1}
    assert {p.name: p.read_bytes() for p in root.glob("graph-*.tb")} == bases
    assert call("dataset-export", "nquads") == rdf
    assert call("dataset-verify") == "verified\t2 graphs\n"
    assert call("dataset-checkpoint", "--wal-only") == "compacted WAL\t1 graphs\n"
    assert state()[1] == {None: 1, "urn:hot": 1}
    assert call("dataset-export", "nquads") == rdf
    print("WAL-only depth floor leaves both base snapshots and shallow WAL unchanged")


def preview_wal_compaction(binary, root):
    import fcntl
    import os

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=body, text=True,
                                capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        assert code == 0 or not result.stdout
        return result.stdout

    preview = ("dataset-checkpoint", "--wal-only", "--dry-run")
    call("dataset-create")
    stale = json.loads(call("dataset-list", "--json"))["version"]
    assert json.loads(call(*preview)) == {
        "scope": "wal_compaction_plan", "version": stale, "min_wal_segments": 2,
        "eligible_graphs": [], "skipped_graphs": 1, "eligible_graph_limit": 32, "graph_limit_exceeded": False,
    }
    names = [f"urn:graph:{i:02}" for i in range(33)]
    call("dataset-update", "-", body="; ".join(f"CREATE GRAPH <{g}>" for g in names))
    for i in range(2):
        call("dataset-update", "-", body="INSERT DATA { " +
             " ".join(f'GRAPH <{g}> {{ <urn:s:{i}> <urn:p> <urn:o> }}' for g in names) + " }")
    version = json.loads(call("dataset-list", "--json"))["version"]
    head = (root / "HEAD").read_bytes()
    rdf = call("dataset-export", "nquads")
    whole = {"scope": "wal_compaction_plan", "version": version, "min_wal_segments": 2,
             "eligible_graphs": [{"graph": g, "wal_segments": 2} for g in names], "skipped_graphs": 1,
             "eligible_graph_limit": 32, "graph_limit_exceeded": True}
    bases = {p.name: p.read_bytes() for p in root.glob("graph-*.tb")}
    parts = [*root.glob("graph-*.tb"), *root.glob("delta-*.txn")]
    assert len(parts) > 33
    for path in parts:
        path.rename(path.with_suffix(path.suffix + ".held"))
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        file_set = sorted(p.name for p in root.iterdir())
        assert json.loads(call(*preview, "--expect-version", version)) == whole
        assert json.loads(call(*preview, "--min-wal-segments", "3")) == {
            **whole, "min_wal_segments": 3, "eligible_graphs": [], "skipped_graphs": 34,
            "graph_limit_exceeded": False,
        }
        assert sorted(p.name for p in root.iterdir()) == file_set and (root / "HEAD").read_bytes() == head
    finally:
        os.close(fd)
        for path in parts:
            path.with_suffix(path.suffix + ".held").rename(path)

    for opts in (("--yield-to-writes",), ("--memory-mib", "8"), ("--dry-run",), ("--timing",)):
        call(*preview, *opts, code=1)
    call(*preview, "--expect-version", stale, code=4)
    call("dataset-checkpoint", "--wal-only", "--expect-version", version, code=1)
    assert (root / "HEAD").read_bytes() == head
    selected = ("--graph", "<urn:graph:00>", "--expect-version", version)
    assert json.loads(call(*preview, *selected)) == {
        **whole, "eligible_graphs": whole["eligible_graphs"][:1], "skipped_graphs": 0,
        "graph_limit_exceeded": False,
    }
    assert call("dataset-checkpoint", "--wal-only", *selected) == "compacted WAL\t1 graphs\n"
    assert call("dataset-export", "nquads") == rdf
    assert {p.name: p.read_bytes() for p in root.glob("graph-*.tb")} == bases
    print("WAL-only preview reports pinned candidates and the execution graph limit without reading payloads")


def versioned_backup(binary, root):
    root.mkdir()
    data, archive, receipt_archive, restored = (root / name for name in ("data", "archive", "receipt", "restored"))

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, *args], input=body, text=True,
                                capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def version():
        return json.loads(call("dataset-list", data, "--json").stdout)["version"]

    def contents(source):
        return sorted(call("dataset-export", source, "nquads").stdout.splitlines())

    call("dataset-create", data)
    stale = version()
    call("dataset-update", data, "-", body="""
      CREATE GRAPH <urn:empty> ;
      INSERT DATA {
         <urn:s> <urn:p> "first"@en .
         GRAPH <urn:records> { <urn:s> <urn:p> "0012" }
      }
    """)
    pinned = version()
    before = (data / "HEAD").read_bytes()
    expected = contents(data)
    assert pinned != stale and len(expected) == 2
    # A stale expectation is detected from catalog metadata before opening a graph.
    graph_file = next(data.glob("*.tb"))
    displaced = graph_file.with_suffix(".displaced")
    graph_file.rename(displaced)
    try:
        outcome = call("dataset-backup", data, archive, "--expect-version", stale, code=4)
        assert not outcome.stdout and "current version for backup" in outcome.stderr
        assert not call("dataset-backup", data, archive, "--expect-version", pinned, code=1).stdout
    finally:
        displaced.rename(graph_file)
    assert not archive.exists() and not list(root.glob(".triplebit-copy-*"))
    for flags in (("--bogus",), ("--expect-version", ""), ("--with-version", "--with-version"),
                  ("--with-version", "--expect-version", pinned)):
        assert not call("dataset-backup", data, archive, *flags, code=1).stdout
        assert not archive.exists()
    want = {"status": "backed_up", "source_version": pinned, "graphs": 3}
    assert json.loads(call("dataset-backup", data, archive, "--expect-version", pinned).stdout) == want
    assert json.loads(call("dataset-backup", data, receipt_archive, "--with-version").stdout) == want
    backup_bytes = (archive / "BACKUP").read_bytes()
    assert not call("dataset-backup", data, archive, "--with-version", code=1).stdout
    assert (archive / "BACKUP").read_bytes() == backup_bytes and (data / "HEAD").read_bytes() == before
    call("dataset-update", data, "-", body='INSERT DATA { <urn:new> <urn:p> "after backup" }')
    assert len(contents(data)) == 3
    assert call("dataset-backup-verify", archive).stdout == "verified\t3 graphs\n"
    verify = ("dataset-backup-verify", archive)
    budget = ("--timeout-ms", "60000")
    assert call(*verify, *budget).stdout == "verified\t3 graphs\n"
    for value in ("0", "-1", "invalid"):
        assert not call(*verify, "--timeout-ms", value, code=1).stdout
    assert not call(*verify, *budget, *budget, code=1).stdout
    id_a = json.loads(call("dataset-backup-verify", archive, "--with-archive-id").stdout)["archive_id"]
    id_b = json.loads(call("dataset-backup-verify", receipt_archive, "--with-archive-id").stdout)["archive_id"]
    assert id_a != id_b
    component, = archive.glob("*-0.tb")  # Default graph is archived at ordinal zero.
    hidden = component.with_suffix(".held")
    component.rename(hidden)
    try:
        first_page = json.loads(call("dataset-backup-list", archive, "--limit", "2").stdout)
        assert first_page == {"check": "catalog_only", "archive_id": id_a,
                              "graphs": [None, "urn:empty"], "next_offset": 2}
        page_args = ("--offset", "2", "--expect-archive-id", id_a)
        assert json.loads(call("dataset-backup-list", archive, *page_args).stdout) == {
            **first_page, "graphs": ["urn:records"], "next_offset": None}
        assert not call("dataset-backup-list", receipt_archive, *page_args, code=4).stdout
        assert not call("dataset-backup-verify", archive, code=1).stdout
        assert not call("dataset-backup-verify", archive, "--with-graph-counts", code=1).stdout
        scoped = ("--graph", "<urn:records>", "--expect-archive-id", id_a)
        proof = {"status": "verified", "scope": "single_graph", "archive_id": id_a, "graph": "urn:records"}
        assert json.loads(call("dataset-backup-verify", archive, *scoped).stdout) == proof
        assert json.loads(call("dataset-backup-verify", archive, *scoped, "--with-triple-count").stdout) == {
            **proof, "triples": 1}
        empty_proof = json.loads(call("dataset-backup-verify", archive, "--graph", "<urn:empty>",
                                     "--expect-archive-id", id_a, "--with-triple-count").stdout)
        assert empty_proof == {**proof, "graph": "urn:empty", "triples": 0}
        assert not call("dataset-backup-verify", archive, "--graph", "<urn:records>",
                        "--with-triple-count", code=1).stdout
        assert not call("dataset-backup-verify", archive, "--graph", "DEFAULT",
                        "--expect-archive-id", id_b, "--with-triple-count", code=4).stdout
        assert not call("dataset-backup-verify", archive, "--graph", "DEFAULT",
                        "--expect-archive-id", id_a, "--with-triple-count", code=1).stdout
        assert not call("dataset-backup-verify", archive, "--graph", "DEFAULT", code=1).stdout
        assert not call("dataset-backup-verify", archive, "--graph", "DEFAULT",
                        "--expect-archive-id", id_b, code=4).stdout
        assert not call("dataset-backup-verify", receipt_archive, *scoped, code=4).stdout
        target = root / "recovered.ttl"
        target.write_text("previous\n")
        assert not call("dataset-backup-export", archive, "--graph", "DEFAULT", "--output", target,
                        code=1).stdout and target.read_text() == "previous\n"
        assert not call("dataset-backup-export", receipt_archive, *scoped, "--output", target,
                        code=4).stdout and target.read_text() == "previous\n"
        turtle = call("dataset-backup-export", archive, *scoped).stdout
        assert turtle == '<urn:s> <urn:p> "0012" .\n'
        backup_query = ("dataset-backup-query", archive, "-", *scoped)
        assert call(*backup_query, body="SELECT ?o { <urn:s> <urn:p> ?o }").stdout == '"0012"\n'
        assert call(*backup_query, body="ASK { GRAPH <urn:records> { ?s ?p ?o } }").stdout == "false\n"
        assert not call("dataset-backup-query", archive, "-", "--graph", "DEFAULT", code=1,
                        body="ASK { ?s ?p ?o }").stdout
        assert not call("dataset-backup-query", archive, "-", "--graph", "DEFAULT",
                        "--expect-archive-id", id_b, code=4, body="not SPARQL").stdout
        assert not call("dataset-backup-export", archive, *scoped, "--output", target).stdout
        assert target.read_text() == turtle
        assert not call("dataset-backup-export", archive, "--graph", "<urn:empty>").stdout
        assert not call("dataset-backup-export", archive, "--graph", "<urn:absent>", code=1).stdout
        assert not list(root.glob(".triplebit-export-*")) and not restored.exists()
    finally:
        hidden.rename(component)
    for flags in (("--offset", "1"), ("--limit", "101"), ("--expect-archive-id", ""),
                  ("--expect-archive-id", id_a, "--expect-archive-id", id_b),
                  ("--with-wal",)):
        assert not call("dataset-backup-list", archive, *flags, code=1).stdout
    assert (archive / "BACKUP").read_bytes() == backup_bytes
    print("Backup graph inventory pins archive pages without opening graph snapshots")
    counts = call("dataset-backup-verify", archive, "--expect-archive-id", id_a, "--with-graph-counts",
                  "--require-receipt-headroom", "1", "--restore-receipt-limit", "4096")
    assert json.loads(counts.stdout) == {
        "status": "verified", "archive_id": id_a, "graphs": 3, "required_receipt_headroom": 1,
        "receipt_usage_after_restore": {"used": 0, "limit": 4096, "remaining": 4096},
        "graph_counts": [{"graph": None, "triples": 1}, {"graph": "urn:empty", "triples": 0},
                         {"graph": "urn:records", "triples": 1}]}
    for flags in (
        ("--expect-archive-id", id_a, "--with-graph-counts", "--with-receipt-usage"),
        ("--graph", "DEFAULT", "--expect-archive-id", id_a),
        ("--graph", "DEFAULT", "--expect-archive-id", id_a, "--with-triple-count"),
    ):
        assert call(*verify, *flags, *budget).stdout == call(*verify, *flags).stdout
    assert not call(*verify, "--expect-archive-id", id_b, *budget, code=4).stdout
    call("dataset-backup-verify", archive, "--expect-archive-id", id_b, "--with-graph-counts", code=4)
    call("dataset-backup-verify", archive, "--with-graph-counts", "--with-graph-counts", code=1)
    print("Whole-archive inventory verifies all graph counts before reporting restore capacity")
    default_proof = {"status": "verified", "scope": "single_graph", "archive_id": id_a, "graph": None}
    assert json.loads(call("dataset-backup-verify", archive, "--graph", "DEFAULT").stdout) == default_proof
    for flags in (("<urn:absent>",), ("urn:records",), ("DEFAULT", "--expect-archive-id", ""),
                  ("DEFAULT", "--with-receipt-usage"), ("DEFAULT", "--expect-version", id_a),
                  ("DEFAULT", "--expect-archive-id", "--bogus")):
        assert not call("dataset-backup-verify", archive, "--graph", *flags, code=1).stdout
    print("Scoped archive verification checks only the reviewed graph and refuses stale archive IDs")
    assert call("dataset-backup-export", archive, "--graph", "DEFAULT").stdout == '<urn:s> <urn:p> "first"@en .\n'
    assert not call("dataset-backup-export", archive, "--graph", "DEFAULT", "--output",
                    archive / "BACKUP", code=1).stdout
    assert (archive / "BACKUP").read_bytes() == backup_bytes
    print("Archive Turtle export recovers only the selected graph without publishing a dataset")
    call("dataset-restore", archive, restored)
    assert contents(restored) == expected
    catalog = json.loads(call("dataset-list", restored, "--json").stdout)
    assert catalog["version"] != pinned and set(catalog["graphs"]) == {None, "urn:empty", "urn:records"}
    print("Versioned managed backups report the pinned source and leave no archive on stale or failed checks")


def shacl_numeric_ranges(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def numeric(value, datatype):
        return f'"{value}"^^<http://www.w3.org/2001/XMLSchema#{datatype}>'

    call("dataset-create")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:price> 9007199254740993.24999999999999999,
             9007199254740993.25, 9007199254740993.26, 9007199254740993.30 .
          <urn:item> <urn:qty> 1, 2, 4, 5, "NaN"^^xsd:double, "2", <urn:not-a-number> .
          <urn:linked> <urn:node-value> -1, 0, "INF"^^xsd:float .
        }
        GRAPH <urn:rules> {
          <urn:price-range> sh:targetNode <urn:item>; sh:path <urn:price>;
            sh:minInclusive 9007199254740993.25; sh:maxExclusive 9007199254740993.30 .
          <urn:qty-range> sh:targetNode <urn:item>; sh:path <urn:qty>;
            sh:minExclusive 1; sh:maxInclusive 4 .
          <urn:nonnegative> sh:targetObjectsOf <urn:node-value>; sh:minInclusive 0 .
          <urn:missing> sh:targetNode <urn:missing-item>; sh:path <urn:qty>;
            sh:minInclusive 0 .
        }
      }
    """)
    scope = ("<urn:live>", "<urn:rules>")
    eager = json.loads(call("dataset-validate", *scope, code=3).stdout)
    disk = json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8", code=3).stdout)
    assert eager == disk and eager["conforms"] is False
    groups = {}
    for result in eager["results"]:
        groups.setdefault(result["shape"], set()).add(
            (result["path"], result["constraint"], result["value"], result["expected"]))
    assert groups["<urn:price-range>"] == {
        ("<urn:price>", "minInclusive", numeric("9007199254740993.24999999999999999", "decimal"),
         numeric("9007199254740993.25", "decimal")),
        ("<urn:price>", "maxExclusive", numeric("9007199254740993.30", "decimal"),
         numeric("9007199254740993.30", "decimal")),
    }
    assert groups["<urn:qty-range>"] == {
        ("<urn:qty>", "minExclusive", numeric("1", "integer"), numeric("1", "integer")),
        ("<urn:qty>", "maxInclusive", numeric("5", "integer"), numeric("4", "integer")),
        *(( "<urn:qty>", constraint, term, numeric(bound, "integer"))
          for term in ('"2"', "<urn:not-a-number>", numeric("NaN", "double"))
          for constraint, bound in (("minExclusive", "1"), ("maxInclusive", "4"))),
    }
    assert groups["<urn:nonnegative>"] == {(None, "minInclusive", numeric("-1", "integer"), numeric("0", "integer"))}
    assert set(groups) == {"<urn:price-range>", "<urn:qty-range>", "<urn:nonnegative>"}
    assert len(eager["results"]) == sum(map(len, groups.values()))

    for i, (rule, error) in enumerate((
        ('sh:minInclusive "1"', "numeric literal"),
        ('sh:maxInclusive "NaN"^^xsd:double', "other than NaN"),
        ('sh:minExclusive "1.5"^^xsd:integer', "numeric literal"),
        ('sh:maxExclusive 1, 2', "must be a single value"),
    )):
        shape = f"<urn:bad:{i}>"
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {shape} {{ <urn:r> {rule} }} }}")
        failed = call("dataset-validate", "<urn:live>", shape, code=1)
        assert not failed.stdout and error in failed.stderr

    # Charge the actual token sizes for passing comparisons as well. Use one
    # shared long exact zero stored under many distinct focuses.
    zero = numeric("", "integer")
    term = numeric("0" * (65536 - len(zero) - len(numeric("0", "integer"))), "integer")
    assert len(term) + len(numeric("0", "integer")) == 65536
    nodes = " ".join(f"<urn:value:{i}>" for i in range(256))
    call("dataset-update", "-", body=f"""
      INSERT DATA {{
        GRAPH <urn:budget-rules> {{ <urn:r> sh:targetSubjectsOf <urn:num>; sh:path <urn:num>; sh:minInclusive 0 }}
      }};
      INSERT {{ GRAPH <urn:budget-data> {{ ?s <urn:num> {term} }} }} WHERE {{ VALUES ?s {{ {nodes} }} }}
    """)
    boundary = ("<urn:budget-data>", "<urn:budget-rules>")
    assert json.loads(call("dataset-validate", *boundary).stdout) == {"conforms": True, "results": []}
    before = (root / "HEAD").read_bytes()
    failed = call("dataset-update", "-", "--validate", *boundary, code=1, body=f"""
        INSERT DATA {{
          GRAPH <urn:budget-data> {{ <urn:overflow> <urn:num> {term} }}
          GRAPH <urn:also-staged> {{ <urn:a> <urn:b> <urn:c> }}
        }}
    """)
    assert not failed.stdout and "numeric checks exceed the supported byte budget" in failed.stderr
    assert (root / "HEAD").read_bytes() == before
    print("SHACL numeric ranges preserve exact value and limit terms in eager and disk modes and bound total work")


def shacl_property_pairs(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:first> <urn:common>, _:same, "01"^^xsd:integer, "label"@EN;
            <urn:second> <urn:common>, _:same, 1, "label"@en;
            <urn:third> <urn:extra>; <urn:blocked> <urn:common> .
          <urn:node> <urn:linked> <urn:node> .
          <urn:target> <urn:has> <urn:node>, "literal" .
        }
        GRAPH <urn:other> {
          <urn:item> <urn:first> <urn:unrelated>; <urn:blocked> <urn:unrelated> .
        }
        GRAPH <urn:rules> {
          <urn:pair> sh:targetNode <urn:item>, <urn:both-empty>;
            sh:path <urn:first>; sh:equals <urn:second>, <urn:first>; sh:disjoint <urn:blocked> .
          <urn:right-only> sh:targetNode <urn:item>; sh:path <urn:absent>; sh:equals <urn:third> .
          <urn:node-rule> sh:targetObjectsOf <urn:has>;
            sh:equals <urn:linked>; sh:disjoint <urn:linked> .
          <urn:self> sh:targetNode <urn:item>; sh:path <urn:blocked>; sh:disjoint <urn:blocked> .
        }
      }
    """)
    scope = ("<urn:live>", "<urn:rules>")
    a = json.loads(call("dataset-validate", *scope, code=3).stdout)
    b = json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8", code=3).stdout)
    assert a == b and not a["conforms"]
    rows = {(r["shape"], r["focus"], r["path"], r["constraint"], r["value"], r["expected"])
            for r in a["results"]}
    assert len(rows) == len(a["results"]) == 7
    assert rows == {
        *((("<urn:pair>", "<urn:item>", "<urn:first>", "equals",
            f'"{n}"^^<http://www.w3.org/2001/XMLSchema#integer>', "<urn:second>")) for n in ("01", "1")),
        ("<urn:pair>", "<urn:item>", "<urn:first>", "disjoint", "<urn:common>", "<urn:blocked>"),
        ("<urn:right-only>", "<urn:item>", "<urn:absent>", "equals", "<urn:extra>", "<urn:third>"),
        ("<urn:node-rule>", "<urn:node>", None, "disjoint", "<urn:node>", "<urn:linked>"),
        ("<urn:node-rule>", '"literal"', None, "equals", '"literal"', "<urn:linked>"),
        ("<urn:self>", "<urn:item>", "<urn:blocked>", "disjoint", "<urn:common>", "<urn:blocked>"),
    }, rows

    call("dataset-update", "-", body='INSERT DATA { GRAPH <urn:bad> { <urn:r> sh:disjoint "not a property" } }')
    invalid = call("dataset-validate", "<urn:live>", "<urn:bad>", code=1)
    assert not invalid.stdout and "comparison property IRI" in invalid.stderr

    # Count both sides of successful equals checks, even if one lexical term
    # is shared by every focus. This passes exactly at 16 MiB.
    value = '"' + "x" * (32768 - 2) + '"'
    targets = " ".join(f"<urn:pair-focus:{i}>" for i in range(256))
    boundary = ("<urn:pair-data>", "<urn:pair-rules>")
    call("dataset-update", "-", body=f"""
        INSERT DATA {{ GRAPH <urn:pair-rules> {{
            <urn:r> sh:targetSubjectsOf <urn:source>; sh:path <urn:source>; sh:equals <urn:copy> .
        }} }};
        INSERT {{ GRAPH <urn:pair-data> {{ ?s <urn:source> {value}; <urn:copy> {value} }} }}
        WHERE {{ VALUES ?s {{ {targets} }} }}
    """)
    assert json.loads(call("dataset-validate", *boundary).stdout) == {"conforms": True, "results": []}
    before = (root / "HEAD").read_bytes()
    failed = call("dataset-update", "-", "--validate", *boundary, code=1, body=f"""
       INSERT DATA {{
          GRAPH <urn:pair-data> {{ <urn:new> <urn:source> {value}; <urn:copy> {value} }}
          GRAPH <urn:staged> {{ <urn:a> <urn:b> <urn:c> }}
       }}
    """)
    assert not failed.stdout and "property pair checks exceed the supported byte budget" in failed.stderr
    assert (root / "HEAD").read_bytes() == before
    print("SHACL property pair reports agree across eager/disk readers and charge both sides of checks")


def shacl_property_order(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    live = ("<urn:live>", "<urn:order-rules>")
    call("dataset-create")
    call("dataset-update", "-", body="""
        INSERT DATA {
          GRAPH <urn:live> {
            <urn:item> <urn:lo> 9007199254740992, 9007199254740993;
                <urn:hi> 9007199254740992.0, 9007199254740993.0 .
            <urn:incomparable> <urn:lo> <urn:iri>, "NaN"^^xsd:double; <urn:hi> 2 .
            <urn:missing-right> <urn:lo> "one" .
            <urn:missing-left> <urn:hi> 2 .
            <urn:date> <urn:lo> "2026-01-02T02:00:00+02:00"^^xsd:dateTime;
                <urn:hi> "2026-01-02T00:00:00Z"^^xsd:dateTime,
                         "2026-01-02T01:00:00Z"^^xsd:dateTime .
            <urn:text> <urn:lo> "ar"; <urn:hi> "az" .
            <urn:inverse> <urn:hi> 2 .
            <urn:source> <urn:incoming> <urn:inverse> .
          }
          GRAPH <urn:unrelated> { <urn:missing-right> <urn:hi> 0 . }
          GRAPH <urn:order-rules> {
            <urn:strict> sh:targetNode <urn:item>, <urn:incomparable>, <urn:missing-right>,
                <urn:missing-left>, <urn:date>, <urn:text>;
                sh:path <urn:lo>; sh:lessThan <urn:hi> .
            <urn:inclusive> sh:targetNode <urn:item>, <urn:date>;
                sh:path <urn:lo>; sh:lessThanOrEquals <urn:hi> .
            <urn:self> sh:targetNode <urn:missing-left>; sh:path <urn:hi>;
                sh:lessThan <urn:hi>; sh:lessThanOrEquals <urn:hi> .
            <urn:inverse-rule> sh:targetNode <urn:inverse>;
                sh:path _:incoming; sh:lessThan <urn:hi> .
            _:incoming sh:inversePath <urn:incoming> .
          }
          GRAPH <urn:guard> { <urn:entry> <urn:lo> 1; <urn:hi> 2 . }
          GRAPH <urn:guard-rules> {
            <urn:entry-rule> sh:targetNode <urn:entry>;
                sh:path <urn:lo>; sh:lessThan <urn:hi> .
          }
        }
    """)
    eager = json.loads(call("dataset-validate", *live, code=3).stdout)
    assert eager == json.loads(call("dataset-validate", *live, "--graph-memory-mib", "8", code=3).stdout)
    xsd = "http://www.w3.org/2001/XMLSchema#"
    def typed(lexical, datatype):
        return f'"{lexical}"^^<{xsd}{datatype}>'
    i0, i1 = (typed(n, "integer") for n in ("9007199254740992", "9007199254740993"))
    d0, d1 = (typed(n, "decimal") for n in ("9007199254740992.0", "9007199254740993.0"))
    two = typed("2", "integer")
    rows = {(r["shape"], r["focus"], r["constraint"], r["value"], r["comparison_value"])
            for r in eager["results"]}
    assert not eager["conforms"] and len(rows) == len(eager["results"]) == 9, eager
    assert rows == {
        ("<urn:strict>", "<urn:item>", "lessThan", i0, d0),
        ("<urn:strict>", "<urn:item>", "lessThan", i1, d0),
        ("<urn:strict>", "<urn:item>", "lessThan", i1, d1),
        ("<urn:inclusive>", "<urn:item>", "lessThanOrEquals", i1, d0),
        ("<urn:strict>", "<urn:incomparable>", "lessThan", "<urn:iri>", two),
        ("<urn:strict>", "<urn:incomparable>", "lessThan", typed("NaN", "double"), two),
        ("<urn:strict>", "<urn:date>", "lessThan", typed("2026-01-02T02:00:00+02:00", "dateTime"),
         typed("2026-01-02T00:00:00Z", "dateTime")),
        ("<urn:self>", "<urn:missing-left>", "lessThan", two, two),
        ("<urn:inverse-rule>", "<urn:inverse>", "lessThan", "<urn:source>", two),
    }, eager
    assert all(r["expected"] == "<urn:hi>" for r in eager["results"])
    inverse = next(r for r in eager["results"] if r["shape"] == "<urn:inverse-rule>")
    assert inverse["inverse_predicate"] == "<urn:incoming>"

    for rule, error in (("sh:path <urn:lo>; sh:lessThan 3", "comparison property IRI"),
                        ("sh:lessThanOrEquals <urn:hi>", "require a property shape")):
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH <urn:bad> {{ <urn:r> {rule} }} }}")
        rejected = call("dataset-validate", "<urn:live>", "<urn:bad>", code=1)
        assert not rejected.stdout and error in rejected.stderr
        call("dataset-update", "-", body="DROP GRAPH <urn:bad>")

    guard = ("<urn:guard>", "<urn:guard-rules>")
    head = (root / "HEAD").read_bytes()
    data = call("dataset-export", "nquads").stdout
    rejected = call("dataset-update", "-", "--validate", *guard, code=3, body="""
        INSERT DATA { GRAPH <urn:guard> { <urn:entry> <urn:lo> 3 }
                      GRAPH <urn:unpublished> { <urn:a> <urn:b> <urn:c> } }""")
    assert not rejected.stdout and json.loads(rejected.stderr)["results"][0]["comparison_value"] == two
    assert (root / "HEAD").read_bytes() == head
    assert call("dataset-export", "nquads").stdout == data
    assert json.loads(call("dataset-validate", *guard).stdout) == {"conforms": True, "results": []}
    call("dataset-update", "-", "--validate", *guard, body="INSERT DATA { GRAPH <urn:guard> { <urn:entry> <urn:lo> 0 } }")
    assert (root / "HEAD").read_bytes() != head

    # Every focus conforms, but both retained terms and each comparison's two
    # operands must be charged. 128 x 4 x 32 KiB consumes exactly 16 MiB.
    low, high = ('"' + c * (32768 - 2) + '"' for c in "az")
    nodes = " ".join(f"<urn:ordered:{i}>" for i in range(128))
    cap = ("<urn:bulk>", "<urn:guard-rules>")
    call("dataset-update", "-", body=f"""
        INSERT {{ GRAPH <urn:bulk> {{ <urn:entry> <urn:has> ?s . ?s <urn:lo> {low}; <urn:hi> {high} }} }}
        WHERE {{ VALUES ?s {{ {nodes} }} }};
        INSERT DATA {{ GRAPH <urn:guard-rules> {{
            <urn:r> sh:targetObjectsOf <urn:has>; sh:path <urn:lo>; sh:lessThan <urn:hi> . }} }}
    """)
    assert json.loads(call("dataset-validate", *cap).stdout) == {"conforms": True, "results": []}
    head = (root / "HEAD").read_bytes()
    too_much = call("dataset-update", "-", "--validate", *cap, code=1, body=f"""
        INSERT DATA {{ GRAPH <urn:bulk> {{
            <urn:entry> <urn:has> <urn:new> . <urn:new> <urn:lo> {low}; <urn:hi> {high} . }} }}""")
    assert not too_much.stdout and "property pair checks exceed the supported byte budget" in too_much.stderr
    assert (root / "HEAD").read_bytes() == head
    print("SHACL ordering reports each failing property pair and preserves precision, graph scope, guarded rollback and byte bounds")


def shacl_literal_targets(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body="""
      CREATE GRAPH <urn:empty>;
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:first> <urn:answer> "01"^^xsd:integer .
          <urn:marker> <urn:marked> "01"^^xsd:integer .
          <urn:not-same-term> <urn:answer> 1 .
        }
        GRAPH <urn:archived> { <urn:wrong-scope> <urn:answer> "01"^^xsd:integer . }
        GRAPH <urn:ordered-rules> {
          <urn:by-number> sh:targetNode "01"^^xsd:integer ; sh:targetObjectsOf <urn:marked> ;
            sh:path [ sh:inversePath <urn:answer> ] ; sh:minCount 2 .
        }
        GRAPH <urn:absent-rules> {
          <urn:node> sh:targetNode "révision"@FR ; sh:nodeKind sh:IRI .
          <urn:outgoing> sh:targetNode "not linked" ; sh:path <urn:outgoing-predicate> ; sh:minCount 1 .
          <urn:lexical> sh:targetNode "not-a-number"^^xsd:integer ; sh:datatype xsd:integer .
          <urn:custom> sh:targetNode "opaque"^^<urn:custom-type> ; sh:nodeKind sh:Literal .
        }
        GRAPH <urn:invalid-rule> { <urn:rule> sh:targetNode _:local ; sh:nodeKind sh:IRI . }
      }
    """)
    initial = {"conforms": True, "results": []}
    literal = '"01"^^<http://www.w3.org/2001/XMLSchema#integer>'
    order_scope = ("<urn:live>", "<urn:ordered-rules>")
    read_report = json.loads(call("dataset-validate", *order_scope, code=3).stdout)
    assert not read_report["conforms"] and len(read_report["results"]) == 1, read_report
    one, = read_report["results"]
    assert one["path"].startswith("_:")
    assert one == {"path": one["path"], "shape": "<urn:by-number>", "focus": literal, "constraint": "minCount",
                   "count": 1, "bound": 2, "inverse_predicate": "<urn:answer>"}, read_report
    for options in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", *order_scope, *options, code=3).stdout) == read_report
        absent = json.loads(call("dataset-validate", "<urn:empty>", "<urn:absent-rules>", *options,
                                 code=3).stdout)
        rows = {r["shape"]: r for r in absent["results"]}
        assert not absent["conforms"] and len(absent["results"]) == len(rows) == 3, absent
        assert rows["<urn:node>"]["focus"] == rows["<urn:node>"]["value"] == '"révision"@fr'
        assert rows["<urn:node>"]["constraint"] == "nodeKind"
        assert rows["<urn:outgoing>"]["focus"] == '"not linked"' and rows["<urn:outgoing>"]["count"] == 0
        assert rows["<urn:outgoing>"]["constraint"] == "minCount"
        bad_number = '"not-a-number"^^<http://www.w3.org/2001/XMLSchema#integer>'
        assert rows["<urn:lexical>"]["focus"] == rows["<urn:lexical>"]["value"] == bad_number
        assert rows["<urn:lexical>"]["constraint"] == "datatype"
        bad = call("dataset-validate", "<urn:empty>", "<urn:invalid-rule>", *options, code=1)
        assert not bad.stdout and "sh:targetNode requires an IRI or literal" in bad.stderr

    call("dataset-update", "-", "--validate", *order_scope, body="""
      INSERT DATA { GRAPH <urn:live> { <urn:second> <urn:answer> "01"^^xsd:integer } }
    """)
    assert json.loads(call("dataset-validate", *order_scope).stdout) == initial
    before = (root / "HEAD").read_bytes(), call("dataset-export", "trig").stdout
    rejected = call("dataset-update", "-", "--validate", *order_scope, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:second> <urn:answer> "01"^^xsd:integer } };
      INSERT DATA { GRAPH <urn:must-not-publish> { <urn:extra> <urn:answer> "01"^^xsd:integer } }
    """, code=3)
    assert not rejected.stdout and json.loads(rejected.stderr) == read_report
    assert ((root / "HEAD").read_bytes(), call("dataset-export", "trig").stdout) == before
    print("SHACL explicit literal targets preserve term identity, empty-graph focus, deduplication and guarded rollback")



def shacl_sequence_paths(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    live, rules = "<urn:live>", "<urn:rules>"
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:via> _:contact, <urn:also>, <urn:archived>, "not a subject" .
          _:contact <urn:email> "valid" .
          <urn:also> <urn:email> "valid" .
          <urn:item> <urn:email> "wrong" .
          <urn:item> <urn:expected> "valid" .
          <urn:item> <urn:signal> "literal focus" .
        }
        GRAPH <urn:history> { <urn:archived> <urn:email> "wrong" . }
        GRAPH <urn:rules> {
          <urn:parent> sh:targetNode <urn:item>; sh:property <urn:contact-rule> .
          <urn:contact-rule> sh:path (<urn:via> <urn:email>);
              sh:minCount 1; sh:maxCount 1; sh:equals <urn:expected>; sh:hasValue "valid" .
          <urn:literal-rule> sh:targetObjectsOf <urn:signal>;
              sh:path (<urn:via> <urn:email>); sh:maxCount 0 .
        }
        GRAPH <urn:closed-rules> {
          <urn:closed> sh:targetNode <urn:item>; sh:closed true;
              sh:ignoredProperties (<urn:email> <urn:expected> <urn:signal>);
              sh:property <urn:seq> .
          <urn:seq> sh:path (<urn:via> <urn:email>); sh:minCount 1 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", live, rules, *opts).stdout) == clean
    closed = json.loads(call("dataset-validate", live, "<urn:closed-rules>", code=3).stdout)
    assert not closed["conforms"] and len(closed["results"]) == 4
    assert all(r["constraint"] == "closed" and r["path"] == "<urn:via>" for r in closed["results"])

    # One duplicate route may disappear without invalidating cardinality.
    call("dataset-update", "-", "--validate", live, rules,
         body='DELETE DATA { GRAPH <urn:live> { <urn:also> <urn:email> "valid" } }')
    before = (root / "HEAD").read_bytes()
    before_rdf = call("dataset-export", "nquads").stdout
    guarded = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      INSERT DATA {
        GRAPH <urn:live> { <urn:also> <urn:email> "different" . }
        GRAPH <urn:unpublished> { <urn:other> <urn:in> <urn:transaction> . }
      }
    """)
    report = json.loads(guarded.stderr)
    assert not guarded.stdout and not report["conforms"]
    assert len(report["results"]) == 2
    seq = next(r for r in report["results"] if r["constraint"] == "maxCount")
    assert seq["shape"] == "<urn:contact-rule>" and seq["focus"] == "<urn:item>"
    assert seq["count"] == 2 and seq["bound"] == 1 and seq["path"].startswith("_:")
    eq = next(r for r in report["results"] if r["constraint"] == "equals")
    assert eq["value"] == '"different"' and eq["expected"] == "<urn:expected>" and eq["path"] == seq["path"]
    assert (root / "HEAD").read_bytes() == before and call("dataset-export", "nquads").stdout == before_rdf
    version = json.loads(call("dataset-list", "--json").stdout)["version"]
    pinned = json.loads(call("dataset-validate", live, rules, "--expect-version", version).stdout)
    assert pinned == {**clean, "version": version, "data_graph": "urn:live", "shapes_graph": "urn:rules"}

    invalid_paths = [
        "(<urn:via>)",
        "(<urn:via> <urn:email> <urn:c> <urn:d> <urn:e>)",
        "_:head . _:head rdf:first <urn:via>; rdf:rest _:tail . "
        "_:tail rdf:first <urn:email>; rdf:rest _:head",
        "_:head . _:head rdf:first <urn:via>; rdf:rest _:tail . "
        "_:tail rdf:first <urn:email>; rdf:rest rdf:nil; "
        "<http://www.w3.org/2000/01/rdf-schema#label> \"annotated\"",
        '(<urn:via> "email")',
        "(<urn:via> [sh:alternativePath (<urn:a> <urn:b>)])",
        "(<urn:via> [sh:inversePath <urn:email>; a sh:PropertyShape])",
        "(<urn:via> [sh:inversePath <urn:email>; <http://www.w3.org/2000/01/rdf-schema#label> \"annotated\"])",
        "_:head . _:head rdf:first <urn:via>; rdf:rest _:head",
        "_:head . _:head rdf:first <urn:via>; rdf:rest <urn:tail> . "
        "<urn:tail> rdf:first <urn:email>; rdf:rest rdf:nil",
    ]
    for n, path in enumerate(invalid_paths):
        graph = f"<urn:invalid-sequence:{n}>"
        call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {graph} {{
          <urn:rule> sh:targetNode <urn:item>; sh:minCount 0; sh:path {path} .
        }} }}""")
        invalid = call("dataset-validate", live, graph, code=1)
        assert not invalid.stdout and "require two to four predicate IRIs" in invalid.stderr

    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:route> _:left, <urn:right>, <urn:foreign>, "literal" .
          _:left <urn:next> <urn:hub> .
          <urn:right> <urn:next> <urn:hub>, "dead end" .
          <urn:hub> <urn:loop> <urn:hub>; <urn:result> "shared" .
        }
        GRAPH <urn:history> {
          <urn:foreign> <urn:next> <urn:hub> .
          <urn:hub> <urn:result> "outside selected graph" .
        }
        GRAPH <urn:long-rules> {
          <urn:three> sh:targetNode <urn:item>;
              sh:path (<urn:route> <urn:next> <urn:result>); sh:minCount 1; sh:maxCount 1 .
          <urn:four> sh:targetNode <urn:item>;
              sh:path (<urn:route> <urn:next> <urn:loop> <urn:result>); sh:minCount 1; sh:maxCount 1 .
          <urn:four-revisited> sh:targetNode <urn:hub>;
              sh:path (<urn:loop> <urn:loop> <urn:loop> <urn:result>); sh:hasValue "shared" .
        }
      }
    """)
    long_rules = "<urn:long-rules>"
    long_rdf = call("dataset-export", "nquads").stdout
    long_head = (root / "HEAD").read_bytes()
    for opts in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call("dataset-validate", live, long_rules, *opts).stdout) == clean
    denied = call("dataset-update", "-", "--validate", live, long_rules, code=3, body="""
        INSERT DATA {
          GRAPH <urn:live> { <urn:hub> <urn:result> "extra" }
          GRAPH <urn:unpublished> { <urn:c> <urn:touch> <urn:other-graph> }
        }
    """)
    bad = json.loads(denied.stderr)
    assert not denied.stdout and not bad["conforms"] and len(bad["results"]) == 2
    assert {r["shape"] for r in bad["results"]} == {"<urn:three>", "<urn:four>"}
    for r in bad["results"]:
        shape_path = next(line.split()[2] for line in long_rdf.splitlines()
                          if line.startswith(r["shape"] + " <http://www.w3.org/ns/shacl#path> "))
        assert (r["path"], r["constraint"], r["count"], r["bound"]) == (shape_path, "maxCount", 2, 1)
    assert (root / "HEAD").read_bytes() == long_head and call("dataset-export", "nquads").stdout == long_rdf
    print("SHACL flat three- and four-step sequences preserve RDF identity, graph scope and guarded rollback")

    # Charge all matches even when each focus conforms and all use the same
    # source RDF term. Include intermediate tokens in the fixed byte budget.
    foci = [f"<urn:sequence-focus:{i}>" for i in range(256)]
    long_value = '"' + ("x" * 65528) + '"'
    scope = ("<urn:sequence-budget>", "<urn:sequence-budget-rules>")
    edges = "\n".join(f"{focus} <urn:via> <urn:hub> ." for focus in foci[:-1])
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{ {edges} <urn:hub> <urn:stage> <urn:next-hub> . <urn:next-hub> <urn:email> {long_value} . }}
      GRAPH {scope[1]} {{
        <urn:budget> sh:targetSubjectsOf <urn:via>; sh:path (<urn:via> <urn:stage> <urn:email>); sh:minCount 1 .
      }}
    }}""")
    assert json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8").stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1,
                     body=f"INSERT DATA {{ GRAPH {scope[0]} {{ {foci[-1]} <urn:via> <urn:hub> }} }}")
    assert not exhausted.stdout and "sequence path checks exceed the supported edge or byte budget" in exhausted.stderr
    assert (root / "HEAD").read_bytes() == old_head
    # Use short terms so the edge limit, not the byte limit, is reached first.
    scope = ("<urn:edge-budget>", "<urn:edge-budget-rules>")
    subjects = "\n".join(f"<urn:focus:{i}> <urn:via> <urn:hub> ." for i in range(446))
    terminals = ", ".join(f"<urn:term:{i}>" for i in range(447))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{ {subjects} <urn:hub> <urn:email> {terminals} . }}
      GRAPH {scope[1]} {{
        <urn:budget> sh:targetSubjectsOf <urn:via>; sh:path (<urn:via> <urn:email>); sh:minCount 1 .
      }}
    }}""")
    assert json.loads(call("dataset-validate", *scope).stdout) == clean  # 446 * 448 edges
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1,
                     body=f"INSERT DATA {{ GRAPH {scope[0]} {{ <urn:focus:446> <urn:via> <urn:hub> }} }}")
    assert not exhausted.stdout and "sequence path checks exceed the supported edge or byte budget" in exhausted.stderr
    assert (root / "HEAD").read_bytes() == old_head
    print("SHACL two-predicate sequences count distinct terminals and guard graph scope and budgets")


def shacl_mixed_sequences(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
    live, rules = "<urn:mixed-live>", "<urn:mixed-rules>"

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:mixed-live> {
          <urn:item> <urn:p> "shared", "other" .
          _:branch <urn:q> "shared"; <urn:loop> <urn:hub>; <urn:r> "answer" .
          <urn:branch> <urn:q> "other"; <urn:loop> <urn:hub>; <urn:r> "answer" .
          <urn:hub> <urn:r> "answer" .
        }
        GRAPH <urn:foreign> {
          <urn:outsider> <urn:q> "shared"; <urn:r> "wrong graph" .
          <urn:hub> <urn:r> "wrong graph" .
        }
        GRAPH <urn:mixed-rules> {
          <urn:two> sh:targetNode <urn:item>; sh:path (<urn:p> [sh:inversePath <urn:q>]);
              sh:minCount 2; sh:maxCount 2; sh:hasValue <urn:branch> .
          <urn:three> sh:targetNode <urn:item>; sh:path (<urn:p> [sh:inversePath <urn:q>] <urn:r>);
              sh:minCount 1; sh:maxCount 1; sh:hasValue "answer" .
          <urn:four> sh:targetNode <urn:item>;
              sh:path (<urn:p> [sh:inversePath <urn:q>] <urn:loop> <urn:r>);
              sh:minCount 1; sh:maxCount 1; sh:hasValue "answer" .
          <urn:starts-inverse> sh:targetObjectsOf <urn:p>;
              sh:path ([sh:inversePath <urn:q>] <urn:r>); sh:minCount 1; sh:maxCount 1 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for flags in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call("dataset-validate", live, rules, *flags).stdout) == clean
    before, rdf = (root / "HEAD").read_bytes(), call("dataset-export", "nquads").stdout
    denied = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      INSERT DATA {
        GRAPH <urn:mixed-live> { <urn:hub> <urn:r> "another answer" }
        GRAPH <urn:unpublished> { <urn:a> <urn:b> <urn:c> }
      }
    """)
    report = json.loads(denied.stderr)
    assert not denied.stdout and not report["conforms"] and len(report["results"]) == 1
    result, = report["results"]
    path, = [row.split()[2] for row in rdf.splitlines()
             if row.startswith("<urn:four> <http://www.w3.org/ns/shacl#path> ")]
    assert (result["shape"], result["path"], result["constraint"], result["count"], result["bound"]) == (
        "<urn:four>", path, "maxCount", 2, 1)
    assert (root / "HEAD").read_bytes() == before and call("dataset-export", "nquads").stdout == rdf

    budget_data, budget_rules = "<urn:mixed-budget>", "<urn:mixed-budget-rules>"
    literal = '"' + ("x" * 65528) + '"'
    foci = " ".join(f"<urn:mixed-focus:{i}> <urn:p> <urn:hub> ." for i in range(255))
    call("dataset-update", "-", body=f"""
      INSERT DATA {{
        GRAPH {budget_data} {{ {foci} <urn:hub> <urn:stage> {literal} . <urn:value> <urn:q> {literal} . }}
        GRAPH {budget_rules} {{
          <urn:budget-rule> sh:targetSubjectsOf <urn:p>;
             sh:path (<urn:p> <urn:stage> [sh:inversePath <urn:q>]); sh:hasValue <urn:value> .
        }}
      }}
    """)
    assert json.loads(call("dataset-validate", budget_data, budget_rules, "--graph-memory-mib", "1").stdout) == clean
    before = (root / "HEAD").read_bytes()
    over = call("dataset-update", "-", "--validate", budget_data, budget_rules, code=1, body=f"""
      INSERT DATA {{
        GRAPH {budget_data} {{ <urn:mixed-focus:255> <urn:p> <urn:hub> . }}
        GRAPH <urn:unpublished> {{ <urn:x> <urn:y> <urn:z> . }}
      }}
    """)
    assert not over.stdout and "sequence path checks exceed the supported edge or byte budget" in over.stderr
    assert (root / "HEAD").read_bytes() == before
    assert "<urn:unpublished>" not in call("dataset-export", "nquads").stdout
    print("SHACL mixed-direction sequences preserve literal intermediates, graph scope and guarded rollback")


def shacl_alternative_paths(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    live, rules = "<urn:live>", "<urn:rules>"
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:a> <urn:email> "same"; <urn:backup> "same"; <urn:expected> "same" .
          <urn:b> <urn:backup> "other"; <urn:expected> "other" .
          <urn:c> <urn:email> _:contact; <urn:backup> _:contact; <urn:expected> _:contact .
          <urn:d> <urn:signal> "literal" .
          <urn:n> <urn:email> "01"^^<http://www.w3.org/2001/XMLSchema#integer>;
                  <urn:backup> "1"^^<http://www.w3.org/2001/XMLSchema#integer> .
        }
        GRAPH <urn:archive> { <urn:a> <urn:email> "archive" . }
        GRAPH <urn:rules> {
          <urn:main> sh:targetNode <urn:a>, <urn:b>, <urn:c>;
              sh:path _:choice; sh:minCount 1; sh:maxCount 1; sh:equals <urn:expected> .
          _:choice sh:alternativePath (<urn:email> <urn:backup>) .
          <urn:literal> sh:targetObjectsOf <urn:signal>; sh:path _:choice; sh:maxCount 0 .
          <urn:numbers> sh:targetNode <urn:n>; sh:path _:choice; sh:minCount 2; sh:maxCount 2 .
        }
        GRAPH <urn:closed-rules> {
          <urn:parent> sh:targetNode <urn:a>; sh:closed true;
              sh:ignoredProperties (<urn:expected>); sh:property <urn:contact> .
          <urn:contact> sh:path [sh:alternativePath (<urn:email> <urn:backup>)]; sh:minCount 1 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", live, rules, *opts).stdout) == clean
    closed = json.loads(call("dataset-validate", live, "<urn:closed-rules>", code=3).stdout)
    assert not closed["conforms"] and len(closed["results"]) == 2
    assert {r["path"] for r in closed["results"] if r["constraint"] == "closed"} == {
        "<urn:email>", "<urn:backup>"}

    call("dataset-update", "-", "--validate", live, rules,
         body='DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:email> "same" } }')
    before = (root / "HEAD").read_bytes()
    before_rdf = call("dataset-export", "nquads").stdout
    rejected = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      INSERT DATA {
        GRAPH <urn:live> { <urn:a> <urn:email> "new" . }
        GRAPH <urn:unpublished> { <urn:uncommitted> <urn:in> <urn:transaction> . }
      }
    """)
    assert not rejected.stdout
    report = json.loads(rejected.stderr)
    assert not report["conforms"] and len(report["results"]) == 2
    cardinality = next(r for r in report["results"] if r["constraint"] == "maxCount")
    assert cardinality["path"].startswith("_:") and "inverse_predicate" not in cardinality
    assert cardinality["count"] == 2 and cardinality["bound"] == 1 and cardinality["focus"] == "<urn:a>"
    pair = next(r for r in report["results"] if r["constraint"] == "equals")
    assert pair["path"] == cardinality["path"] and pair["value"] == '"new"'
    assert (root / "HEAD").read_bytes() == before and call("dataset-export", "nquads").stdout == before_rdf
    missing = call("dataset-update", "-", "--validate", live, rules, code=3,
                   body='DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:backup> "same" } }')
    assert any(r["constraint"] == "minCount" and r["count"] == 0 for r in json.loads(missing.stderr)["results"])
    assert (root / "HEAD").read_bytes() == before

    invalid_paths = [
        "[sh:alternativePath (<urn:email>)]",
        "[sh:alternativePath (<urn:email> <urn:backup> <urn:third> <urn:fourth> <urn:fifth>)]",
        "[sh:alternativePath (<urn:email> <urn:backup> <urn:third> (<urn:via> <urn:fourth>))]",
        '[sh:alternativePath (<urn:email> "literal")]',
        "[sh:alternativePath (<urn:email> [sh:oneOrMorePath <urn:backup>])]",
        "[sh:alternativePath (<urn:email> [sh:inversePath <urn:backup>; a sh:PropertyShape])]",
        "[sh:alternativePath (<urn:email> <urn:backup>); sh:inversePath <urn:email>]",
        "[sh:alternativePath (<urn:email> <urn:backup>); a sh:PropertyShape]",
        "<urn:named> . <urn:named> sh:alternativePath (<urn:email> <urn:backup>)",
        "_:path . _:path sh:alternativePath _:cycle . _:cycle rdf:first <urn:email>; rdf:rest _:cycle",
        "[sh:alternativePath (<urn:email> <urn:backup>), (<urn:backup> <urn:email>)]",
        "[sh:alternativePath (<urn:email> <urn:backup>)] . _:unused sh:alternativePath (<urn:s> <urn:t>)",
    ]
    for n, path in enumerate(invalid_paths):
        graph = f"<urn:invalid-alternative:{n}>"
        call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {graph} {{
          <urn:rule> sh:targetNode <urn:a>; sh:minCount 0; sh:path {path} .
        }} }}""")
        invalid = call("dataset-validate", live, graph, code=1)
        assert not invalid.stdout and "unsupported or invalid SHACL" in invalid.stderr

    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:a> <urn:third> "same"; <urn:fourth> "same" .
          <urn:onlyThird> <urn:third> _:contact .
          <urn:onlyFourth> <urn:fourth> "词"@zh .
          <urn:all> <urn:email> "same"; <urn:backup> "same"; <urn:third> "same"; <urn:fourth> "same" .
        }
        GRAPH <urn:archive> { <urn:a> <urn:third> "archive-only"; <urn:fourth> "archive-only" . }
        GRAPH <urn:many-rules> {
          <urn:three> sh:targetNode <urn:a>, <urn:onlyThird>;
              sh:path [sh:alternativePath (<urn:email> <urn:backup> <urn:third>)]; sh:minCount 1; sh:maxCount 1 .
          <urn:four> sh:targetNode <urn:a>, <urn:onlyFourth>;
              sh:path _:long; sh:minCount 1; sh:maxCount 1 .
          _:long sh:alternativePath (<urn:email> <urn:backup> <urn:third> <urn:fourth>) .
        }
        GRAPH <urn:many-closed-rules> {
          <urn:closed> sh:targetNode <urn:all>; sh:closed true; sh:property <urn:contact> .
          <urn:contact> sh:path [sh:alternativePath (<urn:email> <urn:backup> <urn:third> <urn:fourth>)]; sh:minCount 1 .
        }
      }
    """)
    many = "<urn:many-rules>"
    many_head = (root / "HEAD").read_bytes()
    many_rdf = call("dataset-export", "nquads").stdout
    for opts in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call("dataset-validate", live, many, *opts).stdout) == clean
        closed = json.loads(call("dataset-validate", live, "<urn:many-closed-rules>", *opts, code=3).stdout)
        assert not closed["conforms"] and len(closed["results"]) == 4
        assert {r["path"] for r in closed["results"] if r["constraint"] == "closed"} == {
            "<urn:email>", "<urn:backup>", "<urn:third>", "<urn:fourth>"}
    denied = call("dataset-update", "-", "--validate", live, many, code=3, body="""
      INSERT DATA {
        GRAPH <urn:live> { <urn:a> <urn:fourth> "extra" . }
        GRAPH <urn:unpublished> { <urn:uncommitted> <urn:in> <urn:transaction> . }
      }
    """)
    bad = json.loads(denied.stderr)
    assert not denied.stdout and not bad["conforms"]
    r, = bad["results"]
    original_path = next(line.split()[2] for line in many_rdf.splitlines()
                         if line.startswith("<urn:four> <http://www.w3.org/ns/shacl#path> "))
    assert (r["shape"], r["focus"], r["path"], r["constraint"], r["count"], r["bound"]) == (
        "<urn:four>", "<urn:a>", original_path, "maxCount", 2, 1)
    assert (root / "HEAD").read_bytes() == many_head and call("dataset-export", "nquads").stdout == many_rdf
    print("SHACL flat three- and four-branch alternatives preserve set union, closed scope and guarded rollback")

    # 64 foci x 4 branches x 65530 bytes; the same literal on every branch
    # still consumes four matched edges, although it is one cardinality value.
    scope = ("<urn:alternative-budget>", "<urn:alternative-budget-rules>")
    value = '"' + ("x" * 65528) + '"'
    def four_edges(i):
        return f"<urn:budget:{i}> <urn:p> {value}; <urn:q> {value}; <urn:r> {value}; <urn:s> {value} ."
    # Store each branch incrementally to avoid parser size limits.
    for start in range(0, 64, 8):
        batch = "\n".join(four_edges(i) for i in range(start, start + 8))
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {scope[0]} {{ {batch} }} }}")
    call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {scope[1]} {{
      <urn:budget> sh:targetSubjectsOf <urn:p>; sh:path [sh:alternativePath (<urn:p> <urn:q> <urn:r> <urn:s>)];
                   sh:minCount 1; sh:maxCount 1 .
    }} }}""")
    assert json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8").stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1,
                     body=f"INSERT DATA {{ GRAPH {scope[0]} {{ {four_edges(64)} }} }}")
    assert not exhausted.stdout and "alternative path checks exceed the supported edge or byte budget" in exhausted.stderr, exhausted
    assert (root / "HEAD").read_bytes() == old_head
    # 449 shapes each see 445 short edges. One extra edge, traversed by
    # all 449 shapes, exceeds the edge cap without adding a distinct term.
    scope = ("<urn:alternative-edges>", "<urn:alternative-edge-rules>")
    p_values = ", ".join(f"<urn:v:{i}>" for i in range(225))
    q_values = ", ".join(f"<urn:v:{i}>" for i in range(220))
    def rule(i):
        return f"<urn:shared:{i}> sh:targetNode <urn:hub>; sh:path _:choice; sh:minCount 225 ."
    rules_449 = "\n".join(rule(i) for i in range(449))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{ <urn:hub> <urn:p> {p_values}; <urn:q> {q_values} . }}
      GRAPH {scope[1]} {{
        _:choice sh:alternativePath (<urn:p> <urn:q>) .
        {rules_449}
      }}
    }}""")
    assert json.loads(call("dataset-validate", *scope).stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
      INSERT DATA {{ GRAPH {scope[0]} {{ <urn:hub> <urn:q> <urn:v:220> . }} }}
    """)
    assert not exhausted.stdout and "alternative path checks exceed the supported edge or byte budget" in exhausted.stderr, exhausted
    assert (root / "HEAD").read_bytes() == old_head
    print("SHACL two-predicate alternatives preserve RDF identity, graph scope and guarded rollback")


def shacl_mixed_alternatives(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
    live, rules = "<urn:mixed-live>", "<urn:mixed-rules>"

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:mixed-live> {
          <urn:item> <urn:p> <urn:friend>; <urn:q> <urn:second>; <urn:signal> "focus" .
          <urn:friend> <urn:back> <urn:item>, "focus" .
          <urn:second> <urn:back2> <urn:item> .
        }
        GRAPH <urn:foreign> {
          <urn:item> <urn:p> <urn:wrong-outgoing> .
          <urn:outsider> <urn:back> <urn:item>, "focus"; <urn:back2> <urn:item> .
        }
        GRAPH <urn:mixed-rules> {
          <urn:two> sh:targetNode <urn:item>;
            sh:path [sh:alternativePath (<urn:p> [sh:inversePath <urn:back>])];
            sh:minCount 1; sh:maxCount 1; sh:hasValue <urn:friend> .
          <urn:three> sh:targetNode <urn:item>;
            sh:path [sh:alternativePath (<urn:p> <urn:q> [sh:inversePath <urn:back>])];
            sh:minCount 2; sh:maxCount 2 .
          <urn:four> sh:targetNode <urn:item>;
            sh:path _:choice; sh:minCount 2; sh:maxCount 2 .
          _:choice sh:alternativePath (<urn:p> [sh:inversePath <urn:back>] <urn:q> [sh:inversePath <urn:back2>]) .
          <urn:literal> sh:targetObjectsOf <urn:signal>;
            sh:path [sh:alternativePath (<urn:p> [sh:inversePath <urn:back>])];
            sh:hasValue <urn:friend>; sh:maxCount 1 .
        }
        GRAPH <urn:closed-rules> {
          <urn:closed> sh:targetNode <urn:item>; sh:closed true;
            sh:ignoredProperties (<urn:q> <urn:signal>); sh:property <urn:union> .
          <urn:union> sh:path [sh:alternativePath (<urn:p> [sh:inversePath <urn:back>])]; sh:minCount 1 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for flags in ((), ("--graph-memory-mib", "1")):
        assert json.loads(call("dataset-validate", live, rules, *flags).stdout) == clean
        report = json.loads(call("dataset-validate", live, "<urn:closed-rules>", *flags, code=3).stdout)
        result, = report["results"]
        assert (result["constraint"], result["path"], result["focus"]) == ("closed", "<urn:p>", "<urn:item>")
    head = (root / "HEAD").read_bytes()
    rdf = call("dataset-export", "nquads").stdout
    denied = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      INSERT DATA {
        GRAPH <urn:mixed-live> { <urn:new> <urn:back2> <urn:item> }
        GRAPH <urn:unpublished> { <urn:a> <urn:b> <urn:c> }
      }
    """)
    report = json.loads(denied.stderr)
    assert not denied.stdout and not report["conforms"]
    result, = report["results"]
    path, = [row.split()[2] for row in rdf.splitlines()
             if row.startswith("<urn:four> <http://www.w3.org/ns/shacl#path> ")]
    assert (result["shape"], result["path"], result["constraint"], result["count"], result["bound"]) == (
        "<urn:four>", path, "maxCount", 3, 2)
    assert "inverse_predicate" not in result
    assert (root / "HEAD").read_bytes() == head and call("dataset-export", "nquads").stdout == rdf

    # 449 * (225 outgoing + 220 incoming) matches under the shared cap.
    # The staged edge is already an outgoing terminal, but still costs one match per shape.
    scope = ("<urn:mixed-budget>", "<urn:mixed-budget-rules>")
    outward = ", ".join(f"<urn:v:{i}>" for i in range(225))
    inward = " ".join(f"<urn:v:{i}> <urn:q> <urn:hub> ." for i in range(220))
    alternatives = " ".join(f"<urn:choice:{i}> sh:targetNode <urn:hub>; sh:path _:alt; sh:minCount 225 ."
                            for i in range(449))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{ <urn:hub> <urn:p> {outward} . {inward} }}
      GRAPH {scope[1]} {{
        _:alt sh:alternativePath (<urn:p> _:inverse) .
        _:inverse sh:inversePath <urn:q> .
        {alternatives}
      }}
    }}""")
    assert json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "1").stdout) == clean
    head = (root / "HEAD").read_bytes()
    denied = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
      INSERT DATA {{
        GRAPH {scope[0]} {{ <urn:v:220> <urn:q> <urn:hub> }}
        GRAPH <urn:unpublished> {{ <urn:x> <urn:y> <urn:z> }}
      }}
    """)
    assert not denied.stdout and "alternative path checks exceed the supported edge or byte budget" in denied.stderr
    assert (root / "HEAD").read_bytes() == head

    # Separate inverse-only rules and mixed alternatives share incoming work:
    # (449 + 460) * 220 = 199,980; an extra inverse-only edge crosses only that cap.
    singles = " ".join(f"<urn:single:{i}> sh:targetNode <urn:direct-hub>; "
                       "sh:path _:direct; sh:minCount 220 ." for i in range(460))
    direct = " ".join(f"<urn:v:{i}> <urn:direct> <urn:direct-hub> ." for i in range(220))
    call("dataset-update", "-", body=f"""
      INSERT DATA {{
        GRAPH {scope[0]} {{ {direct} }}
        GRAPH {scope[1]} {{ {singles} _:direct sh:inversePath <urn:direct> . }}
      }}
    """)
    assert json.loads(call("dataset-validate", *scope).stdout) == clean
    head = (root / "HEAD").read_bytes()
    denied = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
      INSERT DATA {{
        GRAPH {scope[0]} {{ <urn:v:220> <urn:direct> <urn:direct-hub> }}
        GRAPH <urn:unpublished> {{ <urn:x> <urn:y> <urn:z> }}
      }}
    """)
    assert not denied.stdout and "inverse path checks exceed the supported edge or byte budget" in denied.stderr, denied
    assert (root / "HEAD").read_bytes() == head
    assert "<urn:unpublished>" not in call("dataset-export", "nquads").stdout
    print("SHACL mixed-direction alternatives deduplicate branches, enforce both budgets and preserve guarded rollback")


def shacl_repeating_path(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    live, rules = "<urn:live>", "<urn:rules>"
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:a> <urn:link> <urn:b>, <urn:c> .
          <urn:b> <urn:link> _:shared .
          <urn:c> <urn:link> _:shared .
          _:shared <urn:link> <urn:a>, "leaf" .
          <urn:z> <urn:link> "terminal" .
          <urn:signal> <urn:marks> "literal focus" .
        }
        GRAPH <urn:archive> {
          <urn:a> <urn:link> <urn:archive-only> .
          <urn:b> <urn:link> <urn:archive-only> .
        }
        GRAPH <urn:rules> {
          <urn:main> sh:targetNode <urn:a>; sh:path _:reach; sh:minCount 5; sh:maxCount 5;
                     sh:hasValue <urn:a>, "leaf" .
          _:reach sh:oneOrMorePath <urn:link> .
          <urn:terminal> sh:targetNode <urn:z>; sh:path _:reach;
                         sh:maxCount 1; sh:hasValue "terminal" .
          <urn:empty> sh:targetNode <urn:absent>; sh:path _:reach; sh:maxCount 0 .
          <urn:literal> sh:targetObjectsOf <urn:marks>; sh:path _:reach; sh:maxCount 0 .
        }
        GRAPH <urn:closed-repeat> {
          <urn:closed> sh:targetNode <urn:a>; sh:closed true; sh:property <urn:repeating> .
          <urn:repeating> sh:path [sh:oneOrMorePath <urn:link>]; sh:minCount 5 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", live, rules, *opts).stdout) == clean
    closed = json.loads(call("dataset-validate", live, "<urn:closed-repeat>", code=3).stdout)
    assert not closed["conforms"] and len(closed["results"]) == 2
    assert all(r["constraint"] == "closed" and r["path"] == "<urn:link>" for r in closed["results"])

    before = (root / "HEAD").read_bytes()
    rdf = call("dataset-export", "nquads").stdout
    rejected = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:link> <urn:c> } };
      INSERT DATA { GRAPH <urn:unpublished> { <urn:uncommitted> <urn:in> <urn:txn> } }
    """)
    assert not rejected.stdout
    report = json.loads(rejected.stderr)
    assert not report["conforms"] and len(report["results"]) == 1
    violation, = report["results"]
    assert violation["constraint"] == "minCount" and violation["focus"] == "<urn:a>"
    assert violation["count"] == 4 and violation["bound"] == 5 and violation["path"].startswith("_:")
    assert "inverse_predicate" not in violation
    assert (root / "HEAD").read_bytes() == before and call("dataset-export", "nquads").stdout == rdf
    call("dataset-update", "-", "--validate", live, rules, body="""
      INSERT DATA { GRAPH <urn:elsewhere> { <urn:z> <urn:link> <urn:ignored> } }
    """)

    invalid_paths = [
        '[sh:oneOrMorePath "literal"]',
        "[sh:oneOrMorePath [sh:oneOrMorePath <urn:link>]]",
        "[sh:oneOrMorePath <urn:link>, <urn:second>]",
        "[sh:oneOrMorePath <urn:link>; sh:inversePath <urn:link>]",
        "[sh:oneOrMorePath <urn:link>; sh:alternativePath (<urn:link> <urn:second>)]",
        "[sh:oneOrMorePath <urn:link>; rdf:first <urn:link>; rdf:rest rdf:nil]",
        "[sh:oneOrMorePath <urn:link>; a sh:PropertyShape]",
        "<urn:named> . <urn:named> sh:oneOrMorePath <urn:link>",
        "[sh:oneOrMorePath <urn:link>] . _:unused sh:oneOrMorePath <urn:link>",
        "_:self . _:self sh:oneOrMorePath _:self",
    ]
    for n, path in enumerate(invalid_paths):
        graph = f"<urn:invalid-repeating:{n}>"
        call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {graph} {{
          <urn:rule> sh:targetNode <urn:a>; sh:minCount 0; sh:path {path} .
        }} }}""")
        invalid = call("dataset-validate", live, graph, code=1)
        assert not invalid.stdout and "unsupported or invalid SHACL" in invalid.stderr

    # Each witness path reaches the same literal twice. Charge all four
    # matched edges, even though the two copies collapse to one RDF value.
    scope = ("<urn:repeat-bytes>", "<urn:repeat-byte-rules>")
    value = '"' + ("x" * 65498) + '"'
    byte_rules = "\n".join(f"<urn:r:{i}> sh:targetNode <urn:hub>; sh:path _:reach; sh:minCount 3; sh:maxCount 3 ."
                           for i in range(128))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{
        <urn:hub> <urn:link> <urn:left>, <urn:right> .
        <urn:left> <urn:link> {value} .
        <urn:right> <urn:link> {value} .
      }}
      GRAPH {scope[1]} {{ _:reach sh:oneOrMorePath <urn:link> . {byte_rules} }}
    }}""")
    assert json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8").stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
      INSERT DATA {{ GRAPH {scope[0]} {{ <urn:hub> <urn:link> {value} . }} }}
    """)
    assert not exhausted.stdout and "repeating path checks exceed the supported edge or byte budget" in exhausted.stderr, exhausted
    assert (root / "HEAD").read_bytes() == old_head

    # 500 shapes each match 400 non-expandable, short literal endpoints.
    # One extra matched edge per shape passes cardinality but would exceed the edge budget.
    scope = ("<urn:repeat-edges>", "<urn:repeat-edge-rules>")
    leaves = ", ".join(f'"v{i}"' for i in range(400))
    edge_rules = "\n".join(f"<urn:r:{i}> sh:targetNode <urn:hub>; sh:path _:reach; sh:minCount 400 ."
                           for i in range(500))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {scope[0]} {{ <urn:hub> <urn:link> {leaves} . }}
      GRAPH {scope[1]} {{ _:reach sh:oneOrMorePath <urn:link> . {edge_rules} }}
    }}""")
    assert json.loads(call("dataset-validate", *scope).stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    exhausted = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
      INSERT DATA {{ GRAPH {scope[0]} {{ <urn:hub> <urn:link> "extra" . }} }}
    """)
    assert not exhausted.stdout and "repeating path checks exceed the supported edge or byte budget" in exhausted.stderr, exhausted
    assert (root / "HEAD").read_bytes() == old_head
    print("SHACL repeating paths preserve cycle reachability, graph scope and guarded rollback")


def shacl_optional_path(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> "
              "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    live, rules = "<urn:live>", "<urn:rules>"
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:a> <urn:step> <urn:a>, <urn:next>, "leaf" .
          <urn:next> <urn:step> <urn:not-one-hop> .
          <urn:anchor> <urn:points> _:other .
          _:other <urn:step> "blank's terminal" .
        }
        GRAPH <urn:archive> {
          <urn:a> <urn:step> <urn:archive-only> .
          <urn:absent> <urn:step> <urn:archived-next> .
        }
        GRAPH <urn:rules> {
          <urn:rule> sh:path _:optional; sh:targetNode <urn:a>; sh:minCount 3; sh:maxCount 3;
                    sh:hasValue <urn:a>, "leaf" .
          _:optional sh:zeroOrOnePath <urn:step> .
          <urn:missing> sh:path _:optional; sh:targetNode <urn:absent>; sh:minCount 1; sh:maxCount 1;
                       sh:hasValue <urn:absent> .
          <urn:literal> sh:path _:optional; sh:targetNode "isolated literal"; sh:minCount 1; sh:maxCount 1;
                       sh:hasValue "isolated literal"; sh:nodeKind sh:Literal .
          <urn:blank> sh:path _:optional; sh:targetObjectsOf <urn:points>; sh:minCount 2; sh:maxCount 2;
                     sh:hasValue "blank's terminal"; sh:nodeKind sh:BlankNodeOrLiteral .
        }
        GRAPH <urn:closed-rules> {
          <urn:closed> sh:targetNode <urn:a>; sh:closed true; sh:property <urn:child> .
          <urn:child> sh:path [sh:zeroOrOnePath <urn:step>]; sh:minCount 3 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", live, rules, *opts).stdout) == clean
    closed = json.loads(call("dataset-validate", live, "<urn:closed-rules>", code=3).stdout)
    assert len(closed["results"]) == 3
    assert all(r["constraint"] == "closed" and r["path"] == "<urn:step>" for r in closed["results"])

    old_head = (root / "HEAD").read_bytes()
    before = call("dataset-export", "nquads").stdout
    trace = re.search(r"<urn:rule> <http://www[.]w3[.]org/ns/shacl#path> (_:\S+) <urn:rules> [.]",
                      before)
    assert trace, before
    failed = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:step> <urn:next> } };
      INSERT DATA { GRAPH <urn:not-published> { <urn:write> <urn:kind> <urn:staged> } }
    """)
    assert not failed.stdout
    assert json.loads(failed.stderr) == {"conforms": False, "results": [{
        "shape": "<urn:rule>", "focus": "<urn:a>", "path": trace[1],
        "constraint": "minCount", "count": 2, "bound": 3,
    }]}
    assert (root / "HEAD").read_bytes() == old_head and call("dataset-export", "nquads").stdout == before
    # Removing a self-loop preserves the zero-hop value; changing the archive
    # cannot fill or alter the explicit selected data graph.
    call("dataset-update", "-", "--validate", live, rules, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:step> <urn:a> } };
      INSERT DATA { GRAPH <urn:archive> { <urn:a> <urn:step> <urn:other> } }
    """, code=0)
    assert json.loads(call("dataset-validate", live, rules).stdout) == clean

    for n, invalid in enumerate([
        '[sh:zeroOrOnePath "literal"]',
        "[sh:zeroOrOnePath [sh:inversePath <urn:step>]]",
        "[sh:zeroOrOnePath <urn:step>, <urn:other>]",
        "[sh:zeroOrOnePath <urn:step>; sh:oneOrMorePath <urn:step>]",
        "[sh:zeroOrOnePath <urn:step>; sh:alternativePath (<urn:step> <urn:other>)]",
        "[sh:zeroOrOnePath <urn:step>; rdf:first <urn:step>; rdf:rest rdf:nil]",
        '[sh:zeroOrOnePath <urn:step>; rdfs:label "extra"]',
        "<urn:named> . <urn:named> sh:zeroOrOnePath <urn:step>",
        "[sh:zeroOrOnePath <urn:step>] . _:unused sh:zeroOrOnePath <urn:step>",
        "[sh:zeroOrOnePath <urn:step>; sh:zeroOrMorePath <urn:step>]",
    ]):
        graph = f"<urn:invalid-optional:{n}>"
        call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {graph} {{
          <urn:s> sh:targetNode <urn:a>; sh:minCount 1; sh:path {invalid} .
        }} }}""")
        rejected = call("dataset-validate", live, graph, code=1)
        assert not rejected.stdout and "unsupported or invalid SHACL" in rejected.stderr

    # 500 checks match 400 edges each, including the self-loop. Zero-hop
    # does not consume an edge; the added real edge exceeds the common cap.
    edge_scope = ("<urn:opt-edges>", "<urn:opt-edge-rules>")
    endpoints = ", ".join(["<urn:hub>"] + [f'"v{i}"' for i in range(399)])
    witnesses = "\n".join(f"<urn:r{i}> sh:targetNode <urn:hub>; sh:path _:o; sh:minCount 400 ."
                          for i in range(500))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {edge_scope[0]} {{ <urn:hub> <urn:step> {endpoints} . }}
      GRAPH {edge_scope[1]} {{ _:o sh:zeroOrOnePath <urn:step> . {witnesses} }}
    }}""")
    assert json.loads(call("dataset-validate", *edge_scope).stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    failed = call("dataset-update", "-", "--validate", *edge_scope, code=1, body=f"""
        INSERT DATA {{ GRAPH {edge_scope[0]} {{ <urn:hub> <urn:step> "extra" . }} }}
    """)
    assert not failed.stdout and "repeating path checks exceed the supported edge or byte budget" in failed.stderr
    assert (root / "HEAD").read_bytes() == old_head

    # 256 checks each scan one exactly 65,536-byte RDF term. Even a
    # self-loop with no new value must be charged after reaching that limit.
    byte_scope = ("<urn:opt-bytes>", "<urn:opt-byte-rules>")
    value = '"' + "x" * 65534 + '"'
    witnesses = "\n".join(f"<urn:r{i}> sh:targetNode <urn:hub>; sh:path _:o; sh:minCount 2; sh:maxCount 2 ."
                          for i in range(256))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {byte_scope[0]} {{ <urn:hub> <urn:step> {value} . }}
      GRAPH {byte_scope[1]} {{ _:o sh:zeroOrOnePath <urn:step> . {witnesses} }}
    }}""")
    assert json.loads(call("dataset-validate", *byte_scope, "--graph-memory-mib", "8").stdout) == clean
    old_head = (root / "HEAD").read_bytes()
    failed = call("dataset-update", "-", "--validate", *byte_scope, code=1, body=f"""
        INSERT DATA {{ GRAPH {byte_scope[0]} {{ <urn:hub> <urn:step> <urn:hub> . }} }}
    """)
    assert not failed.stdout and "repeating path checks exceed the supported edge or byte budget" in failed.stderr
    assert (root / "HEAD").read_bytes() == old_head
    print("SHACL zero-or-one paths preserve focus identity, graph scope and guarded rollback")


def shacl_star_path(binary, root):
    prefix = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
              "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> "
              "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    live, rules = "<urn:live>", "<urn:rules>"
    call("dataset-create")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:a> <urn:step> <urn:a>, <urn:b>, <urn:c> .
          <urn:b> <urn:step> <urn:d> .
          <urn:c> <urn:step> <urn:d> .
          <urn:d> <urn:step> <urn:a>, "deep terminal" .
          <urn:anchor> <urn:points> _:focus .
          _:focus <urn:step> _:next .
          _:next <urn:step> "blank deep terminal" .
        }
        GRAPH <urn:archive> {
          <urn:a> <urn:step> "archive-only" .
          <urn:d> <urn:step> "deep terminal", "other archive value" .
          <urn:absent> <urn:step> <urn:elsewhere> .
        }
        GRAPH <urn:rules> {
          _:star sh:zeroOrMorePath <urn:step> .
          <urn:reach> sh:path _:star; sh:targetNode <urn:a>; sh:minCount 5; sh:maxCount 5;
                      sh:hasValue <urn:a> .
          <urn:absent> sh:path _:star; sh:targetNode <urn:absent>; sh:minCount 1; sh:maxCount 1;
                       sh:hasValue <urn:absent> .
          <urn:literal> sh:path _:star; sh:targetNode "isolated literal"; sh:minCount 1; sh:maxCount 1;
                        sh:hasValue "isolated literal"; sh:nodeKind sh:Literal .
          <urn:blank> sh:path _:star; sh:targetObjectsOf <urn:points>; sh:minCount 3; sh:maxCount 3;
                      sh:hasValue "blank deep terminal"; sh:nodeKind sh:BlankNodeOrLiteral .
        }
        GRAPH <urn:closed-rules> {
          <urn:closed> sh:targetNode <urn:a>; sh:closed true; sh:property <urn:child> .
          <urn:child> sh:path [sh:zeroOrMorePath <urn:step>]; sh:minCount 5 .
        }
      }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", live, rules, *opts).stdout) == clean
    closed = json.loads(call("dataset-validate", live, "<urn:closed-rules>", code=3).stdout)
    assert not closed["conforms"] and len(closed["results"]) == 3
    assert all(r["constraint"] == "closed" and r["path"] == "<urn:step>" for r in closed["results"])

    before = call("dataset-export", "nquads").stdout
    head = (root / "HEAD").read_bytes()
    trace = re.search(r"<urn:reach> <http://www[.]w3[.]org/ns/shacl#path> (_:\S+) <urn:rules> [.]",
                      before)
    assert trace, before
    failed = call("dataset-update", "-", "--validate", live, rules, code=3, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:d> <urn:step> "deep terminal" } };
      INSERT DATA { GRAPH <urn:unpublished> { <urn:other> <urn:stage> <urn:txn> } }
    """)
    assert not failed.stdout and json.loads(failed.stderr) == {"conforms": False, "results": [{
        "shape": "<urn:reach>", "focus": "<urn:a>", "path": trace[1],
        "constraint": "minCount", "count": 4, "bound": 5,
    }]}
    assert (root / "HEAD").read_bytes() == head and call("dataset-export", "nquads").stdout == before
    # The real cycle and the actual self-loop may disappear without
    # removing the zero-length focus or any other reachable term.
    call("dataset-update", "-", "--validate", live, rules, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:a> <urn:step> <urn:a> . <urn:d> <urn:step> <urn:a> } }
    """)
    assert (root / "HEAD").read_bytes() != head
    assert json.loads(call("dataset-validate", live, rules).stdout) == clean

    for index, invalid in enumerate([
        '[sh:zeroOrMorePath "literal"]',
        "[sh:zeroOrMorePath [sh:zeroOrOnePath <urn:step>]]",
        "[sh:zeroOrMorePath <urn:step>, <urn:other>]",
        "[sh:zeroOrMorePath <urn:step>; sh:oneOrMorePath <urn:step>]",
        "[sh:zeroOrMorePath <urn:step>; sh:inversePath <urn:step>]",
        "[sh:zeroOrMorePath <urn:step>; sh:alternativePath (<urn:step> <urn:other>)]",
        "[sh:zeroOrMorePath <urn:step>; rdf:first <urn:step>; rdf:rest rdf:nil]",
        '[sh:zeroOrMorePath <urn:step>; rdfs:label "extra"]',
        "<urn:plain> . <urn:plain> sh:zeroOrMorePath <urn:step>",
        "[sh:zeroOrMorePath <urn:step>] . _:unused sh:zeroOrMorePath <urn:step>",
    ]):
        graph = f"<urn:invalid-star:{index}>"
        call("dataset-update", "-", body=f"""INSERT DATA {{ GRAPH {graph} {{
          <urn:s> sh:targetNode <urn:a>; sh:minCount 1; sh:path {invalid} .
        }} }}""")
        rejected = call("dataset-validate", live, graph, code=1)
        assert not rejected.stdout and "unsupported or invalid SHACL" in rejected.stderr

    # Interleave two repeat constructors: their common edge cap must
    # include their actual self-loops, not the implicit focus values.
    edges = ("<urn:star-edges>", "<urn:star-edge-rules>")
    leaves = ", ".join(["<urn:hub>"] + [f'"v{i}"' for i in range(399)])
    witness = "\n".join(f"<urn:r{i}> sh:targetNode <urn:hub>; sh:path _:{'star' if i % 2 else 'opt'}; sh:minCount 400 ."
                        for i in range(500))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {edges[0]} {{ <urn:hub> <urn:step> {leaves} . }}
      GRAPH {edges[1]} {{ _:star sh:zeroOrMorePath <urn:step> . _:opt sh:zeroOrOnePath <urn:step> . {witness} }}
    }}""")
    assert json.loads(call("dataset-validate", *edges).stdout) == clean

    # At the byte cap, a matched self-loop adds no value but must fail.
    byte_scope = ("<urn:star-bytes>", "<urn:star-byte-rules>")
    value = '"' + "x" * 65534 + '"'
    witness = "\n".join(f"<urn:r{i}> sh:targetNode <urn:hub>; sh:path _:star; sh:minCount 2; sh:maxCount 2 ."
                        for i in range(256))
    call("dataset-update", "-", body=f"""INSERT DATA {{
      GRAPH {byte_scope[0]} {{ <urn:hub> <urn:step> {value} . }}
      GRAPH {byte_scope[1]} {{ _:star sh:zeroOrMorePath <urn:step> . {witness} }}
    }}""")
    assert json.loads(call("dataset-validate", *byte_scope, "--graph-memory-mib", "8").stdout) == clean

    head = (root / "HEAD").read_bytes()
    before = call("dataset-export", "nquads").stdout
    for scope, extra in [(edges, '"extra"'), (byte_scope, "<urn:hub>")]:
        failed = call("dataset-update", "-", "--validate", *scope, code=1, body=f"""
          INSERT DATA {{ GRAPH {scope[0]} {{ <urn:hub> <urn:step> {extra} . }} }}
        """)
        assert not failed.stdout and "repeating path checks exceed the supported edge or byte budget" in failed.stderr
        assert (root / "HEAD").read_bytes() == head and call("dataset-export", "nquads").stdout == before
    print("SHACL zero-or-more paths preserve cyclic closure, graph scope and guarded rollback")


def shacl_inverse_paths(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> "

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    scope = ("<urn:live>", "<urn:rules>")
    call("dataset-update", "-", body="""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:alice> <urn:reports> <urn:manager> .
          <urn:manager> <urn:reports> <urn:outsider> .
          <urn:pair-target> <urn:reports> <urn:pair-focus> .
          <urn:pair-focus> <urn:reports> <urn:different> .
          <urn:doc1> <urn:reports> "Review" .
          <urn:signal> <urn:mark> "Review" .
        }
        GRAPH <urn:archived> { <urn:bob> <urn:reports> <urn:manager> . }
        GRAPH <urn:rules> {
          <urn:closed> sh:targetNode <urn:manager>; sh:closed true; sh:property <urn:incoming> .
          <urn:incoming> sh:path _:incomingPath; sh:minCount 2; sh:maxCount 2 .
          <urn:pair> sh:targetNode <urn:pair-focus>; sh:path _:incomingPath; sh:equals <urn:reports> .
          <urn:literal> sh:targetObjectsOf <urn:mark>; sh:path _:incomingPath; sh:minCount 2 .
          _:incomingPath sh:inversePath <urn:reports> .
        }
      }
    """)
    a = json.loads(call("dataset-validate", *scope, code=3).stdout)
    b = json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "8", code=3).stdout)
    assert a == b and not a["conforms"]
    reports = a["results"]
    assert len(reports) == 5
    path_ids = {r["path"] for r in reports if r["constraint"] != "closed"}
    assert len(path_ids) == 1 and next(iter(path_ids)).startswith("_:")
    assert all(r.get("inverse_predicate") == "<urn:reports>" for r in reports if r["constraint"] != "closed")
    assert next(r for r in reports if r["constraint"] == "closed") == {
        "shape": "<urn:closed>", "focus": "<urn:manager>", "path": "<urn:reports>",
        "constraint": "closed", "value": "<urn:outsider>",
    }
    assert {(r["focus"], r["count"], r["bound"]) for r in reports if r["constraint"] == "minCount"} == {
        ("<urn:manager>", 1, 2), ('"Review"', 1, 2),
    }
    assert {(r["focus"], r["value"], r["expected"]) for r in reports if r["constraint"] == "equals"} == {
        ("<urn:pair-focus>", "<urn:pair-target>", "<urn:reports>"),
        ("<urn:pair-focus>", "<urn:different>", "<urn:reports>"),
    }

    # Prove the inverse path reads the staged selected graph, not the
    # archived copy or the outgoing comparison predicate by accident.
    call("dataset-update", "-", "--validate", *scope, body="""
      DELETE DATA { GRAPH <urn:live> {
        <urn:manager> <urn:reports> <urn:outsider> .
        <urn:pair-focus> <urn:reports> <urn:different> .
      } };
      INSERT DATA { GRAPH <urn:live> {
        <urn:bob> <urn:reports> <urn:manager> .
        <urn:pair-focus> <urn:reports> <urn:pair-target> .
        _:doc2 <urn:reports> "Review" .
      } }
    """)
    clean = {"conforms": True, "results": []}
    for opts in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", *scope, *opts).stdout) == clean
    before = (root / "HEAD").read_bytes()
    before_rdf = call("dataset-export", "nquads").stdout
    rejected = call("dataset-update", "-", "--validate", *scope, code=3, body="""
      DELETE DATA { GRAPH <urn:live> { <urn:bob> <urn:reports> <urn:manager> } };
      INSERT DATA { GRAPH <urn:must-not-publish> { <urn:extra> <urn:kind> <urn:staged> } }
    """)
    rejected_report = json.loads(rejected.stderr)
    assert not rejected.stdout and rejected_report == {"conforms": False, "results": [{
        "shape": "<urn:incoming>", "focus": "<urn:manager>", "path": next(iter(path_ids)),
        "inverse_predicate": "<urn:reports>", "constraint": "minCount", "count": 1, "bound": 2,
    }]}
    assert (root / "HEAD").read_bytes() == before and call("dataset-export", "nquads").stdout == before_rdf
    committed_version = json.loads(call("dataset-list", "--json").stdout)["version"]
    pinned = json.loads(call("dataset-validate", *scope, "--expect-version", committed_version).stdout)
    assert pinned == {**clean, "version": committed_version, "data_graph": "urn:live", "shapes_graph": "urn:rules"}

    invalid = [
        ("<urn:s> sh:path _:missing; sh:minCount 1 .", "exactly one sh:inversePath triple"),
        ("<urn:named> sh:inversePath <urn:reports> .", "one IRI operand"),
        ("_:path sh:inversePath <urn:reports>, <urn:second> .", "one IRI operand"),
        ("_:path sh:inversePath [ sh:inversePath <urn:reports> ] .", "one IRI operand"),
        ("_:path sh:inversePath <urn:reports> .", "must be the path of a property shape"),
        ("""<urn:s> sh:path _:path . _:path sh:inversePath <urn:reports>;
          <http://www.w3.org/2000/01/rdf-schema#label> "extra" .""", "exactly one sh:inversePath triple"),
        ("<urn:s> sh:path _:path . _:path sh:inversePath <urn:reports>; sh:minCount 1 .",
         "exactly one sh:inversePath triple"),
    ]
    for i, (rule, reason) in enumerate(invalid):
        graph = f"<urn:invalid-inverse:{i}>"
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {graph} {{ {rule} }} }}")
        result = call("dataset-validate", *scope[:1], graph, code=1)
        assert not result.stdout and reason in result.stderr, result.stderr

    # Reuse one long term across small focus identifiers, charging its
    # matched size even when every cardinality check succeeds.
    long_subject = "<urn:" + "x" * (65536 - len("<urn:>")) + ">"
    targets = " ".join(f"<urn:inverse-focus:{i}>" for i in range(256))
    limit_scope = ("<urn:inverse-budget-data>", "<urn:inverse-budget-rules>")
    call("dataset-update", "-", body=f"""
       INSERT DATA {{ GRAPH <urn:inverse-budget-rules> {{
          <urn:count> sh:targetObjectsOf <urn:budget>; sh:path [ sh:inversePath <urn:budget> ]; sh:minCount 1 .
       }} }};
       INSERT {{ GRAPH <urn:inverse-budget-data> {{ {long_subject} <urn:budget> ?focus }} }}
       WHERE {{ VALUES ?focus {{ {targets} }} }}
    """)
    assert json.loads(call("dataset-validate", *limit_scope).stdout) == clean
    before = (root / "HEAD").read_bytes()
    over_limit = call("dataset-update", "-", "--validate", *limit_scope, code=1, body=f"""
       INSERT DATA {{
          GRAPH <urn:inverse-budget-data> {{ {long_subject} <urn:budget> <urn:extra-focus> }}
          GRAPH <urn:must-not-publish> {{ <urn:extra> <urn:kind> <urn:staged> }}
       }}
    """)
    assert not over_limit.stdout and "inverse path checks exceed the supported edge or byte budget" in over_limit.stderr
    assert (root / "HEAD").read_bytes() == before
    print("SHACL inverse paths preserve incoming RDF identity, graph scope, closed rules, guarded rollback and byte bounds")


def shacl_closed_shapes(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefix + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body="""
        INSERT DATA {
          <urn:order> <urn:sku> "AB-1"; <urn:status> <urn:open> .
          <urn:order> a <urn:Order> .
          <urn:outsider> <urn:incoming> <urn:order> .
          <urn:outsider> <urn:loose> "ignored" .
          <urn:link> <urn:label> "a legal literal focus" .
          GRAPH <urn:unrelated> { <urn:order> <urn:unexpected> "not in the selected data" }
          GRAPH <urn:rules> {
            <urn:shape> a sh:NodeShape; sh:targetNode <urn:order>; sh:closed true;
                sh:property <urn:skuShape>, <urn:statusShape>;
                sh:ignoredProperties (<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>) .
            <urn:skuShape> sh:path <urn:sku>; sh:minCount 1 .
            <urn:statusShape> sh:path <urn:status> .
            <urn:openShape> sh:targetNode <urn:outsider>; sh:closed "0"^^xsd:boolean; sh:ignoredProperties () .
            <urn:literalShape> sh:targetObjectsOf <urn:label>; sh:closed "1"^^xsd:boolean .
          }
        }
    """)
    scope = ("DEFAULT", "<urn:rules>")
    clean = {"conforms": True, "results": []}
    assert json.loads(call("dataset-validate", *scope).stdout) == clean
    before = (root / "HEAD").read_bytes()
    edits = """INSERT DATA {
      <urn:order> <urn:skuTypo> "one"@en, "two" .
      GRAPH <urn:staged> { <urn:a> <urn:b> <urn:c> }
    }"""
    expected = {"conforms": False, "results": [
        {"shape": "<urn:shape>", "focus": "<urn:order>", "path": "<urn:skuTypo>",
         "constraint": "closed", "value": '"one"@en'},
        {"shape": "<urn:shape>", "focus": "<urn:order>", "path": "<urn:skuTypo>",
         "constraint": "closed", "value": '"two"'},
    ]}
    assert json.loads(call("dataset-update", "-", "--validate", *scope, body=edits, code=3).stderr) == expected
    assert (root / "HEAD").read_bytes() == before
    call("dataset-update", "-", body=edits)
    for flags in ((), ("--graph-memory-mib", "8")):
        assert json.loads(call("dataset-validate", *scope, *flags, code=3).stdout) == expected
    call("dataset-update", "-", "--validate", *scope, body='DELETE WHERE { <urn:order> <urn:skuTypo> ?o }')
    assert json.loads(call("dataset-validate", *scope).stdout) == clean
    invalid = [
        ('sh:closed "true"', "xsd:boolean"),
        ('sh:closed true, false', "single value"),
        ('sh:closed true; sh:path <urn:sku>', "only on node shapes"),
        ('sh:closed true; sh:ignoredProperties ("not an IRI")', "must be IRIs"),
        ('sh:closed true; sh:ignoredProperties <urn:missing>', "require rdf:first and rdf:rest"),
        ('sh:ignoredProperties ()', "requires sh:closed"),
    ]
    for i, (rule, expected_error) in enumerate(invalid):
        graph = f"<urn:invalid:{i}>"
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {graph} {{ <urn:bad> {rule} }} }}")
        report = call("dataset-validate", "DEFAULT", graph, code=1)
        assert not report.stdout and expected_error in report.stderr, report
    print("SHACL CLI closed shapes report undeclared triples in eager and disk modes and roll back guarded edits")


def shacl_patterns(binary, root):
    prefixes = ("PREFIX sh: <http://www.w3.org/ns/shacl#> "
                "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> ")

    def call(*args, body=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], text=True,
                                input=prefixes + body if body else None, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    call("dataset-create")
    call("dataset-update", "-", body=r"""
      INSERT DATA {
        GRAPH <urn:live> {
          <urn:item> <urn:code> "SKU-123"@en, "sku-456"^^xsd:string, "SKU-12", "not a code",
            "SKU-888\n", "0001"^^xsd:integer, [] .
          <urn:item> <urn:link> <urn:sku:789>, <urn:not-sku> .
          <urn:item> <urn:message> "汉\u5B57\n末" .
          <urn:item> <urn:empty-pattern> "any string", [] .
        }
        GRAPH <urn:archive> { <urn:missing> <urn:code> "archived" }
        GRAPH <urn:rules> {
          <urn:sku-rule> sh:targetNode <urn:item>, <urn:missing> ; sh:path <urn:code> ;
              sh:pattern "^SKU-[0-9]{3}$" ; sh:flags "i"^^xsd:string .
          <urn:link-rule> sh:targetObjectsOf <urn:link> ; sh:pattern "^urn:sku:[0-9]+$" .
          <urn:message-rule> sh:targetNode <urn:item> ; sh:path <urn:message> ;
              sh:pattern "^汉字 . 末$" ; sh:flags "sx" .
          <urn:empty-rule> sh:targetNode <urn:item> ; sh:path <urn:empty-pattern> ; sh:pattern "" .
        }
      }
    """)
    scope = ("<urn:live>", "<urn:rules>")
    report = json.loads(call("dataset-validate", *scope, code=3).stdout)
    assert report == json.loads(call("dataset-validate", *scope, "--graph-memory-mib", "1", code=3).stdout)
    assert not report["conforms"] and len(report["results"]) == 7, report
    sku = [r for r in report["results"] if r["shape"] == "<urn:sku-rule>"]
    assert len(sku) == 5 and all(r["path"] == "<urn:code>" and r["constraint"] == "pattern" and
                                 r["expected"] == '"^SKU-[0-9]{3}$"' for r in sku), sku
    assert {r["value"] for r in sku if not r["value"].startswith("_:")} == {
        '"SKU-12"', '"not a code"', r'"SKU-888\n"', '"0001"^^<http://www.w3.org/2001/XMLSchema#integer>',
    }, sku
    node, = [r for r in report["results"] if r["shape"] == "<urn:link-rule>"]
    assert node["focus"] == node["value"] == "<urn:not-sku>" and node["path"] is None, node
    blank, = [r for r in report["results"] if r["shape"] == "<urn:empty-rule>"]
    assert blank["value"].startswith("_:") and blank["expected"] == '""', blank

    for i, (params, message) in enumerate((
        ('sh:pattern "x"@en', "requires an xsd:string"),
        ('sh:pattern "x"; sh:flags 1', "requires an xsd:string"),
        ('sh:pattern "["', "sh:pattern is invalid"),
        ('sh:flags "i"', "requires sh:pattern"),
        ('sh:pattern "x"; sh:flags "q"', "supports s, m, i and x"),
        ('sh:pattern "x", "y"', "must be single values"),
    )):
        graph = f"<urn:malformed:{i}>"
        call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH {graph} {{ <urn:rule> {params} . }} }}")
        failed = call("dataset-validate", scope[0], graph, code=1)
        assert not failed.stdout and message in failed.stderr, failed

    token = '"' + 'x' * 65534 + '"'
    assert len(token) == 65536
    items = " ".join(f"<urn:bulk:{i}>" for i in range(256))
    call("dataset-update", "-", body=f"""
      INSERT DATA {{ GRAPH <urn:limit-rule> {{
          <urn:rule> sh:targetSubjectsOf <urn:P> ; sh:path <urn:P> ; sh:pattern "^x" .
      }} }};
      INSERT {{ GRAPH <urn:bulk> {{ ?focus <urn:P> {token} }} }} WHERE {{ VALUES ?focus {{ {items} }} }}
    """)
    boundary = ("<urn:bulk>", "<urn:limit-rule>")
    assert json.loads(call("dataset-validate", *boundary).stdout) == {"conforms": True, "results": []}
    before = (root / "HEAD").read_bytes()
    problem = call("dataset-update", "-", "--validate", *boundary, code=1,
                   body=f"INSERT DATA {{ GRAPH <urn:bulk> {{ <urn:extra> <urn:P> {token} }} }}")
    assert not problem.stdout and "pattern checks exceed the supported byte budget" in problem.stderr
    assert (root / "HEAD").read_bytes() == before
    rules = " ".join(f'<urn:r:{i}> sh:pattern "abc" .' for i in range(256))
    call("dataset-update", "-", body=f"INSERT DATA {{ GRAPH <urn:many-rules> {{ {rules} }} }}")
    assert json.loads(call("dataset-validate", scope[0], "<urn:many-rules>").stdout)["conforms"]
    call("dataset-update", "-", body='INSERT DATA { GRAPH <urn:many-rules> { <urn:r:256> sh:pattern "abc" } }')
    too_many = call("dataset-validate", scope[0], "<urn:many-rules>", code=1)
    assert not too_many.stdout and "pattern rules exceed the supported budget" in too_many.stderr
    print("SHACL CLI patterns validate RDF strings in both modes with guarded resource limits")


def versioned_shacl(binary, root):
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
    data_iri, shapes_iri = "urn:orders%2F+&北京", "urn:rules#审批"
    data, shapes = f"<{data_iri}>", f"<{shapes_iri}>"

    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=45)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code not in (0, 3):
            assert not result.stdout
        return result

    def version():
        return json.loads(call("dataset-list", "--json").stdout)["version"]

    def assets():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    call("dataset-create")
    default_base, = root.glob("graph-*.tb")
    call("dataset-update", "-", sparql=f"CREATE GRAPH {data}")
    data_base, = set(root.glob("graph-*.tb")) - {default_base}
    call("dataset-update", "-", sparql=f"CREATE GRAPH {shapes}")
    shapes_base, = set(root.glob("graph-*.tb")) - {default_base, data_base}
    call("dataset-update", "-", sparql=prefix + f'''
        INSERT DATA {{
          GRAPH {data} {{ <urn:order> <urn:status> "A" }}
          GRAPH {shapes} {{
            <urn:approval> sh:targetNode <urn:order> ; sh:path <urn:status> ; sh:hasValue "A" .
          }}
        }}''')
    first = version()
    cmd = ("dataset-validate", data, shapes)
    legacy = {"conforms": True, "results": []}

    def scoped(token, data_graph=data_iri, results=()):
        return {"conforms": not results, "results": list(results), "version": token,
                "data_graph": data_graph, "shapes_graph": shapes_iri}

    before = assets()
    assert json.loads(call(*cmd).stdout) == legacy
    for mode in [(), ("--graph-memory-mib", "1")]:
        assert json.loads(call(*cmd, "--with-version", *mode).stdout) == scoped(first)
        assert json.loads(call(*cmd, *mode, "--expect-version", first).stdout) == scoped(first)
    for bad in [("--expect-version",), ("--expect-version", ""), ("--with-version", "--with-version"),
                ("--expect-version", first, "--expect-version", first), ("--with-version", "--expect-version", first),
                ("--graph-memory-mib", "0"), ("--threads", "2")]:
        call(*cmd, *bad, code=1)
    call("dataset-validate", data, "<urn:missing>", "--expect-version", first, code=1)
    call("dataset-validate", shapes, shapes, "--with-version", code=1)

    # The named validation does not need the default snapshot. Ordinary
    # reporting continues to emit exactly the original schema.
    held = root / "held-default"
    default_base.rename(held)
    try:
        assert json.loads(call(*cmd).stdout) == legacy
        assert json.loads(call(*cmd, "--graph-memory-mib", "1", "--expect-version", first).stdout) == scoped(first)
        call("dataset-validate", "DEFAULT", shapes, "--with-version", code=1)
    finally:
        held.rename(default_base)
    assert assets() == before

    # The data and policy can change together. An old report cannot silently
    # validate either graph against the newer catalog.
    call("dataset-update", "-", sparql=prefix + f'''
        DELETE DATA {{ GRAPH {data} {{ <urn:order> <urn:status> "A" }}
                       GRAPH {shapes} {{ <urn:approval> sh:hasValue "A" }} }};
        INSERT DATA {{ GRAPH {data} {{ <urn:order> <urn:status> "B" }}
                       GRAPH {shapes} {{ <urn:approval> sh:hasValue "B" }} }}''')
    second = version()
    assert second != first
    assert json.loads(call(*cmd, "--expect-version", second).stdout) == scoped(second)
    assert json.loads(call(*cmd, "--expect-version", second, "--graph-memory-mib", "1").stdout) == scoped(second)
    assert "choose a current version for SHACL validation" in call(*cmd, "--expect-version", first, code=4).stderr
    call("dataset-validate", "<urn:missing>", shapes, "--expect-version", first, code=4)

    # A stale catalog must be rejected before either payload is opened.
    for p in (data_base, shapes_base):
        held = p.with_suffix(".held")
        p.rename(held)
        try:
            for mode in [(), ("--graph-memory-mib", "1")]:
                call(*cmd, *mode, "--expect-version", first, code=4)
                call(*cmd, *mode, "--expect-version", second, code=1)
        finally:
            held.rename(p)

    violation = {"shape": "<urn:approval>", "focus": "<urn:order>", "path": "<urn:status>",
                 "constraint": "hasValue", "expected": '"B"'}
    default = ("dataset-validate", "DEFAULT", shapes)
    before = assets()
    assert json.loads(call(*default, "--with-version", code=3).stdout) == scoped(second, None, [violation])
    assert json.loads(call(*default, "--expect-version", second, "--graph-memory-mib", "1", code=3).stdout
                      ) == scoped(second, None, [violation])
    assert assets() == before
    print("Versioned SHACL pins data and rules together without opening unrelated graphs")


def multi_hop_neighbors(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        if code:
            assert not result.stdout
        return result

    call("dataset-create")
    default_base, = root.glob("graph-*.tb")
    call("dataset-update", "-", sparql='''
        CREATE GRAPH <urn:empty>;
        INSERT DATA {
          <urn:seed> <urn:p> <urn:parent> .
          <urn:parent> <urn:q> <urn:outside> .
          GRAPH <urn:live> {
            <urn:seed> <urn:p> <urn:middle> ; <urn:skip> <urn:ignored> .
            <urn:middle> <urn:q> <urn:seed>, <urn:end>, "name"@en .
            <urn:end> <urn:p> <urn:terminal> .
            <urn:cap> <urn:p> <urn:leaf> .
          }
          GRAPH <urn:archive> { <urn:middle> <urn:q> <urn:archived> . }
          GRAPH <urn:blank-witness> {
            <urn:seed> <urn:step> _:way . _:way <urn:step> <urn:through-blank> .
          }
        }''')
    live = ("--graph", "<urn:live>")
    select = ("--predicate", "<urn:p>", "--predicate", "<urn:q>")
    args = ("dataset-neighbors", "<urn:seed>", *live, *select)
    baseline = json.loads(call(*args).stdout)
    assert set(baseline) == {"truncated", "edges"}
    assert [e["neighbor"] for e in baseline["edges"]] == ["<urn:middle>"]

    def by_term(doc):
        return {e["neighbor"]: e for e in doc["edges"]}

    def hops_of(doc):
        return {k: e["hop"] for k, e in by_term(doc).items()}

    one = json.loads(call(*args, "--max-hops", "1").stdout)
    assert one["root"] == "<urn:seed>" and one["examined_edges"] == 1 and not one["truncated"]
    assert [{k: v for k, v in e.items() if k != "hop"} for e in one["edges"]] == baseline["edges"]
    v = one["version"]
    two = json.loads(call(*args, "--max-hops", "2", "--expect-version", v).stdout)
    assert two["version"] == v and two["examined_edges"] == 4 and not two["truncated"]
    assert hops_of(two) == {"<urn:middle>": 1, "<urn:end>": 2, '"name"@en': 2}
    assert [e["hop"] for e in two["edges"]] == [1, 2, 2]
    assert all(e["graph"] == "<urn:live>" and e["direction"] == "out" for e in two["edges"])
    assert by_term(two)['"name"@en']["subject"] == "<urn:middle>"
    continued = json.loads(call(*args, "--max-hops", "3").stdout)
    assert hops_of(continued)["<urn:terminal>"] == 3 and continued["examined_edges"] == 5
    assert not continued["truncated"]
    assert hops_of(json.loads(call("dataset-neighbors", "<urn:seed>", "--all-graphs", *select,
                                   "--max-hops", "2").stdout)) == {
        "<urn:middle>": 1, "<urn:parent>": 1, "<urn:outside>": 2, "<urn:end>": 2,
        "<urn:archived>": 2, '"name"@en': 2}

    incoming = json.loads(call("dataset-neighbors", "<urn:terminal>", *live, *select,
                               "--direction", "in", "--max-hops", "3").stdout)
    assert hops_of(incoming) == {"<urn:end>": 1, "<urn:middle>": 2, "<urn:seed>": 3}
    assert all(e["direction"] == "in" and e["neighbor"] == e["subject"] for e in incoming["edges"])
    both = json.loads(call(*args, "--direction", "both", "--max-hops", "3").stdout)
    assert hops_of(both) == hops_of(continued)
    assert both["examined_edges"] > continued["examined_edges"]
    assert not both["truncated"]

    cap = ("dataset-neighbors", "<urn:cap>", *live, "--max-hops", "2", "--max-edges", "1")
    exact = json.loads(call(*cap).stdout)
    assert exact["examined_edges"] == 1 and not exact["truncated"]
    assert hops_of(exact) == {"<urn:leaf>": 1}
    clipped = json.loads(call(*args, "--max-hops", "2", "--max-edges", "1").stdout)
    assert clipped["examined_edges"] == 1 and clipped["truncated"]
    assert hops_of(clipped) == {"<urn:middle>": 1}
    for invalid in (("0",), ("65",), ("2", "--max-hops", "3")):
        call(*args, "--max-hops", *invalid, code=1)
    no_edges = json.loads(call("dataset-neighbors", "<urn:unknown>", *live, "--max-hops", "2").stdout)
    assert no_edges["root"] == "<urn:unknown>" and not no_edges["truncated"] and not no_edges["edges"]
    quiet = json.loads(call("dataset-neighbors", "<urn:seed>", "--graph", "<urn:empty>",
                            "--max-hops", "2").stdout)
    assert quiet["examined_edges"] == 0 and not quiet["truncated"]
    blank_scope = ("--graph", "<urn:blank-witness>", "--max-hops", "2", "--expect-version", v)
    via_blank = json.loads(call("dataset-neighbors", "<urn:seed>", *blank_scope).stdout)
    first, second = via_blank["edges"]
    assert first["neighbor"].startswith("_:") and second["subject"] == first["neighbor"]
    assert second["neighbor"] == "<urn:through-blank>" and second["hop"] == 2
    again = json.loads(call("dataset-neighbors", first["neighbor"], *blank_scope).stdout)
    assert hops_of(again) == {"<urn:through-blank>": 1}

    hidden = default_base.with_suffix(".held")
    default_base.rename(hidden)
    try:
        # With a pinned named graph, it must not open the distinct default graph.
        assert json.loads(call(*args, "--max-hops", "2", "--expect-version", v).stdout) == two
    finally:
        hidden.rename(default_base)
    call("dataset-update", "-", sparql="INSERT DATA { <urn:other> <urn:q> <urn:resource> }")
    assert "dataset version changed" in call(*args, "--max-hops", "2", "--expect-version", v, code=4).stderr
    assert json.loads(call(*args, "--max-hops", "2").stdout)["version"] != v
    print("Multi-hop discovery pins the catalog, retains witnesses and bounds scans")


def health_one_graph(binary, root):
    def call(*args, sparql=None, code=0):
        result = subprocess.run([binary, args[0], root, *args[1:]], input=sparql,
                                text=True, capture_output=True, timeout=30)
        assert result.returncode == code, (args, result.returncode, result.stderr)
        return result

    def files():
        return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}

    def ready(version, graph, segments):
        return {"status": "ready", "scope": "single_graph", "check": "metadata",
                "version": version, "graph": graph, "wal_segments": segments}

    def not_ready(graph):
        return {"status": "not_ready", "scope": "single_graph", "check": "metadata", "graph": graph}

    call("dataset-create")
    default_base, = root.glob("graph-*.tb")
    iri = "https://example.test/health%2F+&name#北京"
    name = f"<{iri}>"
    call("dataset-update", "-", sparql=f"CREATE GRAPH {name}")
    chosen_base, = set(root.glob("graph-*.tb")) - {default_base}
    call("dataset-update", "-", sparql="CREATE GRAPH <urn:empty>")
    call("dataset-update", "-", sparql=f"INSERT DATA {{ GRAPH {name} {{ <urn:a> <urn:p> <urn:b> }} }}")
    selected_wal, = root.glob("delta-*.txn")
    call("dataset-update", "-", sparql="INSERT DATA { <urn:default> <urn:p> <urn:q> }")
    default_wal, = set(root.glob("delta-*.txn")) - {selected_wal}
    head = json.loads(call("dataset-list", "--json").stdout)["version"]
    args = ("dataset-health", "--graph", name, "--expect-version", head)
    assert json.loads(call(*args).stdout) == ready(head, iri, 1)
    assert json.loads(call("dataset-health", "--graph", "DEFAULT").stdout) == ready(head, None, 1)
    assert json.loads(call("dataset-health", "--graph", "<urn:empty>").stdout) == ready(head, "urn:empty", 0)
    full = {"status": "ready", "check": "metadata", "graphs": 3, "named_graphs": 2, "wal_segments": 2}
    assert json.loads(call("dataset-health").stdout) == full
    assert json.loads(call("dataset-health", "--with-version").stdout) == {**full, "version": head}
    assert json.loads(call("dataset-health", "--expect-version", head).stdout) == {**full, "version": head}
    assert json.loads(call("dataset-health", "--graph", "<urn:missing>", code=1).stdout) == not_ready("urn:missing")
    assert not call("dataset-health", "--graph", "relative", code=1).stdout
    for flags in (("--expect-version", ""), ("--expect-version",),
                  ("--with-version", "--expect-version", head), ("--graph", name, "--with-version")):
        assert not call("dataset-health", *flags, code=1).stdout
    original = files()

    assert json.loads(call(*args, "--timeout-ms", "10000").stdout) == ready(head, iri, 1)
    assert json.loads(call("dataset-health", "--timeout-ms", "10000").stdout) == {**full, "version": head}
    assert json.loads(call("dataset-health", "--expect-version", head, "--timeout-ms", "10000").stdout) == {
        **full, "version": head}
    import fcntl
    with (root / "READERS").open("rb") as pin:
        fcntl.flock(pin, fcntl.LOCK_EX)
        for scope, failure in ((("dataset-health", "--expect-version", head),
                                {"status": "not_ready", "check": "metadata"}), (args, not_ready(iri))):
            timed_out = call(*scope, "--timeout-ms", "100", code=1)
            assert json.loads(timed_out.stdout) == {**failure, "reason": "timeout"}
            assert "dataset health timed out" in timed_out.stderr
            assert files() == original
    for scope in (("dataset-health",), args):
        for flags in (("--timeout-ms",), ("--timeout-ms", "0"), ("--timeout-ms", "bad"),
                      ("--timeout-ms", "100", "--timeout-ms", "100")):
            assert not call(*scope, *flags, code=1).stdout
    assert files() == original
    assert json.loads(call(*args, "--timeout-ms", "10000").stdout) == ready(head, iri, 1)

    # A different graph cannot block the selected probe.
    hidden = default_wal.with_suffix(".held")
    default_wal.rename(hidden)
    try:
        assert json.loads(call(*args).stdout) == ready(head, iri, 1)
        assert json.loads(call("dataset-health", "--graph", "DEFAULT", code=1).stdout) == not_ready(None)
        not_ready_catalog = {"status": "not_ready", "check": "metadata"}
        assert json.loads(call("dataset-health", code=1).stdout) == not_ready_catalog
        assert json.loads(call("dataset-health", "--expect-version", head, code=1).stdout) == not_ready_catalog
        assert json.loads(call("dataset-health", "--with-version", code=1).stdout) == not_ready_catalog
    finally:
        hidden.rename(default_wal)

    # A committed WAL header is checked, but flipping payload bytes is
    # detected only by the separate exact integrity operation.
    data = original[selected_wal.name]
    try:
        selected_wal.write_bytes(data[:8])
        assert json.loads(call(*args, code=1).stdout) == not_ready(iri)
        assert json.loads(call("dataset-health", "--graph", "DEFAULT").stdout) == ready(head, None, 1)
        selected_wal.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        assert json.loads(call(*args).stdout) == ready(head, iri, 1)
        assert not call("dataset-verify", "--graph", name, code=1).stdout
    finally:
        selected_wal.write_bytes(data)

    data = original[chosen_base.name]
    try:
        chosen_base.write_bytes(data[:-8])
        assert json.loads(call(*args, code=1).stdout) == not_ready(iri)
    finally:
        chosen_base.write_bytes(data)
    assert files() == original

    # A new catalog is rejected even if the selected graph did not change;
    # the stale test precedes attempting to open a missing selected snapshot.
    call("dataset-update", "-", sparql="INSERT DATA { <urn:new> <urn:p> <urn:q> }")
    updated = json.loads(call("dataset-list", "--json").stdout)["version"]
    assert updated != head
    hidden = chosen_base.with_suffix(".held")
    chosen_base.rename(hidden)
    try:
        stale = call(*args, code=4)
        assert not stale.stdout and "choose a current version for graph health" in stale.stderr
        whole_stale = call("dataset-health", "--expect-version", head, "--timeout-ms", "10000", code=4)
        assert not whole_stale.stdout and "choose a current version for dataset health" in whole_stale.stderr
        assert json.loads(call("dataset-health", "--graph", name, "--expect-version", updated,
                               code=1).stdout) == not_ready(iri)
    finally:
        hidden.rename(chosen_base)
    assert json.loads(call("dataset-health", "--graph", name).stdout) == ready(updated, iri, 1)
    assert json.loads(call("dataset-health", "--expect-version", updated).stdout) == {
        **full, "version": updated, "wal_segments": 3}
    print("Dataset health receipts identify the exact probed catalog and reject stale input before component checks")
    print("Single-graph health probes pinned metadata without opening other graphs")



def append_ground_graph(binary, root):
    def call(*args, data=None, code=0):
        p = subprocess.run([binary, args[0], root, *args[1:]], input=data,
                           text=True, capture_output=True, timeout=30)
        assert p.returncode == code, (args, code, p.returncode, p.stderr)
        if code:
            assert not p.stdout, p.stdout
        return p.stdout

    def version():
        return json.loads(call("dataset-list", "--json"))["version"]

    call("dataset-create")
    old = version()
    default_snapshot, = root.glob("graph-*.tb")
    before_beta = set(root.glob("graph-*.tb"))
    call("dataset-update", "-", data="CREATE GRAPH <urn:append-fixture:beta>")
    beta_snapshot, = set(root.glob("graph-*.tb")) - before_beta
    call("dataset-update", "-", data='''INSERT DATA {
        <urn:default> <urn:p> "default" .
        GRAPH <urn:append-fixture:alpha> { <urn:literal> <urn:p> "_:text" }
        GRAPH <urn:append-fixture:beta> { <urn:b> <urn:p> "beta" }
    }''')
    original = set(call("dataset-export", "nquads").splitlines())
    head = (root / "HEAD").read_bytes()
    reviewed = version()
    assert reviewed != old
    components = set(root.iterdir())
    alpha = ("dataset-append-graph", "urn:append-fixture:alpha", "--graph-memory-mib", "1")
    ground = '<urn:new> <urn:p> "new" .\n'
    for invalid in (ground + "invalid\n", ground + "_:blank <urn:p> <urn:o> .\n",
                    ground + "<urn:a> <urn:p> _:blank .\n",
                    ground + "<urn:a> <urn:p> <urn:o> <urn:append-fixture:beta> .\n",
                    ground + "INSERT DATA { <urn:a> <urn:p> <urn:o> }\n", " " * (65536 + 1)):
        call(*alpha, data=invalid, code=2)
    call("dataset-append-graph", "urn:append-fixture:missing", "--graph-memory-mib", "1", data=ground, code=1)
    call("dataset-append-graph", "DEFAULT", "--graph-memory-mib", "1", data=ground, code=1)
    for flags in (("--expect-version", ""), ("--expect-version",),
                  ("--expect-version", reviewed, "--expect-version", old),
                  ("--graph-memory-mib", "1")):
        call(*alpha, *flags, data=ground, code=1)
    call(*alpha, "--expect-version", old, data=ground, code=4)
    assert (root / "HEAD").read_bytes() == head and set(root.iterdir()) == components

    # A literal beginning with "_:" is ordinary data, not a blank node.
    literal = '<urn:literal> <urn:p> "_:text" .\n'
    other_graph_only = '<urn:b> <urn:p> "beta" .\n'
    batch = ground + literal + ground + other_graph_only
    withheld = []
    try:
        for path in (default_snapshot, beta_snapshot):
            held = path.with_suffix(".held")
            path.rename(held)
            withheld.append((path, held))
        preview_args = (*alpha, "--dry-run", "--expect-version", reviewed)
        draft = {"status": "preview", "version": reviewed, "graph": "urn:append-fixture:alpha",
                 "would_insert": 2, "already_present": 1, "unique_input": 3}
        before_preview = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
        assert json.loads(call(*preview_args, data=batch)) == draft
        call(*alpha, "--dry-run", "--expect-version", old, data=batch, code=4)
        call(*preview_args, data=batch + "invalid\n", code=2)
        call(*alpha, "--dry-run", data=batch, code=1)
        call(*preview_args, "--dry-run", data=batch, code=1)
        assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == before_preview
        call(*alpha, "--with-receipt", data=batch, code=1)
        call(*preview_args, "--with-receipt", data=batch, code=1)
        call(*alpha, "--expect-version", reviewed, "--with-receipt", "--with-receipt", data=batch, code=1)
        append_args = (*alpha, "--expect-version", reviewed, "--with-receipt")
        receipt = json.loads(call(*append_args, data=batch))
        after = (root / "HEAD").read_bytes()
        assert after != head
        active = version()
        assert active != reviewed and receipt == {
            "status": "committed", "previous_version": reviewed, "committed_version": active,
            "graph": "urn:append-fixture:alpha", "inserted": 2}
        call(*append_args, data=batch, code=4)
        duplicate = json.loads(call(*alpha, "--expect-version", active, "--with-receipt", data=batch))
        assert duplicate == {**receipt, "previous_version": active, "committed_version": active, "inserted": 0}
        assert (root / "HEAD").read_bytes() == after
        viewed = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
        current_preview = ("dataset-append-graph", "urn:append-fixture:alpha",
                           "--dry-run", "--expect-version", active, "--graph-memory-mib", "1")
        assert json.loads(call(*current_preview, data=batch)) == {
            **draft, "version": active, "would_insert": 0, "already_present": 3}
        assert {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()} == viewed
        call(*alpha, "--expect-version", reviewed, data=batch, code=4)
        assert call(*alpha, "--expect-version", active, data=batch) == "0\n"
        assert call(*alpha, data=batch) == "0\n"
        assert (root / "HEAD").read_bytes() == after
    finally:
        for path, held in reversed(withheld):
            held.rename(path)
    appended = {line.removesuffix(" .") + " <urn:append-fixture:alpha> ." for line in (ground + other_graph_only).splitlines()}
    assert set(call("dataset-export", "nquads").splitlines()) == original | appended
    assert "verified\t3 graphs" in call("dataset-verify")
    assert not call(*alpha, "--expect-version", old, data="", code=4)
    assert (root / "HEAD").read_bytes() == after
    print("Ground append preview reports exact plan counts without publishing WAL or changing HEAD")
    print("Ground append returns exact commit versions without storing a request receipt")
    print("Ground append rejects stale catalog versions and accepts a reviewed no-op without publication")
    print("Ground graph append commits only the selected registered graph and retries without changing HEAD")



def predicate_same_term(binary, root):
    def call(*args, query=None):
        return subprocess.run([binary, args[0], root, *args[1:]], input=query,
                              text=True, capture_output=True, check=True, timeout=30)

    call("dataset-create")
    call("dataset-update", "-", query="""INSERT DATA {
      <urn:a> <urn:group> <urn:chosen> . <urn:a> <urn:p> <urn:default> .
      GRAPH <urn:g> { <urn:a> <urn:group> <urn:chosen> . <urn:a> <urn:q> <urn:noise> . }
      GRAPH <urn:other> { <urn:a> <urn:group> <urn:chosen> . <urn:a> <urn:p> <urn:other> . }
    }""")
    call("dataset-checkpoint", "--memory-mib", "1")
    call("dataset-update", "-", query="INSERT DATA { GRAPH <urn:g> { <urn:a> <urn:p> <urn:wal> } }")
    head = (root / "HEAD").read_bytes()
    query = """SELECT ?g ?edge ?value { GRAPH ?g {
        ?s <urn:group> <urn:chosen> . ?s ?edge ?value .
        FILTER(sameTerm(?edge, <urn:p>))
    } } ORDER BY ?g"""
    expected = "<urn:g>\t<urn:p>\t<urn:wal>\n<urn:other>\t<urn:p>\t<urn:other>\n"
    assert call("dataset-query", "-", query=query).stdout == expected
    profiled = call("dataset-profile", "-", "--graph-memory-mib", "1", query=query)
    assert profiled.stdout == expected and "filter_index_bindings=2 " in profiled.stderr, profiled
    assert (root / "HEAD").read_bytes() == head
    print("Managed disk predicate prebinding preserves graph scope, WAL visibility and HEAD")

def object_same_term(binary, root):
    def call(*args, query=None):
        return subprocess.run([binary, args[0], root, *args[1:]], input=query,
                              text=True, capture_output=True, check=True, timeout=30)

    call("dataset-create")
    call("dataset-update", "-", query="""INSERT DATA {
      <urn:a> <urn:group> <urn:chosen> . <urn:a> <urn:link> <urn:target> .
      GRAPH <urn:audit> { <urn:a> <urn:group> <urn:chosen> . <urn:a> <urn:link> <urn:noise> . }
      GRAPH <urn:second> { <urn:b> <urn:group> <urn:chosen> . <urn:b> <urn:link> <urn:target> . }
      GRAPH <urn:foreign> { <urn:c> <urn:group> <urn:chosen> . <urn:c> <urn:link> <urn:other> . }
    }""")
    call("dataset-checkpoint", "--memory-mib", "1")
    call("dataset-update", "-", query="""INSERT DATA {
      GRAPH <urn:audit> { <urn:a> <urn:link> <urn:target> . }
    }""")
    before = (root / "HEAD").read_bytes(), call("dataset-export", "nquads").stdout
    query = """SELECT ?g ?s ?target { GRAPH ?g {
        ?s <urn:group> <urn:chosen> . ?s <urn:link> ?target .
        FILTER(sameTerm(?target, <urn:target>))
    } } ORDER BY ?g ?s"""
    expected = "<urn:audit>\t<urn:a>\t<urn:target>\n<urn:second>\t<urn:b>\t<urn:target>\n"
    assert call("dataset-query", "-", query=query).stdout == expected
    disk = call("dataset-profile", "-", "--graph-memory-mib", "1", query=query)
    assert disk.stdout == expected and "filter_index_bindings=2 " in disk.stderr, disk
    assert ((root / "HEAD").read_bytes(), call("dataset-export", "nquads").stdout) == before
    print("Managed disk object prebinding preserves graph-local dictionaries, WAL visibility and HEAD")


def fixed_predicate_join_counts(binary, root):
    def call(command, *options, query=None):
        return subprocess.run([binary, command, root, *options], input=query, text=True,
                              capture_output=True, check=True, timeout=30).stdout

    call("dataset-create")
    call("dataset-update", "-", query="""INSERT DATA {
      GRAPH <urn:join> {
        <urn:s1> <urn:member> <urn:d> . <urn:s2> <urn:member> <urn:d> .
        <urn:s1> <urn:label> "Color"@en . <urn:s2> <urn:label> "Color"@en .
        <urn:d> <urn:belongs> <urn:u> .
      }
      GRAPH <urn:other> {
        <urn:s1> <urn:member> <urn:d> . <urn:s1> <urn:label> "Farbe"@de .
        <urn:d> <urn:belongs> <urn:u> .
      }
    }""")
    call("dataset-checkpoint", "--memory-mib", "1")
    query = """SELECT ?out WHERE { GRAPH <urn:join> {
      ?s <urn:member> ?d . ?s <urn:label> ?out . ?d <urn:belongs> <urn:u> .
    }} ORDER BY ?out"""
    fresh_predicate = query.replace("<urn:member>", "<urn:new-predicate>")
    variable = query.replace("?s <urn:member> ?d .",
                             "?s ?edge ?d . FILTER(sameTerm(?edge, <urn:member>))")
    two_patterns = query.replace(" ?d <urn:belongs> <urn:u> .", "")
    named_other = query.replace("<urn:join>", "<urn:other>")
    disk = ("--graph-memory-mib", "1")
    baseline = '"Color"@en\n"Color"@en\n'
    assert call("dataset-query", "-", *disk, query=query) == baseline
    assert not call("dataset-query", "-", *disk, query=fresh_predicate)
    old_head = (root / "HEAD").read_bytes()
    call("dataset-update", "-", query="""DELETE DATA { GRAPH <urn:join> {
      <urn:s1> <urn:label> "Color"@en .
    }}; INSERT DATA { GRAPH <urn:join> {
      <urn:s1> <urn:label> "Colour"@en . <urn:s1> <urn:new-predicate> <urn:d> .
    }}""")
    new_head = (root / "HEAD").read_bytes()
    assert new_head != old_head
    expected = '"Color"@en\n"Colour"@en\n'
    for flags in ((), disk):
        for form in (query, variable, two_patterns):
            assert call("dataset-query", "-", *flags, query=form) == expected
        assert call("dataset-query", "-", *flags, query=fresh_predicate) == '"Colour"@en\n'
        assert call("dataset-query", "-", *flags, query=named_other) == '"Farbe"@de\n'
    assert (root / "HEAD").read_bytes() == new_head
    call("dataset-checkpoint", "--memory-mib", "1")
    assert call("dataset-query", "-", *disk, query=query) == expected
    assert call("dataset-query", "-", *disk, query=fresh_predicate) == '"Colour"@en\n'
    print("Managed disk fixed-predicate joins retain bags, graph scope and WAL-adjusted counts")



def buffered_disk_wal_lexing(binary, root):
    def call(command, *options, query=None, check=True):
        return subprocess.run([binary, command, root, *options], input=query, text=True,
                              capture_output=True, timeout=30, check=check)

    call("dataset-create")
    call("dataset-update", "-", query="""INSERT DATA {
      GRAPH <urn:hot> { <urn:s> <urn:value> "old"@en . }
      GRAPH <urn:other> { <urn:s> <urn:value> "unrelated"@en . }
    }""")
    call("dataset-checkpoint", "--memory-mib", "1")
    version = json.loads(call("dataset-list", "--json").stdout)["version"]
    old_segments = set(root.glob("*.txn"))
    literal = "1234567890" * 900
    call("dataset-update", "-", query="""DELETE DATA {
      GRAPH <urn:hot> { <urn:s> <urn:value> "old"@en . }
    }; INSERT DATA { GRAPH <urn:hot> {
      <urn:s> <urn:value> "Café"@FR .
      <urn:s> <urn:value> "%s" .
    }}""" % literal)
    segment, = set(root.glob("*.txn")) - old_segments
    first = segment.read_bytes()
    assert len(first) > 4096, "WAL must exceed the internal batch buffer length"
    call("dataset-update", "-", query='INSERT DATA { GRAPH <urn:hot> { <urn:x> <urn:value> "new" } }')
    query = "SELECT ?o { GRAPH <urn:hot> { ?s <urn:value> ?o } } ORDER BY ?o"
    disk = ("--graph-memory-mib", "1")
    expected = ['"' + literal + '"', '"Café"@fr', '"new"']
    head = (root / "HEAD").read_bytes()
    for options in ((), disk):
        assert sorted(call("dataset-query", "-", *options, query=query).stdout.splitlines()) == expected
    stale = call("dataset-verify", "--graph", "<urn:hot>", "--expect-version", version, check=False)
    assert stale.returncode != 0 and not stale.stdout and "dataset changed" in stale.stderr
    try:
        for damaged in (first[:-1] + bytes([first[-1] ^ 1]), first[:-1], first + b"x"):
            segment.write_bytes(damaged)
            refused = call("dataset-query", "-", *disk, query=query, check=False)
            assert refused.returncode != 0 and not refused.stdout, refused
            assert (root / "HEAD").read_bytes() == head
    finally:
        segment.write_bytes(first)
    assert sorted(call("dataset-query", "-", *disk, query=query).stdout.splitlines()) == expected
    assert (root / "HEAD").read_bytes() == head
    print("Managed buffered WAL lexing keeps exact terms, version and corruption checks")



def subclass_membership(binary, root):
    import fcntl
    from contextlib import contextmanager
    T="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    S="<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
    D="<urn:data>"; C="<urn:schema>"; X="<urn:decoy>"
    def call(*args, body=None, code=0):
        r=subprocess.run([binary,args[0],root,*args[1:]],input=body,text=True,capture_output=True,timeout=30)
        assert r.returncode==code,(args,r.returncode,r.stderr)
        return r
    call("dataset-create")
    default,=root.glob("graph-*.tb")
    def graph(name):
        before=set(root.glob("graph-*.tb"))
        call("dataset-update","-",body=f"CREATE GRAPH {name}")
        found,=set(root.glob("graph-*.tb"))-before
        return found
    data, schema, decoy=(graph(g) for g in (D,C,X))
    facts=' '.join(f"<urn:{a}> {T} <urn:{b}> ." for a,b in (("a","Leaf"),("a","Left"),("b","CycleB"),("c","Unlisted")))
    # Blank/literal type assertions are excluded; subclass cycles and diamonds deduplicate.
    facts+=f' _:blank {T} <urn:Leaf> . <urn:bad> {T} "literal" . <urn:d> <urn:prop> <urn:value> .'
    rules=' '.join(f"<urn:{a}> {S} <urn:{b}> ." for a,b in (("Leaf","Left"),("Leaf","Right"),("Left","Root"),("Right","Root"),("Root","Top"),("CycleA","CycleB"),("CycleB","CycleA")))
    rules+=' <urn:prop> <http://www.w3.org/2000/01/rdf-schema#domain> <urn:NotInferred> .'
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {D} {{ {facts} }} GRAPH {C} {{ {rules} }} GRAPH {X} {{ <urn:Leaf> {S} <urn:Hidden> . <urn:decoy> {T} <urn:Leaf> }} <urn:other> {T} <urn:Leaf> }}")
    expected=[(f"<urn:{a}>",f"<urn:{b}>") for a,b in (("a","Leaf"),("a","Left"),("a","Right"),("a","Root"),("a","Top"),("b","CycleA"),("b","CycleB"),("c","Unlisted"))]
    def version(): return json.loads(call("dataset-list","--json").stdout)["version"]
    opts=("--graph-memory-mib","1","--timeout-ms","10000")
    def membership(*args,code=0):
        return call("dataset-subclass-membership",D,C,*opts,*args,code=code)
    v=version();head=(root/"HEAD").read_bytes()
    before=call("dataset-export","nquads").stdout
    result=json.loads(membership("--expect-version",v).stdout)
    assert result=={"version":v,"data_graph":D,"schema_graph":C,"pairs":[{"entity":a,"class":b} for a,b in sorted(expected)]},result
    assert (root/"HEAD").read_bytes()==head and call("dataset-export","nquads").stdout==before
    @contextmanager
    def hidden(path):
        saved=path.with_suffix(".held");path.rename(saved)
        try: yield
        finally: saved.rename(path)
    with hidden(default),hidden(decoy):
        assert json.loads(membership().stdout)==result
    for p in (schema,data):
        with hidden(p): assert not membership(code=1).stdout
    assert not call("dataset-subclass-membership",D,"<urn:missing>",*opts,code=1).stdout
    for names,flags in (((D,D),opts),((D,"<relative>"),opts),((D,C),()),((D,C),opts+("--timeout-ms","1"))):
        assert not call("dataset-subclass-membership",*names,*flags,code=1).stdout
    with (root/"READERS").open("rb") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        r=call("dataset-subclass-membership",D,C,"--graph-memory-mib","1","--timeout-ms","50",code=1)
        assert not r.stdout and "timed out" in r.stderr
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {C} {{ <urn:Leaf> {S} <urn:New> }} }}")
    assert not membership("--expect-version",v,code=4).stdout
    assert len(json.loads(membership().stdout)["pairs"])==9
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {C} {{ <urn:Root> {S} _:b . _:b {S} <urn:Hidden> }} }}")
    rejected=membership(code=1)
    assert not rejected.stdout and "non-IRI" in rejected.stderr
    # New separate schema avoids the intentionally malformed prior graph.
    B="<urn:big>"; E="<urn:empty>"; graph(B);graph(E)
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {B} {{ "+
         " ".join(f"<urn:limit:{i}> {T} <urn:Class> ." for i in range(10001))+" } }")
    exceeded=call("dataset-subclass-membership",B,E,"--graph-memory-mib","64","--timeout-ms","30000",code=1)
    assert not exceeded.stdout and "10000 pairs" in exceeded.stderr,exceeded.stderr
    print("Subclass membership: exact diamond/cycle, scoped data, version, validation and no partial output")


def domain_range_membership(binary, root):
    from contextlib import contextmanager
    T="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    R="<http://www.w3.org/2000/01/rdf-schema#range>"
    D="<http://www.w3.org/2000/01/rdf-schema#domain>"
    S="<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
    P="<http://www.w3.org/2000/01/rdf-schema#subPropertyOf>"
    data_graph,schema_graph,noise_graph="<urn:data>","<urn:schema>","<urn:noise>"
    def call(*args,body=None,code=0):
        r=subprocess.run([binary,args[0],root,*args[1:]],input=body,text=True,capture_output=True,timeout=30)
        assert r.returncode==code,(args,r.returncode,r.stderr)
        return r
    call("dataset-create")
    default,=root.glob("graph-*.tb")
    def graph(name):
        before=set(root.glob("graph-*.tb"))
        call("dataset-update","-",body=f"CREATE GRAPH {name}")
        found,=set(root.glob("graph-*.tb"))-before
        return found
    data,schema,noise=(graph(g) for g in (data_graph,schema_graph,noise_graph))
    call("dataset-update","-",body=f"""INSERT DATA {{
        GRAPH {data_graph} {{
          <urn:a> <urn:p> <urn:b>; {T} <urn:Child> .
          <urn:a> <urn:p> "literal" . _:blank <urn:p> <urn:b> .
          <urn:explicit> {T} <urn:Child> .
          <urn:no> <urn:q> <urn:no2> .
          <urn:deep> <urn:r> <urn:deep2> .
          <urn:unrelated> <urn:unmapped> <urn:unrelated2> .
        }}
        GRAPH {schema_graph} {{
          <urn:p> {D} <urn:Child>, <urn:Parent>; {R} <urn:Range> .
          <urn:Child> {S} <urn:Parent> .
          <urn:Range> {S} <urn:Parent> .
          <urn:q> {P} <urn:p>, <urn:other> .
          <urn:p> {P} <urn:q> .
          <urn:r> {P} <urn:q> .
          <urn:other> {D} <urn:Child>; {R} <urn:Range> .
        }}
        GRAPH {noise_graph} {{ <urn:q> {D} <urn:Decoy> . <urn:unmapped> {P} <urn:p> }}
        <urn:extra> <urn:p> <urn:b> .
    }}""")
    opts=("--graph-memory-mib","2","--timeout-ms","10000")
    def membership(*args,code=0,subclass=False):
        return call("dataset-subclass-membership" if subclass else "dataset-domain-range-membership",
                    data_graph,schema_graph,*opts,*args,code=code)
    def inherited(*args,code=0):
        return call("dataset-subproperty-membership",data_graph,schema_graph,*opts,*args,code=code)
    def version():return json.loads(call("dataset-list","--json").stdout)["version"]
    v=version()
    expected=[{"entity":f"<urn:{a}>","class":f"<urn:{c}>"} for a,c in
              (("a","Child"),("a","Parent"),("b","Parent"),("b","Range"),("explicit","Child"),("explicit","Parent"))]
    receipt={"version":v,"data_graph":data_graph,"schema_graph":schema_graph,
             "profile":"domain_range_subclass","pairs":expected}
    assert json.loads(membership("--expect-version",v).stdout)==receipt
    extra=[{"entity":f"<urn:{a}>","class":f"<urn:{c}>"} for a,c in
           (("deep","Child"),("deep","Parent"),("deep2","Parent"),("deep2","Range"),
            ("no","Child"),("no","Parent"),("no2","Parent"),("no2","Range"))]
    inherited_receipt={**receipt,"profile":"subproperty_domain_range_subclass",
                       "pairs":sorted(expected+extra,key=lambda p:(p["entity"][1:-1],p["class"][1:-1]))}
    actual=json.loads(inherited("--expect-version",v).stdout); assert actual==inherited_receipt,(actual,inherited_receipt)
    old=json.loads(membership("--expect-version",v,subclass=True).stdout)
    assert old=={"version":v,"data_graph":data_graph,"schema_graph":schema_graph,
                 "pairs":[p for p in expected if p["entity"]!="<urn:b>"]}
    before=call("dataset-export","nquads").stdout; head=(root/"HEAD").read_bytes()
    @contextmanager
    def hidden(path):
        held=path.with_suffix(".held");path.rename(held)
        try:yield
        finally:held.rename(path)
    with hidden(default),hidden(noise):
        assert json.loads(membership().stdout)==receipt
        assert json.loads(inherited().stdout)==inherited_receipt
    with hidden(data):
        assert not membership(code=1).stdout and not inherited(code=1).stdout
    with hidden(schema):
        assert not membership(code=1).stdout and not inherited(code=1).stdout
    assert (root/"HEAD").read_bytes()==head and call("dataset-export","nquads").stdout==before
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {schema_graph} {{ <urn:p> {P} _:bad }} }}")
    assert not inherited("--expect-version",v,code=4).stdout
    bad=inherited(code=1);assert not bad.stdout and "non-IRI" in bad.stderr
    assert json.loads(membership().stdout)["pairs"]==expected
    assert json.loads(membership(subclass=True).stdout)["pairs"]==old["pairs"]
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {schema_graph} {{ <urn:p> {D} _:bad }} }}")
    assert not membership("--expect-version",v,code=4).stdout
    bad=membership(code=1);assert not bad.stdout and "non-IRI" in bad.stderr
    # A malformed domain statement is outside, and does not change, the old profile.
    assert json.loads(membership(subclass=True).stdout)["pairs"]==old["pairs"]
    print("Domain/range and subproperty membership: transitive cycles, deduplication, strict schema and original profile isolation")


def equivalent_class_membership(binary, root):
    """A scoped explicit named-class closure, not a general OWL reasoner."""
    data,schema,noise="<urn:data>","<urn:schema>","<urn:noise>"
    T="<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
    S="<http://www.w3.org/2000/01/rdf-schema#subClassOf>"
    E="<http://www.w3.org/2002/07/owl#equivalentClass>"
    def call(*args,body=None,code=0):
        r=subprocess.run([binary,args[0],root,*args[1:]],input=body,text=True,capture_output=True,timeout=30)
        assert r.returncode==code,(args,r.returncode,r.stderr)
        assert code==0 or not r.stdout,r.stdout
        return r
    call("dataset-create")
    default,=root.glob("graph-*.tb")
    paths={}
    for graph in (data,schema,noise):
        before=set(root.glob("graph-*.tb"))
        call("dataset-update","-",body=f"CREATE GRAPH {graph}")
        paths[graph],=set(root.glob("graph-*.tb"))-before
    # Equivalence works both directions, along a chain and through directed
    # subclass edges. A subclass edge never classifies its superclass as
    # the child. The noise graph and unsupported OWL sameAs have no effect.
    edges=[("Alias","Leaf",E),("Alias","OtherAlias",E),("OtherAlias","Leaf",E),
           ("Leaf","Parent",S),("Top","Parent",E),("Top","Highest",S),
           ("Highest","Top",E),("Child","Leaf",S),("Lone","Lone",E)]
    explicit=[("a","Leaf"),("b","Top"),("c","Child"),("d","Lone"),("z","Unmapped")]
    data_text=" ".join(f"<urn:{a}> {T} <urn:{c}> ." for a,c in explicit)
    schema_text=" ".join(f"<urn:{a}> {r} <urn:{b}> ." for a,b,r in edges)
    call("dataset-update","-",body=f"""INSERT DATA {{
        GRAPH {data} {{ {data_text} _:b {T} <urn:Leaf> . <urn:bad> {T} "literal" .
                         <urn:a> <http://www.w3.org/2002/07/owl#sameAs> <urn:decoy> . }}
        GRAPH {schema} {{ {schema_text} }}
        GRAPH {noise} {{ <urn:Leaf> {E} <urn:Decoy> . <urn:no> {T} <urn:Leaf> . }}
        <urn:extra> {T} <urn:Leaf> .
    }}""")
    def version(): return json.loads(call("dataset-list","--json").stdout)["version"]
    v=version()
    opts=("--graph-memory-mib","4","--timeout-ms","10000")
    def membership(*args,code=0):
        return call("dataset-equivalent-class-membership",data,schema,*opts,*args,code=code)
    adj={}
    for a,b,r in edges:
        adj.setdefault(a,set()).add(b)
        if r==E: adj.setdefault(b,set()).add(a)
    expected=set()
    for entity,cls in explicit:
        pending=[cls];seen=set()
        while pending:
            c=pending.pop()
            if c in seen: continue
            seen.add(c);pending.extend(adj.get(c,()))
        expected.update((entity,c) for c in seen)
    receipt={"version":v,"data_graph":data,"schema_graph":schema,
             "profile":"equivalent_class_subclass",
             "pairs":[{"entity":f"<urn:{a}>","class":f"<urn:{c}>"} for a,c in sorted(expected)]}
    actual=json.loads(membership("--expect-version",v).stdout)
    assert actual==receipt,(actual,receipt)
    head=(root/"HEAD").read_bytes();before=call("dataset-export","nquads").stdout
    # Missing data outside the two named scopes does not affect this profile.
    from contextlib import contextmanager
    @contextmanager
    def hidden(path):
        held=path.with_suffix(".held");path.rename(held)
        try:yield
        finally:held.rename(path)
    with hidden(default), hidden(paths[noise]):
        assert json.loads(membership("--expect-version",v).stdout)==receipt
    with hidden(paths[data]):
        membership(code=1)
    with hidden(paths[schema]):
        membership(code=1)
    assert (root/"HEAD").read_bytes()==head and call("dataset-export","nquads").stdout==before
    # Anonymous class expressions are not silently interpreted or traversed.
    call("dataset-update","-",body=f"INSERT DATA {{ GRAPH {schema} {{ <urn:Leaf> {E} _:expression }} }}")
    membership("--expect-version",v,code=4)
    assert "non-IRI" in membership(code=1).stderr
    # Earlier explicit subclass profile is isolated from the OWL relation.
    previous=call("dataset-subclass-membership",data,schema,*opts)
    subset={}
    for a,b,r in edges:
        if r==S: subset.setdefault(a,set()).add(b)
    old_expected=set()
    for entity,cls in explicit:
        pending=[cls];seen=set()
        while pending:
            c=pending.pop()
            if c in seen: continue
            seen.add(c);pending.extend(subset.get(c,()))
        old_expected.update((entity,c) for c in seen)
    assert json.loads(previous.stdout)["pairs"]==[
        {"entity":f"<urn:{a}>","class":f"<urn:{c}>"} for a,c in sorted(old_expected)]
    print("Explicit equivalent-class membership: independent closure, direction, cycles, exact graph scope and strict schema")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(sys.argv[1]).resolve()
        exercise(binary, Path(temp) / "dataset")
        predicate_same_term(binary, Path(temp) / "predicate-filter")
        object_same_term(binary, Path(temp) / "object-filter")
        fixed_predicate_join_counts(binary, Path(temp) / "join-counts")
        buffered_disk_wal_lexing(binary, Path(temp) / "buffered-wal-lexing")
        append_ground_graph(binary, Path(temp) / "ground-append")
        versioned_dataset_info(binary, Path(temp) / "versioned-dataset-info")
        verify_one_graph(binary, Path(temp) / "verify")
        verify_address_space(binary, Path(temp) / "verify-address-space")
        analyze_one_graph(binary, Path(temp) / "analyze")
        shacl_relationship_targets(binary, Path(temp) / "relationships")
        shacl_node_kinds(binary, Path(temp) / "node-kinds")
        shacl_allowlists(binary, Path(temp) / "allowlists")
        shacl_required_values(binary, Path(temp) / "required-values")
        shacl_string_lengths(binary, Path(temp) / "string-lengths")
        shacl_language_rules(binary, Path(temp) / "language-rules")
        shacl_patterns(binary, Path(temp) / "pattern-rules")
        shacl_closed_shapes(binary, Path(temp) / "closed-rules")
        shacl_numeric_ranges(binary, Path(temp) / "numeric-rules")
        shacl_calendar(binary, Path(temp) / "calendar-rules")
        shacl_floating(binary, Path(temp) / "floating-rules")
        shacl_timestamp(binary, Path(temp) / "timestamp-rules")
        shacl_or(binary, Path(temp) / "or-rules")
        shacl_and_xone(binary, Path(temp) / "and-xone-rules")
        shacl_not(binary, Path(temp) / "not-rules")
        shacl_qualified(binary, Path(temp) / "qualified-rules")
        shacl_qualified_disjoint(binary, Path(temp) / "qualified-disjoint-rules")
        shacl_node(binary, Path(temp) / "node-rules")
        shacl_property_pairs(binary, Path(temp) / "property-pairs")
        shacl_property_order(binary, Path(temp) / "property-order")
        shacl_inverse_paths(binary, Path(temp) / "inverse-paths")
        shacl_sequence_paths(binary, Path(temp) / "sequence-paths")
        shacl_mixed_sequences(binary, Path(temp) / "mixed-sequence-paths")
        shacl_alternative_paths(binary, Path(temp) / "alternative-paths")
        shacl_mixed_alternatives(binary, Path(temp) / "mixed-alternative-paths")
        shacl_repeating_path(binary, Path(temp) / "repeating-path")
        shacl_optional_path(binary, Path(temp) / "optional-path")
        shacl_star_path(binary, Path(temp) / "star-path")
        shacl_literal_targets(binary, Path(temp) / "literal-targets")
        versioned_checkpoint(binary, Path(temp) / "versioned-checkpoint")
        scoped_wal_compaction(binary, Path(temp) / "scoped-wal-compaction")
        targeted_wal_compaction_by_depth(binary, Path(temp) / "targeted-wal-compaction")
        preview_wal_compaction(binary, Path(temp) / "preview-wal-compaction")
        graph_wal_inventory(binary, Path(temp) / "graph-wal-inventory")
        large_wal_batch_cache_boundary(binary, Path(temp) / "large-wal-batch-cache-boundary")
        scoped_full_checkpoint(binary, Path(temp) / "scoped-full-checkpoint")
        versioned_backup(binary, Path(temp) / "versioned-backup")
        backup_compare_counts(binary, Path(temp) / "backup-compare-counts")
        versioned_shacl(binary, Path(temp) / "shacl-catalog")
        versioned_sparql_update(binary, Path(temp) / "guarded-sparql-update")
        versioned_sparql_read(binary, Path(temp) / "versioned-sparql-read")
        atomic_query_output(binary, Path(temp) / "atomic-query-output")
        scoped_cli_sparql_read(binary, Path(temp) / "scoped-cli-sparql-read")
        preview_sparql_update(binary, Path(temp) / "preview-sparql-update")
        preview_validated_sparql_update(binary, Path(temp) / "preview-validated-sparql-update")
        export_one_graph(binary, Path(temp) / "export-graph")
        versioned_whole_dataset_export(binary, Path(temp) / "versioned-whole-export")
        sequential_whole_export(binary, Path(temp) / "sequential-whole-export")
        full_checkpoint_yield(binary, Path(temp) / "full-checkpoint-yield")
        checkpoint_by_wal_depth(binary, Path(temp) / "checkpoint-by-wal-depth")
        checkpoint_plan_without_graph_payloads(binary, Path(temp) / "checkpoint-plan")
        saturated_maintenance_progress(binary, Path(temp) / "saturated-maintenance-progress")
        dataset_copy_progress(binary, Path(temp) / "dataset-copy-progress")
        managed_query_open_deadline(binary, Path(temp) / "managed-query-open-deadline")
        info_one_graph(binary, Path(temp) / "info-graph")
        multi_hop_neighbors(binary, Path(temp) / "multi-hop")
        health_one_graph(binary, Path(temp) / "health-graph")
        subclass_membership(binary, Path(temp) / "subclass-membership")
        domain_range_membership(binary, Path(temp) / "domain-range-membership")
        equivalent_class_membership(binary, Path(temp) / "equivalent-class-membership")
