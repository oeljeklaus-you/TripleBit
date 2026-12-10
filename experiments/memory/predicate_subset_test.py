"""Validate explicit multi-predicate traversal and exact resident/disk parity."""

from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

from http_worker_test import ask, serving, wait_for
from named_graph_test import update

P, Q, OTHER = "urn:a-label", "urn:z-link", "urn:unselected"
GRAPH, SECOND = "urn:mixed", "urn:second"


def query(base, resource, **params):
    try:
        response = urlopen(base + "/v1/" + resource + "?" + urlencode(params, doseq=True), timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers.get("X-TripleBit-Exploration-Backend"), json.load(response)


def cli_path(cli, db, predicates, **limits):
    args = [cli, "dataset-shortest-path", db, "<urn:a>", "<urn:goal>", "--graph", f"<{GRAPH}>", "--with-version"]
    for predicate in predicates:
        args += ["--predicate", f"<{predicate}>"]
    for name, value in limits.items():
        args += [f"--{name.replace('_', '-')}", str(value)]
    return subprocess.run(args, capture_output=True)


def check_budget(cli, db, worker):
    subprocess.run([cli, "dataset-create", db], check=True, capture_output=True)
    # The dictionary IDs are shared, but every predicate's CSR arrays
    # count toward this single cap. Each of these two fits alone.
    rows = "\n".join(f"<urn:item{i}> <{P if i % 2 else Q}> <urn:goal> ." for i in range(64000))
    update(cli, db, f"INSERT DATA {{ {rows} }}")
    subprocess.run([cli, "dataset-checkpoint", db], check=True, capture_output=True)
    for predicate in (P, Q):
        single = subprocess.run([worker, db, f"<{predicate}>", "1"], input=b"", capture_output=True)
        assert single.returncode == 0 and single.stdout.startswith(b"READY"), single
    combined = subprocess.run([worker, db, f"<{P}>", "1", "", f"<{Q}>"],
                              input=b"", capture_output=True)
    assert combined.returncode == 3 and combined.stdout == b"UNAVAILABLE\tINDEX_BUDGET\n", combined
    assert b"index budget exceeded" in combined.stderr, combined
    with serving(cli, db, False, dataset=True, memory_explorer=worker,
                 memory_predicate=[P, Q], memory_index_mib=1) as base:
        hit = query(base, "shortest-path", source="urn:item0", target="urn:goal", predicate=[P, Q])
        assert hit[:2] == (200, "disk") and hit[2]["status"] == "found", hit
        from metrics_test import metric
        wait_for(lambda: metric(base, "builds_total", '{result="budget_rejected"}') > 0)
        assert metric(base, "builds_total", '{result="failed"}') == 0
        assert metric(base, "helpers", '{phase="active"}') == 0
    with serving(cli, db, False, dataset=True, memory_explorer=worker,
                 memory_predicate=[P, Q], memory_index_mib=2) as base:
        wait_for(lambda: query(base, "shortest-path", source="urn:item0", target="urn:goal",
                               predicate=[Q, P]) == (200, "memory", hit[2]))


def main():
    cli, _, worker = (Path(p).resolve() for p in sys.argv[1:4])
    with TemporaryDirectory() as tmp:
        db = Path(tmp) / "dataset"
        subprocess.run([cli, "dataset-create", db], check=True, capture_output=True)
        update(cli, db, f"""INSERT DATA {{
            GRAPH <{GRAPH}> {{
                <urn:a> <{OTHER}> <urn:goal> .
                <urn:a> <{Q}> <urn:b>, <urn:a> .
                <urn:a> <{P}> <urn:c> .
                <urn:b> <{P}> <urn:goal> .
                <urn:c> <{Q}> <urn:goal> .
                <urn:goal> <{P}> _:junction . _:junction <{Q}> <urn:tail> .
            }}
            GRAPH <{SECOND}> {{ <urn:a> <{P}> <urn:goal> . }}
        }}""")
        subprocess.run([cli, "dataset-checkpoint", db], check=True, capture_output=True)
        with serving(cli, db, False, dataset=True, memory_explorer=worker,
                     memory_predicate=P, memory_graph=GRAPH) as base:
            wait_for(lambda: ask(base, graph=GRAPH, predicate=P)[:2] == (200, "memory"))
            path_args = dict(source="urn:a", target="urn:goal", graph=GRAPH)
            mixed = query(base, "shortest-path", **path_args, predicate=[Q, P])
            assert mixed[:2] == (200, "disk"), mixed
            path = mixed[2]
            assert path["status"] == "found" and path["examined_edges"] == 4, path
            assert [(e["predicate"], e["neighbor"]) for e in path["edges"]] == [
                (f"<{P}>", "<urn:c>"), (f"<{Q}>", "<urn:goal>")], path
            assert query(base, "shortest-path", **path_args, predicate=[P, Q]) == mixed
            assert query(base, "shortest-path", **path_args, predicate=[P, Q, "urn:absent"]) == mixed
            assert json.loads(cli_path(cli, db, [Q, P]).stdout) == path
            assert query(base, "shortest-path", **path_args, predicate=[P, "urn:absent"])[2]["status"] == "unreachable"
            assert query(base, "shortest-path", **path_args)[2]["edges"][0]["predicate"] == f"<{OTHER}>"
            assert query(base, "shortest-path", **path_args, predicate=[P, Q], max_edges=1)[2]["status"] == "edge_limit"
            assert query(base, "shortest-path", **path_args, predicate=[P, Q], max_hops=1)[2]["status"] == "hop_limit"
            reverse = query(base, "shortest-path", source="urn:goal", target="urn:a",
                            graph=GRAPH, predicate=[Q, P], direction="in")
            assert reverse[0] == 200 and len(reverse[2]["edges"]) == 2, reverse
            zero = query(base, "shortest-path", source="urn:a", target="urn:a",
                         graph=GRAPH, predicate=["urn:absent", "urn:another-absent"])
            assert zero[2]["status"] == "found" and not zero[2]["edges"], zero
            all_graphs = query(base, "shortest-path", source="urn:a", target="urn:goal",
                               scope="all", predicate=[Q, P])
            assert [e["graph"] for e in all_graphs[2]["edges"]] == [f"<{SECOND}>"], all_graphs
            both = query(base, "neighbors", node="urn:a", graph=GRAPH, direction="both", predicate=[Q, P])
            assert [e["predicate"] for e in both[2]["edges"]] == [f"<{P}>", f"<{Q}>", f"<{Q}>"], both
            assert not both[2]["truncated"]
            assert query(base, "neighbors", node="urn:a", graph=GRAPH, direction="both",
                         predicate=[Q, P], max_edges=2)[2]["truncated"]
            for invalid in ([P, f"<{P}>"], ["", Q], ["not-iri", Q], [f"urn:p{i}" for i in range(9)]):
                bad = query(base, "shortest-path", **path_args, predicate=invalid)
                assert bad[0] == 400 and bad[2]["code"] == "exploration_parameters", bad
            assert cli_path(cli, db, [P, P]).returncode == 1
            assert cli_path(cli, db, [P, r"urn:\u0061-label"]).returncode == 1
            assert cli_path(cli, db, [f"urn:p{i}" for i in range(9)]).returncode == 1
            update(cli, db, f"DELETE DATA {{ GRAPH <{GRAPH}> {{ <urn:c> <{Q}> <urn:goal> }} }}")
            stale = query(base, "shortest-path", **path_args, predicate=[P, Q], version=path["version"])
            assert stale[0] == 409 and stale[2]["code"] == "stale_dataset", stale
            fresh = query(base, "shortest-path", **path_args, predicate=[P, Q])
            assert [e["neighbor"] for e in fresh[2]["edges"]] == ["<urn:b>", "<urn:goal>"], fresh
            assert json.loads(cli_path(cli, db, [P, Q]).stdout) == fresh[2]

        with serving(cli, db, False, dataset=True) as baseline, serving(
                cli, db, False, dataset=True, memory_explorer=worker,
                memory_predicate=[Q, P], memory_graph=GRAPH) as fast:
            def parity(**params):
                status, _, expected = query(baseline, "shortest-path", **params)
                assert status == 200, expected

                def memory_hit():
                    status, route, actual = query(fast, "shortest-path", **params)
                    assert status == 200 and actual == expected, (params, actual, expected)
                    return route == "memory"

                wait_for(memory_hit)
                return expected

            args = dict(source="urn:a", target="urn:goal", graph=GRAPH, predicate=[Q, P])
            via_blank = parity(**(args | dict(source="urn:goal", target="urn:tail")))
            blank = via_blank["edges"][0]["neighbor"]
            assert blank.startswith("_:"), via_blank
            parity(**(args | dict(source=blank, target="urn:tail", version=via_blank["version"])))
            fresh_path = parity(**args)
            assert [e["predicate"] for e in fresh_path["edges"]] == [f"<{Q}>", f"<{P}>"]
            for overrides in (dict(direction="both"), dict(direction="in", source="urn:goal", target="urn:a"),
                              dict(max_edges=1), dict(max_hops=1), dict(target="urn:unknown")):
                parity(**(args | overrides))
            for overrides in (dict(predicate=[P]), dict(predicate=[]), dict(predicate=[Q, P, OTHER]),
                              dict(graph=SECOND)):
                assert query(fast, "shortest-path", **(args | overrides))[:2] == (200, "disk")
            assert query(fast, "shortest-path", source="urn:a", target="urn:goal",
                         scope="all", predicate=[P, Q])[:2] == (200, "disk")
            update(cli, db, f"INSERT DATA {{ GRAPH <{GRAPH}> {{ <urn:c> <{Q}> <urn:goal> }} }}")
            stale = query(fast, "shortest-path", **args, version=fresh_path["version"])
            assert stale[0] == 409 and stale[2]["code"] == "stale_dataset", stale
            assert parity(**args)["edges"][0]["predicate"] == f"<{P}>"
        check_budget(cli, Path(tmp) / "budget", worker)
    print("PASS: exact multi-predicate traversal through CLI and HTTP, resident parity, stable order, limits, WAL, total budget and disk fallback")


if __name__ == "__main__":
    main()
