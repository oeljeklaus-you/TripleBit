"""One opt-in 10M *initial* checkpoint qualification of the exact old grid.
Reuse the original immutable harness setup, guard, generation, load, mirror,
receipt-policy and sorted exact export. No sustained mixed phase or retries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Thread
from time import monotonic

import original_sustained_grid_pilot as old

PUBLIC = "af6e73f439987f228bf28b62dddde675dfff338b"
BUILT = "97ea72ab8c01d52d49df7628783e9dbb0d78cee8"
TREE = "6d7fa9ecbdeddfe28677bfd26b63d051eab7783c"
NATIVE_SHA = "e53ed49be0125ff4ec1da4887b16725905ccb08831dbc733fe7d721dfcf9172b"
BASE_SHA = "ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e"
HARNESS_BLOB = "053048ad7260ecfc40b6546c677a3c8c5937e3b8"
ROWS = 10_000_000


def manifest(db):
    # Only this disposable synthetic catalog. Hash in bounded chunks.
    return {str(p.relative_to(db)): (p.stat().st_size, old.digest(p))
            for p in db.rglob("*") if p.is_file()}


class InitialOnly(old.Trial):
    checkpoint_published = False
    checkpoint_attempted = False
    tmpfs_min = 0

    def monitor_tmpfs(self):
        # Extra conservative host-protection floor. The original workspace
        # logical disk/headroom and child RSS/AS guards all remain enabled.
        # Native anonymous std::tmpfile storage is on this separate tmpfs.
        while not self.stop.is_set() and not self.abort.is_set():
            free = shutil.disk_usage("/tmp").free
            self.tmpfs_min = min(self.tmpfs_min, free)
            if free < old.FREE_MIN:
                self.guard_reason = "additional tmpfs host headroom guard (<2GiB)"
                self.abort.set()
                self.record("guard_stop", phase=self.phase, reason=self.guard_reason,
                            tmpfs_free=free)
                with self.process_lock:
                    for child in self.processes:
                        self.kill_owned(child)
                return
            self.stop.wait(.2)

    def cli(self, *argv, **kwargs):
        if argv[0] != "dataset-checkpoint":
            return super().cli(*argv, **kwargs)
        assert not self.checkpoint_attempted, "no retry"
        self.checkpoint_attempted = True
        assert self.base.stat().st_size == 630_000_000
        assert old.digest(self.base) == BASE_SHA
        assert tuple(argv[2:]) == ("--memory-mib", "64", "--timeout-ms", "120000")
        assert kwargs == {"timeout": 140, "cap": old.SETUP_AS}
        before = self.catalog()
        before_manifest = manifest(self.db)
        assert "HEAD" in before_manifest
        self.record("checkpoint_before", version=before, files=len(before_manifest),
                    source_sha256=BASE_SHA, source_bytes=self.base.stat().st_size)
        phase_start = monotonic()
        try:
            result = super().cli(*argv, "--timing", **kwargs)
        except BaseException:
            # Trial.run already waited/terminated its child. Inspect only
            # the private catalog. Never submit another checkpoint.
            after_manifest = manifest(self.db)
            self.record("checkpoint_refusal_state",
                        head_equal=after_manifest.get("HEAD") == before_manifest.get("HEAD"),
                        exact_catalog_bytes_unchanged=after_manifest == before_manifest,
                        removed=sorted(set(before_manifest)-set(after_manifest)),
                        added=sorted(set(after_manifest)-set(before_manifest)),
                        changed=sorted(p for p in set(before_manifest)&set(after_manifest)
                                       if before_manifest[p] != after_manifest[p]),
                        elapsed_s=monotonic()-phase_start)
            raise
        timing = json.loads(result)
        self.checkpoint_published = True
        after = self.catalog()
        assert after != before and timing["compacted_graphs"] == 1
        self.record("checkpoint_published", from_version=before, to_version=after,
                    timing=timing, elapsed_s=monotonic()-phase_start)
        return result

    def execute_initial(self):
        sampler = Thread(target=self.monitor, daemon=True)
        self.tmpfs_min = shutil.disk_usage("/tmp").free
        tmpfs_sampler = Thread(target=self.monitor_tmpfs, daemon=True)
        sampler.start()
        tmpfs_sampler.start()
        try:
            # Exact original initialization including sorted full export.
            initial = self.initialize()
            self.phase = "verify"
            proof = json.loads(self.cli("dataset-verify", self.db, "--expect-version", initial, timeout=160))
            assert proof["version"] == initial
            self.record("initial_verify", version=initial, proof=proof)
            self.record("summary", outcome="initial_checkpoint_and_exact_export_passed",
                        checkpoint_published=self.checkpoint_published, mixed_executed=False,
                        peak_child_tree_rss=self.rss_peak, phase_peaks=self.phase_peak,
                        private_disk_peak=self.disk_peak, min_free=self.free_min,
                        tmpfs_min_free=self.tmpfs_min, samples=self.samples)
        finally:
            self.stop.set()
            sampler.join(timeout=3)
            tmpfs_sampler.join(timeout=3)
            with self.process_lock:
                for child in self.processes:
                    self.kill_owned(child)
                    child.wait()


def revision(path, expr):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", expr], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--public-repo", required=True, type=Path)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--logs", required=True, type=Path)
    args = parser.parse_args()
    assert revision(args.source, "HEAD") == BUILT
    assert revision(args.source, "HEAD^{tree}") == TREE
    assert revision(args.public_repo, PUBLIC+"^{tree}") == TREE
    assert not subprocess.check_output(["git", "-C", str(args.source), "status", "--porcelain"])
    assert old.digest(args.binary.resolve()) == NATIVE_SHA
    raw = Path(old.__file__).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() == HARNESS_BLOB
    assert old.DISK_CAP == 3 * old.GIB and old.FREE_MIN == 2 * old.GIB
    assert old.SETUP_AS == old.SETUP_RSS == 4 * old.GIB and old.OVERALL_S == 900
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    assert sorted(os.sched_getaffinity(0)) == [0, 1, 2, 3]
    free = shutil.disk_usage(args.scratch).free
    assert free >= old.DISK_CAP + old.FREE_MIN, (free, "original disk precondition insufficient")
    assert os.environ.get("TMPDIR", "/tmp") == "/tmp", "original native scratch location changed"
    tmpfs_free = shutil.disk_usage("/tmp").free
    assert tmpfs_free >= old.FREE_MIN, (tmpfs_free, "additional tmpfs host headroom insufficient")
    args.logs.mkdir(exist_ok=False)
    with args.output.open("x") as out, tempfile.TemporaryDirectory(prefix="tb-grid-initial-gate-", dir=args.scratch) as path:
        work = Path(path)
        trial = InitialOnly(args.binary.resolve(), work, out, args.logs, "4-8", ROWS, old.WRITE_LIMIT)
        trial.record("setup", product_source=PUBLIC, qualified_source=BUILT, native_tree=TREE,
                     native_sha256=NATIVE_SHA, original_harness_git_blob=HARNESS_BLOB,
                     original_harness_sha256=old.digest(Path(old.__file__)),
                     initial_driver_sha256=old.digest(Path(__file__)),
                     rows=ROWS, sustained_writes_planned=0, same_original_fixture=True,
                     client_affinity=sorted(os.sched_getaffinity(0)), native_affinity="4-8",
                     limits=dict(setup_as=old.SETUP_AS, setup_rss=old.SETUP_RSS, cli_as=old.CLI_AS,
                                 disk=old.DISK_CAP, free_min=old.FREE_MIN, overall_s=old.OVERALL_S,
                                 native_checkpoint_timeout_ms=120000, outer_checkpoint_timeout_s=140,
                                 additional_tmpfs_free_min=old.FREE_MIN),
                     initial_free_bytes=free, initial_tmpfs_free_bytes=tmpfs_free, malloc_arena_max=2)
        try:
            trial.execute_initial()
        except BaseException as error:
            trial.record("failed", phase=trial.phase, error=type(error).__name__, detail=str(error)[:500],
                         guard=trial.guard_reason, checkpoint_attempted=trial.checkpoint_attempted,
                         checkpoint_published=trial.checkpoint_published, rss_peak=trial.rss_peak,
                         phase_peaks=trial.phase_peak, disk_peak=trial.disk_peak, free_min=trial.free_min,
                         tmpfs_min_free=trial.tmpfs_min)
            raise
    print("10M initial checkpoint and exact export verified; no sustained workload; private fixture removed", flush=True)


if __name__ == "__main__":
    main()
