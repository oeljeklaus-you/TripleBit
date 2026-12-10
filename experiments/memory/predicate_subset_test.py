"""Validate explicit multi-predicate traversal and its exact disk fallback."""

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
    print("PASS: exact multi-predicate traversal through CLI and HTTP, stable order, limits, WAL, disk fallback")


if __name__ == "__main__":
    main()
