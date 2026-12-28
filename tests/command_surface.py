"""Check the documented public CLI against help, dispatch and real operations."""
import fcntl
import hashlib
import json
import os
import re
import select
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path


def checked(binary, root):
    seen = set()

    def run(*args, data=None, code=0, error=None, diagnostics=None):
        p = subprocess.run([binary, *args], input=data, text=True, capture_output=True,
                           cwd=root, timeout=30)
        assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
        if error is not None:
            assert error in p.stderr, (args, p.stderr)
        if diagnostics is not None:
            for marker in diagnostics:
                assert marker in p.stderr, (args, marker, p.stderr)
        if code == 0:
            seen.add(args[0])
        return p.stdout

    help_text = run("--help")
    assert run("-h") == help_text
    public = set(re.findall(r"^  triplebit ([a-z][a-z-]+) ", help_text, re.M))
    assert public
    docs = Path(__file__).resolve().parents[1] / "docs"
    for name in ("command-surface.md", "command-surface.zh-CN.md"):
        rows = re.findall(r"^\| `([a-z][a-z-]+)` \|", (docs / name).read_text(encoding="utf-8"), re.M)
        assert len(rows) == len(set(rows)), (name, "duplicate command")
        assert public == set(rows), (name, public - set(rows), set(rows) - public)

    # The volatile command is advertised on every platform, but its explicit
    # address-space limiter requires Linux. Exercise the real invocation in
    # either case, without weakening the bilingual help/inventory check.
    unavailable = set()
    memory_args = ("memory-session", "--address-space-mib", "128", "--timeout-ms", "5000")
    if sys.platform == "linux":
        import resource
        query = "ASK { <urn:session-probe-absent> <urn:p> <urn:o> }"
        frame = f"Q {len(query.encode('utf-8'))}\n{query}"
        ready, response, body = run(*memory_args, data=frame).split("\n", 2)
        match = re.fullmatch(r"READY volatile-v1 [0-9a-f]{32} ([0-9]+)", ready)
        inherited = resource.getrlimit(resource.RLIMIT_AS)[0]
        requested = 128 * 1024 * 1024
        effective = requested if inherited == resource.RLIM_INFINITY else min(requested, inherited)
        assert match and int(match.group(1)) == effective, ready
        assert response == f"OK 0 application/sparql-results+json {len(body.encode('utf-8'))}", response
        assert json.loads(body) == {"head": {}, "boolean": False}, body
    else:
        refused = subprocess.run([binary, *memory_args], input="", text=True,
                                 capture_output=True, cwd=root, timeout=30)
        assert refused.returncode == 1 and refused.stdout == "", refused
        assert refused.stderr == "triplebit: --address-space-mib is supported only on Linux\n", refused.stderr
        unavailable.add("memory-session")

    a = '<urn:a> <urn:label> "alpha" .\n'
    edge = '<urn:a> <urn:next> <urn:b> .\n'
    vector = '<urn:a> <urn:vec> "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> .\n'
    run("build", "-", "graph.tb", "--memory-mib", "1", data=a + edge + vector)
    assert run("info", "graph.tb") == "triples\t3\n"
    assert run("query", "graph.tb", "-", data="SELECT ?s { ?s <urn:label> ?o }") == "<urn:a>\n"
    assert run("query", "graph.tb", "-", data="CONSTRUCT { ?s <urn:label> ?o } WHERE { ?s <urn:label> ?o }") == a
    assert a in run("query", "graph.tb", "-", data="DESCRIBE <urn:a>")
    assert run("explain", "graph.tb", "-", data="SELECT ?s { ?s <urn:label> ?o }")
    assert run("profile", "graph.tb", "-", data="SELECT ?s { ?s <urn:label> ?o }") == "<urn:a>\n"
    assert run("analyze", "graph.tb").startswith("analyzed\t")
    assert run("text-search", "graph.tb", "alpha", "--predicate", "<urn:label>").startswith("<urn:a>\t")
    assert run("vector-search", "graph.tb", "<urn:vec>", "[1,0]").startswith("<urn:a>\t")
    assert "edge\t<urn:a>\t1\t<urn:a>\t<urn:next>\t<urn:b>" in run(
        "hybrid-search", "graph.tb", "<urn:vec>", "[1,0]", "alpha",
        "--text-predicate", "<urn:label>", "--expand", "<urn:next>")
    extra = "<urn:x> <urn:p> <urn:y> .\n"
    root.joinpath("extra.nt").write_text(extra, encoding="utf-8")
    ask_extra = "ASK { <urn:x> <urn:p> <urn:y> }"
    run("insert", "graph.tb", "-", data=extra)
    assert run("query", "graph.tb", "-", data=ask_extra) == "true\n"
    run("delete", "graph.tb", "-", data=extra)
    assert run("query", "graph.tb", "-", data=ask_extra) == "false\n"
    run("insert", "graph.tb", "-", data=extra)
    run("update", "graph.tb", "extra.nt", "-", data="<urn:z> <urn:p> <urn:y> .\n")
    assert run("query", "graph.tb", "-", data=ask_extra) == "false\n"
    assert run("query", "graph.tb", "-", data="ASK { <urn:z> <urn:p> <urn:y> }") == "true\n"
    run("transaction", "graph.tb", "-", data="BEGIN\nINSERT extra.nt\nROLLBACK\n")
    assert run("query", "graph.tb", "-", data=ask_extra) == "false\n"
    run("transaction", "graph.tb", "-", data="BEGIN\nINSERT extra.nt\nCOMMIT\n")
    assert run("query", "graph.tb", "-", data=ask_extra) == "true\n"
    run("sparql-update", "graph.tb", "-", data="DELETE DATA { " + extra + " }")
    assert run("query", "graph.tb", "-", data=ask_extra) == "false\n"
    timing = json.loads(run("checkpoint", "graph.tb", "--timing"))
    phases = ("lock_wait_ns", "journal_read_ns", "prepare_ns", "encode_ns",
              "snapshot_sync_ns", "publish_ns", "wal_cleanup_ns")
    assert set(timing) == {*phases, "wrote_snapshot", "wal_segments", "optimistic_retries",
                           "exclusive_retries", "total_ns"}, timing
    assert timing["optimistic_retries"] == timing["exclusive_retries"] == 0, timing
    assert timing["wrote_snapshot"] is True and timing["wal_segments"] > 0, timing
    assert all(type(timing[key]) is int and timing[key] >= 0 for key in phases)
    assert 0 < sum(timing[key] for key in phases) <= timing["total_ns"], timing
    assert run("checkpoint", "graph.tb") == ""
    assert run("insert", "graph.tb", "-", data=extra) == ""
    assert not run("checkpoint", "graph.tb", "--pin-inputs", "--pin-inputs", code=1, error="triplebit:")
    bounded = json.loads(run("checkpoint", "graph.tb", "--timing", "--memory-mib", "1", "--pin-inputs"))
    assert bounded["wrote_snapshot"] is True and bounded["wal_segments"] == 1, bounded
    assert run("checkpoint", "graph.tb", "--pin-inputs") == ""
    assert run("query", "graph.tb", "-", data=ask_extra) == "true\n"
    run("delete", "graph.tb", "-", data=extra)
    assert run("checkpoint", "graph.tb") == ""
    baseline = (root / "graph.tb").read_bytes()
    noop = json.loads(run("checkpoint", "graph.tb", "--memory-mib", "1", "--timing"))
    assert noop["wrote_snapshot"] is False and noop["wal_segments"] == 0, noop
    assert all(noop[key] == 0 for key in ("prepare_ns", "encode_ns", "snapshot_sync_ns", "publish_ns")), noop
    assert sum(noop[key] for key in phases) <= noop["total_ns"], noop
    assert (root / "graph.tb").read_bytes() == baseline
    assert run("checkpoint", "graph.tb", "--timing", "--timing", code=1, error="triplebit:") == ""
    run("pack", "graph.tb", "packed.tb")
    assert run("verify", "packed.tb") == "verified\t4 triples\n"
    run("backup", "graph.tb", "backup.tb")
    run("restore", "backup.tb", "restored.tb")
    assert run("verify", "restored.tb") == "verified\t4 triples\n"

    run("dataset-create", "data")
    assert run("dataset-list", "data") == "DEFAULT\n"
    assert json.loads(run("dataset-health", "data")) == {
        "status": "ready", "check": "metadata", "graphs": 1, "named_graphs": 0, "wal_segments": 0}
    assert run("dataset-info", "data") == "graph\ttriples\twal_segments\nDEFAULT\t0\t0\n"
    assert run("dataset-verify", "data") == "verified\t1 graphs\n"
    root.joinpath("loaded.nt").write_text(a, encoding="utf-8")
    run("dataset-update", "data", "-", "--load-source", "<urn:source>", "loaded.nt",
        data="""CREATE GRAPH <urn:empty>; LOAD <urn:source> INTO GRAPH <urn:g>;
                COPY GRAPH <urn:g> TO GRAPH <urn:copy>;
                MOVE GRAPH <urn:copy> TO GRAPH <urn:moved>;
                ADD GRAPH <urn:moved> TO GRAPH <urn:added>;
                CLEAR GRAPH <urn:moved>; DROP GRAPH <urn:moved>;
                INSERT DATA { <urn:x> <urn:p> <urn:y> };
                DELETE { <urn:x> <urn:p> ?o } INSERT { <urn:x> <urn:p> <urn:z> }
                WHERE { <urn:x> <urn:p> ?o }""")
    graph_list = "SELECT ?g { GRAPH ?g {} } ORDER BY ?g"
    assert run("dataset-query", "data", "-", data=graph_list).splitlines() == [
        "<urn:added>", "<urn:empty>", "<urn:g>"]
    assert run("dataset-query", "data", "-", data="ASK { <urn:x> <urn:p> <urn:z> }") == "true\n"
    cross_graph = """SELECT ?s ?value WHERE {
        ?s <urn:p> ?value .
        GRAPH <urn:g> { <urn:a> <urn:label> ?label }
        GRAPH <urn:added> { <urn:a> <urn:label> ?label }
    }"""
    before_plan = (root / "data" / "HEAD").read_bytes()
    plan = run("dataset-explain", "data", "-", data=cross_graph)
    assert "scope=managed-dataset query_executed=false" in plan and "strategy=algebra" in plan
    assert run("dataset-query", "data", "-", "--format", "csv", data=cross_graph) == "s,value\nurn:x,urn:z\n"
    assert run("dataset-query", "data", "-", "--format", "tsv", data=cross_graph) == "?s\t?value\n<urn:x>\t<urn:z>\n"
    assert run("dataset-query", "data", "-", "--format", "json", data="ASK {}") == '{"head":{},"boolean":true}\n'
    run("dataset-query", "data", "-", "--format", "tsv", data="ASK {}", code=1, error="requires SELECT")
    xml = run("dataset-query", "data", "-", "--format", "xml", data=cross_graph)
    assert '<binding name="value"><uri>urn:z</uri></binding>' in xml
    run("dataset-query", "data", "-", "--format", "xml", code=1, error="requires SELECT or ASK",
        data="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }")
    run("dataset-query", "data", "-", "--format", "csv", data="ASK {}", code=1, error="requires SELECT")
    run("dataset-profile", "data", "-", "--format", "csv", data=cross_graph, code=1, error="unexpected")
    assert "algebra_operator_estimates=unavailable" in plan and plan.count("operator=named-graph\n") == 2
    assert "output_rows=" not in plan and "query_elapsed_ns=" not in plan and "<urn:x>\t" not in plan
    assert (root / "data" / "HEAD").read_bytes() == before_plan
    assert run("dataset-profile", "data", "-", "--threads", "2", "--timeout-ms", "5000",
               data=cross_graph, diagnostics=("scope=managed-dataset", "actual_strategy=algebra",
                   "output_rows=1", "algebra_scan_rows=", "graph_operator_details=available",
                   "algebra_operator_estimates=indexed-scans-only", "query_elapsed_ns=",
                   "operator_node=1 parent=0 access_path=indexed-scan estimated_rows=1 input_rows=1 actual_rows=1 elapsed_ns=",
                   "operator_node=2 parent=0 access_path=named-graph estimated_rows=unavailable input_rows=1 actual_rows=1 elapsed_ns=",
                   "operator_node=3 parent=2 access_path=indexed-scan estimated_rows=1 input_rows=1 actual_rows=1 elapsed_ns=",
                   "estimate_kind=scan-candidate-upper-bound",
                   "operator_node=4 parent=0 access_path=named-graph estimated_rows=unavailable input_rows=1 actual_rows=1 elapsed_ns=")) == "<urn:x>\t<urn:z>\n"
    assert run("dataset-profile", "data", "-", data=cross_graph + " LIMIT 0",
               diagnostics=("output_rows=0", "algebra_operator_estimates=unavailable",
                            "estimated_rows=unavailable input_rows=0 actual_rows=0 elapsed_ns=0")) == ""
    # Each input binding contributes separately, including duplicate inputs.
    # The absent predicate contributes zero, and equality removes both candidates.
    repeated = "SELECT ?same WHERE { VALUES ?p { <urn:p> <urn:absent> <urn:p> } ?same ?p ?same }"
    assert run("dataset-query", "data", "-", data=repeated) == ""
    assert run("dataset-profile", "data", "-", data=repeated,
               diagnostics=("access_path=values estimated_rows=unavailable input_rows=1 actual_rows=3",
                            "access_path=indexed-scan estimated_rows=2 input_rows=3 actual_rows=0",
                            "estimate_kind=scan-candidate-upper-bound")) == ""
    missing = "ASK { GRAPH <urn:g> { <urn:absent> <urn:label> ?value } }"
    assert run("dataset-profile", "data", "-", data=missing,
               diagnostics=("access_path=indexed-scan estimated_rows=0 input_rows=1 actual_rows=0",)) == "false\n"
    assert run("dataset-profile", "data", "-", "--graph-memory-mib", "64", data=cross_graph,
               diagnostics=("algebra_operator_estimates=unavailable", "graph_operator_details=unavailable")) == "<urn:x>\t<urn:z>\n"
    assert (root / "data" / "HEAD").read_bytes() == before_plan
    print("Managed PROFILE separates eager scan candidate bounds from actual binding counts")
    assert run("dataset-profile", "data", "-", data="ASK { GRAPH <urn:empty> { ?s ?p ?o } }",
               diagnostics=("output_rows=0", "input_rows=1 actual_rows=0 elapsed_ns=")) == "false\n"
    assert run("dataset-profile", "data", "-", data=cross_graph.replace(
        "SELECT ?s ?value WHERE", "CONSTRUCT { ?s <urn:p> ?value } WHERE")) == "<urn:x> <urn:p> <urn:z> .\n"
    run("dataset-explain", "data", "-", "--timeout-ms", "1", code=1, error="applies to query and profile")
    run("dataset-profile", "data", "-", "--named-graph", "<urn:override>", "graph.tb", code=1,
        error="does not accept snapshot overrides")
    run("dataset-profile", "data", "-", "--join", "indexed", code=1, error="requires a single-graph")
    run("dataset-explain", "data", "-", code=1, error="triplebit:", data="INSERT DATA { <urn:x> <urn:p> <urn:y> }")
    quads = run("dataset-export", "data", "nquads")
    assert a.strip().replace(" .", " <urn:g> .") in quads
    assert "<urn:empty> {\n}\n" in run("dataset-export", "data", "trig")
    assert run("dataset-export", "data", "turtle") == "<urn:x> <urn:p> <urn:z> .\n"
    assert run("dataset-list", "data") == "DEFAULT\n<urn:added>\n<urn:empty>\n<urn:g>\n"
    head = root / "data" / "HEAD"
    files = {p.name: p.read_bytes() for p in head.parent.iterdir() if p.is_file()}
    stats = run("dataset-info", "data").splitlines()
    assert stats[0] == "graph\ttriples\twal_segments"
    rows = {name: (int(count), int(segments)) for name, count, segments in
            (line.split("\t") for line in stats[1:])}
    assert {n: row[0] for n, row in rows.items()} == {
        "DEFAULT": 1, "<urn:added>": 1, "<urn:empty>": 0, "<urn:g>": 1}
    assert rows["DEFAULT"][1] > 0
    expected_health = {"status": "ready", "check": "metadata", "graphs": 4, "named_graphs": 3,
                       "wal_segments": sum(row[1] for row in rows.values())}
    assert json.loads(run("dataset-health", "data")) == expected_health
    assert run("dataset-verify", "data") == "verified\t4 graphs\n"
    assert {p.name: p.read_bytes() for p in head.parent.iterdir() if p.is_file()} == files

    # Listing is catalog-only: a missing committed WAL must fail inspection
    # and verification, but must not hide graph names from the diagnostic list.
    segment = next(p for p in head.parent.glob("*.txn") if p.name.encode() in files["HEAD"])
    def compact(*options, expected_code=0):
        result = subprocess.run([binary, "dataset-checkpoint", "data", "--progress", *options],
                                cwd=root, timeout=30, capture_output=True, text=True)
        assert result.returncode == expected_code, (result.stdout, result.stderr)
        events = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        return result.stdout, events

    hidden = segment.with_suffix(".hidden")
    segment.rename(hidden)
    assert run("dataset-list", "data").splitlines()[0] == "DEFAULT"
    for command in ("dataset-info", "dataset-verify"):
        assert not run(command, "data", code=1, error="triplebit:")
    not_ready = {"status": "not_ready", "check": "metadata"}
    assert json.loads(run("dataset-health", "data", code=1, error="open WAL transaction")) == not_ready
    failed_output, failed_events = compact("--timing", expected_code=1)
    assert not failed_output
    assert [event["phase"] for event in failed_events][:2] == ["waiting_for_lock", "started"]
    assert not any(event["phase"] in ("publishing", "complete") for event in failed_events)
    assert head.read_bytes() == files["HEAD"]
    hidden.rename(segment)

    original_segment = files[segment.name]
    segment.write_bytes(original_segment[:8])
    assert json.loads(run("dataset-health", "data", code=1, error="triplebit:")) == not_ready
    segment.write_bytes(original_segment[:-1] + bytes([original_segment[-1] ^ 1]))
    # Header checks are not payload verification; verify separately detects the damage.
    assert json.loads(run("dataset-health", "data")) == expected_health
    assert not run("dataset-verify", "data", code=1, error="triplebit:")
    segment.write_bytes(original_segment)

    base = next(p for p in head.parent.glob("*.tb") if p.name.encode() in files["HEAD"])
    base.write_bytes(files[base.name][:-8])
    assert json.loads(run("dataset-health", "data", code=1, error="disk index")) == not_ready
    base.write_bytes(files[base.name])
    assert json.loads(run("dataset-health", "data")) == expected_health
    assert {p.name: p.read_bytes() for p in head.parent.iterdir() if p.is_file()} == files
    assert run("dataset-verify", "data") == "verified\t4 graphs\n"
    graphs = [None if name == "DEFAULT" else name for name, row in rows.items() if row[1] > 0]
    count = len(graphs)
    stdout, events = compact("--memory-mib", "1", "--timing")
    timed = json.loads(stdout)
    assert timed["compacted_graphs"] == count and "deferred" not in timed
    attempt, = timed["attempts"]
    assert not attempt["locked_rebuild"] and attempt["staged_graphs"] == count
    assert 0 <= attempt["writer_wait_ns"] + attempt["writer_hold_ns"] <= timed["total_ns"]
    assert 0 <= attempt["install_ns"] + attempt["catalog_publish_ns"] <= attempt["writer_hold_ns"]
    assert [event["phase"] for event in events] == [
        "waiting_for_lock", "started", *(["graph_staged"] * count), "waiting_to_publish", "publishing", "complete"]
    assert events[0] == {"phase": "waiting_for_lock", "staged_graphs": 0, "total_graphs": 0}
    assert events[1] == {"phase": "started", "staged_graphs": 0, "total_graphs": count}
    assert [event["graph"] for event in events[2:-3]] == graphs
    assert [event["staged_graphs"] for event in events[2:-3]] == list(range(1, count + 1))
    assert all(event["total_graphs"] == count for event in events[1:])
    assert events[-1]["staged_graphs"] == count
    noop, noop_events = compact()
    assert noop == "checkpointed\t0 graphs\n"
    assert [event["phase"] for event in noop_events] == ["waiting_for_lock", "started", "complete"]
    assert all(event["total_graphs"] == 0 and event["staged_graphs"] == 0 for event in noop_events)
    assert run("dataset-checkpoint", "data") == "checkpointed\t0 graphs\n"
    assert run("dataset-checkpoint", "data", "--wal-only") == "compacted WAL\t0 graphs\n"
    assert run("dataset-checkpoint", "data", "--wal-only", "--yield-to-writes") == "compacted WAL\t0 graphs\n"
    assert not run("dataset-checkpoint", "data", "--wal-only", "--yield-to-writes", "--yield-to-writes",
                   code=1, error="expected --wal-only")
    run("dataset-create", "yield-wal")
    for name in ("first", "second"):
        run("dataset-update", "yield-wal", "-", data=f"INSERT DATA {{ <urn:yield:{name}> <urn:p> <urn:o> }}")
    (root / "yield-write.rq").write_text("INSERT DATA { <urn:yield:third> <urn:p> <urn:o> }")
    (root / "yield-read.rq").write_text("ASK { <urn:yield:third> <urn:p> <urn:o> }")
    y = root / "yield-wal"
    before = {p.name:p.read_bytes() for p in y.iterdir() if p.is_file()}
    with subprocess.Popen([binary, "dataset-transaction", "yield-wal", "-"], cwd=root,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True) as writer:
        try:
            writer.stdin.write("BEGIN\nSPARQL yield-write.rq\nQUERY yield-read.rq\n")
            writer.stdin.flush()
            assert select.select([writer.stdout], [], [], 10)[0] and writer.stdout.readline() == "true\n"
            assert run("dataset-checkpoint", "yield-wal", "--wal-only", "--yield-to-writes",
                       "--memory-mib", "1", code=75, error="managed write admission busy") == ""
            assert {p.name:p.read_bytes() for p in y.iterdir() if p.is_file()} == before
            assert run("dataset-query", "yield-wal", "-", data="ASK { <urn:yield:third> <urn:p> <urn:o> }") == "false\n"
            _, diagnostics = writer.communicate("COMMIT\n", timeout=10)
            assert writer.returncode == 0 and "inserted 1 triples" in diagnostics
        finally:
            if writer.poll() is None:
                writer.kill()
    assert run("dataset-checkpoint", "yield-wal", "--wal-only", "--yield-to-writes") == "compacted WAL\t1 graphs\n"
    assert run("dataset-query", "yield-wal", "-", data="ASK { <urn:yield:third> <urn:p> <urn:o> }") == "true\n"
    assert not run("dataset-checkpoint", "data", "--wal-only", "--progress", code=1, error="expected --wal-only")
    assert not run("dataset-checkpoint", "data", "--wal-only", "--memory-mib", "0", code=1, error="triplebit:")
    assert not run("dataset-checkpoint", "data", "--progress", "--progress", code=1, error="triplebit:")
    assert not run("dataset-checkpoint", "data", "--timing", "--timing", code=1, error="triplebit:")
    assert not run("dataset-checkpoint", "data", "--wal-only", "--no-locked-rebuild",
                   code=1, error="expected --wal-only")
    assert not run("dataset-checkpoint", "data", "--no-locked-rebuild", "--no-locked-rebuild",
                   code=1, error="triplebit:")
    opted_in, opted_in_events = compact("--timing", "--no-locked-rebuild")
    assert json.loads(opted_in)["deferred"] is False and opted_in_events == noop_events
    assert run("dataset-checkpoint", "data", "--no-locked-rebuild") == "checkpointed\t0 graphs\n"
    timed_output, timed_noop = compact("--timing")
    timed = json.loads(timed_output)
    assert timed["compacted_graphs"] == 0 and len(timed["attempts"]) == 1
    attempt, = timed["attempts"]
    assert not attempt["locked_rebuild"] and attempt["staged_graphs"] == 0
    assert all(attempt[key] == 0 for key in ("writer_wait_ns", "writer_hold_ns", "graph_open_replay_ns",
                                            "encode_ns", "snapshot_sync_ns", "revalidate_ns",
                                            "install_ns", "catalog_publish_ns"))
    assert 0 <= attempt["catalog_pin_ns"] <= timed["total_ns"]
    assert timed_noop == noop_events
    assert not run("dataset-checkpoint", "data", "--timing", "--memory-mib", "0", code=1, error="triplebit:")
    unused_reader, broken_stderr = os.pipe()
    os.close(unused_reader)
    try:
        closed = subprocess.run([binary, "dataset-checkpoint", "data", "--progress"], cwd=root,
                                stdout=subprocess.PIPE, stderr=broken_stderr, timeout=30, check=True)
        assert closed.stdout == b"checkpointed\t0 graphs\n"
    finally:
        os.close(broken_stderr)
    assert all(line.endswith("\t0") for line in run("dataset-info", "data").splitlines()[1:])
    def vacuum(expected_code=0):
        result = subprocess.run([binary, "dataset-vacuum", "data", "--progress"], cwd=root,
                                timeout=30, capture_output=True, text=True)
        assert result.returncode == expected_code, (result.stdout, result.stderr)
        events = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        return result.stdout, events

    catalog = head.read_bytes()
    live_base = next(p for p in head.parent.glob("graph-*.tb") if p.name.encode() in catalog)
    graph_id = "-".join(live_base.stem.split("-")[1:3])
    stale_files = [head.parent / f".triplebit-v5-{graph_id}-99-{i:06d}" for i in range(75)]
    for obsolete in stale_files:
        obsolete.write_bytes(b"interrupted staging file")
    unrelated = head.parent / "vacuum-unrelated.txt"
    unrelated.write_bytes(b"preserve")
    with (head.parent / "READERS").open("rb") as reader_lock:
        fcntl.flock(reader_lock, fcntl.LOCK_SH)
        failed_output, failed = vacuum(expected_code=1)
        assert not failed_output
        assert [event["phase"] for event in failed] == ["waiting_for_writer", "checking_readers"]
        assert all(p.exists() for p in stale_files) and head.read_bytes() == catalog

    token = json.loads(run("dataset-verify", "data", "--with-version"))["version"]
    for flags in ((), ("--verify-before-exclusive",)):
        assert not run("dataset-vacuum", "data", *flags, "--expect-version", "stale",
                       code=4, error="choose a current version for vacuum")
        assert all(p.exists() for p in stale_files) and head.read_bytes() == catalog
    for flags in (("--expect-version",), ("--expect-version", ""), ("--expect-version", "--progress"),
                  ("--expect-version", token, "--expect-version", token)):
        assert not run("dataset-vacuum", "data", *flags, code=1, error="without duplicates")
    protected_link = head.parent / f".triplebit-v5-{graph_id}-99-link00"
    protected_link.symlink_to(unrelated.name)
    before = {p.name: p.read_bytes() for p in head.parent.iterdir() if p.is_file() and not p.is_symlink()}
    preview_args = ("dataset-vacuum", "data", "--dry-run", "--expect-version", token)
    preview = json.loads(run(*preview_args, "--progress", diagnostics=['"phase":"preview_complete"']))
    assert preview == json.loads(run(*preview_args, "--verify-before-exclusive"))
    assert preview["status"] == "preview" and preview["version"] == token
    assert preview["reclaimable_files"] >= len(stale_files)
    assert preview["reclaimable_logical_bytes"] >= sum(p.stat().st_size for p in stale_files)
    assert before == {p.name: p.read_bytes() for p in head.parent.iterdir() if p.is_file() and not p.is_symlink()}
    assert not run("dataset-vacuum", "data", "--dry-run", "--expect-version", "stale", code=4)
    assert not run("dataset-vacuum", "data", "--dry-run", "--dry-run", code=1)
    with (head.parent / "READERS").open("rb") as reader_lock:
        fcntl.flock(reader_lock, fcntl.LOCK_SH)
        assert not run(*preview_args, "--verify-before-exclusive", code=75, error="vacuum deferred")
    output, cleaned = vacuum()
    removed = int(output.split()[1])
    assert removed == preview["reclaimable_files"]
    assert protected_link.is_symlink()
    assert preview["reclaimable_logical_bytes"] == sum(
        len(content) for name, content in before.items()
        if name != "GRAPH-OWNERS" and not (head.parent / name).exists())
    assert preview["would_remove_graph_owners"] == (
        "GRAPH-OWNERS" in before and not (head.parent / "GRAPH-OWNERS").exists())
    print("Managed vacuum dry run matches actual file count and logical bytes without deleting data")
    assert output == f"removed\t{removed} files\n" and removed >= len(stale_files)
    assert [event["phase"] for event in cleaned] == [
        "waiting_for_writer", "checking_readers", "verifying",
        *(["graph_verified"] * len(rows)), "reclaiming",
        *(["files_unlinked"] * (removed // 64)), "complete"]
    verified = [e for e in cleaned if e["phase"] == "graph_verified"]
    assert [event["graph"] for event in verified] == [None, "<urn:added>", "<urn:empty>", "<urn:g>"]
    assert [event["verified_graphs"] for event in verified] == list(range(1, len(rows) + 1))
    assert [e["removed_files"] for e in cleaned if e["phase"] == "files_unlinked"] == list(range(64, removed + 1, 64))
    assert cleaned[-1] == {"phase": "complete", "verified_graphs": len(rows),
                           "total_graphs": len(rows), "removed_files": removed}
    assert all(not p.exists() for p in stale_files) and head.read_bytes() == catalog
    assert unrelated.read_bytes() == b"preserve" and live_base.is_file()
    assert vacuum()[1][-1]["removed_files"] == 0
    assert run("dataset-vacuum", "data") == "removed\t0 files\n"
    stale_files[0].write_bytes(b"one more obsolete file")
    assert run("dataset-vacuum", "data", "--verify-before-exclusive",
               "--expect-version", token) == "removed\t1 files\n"
    assert not stale_files[0].exists() and head.read_bytes() == catalog
    assert json.loads(run("dataset-verify", "data", "--with-version"))["version"] == token
    print("Version-pinned vacuum CLI rejects stale input without cleanup and accepts the verified token")
    assert not run("dataset-vacuum", "data", "--unknown", code=1, error="expected dataset-vacuum --progress")
    run("dataset-backup", "data", "backup-data")
    backup = root / "backup-data"
    backup_files = {p.name: p.read_bytes() for p in backup.iterdir()}
    siblings = set(root.iterdir())
    assert run("dataset-backup-verify", "backup-data") == "verified\t4 graphs\n"
    prior_verify = json.loads(run("dataset-backup-verify", "backup-data", "--with-archive-id"))
    archive_id = prior_verify["archive_id"]
    assert json.loads(run("dataset-backup-list", "backup-data", "--limit", "1")) == {
        "check": "catalog_only", "archive_id": archive_id, "graphs": [None], "next_offset": 1}
    assert json.loads(run("dataset-backup-list", "backup-data", "--offset", "1", "--expect-archive-id",
                          archive_id)) == {"check": "catalog_only", "archive_id": archive_id,
                                          "graphs": ["urn:added", "urn:empty", "urn:g"], "next_offset": None}
    recovered = ("dataset-backup-export", "backup-data", "--graph", "<urn:empty>")
    assert not run(*recovered, "--expect-archive-id", archive_id)
    assert not run(*recovered, "--expect-archive-id", "wrong", code=4, error="backup archive ID does not match")
    assert not run(*recovered, "--output", "", code=1, error="expected an export file path")
    q_backup = ("dataset-backup-query", "backup-data", "-")
    assert json.loads(run(*q_backup, "--graph", "<urn:empty>", "--format", "json",
                          "--expect-archive-id", archive_id, data="ASK { ?s ?p ?o }"))["boolean"] is False
    assert not run(*q_backup, "--graph", "<urn:empty>", "--expect-archive-id", "wrong", code=4,
                   error="backup archive ID does not match", data="not SPARQL")
    assert not run(*q_backup, code=1, error="requires --graph", data="ASK {}")
    assert not run(*q_backup, "--graph", "DEFAULT", "--expect-version", archive_id, code=1,
                   error="unexpected or duplicate", data="ASK {}")
    expected_usage = {"used": 0, "limit": 1024, "remaining": 1024}
    checked_archive = {**prior_verify, "receipt_usage_after_restore": expected_usage}
    assert prior_verify == {"status": "verified", "archive_id": archive_id, "graphs": 4}
    assert json.loads(run("dataset-backup-verify", "backup-data", "--with-receipt-usage")) == checked_archive
    assert json.loads(run("dataset-backup-verify", "backup-data", "--expect-archive-id", archive_id,
                          "--with-receipt-usage")) == checked_archive
    assert not run("dataset-backup-verify", "backup-data", "--with-receipt-usage",
                   "--expect-archive-id", "wrong", code=4, error="backup archive ID does not match")
    assert not run("dataset-backup-verify", "backup-data", "--with-receipt-usage",
                   "--with-receipt-usage", code=1, error="invalid dataset-backup-verify option")
    assert not run("dataset-backup-verify", "backup-data", "--expect-archive-id",
                   "--with-receipt-usage", code=1, error="missing archive ID")
    gate = ("dataset-backup-verify", "backup-data", "--expect-archive-id", archive_id,
            "--require-receipt-headroom")
    assert json.loads(run(*gate, "1024")) == {**checked_archive, "required_receipt_headroom": 1024}
    assert json.loads(run(*gate, "0")) == {**checked_archive, "required_receipt_headroom": 0}
    expected_expanded = {"used": 0, "limit": 4096, "remaining": 4096}
    assert json.loads(run(*gate, "4096", "--restore-receipt-limit", "4096")) == {
        **prior_verify, "receipt_usage_after_restore": expected_expanded, "required_receipt_headroom": 4096}
    assert not run(*gate, "1025", code=1, error="1024 available, 1025 required")
    assert not run(*gate, "-1", code=1, error="nonnegative receipt headroom")
    assert not run(*gate, "0", "--require-receipt-headroom", "0", code=1, error="invalid dataset-backup-verify option")
    assert not run("dataset-backup-verify", "backup-data", "--expect-archive-id", "wrong",
                   "--require-receipt-headroom", "0", code=4, error="backup archive ID does not match")
    assert not run("dataset-backup-verify", "backup-data", "--with-archive-id",
                   "--require-receipt-headroom", "0", code=1, error="cannot be combined")
    assert set(root.iterdir()) == siblings and {p.name: p.read_bytes() for p in backup.iterdir()} == backup_files
    assert not run("dataset-backup-verify", "data", code=1, error="open dataset head")
    for name in ("BACKUP", next(p.name for p in backup.glob("graph-*.tb"))):
        (backup / name).write_bytes(backup_files[name][:8])
        assert not run("dataset-backup-verify", "backup-data", code=1, error="triplebit:")
        assert not run("dataset-backup-verify", "backup-data", "--with-receipt-usage",
                       code=1, error="triplebit:")
        assert not run(*gate, "0", code=1, error="triplebit:")
        assert (backup / name).read_bytes() == backup_files[name][:8]
        assert not run("dataset-restore", "backup-data", "rejected-restore", code=1, error="triplebit:")
        assert not run("dataset-restore", "backup-data", "rejected-restore", "--require-receipt-headroom",
                       "1", "--with-receipt", code=1, error="triplebit:")
        assert set(root.iterdir()) == siblings
        (backup / name).write_bytes(backup_files[name])
    assert {p.name: p.read_bytes() for p in backup.iterdir()} == backup_files
    # TBDBAK01 has no header flags, blank-scope metadata, or receipts.
    # Keep the genuine graph components and catalogue identity from TBDBAK02.
    current_backup = backup_files["BACKUP"]
    assert current_backup.startswith(b"TBDBAK02")
    cursor = 9

    def archive_number():
        nonlocal cursor
        value, shift = 0, 0
        while True:
            byte = current_backup[cursor]
            cursor += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value
            shift += 7

    def skip_archive_text():
        nonlocal cursor
        n = archive_number()
        cursor += n

    skip_archive_text()
    count = archive_number()
    legacy_head = bytearray(b"TBDBAK01" + current_backup[9:cursor])
    for _ in range(count):
        start = cursor
        skip_archive_text()  # graph name
        skip_archive_text()  # snapshot filename
        cursor += 24         # snapshot identity
        legacy_head.extend(current_backup[start:cursor])
        skip_archive_text()  # blank origin
        skip_archive_text()  # blank escape
        assert archive_number() == 0
        legacy_head.append(0)
    assert cursor == len(current_backup) - 4
    legacy_head.extend(struct.pack("<I", zlib.crc32(legacy_head)))
    legacy_backup = root / "legacy-backup"
    legacy_backup.mkdir()
    for name in backup_files:
        (legacy_backup / name).write_bytes(legacy_head if name == "BACKUP" else backup_files[name])
    assert json.loads(run("dataset-backup-verify", "legacy-backup", "--with-receipt-usage")) == checked_archive

    guarded = ("dataset-restore", "backup-data", "receipt-guard-restore", "--with-receipt")
    siblings = set(root.iterdir())
    assert not run(*guarded, "--require-receipt-headroom", "1025", code=1,
                   error="1024 available, 1025 required")
    assert not run(*guarded, "--require-receipt-headroom", "1025", "--expect-archive-id",
                   "wrong", code=4, error="backup archive ID does not match")
    for bad in ("-1", "1.5", "18446744073709551616", ""):
        assert not run(*guarded, "--require-receipt-headroom", bad, code=1,
                       error="expected a nonnegative receipt headroom")
    assert not run(*guarded, "--require-receipt-headroom", code=1, error="missing value")
    assert not run(*guarded, "--require-receipt-headroom", "0", "--require-receipt-headroom", "1",
                   code=1, error="duplicate")
    assert set(root.iterdir()) == siblings
    restored_summary = json.loads(run(*guarded, "--require-receipt-headroom", "1024",
                                      "--expect-archive-id", archive_id))
    assert restored_summary == {"status": "restored", "archive_id": archive_id,
                                "restored_version": restored_summary["restored_version"], "graphs": 4}
    assert json.loads(run("dataset-write-receipts", "receipt-guard-restore")) == {
        "version": restored_summary["restored_version"], **expected_usage}
    assert not run("dataset-backup-verify", "backup-data", "--restore-receipt-limit", "4096",
                   code=1, error="requires --with-receipt-usage")
    assert not run("dataset-backup-verify", "backup-data", "--with-receipt-usage",
                   "--restore-receipt-limit", "2048", code=1, error="1024 or 4096")
    assert not run("dataset-restore", "backup-data", "expanded-empty", "--restore-receipt-limit", "4097",
                   code=1, error="1024 or 4096")
    run("dataset-restore", "backup-data", "expanded-empty", "--restore-receipt-limit", "4096",
        "--require-receipt-headroom", "4096")
    assert (root / "expanded-empty" / "HEAD").read_bytes().startswith(b"TBDSET06")
    empty_expanded = json.loads(run("dataset-write-receipts", "expanded-empty"))
    assert (empty_expanded["used"], empty_expanded["limit"], empty_expanded["remaining"]) == (0, 4096, 4096)
    run("dataset-restore", "backup-data", "restored-data")
    assert set(run("dataset-export", "restored-data", "nquads").splitlines()) == set(quads.splitlines())
    assert run("dataset-list", "restored-data") == run("dataset-list", "data")
    assert run("dataset-info", "restored-data") == run("dataset-info", "data")
    pin = json.loads(run("dataset-list", "restored-data", "--json"))["version"]
    comparison = ("dataset-backup-compare-counts", "backup-data", "restored-data",
                  "--expect-archive-id", archive_id, "--expect-version", pin)
    assert json.loads(run(*comparison, "--graph-memory-mib", "1")) == {
        "status": "match", "check": "graph_triple_counts", "archive_id": archive_id,
        "dataset_version": pin, "differences": []}
    assert not run("dataset-backup-compare-counts", "backup-data", "restored-data",
                   "--expect-archive-id", archive_id, code=1, error="requires --expect-archive-id")
    exact = ("dataset-backup-compare-graph", "backup-data", "restored-data",
             "--expect-archive-id", archive_id, "--expect-version", pin)
    assert json.loads(run(*exact, "--graph", "<urn:empty>")) == {
        "status": "match", "check": "ground_rdf_triples", "archive_id": archive_id,
        "dataset_version": pin, "scope": "single_graph", "graph": "urn:empty",
        "archive_only": 0, "dataset_only": 0}
    assert not run(*exact, code=1, error="requires --graph")
    assert run("dataset-verify", "restored-data") == "verified\t4 graphs\n"
    stats_query = "SELECT ?s ?o { ?s <urn:p> ?o }"
    assert "distinct_subjects=" not in run("dataset-explain", "restored-data", "-", data=stats_query)
    assert run("dataset-analyze", "restored-data") == "analyzed\t3 graph-predicate pairs\n"
    stats_plan = run("dataset-explain", "restored-data", "-", data=stats_query)
    assert "distinct_subjects=1" in stats_plan and "peak_subject_degree=1" in stats_plan
    assert run("dataset-query", "restored-data", "-", data=graph_list) == run(
        "dataset-query", "data", "-", data=graph_list)

    run("dataset-create", "persisted-text")
    run("dataset-update", "persisted-text", "-", data='''INSERT DATA {
        <urn:local> <urn:label> "alpha"@fr .
        GRAPH <urn:g> { <urn:left> <urn:label> "alpha alpha"@en .
                        <urn:right> <urn:label> "alpha beta"@en .
                        <urn:excluded> <urn:other> "alpha"@en }
    }''')
    def build_text(file, *options, code=0, error=None):
        return run("dataset-text-index", "persisted-text", file, *options, code=code, error=error)

    def search_text(file, query, *options, code=0, error=None):
        return run("dataset-text-search", "persisted-text", file, query, *options, code=code, error=error)

    options = ("--graph", "<urn:g>", "--predicate", "<urn:label>")
    index_info = json.loads(build_text("g.tbtext", *options))
    assert index_info["graph"] == "<urn:g>" and index_info["documents"] == 2
    assert json.loads(build_text("g-again.tbtext", *options)) == index_info
    original_index = (root / "g.tbtext").read_bytes()
    assert (root / "g-again.tbtext").read_bytes() == original_index
    assert not build_text("g.tbtext", *options, code=1, error="publish new index")
    assert (root / "g.tbtext").read_bytes() == original_index
    assert not list(root.glob(".triplebit-text-*"))
    run("build", "-", "text-reference.tb", data='<urn:left> <urn:label> "alpha alpha"@en .\n'
        '<urn:right> <urn:label> "alpha beta"@en .\n')
    expected = run("text-search", "text-reference.tb", "alpha", "--lang", "en")
    assert search_text("g.tbtext", "alpha", "--lang", "en") == expected
    assert not search_text("g.tbtext", "alpha", "--lang", "fr")
    assert search_text("g.tbtext", "alpha", "--limit", "1") == expected.splitlines(keepends=True)[0]
    assert json.loads(build_text("default.tbtext"))["graph"] is None
    assert search_text("default.tbtext", "alpha").startswith("<urn:local>\t")
    (root / "invalid.tbtext").write_bytes(original_index[:-1])
    assert not search_text("invalid.tbtext", "alpha", code=1, error="invalid persisted text index")
    run("dataset-backup", "persisted-text", "text-backup")
    run("dataset-restore", "text-backup", "text-restored")
    assert not run("dataset-text-search", "text-restored", "g.tbtext", "alpha", code=4, error="text index is stale")
    run("dataset-update", "persisted-text", "-", data='''DELETE DATA {
        GRAPH <urn:g> { <urn:left> <urn:label> "alpha alpha"@en }
    }; INSERT DATA {
        GRAPH <urn:g> { <urn:new> <urn:label> "alpha alpha alpha"@en }
    }''')
    assert not search_text("g.tbtext", "alpha", code=4, error="text index is stale")
    latest = json.loads(build_text("g-new.tbtext", *options))
    assert latest["version"] != index_info["version"]
    current = search_text("g-new.tbtext", "alpha")
    assert current.startswith("<urn:new>\t") and "<urn:left>" not in current

    run("dataset-create", "refresh-text")
    run("dataset-update", "refresh-text", "-", data='''INSERT DATA { GRAPH <urn:docs> {
       <urn:a> <urn:label> "alpha turbine" .
       <urn:b> <urn:label> "turbine deleted" .
       <urn:keep> <urn:label> "turbine turbine stable"@en .
    } }''')
    args_text = ("--graph", "<urn:docs>", "--predicate", "<urn:label>")
    run("dataset-text-index", "refresh-text", "v1.text", *args_text)
    initial_bytes = (root / "v1.text").read_bytes()

    # Previously published read-only sidecars remain searchable, but lack
    # the source metadata required for a proven incremental refresh.
    payload = initial_bytes[:-64]
    pos = 8
    for _ in range(3):
        pos += 4 + struct.unpack_from("<I", payload, pos)[0]
    end = pos + 4 + struct.unpack_from("<I", payload, pos)[0]
    legacy = b"TBTEXT01" + payload[8:pos] + payload[end:]
    (root / "legacy.text").write_bytes(legacy + hashlib.sha256(legacy).hexdigest().encode())
    assert run("dataset-text-search", "refresh-text", "legacy.text", "turbine") == run(
        "dataset-text-search", "refresh-text", "v1.text", "turbine")
    def index_status(dataset, kind, name):
        return json.loads(run("dataset-index-status", dataset, kind, name))

    text_current = index_status("refresh-text", "text", "v1.text")
    assert text_current == {
        "kind": "text", "state": "current", "dataset_version": text_current["index_version"],
        "index_version": text_current["index_version"], "graph": "<urn:docs>", "predicate": "<urn:label>",
        "entries": 3, "dimensions": None, "has_wal_coverage": True,
    }
    text_legacy = index_status("refresh-text", "text", "legacy.text")
    assert text_legacy == {**text_current, "has_wal_coverage": False}
    assert not run("dataset-text-refresh", "refresh-text", "legacy.text", "not-created.text",
                   code=4, error="no WAL coverage")
    run("dataset-update", "refresh-text", "-", data='''DELETE DATA { GRAPH <urn:docs> {
       <urn:a> <urn:label> "alpha turbine" . <urn:b> <urn:label> "turbine deleted" .
    } }; INSERT DATA { GRAPH <urn:docs> {
       <urn:a> <urn:label> "renamed generator" . <urn:c> <urn:label> "new turbine"@en .
    } }''')
    run("dataset-update", "refresh-text", "-", data='''DELETE DATA { GRAPH <urn:docs> {
       <urn:c> <urn:label> "new turbine"@en .
    } }; INSERT DATA { GRAPH <urn:docs> {
       <urn:c> <urn:label> "new turbine final"@en .
    } }''')
    refreshed = json.loads(run("dataset-text-refresh", "refresh-text", "v1.text", "v2.text"))
    assert index_status("refresh-text", "text", "v1.text") == {
        **text_current, "state": "stale", "dataset_version": refreshed["version"],
    }
    text_rebuilt = index_status("refresh-text", "text", "v2.text")
    assert text_rebuilt["state"] == "current" and text_rebuilt["entries"] == 3
    assert refreshed["changed_subjects"] == 3 and refreshed["documents"] == 3
    assert (root / "v1.text").read_bytes() == initial_bytes
    run("dataset-text-index", "refresh-text", "v2-rebuild.text", *args_text)
    for word in ("turbine", "generator", "deleted", "alpha", "stable"):
        assert run("dataset-text-search", "refresh-text", "v2.text", word) == run(
            "dataset-text-search", "refresh-text", "v2-rebuild.text", word)
    current = run("dataset-text-search", "refresh-text", "v2.text", "turbine")
    assert "new turbine final" in current and "turbine turbine stable" in current
    assert "alpha" not in current and "deleted" not in current
    run("dataset-update", "refresh-text", "-", data='''INSERT DATA {
       GRAPH <urn:docs> { <urn:a> <urn:irrelevant> "turbine extra" }
       GRAPH <urn:elsewhere> { <urn:z> <urn:label> "elsewhere turbine" }
    }''')
    untouched = json.loads(run("dataset-text-refresh", "refresh-text", "v2.text", "v3.text"))
    assert untouched["changed_subjects"] == 0 and untouched["version"] != refreshed["version"]
    assert run("dataset-text-search", "refresh-text", "v3.text", "turbine") == current
    run("dataset-update", "refresh-text", "-", data='''INSERT DATA {
       GRAPH <urn:docs> { _:new <urn:label> "blank turbine" }
    }''')
    assert not run("dataset-text-refresh", "refresh-text", "v3.text", "blank-fail.text",
                   code=4, error="rebuild")
    assert not (root / "blank-fail.text").exists()
    run("dataset-checkpoint", "refresh-text")
    assert not run("dataset-text-refresh", "refresh-text", "v3.text", "checkpoint-fail.text",
                   code=4, error="WAL prefix changed")
    assert not (root / "checkpoint-fail.text").exists()
    run("dataset-backup", "refresh-text", "refresh-copy")
    run("dataset-restore", "refresh-copy", "refresh-restored")
    assert not run("dataset-text-refresh", "refresh-restored", "v3.text", "restore-fail.text",
                   code=4, error="WAL prefix changed")

    run("dataset-create", "persisted-vector")
    json_type = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON>"
    vector_fixture = [f'<urn:v{i:02d}> <urn:vec> "[{i+1},1,0]"^^{json_type} .' for i in range(33)]
    run("dataset-update", "persisted-vector", "-", data=(
        "INSERT DATA { GRAPH <urn:vectors> { " + "\n".join(vector_fixture) + " } }"))
    vector_build = ("dataset-vector-index", "persisted-vector")
    vector_search = ("dataset-vector-search", "persisted-vector")
    scope_vector = ("<urn:vec>", "--graph", "<urn:vectors>")
    original_vector = json.loads(run(*vector_build, "old.tbvec", *scope_vector))
    assert original_vector["vectors"] == 33 and original_vector["dimensions"] == 3
    assert original_vector["graph"] == "<urn:vectors>"
    assert json.loads(run(*vector_build, "same.tbvec", *scope_vector)) == original_vector
    vector_current = index_status("persisted-vector", "vector", "old.tbvec")
    assert vector_current == {
        "kind": "vector", "state": "current", "dataset_version": original_vector["version"],
        "index_version": original_vector["version"], "graph": "<urn:vectors>", "predicate": "<urn:vec>",
        "entries": 33, "dimensions": 3, "has_wal_coverage": True,
    }
    raw_vector = (root / "old.tbvec").read_bytes()
    assert raw_vector == (root / "same.tbvec").read_bytes()
    assert not run(*vector_build, "old.tbvec", *scope_vector, code=1, error="publish new index")
    assert (root / "old.tbvec").read_bytes() == raw_vector
    run("build", "-", "vector-reference.tb", data="\n".join(vector_fixture) + "\n")
    for budget in ((), ("--candidates", "6")):
        observed = run(*vector_search, "old.tbvec", "[1,0,0]", "--limit", "3", *budget)
        reference = run("vector-search", "vector-reference.tb", "<urn:vec>", "[1,0,0]", "--limit", "3", *budget)
        assert observed == reference, (budget, observed, reference)
    assert not run(*vector_search, "old.tbvec", "[1,0]", code=1, error="dimension differs")
    assert not run(*vector_search, "old.tbvec", "[1,0,0]", "--limit", "3", "--candidates", "2",
                   code=1, error="candidate budget is smaller")
    (root / "bad.tbvec").write_bytes(raw_vector[:-1])
    assert not run(*vector_search, "bad.tbvec", "[1,0,0]", code=1, error="invalid persisted vector index")
    # A structurally invalid tree must be refused even with a valid checksum.
    tampered = bytearray(raw_vector[:-64])
    pos = 8
    for _ in range(3):
        pos += 4 + struct.unpack_from("<I", tampered, pos)[0]
    assert raw_vector[:8] == b"TBVECT02"
    legacy_body = b"TBVECT01" + raw_vector[8:pos] + raw_vector[pos + 4 + struct.unpack_from("<I", raw_vector, pos)[0]:-64]
    (root / "legacy.tbvec").write_bytes(legacy_body + hashlib.sha256(legacy_body).hexdigest().encode())
    assert run(*vector_search, "legacy.tbvec", "[1,0,0]") == run(*vector_search, "old.tbvec", "[1,0,0]")
    vector_refresh = ("dataset-vector-refresh", "persisted-vector")
    assert not run(*vector_refresh, "legacy.tbvec", "legacy-fail.tbvec", code=4, error="no WAL coverage")
    assert not (root / "legacy-fail.tbvec").exists()
    pos += 4 + struct.unpack_from("<I", tampered, pos)[0]
    dims, n_vec = struct.unpack_from("<II", tampered, pos)
    pos += 8
    for _ in range(n_vec):
        pos += 4 + struct.unpack_from("<I", tampered, pos)[0] + 4 * dims
    root_left = pos + 4 * n_vec + 4 + 8
    struct.pack_into("<I", tampered, root_left, 0xffff_ffff)
    (root / "bad-tree.tbvec").write_bytes(tampered + hashlib.sha256(tampered).hexdigest().encode())
    assert not run("dataset-index-status", "persisted-vector", "vector", "bad-tree.tbvec",
                   code=1, error="invalid persisted vector index")
    assert not run("dataset-index-status", "persisted-vector", "text", "old.tbvec",
                   code=1, error="invalid persisted text index")
    assert not run("dataset-index-status", "persisted-vector", "unknown", "old.tbvec",
                   code=1, error="index kind must be text or vector")
    assert not run(*vector_search, "bad-tree.tbvec", "[1,0,0]", code=1, error="invalid persisted vector index")
    assert json.loads(run(*vector_build, "empty.tbvec", "<urn:vec>"))["vectors"] == 0
    assert index_status("persisted-vector", "vector", "empty.tbvec") == {
        **vector_current, "graph": None, "entries": 0, "dimensions": 0,
    }
    assert not run(*vector_search, "empty.tbvec", "[1,0,0]")
    run("dataset-update", "persisted-vector", "-", data=(
        f'INSERT DATA {{ GRAPH <urn:vectors> {{ <urn:new> <urn:vec> "[1,0,0]"^^{json_type} }} }}'))
    assert not run(*vector_search, "old.tbvec", "[1,0,0]", code=4, error="vector index is stale")
    assert json.loads(run(*vector_build, "new.tbvec", *scope_vector))["version"] != original_vector["version"]
    assert run(*vector_search, "new.tbvec", "[1,0,0]", "--limit", "1") == "<urn:new>\t1\n"

    # Cover an append, deletion, and replacement across separate committed WAL segments.
    run("dataset-update", "persisted-vector", "-", data=f"""
        DELETE DATA {{ GRAPH <urn:vectors> {{
            <urn:v00> <urn:vec> "[1,1,0]"^^{json_type} .
            <urn:v01> <urn:vec> "[2,1,0]"^^{json_type} .
        }} }};
        INSERT DATA {{ GRAPH <urn:vectors> {{ <urn:v01> <urn:vec> "[0,1,0]"^^{json_type} . }} }}
    """)
    refreshed_vector = json.loads(run(*vector_refresh, "old.tbvec", "updated.tbvec"))
    assert index_status("persisted-vector", "vector", "old.tbvec") == {
        **vector_current, "state": "stale", "dataset_version": refreshed_vector["version"],
    }
    assert index_status("persisted-vector", "vector", "updated.tbvec") == {
        **vector_current, "dataset_version": refreshed_vector["version"], "index_version": refreshed_vector["version"],
    }
    assert refreshed_vector["changed_subjects"] == 3 and refreshed_vector["vectors"] == 33
    assert refreshed_vector["dimensions"] == 3
    assert (root / "old.tbvec").read_bytes() == raw_vector
    assert not run(*vector_refresh, "old.tbvec", "updated.tbvec", code=1, error="publish new index")
    updated_raw = (root / "updated.tbvec").read_bytes()
    assert json.loads(run(*vector_build, "rebuilt.tbvec", *scope_vector))["version"] == refreshed_vector["version"]
    for vector in ("[1,0,0]", "[0,1,0]", "[-1,0,0]"):
        for budget in ((), ("--candidates", "6"), ("--candidates", "18")):
            args = (vector, "--limit", "3", *budget)
            assert run(*vector_search, "updated.tbvec", *args) == run(*vector_search, "rebuilt.tbvec", *args)
    assert run(*vector_search, "updated.tbvec", "[0,1,0]", "--limit", "1") == "<urn:v01>\t1\n"
    all_rows = run(*vector_search, "updated.tbvec", "[1,0,0]", "--limit", "40")
    assert len(all_rows.splitlines()) == 33 and "<urn:v00>" not in all_rows
    run("dataset-update", "persisted-vector", "-", data=f"""INSERT DATA {{
        GRAPH <urn:vectors> {{ <urn:v01> <urn:unindexed> "ignore" }}
        GRAPH <urn:other> {{ <urn:incompatible> <urn:vec> "[0,1]"^^{json_type} }}
    }}""")
    rebound_vector = json.loads(run(*vector_refresh, "updated.tbvec", "rebound.tbvec"))
    assert rebound_vector["version"] != refreshed_vector["version"] and rebound_vector["changed_subjects"] == 0
    assert all_rows == run(*vector_search, "rebound.tbvec", "[1,0,0]", "--limit", "40")
    for update, error in (
        (f'<urn:bad> <urn:vec> "[1,0]"^^{json_type} .', "embedding dimensions differ"),
        (f'<urn:v01> <urn:vec> "[0,0,1]"^^{json_type} .', "multiple embeddings"),
    ):
        run("dataset-update", "persisted-vector", "-", data="INSERT DATA { GRAPH <urn:vectors> { " + update + " } }")
        assert not run(*vector_refresh, "rebound.tbvec", "invalid-refresh.tbvec", code=1, error=error)
        assert not (root / "invalid-refresh.tbvec").exists()
        assert (root / "updated.tbvec").read_bytes() == updated_raw
        run("dataset-update", "persisted-vector", "-", data="DELETE DATA { GRAPH <urn:vectors> { " + update + " } }")
    run("dataset-update", "persisted-vector", "-", data="CLEAR GRAPH <urn:vectors>")
    emptied = json.loads(run(*vector_refresh, "rebound.tbvec", "emptied.tbvec"))
    assert emptied["vectors"] == emptied["dimensions"] == 0
    assert not run(*vector_search, "emptied.tbvec", "[1,0,0]")
    run("dataset-checkpoint", "persisted-vector")
    assert not run(*vector_refresh, "emptied.tbvec", "checkpoint-fail.tbvec", code=4, error="WAL prefix changed")
    assert not (root / "checkpoint-fail.tbvec").exists()

    # Sparse eligible subjects include an absent embedding and exclude a perfect match.
    # Test both the direct eligible-row path and the tighter candidate-budget tree path.
    run("dataset-create", "selective-vector")
    vec = [f'<urn:r{i:02d}> <urn:vec> "[1,{i},0]"^^{json_type} .' for i in range(64)]
    tags = [f'<urn:r{i:02d}> <urn:eligible> <urn:yes> .' for i in (3, 7, 20, 30)]
    tags.append('<urn:missing> <urn:eligible> <urn:yes> .')
    run("dataset-update", "selective-vector", "-", data="INSERT DATA { " + "\n".join(vec + tags) + " }")
    run("dataset-text-index", "selective-vector", "sparse.text", "--predicate", "<urn:text>")
    run("dataset-vector-index", "selective-vector", "sparse.vec", "<urn:vec>")
    (root / "selective.rq").write_text("SELECT ?resource { ?resource <urn:eligible> <urn:yes> }")
    (root / "none-eligible.rq").write_text("SELECT ?resource { ?resource <urn:eligible> <urn:absent> }")
    def selective_read(path, *options):
        out = run("dataset-hybrid-search", "selective-vector", "sparse.text", "sparse.vec", "[1,0,0]", "",
                  "--filter", path, "--limit", "2", "--candidates", "2", *options)
        return [line.split("\t")[1] for line in out.splitlines() if line.startswith("hit\t")]
    assert selective_read("selective.rq") == ["<urn:r03>", "<urn:r07>"]
    assert selective_read("selective.rq", "--vector-budget", "4") == ["<urn:r03>", "<urn:r07>"]
    tight = selective_read("selective.rq", "--vector-budget", "2")
    assert len(set(tight)) == 2 and set(tight) <= {"<urn:r03>", "<urn:r07>", "<urn:r20>", "<urn:r30>"}
    assert selective_read("none-eligible.rq", "--vector-budget", "2") == []

    # Eligibility, content, and embeddings are changed in one publication.
    # The higher-scoring decoy must never enter a filtered top-1 window.
    run("dataset-create", "persisted-hybrid")
    def dense(a, b):
        return '"[' + ",".join([str(a), str(b)] + ["0"] * 766) + ']"^^' + json_type

    a_vector, b_before, b_after, decoy = dense(0.8, 0.6), dense(0, 1), dense(0.6, 0.8), dense(1, 0)
    run("dataset-update", "persisted-hybrid", "-", data=f'''INSERT DATA {{
        <urn:B> <urn:eligible> <urn:yes> .
        GRAPH <urn:docs> {{
            <urn:A> <urn:eligible> <urn:yes> ; <urn:text> "alpha turbine" ;
                <urn:vec> {a_vector} ; <urn:source> <urn:originA> .
            <urn:B> <urn:text> "manual" ; <urn:vec> {b_before} ; <urn:source> <urn:originB-old> .
            <urn:D> <urn:text> "turbine turbine" ; <urn:vec> {decoy} .
        }}
    }}''')
    (root / "eligible.rq").write_text("SELECT ?resource WHERE { ?resource <urn:eligible> <urn:yes> }")
    query_vector = "[" + ",".join(["1"] + ["0"] * 767) + "]"
    def build_hybrid(tag):
        text = json.loads(run("dataset-text-index", "persisted-hybrid", tag + ".text",
                              "--graph", "<urn:docs>", "--predicate", "<urn:text>"))
        vectors = json.loads(run("dataset-vector-index", "persisted-hybrid", tag + ".vec", "<urn:vec>",
                                 "--graph", "<urn:docs>"))
        assert text["version"] == vectors["version"] and vectors["dimensions"] == 768
        return text["version"]

    def hybrid_read(text, vector, lexical="turbine", embedding=query_vector, *, code=0, error=None, version=None):
        diagnostics = ("version=" + version + " graph=<urn:docs>",) if version else None
        return run("dataset-hybrid-search", "persisted-hybrid", text, vector, embedding, lexical,
                   "--filter", "eligible.rq", "--limit", "1", "--candidates", "1", "--vector-budget", "1",
                   "--expand", "<urn:source>", code=code, error=error, diagnostics=diagnostics)

    version_a = build_hybrid("before")
    first = hybrid_read("before.text", "before.vec", version=version_a)
    assert first.startswith("hit\t<urn:A>\t") and "alpha turbine" in first
    assert "edge\t<urn:A>\t1\t<urn:A>\t<urn:source>\t<urn:originA>\n" in first
    assert "<urn:B>" not in first and "<urn:D>" not in first
    assert first == hybrid_read("before.text", "before.vec", version=version_a)
    run("dataset-text-index", "persisted-hybrid", "wrong-graph.text")
    assert not hybrid_read("wrong-graph.text", "before.vec", code=1, error="must index the same graph")

    run("dataset-update", "persisted-hybrid", "-", data=f'''DELETE DATA {{
      GRAPH <urn:docs> {{
        <urn:A> <urn:eligible> <urn:yes> .
        <urn:B> <urn:text> "manual" ; <urn:vec> {b_before} ; <urn:source> <urn:originB-old> .
      }}
    }}; INSERT DATA {{
      GRAPH <urn:docs> {{
        <urn:B> <urn:eligible> <urn:yes> ; <urn:text> "new turbine" ;
            <urn:vec> {b_after} ; <urn:source> <urn:originB-new> .
      }}
    }}''')
    assert not hybrid_read("before.text", "before.vec", code=4, error="text index is stale")
    version_b = build_hybrid("after")
    assert version_b != version_a
    assert not hybrid_read("after.text", "before.vec", code=4, error="vector index is stale")
    assert not hybrid_read("before.text", "after.vec", code=4, error="text index is stale")
    current = hybrid_read("after.text", "after.vec", version=version_b)
    assert current.startswith("hit\t<urn:B>\t") and "new turbine" in current
    assert "edge\t<urn:B>\t1\t<urn:B>\t<urn:source>\t<urn:originB-new>\n" in current
    assert "<urn:A>" not in current and "<urn:D>" not in current and "originB-old" not in current
    vector_line, = [line.split("\t") for line in current.splitlines() if line.startswith("vector\t")]
    assert abs(float(vector_line[3]) - 0.6) < 1e-6 and vector_line[5] == b_after
    assert build_hybrid("rebuilt") == version_b
    assert (root / "after.text").read_bytes() == (root / "rebuilt.text").read_bytes()
    assert (root / "after.vec").read_bytes() == (root / "rebuilt.vec").read_bytes()
    assert current == hybrid_read("rebuilt.text", "rebuilt.vec", version=version_b)
    incremental_text = json.loads(run("dataset-text-refresh", "persisted-hybrid", "before.text", "paired.text"))
    incremental_vector = json.loads(run("dataset-vector-refresh", "persisted-hybrid", "before.vec", "paired.vec"))
    assert incremental_text["version"] == incremental_vector["version"] == version_b
    assert incremental_vector["changed_subjects"] == 1 and incremental_vector["dimensions"] == 768
    assert current == hybrid_read("paired.text", "paired.vec", version=version_b)
    lexical = hybrid_read("after.text", "after.vec", embedding="-")
    dense_only = hybrid_read("after.text", "after.vec", lexical="")
    assert lexical.startswith("hit\t<urn:B>\t") and "vector\t" not in lexical
    assert dense_only.startswith("hit\t<urn:B>\t") and "text\t" not in dense_only

    # A1: two graphs share IDs but must never lend one another source metadata.
    run("dataset-create", "evidence")
    ev = "urn:triplebit:evidence:"
    run("dataset-update", "evidence", "-", data=f'''PREFIX e: <{ev}>
      INSERT DATA {{
        GRAPH <urn:scopeA> {{
          <urn:hit> <urn:label> "pump bearing" ; <urn:vec> "[1,0]"^^{json_type} ;
              <urn:eligible> <urn:yes> ; <urn:related> <urn:joint> ;
              e:representation <urn:repA> ; e:start 3 ; e:end 5 .
          <urn:missing> <urn:label> "pump bearing" ; <urn:vec> "[0,1]"^^{json_type} .
          <urn:bad> <urn:label> "pump bearing" ; e:representation <urn:repA> ; e:start 3 ; e:end 999 .
          <urn:partial> <urn:label> "pump bearing" ; e:representation <urn:repA> .
          <urn:duplicate> <urn:label> "pump bearing" ; e:representation <urn:repA>, <urn:repB> .
          <urn:repA> e:document <urn:doc> ; e:revision "r1" ; e:content "😀前缀泵轴后文"@zh .
          <urn:joint> <urn:related> <urn:hit>, <urn:leaf>, <urn:second>, "not a graph node" .
        }}
        GRAPH <urn:scopeB> {{
          <urn:joint> <urn:related> <urn:private-leaf> .
          <urn:hit> <urn:label> "pump bearing" ; <urn:vec> "[1,0]"^^{json_type} ;
              e:representation <urn:repA> ; e:start 3 ; e:end 5 .
          <urn:repA> e:document <urn:other> ; e:revision "private-other" ; e:content "😀前缀别的后文" .
        }}
      }}''')
    run("dataset-text-index", "evidence", "source-a.text", "--graph", "<urn:scopeA>", "--predicate", "<urn:label>")
    run("dataset-vector-index", "evidence", "source-a.vec", "<urn:vec>", "--graph", "<urn:scopeA>")
    run("dataset-text-index", "evidence", "source-b.text", "--graph", "<urn:scopeB>", "--predicate", "<urn:label>")
    run("dataset-vector-index", "evidence", "source-b.vec", "<urn:vec>", "--graph", "<urn:scopeB>")
    (root / "evidence-filter.rq").write_text("SELECT ?resource { ?resource <urn:eligible> <urn:yes> }")
    evidence_base = ("dataset-retrieve", "evidence", "source-a.text", "source-a.vec", "<urn:scopeA>")
    ev_options = ("--filter", "evidence-filter.rq", "--expand", "<urn:related>", "--limit", "1",
                  "--candidates", "1", "--vector-budget", "1", "--edges", "1")
    old_ev = json.loads(run(*evidence_base, "[1,0]", "pump", *ev_options))
    one, = old_ev["hits"]
    assert old_ev["graph"] == "<urn:scopeA>" and one["resource"] == "<urn:hit>"
    assert one["text"]["object"] == '"pump bearing"' and "^^" in one["embedding"]["object"]
    assert one["edges"] == [{"subject": "<urn:hit>", "predicate": "<urn:related>", "object": "<urn:joint>", "depth": 1}]
    assert one["paths"] == [{"target": "<urn:joint>", "edge_indices": [0]}]
    path_opts = ("--filter", "evidence-filter.rq", "--expand", "<urn:related>", "--limit", "1")
    def path_hit(*opts):
        return json.loads(run(*evidence_base, "-", "pump", *path_opts, *opts))["hits"][0]
    expanded = path_hit("--depth", "2", "--edges", "8")
    assert len(expanded["edges"]) == 5
    paths = {p["target"]: p["edge_indices"] for p in expanded["paths"]}
    assert set(paths) == {"<urn:joint>", "<urn:leaf>", "<urn:second>"}
    for target, indices in paths.items():
        chain = [expanded["edges"][i] for i in indices]
        assert len(chain) == (1 if target == "<urn:joint>" else 2)
        current = expanded["resource"]
        for depth, edge in enumerate(chain, 1):
            assert edge["subject"] == current and edge["predicate"] == "<urn:related>" and edge["depth"] == depth
            current = edge["object"]
        assert current == target
    assert expanded == path_hit("--depth", "2", "--edges", "8")
    depth_one = path_hit("--depth", "1", "--edges", "8")
    assert depth_one["paths"] == one["paths"] and len(depth_one["edges"]) == 1
    tiny = path_hit("--depth", "2", "--edges", "1")
    assert tiny["paths"] == one["paths"] and len(tiny["edges"]) == 1
    no_edges = path_hit("--depth", "2", "--edges", "0")
    assert no_edges["paths"] == no_edges["edges"] == []
    expected = dict(state="complete", reason=None, document="<urn:doc>", revision="r1", representation="<urn:repA>",
                    start=3, end=5, quote="泵轴")
    assert one["source"] == expected
    sources = {h["resource"]: h["source"] for h in json.loads(run(*evidence_base, "-", "pump"))["hits"]}
    assert sources["<urn:missing>"]["state"] == "missing" and sources["<urn:missing>"]["quote"] is None
    assert sources["<urn:bad>"]["state"] == "invalid" and sources["<urn:bad>"]["reason"] == "invalid_span"
    assert sources["<urn:partial>"]["state"] == "partial" and sources["<urn:partial>"]["reason"] == "no_span"
    assert sources["<urn:duplicate>"]["reason"] == "invalid_representation"
    assert json.loads(run(*evidence_base, "-", "nonexistent"))["hits"] == []
    assert not run("dataset-retrieve", "evidence", "source-a.text", "source-a.vec", "<urn:scopeB>", "-", "pump",
                   code=1, error="requested evidence graph")
    assert not run("dataset-retrieve", "evidence", "source-a.text", "source-b.vec", "<urn:scopeA>", "-", "pump",
                   code=1, error="must index the same graph")
    assert not run(*evidence_base, "-", "pump", "--limit", "33", code=1, error="retrieval limits")
    other = json.loads(run("dataset-retrieve", "evidence", "source-b.text", "source-b.vec", "<urn:scopeB>", "-", "pump"))
    assert other["hits"][0]["source"] == {**expected, "document": "<urn:other>", "revision": "private-other", "quote": "别的"}
    # Same quote after a version change is still a distinct citation.
    run("dataset-update", "evidence", "-", data=f'''PREFIX e: <{ev}>
      DELETE DATA {{ GRAPH <urn:scopeA> {{
        <urn:hit> e:representation <urn:repA> .
        <urn:missing> <urn:label> "pump bearing" .
      }} }};
      INSERT DATA {{ GRAPH <urn:scopeA> {{
        <urn:hit> e:representation <urn:repA2> ; <urn:related> <urn:spoke> .
        <urn:spoke> <urn:related> <urn:leaf> .
        <urn:repA2> e:document <urn:doc> ; e:revision "r2" ; e:content "😺新篇泵轴新文"@zh .
      }} }}''')
    assert not run(*evidence_base, "-", "pump", code=4, error="text index is stale")
    run("dataset-text-refresh", "evidence", "source-a.text", "source-next.text")
    assert not run("dataset-retrieve", "evidence", "source-next.text", "source-a.vec", "<urn:scopeA>", "-", "pump",
                   code=4, error="vector index is stale")
    run("dataset-vector-refresh", "evidence", "source-a.vec", "source-next.vec")
    latest = json.loads(run("dataset-retrieve", "evidence", "source-next.text", "source-next.vec", "<urn:scopeA>",
                            "-", "pump", *ev_options))
    assert latest["version"] != old_ev["version"]
    assert latest["hits"][0]["source"] == {**expected, "revision": "r2", "representation": "<urn:repA2>"}

    tied = json.loads(run("dataset-retrieve", "evidence", "source-next.text", "source-next.vec", "<urn:scopeA>",
                          "-", "pump", *path_opts, "--depth", "2", "--edges", "8"))["hits"][0]
    assert sum(e["object"] == "<urn:leaf>" for e in tied["edges"]) == 2
    witness, = [p for p in tied["paths"] if p["target"] == "<urn:leaf>"]
    first, last = (tied["edges"][i] for i in witness["edge_indices"])
    assert first["subject"] == "<urn:hit>" and first["object"] == last["subject"] and last["object"] == "<urn:leaf>"

    run("dataset-create", "neighbors")
    run("dataset-update", "neighbors", "-", data='''CREATE GRAPH <urn:empty>;
        INSERT DATA {
            <urn:a> <urn:p> <urn:b>, <urn:a> .
            <urn:b> <urn:p> <urn:a> .
            <urn:a> <urn:label> "北京"@zh .
            GRAPH <urn:blue> {
                <urn:a> <urn:p> <urn:b> .
                <urn:c> <urn:p> <urn:a> .
                _:near <urn:p> <urn:a> .
            }
            GRAPH <urn:red> { <urn:a> <urn:p> <urn:d> }
        }''')
    center = ("dataset-neighbors", "neighbors", "<urn:a>")
    def nearest(*options):
        return json.loads(run(*center, *options))

    default = nearest()
    assert default["truncated"] is False
    assert len(default["edges"]) == 3
    assert all(e["graph"] is None and e["direction"] == "out" for e in default["edges"])
    assert any(e["object"] == '"北京"@zh' for e in default["edges"])
    all_edges = nearest("--direction", "both", "--all-graphs", "--predicate", "<urn:p>")
    assert all_edges["truncated"] is False and len(all_edges["edges"]) == 7, all_edges
    assert sum(e["subject"] == e["object"] for e in all_edges["edges"]) == 1
    assert {e["graph"] for e in all_edges["edges"] if e["subject"] == "<urn:a>" and e["object"] == "<urn:b>"} == {
        None, "<urn:blue>"}
    incoming = nearest("--direction", "in", "--graph", "<urn:blue>", "--max-edges", "2")
    assert incoming["truncated"] is False and len(incoming["edges"]) == 2
    assert all(e["neighbor"] == e["subject"] and e["object"] == "<urn:a>" and e["direction"] == "in"
               for e in incoming["edges"])
    blank = next(e["subject"] for e in incoming["edges"] if e["subject"].startswith("_:"))
    blank_result = json.loads(run("dataset-neighbors", "neighbors", blank, "--graph", "<urn:blue>"))
    assert len(blank_result["edges"]) == 1 and blank_result["edges"][0]["neighbor"] == "<urn:a>"
    assert nearest("--graph", "<urn:empty>") == {"truncated": False, "edges": []}
    assert not run(*center, "--graph", "<urn:missing>", code=1, error="unknown neighbor graph")
    assert not run(*center, "--all-graphs", "--graph", "<urn:blue>", code=1, error="neighbor option")
    assert not run(*center, "--max-edges", "0", code=1, error="--max-edges")
    assert not run("dataset-neighbors", "neighbors", '"bad"', code=1, error="neighbor resource")
    assert json.loads(run("dataset-neighbors", "neighbors", "<urn:unknown>"))["edges"] == []
    versioned = nearest("--with-version", "--all-graphs", "--direction", "both", "--predicate", "<urn:p>")
    token = versioned.pop("version")
    # Native personalized rank must be exercised, not merely enumerated.
    # One round on the default graph follows a->a and a->b equally;
    # teleport 0.15 to a gives 0.575 and 0.425. The label edge is excluded.
    rank = json.loads(run("dataset-personalized-rank", "neighbors", "<urn:a>",
                          "--predicate", "<urn:p>", "--max-hops", "1",
                          "--iterations", "1", "--expect-version", token))
    assert rank["status"] == "complete" and rank["version"] == token
    assert rank["seed"] == "<urn:a>" and rank["graph"] is None and rank["predicates"] == ["<urn:p>"]
    assert (rank["examined_edges"], rank["transition_edges"], rank["discovered_nodes"],
            rank["expanded_nodes"], rank["iterations"]) == (2, 2, 2, 1, 1)
    assert rank["total_mass"] == 1.0
    assert [(entry["iri"], entry["hop"]) for entry in rank["ranks"]] == [("<urn:a>", 0), ("<urn:b>", 1)]
    assert all(abs(entry["score"] - expected) < 1e-12
               for entry, expected in zip(rank["ranks"], (0.575, 0.425)))
    pinned_blank = next(e["subject"] for e in versioned["edges"] if e["subject"].startswith("_:"))
    version_cmd = ("dataset-neighbors", "neighbors", pinned_blank, "--graph", "<urn:blue>")
    same_version = json.loads(run(*version_cmd, "--expect-version", token))
    assert same_version["version"] == token
    assert same_version["edges"][0]["neighbor"] == "<urn:a>"
    pinned_path = json.loads(run("dataset-shortest-path", "neighbors", pinned_blank, "<urn:d>",
                                 "--all-graphs", "--expect-version", token))
    assert pinned_path["version"] == token and pinned_path["status"] == "found"
    assert [edge["graph"] for edge in pinned_path["edges"]] == ["<urn:blue>", "<urn:red>"]
    run("dataset-backup", "neighbors", "neighbors-copy")
    run("dataset-restore", "neighbors-copy", "neighbors-restored")
    assert not run("dataset-neighbors", "neighbors-restored", pinned_blank, "--expect-version", token,
                   code=4, error="dataset version changed")
    fresh = json.loads(run("dataset-neighbors", "neighbors-restored", "<urn:a>",
                           "--with-version", "--all-graphs"))
    assert fresh["version"] != token
    assert any(edge["graph"] == "<urn:red>" and edge["object"] == "<urn:d>" for edge in fresh["edges"])
    spokes = " ".join(f"<urn:hub> <urn:p> <urn:n{i}> ." for i in range(512))
    run("dataset-update", "neighbors", "-", data="INSERT DATA { " + spokes + " }")
    hub = json.loads(run("dataset-neighbors", "neighbors", "<urn:hub>", "--max-edges", "5"))
    assert hub["truncated"] is True and len(hub["edges"]) == 5
    assert len({e["neighbor"] for e in hub["edges"]}) == 5
    assert not run(*version_cmd, "--expect-version", token, code=4, error="dataset version changed")
    assert not run("dataset-shortest-path", "neighbors", pinned_blank, "<urn:d>",
                   "--all-graphs", "--expect-version", token, code=4, error="dataset version changed")
    assert nearest("--with-version")["version"] != token
    assert not run(*center, "--with-version", "--expect-version", token,
                   code=1, error="duplicate neighbor option")


    run("dataset-create", "paths")
    run("dataset-update", "paths", "-", data='''CREATE GRAPH <urn:empty>;
        INSERT DATA {
            <urn:start> <urn:p> <urn:offscope> .
            GRAPH <urn:blue> {
                <urn:start> <urn:p> <urn:left>, <urn:right> .
                <urn:left> <urn:p> <urn:start> .
                <urn:start> <urn:fast> <urn:goal> .
                <urn:right> <urn:p> <urn:detour> .
            }
            GRAPH <urn:red> {
                <urn:left> <urn:p> <urn:goal> .
                <urn:right> <urn:p> <urn:goal> .
                <urn:detour> <urn:p> <urn:goal> .
            }
        }''')
    command = ("dataset-shortest-path", "paths")
    pair = ("<urn:start>", "<urn:goal>")
    scope = ("--all-graphs", "--predicate", "<urn:p>")
    def shortest(*options):
        return json.loads(run(*command, *pair, *options))

    assert shortest()["status"] == "unreachable"
    assert shortest("--graph", "<urn:blue>", "--predicate", "<urn:p>")["status"] == "unreachable"
    assert shortest("--graph", "<urn:empty>")["status"] == "unreachable"
    assert shortest(*scope, "--max-hops", "1")["status"] == "hop_limit"
    limit = shortest(*scope, "--max-edges", "1")
    assert limit == {"status": "edge_limit", "examined_edges": 1, "edges": []}, limit
    path = shortest(*scope, "--max-hops", "2")
    assert path["status"] == "found" and len(path["edges"]) == 2, path
    first, second = path["edges"]
    assert (first["subject"], first["graph"], first["predicate"]) == ("<urn:start>", "<urn:blue>", "<urn:p>")
    assert first["object"] in ("<urn:left>", "<urn:right>")
    assert (second["subject"], second["object"], second["graph"]) == (first["object"], "<urn:goal>", "<urn:red>")
    assert shortest(*scope, "--max-hops", "2") == path  # Same snapshot, deterministic tie.
    fast = shortest("--all-graphs")
    assert fast["status"] == "found" and len(fast["edges"]) == 1 and fast["edges"][0]["predicate"] == "<urn:fast>"
    reverse = json.loads(run(*command, *pair[::-1], *scope, "--direction", "in"))
    assert reverse["status"] == "found" and len(reverse["edges"]) == 2
    assert all(e["direction"] == "in" and e["neighbor"] == e["subject"] for e in reverse["edges"])
    assert reverse["edges"][0]["object"] == "<urn:goal>" and reverse["edges"][1]["subject"] == "<urn:start>"
    either = json.loads(run(*command, *pair[::-1], *scope, "--direction", "both"))
    assert either["status"] == "found" and len(either["edges"]) == 2
    unknown = json.loads(run(*command, "<urn:absent>", "<urn:absent>", *scope))
    assert unknown == {"status": "unreachable", "examined_edges": 0, "edges": []}
    same = json.loads(run(*command, "<urn:goal>", "<urn:goal>", "--all-graphs"))
    assert same["status"] == "found" and same["edges"] == []
    assert not run(*command, *pair, "--max-hops", "65", code=1, error="--max-hops")
    assert not run(*command, *pair, "--max-hops", "1", "--max-hops", "2", code=1, error="neighbor option")
    assert not run(*command, *pair, "--graph", "<urn:missing>", code=1, error="unknown neighbor graph")
    hub_path = json.loads(run("dataset-shortest-path", "neighbors", "<urn:hub>", "<urn:missing>",
                              "--max-edges", "5"))
    assert hub_path == {"status": "edge_limit", "examined_edges": 5, "edges": []}


    run("dataset-create", "tx-data")
    root.joinpath("staged changes.ru").write_text(
        """CREATE GRAPH <urn:empty>; INSERT DATA {
            <urn:s> <urn:p> <urn:o> . GRAPH <urn:left> { <urn:s> <urn:p> <urn:x> }
        }; LOAD <urn:source> INTO GRAPH <urn:right>""", encoding="utf-8")
    staged = """ASK {
        <urn:s> <urn:p> <urn:o> .
        GRAPH <urn:left> { <urn:s> <urn:p> <urn:x> }
        GRAPH <urn:right> { <urn:a> <urn:label> "alpha" }
    }"""
    root.joinpath("staged.rq").write_text(staged, encoding="utf-8")
    root.joinpath("invalid.ru").write_text("INVALID", encoding="utf-8")
    steps = "BEGIN\nSPARQL staged changes.ru\nQUERY staged.rq\n"
    tx_head = root / "tx-data" / "HEAD"
    before = tx_head.read_bytes()

    def txn(script, **kw):
        return run("dataset-transaction", "tx-data", "-", "--load-source", "<urn:source>",
                   "loaded.nt", data=script, **kw)

    assert txn(steps + "ROLLBACK\n", diagnostics=("rolled back",)) == "true\n"
    assert tx_head.read_bytes() == before
    assert txn(steps + "SPARQL invalid.ru\nCOMMIT\n", code=1,
               error="transaction script line 4:") == "true\n"
    txn(steps + "COMMIT\nQUERY staged.rq\n", code=1, error="unexpected statement after COMMIT")
    txn(steps, code=1, error="must end with COMMIT or ROLLBACK")
    txn("BEGIN\nQUERY -\nCOMMIT\n", code=1, error="require a local file path")
    assert tx_head.read_bytes() == before
    assert run("dataset-query", "tx-data", "-", data=staged) == "false\n"

    root.joinpath("many.ru").write_text("INSERT DATA { " + " ".join(
        f"<urn:row:{n}> <urn:many> <urn:val> ." for n in range(512)) + " }", encoding="utf-8")
    root.joinpath("slow.rq").write_text(
        "SELECT (COUNT(*) AS ?count) { ?a <urn:many> ?x . ?b <urn:many> ?y . ?c <urn:many> ?z }",
        encoding="utf-8")
    run("dataset-transaction", "tx-data", "-", "--timeout-ms", "2", code=1,
        error="query timed out", data="BEGIN\nSPARQL many.ru\nQUERY slow.rq\nCOMMIT\n")
    assert tx_head.read_bytes() == before

    # Synchronize competing processes with the flushed staged query result.
    # No sleep or timing assumption is needed for reader isolation and conflicts.
    with subprocess.Popen([binary, "dataset-transaction", "tx-data", "-", "--load-source",
                           "<urn:source>", "loaded.nt"], cwd=root, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as writer:
        try:
            writer.stdin.write(steps)
            writer.stdin.flush()
            assert select.select([writer.stdout], [], [], 10)[0], "staged preview did not arrive"
            assert writer.stdout.readline() == "true\n"
            assert run("dataset-query", "tx-data", "-", data=staged) == "false\n"
            run("dataset-update", "tx-data", "-", data="INSERT DATA { <urn:other> <urn:p> <urn:o> }")
            competing = tx_head.read_bytes()
            out, err = writer.communicate("COMMIT\n", timeout=10)
            assert writer.returncode == 1 and "dataset" in err and "changed" in err, (out, err)
            assert tx_head.read_bytes() == competing
            assert run("dataset-query", "tx-data", "-", data=staged) == "false\n"
        finally:
            if writer.poll() is None:
                writer.kill()
                writer.wait(timeout=10)

    assert txn(steps + "COMMIT\n# accepted trailing comment\n", diagnostics=("committed:",)) == "true\n"
    assert run("dataset-query", "tx-data", "-", data=staged) == "true\n"
    assert run("dataset-list", "tx-data") == "DEFAULT\n<urn:empty>\n<urn:left>\n<urn:right>\n"
    assert run("dataset-verify", "tx-data") == "verified\t4 graphs\n"

    # Normal SPARQL scripts now optionally bind the complete reviewed
    # catalog, without changing unversioned scripts or graph-edit receipts.
    versioned = "versioned-script"
    run("dataset-create", versioned)
    run("dataset-update", versioned, "-", data="""
        PREFIX sh: <http://www.w3.org/ns/shacl#>
        INSERT DATA {
          <urn:input> <urn:p> <urn:old> .
          <urn:alice> <urn:email> <urn:current> .
          GRAPH <urn:rules> {
            <urn:rule> sh:targetNode <urn:alice>; sh:path <urn:email>; sh:minCount 1 .
          }
        }; CREATE GRAPH <urn:derived>; CREATE GRAPH <urn:independent>
    """)
    prior = json.loads(run("dataset-write-receipts", versioned))
    reviewed = json.loads(run("dataset-write-receipt-policy", versioned, "--require-fenced",
                             "--expect-version", prior["version"]))["receipt_usage"]["version"]
    # A real recorded commit after the operator review; receipt must survive
    # all ordinary script outcomes and competing unrecorded graph commits.
    seed_id = "8" * 32
    seed_cmd = ("dataset-append-graph", versioned, "urn:independent", "--graph-memory-mib", "1",
                "--expect-version", reviewed, "--request-id", seed_id)
    seed = json.loads(run(*seed_cmd, data="<urn:seed> <urn:p> <urn:o> .\n"))
    current = seed["committed_version"]
    assert current != reviewed
    version_cmd = ("dataset-transaction", versioned, "-", "--expect-version")
    rules = ("--validate", "DEFAULT", "<urn:rules>")
    def version_files():
        return {p.name:p.read_bytes() for p in (root/versioned).iterdir() if p.is_file()}
    def version_model():
        return sorted(run("dataset-export", versioned, "nquads").splitlines())
    def version_token():
        return json.loads(run("dataset-list", versioned, "--json"))["version"]
    before_versioned = version_files()
    before_model = version_model()
    # Missing later update proves stale admission checks before any staging
    # or query output, including a script that would eventually roll back.
    assert not run(*version_cmd, reviewed, data="BEGIN\nSPARQL not-present-versioned.ru\nCOMMIT\n",
                   code=4,error="dataset changed before the transaction began")
    assert not run(*version_cmd, reviewed, *rules, data="BEGIN\nSPARQL not-present-versioned.ru\nROLLBACK\n",
                   code=4,error="dataset changed before the transaction began")
    assert version_files() == before_versioned and version_model() == before_model

    root.joinpath("version-derive.ru").write_text(
        "INSERT { GRAPH <urn:derived> { <urn:derived> <urn:p> ?v } } WHERE { <urn:input> <urn:p> ?v }")
    root.joinpath("version-repair.ru").write_text(
        "DELETE DATA { <urn:alice> <urn:email> <urn:current> }; INSERT DATA { <urn:alice> <urn:email> <urn:replacement> }")
    complete = ("ASK { GRAPH <urn:derived> { <urn:derived> <urn:p> <urn:old> } "
                "<urn:alice> <urn:email> <urn:replacement> }")
    root.joinpath("version-preview.rq").write_text(complete)
    script = "BEGIN\nSPARQL version-derive.ru\nSPARQL version-repair.ru\nQUERY version-preview.rq\n"
    assert not run(*version_cmd, current, "--with-receipt", data=script+"COMMIT\n", code=1,
                   error="--with-receipt requires BEGIN GRAPH EDITS")
    assert not run(*version_cmd, current, "--graph-memory-mib", "1", data=script+"COMMIT\n", code=1,
                   error="--graph-memory-mib requires BEGIN GRAPH EDITS")
    assert not run(*version_cmd, "", data=script+"COMMIT\n",code=1,error="one nonempty dataset version")
    assert not run(*version_cmd, current, "--expect-version",current,
                   data=script+"COMMIT\n",code=1,error="one nonempty dataset version")
    assert not run("dataset-transaction",versioned,"-","--expect-version",
                   data=script+"COMMIT\n",code=1,error="one nonempty dataset version")
    assert version_files() == before_versioned
    assert run(*version_cmd, current, *rules, data=script+"ROLLBACK\n",
               diagnostics=("rolled back",)) == "true\n"
    assert run(*version_cmd, current, *rules, data=script+"COMMIT\nQUERY version-preview.rq\n",
               code=1,error="unexpected statement after COMMIT") == "true\n"
    assert version_files() == before_versioned and version_model() == before_model
    assert run("dataset-query",versioned,"-",data=complete) == "false\n"
    assert run(*version_cmd,current,*rules,data=script+"COMMIT\n",diagnostics=("committed:",)) == "true\n"
    after = version_token()
    assert after != current and run("dataset-query",versioned,"-",data=complete) == "true\n"
    model = sorted([r for r in before_model if r != "<urn:alice> <urn:email> <urn:current> ."]+[
        "<urn:alice> <urn:email> <urn:replacement> .",
        "<urn:derived> <urn:p> <urn:old> <urn:derived> ."])
    assert version_model() == model
    assert json.loads(run("dataset-validate",versioned,"DEFAULT","<urn:rules>"))["conforms"]
    after_files = version_files()
    # Exact current no-op keeps HEAD; validation rejection returns its
    # ordinary type and publishes nothing.
    for flags in ((), rules):
        assert run(*version_cmd,after,*flags,data="BEGIN\nQUERY version-preview.rq\nCOMMIT\n",
                   diagnostics=("committed: deleted 0, inserted 0",)) == "true\n"
    root.joinpath("version-nonconforming.ru").write_text("DELETE DATA { <urn:alice> <urn:email> <urn:replacement> }")
    invalid = subprocess.run([binary,*version_cmd,after,*rules],cwd=root,text=True,capture_output=True,timeout=30,
                             input="BEGIN\nSPARQL version-nonconforming.ru\nCOMMIT\n")
    assert (invalid.returncode,invalid.stdout)==(3,""),invalid
    report = json.loads(invalid.stderr)
    assert report == {"conforms":False,"results":[{"shape":"<urn:rule>","focus":"<urn:alice>",
                      "path":"<urn:email>","constraint":"minCount","count":0,"bound":1}]}
    assert version_files() == after_files and version_model() == model

    # Real subprocess commit races synchronized by the flushed query marker
    # (no sleeps). The old preview is intentionally already visible; the
    # failed commit itself publishes neither data nor receipt.
    root.joinpath("version-race.ru").write_text(
        "INSERT DATA { GRAPH <urn:derived> { <urn:race> <urn:p> <urn:staged> } }")
    race_query = "ASK { GRAPH <urn:derived> { <urn:race> <urn:p> <urn:staged> } }"
    root.joinpath("version-race.rq").write_text(race_query)
    # The mutating race uses guarded SHACL, whereas the no-op race uses a
    # plain transaction, ensuring its normal no-write fast path still fences.
    for label, staged_script, flags in (
        ("write", "BEGIN\nSPARQL version-race.ru\nQUERY version-race.rq\n", rules),
        ("noop", "BEGIN\nQUERY version-preview.rq\n", ()),
    ):
        token = version_token()
        with subprocess.Popen([binary,*version_cmd,token,*flags],cwd=root,text=True,stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE) as writer:
            try:
                writer.stdin.write(staged_script)
                writer.stdin.flush()
                assert select.select([writer.stdout],[],[],10)[0],(label,"staged preview did not arrive")
                assert writer.stdout.readline()=="true\n",label
                assert run("dataset-query",versioned,"-",data=race_query)=="false\n"
                competing_row=f"<urn:{label}> <urn:p> <urn:winner> <urn:independent> ."
                run("dataset-update",versioned,"-","--expect-version",token,
                    data=f"INSERT DATA {{ GRAPH <urn:independent> {{ <urn:{label}> <urn:p> <urn:winner> }} }}")
                competing = version_files()
                model = sorted(model+[competing_row])
                assert version_model()==model and version_token()!=token
                out,err=writer.communicate("COMMIT\n",timeout=10)
                assert writer.returncode==4 and not out and "dataset changed before the transaction could commit" in err,(label,out,err)
                assert version_files()==competing and version_model()==model
                assert run("dataset-query",versioned,"-",data=race_query)=="false\n"
                assert json.loads(run("dataset-write-receipt",versioned,seed_id))==seed
                assert json.loads(run("dataset-write-receipts",versioned))["used"]==1
            finally:
                if writer.poll() is None:
                    writer.kill()
                    writer.wait(timeout=10)
    assert run("dataset-verify",versioned)=="verified\t4 graphs\n"

    root.joinpath("graph edits.nt").write_text("<urn:raw> <urn:p> <urn:o> .\n", encoding="utf-8")
    raw = ("BEGIN GRAPH EDITS\nINSERT DEFAULT graph edits.nt\n"
           "INSERT <urn:right> graph edits.nt\nDELETE <urn:empty> graph edits.nt\n")
    before = tx_head.read_bytes()
    txn(raw + "QUERY staged.rq\nCOMMIT\n", code=1, error="expected INSERT or DELETE")
    txn(raw + "INSERT <urn:missing> graph edits.nt\nCOMMIT\n", code=1, error="unknown dataset graph")
    txn(raw + "ROLLBACK\n", diagnostics=("rolled back",))
    assert tx_head.read_bytes() == before
    txn(raw + "COMMIT\n", diagnostics=("inserted 2 triples",))
    raw_both = "ASK { <urn:raw> <urn:p> <urn:o> . GRAPH <urn:right> { <urn:raw> <urn:p> <urn:o> } }"
    assert run("dataset-query", "tx-data", "-", data=raw_both) == "true\n"
    txn("BEGIN GRAPH EDITS\nDELETE <urn:right> graph edits.nt\nCOMMIT\n", diagnostics=("deleted 1",))
    assert run("dataset-query", "tx-data", "-", data=raw_both) == "false\n"
    assert run("dataset-query", "tx-data", "-", data="ASK { <urn:raw> <urn:p> <urn:o> }") == "true\n"

    # The bounded path applies the same raw graph edits and stages nothing on error.
    bounded = ("dataset-transaction", "tx-data", "-", "--graph-memory-mib", "1")
    root.joinpath("bounded.nt").write_text("_:local <urn:label> \"bonjour\"@FR .\n", encoding="utf-8")
    before = run("dataset-export", "tx-data", "nquads")
    run(*bounded, data="BEGIN GRAPH EDITS\nINSERT DEFAULT bounded.nt\n"
        "INSERT <urn:right> bounded.nt\nCOMMIT\n", diagnostics=("inserted 2 triples",))
    after = run("dataset-export", "tx-data", "nquads")
    assert after.count('"bonjour"@fr') == 2
    run(*bounded, data="BEGIN GRAPH EDITS\nDELETE DEFAULT bounded.nt\n"
        "DELETE <urn:right> bounded.nt\nCOMMIT\n", diagnostics=("deleted 2",))
    assert run("dataset-export", "tx-data", "nquads") == before
    head = tx_head.read_bytes()
    run(*bounded, data="BEGIN\nCOMMIT\n", code=1, error="requires BEGIN GRAPH EDITS")
    root.joinpath("large.nt").write_text('<urn:huge> <urn:p> "' + "a" * 30000 + '" .\n', encoding="utf-8")
    run(*bounded, data="BEGIN GRAPH EDITS\nINSERT DEFAULT bounded.nt\n"
        "INSERT <urn:right> large.nt\nCOMMIT\n", code=1, error="memory budget exceeded by input term")
    assert tx_head.read_bytes() == head and run("dataset-export", "tx-data", "nquads") == before

    # Disk-indexed reads cover the same RDF bindings and only change how graphs are opened.
    for query in (staged, 'SELECT ?s ?o { GRAPH ?g { ?s ?p ?o } } ORDER BY ?s ?o',
                  'SELECT ?s FROM <urn:left> FROM <urn:right> { ?s ?p ?o } ORDER BY ?s',
                  'CONSTRUCT { ?s <urn:p> ?o } WHERE { GRAPH <urn:right> { ?s <urn:label> ?o } }'):
        args = ("dataset-query", "tx-data", "-")
        assert run(*args, data=query) == run(*args, "--graph-memory-mib", "1", data=query)
    run("dataset-explain", "tx-data", "-", "--graph-memory-mib", "1", data=staged)
    assert run("dataset-profile", "tx-data", "-", "--graph-memory-mib", "1", data=staged) == "true\n"
    run("query", "db.tb", "-", "--graph-memory-mib", "1", data="ASK {}", code=1, error="--graph-memory-mib")

    # SHACL compares only the chosen data graph with the separate shapes
    # graph from one captured catalog. These syntax- and mutation checks
    # apply identically to memory and disk-indexed views.
    run("dataset-create", "quality")
    prefix = "PREFIX sh: <http://www.w3.org/ns/shacl#> "
    run("dataset-update", "quality", "-", data=prefix + """
        INSERT DATA {
          <urn:alice> <urn:email> <urn:one> .
          <urn:bob> <urn:email> <urn:one>, <urn:two> .
          GRAPH <urn:archive> {
            <urn:alice> <urn:email> <urn:other> .
            <urn:missing> <urn:email> <urn:archived> .
          }
          GRAPH <urn:shapes> {
            <urn:people> a sh:NodeShape ;
              sh:targetNode <urn:alice>, <urn:bob>, <urn:missing> ; sh:property <urn:email-check> .
            <urn:email-check> a sh:PropertyShape ; sh:path <urn:email> ;
              sh:targetNode <urn:alice> ; sh:minCount 1 ; sh:maxCount 1 .
          }
        }""")
    shacl = ("dataset-validate", "quality", "DEFAULT", "<urn:shapes>")
    head = (root / "quality" / "HEAD").read_bytes()
    before = run("dataset-export", "quality", "nquads")
    report = json.loads(run(*shacl, code=3))
    assert report == {"conforms": False, "results": [
        {"shape": "<urn:email-check>", "focus": "<urn:bob>", "path": "<urn:email>",
         "constraint": "maxCount", "count": 2, "bound": 1},
        {"shape": "<urn:email-check>", "focus": "<urn:missing>", "path": "<urn:email>",
         "constraint": "minCount", "count": 0, "bound": 1},
    ]}
    assert json.loads(run(*shacl, "--graph-memory-mib", "1", code=3)) == report
    archive = json.loads(run("dataset-validate", "quality", "<urn:archive>", "<urn:shapes>", code=3))
    assert [x["focus"] for x in archive["results"]] == ["<urn:bob>"]
    assert (root / "quality" / "HEAD").read_bytes() == head
    assert run("dataset-export", "quality", "nquads") == before
    run("dataset-validate", "quality", "DEFAULT", "<urn:nonexistent>", code=1, error="does not exist")
    run("dataset-validate", "quality", "<urn:shapes>", "<urn:shapes>", code=1, error="separate")
    run(*shacl, "--memory-mib", "1", code=1, error="--graph-memory-mib")
    run("dataset-update", "quality", "-", data="""
        DELETE DATA { <urn:bob> <urn:email> <urn:two> } ;
        INSERT DATA { <urn:missing> <urn:email> <urn:valid> }
    """)
    assert json.loads(run(*shacl)) == {"conforms": True, "results": []}
    run("dataset-update", "quality", "-", data=prefix + """
        INSERT DATA { GRAPH <urn:shapes> { <urn:people> sh:targetSubjectsOf <urn:email> } }
    """)
    assert json.loads(run(*shacl)) == {"conforms": True, "results": []}
    run("dataset-update", "quality", "-", data=prefix + """
        DELETE DATA { GRAPH <urn:shapes> { <urn:people> sh:targetSubjectsOf <urn:email> } } ;
        INSERT DATA { GRAPH <urn:shapes> { <urn:email-check> sh:minCount 2 } }
    """)
    assert not run(*shacl, code=1, error="single values")
    run("dataset-update", "quality", "-", data=prefix + """
        DELETE DATA { GRAPH <urn:shapes> { <urn:email-check> sh:minCount 1, 2 } } ;
        INSERT DATA { GRAPH <urn:shapes> {
          <urn:email-check> sh:minCount "-0"^^<http://www.w3.org/2001/XMLSchema#integer>
        } }
    """)
    assert json.loads(run(*shacl)) == {"conforms": True, "results": []}
    run("dataset-update", "quality", "-", data=prefix + """
        DELETE DATA { GRAPH <urn:shapes> {
          <urn:email-check> sh:minCount "-0"^^<http://www.w3.org/2001/XMLSchema#integer>
        } } ;
        INSERT DATA { GRAPH <urn:shapes> { <urn:email-check> sh:minCount "1" } }
    """)
    assert not run(*shacl, code=1, error="xsd:integer")

    run("dataset-update", "quality", "-", data=prefix + """
        INSERT DATA {
          GRAPH <urn:blank-shapes> {
            <urn:person> sh:targetNode <urn:alice> ;
              sh:property [ sh:path <urn:phone> ; sh:minCount 1 ] .
          }
        }
    """)
    blank_report = json.loads(run("dataset-validate", "quality", "DEFAULT", "<urn:blank-shapes>", code=3))
    violation, = blank_report["results"]
    assert not blank_report["conforms"] and violation["shape"].startswith("_:")
    assert violation["focus"] == "<urn:alice>" and violation["path"] == "<urn:phone>"
    assert violation["constraint"] == "minCount" and violation["count"] == 0

    run("dataset-create", "quality-tx")
    run("dataset-update", "quality-tx", "-", data=prefix + """
        INSERT DATA {
          <urn:alice> <urn:email> <urn:current> .
          GRAPH <urn:archive> { <urn:alice> <urn:email> <urn:old> . }
          GRAPH <urn:rules> {
            <urn:rule> sh:targetNode <urn:alice> ; sh:path <urn:email> ; sh:minCount 1 .
          }
        }""")
    update_with_check = ("dataset-update", "quality-tx", "-", "--validate", "DEFAULT", "<urn:rules>")
    before = run("dataset-export", "quality-tx", "nquads")
    head = (root / "quality-tx" / "HEAD").read_bytes()
    components = {p.name for p in (root / "quality-tx").iterdir()}
    rejected = """DELETE DATA { <urn:alice> <urn:email> <urn:current> };
        INSERT DATA { GRAPH <urn:archive> { <urn:invisible> <urn:p> <urn:staged> } }"""
    failure = subprocess.run([binary, *update_with_check], input=rejected, text=True,
                             capture_output=True, cwd=root, timeout=30)
    assert (failure.returncode, failure.stdout) == (3, ""), failure
    guard_report = json.loads(failure.stderr)
    assert not guard_report["conforms"] and guard_report["results"][0]["count"] == 0
    assert (root / "quality-tx" / "HEAD").read_bytes() == head
    assert {p.name for p in (root / "quality-tx").iterdir()} == components
    assert run("dataset-export", "quality-tx", "nquads") == before
    run(*update_with_check, data="DROP GRAPH <urn:rules>", code=1, error="shapes graph does not exist")
    run(*update_with_check, code=1, error="cannot change the shapes graph",
        data=prefix + "DELETE DATA { GRAPH <urn:rules> { <urn:rule> sh:minCount 1 } }")
    assert (root / "quality-tx" / "HEAD").read_bytes() == head
    run(*update_with_check, data=rejected + "; INSERT DATA { <urn:alice> <urn:email> <urn:fixed> }")
    checked_tx = ("dataset-transaction", "quality-tx", "-", "--validate", "DEFAULT", "<urn:rules>")
    run(*checked_tx, data="BEGIN GRAPH EDITS\nCOMMIT\n", code=1, error="--validate requires BEGIN")
    root.joinpath("guard-delete.ru").write_text("DELETE DATA { <urn:alice> <urn:email> <urn:fixed> }")
    root.joinpath("guard-repair.ru").write_text("INSERT DATA { <urn:alice> <urn:email> <urn:later> }")
    head = (root / "quality-tx" / "HEAD").read_bytes()
    failure = subprocess.run([binary, *checked_tx], input="BEGIN\nSPARQL guard-delete.ru\nCOMMIT\n",
                             text=True, capture_output=True, cwd=root, timeout=30)
    assert failure.returncode == 3 and not json.loads(failure.stderr)["conforms"]
    assert (root / "quality-tx" / "HEAD").read_bytes() == head
    run(*checked_tx, data="BEGIN\nSPARQL guard-delete.ru\nSPARQL guard-repair.ru\nCOMMIT\n")
    assert run("dataset-query", "quality-tx", "-", data="ASK { <urn:alice> <urn:email> <urn:later> }") == "true\n"
    assert json.loads(run("dataset-validate", "quality-tx", "DEFAULT", "<urn:rules>"))["conforms"]

    # Deactivation skips evaluation, not schema validation. A disabled
    # parent's own target does not activate children; an active property
    # still evaluates independently targeted nodes. Closed parents retain
    # the declared path even if its property constraints are disabled.
    run("dataset-create", "deactivated-quality")
    run("dataset-update", "deactivated-quality", "-", data=prefix + """
        INSERT DATA {
          <urn:closed> <urn:allowed> <urn:value> .
          <urn:independent> <urn:must> <urn:present> .
          GRAPH <urn:rules> {
            <urn:disabled-parent> a sh:NodeShape ; sh:targetNode <urn:missing> ;
              sh:deactivated true ; sh:class <urn:MissingClass> ; sh:property <urn:active-child> .
            <urn:active-child> sh:path <urn:must> ; sh:targetNode <urn:independent> ;
              sh:deactivated false ; sh:minCount 1 .
            <urn:closed-rule> sh:targetNode <urn:closed> ; sh:closed true ; sh:property <urn:disabled-child> .
            <urn:disabled-child> sh:path <urn:allowed> ; sh:targetNode <urn:missing> ;
              sh:deactivated true ; sh:minCount 2 .
          }
          GRAPH <urn:bad-type> { <urn:rule> sh:targetNode <urn:closed>; sh:deactivated "true" . }
          GRAPH <urn:bad-duplicate> { <urn:rule> sh:targetNode <urn:closed>; sh:deactivated true, false . }
          GRAPH <urn:bad-schema> { <urn:rule> sh:targetNode <urn:closed>; sh:deactivated true; sh:minCount 1 . }
        }""")
    disabled = ("dataset-validate", "deactivated-quality", "DEFAULT", "<urn:rules>")
    guard = ("dataset-update", "deactivated-quality", "-", "--validate", "DEFAULT", "<urn:rules>")
    for reader in ((), ("--graph-memory-mib", "1")):
        assert json.loads(run(*disabled, *reader)) == {"conforms": True, "results": []}
        for bad, message in (("<urn:bad-type>", "requires an xsd:boolean"),
                             ("<urn:bad-duplicate>", "must be a single value"),
                             ("<urn:bad-schema>", "property shape requires sh:path")):
            run("dataset-validate", "deactivated-quality", "DEFAULT", bad, *reader, code=1, error=message)
    # A guarded write can remove a value required only by a disabled rule,
    # but cannot disable the active rule and cannot bypass its constraint.
    run(*guard, data="DELETE DATA { <urn:closed> <urn:allowed> <urn:value> }")
    head = (root / "deactivated-quality" / "HEAD").read_bytes()
    failed = subprocess.run([binary, *guard], input="DELETE DATA { <urn:independent> <urn:must> <urn:present> }; "
                             "INSERT DATA { GRAPH <urn:archive> { <urn:staged> <urn:p> <urn:o> } }",
                             text=True, capture_output=True, cwd=root, timeout=30)
    assert failed.returncode == 3 and json.loads(failed.stderr) == {"conforms": False, "results": [
        {"shape": "<urn:active-child>", "focus": "<urn:independent>", "path": "<urn:must>",
         "constraint": "minCount", "count": 0, "bound": 1}]}
    run(*guard, data=prefix + "DELETE DATA { GRAPH <urn:rules> { <urn:active-child> sh:deactivated false } }; "
        "INSERT DATA { GRAPH <urn:rules> { <urn:active-child> sh:deactivated true } }", code=1,
        error="cannot change the shapes graph")
    assert (root / "deactivated-quality" / "HEAD").read_bytes() == head
    assert run("dataset-query", "deactivated-quality", "-", data="ASK { <urn:independent> <urn:must> <urn:present> }") == "true\n"
    assert run("dataset-query", "deactivated-quality", "-", data="ASK { GRAPH <urn:archive> { ?s ?p ?o } }") == "false\n"

    # Direct RDFS class declarations on explicit shapes are implicit class
    # targets, unioned with explicit selectors. Guard validates staged data.
    run("dataset-create", "implicit-class-quality")
    run("dataset-update", "implicit-class-quality", "-", data=prefix + """
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        INSERT DATA {
          <urn:SpecialOrder> rdfs:subClassOf <urn:Order> .
          <urn:direct> a <urn:Order> ; <urn:reference> <urn:value> .
          <urn:child> a <urn:SpecialOrder> ; <urn:reference> <urn:value> .
          <urn:batch> a <urn:Batch> ; <urn:quantity> 2 .
          <urn:disabled> a <urn:Disabled> .
          GRAPH <urn:archive> { <urn:archived> a <urn:Order> . }
          GRAPH <urn:rules> {
            <urn:Order> a rdfs:Class, sh:NodeShape ;
              sh:targetNode <urn:direct> ; sh:property <urn:required> .
            <urn:required> sh:path <urn:reference> ; sh:minCount 1 .
            <urn:Batch> a sh:PropertyShape, rdfs:Class ;
              sh:path <urn:quantity> ; sh:minCount 1 .
            <urn:Disabled> a sh:NodeShape, rdfs:Class ; sh:deactivated true ;
              sh:property <urn:required> .
          }
          GRAPH <urn:bad-untyped> { <urn:Order> a rdfs:Class ; sh:property <urn:required> .
            <urn:required> sh:path <urn:reference> ; sh:minCount 1 . }
          GRAPH <urn:bad-blank> { [] a rdfs:Class, sh:NodeShape . }
        }""")
    implicit_validation = ("dataset-validate", "implicit-class-quality", "DEFAULT", "<urn:rules>")
    implicit_guard = ("dataset-update", "implicit-class-quality", "-", "--validate", "DEFAULT", "<urn:rules>")
    for reader in ((), ("--graph-memory-mib", "1")):
        assert json.loads(run(*implicit_validation, *reader)) == {"conforms": True, "results": []}
        for bad, message in (("<urn:bad-untyped>", "require explicit NodeShape or PropertyShape"),
                             ("<urn:bad-blank>", "implicit class target must be an IRI")):
            run("dataset-validate", "implicit-class-quality", "DEFAULT", bad, *reader, code=1, error=message)
    implicit_head = (root / "implicit-class-quality" / "HEAD").read_bytes()
    implicit_before = run("dataset-export", "implicit-class-quality", "nquads")
    failure = subprocess.run([binary, *implicit_guard],
        input="DELETE DATA { <urn:child> <urn:reference> <urn:value> }; INSERT DATA { GRAPH <urn:archive> { <urn:staged> <urn:p> <urn:o> } }",
        text=True, capture_output=True, cwd=root, timeout=30)
    assert failure.returncode == 3 and json.loads(failure.stderr) == {"conforms": False, "results": [
        {"shape": "<urn:required>", "focus": "<urn:child>", "path": "<urn:reference>",
         "constraint": "minCount", "count": 0, "bound": 1}]}
    assert (root / "implicit-class-quality" / "HEAD").read_bytes() == implicit_head
    assert run("dataset-export", "implicit-class-quality", "nquads") == implicit_before
    run(*implicit_guard, data="INSERT DATA { <urn:new> a <urn:Order> ; <urn:reference> <urn:value> }")
    assert json.loads(run(*implicit_validation))["conforms"]

    # Bounded update preview is a process limit, never a publication flag.
    preview_version = json.loads(run("dataset-list", "implicit-class-quality", "--json"))["version"]
    preview_args = ("dataset-update", "implicit-class-quality", "-", "--expect-version", preview_version,
                    "--dry-run", "--validate", "DEFAULT", "<urn:rules>")
    preview_head = (root / "implicit-class-quality" / "HEAD").read_bytes()
    preview_before = run("dataset-export", "implicit-class-quality", "nquads")
    preview_request = "INSERT DATA { <urn:preview> a <urn:Order> ; <urn:reference> <urn:value> }"
    original_preview = json.loads(run(*preview_args, data=preview_request))
    assert original_preview["shacl_conforms"] and original_preview["staged_inserted"] == 2
    assert not run("dataset-update", "implicit-class-quality", "-", "--expect-version", preview_version,
                   "--address-space-mib", "128", code=1, error="requires --dry-run", data=preview_request)
    assert not run(*preview_args, "--address-space-mib", "0", code=1, data=preview_request)
    assert not run(*preview_args, "--address-space-mib", "128", "--address-space-mib", "128",
                   code=1, data=preview_request)
    if sys.platform.startswith("linux"):
        assert json.loads(run(*preview_args, "--address-space-mib", "128", data=preview_request)) == original_preview
        assert not run(*preview_args, "--address-space-mib", "1", code=1,
                       error="address-space limit is below current process mappings", data=preview_request)
        rejected_preview = subprocess.run([binary, *preview_args, "--address-space-mib", "128"],
            input="INSERT DATA { <urn:preview> a <urn:Order> }", text=True, capture_output=True,
            cwd=root, timeout=30)
        assert rejected_preview.returncode == 3 and not rejected_preview.stdout
        assert json.loads(rejected_preview.stderr)["results"][0]["focus"] == "<urn:preview>"
    else:
        assert not run(*preview_args, "--address-space-mib", "128", code=1,
                       error="supported only on Linux", data=preview_request)
    assert (root / "implicit-class-quality" / "HEAD").read_bytes() == preview_head
    assert run("dataset-export", "implicit-class-quality", "nquads") == preview_before

    # Guarded recorded CLI publication: ID includes the original scope and
    # exact request bytes, never a detached preview or an unguarded write.
    recorded = (*implicit_guard, "--expect-version", preview_version, "--request-id", "1" * 32)
    missing = ("dataset-write-receipt", "implicit-class-quality", "1" * 32)
    def recorded_fingerprint():
        # The first coordinated write may create its empty admission lock.
        # It must remain empty; compare every other dataset file exactly.
        files = {f.name: f.read_bytes() for f in (root / "implicit-class-quality").iterdir()}
        assert files.pop("HTTP-WRITER", b"") == b""
        return files
    recorded_files = recorded_fingerprint()
    assert json.loads(run(*missing))["status"] == "not_observed"
    for invalid in (
        (*implicit_guard, "--request-id", "1" * 32),
        ("dataset-update", "implicit-class-quality", "-", "--expect-version", preview_version, "--request-id", "1" * 32),
        (*recorded, "--dry-run"),
        (*recorded, "--load-source", "<urn:source>", "extra.nt"),
        (*recorded, "--request-id", "2" * 32),
        (*implicit_guard, "--expect-version", preview_version, "--recorded-min-free-bytes", "1"),
        (*recorded, "--recorded-min-free-bytes", "0"),
        (*recorded, "--recorded-min-free-bytes", str(2**63)),
        (*recorded, "--recorded-min-free-bytes", "1", "--recorded-min-free-bytes", "2"),
        (*implicit_guard, "--expect-version", preview_version, "--request-id", "A" * 32),
        ("dataset-transaction", "implicit-class-quality", "-", "--request-id", "1" * 32),
    ):
        assert not run(*invalid, data=preview_request, code=1)
    assert not run(*recorded, data=" " * (1024 * 1024 + 1), code=1, error="exceeds 1 MiB")
    invalid_update = subprocess.run([binary, *recorded], cwd=root, text=True, capture_output=True, timeout=30,
        input="INSERT DATA { <urn:preview> a <urn:Order> }")
    assert invalid_update.returncode == 3 and not invalid_update.stdout
    assert json.loads(invalid_update.stderr)["results"][0]["focus"] == "<urn:preview>"
    assert json.loads(run(*missing))["status"] == "not_observed"
    assert recorded_fingerprint() == recorded_files

    # File and stdin are interchangeable only when the actual request bytes match.
    (root / "guarded-recorded.ru").write_bytes(preview_request.encode("utf-8"))
    receipt = json.loads(run(*recorded[:2], "guarded-recorded.ru", *recorded[3:]))
    assert receipt == {"status": "committed", "request_id": "1" * 32, "previous_version": preview_version,
                       "committed_version": json.loads(run("dataset-list", "implicit-class-quality", "--json"))["version"],
                       "inserted": 2, "deleted": 0}
    assert receipt["committed_version"] != preview_version
    assert json.loads(run(*missing)) == receipt
    published = recorded_fingerprint()
    assert json.loads(run(*recorded, data=preview_request)) == receipt
    if sys.platform.startswith("linux"):
        assert json.loads(run(*recorded, "--address-space-mib", "128", data=preview_request)) == receipt
        assert not run(*recorded, "--address-space-mib", "1", data=preview_request, code=1,
                       error="address-space limit is below current process mappings")
    else:
        assert not run(*recorded, "--address-space-mib", "128", data=preview_request, code=1,
                       error="supported only on Linux")
    assert not run(*recorded, data=preview_request + "\n", code=1, error="different digest")
    assert not run(*recorded[:-1], "2" * 32, data=preview_request, code=4, error="version is stale")
    assert json.loads(run("dataset-write-receipt", "implicit-class-quality", "2" * 32))["status"] == "not_observed"
    reserve = str(2**63 - 1)
    current_recorded = (*implicit_guard, "--expect-version", receipt["committed_version"], "--request-id", "3" * 32)
    assert not run(*current_recorded, "--recorded-min-free-bytes", reserve, data=preview_request,
                   code=5, error="storage reserve reached")
    assert json.loads(run("dataset-write-receipt", "implicit-class-quality", "3" * 32))["status"] == "not_observed"
    assert json.loads(run(*recorded, "--recorded-min-free-bytes", reserve, data=preview_request)) == receipt
    assert recorded_fingerprint() == published
    assert json.loads(run(*implicit_validation))["conforms"]
    assert run("dataset-query", "implicit-class-quality", "-", data="ASK { <urn:preview> <urn:reference> <urn:value> }") == "true\n"

    # Nested property shapes validate their parent's value nodes, not the
    # original focus. Empty parent paths do not activate child rules.
    run("dataset-create", "nested-quality")
    run("dataset-update", "nested-quality", "-", data=prefix + """
        INSERT DATA {
          <urn:po> <urn:hasShipment> <urn:batch> .
          <urn:batch> <urn:hasContainer> <urn:container1> .
          <urn:container1> <urn:bill> <urn:BOL> .
          <urn:ignored> <urn:hasShipment> <urn:ignoredBatch> .
          GRAPH <urn:rules> {
            <urn:order> sh:targetNode <urn:po> ; sh:property <urn:shipment> .
            <urn:shipment> sh:path <urn:hasShipment> ; sh:property <urn:container> .
            <urn:container> sh:path <urn:hasContainer> ; sh:property <urn:bl> ; sh:minCount 1 .
            <urn:bl> sh:path <urn:bill> ; sh:minCount 1 ; sh:severity sh:Warning .
            <urn:disabled> sh:targetNode <urn:ignored> ; sh:path <urn:hasShipment> ;
              sh:deactivated true ; sh:property <urn:container> .
            <urn:no-values> sh:targetNode <urn:absent> ; sh:path <urn:hasShipment> ; sh:property <urn:container> .
          }
          GRAPH <urn:cycle> {
            <urn:a> sh:path <urn:p> ; sh:property <urn:b> ; sh:deactivated true .
            <urn:b> sh:path <urn:p> ; sh:property <urn:a> .
          }
          GRAPH <urn:bad-child> { <urn:a> sh:path <urn:p> ; sh:property <urn:unknown> . }
          GRAPH <urn:too-deep> {
            <urn:a> sh:path <urn:p> ; sh:property <urn:b> .
            <urn:b> sh:path <urn:p> ; sh:property <urn:c> .
            <urn:c> sh:path <urn:p> ; sh:property <urn:d> .
            <urn:d> sh:path <urn:p> ; sh:property <urn:e> .
            <urn:e> sh:path <urn:p> ; sh:property <urn:f> .
            <urn:f> sh:path <urn:p> ; sh:minCount 1 .
          }
          GRAPH <urn:literal> {
            <urn:outer> sh:targetNode <urn:po> ; sh:path <urn:hasShipment> ; sh:property <urn:inner> .
            <urn:inner> sh:path <urn:missing> ; sh:minCount 1 .
          }
        }""")
    nested_validate = ("dataset-validate", "nested-quality", "DEFAULT", "<urn:rules>")
    nested_guard = ("dataset-update", "nested-quality", "-", "--validate", "DEFAULT", "<urn:rules>")
    for reader in ((), ("--graph-memory-mib", "1")):
        assert json.loads(run(*nested_validate, *reader)) == {"conforms": True, "results": []}
        for bad, msg in (("<urn:cycle>", "recursive SHACL property shapes"),
                         ("<urn:bad-child>", "missing or non-property shape"),
                         ("<urn:too-deep>", "exceeds the supported depth")):
            run("dataset-validate", "nested-quality", "DEFAULT", bad, *reader, code=1, error=msg)
    nested_before = run("dataset-export", "nested-quality", "nquads")
    nested_head = (root / "nested-quality" / "HEAD").read_bytes()
    rejection = subprocess.run([binary, *nested_guard],
        input="DELETE DATA { <urn:container1> <urn:bill> <urn:BOL> }; INSERT DATA { GRAPH <urn:archive> { <urn:staged> <urn:p> <urn:o> } }",
        text=True, capture_output=True, cwd=root, timeout=30)
    assert rejection.returncode == 3 and json.loads(rejection.stderr) == {"conforms": False, "results": [
        {"shape": "<urn:bl>", "focus": "<urn:container1>", "path": "<urn:bill>", "constraint": "minCount",
         "count": 0, "bound": 1, "severity": "<http://www.w3.org/ns/shacl#Warning>"}]}
    assert (root / "nested-quality" / "HEAD").read_bytes() == nested_head
    assert run("dataset-export", "nested-quality", "nquads") == nested_before
    run(*nested_guard, data="DELETE DATA { <urn:container1> <urn:bill> <urn:BOL> }; INSERT DATA { <urn:container1> <urn:bill> <urn:corrected> }")
    assert json.loads(run(*nested_validate))["conforms"]
    # Literal value nodes are legitimate nested foci; forward paths from
    # them are empty, not silently skipped as invalid RDF subjects.
    run("dataset-update", "nested-quality", "-", data='INSERT DATA { <urn:po> <urn:hasShipment> "literal batch" }')
    literal = json.loads(run("dataset-validate", "nested-quality", "DEFAULT", "<urn:literal>", code=3))
    assert {r["focus"] for r in literal["results"]} == {'"literal batch"', "<urn:batch>"}

    # Known form metadata is non-validating. In particular a default is
    # not an actual value and cannot discharge a required cardinality.
    run("dataset-create", "form-quality")
    run("dataset-update", "form-quality", "-", data=prefix + """
        INSERT DATA {
          <urn:valid> <urn:email> "current" .
          GRAPH <urn:forms> {
            <urn:rule> sh:path <urn:email> ; sh:targetNode <urn:valid>, <urn:missing> ; sh:minCount 1 ;
              sh:name "Email"@en, "电子邮箱"@zh ; sh:description "One contact detail" ;
              sh:order 1.5 ; sh:defaultValue "example" ; sh:message "Required"@en, "必填"@zh, "Missing email" ; sh:severity sh:Warning .
          }
          GRAPH <urn:bad-severity> { <urn:rule> sh:path <urn:email> ; sh:severity "warning" . }
          GRAPH <urn:bad-severity-disabled> { <urn:rule> sh:path <urn:email> ; sh:deactivated true ; sh:severity sh:Warning, sh:Info . }
          GRAPH <urn:bad-message> { <urn:rule> sh:path <urn:email> ; sh:message <urn:invalid> . }
          GRAPH <urn:bad-message-disabled> { <urn:rule> sh:path <urn:email> ; sh:deactivated true ; sh:message 1 . }
          GRAPH <urn:bad-name> { <urn:rule> sh:path <urn:email> ; sh:name <urn:invalid> . }
          GRAPH <urn:bad-order> { <urn:rule> sh:path <urn:email> ; sh:order 1, 2 . }
          GRAPH <urn:bad-default> { <urn:rule> sh:path <urn:email> ; sh:defaultValue "a", "b" . }
          GRAPH <urn:bad-node> { <urn:rule> sh:targetNode <urn:valid> ; sh:description "not a property" . }
          GRAPH <urn:unsupported-group> { <urn:rule> sh:path <urn:email> ; sh:group <urn:group> . }
        }""")
    form_validation = ("dataset-validate", "form-quality", "DEFAULT", "<urn:forms>")
    form_expected = {"conforms": False, "results": [{"shape": "<urn:rule>", "focus": "<urn:missing>",
                     "path": "<urn:email>", "constraint": "minCount", "count": 0, "bound": 1,
                     "messages": ['"Missing email"', '"Required"@en', '"必填"@zh'],
                     "severity": "<http://www.w3.org/ns/shacl#Warning>"}]}
    form_head = (root / "form-quality" / "HEAD").read_bytes()
    for reader in ((), ("--graph-memory-mib", "1")):
        assert json.loads(run(*form_validation, *reader, code=3)) == form_expected
        for bad, msg in (("<urn:bad-severity>", "sh:severity requires one IRI"),
                         ("<urn:bad-severity-disabled>", "sh:severity requires one IRI"),
                         ("<urn:bad-message>", "sh:message requires a string"),
                         ("<urn:bad-message-disabled>", "sh:message requires a string"),
                         ("<urn:bad-name>", "require string or language-tagged"),
                         ("<urn:bad-order>", "requires one finite integer or decimal"),
                         ("<urn:bad-default>", "requires one IRI or literal"),
                         ("<urn:bad-node>", "metadata requires a property shape"),
                         ("<urn:unsupported-group>", "shacl#group")):
            run("dataset-validate", "form-quality", "DEFAULT", bad, *reader, code=1, error=msg)
    assert (root / "form-quality" / "HEAD").read_bytes() == form_head
    assert run("dataset-query", "form-quality", "-", data="ASK { <urn:missing> <urn:email> ?value }") == "false\n"
    guarded_form = ("dataset-update", "form-quality", "-", "--validate", "DEFAULT", "<urn:forms>")
    failure = subprocess.run([binary, *guarded_form], input="INSERT DATA { <urn:missing> <urn:unrelated> <urn:value> }",
                             text=True, capture_output=True, cwd=root, timeout=30)
    assert failure.returncode == 3 and json.loads(failure.stderr) == form_expected
    assert (root / "form-quality" / "HEAD").read_bytes() == form_head
    run(*guarded_form, data='INSERT DATA { <urn:missing> <urn:email> "actual" }')
    assert json.loads(run(*form_validation)) == {"conforms": True, "results": []}
    assert run("dataset-query", "form-quality", "-", data='ASK { <urn:missing> <urn:email> "example" }') == "false\n"

    # Repeated result messages must consume the same bounded report budget.
    huge_messages = ", ".join('"' + "x" * 900 + f'"@en-x-m{i}' for i in range(8))
    targets = ", ".join(f"<urn:message-focus:{i}>" for i in range(600))
    run("dataset-update", "form-quality", "-", data=prefix + "INSERT DATA { GRAPH <urn:message-budget> { "
        f"<urn:rule> sh:path <urn:email> ; sh:minCount 1 ; sh:targetNode {targets} ; sh:message {huge_messages} . " + "} }")
    run("dataset-validate", "form-quality", "DEFAULT", "<urn:message-budget>", "--graph-memory-mib", "1",
        code=1, error="SHACL validation report exceeds the supported budget")

    run("dataset-create", "typed-quality")
    typing = prefix + ("PREFIX xsd: <http://www.w3.org/2001/XMLSchema#> "
                       "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
                       "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> ")
    run("dataset-update", "typed-quality", "-", data=typing + """
        INSERT DATA {
          <urn:alice> a <urn:Employee> ; <urn:age> "127"^^xsd:byte ;
            <urn:works> <urn:shop> ; <urn:name> "Alice" ; <urn:label> "Alice"@en .
          <urn:Employee> rdfs:subClassOf <urn:Person> .
          <urn:Person> rdfs:subClassOf <urn:Employee> .
          <urn:shop> a <urn:Retailer> .
          <urn:Retailer> rdfs:subClassOf <urn:Company>, <urn:Registered> .
          <urn:badCompany> a <urn:ArchivedCompany> .
          GRAPH <urn:archive> {
            <urn:ArchivedCompany> rdfs:subClassOf <urn:Company>, <urn:Registered> .
            <urn:badCompany> a <urn:Company>, <urn:Registered> .
          }
          GRAPH <urn:rules> {
            <urn:age-rule> sh:targetNode <urn:alice> ; sh:path <urn:age> ; sh:datatype xsd:byte .
            <urn:employment-rule> sh:targetNode <urn:alice> ; sh:path <urn:works> ;
              sh:class <urn:Company>, <urn:Registered> .
            <urn:person-rule> sh:targetNode <urn:alice> ; sh:class <urn:Person> .
            <urn:name-rule> sh:targetNode <urn:alice> ; sh:path <urn:name> ; sh:datatype xsd:string .
            <urn:label-rule> sh:targetNode <urn:alice> ; sh:path <urn:label> ; sh:datatype rdf:langString .
          }
        }
    """)
    types_validate = ("dataset-validate", "typed-quality", "DEFAULT", "<urn:rules>")
    assert json.loads(run(*types_validate)) == {"conforms": True, "results": []}
    assert json.loads(run(*types_validate, "--graph-memory-mib", "1")) == {"conforms": True, "results": []}
    type_changes = typing + """
        DELETE DATA { <urn:alice> a <urn:Employee> ; <urn:age> "127"^^xsd:byte .
                      <urn:alice> <urn:label> "Alice"@en } ;
        INSERT DATA {
          <urn:alice> <urn:age> "128"^^xsd:byte, "1"^^xsd:integer ;
            <urn:works> <urn:badCompany>, "Company" ; <urn:label> "Alice" .
          GRAPH <urn:archive> { <urn:unpublished> <urn:p> <urn:staged> }
        }
    """
    stable_head = (root / "typed-quality" / "HEAD").read_bytes()
    stable_data = run("dataset-export", "typed-quality", "nquads")
    checked_types = ("dataset-update", "typed-quality", "-", "--validate", "DEFAULT", "<urn:rules>")
    attempt = subprocess.run([binary, *checked_types], input=type_changes, text=True,
                             capture_output=True, cwd=root, timeout=30)
    assert attempt.returncode == 3 and not attempt.stdout, attempt
    report = json.loads(attempt.stderr)
    assert not report["conforms"] and len(report["results"]) == 8, report
    assert sum(x["constraint"] == "datatype" for x in report["results"]) == 3
    assert sum(x["constraint"] == "class" for x in report["results"]) == 5
    assert {"shape": "<urn:person-rule>", "focus": "<urn:alice>", "path": None,
            "constraint": "class", "value": "<urn:alice>", "expected": "<urn:Person>"} in report["results"]
    assert (root / "typed-quality" / "HEAD").read_bytes() == stable_head
    assert run("dataset-export", "typed-quality", "nquads") == stable_data
    run("dataset-update", "typed-quality", "-", data=type_changes)
    assert json.loads(run(*types_validate, code=3)) == report
    assert json.loads(run(*types_validate, "--graph-memory-mib", "1", code=3)) == report

    run("dataset-update", "typed-quality", "-", data=typing + """
        DELETE DATA { GRAPH <urn:rules> { <urn:age-rule> sh:datatype xsd:byte } };
        INSERT DATA { GRAPH <urn:rules> { <urn:age-rule> sh:datatype xsd:anyURI } }
    """)
    assert not run(*types_validate, code=1, error="supported datatype IRI")

    run("dataset-create", "class-target")
    run("dataset-update", "class-target", "-", data=typing + """
        INSERT DATA {
          <urn:alice> a <urn:Person> ; <urn:name> "Alice" .
          <urn:bob> a <urn:Manager>, <urn:Employee> .
          [ a <urn:Person> ; <urn:name> "A blank focus" ] .
          <urn:Manager> rdfs:subClassOf <urn:Employee> .
          <urn:Employee> rdfs:subClassOf <urn:Person> .
          <urn:Person> rdfs:subClassOf <urn:Manager> .
          <urn:outsider> a <urn:ArchiveClass> .
          GRAPH <urn:archive> {
            <urn:bob> <urn:name> "Archived Bob" .
            <urn:ghost> a <urn:Person> .
            <urn:ArchiveClass> rdfs:subClassOf <urn:Person> .
          }
          GRAPH <urn:rules> {
            <urn:people> a sh:NodeShape ; sh:targetClass <urn:Person>, <urn:Employee> ;
              sh:targetNode <urn:bob> ; sh:property <urn:required-name> .
            <urn:required-name> sh:path <urn:name> ; sh:minCount 1 .
          }
        }""")
    class_targets = ("dataset-validate", "class-target", "DEFAULT", "<urn:rules>")
    expected = {"conforms": False, "results": [
        {"shape": "<urn:required-name>", "focus": "<urn:bob>", "path": "<urn:name>",
         "constraint": "minCount", "count": 0, "bound": 1},
    ]}
    assert json.loads(run(*class_targets, code=3)) == expected
    assert json.loads(run(*class_targets, "--graph-memory-mib", "1", code=3)) == expected
    guard_targets = ("dataset-update", "class-target", "-", "--validate", "DEFAULT", "<urn:rules>")
    run(*guard_targets, data='INSERT DATA { <urn:bob> <urn:name> "Current Bob" }')
    assert json.loads(run(*class_targets)) == {"conforms": True, "results": []}
    head = (root / "class-target" / "HEAD").read_bytes()
    target_failure = subprocess.run([binary, *guard_targets], cwd=root, text=True,
                                    input='DELETE DATA { <urn:bob> <urn:name> "Current Bob" }',
                                    capture_output=True, timeout=30)
    assert target_failure.returncode == 3 and json.loads(target_failure.stderr) == expected
    assert (root / "class-target" / "HEAD").read_bytes() == head
    run("dataset-update", "class-target", "-", data=prefix + """
        INSERT DATA { GRAPH <urn:rules> { <urn:people> sh:targetClass "Person" } }
    """)
    assert not run(*class_targets, code=1, error="targetClass requires an IRI")

    run("dataset-create", "receipts")
    head = root / "receipts" / "HEAD"
    original = head.read_bytes()
    before = json.loads(run("dataset-write-receipts", "receipts"))
    assert (before["used"], before["limit"], before["remaining"]) == (0, 1024, 1024)
    empty_list = ("dataset-write-receipt-list", "receipts")
    assert json.loads(run(*empty_list)) == {"scope":"active_receipts","receipt_usage":before,
                                          "receipts":[],"next_after":None}
    assert not run(*empty_list,"--after","0"*32,code=1,error="requires a nonempty expected catalog version")
    assert not run(*empty_list,"--after","G"*32,"--expect-version",before["version"],code=1,error="invalid receipt cursor")
    for invalid_limit in ("0","101"):
        assert not run(*empty_list,"--limit",invalid_limit,code=1,error="1..100")
    assert not run(*empty_list,"--expect-version","0-0",code=4,error="active receipt listing version is stale")
    assert not run(*empty_list,"--limit","3","--limit","2",code=1,error="repeated receipt list option")
    check = ("dataset-write-receipt-preflight", "receipts", "--expect-version")
    assert json.loads(run(*check, before["version"])) == {
        "receipt_usage": before, "verified_pages": 0, "verified_inline": 0,
        "permanent_reader_lock": True, "rotation_authorized": False,
    }
    run(*check, "0-0", code=4, error="preflight version is stale")
    empty_status = ("dataset-write-receipt-segment-status", "receipts", "--expect-version", before["version"])
    assert json.loads(run(*empty_status)) == {
        "receipt_usage":before,"segment_ids":[],
        "cold_usage":{"segments_used":0,"segments_limit":64,"segments_remaining":64,
                      "archived_receipts":0,"entries_per_segment_limit":4096}}
    if sys.platform.startswith("linux"):
        assert not run(*empty_status, "--address-space-mib", "1", code=1,
                       error="verification address-space limit is below current process mappings")
    assert head.read_bytes() == original
    policy = json.loads(run("dataset-write-receipt-policy", "receipts"))
    assert policy == {"receipt_usage": before, "require_fenced_receipts": False}
    request_id = "0123456789abcdef0123456789abcdef"
    lookup = json.loads(run("dataset-write-receipt", "receipts", request_id))
    assert lookup["status"] == "not_observed" and lookup["request_id"] == request_id
    assert head.read_bytes() == original
    expanded = json.loads(run("dataset-write-receipt-limit", "receipts", "4096"))
    assert expanded == json.loads(run("dataset-write-receipts", "receipts"))
    assert expanded["version"] != before["version"]
    assert (expanded["used"], expanded["limit"], expanded["remaining"]) == (0, 4096, 4096)
    assert json.loads(run("dataset-write-receipt-limit", "receipts", "4096")) == expanded
    reset = json.loads(run("dataset-write-receipt-limit", "receipts", "1024"))
    assert reset["version"] != expanded["version"] and reset["limit"] == 1024
    run("dataset-write-receipt-limit", "receipts", "2048", code=1, error="1024 or 4096")

    # Separate operator reviews usage, then a real receipt and RDF commit
    # changes HEAD before a stale quota request arrives. New opt-in flag
    # must fence both mutation and apparent no-op; the old syntax above
    # remains supported.
    quota = "receipt-quota-fence"
    run("dataset-create", quota)
    run("dataset-update", quota, "-", data="CREATE GRAPH <urn:quota>")
    initial = json.loads(run("dataset-write-receipts", quota))
    enabled = json.loads(run("dataset-write-receipt-policy", quota, "--require-fenced",
                             "--expect-version", initial["version"]))["receipt_usage"]
    limit_cmd = ("dataset-write-receipt-limit", quota)
    enlarged = json.loads(run(*limit_cmd, "4096", "--expect-version", enabled["version"]))
    assert enlarged["limit"] == 4096 and enlarged["used"] == 0
    assert enlarged["version"] != enabled["version"]
    quota_id1, quota_id2 = "3" * 32, "4" * 32
    body1, body2 = "<urn:a> <urn:p> <urn:o> .\n", "<urn:b> <urn:p> <urn:o> .\n"
    append_quota = ("dataset-append-graph", quota, "urn:quota", "--graph-memory-mib", "1")
    first_cmd = (*append_quota, "--expect-version", enlarged["version"], "--request-id", quota_id1)
    quota_first = json.loads(run(*first_cmd, data=body1))
    reviewed = json.loads(run("dataset-write-receipts", quota))
    assert reviewed["version"] == quota_first["committed_version"] and reviewed["used"] == 1
    second_cmd = (*append_quota, "--expect-version", reviewed["version"], "--request-id", quota_id2)
    quota_second = json.loads(run(*second_cmd, data=body2))
    observed = json.loads(run("dataset-write-receipts", quota))
    assert observed == {"version":quota_second["committed_version"],"used":2,"limit":4096,"remaining":4094}
    assert reviewed["version"] != observed["version"]
    def quota_files():
        return {p.name:p.read_bytes() for p in (root/quota).iterdir() if p.is_file()}
    before_quota_files = quota_files()
    before_model = run("dataset-export", quota, "nquads")
    assert sorted(before_model.splitlines()) == [
        "<urn:a> <urn:p> <urn:o> <urn:quota> .", "<urn:b> <urn:p> <urn:o> <urn:quota> ."]
    for desired in ("1024","4096"):
        assert not run(*limit_cmd, desired, "--expect-version", reviewed["version"],
                       code=4, error="receipt quota version is stale")
        assert quota_files() == before_quota_files
    for invalid in (("--expect-version",), ("--expect-version",""),
                    ("--expect-version", observed["version"], "--expect-version",observed["version"]),
                    ("--unknown", observed["version"])):
        assert not run(*limit_cmd, "1024", *invalid, code=1, error="expected dataset-write-receipt-limit")
    assert not run(*limit_cmd,"2048","--expect-version",observed["version"],code=1,error="1024 or 4096")
    assert quota_files() == before_quota_files
    assert json.loads(run(*limit_cmd,"4096","--expect-version",observed["version"])) == observed
    assert quota_files() == before_quota_files
    reduced = json.loads(run(*limit_cmd,"1024","--expect-version",observed["version"]))
    assert reduced["version"] != observed["version"]
    assert reduced == {"version":reduced["version"],"used":2,"limit":1024,"remaining":1022}
    after_quota_files = quota_files()
    assert after_quota_files["HEAD"] != before_quota_files["HEAD"]
    assert {k:v for k,v in after_quota_files.items() if k != "HEAD"} == {
        k:v for k,v in before_quota_files.items() if k != "HEAD"}
    assert not run(*limit_cmd,"1024","--expect-version",observed["version"],
                   code=4,error="receipt quota version is stale")
    assert json.loads(run(*limit_cmd,"1024","--expect-version",reduced["version"])) == reduced
    assert json.loads(run(*first_cmd,data=body1)) == quota_first
    assert json.loads(run(*second_cmd,data=body2)) == quota_second
    assert json.loads(run("dataset-write-receipt",quota,quota_id1)) == quota_first
    assert json.loads(run("dataset-write-receipt",quota,quota_id2)) == quota_second
    assert run("dataset-export",quota,"nquads") == before_model and quota_files() == after_quota_files
    # Backup from an explicitly raised source restores with default quota,
    # exact historical receipts and the same RDF.
    raised = json.loads(run(*limit_cmd,"4096","--expect-version",reduced["version"]))
    assert raised["used"] == 2 and raised["limit"] == 4096
    run("dataset-backup",quota,"quota-backup")
    run("dataset-restore","quota-backup","quota-restored")
    restored_usage = json.loads(run("dataset-write-receipts","quota-restored"))
    assert restored_usage["version"] != raised["version"]
    assert (restored_usage["used"],restored_usage["limit"],restored_usage["remaining"]) == (2,1024,1022)
    assert run("dataset-export","quota-restored","nquads") == before_model
    assert json.loads(run("dataset-write-receipt","quota-restored",quota_id1)) == quota_first
    assert json.loads(run("dataset-write-receipt","quota-restored",quota_id2)) == quota_second

    # The archive ID can be recovered after the creation reply was lost.
    current = json.loads(run("dataset-write-receipt-policy", "receipts", "--require-fenced",
                             "--expect-version", reset["version"]))["receipt_usage"]
    run("dataset-backup", "receipts", "empty-receipt-archive")
    archive_id = json.loads(run("dataset-backup-verify", "empty-receipt-archive",
                                "--with-archive-id"))["archive_id"]
    lookup_archive = ("dataset-backup-write-receipt", "empty-receipt-archive", request_id,
                      "--expect-archive-id")
    assert json.loads(run(*lookup_archive, archive_id)) == {
        "archive_id": archive_id, "scope": "archive_catalog", "receipt": lookup}
    assert not run(*lookup_archive, "wrong", code=4, error="archive ID does not match")
    archive_check = ("dataset-write-receipt-archive-preflight", "receipts", "empty-receipt-archive",
                     "--expect-version")
    assert json.loads(run(*archive_check, current["version"], "--expect-archive-id", archive_id)) == {
        "receipt_usage": current, "archive_id": archive_id, "matched_receipts": 0,
        "verified_archive_graphs": 1, "scope": "receipt_set_only", "rotation_authorized": False}
    assert not run(*archive_check, reset["version"], "--expect-archive-id", archive_id,
                   code=4, error="preflight version is stale")

    # Synthetic full-capacity archive fixture: construct structurally valid
    # inline rows, restore through the real engine, then back up its pages.
    # This is a format/coverage regression, not 4096 real HTTP commits.
    import shutil
    full = root / "full-receipt-archive"
    shutil.copytree(root / "empty-receipt-archive", full)
    empty_catalog = (full / "BACKUP").read_bytes()
    assert empty_catalog.startswith(b"TBDBAK05") and empty_catalog[-5:-4] == b"\0"
    full_rows = b"".join(
        format(n, "032x").encode() + hashlib.sha256(str(n).encode()).hexdigest().encode()
        + b"\x031-1\x031-2\0\0" for n in range(4096))
    sealed = empty_catalog[:-5] + b"\x80\x20" + full_rows
    (full / "BACKUP").write_bytes(sealed + struct.pack("<I", zlib.crc32(sealed)))
    run("dataset-restore", "full-receipt-archive", "full-receipt-live", "--restore-receipt-limit", "4096")
    full_version = json.loads(run("dataset-write-receipts", "full-receipt-live"))
    assert full_version["used"] == 4096 and full_version["remaining"] == 0
    run("dataset-backup", "full-receipt-live", "full-receipt-backed-up")
    full_id = json.loads(run("dataset-backup-verify", "full-receipt-backed-up", "--with-archive-id"))["archive_id"]
    full_before = {p.name: p.read_bytes() for p in (root / "full-receipt-live").iterdir() if p.is_file()}
    receipt_list = ("dataset-write-receipt-list", "full-receipt-live")
    cursor=None
    collected=[]
    while True:
        opts=("--after",cursor,"--expect-version",full_version["version"]) if cursor else ()
        page=json.loads(run(*receipt_list,"--limit","100",*opts))
        assert page["scope"]=="active_receipts" and page["receipt_usage"]==full_version
        collected.extend(page["receipts"])
        cursor=page["next_after"]
        if cursor is None:break
        assert cursor==page["receipts"][-1]["request_id"] and len(page["receipts"])==100
    assert [r["request_id"] for r in collected]==[format(n,"032x") for n in range(4096)]
    assert all(r["status"]=="committed" and r["inserted"]==r["deleted"]==0 and
               r["previous_version"]=="1-1" and r["committed_version"]=="1-2" and "digest" not in r for r in collected)
    assert json.loads(run(*receipt_list,"--after",format(4095,"032x"),"--expect-version",full_version["version"]))["receipts"]==[]
    # A page need not open unrelated receipt leaves, but must verify any
    # selected leaf. The synthetic restore has one active page per 32 IDs.
    chosen=next(p for p in (root/"full-receipt-live").glob("receipt-*.tbp")
                if format(2048,"032x").encode() in p.read_bytes())
    saved=chosen.read_bytes()
    try:
        chosen.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
        assert len(json.loads(run(*receipt_list,"--limit","1"))["receipts"])==1
        assert not run(*receipt_list,"--after",format(2047,"032x"),"--limit","1",
                       "--expect-version",full_version["version"],code=1,error="receipt leaf")
    finally: chosen.write_bytes(saved)
    assert full_before == {p.name:p.read_bytes() for p in (root/"full-receipt-live").iterdir() if p.is_file()}
    full_proof = json.loads(run("dataset-write-receipt-archive-preflight", "full-receipt-live",
                              "full-receipt-backed-up", "--expect-version", full_version["version"],
                              "--expect-archive-id", full_id))
    assert full_proof["matched_receipts"] == 4096 and not full_proof["rotation_authorized"]
    assert full_before == {p.name: p.read_bytes() for p in (root / "full-receipt-live").iterdir() if p.is_file()}
    tail = json.loads(run("dataset-backup-write-receipt", "full-receipt-backed-up",
                          format(4095, "032x"), "--expect-archive-id", full_id))
    assert tail["digest"] == hashlib.sha256(b"4095").hexdigest()

    # Full receipt segment candidate: immutable source token and bytes, no
    # rotation or capacity change, no writes to either input directory.
    segment_stage = ("dataset-write-receipt-segment-stage", "full-receipt-live",
                     "full-receipt-backed-up", "cold-candidate", "--expect-version", full_version["version"],
                     "--expect-archive-id", full_id)
    original_backup = {p.name:p.read_bytes() for p in (root / "full-receipt-backed-up").iterdir() if p.is_file()}
    report = json.loads(run(*segment_stage))
    assert report["scope"] == "unbound_segment_candidate" and report["matched_receipts"] == 4096
    assert not report["rotation_authorized"] and report["receipt_usage"] == full_version
    assert len(report["segment_id"]) == 64
    candidate = root / "cold-candidate"
    assert len(list(candidate.glob("cold-receipt-leaf-*.tbp"))) == 128
    original_candidate = {p.name:p.read_bytes() for p in candidate.iterdir()}
    assert json.loads(run(*segment_stage)) == report
    segment_verify = ("dataset-write-receipt-segment-verify", *segment_stage[1:],
                      "--expect-segment-id", report["segment_id"])
    assert json.loads(run(*segment_verify)) == report
    assert original_candidate == {p.name:p.read_bytes() for p in candidate.iterdir()}
    assert full_before == {p.name:p.read_bytes() for p in (root / "full-receipt-live").iterdir() if p.is_file()}
    assert original_backup == {p.name:p.read_bytes() for p in (root / "full-receipt-backed-up").iterdir() if p.is_file()}
    assert not run(*segment_verify[:-1], "0"*64, code=1, error="open cold receipt manifest")
    leaf = next(candidate.glob("cold-receipt-leaf-*.tbp"))
    saved_leaf = leaf.read_bytes()
    leaf.unlink()
    assert not run(*segment_verify, code=1, error="open receipt leaf")
    # Restaging missing content restores the same candidate identity.
    assert json.loads(run(*segment_stage)) == report and leaf.read_bytes() == saved_leaf
    leaf.write_bytes(b"corrupt")
    assert not run(*segment_verify, code=1, error="invalid receipt leaf")
    assert not run(*segment_stage, code=1, error="invalid receipt leaf")
    assert leaf.read_bytes() == b"corrupt"
    leaf.write_bytes(saved_leaf)  # Synthetic fixture restoration.
    for unsafe in ("full-receipt-live", "full-receipt-live/nested", "full-receipt-backed-up/nested", "."):
        assert not run(*segment_stage[:3], unsafe, *segment_stage[4:], code=1,
                       error="separate from both catalogs")
    assert not (root / "full-receipt-live/nested").exists()
    unrelated = root / "unrelated-candidate"
    unrelated.mkdir(mode=0o700)
    (unrelated / "unrelated").write_text("keep")
    assert not run(*segment_stage[:3], "unrelated-candidate", *segment_stage[4:], code=1, error="unrelated")
    assert list(unrelated.iterdir()) == [unrelated / "unrelated"]
    link = root / "candidate-link"
    link.symlink_to(candidate, target_is_directory=True)
    assert not run(*segment_stage[:3], "candidate-link", *segment_stage[4:], code=1, error="not a link")
    assert not run("dataset-write-receipt-segment-stage", "receipts", "empty-receipt-archive",
                   "empty-stage", "--expect-version", current["version"], "--expect-archive-id", archive_id,
                   code=1, error="no receipts")
    assert not (root / "empty-stage").exists()

    rotate = ("dataset-write-receipt-rotate", *segment_verify[1:])
    before_rotate = (root/"full-receipt-live"/"HEAD").read_bytes()
    assert not run(*rotate[:-1], "0"*64, code=1, error="open cold receipt manifest")
    assert (root/"full-receipt-live"/"HEAD").read_bytes() == before_rotate
    rotated = json.loads(run(*rotate))
    assert rotated["status"] == "committed" and rotated["previous_version"] == full_version["version"]
    assert rotated["rotated_receipts"] == 4096 and rotated["cold_segment_count"] == 1
    assert rotated["receipt_usage"]["used"] == 0 and rotated["receipt_usage"]["remaining"] == 4096
    assert rotated["segment_id"] == report["segment_id"]
    status = json.loads(run("dataset-write-receipt-segment-status", "full-receipt-live"))
    assert json.loads(run(*receipt_list))=={"scope":"active_receipts","receipt_usage":rotated["receipt_usage"],
                                           "receipts":[],"next_after":None}
    assert not run(*receipt_list,"--after","0"*32,"--expect-version",full_version["version"],code=4,error="active receipt listing version is stale")
    assert status == {"receipt_usage":rotated["receipt_usage"],"segment_ids":[report["segment_id"]],
                      "cold_usage":{"segments_used":1,"segments_limit":64,"segments_remaining":63,
                                    "archived_receipts":4096,"entries_per_segment_limit":4096}}
    headroom = ("dataset-health", "full-receipt-live", "--with-receipt-headroom")
    metadata = json.loads(run(*headroom))
    assert metadata["receipt_usage"] == rotated["receipt_usage"]
    assert metadata["cold_headroom"] == {"segments_used":1,"segments_limit":64,"segments_remaining":63,"verified":False}
    assert metadata["version"] == rotated["receipt_usage"]["version"]
    assert json.loads(run("dataset-health", "full-receipt-live", "--expect-version", metadata["version"],
                          "--with-receipt-headroom", "--timeout-ms", "5000")) == metadata
    assert not run("dataset-health","full-receipt-live","--expect-version",full_version["version"],
                   "--with-receipt-headroom",code=4,error="dataset changed")
    for flags in (("--with-receipt-usage","--with-receipt-headroom"),("--graph","DEFAULT","--with-receipt-headroom")):
        assert not run("dataset-health","full-receipt-live",*flags,code=1)
    assert "cold_headroom" not in json.loads(run("dataset-health","full-receipt-live","--with-receipt-usage"))
    assert json.loads(run("dataset-write-receipt", "full-receipt-live", format(4095,"032x")))["status"] == "committed"
    assert not run(*rotate, code=4, error="version is stale")
    assert json.loads(run("dataset-write-receipt-segment-status", "full-receipt-live")) == status
    segment_status = ("dataset-write-receipt-segment-status", "full-receipt-live")
    assert json.loads(run(*segment_status, "--expect-version", rotated["receipt_usage"]["version"],
                          "--timeout-ms", "5000")) == status
    assert not run(*segment_status, "--expect-version", full_version["version"], code=4,
                   error="receipt segment status version is stale")
    assert not run(*segment_status, "--expect-version", "", code=1, error="expected")
    assert not run(*segment_status, "--timeout-ms", "5000", "--timeout-ms", "5000",
                   code=1, error="expected")
    leaf_path = next((root/"full-receipt-live").glob("cold-receipt-leaf-*"))
    leaf_saved = leaf_path.read_bytes()
    leaf_path.write_bytes(b"damaged")
    try:
        # HEAD counts explicitly do not verify cold leaf data.
        assert json.loads(run(*headroom)) == metadata
        assert not run(*segment_status, "--expect-version", rotated["receipt_usage"]["version"], code=1,
                       error="receipt")
    finally:
        leaf_path.write_bytes(leaf_saved)
    assert json.loads(run(*segment_status, "--expect-version", rotated["receipt_usage"]["version"])) == status
    compact = ("dataset-write-receipt-segments-compact", "full-receipt-live", "--expect-version")
    assert not run(*compact, full_version["version"], code=4, error="compaction version is stale")
    unchanged = json.loads(run(*compact, rotated["receipt_usage"]["version"]))
    assert unchanged["status"] == "unchanged" and unchanged["segments_before"] == unchanged["segments_after"] == 1
    assert unchanged["merged_receipts"] == 0 and unchanged["receipt_usage"] == rotated["receipt_usage"]
    cold_gc = ("dataset-vacuum", "full-receipt-live", "--reclaim-cold")
    assert not run(*cold_gc, code=1, error="requires --expect-version")
    assert not run(*cold_gc, "--expect-version", full_version["version"], code=4, error="current version")
    gc_token = rotated["receipt_usage"]["version"]
    cold_preview = json.loads(run(*cold_gc, "--expect-version", gc_token, "--dry-run"))
    assert cold_preview["reclaimable_cold_files"] == 0
    assert cold_preview["reclaimable_cold_logical_bytes"] == 0 and cold_preview["unverified_cold_files"] == 0
    untouched = json.loads(run("dataset-write-receipt-segment-status", "full-receipt-live"))
    assert untouched == status

    run("dataset-create", "append-surface")
    run("dataset-update", "append-surface", "-", data="CREATE GRAPH <urn:append-surface>")
    append = ("dataset-append-graph", "append-surface", "urn:append-surface", "--graph-memory-mib", "1")
    assert run(*append, data=a) == "1\n"
    append_head = (root / "append-surface" / "HEAD").read_bytes()
    assert run(*append, data=a) == "0\n"
    assert (root / "append-surface" / "HEAD").read_bytes() == append_head
    assert run("dataset-export", "append-surface", "turtle", "--graph", "urn:append-surface") == a

    # Durable ID append is not the old transient --with-receipt response.
    append_body = "<urn:a> <urn:next> <urn:b> .\n"
    version = json.loads(run("dataset-list", "append-surface", "--json"))["version"]
    key, fresh = "a"*32, "b"*32
    op = (*append, "--expect-version", version, "--request-id", key)
    before = (root / "append-surface" / "HEAD").read_bytes()
    for invalid in ("_:a <urn:p> <urn:b> .", "<urn:a> <urn:p> <urn:o> <urn:g> .", "", "x"*65537):
        assert not run(*op, data=invalid, code=2, error="recorded ground append refused: invalid batch")
    assert not run(*op, "--recorded-min-free-bytes", str(2**63-1), data=append_body, code=5,
                   error="recorded ground append refused: storage reserve reached")
    assert not run(*append, "--request-id", key, data=append_body, code=1, error="requires --expect-version")
    assert not run(*op, "--with-receipt", data=append_body, code=1, error="no --dry-run or --with-receipt")
    assert (root / "append-surface" / "HEAD").read_bytes() == before
    assert json.loads(run("dataset-write-receipt", "append-surface", key))["status"] == "not_observed"
    result = json.loads(run(*op, data=append_body))
    assert result == {"status": "committed", "request_id": key, "previous_version": version,
                      "committed_version": json.loads(run("dataset-list", "append-surface", "--json"))["version"],
                      "inserted": 1, "deleted": 0}
    committed = (root / "append-surface" / "HEAD").read_bytes()
    assert json.loads(run(*op, data=append_body)) == result
    assert json.loads(run(*op, "--recorded-min-free-bytes", str(2**63-1), data=append_body)) == result
    assert json.loads(run("dataset-write-receipt", "append-surface", key)) == result
    assert not run(*op, data=append_body + " ", code=7, error="recorded ground append refused: request ID conflict")
    assert not run(*append, "--expect-version", version, "--request-id", fresh, data=append_body,
                   code=4, error="recorded write catalog version is stale")
    missing = ("dataset-append-graph", "append-surface", "urn:missing", "--graph-memory-mib", "1",
               "--expect-version", result["committed_version"], "--request-id", fresh)
    assert not run(*missing, data=append_body, code=8, error="recorded ground append refused: graph unavailable")
    assert json.loads(run("dataset-write-receipt", "append-surface", fresh))["status"] == "not_observed"
    assert (root / "append-surface" / "HEAD").read_bytes() == committed
    assert sorted(run("dataset-export", "append-surface", "turtle", "--graph", "urn:append-surface").splitlines()) == sorted((a+append_body).splitlines())
    assert run("dataset-query", "append-surface", "-", data="ASK { <urn:a> <urn:next> <urn:b> }") == "false\n"
    if sys.platform.startswith("linux"):
        assert json.loads(run(*op, "--address-space-mib", "128", data=append_body)) == result

    # Lose the native CLI acknowledgement after the durable graph/receipt
    # publication, then recover the exact same receipt with original input.
    lost_key = "c"*32
    lost_args = (*append, "--expect-version", result["committed_version"], "--request-id", lost_key)
    lost_body = '<urn:lost> <urn:label> "still committed" .\n'
    child = subprocess.Popen([binary, *lost_args], cwd=root, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    child.stdout.close()
    child.stdin.write(lost_body.encode("utf-8"))
    child.stdin.close()
    assert child.wait(timeout=30) != 0
    child.stderr.close()
    recovered = json.loads(run("dataset-write-receipt", "append-surface", lost_key))
    assert recovered["status"] == "committed" and recovered["inserted"] == 1 and recovered["deleted"] == 0
    lost_head = (root / "append-surface" / "HEAD").read_bytes()
    assert json.loads(run(*lost_args, data=lost_body)) == recovered
    assert (root / "append-surface" / "HEAD").read_bytes() == lost_head
    assert lost_body in run("dataset-export", "append-surface", "turtle", "--graph", "urn:append-surface")

    # Reuse the already independently restored full-capacity synthetic
    # archive; this new target does not modify the existing test graph.
    run("dataset-restore", "full-receipt-archive", "full-append-target", "--restore-receipt-limit", "4096")
    run("dataset-update", "full-append-target", "-", data="CREATE GRAPH <urn:full>")
    token = json.loads(run("dataset-list", "full-append-target", "--json"))["version"]
    full_head = (root / "full-append-target" / "HEAD").read_bytes()
    assert not run("dataset-append-graph", "full-append-target", "urn:full",
                   "--graph-memory-mib", "1", "--expect-version", token, "--request-id", fresh,
                   data=append_body, code=9, error="recorded ground append refused: receipt capacity reached")
    assert (root / "full-append-target" / "HEAD").read_bytes() == full_head
    assert json.loads(run("dataset-write-receipt", "full-append-target", fresh))["status"] == "not_observed"

    # Exercise all four advertised membership commands on the same pinned data.
    run("dataset-create", "membership")
    run("dataset-update", "membership", "-", data="""PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        INSERT DATA {
          GRAPH <urn:members> { <urn:x> rdf:type <urn:Leaf> ;
                                <urn:childProperty> <urn:y> . }
          GRAPH <urn:rules> { <urn:Leaf> rdfs:subClassOf <urn:Root> .
                              <urn:childProperty> rdfs:subPropertyOf <urn:parentProperty> .
                              <urn:childProperty> rdfs:range <urn:Direct> .
                              <urn:parentProperty> rdfs:range <urn:Inherited> . }
        }""")
    version = json.loads(run("dataset-list", "membership", "--json"))["version"]
    args = ("membership", "<urn:members>", "<urn:rules>", "--graph-memory-mib", "2",
            "--timeout-ms", "5000", "--expect-version", version)
    ordinary = {"version": version, "data_graph": "<urn:members>", "schema_graph": "<urn:rules>",
                "pairs": [{"entity": "<urn:x>", "class": "<urn:Leaf>"},
                          {"entity": "<urn:x>", "class": "<urn:Root>"}]}
    assert json.loads(run("dataset-subclass-membership", *args)) == ordinary
    direct = {**ordinary, "profile": "domain_range_subclass",
              "pairs": ordinary["pairs"] + [{"entity": "<urn:y>", "class": "<urn:Direct>"}]}
    assert json.loads(run("dataset-domain-range-membership", *args)) == direct
    inherited = {**direct, "profile": "subproperty_domain_range_subclass",
                 "pairs": direct["pairs"] + [{"entity": "<urn:y>", "class": "<urn:Inherited>"}]}
    assert json.loads(run("dataset-subproperty-membership", *args)) == inherited
    # Reverse equivalence edge, then directed subclass; no domain/range
    # membership from the explicit property when using this profile.
    run("dataset-update", "membership", "-", data="""PREFIX owl: <http://www.w3.org/2002/07/owl#>
        INSERT DATA { GRAPH <urn:rules> { <urn:Alias> owl:equivalentClass <urn:Leaf> .
                                          <urn:Root> owl:equivalentClass <urn:Top> . } }""")
    newest = json.loads(run("dataset-list", "membership", "--json"))["version"]
    equal_args = (*args[:-1], newest)
    equal = {**ordinary, "version": newest, "profile": "equivalent_class_subclass",
             "pairs": [{"entity":"<urn:x>","class":f"<urn:{cls}>"} for cls in ("Alias","Leaf","Root","Top")]}
    assert json.loads(run("dataset-equivalent-class-membership", *equal_args)) == equal
    run("dataset-equivalent-class-membership", *args, code=4, error="dataset version changed")

    # The documented scoped ASK sees only the selected schema; an unrelated
    # anonymous expression in another graph must not taint the reviewed one.
    schema_preflight = """ASK {
        VALUES ?rule {
            <http://www.w3.org/2000/01/rdf-schema#subClassOf>
            <http://www.w3.org/2002/07/owl#equivalentClass>
        }
        ?a ?rule ?b . FILTER(!isIRI(?a) || !isIRI(?b))
    }"""
    def preflight(graph, token, result):
        assert run("dataset-query", "membership", "-", "--graph", graph,
                   "--graph-memory-mib", "2", "--timeout-ms", "5000",
                   "--expect-version", token, data=schema_preflight) == result + "\n"
    preflight("<urn:rules>", newest, "false")
    run("dataset-update", "membership", "-", data="""PREFIX owl: <http://www.w3.org/2002/07/owl#>
        INSERT DATA { GRAPH <urn:external-schema> { <urn:Unrelated> owl:equivalentClass
            [ a owl:Restriction ] . } }""")
    external_version = json.loads(run("dataset-list", "membership", "--json"))["version"]
    head_before = (root / "membership" / "HEAD").read_bytes()
    preflight("<urn:rules>", external_version, "false")
    preflight("<urn:external-schema>", external_version, "true")
    run("dataset-query", "membership", "-", "--graph", "<urn:rules>",
        "--graph-memory-mib", "2", "--timeout-ms", "5000", "--expect-version", newest,
        code=4, error="dataset version changed", data=schema_preflight)
    assert json.loads(run("dataset-equivalent-class-membership", *args[:-1], external_version)) == {
        **equal, "version": external_version}
    run("dataset-equivalent-class-membership", "membership", "<urn:members>", "<urn:external-schema>",
        *args[3:-1], external_version, code=1, error="schema contains a non-IRI edge")
    assert (root / "membership" / "HEAD").read_bytes() == head_before

    run("no-such-command", code=2, error="Usage:")
    run("dataset-export", "data", "csv", code=1, error="triplebit:")
    run("dataset-query", "data", "-", "--memory-mib", "1", code=1,
        error="complete managed dataset in memory", data="ASK {}")
    run("dataset-update", "data", "-", code=1, error="unmapped LOAD source",
        data="INSERT DATA { <urn:lost> <urn:p> <urn:z> }; LOAD <urn:unmapped>")
    assert run("dataset-query", "data", "-", data="ASK { <urn:lost> ?p ?o }") == "false\n"
    covered = (seen - {"--help", "-h"}) | unavailable
    assert not (seen & unavailable), (seen & unavailable)
    assert public == covered, (public - covered, covered - public)
    print(f"{len(public)} public CLI commands, bilingual inventory and failure cases passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        checked(Path(sys.argv[1]).resolve(), Path(work))
