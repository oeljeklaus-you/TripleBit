#!/usr/bin/env python3
"""Opt-in long loopback maintenance/recovery drill; writes only to disposable catalogs."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import platform
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory

from benchmark_managed_http_mix import (
    EMPTY, HOT, ROOT, digest_quads, edits, graph_update, ledger_entry, loopback, native, phase, point, read,
)

GUARD = "triplebit synthetic maintenance fixture v1\n"
INTERRUPTED = "Checkpoint reached synced catalog before publication\n"


def inventory(binary, dataset):
    view = json.loads(native(binary, "dataset-list", dataset, "--json"))
    if set(view["graphs"]) != {None, HOT[1:-1], EMPTY[1:-1]} or view["next_offset"] is not None:
        raise AssertionError("managed graph roster changed")
    return view["version"]


def exact_quads(binary, dataset, rows):
    observed = sorted(native(binary, "dataset-export", dataset, "nquads").decode().splitlines())
    wanted = sorted(f"{triple} {HOT} ." for triple in rows)
    if observed != wanted:
        raise AssertionError("recovered RDF differs from static points, last epoch and durable receipts")
    return {"quads": len(observed), "sorted_rdf_sha256": digest_quads(observed)}


def checkpoint_event(binary, db, yield_to_writes):
    if not yield_to_writes:
        actual = json.loads(native(binary, "dataset-checkpoint", db, "--memory-mib", "64", "--timing"))
    else:
        proc = subprocess.run(
            [binary, "dataset-checkpoint", db, "--memory-mib", "64", "--timing", "--yield-to-writes"],
            capture_output=True, timeout=45)
        if proc.returncode not in (0, 75):
            raise RuntimeError(f"yielding checkpoint failed: {proc.returncode}, {proc.stderr!r}")
        actual = json.loads(proc.stdout)
        if type(actual.get("deferred")) is not bool or actual["deferred"] != (proc.returncode == 75):
            raise AssertionError("checkpoint deferral report does not match the exit status")
        if actual["deferred"]:
            if actual["compacted_graphs"] != 0 or any(a["locked_rebuild"] for a in actual["attempts"]):
                raise AssertionError("deferred checkpoint reported publication or a locked rebuild")
            return actual
    if actual["compacted_graphs"] != 1:
        raise AssertionError("checkpoint must compact exactly the written graph")
    return actual


def check_yield_probe(binary, root):
    import fcntl

    db = root / "yield-admission-probe"
    native(binary, "dataset-create", db)
    native(binary, "dataset-update", db, "-", data=b"INSERT DATA { <urn:p> <urn:has> <urn:o> }")
    original = (db / "HEAD").read_bytes()
    with (db / "WRITERS").open("rb") as gate:
        fcntl.flock(gate, fcntl.LOCK_SH)
        deferred = checkpoint_event(binary, db, True)
        if not deferred["deferred"] or (db / "HEAD").read_bytes() != original:
            raise AssertionError("report must distinguish an actual unpublished deferral")
    published = checkpoint_event(binary, db, True)
    if published["deferred"] or (db / "HEAD").read_bytes() == original:
        raise AssertionError("released admission must permit publication")
    return {"deferred_while_busy": True, "published_when_released": True}


def run_profile(binary, helper, root, name, options):
    db = root / name
    points = [point(i) for i in range(options.items)]
    native(binary, "dataset-create", db)
    initial = f"CREATE GRAPH {HOT}; CREATE GRAPH {EMPTY}; "
    initial += graph_update("INSERT", points + edits(options.batch, 0))
    native(binary, "dataset-update", db, "-", data=initial.encode("ascii"))
    native(binary, "dataset-checkpoint", db, "--memory-mib", "64")
    start = inventory(binary, db)
    before = exact_quads(binary, db, points + edits(options.batch, 0))
    before["wal_segments"] = json.loads(native(binary, "dataset-health", db))["wal_segments"]
    if before["wal_segments"]:
        raise AssertionError("fixture must begin with no WAL")

    def checkpoint():
        return checkpoint_event(binary, db, options.yield_checkpoints)

    def interrupt():
        child = subprocess.run([helper, "--interrupt-maintenance-fixture", db], capture_output=True,
                               check=False, text=True, timeout=45)
        if child.returncode != -signal.SIGKILL or child.stdout != INTERRUPTED or child.stderr:
            raise RuntimeError(f"checkpoint interruption not proven: {child.returncode}, "
                               f"{child.stdout!r}, {child.stderr!r}")
        return {"stage": "staged_and_synced_before_catalog_publication", "signal": "SIGKILL"}

    plan = ()
    if name == "maintenance":
        # Start near an offered write without waiting for that write or changing
        # the open-loop rate. Actual overlap is measured, never assumed.
        rate = options.writes_per_second
        offsets = [(math.ceil(fraction * options.seconds * rate - .5) + .5) / rate - min(.012, .125 / rate)
                   for fraction in (.25, .54, .78)]
        plan = ((offsets[0], "checkpoint", checkpoint),
                (offsets[1], "checkpoint", checkpoint), (offsets[2], "interrupted", interrupt))
    with loopback(binary, db, True, options) as port:
        if read(port, 0, options.batch) != 0:
            raise AssertionError("start did not expose epoch zero")
        result = phase(port, options, writable=True, maintenance_plan=plan)
        ledger = result["write"]["acknowledged_epochs"]
        if len(ledger) != result["write"]["commits"] or ledger[-1] != result["write"]["last_acknowledged_epoch"]:
            raise AssertionError("acknowledged writes do not match the ordered receipt ledger")
        if read(port, 0, options.batch) != ledger[-1]:
            raise AssertionError("latest acknowledged write is not visible before reopen")
    if any(not step["ended_in_window"] or not step["acknowledged_writes_dispatched_after_cli"]
           for step in result["maintenance"]):
        raise AssertionError("maintenance did not end before subsequent acknowledged writes")
    reopened = inventory(binary, db)
    if reopened == start:
        raise AssertionError("catalog did not advance")
    check = json.loads(native(binary, "dataset-verify", db, "--expect-version", reopened))
    if check != {"graphs": 3, "scope": "dataset", "status": "verified", "version": reopened}:
        raise AssertionError("whole recovered dataset did not verify")
    with loopback(binary, db, True, options, updates=False) as restarted:
        if read(restarted, options.items - 1, options.batch) != ledger[-1]:
            raise AssertionError("read-only reopen lost the last commit")
    expected = points + edits(options.batch, ledger[-1]) + [ledger_entry(epoch) for epoch in ledger]
    recovered = exact_quads(binary, db, expected)
    recovered["wal_segments"] = json.loads(native(binary, "dataset-health", db))["wal_segments"]
    if inventory(binary, db) != reopened:
        raise AssertionError("the verification changed the catalog")
    return {"start": before, "recovered": recovered, "mixed": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("binary", type=Path)
    parser.add_argument("recovery_helper", type=Path)
    parser.add_argument("--seconds", type=int, default=120, help="seconds per mixed phase (120–600)")
    parser.add_argument("--items", type=int, default=65536)
    parser.add_argument("--reads-per-client-second", type=int, default=12)
    parser.add_argument("--writes-per-second", type=int, default=8)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--yield-checkpoints", action="store_true",
                        help="let scheduled full checkpoints defer; the interrupted control stays unchanged")
    parser.add_argument("--smoke", action="store_true", help="short correctness only, not latency evidence")
    options = parser.parse_args()
    options.batch, options.readers, options.workers, options.queue = 8, 3, 4, 16
    if options.smoke:
        options.seconds, options.items = 6, 64
    if (not options.smoke and not 120 <= options.seconds <= 600) or not 64 <= options.items <= 65536:
        parser.error("benchmark requires 120..600 seconds and 64..65536 points")
    if not 2 <= options.writes_per_second <= 32 or not 4 <= options.reads_per_client_second <= 60:
        parser.error("use 2..32 writes/s and 4..60 reads/s/client")
    binary, helper = (x.resolve(strict=True) for x in (options.binary, options.recovery_helper))
    sys.path.insert(0, str(ROOT / "python"))
    order = ("maintenance", "control") if options.reverse else ("control", "maintenance")
    with TemporaryDirectory(prefix="triplebit-managed-maintenance-") as directory:
        root = Path(directory).resolve(strict=True)
        (root / "fixture-owner").write_text(GUARD, encoding="ascii")
        if options.smoke:
            foreign = root / "not-maintenance"
            foreign.mkdir()
            denied = subprocess.run([helper, "--interrupt-maintenance-fixture", foreign],
                                    capture_output=True, text=True, timeout=5)
            if (denied.returncode != 1 or denied.stdout or list(foreign.iterdir()) or
                    "requires an isolated maintenance fixture" not in denied.stderr):
                raise AssertionError("test-only interruption must refuse unrelated databases")
        probe = check_yield_probe(binary, root) if options.smoke and options.yield_checkpoints else None
        profiles = {name: run_profile(binary, helper, root, name, options) for name in order}
    base, maintenance = profiles["control"], profiles["maintenance"]
    mixed_a, mixed_b = base["mixed"], maintenance["mixed"]
    windows = mixed_b["maintenance"]
    if base["start"] != maintenance["start"] or len(windows) != 3:
        raise AssertionError("fixture starts or exact maintenance events differ from plan")
    same_offered = all(mixed_a[k]["offered"] == mixed_b[k]["offered"] for k in ("read", "write"))
    if not same_offered:
        raise AssertionError("mixed windows did not offer the same traffic")
    no_losses = all(w["read"]["offered"] == w["read"]["completed"] and
                    w["write"]["offered"] == w["write"]["commits"] for w in (mixed_a, mixed_b))
    same_receipts = mixed_a["write"]["acknowledged_epochs"] == mixed_b["write"]["acknowledged_epochs"]
    covered = all(w["observed_read_and_write_overlap"] for w in windows)
    completed = [w for w in windows if w["kind"] == "checkpoint"]
    deferred_count = sum(w["timing"].get("deferred", False) for w in completed)
    all_checkpoints_published = deferred_count == 0
    same_rdf = base["recovered"]["sorted_rdf_sha256"] == maintenance["recovered"]["sorted_rdf_sha256"]
    # WAL depth is expected to differ: changed maintenance is the comparison.
    report = dict(format="triplebit-managed-maintenance-v1", smoke=options.smoke, profile_order=order,
                  scope="isolated_single_host_synthetic_loopback", seconds_per_window=options.seconds,
                  static_points=options.items, write_mode="bounded_managed_data",
                  workers=options.workers, readers=options.readers, batch=options.batch,
                  checkpoint_policy="yield_to_writes" if options.yield_checkpoints else "ensure_progress",
                  published_checkpoints=len(completed) - deferred_count,
                  deferred_checkpoints=deferred_count, yield_admission_probe=probe,
                  platform=platform.platform(), hash_algorithm="sha256_sorted_nquads",
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),
                  compared=dict(same_offered=same_offered, all_offered_completed=no_losses,
                                same_durable_receipts=same_receipts, same_reopened_rdf=same_rdf,
                                all_maintenance_overlap_observed=covered,
                                all_scheduled_checkpoints_published=all_checkpoints_published,
                                matched_load=no_losses and same_receipts and same_rdf and covered,
                                comparable_published_checkpoint_windows=(
                                    no_losses and same_receipts and same_rdf and covered and all_checkpoints_published)),
                  profiles=profiles)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
