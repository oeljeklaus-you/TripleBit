# Managed writer replay-local term cache

Managed bounded writers reopen the disk graph and replay its WAL before applying edits. On canonical batches, use the existing 16 two-way sets instead of 32 direct slots, with the same 32 short-key capacity. The exact lexical match, positive ID handling, memory charge, checksum validation, stream parser, reservation, publication and durable receipt/WAL/HEAD protocol stay unchanged. Standalone writers and legacy batch placement are unchanged. No cross-transaction state is retained.

## Isolated durable recorded writes

The driver creates a 16,384-point graph plus eight changed triples, with 32 prior zero-change receipts. Each profile and depth uses one shared seed created by the baseline, containing 64 or 256 genuinely committed WAL segments. Each arm copies the same seed for each of 48 timed recorded commits (eight deletes and eight inserts). Full reopened RDF, exact new receipt and the first retained prior receipt are verified after every commit; the seed is also reopened and its file inventory SHA-256 compared after every arm. The collision fixture constructs two hot lexical terms with the same direct-slot hash and changes subjects outside their two-way set. The ordinary control is not guaranteed collision-free. Hash distribution is implementation-specific.

Build the candidate driver against both source trees, with otherwise identical compiler settings (here C++20, `-O2`, Linux x86-64, shared AMD EPYC 7763 host, ext4 storage, 64 MiB graph workspace). For each group use a fresh fixture directory, first run baseline, then candidate twice, then baseline again:

```sh
cmake --build build --target triplebit_recorded_write_phases
# Compile the candidate test source against the baseline core too.
# Use the same writable ext4 TMPDIR and available CPU for each arm.
TMPDIR=/path/to/ext4 taskset -c 4 /path/to/baseline-driver --paged --samples=48 --depth=64 --fixture=/path/to/seed-control64
# Repeat with candidate twice, then baseline. Repeat for depth 256.
# Repeat both depths with --collision and separate seed paths.
```

All 16 arms finished successfully, 768 timed commits with exact data and receipt checks. Observed p50/p95 in milliseconds (baseline → candidate):

| Profile | WAL depth | Order | Open/replay p50/p95 | Total p50/p95 |
| --- | ---: | --- | ---: | ---: |
| collision | 64 | baseline first | 67.73/206.19 → 6.59/26.64 | 112.71/290.10 → 39.58/135.57 |
| collision | 64 | candidate first | 37.76/83.88 → 7.66/24.19 | 63.78/120.57 → 35.73/98.02 |
| collision | 256 | baseline first | 172.27/308.49 → 20.89/38.70 | 204.65/375.80 → 46.69/77.98 |
| collision | 256 | candidate first | 194.25/288.78 → 24.36/43.05 | 230.00/354.30 → 57.12/103.25 |
| control | 64 | baseline first | 12.48/40.73 → 2.64/10.34 | 37.89/76.56 → 30.26/86.74 |
| control | 64 | candidate first | 13.77/29.60 → 2.77/20.91 | 42.86/94.58 → 31.36/145.47 |
| control | 256 | baseline first | 70.21/213.80 → 10.68/36.05 | 97.28/289.90 → 38.09/91.36 |
| control | 256 | candidate first | 53.26/235.54 → 9.96/30.07 | 89.52/518.24 → 43.91/79.74 |

Open/replay medians and p95 improved in every paired arm, and total medians improved in every pair. Both 64-segment ordinary control total p95 comparisons worsened despite shorter replay; other stages, including receipt/head staging, also varied. Independent stage percentiles are not additive. Write-path tail improvement is therefore not established. This measures single recorded commits on copied synthetic fixtures, not saturation throughput, general workload latency, or power-loss durability.

[Raw phase summaries, exact binary hashes and seed inventory hashes](p2-managed-writer-paired-replay.json).

## Loopback mixed workload: first offered load did not match

The installed HTTP service with the same wheel, four workers and 64 MiB
workspace per graph offered eight reads/s (two clients, four each) and
two recorded writes/s for 60 seconds per arm, starting from the same
65,536-point catalog and zero WAL segments. Both native executables used
the same automatic-compaction threshold of 4,096; no compaction occurred.
The harness reopened each arm, compared the exact expected final RDF at
that arm's last acknowledged epoch, verified the pinned catalog and every
acknowledged receipt. All those checks passed. However, completed counts
were not equal to the offered counts in both variants:

| Order | Baseline reads / writes completed | Candidate reads / writes completed |
| --- | ---: | ---: |
| Baseline first | 469 / 119 | 475 / 119 |
| Candidate first | 472 / 118 | 480 / 120 |

Each arm offered 480 reads and 120 writes. Neither pair qualifies as a
same-completed-work latency comparison. The second pair ended at
different write epochs, so its final RDF digests appropriately differ.
The missed slots and per-arm timing distributions are retained in the
raw data; do not calculate a matched speedup or throughput gain from
these arms.

A separate smaller mixed workload uses 16,384 points and four offered
reads/s (two clients, two each), with the same two recorded writes/s and
60-second duration. It offered 240 reads and 120 writes in each arm.
The baseline-first pair completed 239/119 versus 240/120, so it is not
matched. The candidate-first pair completed all 240 reads and 120 writes
in both arms and reopened to the exact same RDF and 120 receipts.
Scheduled-to-completion read p50/p95 was 36.247/219.560 ms on the baseline
and 52.335/275.318 ms on the candidate; recorded write p50/p95 was
51.749/174.941 ms on the baseline and 70.190/295.702 ms on the candidate.
This matched pair is an adverse end-to-end observation. It is retained
rather than discarded, and is not explained by the isolated replay
measurements. A repeat of the same offered load is needed before drawing
a conclusion about reproducibility.

The exact smaller-load schedule was repeated with both orders. Each arm
completed all 240 reads and 120 writes, with exact reopened RDF and
receipts. Including the earlier matched pair, scheduled-to-completion
p50/p95 in ms (baseline → candidate) was:

| Repetition / order | Reads p50/p95 | Recorded writes p50/p95 |
| --- | ---: | ---: |
| Initial, candidate first | 36.247/219.560 → 52.335/275.318 | 51.749/174.941 → 70.190/295.702 |
| Repeat, baseline first | 42.502/128.691 → 39.581/138.874 | 73.947/151.435 → 52.726/160.340 |
| Repeat, candidate first | 29.239/90.077 → 30.666/92.162 | 43.971/128.000 → 43.273/124.650 |

The substantial mixed-write regression in the initial matched arm did
not repeat. The repeat write medians were lower, with p95 moving in
opposite directions. Read p95 was higher in all three matched pairs
(about 25%, 8% and 2%). This is a caution, not evidence of improved
mixed-read performance. These shared-host samples do not establish
a general throughput or mixed latency improvement, nor do they rule out
regression in other workloads. Acceptance is limited to the repeatable
isolated replay cost reduction and correctness with the same durable
write protocol. Reproduction of the two mixed profiles:

```sh
/path/to/installed-venv/bin/python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/candidate/triplebit /path/to/installed-venv/bin/triplebit-serve \
  --baseline-binary /path/to/baseline/triplebit \
  --items 16384 --seconds 60 --read-rate 2 --write-rate 2 --threshold 4096
# Repeat the smaller profile as above; the first larger-load profile
# used --items 65536 --read-rate 4. Retain nonmatched arms separately.
```

Native engine, recorded receipt page/rotation/archive/cold vacuum,
three-round recovery, reserve, CLI and installed HTTP regressions all
passed for the candidate executable; no release or production deployment
is implied.
