"""Same exact fenced fixture, old/new eager export, 0 and 63 WAL segments."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

def call(binary, *args, capture=True):
    return subprocess.run([binary, *args], check=True,
                          stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          timeout=300).stdout

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("fixture_driver", type=Path)
    parser.add_argument("seed_root", type=Path)
    parser.add_argument("--scratch", type=Path)
    args = parser.parse_args()
    old, new, driver = (p.resolve() for p in (args.baseline, args.candidate, args.fixture_driver))
    for points in (65536, 1000000):
        seed = (args.seed_root / f"seed-{points}").resolve()
        with TemporaryDirectory(prefix="eager-wal-export-", dir=args.scratch) as tmp:
            wal = Path(tmp) / "wal"
            # The driver independently confirms every receipt and disk RDF
            # before we read this same immutable fixture with both binaries.
            call(driver, "run", seed, wal, str(points), "63", "64", capture=False)
            for depth, fixture, epoch in ((0, seed, 0), (63, wal, 63)):
                health = json.loads(call(old, "dataset-health", fixture))
                assert health["wal_segments"] == depth
                expected = sorted(
                    [f"<urn:p:{i}> <urn:pred> <urn:v:{i}> ." for i in range(points)] +
                    [f"<urn:e:{i}> <urn:pred> <urn:epoch:{epoch}> ." for i in range(16)])
                version = json.loads(call(old, "dataset-list", fixture, "--json"))["version"]
                for trial, order in enumerate(((old, new), (new, old))):
                    for binary in order:
                        start = perf_counter_ns()
                        raw = call(binary, "dataset-export", fixture, "nquads",
                                   "--expect-version", version)
                        elapsed = perf_counter_ns() - start
                        observed = sorted(raw.decode().splitlines())
                        assert observed == expected, "different exact RDF"
                        digest = hashlib.sha256("\n".join(observed).encode()).hexdigest()
                        print(json.dumps({"points":points, "depth":depth, "trial":trial,
                            "mode":"candidate" if binary == new else "baseline",
                            "elapsed_ns":elapsed, "quads":len(observed), "digest":digest}), flush=True)
                assert json.loads(call(old, "dataset-list", fixture, "--json"))["version"] == version
if __name__ == "__main__":
    main()
