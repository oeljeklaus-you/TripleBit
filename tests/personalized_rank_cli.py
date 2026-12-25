#!/usr/bin/env python3
"""Native CLI version pin and bounded local-rank contract."""
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

cli = Path(sys.argv[1]).resolve()
with TemporaryDirectory(prefix="triplebit-rank-cli-") as directory:
    db = Path(directory) / "data"

    def run(*args, data=None, expected=0):
        result = subprocess.run([str(cli), *map(str, args)], input=data, text=True,
                                capture_output=True, timeout=40)
        if result.returncode != expected:
            raise AssertionError((args, result.returncode, result.stderr, result.stdout))
        return result

    run("dataset-create", db)
    run("dataset-update", db, "-", data="""INSERT DATA {
        <urn:A> <urn:p> <urn:B> .
        <urn:A> <urn:q> <urn:B> .
        <urn:A> <urn:p> <urn:C> .
        <urn:A> <urn:p> <urn:A> .
        <urn:A> <urn:p> "leaf" .
        <urn:A> <urn:skip> <urn:X> .
        <urn:B> <urn:p> <urn:C> .
        GRAPH <urn:named> { <urn:A> <urn:p> <urn:N> . }
    }""")
    base = ("dataset-personalized-rank", db, "<urn:A>", "--predicate", "<urn:q>",
            "--predicate", "<urn:p>", "--max-hops", 1, "--iterations", 1)
    report = json.loads(run(*base).stdout)
    assert report["status"] == "complete" and report["graph"] is None
    assert report["predicates"] == ["<urn:p>", "<urn:q>"] and report["max_hops"] == 1
    assert report["examined_edges"] == 5 and report["transition_edges"] == 4
    assert report["discovered_nodes"] == 3 and report["expanded_nodes"] == 1
    assert report["iterations"] == 1 and math.isclose(report["total_mass"], 1.0, abs_tol=1e-12)
    assert [row["iri"] for row in report["ranks"]] == ["<urn:B>", "<urn:A>", "<urn:C>"]
    assert all(math.isclose(row["score"], expected, abs_tol=1e-12)
               for row, expected in zip(report["ranks"], (0.425, 0.3625, 0.2125)))
    version = report["version"]
    assert version and json.loads(run(*base, "--expect-version", version).stdout) == report

    for extra, status in [(("--max-edges", 4), "edge_limit"), (("--max-nodes", 2), "node_limit")]:
        result = json.loads(run(*base, *extra).stdout)
        assert result["status"] == status and not result["ranks"]
        assert result["iterations"] == result["total_mass"] == 0
    scoped = json.loads(run(*base, "--graph", "<urn:named>").stdout)
    assert scoped["graph"] == "<urn:named>" and scoped["version"] == version
    assert {row["iri"] for row in scoped["ranks"]} == {"<urn:A>", "<urn:N>"}
    assert scoped["examined_edges"] == 1
    for extra in [("--all-graphs", "true"), ("--direction", "in"), ("--predicate", "<urn:p>"),
                  ("--max-hops", 9), ("--max-nodes", 4097), ("--max-edges", 10001),
                  ("--iterations", 65), ("--top-k", 0), ("--timeout-ms", 0),
                  ("--graph", "<urn:missing>"), ("--graph",),
                  ("--expect-version", version, "--expect-version", version)]:
        invalid = run(*base, *extra, expected=1)
        assert invalid.stdout == "", (extra, invalid.stdout)
    assert run("dataset-personalized-rank", db, "_:blank", "--predicate", "<urn:p>",
               expected=1).stdout == ""
    assert run("dataset-personalized-rank", db, "<urn:A>", "--max-hops", 1,
               expected=1).stdout == ""

    run("dataset-update", db, "-", data="INSERT DATA { <urn:A> <urn:p> <urn:new> . }")
    assert run(*base, "--expect-version", version, expected=4).stdout == ""
    newer = json.loads(run(*base).stdout)
    assert newer["version"] != version and newer["discovered_nodes"] == 4
    assert any(row["iri"] == "<urn:new>" for row in newer["ranks"])

    run("dataset-update", db, "-", data='INSERT DATA { <urn:A> <urn:p> "' + "x" * 4095 + '" . }')
    longer = json.loads(run(*base).stdout)
    assert longer["status"] == "term_limit" and longer["ranks"] == [] and longer["iterations"] == 0
    print("Native personalized rank CLI: exact local scores, graph pin, stale version, caps, malformed options verified")
