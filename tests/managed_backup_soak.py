"""Private 1M bounded recorded-write/pinned backup durability qualification.

All child CLI/native/sort commands run under the same 128MiB RLIMIT_AS.
Test creates a fresh private work directory, never mutates original seed,
and removes only its own bulk fixture outputs after exact validation.
"""
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

if len(sys.argv) != 5 or not sys.platform.startswith("linux"):
    raise SystemExit("usage Linux: run_soak.py <triplebit> <native-soak> <1M-seed> <new-work-dir>")
binary, soak, original, work = (Path(arg).resolve() for arg in sys.argv[1:])
if not original.is_dir() or original == work or original in work.parents or work in original.parents:
    raise SystemExit("original and new work directory must be separate")
if any(p.is_symlink() or not p.is_file() for p in original.iterdir()):
    raise SystemExit("seed must be a flat synthetic directory of regular files")
if shutil.disk_usage(work.parent).free < 3 * 1024**3:
    raise SystemExit("less than 3GiB workspace disk headroom: fixture not created")
work.mkdir(mode=0o700)
source = work / "source"
restored = work / "restored"
archive = work / "pinned-archive"
CAP = 128 * 1024**2
expected_seed = "811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d"

def limit():
    resource.setrlimit(resource.RLIMIT_AS, (CAP, CAP))

def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024**2), b""):
            digest.update(data)
    return digest.hexdigest()

def manifest(root):
    return {p.name: sha(p) for p in sorted(root.iterdir()) if p.is_file()}

def lines(file):
    d = hashlib.sha256()
    n = 0
    for row in file:
        assert row.endswith(b"\n"), "truncated export row"
        d.update(row)
        n += 1
    return n, d.hexdigest()

def run(*cmd, timeout=300):
    begin = time.monotonic()
    result = subprocess.run([str(x) for x in cmd], cwd=work, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=timeout,
                            preexec_fn=limit, env={**os.environ, "LC_ALL": "C"})
    print(json.dumps(dict(command=str(cmd[1]), elapsed_s=round(time.monotonic()-begin, 3),
          stdout=result.stdout.decode()[:1024], stderr=result.stderr.decode()[:1024])), flush=True)
    return result.stdout

def verified_version(path):
    return json.loads(run(binary, "dataset-verify", path, "--with-version", "--address-space-mib", 128))["version"]

def export(path, token, tag):
    raw = work / (tag + ".nq")
    ordered = work / (tag + ".sorted.nq")
    run(binary, "dataset-export", path, "nquads", "--expect-version", token,
        "--graph-memory-mib", 32, "--sequential-graphs", "--output", raw)
    run("sort", "-S", "16M", "-T", work, "-o", ordered, raw)
    raw.unlink()
    with ordered.open("rb") as f:
        result = lines(f)
    print("exact export", tag, result, flush=True)
    return ordered, result

def merge_expected(seed_sorted, additions, tag):
    ordered = work / (tag + "-additions.sorted.nq")
    run("sort", "-S", "16M", "-T", work, "-o", ordered, additions)
    proc = subprocess.Popen(["sort", "-m", "-S", "16M", "-T", str(work),
                             str(seed_sorted), str(ordered)], cwd=work,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            preexec_fn=limit, env={**os.environ, "LC_ALL": "C"})
    assert proc.stdout is not None
    result = lines(proc.stdout)
    _, err = proc.communicate(timeout=300)
    assert proc.returncode == 0, err.decode()
    print("exact expected model", tag, result, flush=True)
    ordered.unlink()
    return result

begin = time.monotonic()
before = manifest(original)
shutil.copytree(original, source)
assert manifest(source) == before, "private clone differs from original seed"
seed_version = verified_version(source)
seed_sorted, seed_hash = export(source, seed_version, "seed")
assert seed_hash == (1000002, expected_seed), seed_hash
# Marker is generated only for this fresh clone, after the independently
# known synthetic RDF hash has matched. The native harness refuses unmarked
# directories and any pre-existing copy output.
with (work / ".triplebit-soak-private-fixture").open("x", encoding="ascii") as marker:
    marker.write("triplebit-managed-backup-soak-private-v1\n" + expected_seed + "\n" + seed_version + "\n")
with (work / "native.log").open("wb") as log:
    native_start = time.monotonic()
    completed = subprocess.run([str(soak), str(work)], cwd=work, stdout=log,
                               stderr=subprocess.STDOUT, preexec_fn=limit, timeout=600)
print("native soak", completed.returncode, round(time.monotonic()-native_start, 3), flush=True)
if completed.returncode:
    print((work / "native.log").read_text(errors="replace"), flush=True)
    raise SystemExit(completed.returncode)
initial, restored_version, live_version = (work / "tokens.txt").read_text().splitlines()
assert initial == seed_version
assert verified_version(restored) == restored_version and verified_version(source) == live_version
restored_sorted, restored_hash = export(restored, restored_version, "restored")
live_sorted, live_hash = export(source, live_version, "live-final")
assert restored_hash == merge_expected(seed_sorted, work/"pinned-additions.nq", "pinned")
assert live_hash == merge_expected(seed_sorted, work/"live-additions.nq", "live")
assert restored_hash[0] == 1000082 and live_hash[0] == 1000123
assert manifest(original) == before, "original synthetic seed was modified"
fixture_bytes = sum(p.stat().st_size for p in work.rglob("*") if p.is_file())
assert fixture_bytes < 2500 * 1024**2, fixture_bytes
record = dict(cap_mib=128, source_initial=seed_hash, pinned_restored=restored_hash,
              live_final=live_hash, native_exit=completed.returncode,
              original_unchanged=True, fixture_regular_bytes_before_cleanup=fixture_bytes,
              elapsed_total_s=round(time.monotonic()-begin, 3))
# Only paths previously created by this script/native harness in this
# new work directory. Retain small logs/model/token evidence, not copies.
for folder in (source, restored, archive):
    assert folder.parent == work and folder.is_dir() and not folder.is_symlink()
    shutil.rmtree(folder)
for order in (seed_sorted, restored_sorted, live_sorted):
    assert order.parent == work and order.is_file()
    order.unlink()
assert manifest(original) == before
record["private_bulk_fixtures_cleaned"] = True
(work/"summary.json").write_text(json.dumps(record, indent=2) + "\n")
print(json.dumps(record), flush=True)
