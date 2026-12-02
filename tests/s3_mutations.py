"""Compare sustained HTTP edits, service restart and full recovered graphs on Linux."""
import argparse
import hashlib
from itertools import islice
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, Request, build_opener

from s3_http_reads import server
from s3_imports import verified_manifest

BATCH = 64
GROUPS = 64
DURATION = 60


def post(opener, url, operation, text):
    request = Request(url, data=text.encode(), headers={"Content-Type": f"application/sparql-{operation}",
                      "Accept": "application/sparql-results+json", "Connection": "close"})
    with opener.open(request, timeout=180) as response:
        return response.read()


def visible(opener, url, present, missing):
    # A small readiness probe touches one just-inserted and one just-deleted edge.
    # The independent sorted dump subsequently checks every edge.
    query = f"ASK {{ {present.splitlines()[0]} FILTER NOT EXISTS {{ {missing.splitlines()[0]} }} }}"
    if json.loads(post(opener, url, "query", query)).get("boolean") is not True:
        raise AssertionError("acknowledged batch contents differ")


def rotate(opener, query_url, engine, groups, duration):
    update_url = query_url if engine == "triplebit" else query_url.rsplit("/", 1)[0] + "/update"
    post(opener, update_url, "update", f"DELETE DATA {{ {groups[0]} }}")
    current = 0
    samples = []
    begin = time.perf_counter_ns()
    while len(samples) < 2 or (time.perf_counter_ns() - begin) < duration * 1_000_000_000:
        nxt = (current + 1) % len(groups)
        update = f"DELETE DATA {{ {groups[nxt]} }}; INSERT DATA {{ {groups[current]} }}"
        start = time.perf_counter_ns()
        post(opener, update_url, "update", update)
        samples.append(time.perf_counter_ns() - start)
        current = nxt
    elapsed = time.perf_counter_ns() - begin
    visible(opener, query_url, groups[(current - 1) % len(groups)], groups[current])
    return current, {"wall_ns": elapsed, "transaction_ns": samples, "transactions": len(samples)}


def sorted_digest(path, work, expected_header=None):
    # GNU sort preserves multiplicities. A separate digest of every sorted record
    # avoids holding millions of strings in memory.
    with path.open("rb", buffering=0) as records:
        if expected_header and records.readline().rstrip(b"\r\n") != expected_header:
            raise ValueError("unexpected SELECT projection in recovery dump")
        with subprocess.Popen(["sort", "-S", "128M", "-T", work], stdin=records, stdout=subprocess.PIPE,
                              env={**os.environ, "LC_ALL": "C"}) as sort:
            digest = hashlib.sha256()
            count = 0
            for chunk in iter(lambda: sort.stdout.read(1024 * 1024), b""):
                count += chunk.count(b"\n")
                digest.update(chunk)
            if sort.wait():
                raise RuntimeError("sorting recovery dump failed")
    return {"rows": count, "sorted_tsv_sha256": digest.hexdigest()}


def compare_recovery(source, missing, engine, db, work, cli, jena_bin, oxigraph):
    reference = work / "reference.tsv"
    omitted = {line.encode() for line in missing.splitlines()}
    with source.open("rb") as nt, reference.open("xb") as rows:
        for line in nt:
            line = line.rstrip(b"\n")
            if line not in omitted:
                rows.write(b"\t".join(line.removesuffix(b" .").split(b" ")) + b"\n")
    want = sorted_digest(reference, work)
    reference.unlink()
    rq = work / "all.rq"
    rq.write_text("SELECT ?s ?p ?o WHERE { ?s ?p ?o }")
    command = {"triplebit": [cli, "query", db, rq, "--memory-mib", "64"],
               "jena": [jena_bin / "tdb2.tdbquery", "--loc", db, "--query", rq, "--results=TSV"],
               "oxigraph": [oxigraph, "query", "--location", db, "--query-file", rq, "--results-format", "tsv"]}[engine]
    actual = work / "recovered.tsv"
    with actual.open("xb") as rows:
        subprocess.run(command, stdout=rows, check=True)
    got = sorted_digest(actual, work, None if engine == "triplebit" else b"?s\t?p\t?o")
    if got != want:
        raise AssertionError(f"{engine} recovered graph differs: {got} vs {want}")
    return {"expected": want, "observed": got}


def exercise(engine, original_db, source, executable, cli, jena_bin, oxigraph, groups, work, duration):
    db = work / original_db.name
    if original_db.is_dir():
        shutil.copytree(original_db, db)
    else:
        shutil.copy2(original_db, db)
    opener = build_opener(ProxyHandler({}))
    with server(engine, db, executable, opener, writable=True) as url:
        current, data = rotate(opener, url, engine, groups, duration)
    started = time.perf_counter_ns()
    with server(engine, db, executable, opener) as url:
        visible(opener, url, groups[(current - 1) % len(groups)], groups[current])
        data["restart_to_verified_read_ns"] = time.perf_counter_ns() - started
    data["absent_batch"] = current
    data["recovery"] = compare_recovery(source, groups[current], engine, db, work, cli, jena_bin, oxigraph)
    return data


def benchmark(directory, cli, jena_bin, fuseki, oxigraph):
    manifest = verified_manifest(directory)
    source = directory / "graph.nt"
    with source.open() as nt:
        groups = ["".join(islice(nt, BATCH)) for _ in range(GROUPS)]
    if any(len(g.splitlines()) != BATCH for g in groups):
        raise ValueError("insufficient real edges")
    report = {"scale": manifest["scale"], "nt_sha256": manifest["nt_sha256"], "batch_size": BATCH,
              "batches": GROUPS, "minimum_seconds": DURATION, "engines": {}}
    for engine, db, exe in [("triplebit", "snapshot.tb", cli), ("jena", "tdb2", fuseki),
                            ("oxigraph", "oxigraph", oxigraph)]:
        with TemporaryDirectory(dir=directory) as tmp:
            data = exercise(engine, directory/db, source, exe, cli, jena_bin, oxigraph, groups, Path(tmp), DURATION)
        if data["recovery"]["observed"]["rows"] != manifest["scale"] - BATCH:
            raise AssertionError("wrong recovered scale")
        seconds = data["wall_ns"] / 1e9
        data["inserted_per_second"] = data["deleted_per_second"] = data["transactions"] * BATCH / seconds
        report["engines"][engine] = data
        print(engine, data["transactions"], data["inserted_per_second"], data["restart_to_verified_read_ns"], flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("directory", "cli", "jena_bin", "fuseki", "oxigraph"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    report = benchmark(*(p.resolve() for p in vars(args).values()))
    with (args.directory / "mutations.json").open("x") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
