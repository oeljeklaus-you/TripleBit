"""Compare one configured named graph with the authoritative disk route."""

from itertools import product
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from http_worker_test import PRED, ask, expect_warm_payload, serving

GRAPH = "urn:m3:报价"
OTHER = "urn:m3:other"


def update(cli, dataset, value):
    subprocess.run([cli, "dataset-update", dataset, "-"], input=value.encode(),
                   check=True, capture_output=True)


def compare(fast, disk, **options):
    status, route, snapshot = ask(disk, graph=GRAPH, **options)
    assert (status, route) == (200, "disk"), (options, status, route, snapshot)
    assert all(edge["graph"] == f"<{GRAPH}>" for edge in snapshot["edges"]), snapshot
    expect_warm_payload(fast, snapshot, graph=GRAPH, **options)
    return snapshot


def main():
    cli, _, worker = map(lambda file: Path(file).resolve(), sys.argv[1:4])
    with TemporaryDirectory() as tmp:
        dataset = Path(tmp) / "named"
        subprocess.run([cli, "dataset-create", dataset], check=True, capture_output=True)
        iri = f"<{PRED}>"
        update(cli, dataset, f"""INSERT DATA {{
            <urn:a> {iri} <urn:d> .
            GRAPH <{OTHER}> {{ <urn:a> {iri} <urn:d> . }}
            GRAPH <{GRAPH}> {{
                <urn:a> {iri} <urn:b>, <urn:c>, "literal", <urn:a> .
                <urn:b> {iri} <urn:d> . <urn:c> {iri} <urn:d> .
                <urn:d> {iri} _:visible . _:visible {iri} <urn:g> .
                <urn:a> <urn:other-predicate> <urn:d> .
            }}
        }}""")
        subprocess.run([cli, "dataset-checkpoint", dataset], check=True, capture_output=True)
        setup = dict(dataset=True, memory_explorer=worker, memory_predicate=PRED, memory_graph=GRAPH)
        with serving(cli, dataset, False, **setup) as fast, serving(cli, dataset, False, dataset=True) as disk:
            original = compare(fast, disk)
            assert original["status"] == "found" and len(original["edges"]) == 2, original
            for options in ({}, {"graph": OTHER}, {"scope": "all"},
                            {"graph": GRAPH, "predicate": "urn:other-predicate"},
                            {"graph": GRAPH, "source": "urn:a", "target": "urn:a"}):
                got = ask(fast, **options)
                assert got == ask(disk, **options) and got[:2] == (200, "disk"), (options, got)
            status, _, error = ask(fast, graph="urn:missing")
            assert status == 404 and error["code"] == "graph_not_found"

            via_blank = compare(fast, disk, source="urn:d", target="urn:g")
            blank = via_blank["edges"][0]["neighbor"]
            assert blank.startswith("_:"), via_blank
            compare(fast, disk, source=blank, target="urn:g", version=original["version"])
            other_blank = ask(fast, graph=OTHER, source=blank, target="urn:g", version=original["version"])
            assert other_blank[:2] == (200, "disk") and other_blank[2]["status"] == "unreachable"

            update(cli, dataset, f"""DELETE DATA {{ GRAPH <{GRAPH}> {{ <urn:b> {iri} <urn:d> }} }};
                INSERT DATA {{ GRAPH <{GRAPH}> {{ <urn:a> {iri} <urn:w> . <urn:w> {iri} <urn:d> . }} }}""")
            changed = compare(fast, disk)
            assert changed["version"] != original["version"] and changed["edges"] != original["edges"]
            stale = ask(fast, graph=GRAPH, source=blank, target="urn:g", version=original["version"])
            assert stale[0] == 409 and stale[2]["code"] == "stale_dataset", stale
            scenarios = list(product(
                [("urn:a", "urn:d"), ("urn:d", "urn:a"), ("urn:d", "urn:g"),
                 ("urn:a", "urn:missing"), ("urn:missing", "urn:g")],
                ("out", "in", "both"), (1, 2, 5, 100), (1, 4)))
            for (source, target), direction, max_edges, max_hops in scenarios:
                compare(fast, disk, source=source, target=target, direction=direction,
                        max_edges=max_edges, max_hops=max_hops)

            update(cli, dataset, f"DROP GRAPH <{GRAPH}>")
            missing = ask(fast, graph=GRAPH)
            assert missing[0] == 404 and missing[2]["code"] == "graph_not_found", missing
            update(cli, dataset, f"INSERT DATA {{ GRAPH <{GRAPH}> {{ <urn:a> {iri} <urn:d> . }} }}")
            recreated = compare(fast, disk)
            assert recreated["version"] != changed["version"] and len(recreated["edges"]) == 1

    print(f"PASS: named graph isolation, scoped blank nodes, WAL edits, drop/recreate, {len(scenarios)} disk path comparisons")


if __name__ == "__main__":
    main()
