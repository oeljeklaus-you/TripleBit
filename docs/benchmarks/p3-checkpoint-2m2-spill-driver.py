"""One guarded 2.2M same-grid spill phase diagnostic (not a 10M retry).
Reuse exact prior initial-only harness monitor, caps, fixture and full export.
Only the native checkpoint call uses the private trace observer driver.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import monotonic

# The exact prior guarded helper is supplied alongside this diagnostic.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tb-10m-initial-gate"))
import original_sustained_grid_pilot as old
from initial_gate import InitialOnly, manifest

ROWS = 2_200_000
HARNESS_SHA = "826e4187bd1b344de62a95dc92ee7c278a32a5c09f6cf2975630b769a7681784"
INITIAL_DRIVER_SHA = "c8cc267301e58246e8afb02fc394abe5f677505dcd75e99efa3b8237858a81de"


class SpillProfile(InitialOnly):
    def __init__(self, *args, checkpoint_driver, **kw):
        super().__init__(*args, **kw)
        self.checkpoint_driver = checkpoint_driver

    def cli(self, *argv, **kwargs):
        if argv[0] != "dataset-checkpoint":
            return old.Trial.cli(self, *argv, **kwargs)
        assert not self.checkpoint_attempted, "no retry"
        self.checkpoint_attempted = True
        assert self.base.stat().st_size == ROWS * 63
        assert tuple(argv[2:]) == ("--memory-mib", "64", "--timeout-ms", "120000")
        assert kwargs == {"timeout": 140, "cap": old.SETUP_AS}
        before = self.catalog()
        before_manifest = manifest(self.db)
        assert "HEAD" in before_manifest
        self.record("checkpoint_before", version=before, files=len(before_manifest),
                    source_sha256=old.digest(self.base), source_bytes=self.base.stat().st_size)
        start = monotonic()
        try:
            result = self.run([self.checkpoint_driver, "dataset-checkpoint", self.db], **kwargs)
        except BaseException:
            after_manifest = manifest(self.db)
            self.record("checkpoint_refusal_state",
                        head_equal=after_manifest.get("HEAD") == before_manifest.get("HEAD"),
                        exact_catalog_bytes_unchanged=before_manifest == after_manifest,
                        elapsed_s=monotonic()-start)
            raise
        timing = json.loads(result)
        self.checkpoint_published = True
        after = self.catalog()
        assert timing["outcome"] == "completed" and timing["compacted_graphs"] == 1 and before != after
        assert not timing["deferred"] and sum(timing["phase_wall_ns"].values()) <= timing["partial_wall_ns"]
        self.record("checkpoint_published", from_version=before, to_version=after,
                    timing=timing, elapsed_s=monotonic()-start)
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--source-revision", required=True)
    p.add_argument("--public-repo", required=True, type=Path)
    p.add_argument("--public-revision", required=True)
    p.add_argument("--native-sha", required=True)
    p.add_argument("--binary", required=True, type=Path)
    p.add_argument("--checkpoint-driver", required=True, type=Path)
    p.add_argument("--driver-sha", required=True)
    p.add_argument("--scratch", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--logs", required=True, type=Path)
    a = p.parse_args()
    revision = subprocess.check_output(["git", "-C", str(a.source), "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "-C", str(a.source), "rev-parse", "HEAD^{tree}"], text=True).strip()
    assert revision == a.source_revision
    public_tree = subprocess.check_output(["git", "-C", str(a.public_repo), "rev-parse",
                                         a.public_revision+"^{tree}"], text=True).strip()
    assert public_tree == tree
    assert not subprocess.check_output(["git", "-C", str(a.source), "status", "--porcelain"])
    assert old.digest(a.binary.resolve()) == a.native_sha
    assert old.digest(a.checkpoint_driver.resolve()) == a.driver_sha
    assert old.digest(Path(old.__file__)) == HARNESS_SHA
    assert old.digest(Path(sys.modules["initial_gate"].__file__)) == INITIAL_DRIVER_SHA
    assert old.DISK_CAP == 3*old.GIB and old.FREE_MIN == 2*old.GIB
    assert old.SETUP_AS == old.SETUP_RSS == 4*old.GIB and old.OVERALL_S == 900
    assert sorted(os.sched_getaffinity(0)) == [0,1,2,3]
    assert os.confstr("CS_GNU_LIBC_VERSION").startswith("glibc ")
    assert os.environ.get("TMPDIR", "/tmp") == "/tmp"
    free=shutil.disk_usage(a.scratch).free
    tmpfs_free=shutil.disk_usage("/tmp").free
    assert free >= old.DISK_CAP+old.FREE_MIN and tmpfs_free >= old.FREE_MIN,(free,tmpfs_free)
    a.logs.mkdir(exist_ok=False)
    with a.output.open("x") as out, tempfile.TemporaryDirectory(prefix="tb-grid-2m2-spill-",dir=a.scratch) as path:
        trial=SpillProfile(a.binary.resolve(), Path(path), out, a.logs, "4-8", ROWS,
                           old.WRITE_LIMIT, checkpoint_driver=a.checkpoint_driver.resolve())
        trial.record("setup", source=revision, public_source=a.public_revision, tree=tree,
                     native_sha=a.native_sha, private_checkpoint_driver_sha=a.driver_sha,
                     profile_driver_sha=old.digest(Path(__file__)), original_harness_sha=HARNESS_SHA,
                     initial_driver_sha=INITIAL_DRIVER_SHA, rows=ROWS, sustained_writes_planned=0,
                     limits=dict(setup_as=old.SETUP_AS, setup_rss=old.SETUP_RSS, cli_as=old.CLI_AS,
                                 disk=old.DISK_CAP, free_min=old.FREE_MIN, overall_s=old.OVERALL_S,
                                 native_timeout_ms=120000, outer_checkpoint_timeout_s=140,
                                 additional_tmpfs_free_min=old.FREE_MIN),
                     initial_free_bytes=free, initial_tmpfs_free_bytes=tmpfs_free,
                     client_affinity=sorted(os.sched_getaffinity(0)), native_affinity="4-8", malloc_arena_max=2)
        try: trial.execute_initial()
        except BaseException as exc:
            trial.record("failed", phase=trial.phase, error=type(exc).__name__, detail=str(exc)[:500],
                         guard=trial.guard_reason, checkpoint_attempted=trial.checkpoint_attempted,
                         checkpoint_published=trial.checkpoint_published, rss_peak=trial.rss_peak,
                         disk_peak=trial.disk_peak, free_min=trial.free_min, tmpfs_min_free=trial.tmpfs_min)
            raise
    print("2.2M same-shape initial checkpoint diagnostic and exact initial export done; no sustained phase")


if __name__ == "__main__":
    main()
