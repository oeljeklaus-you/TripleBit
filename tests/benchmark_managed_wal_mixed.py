#!/usr/bin/env python3
"""Opposite-order, equal-completion loopback comparison at a fixed starting WAL depth."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory

from benchmark_managed_http_mix import (
    EMPTY, HOT, ROOT, edits, graph_update, http, ledger_entry, loopback, native, phase, point, read,
)
from benchmark_managed_maintenance import exact_quads, inventory


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(db):
    return {f.relative_to(db).as_posix(): [f.stat().st_mode & 0o777, sha(f)]
            for f in sorted(db.rglob("*")) if f.is_file()}


def wal_segments(binary, db):
    return json.loads(native(binary, "dataset-health", db))["wal_segments"]


def make_seed(binary, db, points, options):
    native(binary, "dataset-create", db)
    query = (f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; " +
             graph_update("INSERT", points + edits(options.batch, 0)))
    native(binary, "dataset-update", db, "-", data=query.encode("ascii"))
    native(binary, "dataset-checkpoint", db, "--memory-mib", "64")
    if wal_segments(binary, db) != 0:
        raise AssertionError("bootstrap was not compacted")
    with loopback(binary, db, True, options) as port:
        for i in range(options.depth):
            previous, next_epoch = (10001, 0) if i % 2 else (0, 10001)
            query = (graph_update("DELETE", edits(options.batch, previous)) + ";\n" +
                     graph_update("INSERT", edits(options.batch, next_epoch)))
            http(port, "update", query)


def exercise(binary, db, points, options):
    batch = options.batch
    before = exact_quads(binary, db, points + edits(batch, 0))
    before.update(version=inventory(binary, db), wal_segments=wal_segments(binary, db))
    if before["wal_segments"] != options.depth:
        raise AssertionError("unexpected starting WAL depth")
    with loopback(binary, db, True, options) as port:
        if read(port, 0, batch, named_read=True) != 0:
            raise AssertionError("committed seed epoch not visible")
        # Empty maintenance plan still enables receipt tracking. No checkpoint
        # or failure injection during these measured windows.
        mixed = phase(port, options, writable=True, maintenance_plan=())
        writes = mixed["write"]
        epochs = writes["acknowledged_epochs"]
        last = writes["last_acknowledged_epoch"]
        if len(epochs) != writes["commits"] or epochs[-1] != last:
            raise AssertionError("receipt ledger does not match acknowledgments")
        if read(port, 11, batch, named_read=True) != last:
            raise AssertionError("last acknowledged write not visible before reopen")
    version = inventory(binary, db)
    check = json.loads(native(binary, "dataset-verify", db, "--expect-version", version))
    if version == before["version"] or check != {
        "graphs": 3, "scope": "dataset", "status": "verified", "version": version,
    }:
        raise AssertionError("reopened catalog did not verify")
    with loopback(binary, db, True, options, updates=False) as port:
        if read(port, options.items - 1, batch, named_read=True) != last:
            raise AssertionError("last acknowledged write not visible after reopen")
    recovered = exact_quads(binary, db, points + edits(batch, last) + [ledger_entry(i) for i in epochs])
    recovered["wal_segments"] = wal_segments(binary, db)
    if recovered["wal_segments"] != options.depth + len(epochs) or inventory(binary, db) != version:
        raise AssertionError("verification changed the catalog or WAL depth differs from the ledger")
    return {"before": before, "mixed": mixed, "recovered": recovered}


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("baseline", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--smoke", action="store_true", help="short correctness check; no performance evidence")
    options = cli.parse_args()
    options.items, options.depth, options.seconds = (64, 8, 4) if options.smoke else (16384, 512, 120)
    options.readers, options.workers, options.queue, options.batch = 3, 4, 16, 8
    options.reads_per_client_second, options.writes_per_second = (1 if options.smoke else 2), 1
    options.named_read = True
    sys.path.insert(0, str(ROOT / "python"))
    bins = {k: v.resolve(strict=True) for k, v in
            (("base", options.baseline), ("buffered", options.candidate))}
    orders = [["base", "buffered"]]
    if not options.smoke:
        orders.append(["buffered", "base"])
    points = [point(i) for i in range(options.items)]
    reads = options.readers * options.reads_per_client_second * options.seconds
    writes = options.writes_per_second * options.seconds
    with TemporaryDirectory(prefix="triplebit-wal-mixed-") as scratch:
        root = Path(scratch)
        seed = root / "seed"
        make_seed(bins["base"], seed, points, options)
        start = manifest(seed)
        for index, order in enumerate(orders):
            profiles = {}
            for key in order:
                db = root / f"{index}-{key}"
                copytree(seed, db)
                if manifest(db) != start:
                    raise AssertionError("starting files diverge")
                profiles[key] = exercise(bins[key], db, points, options)
            base, candidate = profiles["base"], profiles["buffered"]
            if base["before"] != candidate["before"] or manifest(seed) != start:
                raise AssertionError("shared starting state changed")
            full = all(p["mixed"]["read"]["offered"] == p["mixed"]["read"]["completed"] == reads
                       and p["mixed"]["write"]["offered"] == p["mixed"]["write"]["commits"] == writes
                       and p["mixed"]["write"]["acknowledged_epochs"] == list(range(1, writes + 1))
                       for p in profiles.values())
            same_reopened = base["recovered"] == candidate["recovered"]
            report = dict(format="triplebit-managed-wal-mixed-v1", smoke=options.smoke, order=order,
                          topology="one named graph; bounded persistent writes; no checkpoint",
                          host=platform.system(), seconds=options.seconds, depth=options.depth,
                          starting_byte_manifest=start, static_points=options.items,
                          binary_sha256={k: sha(v) for k, v in bins.items()},
                          all_offered_completed=full, same_reopened=same_reopened,
                          matched_load=full and same_reopened, profiles=profiles)
            print(json.dumps(report, sort_keys=True), flush=True)
            if options.smoke:
                if not report["matched_load"]:
                    raise AssertionError("short managed WAL fixed-load check did not match")
                print("Managed WAL mixed-load smoke verified fixed requests, receipts and exact reopened RDF")


if __name__ == "__main__":
    main()
