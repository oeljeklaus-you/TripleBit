"""Measure reads during Fuseki TDB2 compaction and a live Oxigraph RocksDB checkpoint."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, Request, build_opener

from s3_checkpoint import overlapping_reads, point_read, sample_deletions
from s3_http_reads import server
from s3_imports import verified_manifest
from s3_mutations import post


def compact(root):
    # Wait for the asynchronous compaction result. The initial POST only queues it.
    opener = build_opener(ProxyHandler({}))
    request = Request(root + "/$/compact/patents", data=b"", method="POST")
    with opener.open(request, timeout=60) as response:
        task_id = json.load(response)["taskId"]
    end = time.monotonic() + 1200
    while time.monotonic() < end:
        with opener.open(f"{root}/$/tasks/{task_id}", timeout=60) as response:
            task = json.load(response)
        if "finished" in task:
            if task.get("success") is not True:
                raise RuntimeError(f"TDB2 compaction failed: {task}")
            return
        time.sleep(.01)
    raise TimeoutError("TDB2 compaction did not finish")


def jena_run(directory, manifest, work, fuseki):
    db = work / "tdb2"
    shutil.copytree(directory / "tdb2", db)
    change = sample_deletions(directory, manifest, work, 4096)
    case = manifest["cases"]["point"]
    opener = build_opener(ProxyHandler({}))
    with server("jena", db, fuseki, opener, writable=True, compact=True) as url:
        root = url.removesuffix("/patents/query")
        post(opener, root + "/patents/update", "update", f"DELETE DATA {{ {change.read_text()} }}")
        samples = overlapping_reads(lambda: compact(root), lambda: point_read(opener, url, case))
    with server("jena", db, fuseki, opener) as url:
        data = json.loads(post(opener, url, "query", "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"))
        count = int(data["results"]["bindings"][0]["n"]["value"])
        point_read(opener, url, case)
    if count != manifest["scale"] - 4096:
        raise AssertionError("TDB2 reopened count differs")
    return {"operation": "TDB2 compact, request through successful completion poll", "transport": "HTTP",
            "verified_rows": count, **samples}


def oxigraph_run(directory, manifest, work):
    from pyoxigraph import Store

    db = work / "oxigraph"
    shutil.copytree(directory / "oxigraph", db)
    store = Store(str(db))
    change = sample_deletions(directory, manifest, work, 4096)
    store.update(f"DELETE DATA {{ {change.read_text()} }}")
    case = manifest["cases"]["point"]
    target = work / "checkpoint"

    def read(reader):
        if Counter(str(row["o"]) for row in reader.query(case["query"])) != case["bag"]:
            raise ValueError("Oxigraph point result differs")

    samples = overlapping_reads(lambda: store.backup(str(target)), lambda: read(store))
    captured = Store.read_only(str(target))
    count = len(captured)
    if count != manifest["scale"] - 4096:
        raise AssertionError("Oxigraph checkpoint count differs")
    read(captured)
    return {"operation": "live RocksDB checkpoint via Store.backup", "transport": "native",
            "verified_rows": count, **samples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("fuseki_jar", type=Path)
    args = parser.parse_args()
    directory = args.directory.resolve()
    manifest = verified_manifest(directory)
    data = {"scale": manifest["scale"], "nt_sha256": manifest["nt_sha256"], "deleted": 4096,
            "query": manifest["cases"]["point"]["query"], "engines": {}}
    for engine in ("jena", "oxigraph"):
        with TemporaryDirectory(dir=directory) as tmp:
            if engine == "jena":
                result = jena_run(directory, manifest, Path(tmp), args.fuseki_jar.resolve())
            else:
                result = oxigraph_run(directory, manifest, Path(tmp))
            print(engine, result["overlap_samples"], result["read_p99_ns"], flush=True)
            data["engines"][engine] = result
    with (directory / "reference-maintenance.json").open("x") as output:
        json.dump(data, output)
        output.write("\n")
