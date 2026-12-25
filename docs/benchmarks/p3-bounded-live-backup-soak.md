# Bounded live backup and recorded-write soak

This is an opt-in Linux durability/resource qualification, **not a
production throughput or fault-tolerance SLA**. It exercises the native
recorded-write and managed backup APIs, the real CLI export/verification
paths, and the actual reader pin on a synthetic one-million-triple graph.

## Run the qualification

Build a Release CLI and the opt-in native test driver. The driver is excluded
from the default build and is not registered with the default CTest/CI suite.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build --target triplebit triplebit_managed_backup_soak -j2
```

Or, on Linux with the repository Makefile:

```sh
make -j2 build/triplebit build/triplebit_managed_backup_soak
```

The optional tiny-fixture safety smoke need not build or clone the 1M seed:

```sh
python3 tests/managed_backup_soak_guard.py build/triplebit build/triplebit_managed_backup_soak
```

Use an existing **synthetic** single-default-graph, WAL-free checkpoint
seed containing the one-million wide triples and two extra rows generated
by `tests/static_verify.py`. Its required sorted N-Quads SHA-256 is
`811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d`.
Alternatively, generate that seed with the existing test builder:

```sh
python3 - build/triplebit /tmp/tb-soak-seed <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "tests")
from static_verify import build

binary = Path(sys.argv[1]).resolve()
seed = Path(sys.argv[2]).resolve()
assert not seed.exists() and not seed.with_suffix(".ru").exists()
build(binary, seed, 1_000_000, "wide")
PY
```

Seed generation is separate, uncapped fixture setup, not a qualifying
recorded write or backup. It may itself require substantially more memory.
Do not use a production database as the seed.

Run the wrapper against the seed and a **new** work path. The wrapper
clones the seed, refuses nested paths and nonregular/symlink seed files,
verifies the clone's exact synthetic RDF hash, and creates the private
fixture marker bound to that verified catalog token. The driver requires
the owned private directory and marker, the same catalog token, and refuses
pre-existing test output paths; do not invoke it directly on live data.

```sh
python3 tests/managed_backup_soak.py \
  build/triplebit build/triplebit_managed_backup_soak \
  /tmp/tb-soak-seed /tmp/tb-soak-run
```

The wrapper sets **both** soft and hard `RLIMIT_AS` to 128 MiB for the
native, CLI and external-sort child processes. The native driver checks the
actual limit. There is a 3 GiB initial free-disk guard, a 1 GiB ongoing
headroom guard and a 2.5 GiB regular-private-fixture size check. These are
operator/test guards, **not** a filesystem quota; anonymous disk scratch
and instantaneous allocation are not included in the regular-file count.
The CLI exports use a 32 MiB graph workspace and GNU `sort` uses a 16 MiB
buffer under the same address-space ceiling. The native recorded writes
use an 8 MiB bounded DATA workspace and checkpoint uses 32 MiB.

On success, the wrapper compares the original seed's file manifest before
and after the run, removes only the derived bulk directories and export
files that it created, and retains `native.log`, `summary.json`, version
tokens, small expected RDF additions and the fixture marker. On failure,
the private fixture is retained for diagnosis. Never delete an arbitrary
existing work directory.

## Exact workload and checks

1. Enable fenced receipts. Commit 40 unique ground DATA requests, verify
   a stable archive, stage and rotate the exact active receipt set to
   durable cold storage. Verify all receipts before removing the private
   rotation archive and candidate.
2. Commit 40 more requests, giving 80 active WAL segments and 40 active
   plus 40 cold receipts. Capture a backup token. During actual verified
   snapshot scanning (not a timer or outer progress estimate), signal a
   separate native writer using the test hook. It commits 40 additional
   requests, performs a bounded full live checkpoint, and attempts vacuum.
   `GraphCopied` waits for that result while the original backup reader
   remains pinned. Vacuum must defer until the pin is released. The
   subsequent vacuum must reclaim retired components.
3. Verify that the pinned archive contains precisely the first 80
   receipts and triples, not the later 40. The archive is insufficient
   for rotating the *current* active receipt set and preflight must refuse.
   Restore to a fresh catalog identity. Verify all 80 active/cold receipt
   contents, replay each original key/digest/fence without any file
   changes, and require typed stale and ID-conflict refusals. A missing
   post-pin receipt cannot authorize a request at its old version.
4. Commit a 121st request to obtain one fresh active WAL. Cancel a new
   backup after its first actual private checkpoint output chunk. Verify
   no published target, no private copy stage and no changed source bytes.
   Flip one actual checksum byte in that private active WAL and the
   private archive's sequential payload checksum, respectively; require
   checksum refusal and no partial target, then restore each byte and
   compare file manifests exactly.
5. Export the complete pinned restore and live final dataset under the
   same cap. Independently merge the sorted original N-Quads and the
   expected 80/121 additions. The exported row counts and SHA-256 values
   must match these models, not merely the engine's count.

An initial test-harness attempt failed a combined metadata assertion after
the 80 historical replays. A separate fresh-restore diagnostic showed that
all 80 replays leave files byte-exact, the missing post-pin request throws
`StaleDatasetVersion`, and the first coordinated fresh attempt creates only
the empty `HTTP-WRITER` admission lock. A wrong digest throws
`RecordedWriteIdConflict`, with no further file changes. This is the
existing coordinated-admission contract, also tested by
`tests/guarded_recorded_limit.py` and `tests/command_surface.py`.
The corrected driver first asserts exact pre-replay manifests, then
explicitly permits **only** creation of that one zero-byte regular sentinel
on the typed stale attempt, and compares every other byte and catalog
identity. It compares all files again after the ID conflict. No other
metadata differences are discarded and no product behavior was changed.

## Qualification result

Native source revision:
`5bce0ed52876e76b49e1fd055b50fdcf6043b7b2` (verified active-WAL bounded
backup). The corrected durability harness and final registered, guarded
wrapper both completed with exit 0 and the same full sorted model hashes.
The sample below is the final guarded run. The Linux Make target compiled
and linked the driver against the verified unchanged native core objects;
the default Make build/test plan does not include it. The equivalent
CMake target is registered but this host had no CMake executable to test
that registration. All six small safety smoke cases passed (unmarked
and nonprivate work paths, wrong catalog token, pre-existing output,
wrong synthetic seed count and symlink seed), without changes to the
private source or existing output. No production native sources changed.
Times are one observed sample on the test host, **not** a comparison,
guaranteed write rate, or measurement of production traffic.

| Exact snapshot | Triples | Sorted N-Quads SHA-256 |
| --- | ---: | --- |
| Original synthetic seed | 1,000,002 | `811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d` |
| Pinned restored snapshot | 1,000,082 | `5caf342d8a623c92c7fb9464e382e8af3801aaad0b007a8c209529758ac49729` |
| Live final snapshot | 1,000,123 | `3567de52ef4a59d3d85d518e69b20558993b8b3a791fbcbec301ba606c0135fa` |

| Observed phase | Elapsed |
| --- | ---: |
| First 40 recorded writes | 1.416 s |
| First backup and verified receipt rotation | 25.882 s |
| Next 40 recorded writes | 0.716 s |
| 40 writes during pinned proof | 5.649 s |
| Concurrent checkpoint and vacuum attempt | 41.542 s |
| Entire pinned backup including writer/checkpoint work | 47.217 s |
| Restore and 80 exact receipt replays | 10.560 s |
| Native workload including verification and corruption refusal | 124.202 s |
| Entire wrapper including exact export/model and cleanup | 166.279 s |

* Native per-process Linux `getrusage(RUSAGE_SELF).ru_maxrss` high-water
  reading was **18,680 KiB** (about 18.2 MiB), under the fixed 128 MiB
  virtual-address-space cap. This is not a hard RSS quota or a cap for
  arbitrary workloads.
* **121** distinct committed fenced writes; the archived 80 receipts
  consist of 40 active and 40 cold, verified and replayed exactly.
* Vacuum deferred while the backup reader pin was held, then reclaimed
  **240** obsolete private components after release; source and archived
  snapshots retained the correct versions and data.
* Mid-checkpoint cancellation and both actual checksum changes refused
  publication with no partial target. Restored and archived manifests
  stayed exact, apart from the explicitly checked empty admission sentinel.
* The original seed manifest was unchanged. The final private regular
  fixture files totalled 1,002,402,962 bytes immediately before cleanup;
  only owned derived bulk fixtures were removed.

Scope: one synthetic wide default graph, small ground WAL batches,
recorded local native writes, one synchronized pinned backup interleaving,
receipt rotation, one checkpoint/vacuum deferral, restoration and targeted
cancellation/checksum faults. This does not establish long-duration
production capacity, mixed graph/query workloads, arbitrary large WAL
overlays, 10M+ triple performance or physical power-loss durability.
