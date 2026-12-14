#!/usr/bin/env python3
"""Compare fresh managed disk reads at four true WAL depths with identical RDF."""
import argparse
from collections import defaultdict
import hashlib
from http.client import HTTPConnection
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from types import SimpleNamespace

from benchmark_managed_http_mix import EMPTY, HOT, ROOT, VALUE, graph_update, http, loopback, native, point


QUERIES = {
    "point": f"SELECT ?v {{ GRAPH {HOT} {{ <urn:mix:point:7> {VALUE} ?v }} }}",
    "join": (f"SELECT ?v ?label {{ GRAPH {HOT} {{ <urn:mix:point:7> <urn:mix:group> ?g . "
             f"?g <urn:mix:label> ?label . <urn:mix:point:7> {VALUE} ?v }} }}"),
}
HTTP_OPTIONS = SimpleNamespace(workers=2, queue=4)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(db):
    return {v.name: digest(v) for v in db.iterdir() if v.name == "HEAD" or v.suffix in (".tb", ".txn")}


def seed(base, root, depths):
    live = root / "seed"
    data = [point(i) for i in range(16384)] + [
        '<urn:mix:point:7> <urn:mix:group> <urn:mix:g>',
        '<urn:mix:g> <urn:mix:label> "group"@en',
    ]

    def version(value):
        return [f"<urn:mix:fixed:{i}> {VALUE} <urn:mix:version:{value}>" for i in range(8)]

    saved = {}
    rows = data + version("a")
    wanted = sorted(f"{r} {HOT} ." for r in rows)
    start = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " + graph_update("INSERT", rows)
    native(base, "dataset-create", live)
    native(base, "dataset-update", live, "-", data=start.encode("ascii"))
    native(base, "dataset-checkpoint", live, "--memory-mib", "64")

    def record(depth):
        db = root / f"depth-{depth}"
        shutil.copytree(live, db)
        assert json.loads(native(base, "dataset-health", db))["wal_segments"] == depth
        roster = json.loads(native(base, "dataset-list", db, "--json"))
        assert set(roster["graphs"]) == {None, HOT[1:-1], EMPTY[1:-1]}
        checked = json.loads(native(base, "dataset-verify", db, "--expect-version", roster["version"]))
        assert checked == dict(graphs=3, scope="dataset", status="verified", version=roster["version"])
        quads = sorted(native(base, "dataset-export", db, "nquads").decode().splitlines())
        assert quads == wanted, (depth, len(quads))
        saved[depth] = dict(path=db, version=roster["version"], quads=len(quads),
                            wal_bytes=sum(f.stat().st_size for f in db.glob("*.txn")),
                            base=sorted(digest(f) for f in db.glob("graph-*.tb")),
                            rdf=hashlib.sha256(("\n".join(quads) + "\n").encode()).hexdigest())

    record(0)
    with loopback(base, live, True, HTTP_OPTIONS) as port:
        for depth in range(1, max(depths) + 1):
            old, new = ("a", "b") if depth % 2 else ("b", "a")
            update = graph_update("DELETE", version(old)) + ";" + graph_update("INSERT", version(new))
            http(port, "update", update)
            if depth in depths:
                record(depth)
    assert len({tuple(v["base"]) for v in saved.values()}) == len({v["rdf"] for v in saved.values()}) == 1
    return saved


def request(port, name):
    conn = HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        start = perf_counter_ns()
        conn.request("POST", "/v1/sparql?named-graph-uri=urn%3Amix%3Ahot", QUERIES[name], {
            "Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json",
            "Connection": "close",
        })
        response = conn.getresponse()
        body = response.read(64 * 1024)
        elapsed = perf_counter_ns() - start
    finally:
        conn.close()
    expected = {"v": {"type": "uri", "value": "urn:mix:value:7"}}
    if name == "join":
        expected["label"] = {"type": "literal", "value": "group", "xml:lang": "en"}
    assert response.status == 200 and json.loads(body)["results"]["bindings"] == [expected], (response.status, body)
    return elapsed


def summarize(values):
    ordered = sorted(values)
    return dict(p50_ns=statistics.median(ordered), p95_ns=ordered[math.ceil(len(ordered) * .95) - 1], raw_ns=values)


def measure(binaries, probes, fixture, flip, blocks, samples):
    from contextlib import ExitStack

    def order(i):
        return ("base", "new") if (i + flip) % 2 == 0 else ("new", "base")

    path = fixture["path"]
    before = files(path)
    result = {}
    for mode in ("normal", "graph"):
        v = {b: defaultdict(lambda: [[], []]) for b in binaries}
        for cycle in range(blocks):
            for b in order(cycle):
                out = subprocess.check_output(
                    [probes[b], path, fixture["version"], mode, str(samples)], text=True, timeout=120)
                for row in out.splitlines():
                    name, opened, executed = row.split("\t")
                    v[b][name][0].append(int(opened))
                    v[b][name][1].append(int(executed))
        result[mode] = {b: {name: dict(open=summarize(x), execute=summarize(y)) for name, (x, y) in per.items()}
                        for b, per in v.items()}
    wall = {b: defaultdict(list) for b in binaries}
    with ExitStack() as scope:
        ports = {b: scope.enter_context(loopback(binaries[b], path, False, HTTP_OPTIONS, updates=False))
                 for b in order(0)}
        for i in range(blocks * samples + 10):
            terms = ("point", "join") if i % 2 == 0 else ("join", "point")
            for name in terms:
                for b in order(i):
                    t = request(ports[b], name)
                    if i >= 10:
                        wall[b][name].append(t)
    result["http-protocol"] = {b: {name: summarize(v) for name, v in per.items()} for b, per in wall.items()}
    assert before == files(path), "read-only benchmark changed a committed file"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("baseline_cli", "candidate_cli", "baseline_probe", "candidate_probe"):
        parser.add_argument(name, type=lambda p: Path(p).resolve(strict=True))
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--smoke", action="store_true", help="short correctness-only check")
    opts = parser.parse_args()
    binaries = dict(base=opts.baseline_cli, new=opts.candidate_cli)
    probes = dict(base=opts.baseline_probe, new=opts.candidate_probe)
    depths = [0, 64] if opts.smoke else [0, 64, 256, 512]
    if opts.reverse:
        depths.reverse()
    sys.path.insert(0, str(ROOT / "python"))
    with TemporaryDirectory(prefix="triplebit-wal-read-depth-") as work:
        built = seed(binaries["base"], Path(work), depths)
        measured = {k: measure(binaries, probes, built[k], opts.reverse,
                               1 if opts.smoke else 4, 2 if opts.smoke else 15) for k in depths}
    print(json.dumps(dict(fixture={k: {n: v for n, v in info.items() if n != "path"} for k, info in built.items()},
                          reverse=opts.reverse, smoke=opts.smoke, graph_workspace_mib=64,
                          binaries={b: digest(v) for b, v in binaries.items()},
                          probes={b: digest(v) for b, v in probes.items()}, timings=measured), indent=2))


if __name__ == "__main__":
    main()
