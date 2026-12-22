#!/usr/bin/env python3
"""Exercise real backup/restore during a fixed-rate synthetic loopback workload."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_managed_http_mix import (
    EMPTY, HOT, edits, graph_update, ledger_entry, loopback, native, phase, point, read,
)
from benchmark_managed_maintenance import exact_quads, inventory


def rehearse(binary, root, o):
    source = root / "source"
    static = [point(i) for i in range(o.items)]
    native(binary, "dataset-create", source)
    setup = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; "
    setup += graph_update("INSERT", static + edits(o.batch, 0))
    native(binary, "dataset-update", source, "-", data=setup.encode("ascii"))
    native(binary, "dataset-checkpoint", source, "--memory-mib", "64")
    initial_version = inventory(binary, source)
    exact_quads(binary, source, static + edits(o.batch, 0))

    archives = [root / f"archive-{i}" for i in range(2)]
    def backup(archive):
        rec = json.loads(native(binary, "dataset-backup", source, archive, "--with-archive-id",
                                "--timeout-ms", "30000"))
        if rec["status"] != "backed_up" or rec["graphs"] != 3:
            raise AssertionError("a backup failed to publish the expected graph roster")
        return rec

    # Dispatch just before a scheduled write without moving the write slots.
    # The phase records actual overlap separately; dispatch timing alone is not proof.
    rate = o.writes_per_second
    plan = tuple(((math.ceil(o.seconds * fraction * rate - .5) + .5) / rate - .012,
                  f"backup-{i}", lambda path=path: backup(path))
                 for i, (fraction, path) in enumerate(zip((.26, .68), archives)))
    with loopback(binary, source, True, o) as port:
        result = phase(port, o, writable=True, maintenance_plan=plan)
        writes = result["write"]["acknowledged_epochs"]
        if read(port, 0, o.batch) != writes[-1]:
            raise AssertionError("source has not exposed the latest acknowledged commit")
    version = inventory(binary, source)
    verified = json.loads(native(binary, "dataset-verify", source, "--expect-version", version))
    if verified["version"] != version or verified["graphs"] != 3:
        raise AssertionError("reopened source generation did not verify")
    source_rdf = exact_quads(binary, source, static + edits(o.batch, writes[-1]) +
                             [ledger_entry(n) for n in writes])

    cuts = []
    windows = result["maintenance"]
    for archive, window in zip(archives, windows, strict=True):
        proof = window["timing"]
        if proof["source_version"] in (initial_version, version):
            raise AssertionError("backup did not capture an intermediate generation")
        if not window["ended_in_window"] or not window["acknowledged_writes_dispatched_after_cli"]:
            raise AssertionError("backup did not finish while writes continued")
        if not o.smoke and not window["observed_read_and_write_overlap"]:
            raise AssertionError("long drill did not observe successful reads and writes overlapping a backup")
        args = ("--expect-archive-id", proof["archive_id"])
        checked = json.loads(native(binary, "dataset-backup-verify", archive, *args,
                                    "--timeout-ms", "30000"))
        if (checked["status"], checked["archive_id"], checked["graphs"]) != (
                "verified", proof["archive_id"], 3):
            raise AssertionError("verified archive does not match the backup receipt")
        destination = root / ("restored-" + archive.name)
        restored = json.loads(native(binary, "dataset-restore", archive, destination, *args,
                                     "--with-receipt", "--timeout-ms", "30000"))
        if restored["archive_id"] != proof["archive_id"] or restored["restored_version"] != inventory(binary, destination):
            raise AssertionError("restored generation does not match its receipt")
        with loopback(binary, destination, True, o, updates=False) as restarted:
            cut = read(restarted, o.items - 1, o.batch)
        if not (0 < cut < writes[-1] and cut in writes) or (cuts and cut <= cuts[-1]["last_epoch"]):
            raise AssertionError("restored epoch is not a strictly advancing prefix of acknowledged writes")
        prefix = [n for n in writes if n <= cut]
        restored_rdf = exact_quads(binary, destination, static + edits(o.batch, cut) +
                                  [ledger_entry(n) for n in prefix])
        cuts.append(dict(last_epoch=cut, prefix_length=len(prefix), excluded_later_writes=len(writes) - len(prefix),
                         source_version=proof["source_version"], archive_id=proof["archive_id"],
                         restored_version=restored["restored_version"], **restored_rdf))
    if inventory(binary, source) != version:
        raise AssertionError("offline verification changed the source version")
    return dict(source=source_rdf, source_version=version, archives=cuts, mixed=result,
                all_offered_completed=(result["read"]["completed"] == result["read"]["offered"] and
                                       result["write"]["commits"] == result["write"]["offered"]),
                all_backup_overlap_observed=all(w["observed_read_and_write_overlap"] for w in windows))


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("binary", type=Path)
    p.add_argument("--seconds", type=int, default=180)
    p.add_argument("--items", type=int, default=65536)
    p.add_argument("--smoke", action="store_true", help="small correctness case; overlap is not assumed")
    o = p.parse_args()
    if o.smoke:
        o.seconds, o.items = 6, 64
    if not (o.smoke or 120 <= o.seconds <= 600 and 32768 <= o.items <= 500000):
        p.error("a full drill requires 120..600 seconds and 32768..500000 static points")
    o.readers, o.workers, o.queue, o.batch = 3, 4, 16, 8
    o.reads_per_client_second, o.writes_per_second = 4, 2
    binary = o.binary.resolve(strict=True)
    with TemporaryDirectory(prefix="triplebit-managed-online-backup-") as directory:
        result = rehearse(binary, Path(directory), o)
    print(json.dumps(dict(format="triplebit-managed-online-backup-v1", smoke=o.smoke,
                          seconds=o.seconds, items=o.items, batch=o.batch,
                          binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), **result), sort_keys=True))


if __name__ == "__main__":
    main()
