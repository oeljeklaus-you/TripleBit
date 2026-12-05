# Standalone pinned checkpoint: bounded handoff of concurrent commits

With `checkpoint --pin-inputs`, a standalone v5 checkpoint can preserve writes
that committed after it captured the base and the initial WAL. The checkpoint
still encodes the captured view outside the writer lock. At publication it
revalidates the original base and binds at most 256 additional committed
segments and 1 MiB of on-disk WAL to the staged replacement. Larger tails, an
unavailable pin or an incompatible base keep the conservative retry behavior.
Ordinary checkpoints do not opt into the handoff.

The staged base has a new v5 lineage. A checksummed handoff record is synced
before the replacement WAL, which itself is synced before the base rename.
Older readers never consult the handoff record: they choose WAL using the live
base identity, so advancing the old base cannot activate a failed future WAL.
Recovery reclaims obsolete WAL only when the active base is demonstrably in
one of the recorded lineages. Snapshots and committed WAL still use the
original v5 formats; the marker exists only to recover cleanup.

## Same-host results

Both binaries start from the original S3 patent citation fixtures and the
same committed seed deletion. Both use the actual `--pin-inputs` switch. The
baseline is `3763009`, which already moves bounded raw-edit WAL replay out of
the writer lock. Every query verifies its result bag and the full reopened
output is checked against independently sorted expected content. The
[raw measurements](l3/standalone-checkpoint-handoff.json.gz) include subprocess
arguments, timings, per-request samples and recovery hashes.

### Fixed-duration reads and 40 commits per run

The [fixed workload](../../tests/l3_standalone_checkpoint_fixed.py) uses a
12-second HTTP read-start window at 1M and a 30-second window at 10M.
Each write adds 64 triples. Both binaries acknowledge all 40 writes and
reopen to the same digests. One baseline optimistic retry becomes zero
on both fixtures. The 1M fixed-window p99 worsens by about 3.4 ms, even
though fewer requests exceed 100 ms and the maximum improves. At 10M
the p99 during **both** a CLI write and the checkpoint is 257.54 → 185.84 ms
with 264 → 595 requests; point reads during the entire checkpoint do not
have the same sample mix (5.86 → 142.12 ms p99). This is not a blanket
read-latency improvement.

| Fixture / engine | Checkpoint (s) | Verified reads in fixed window | Fixed read p95 / p99 / max (ms) | Reads >100 ms | Write max (ms) |
|---|---:|---:|---:|---:|---:|
| 1M / before | 5.27 | 5,385 | 2.71/10.70/280.89 | 21 | 2308.34 |
| 1M / handoff | 2.56 | 5,154 | 3.32/14.09/173.13 | 16 | 306.77 |
| 10M / before | 27.88 | 11,793 | 2.89/5.65/1582.57 | 42 | 374.09 |
| 10M / handoff | 12.13 | 14,891 | 3.07/5.04/229.70 | 41 | 357.73 |

### Natural overlap, writer runs until checkpoint completion

The [original workload](../../tests/l3_checkpoint_concurrency.py) lets the
writer continue while the checkpoint runs. The checkpoint-only p99, write
count and number of completed reads change substantially. In particular the
10M candidate performs more writes and has a materially higher checkpoint-only
read p99, despite a lower worst read delay. Use the opt-in with that tradeoff
in mind; the per-mode recovery hashes reflect the different write counts.

| Fixture / engine | Commits acknowledged | Checkpoint (s) | Overlap samples | Reads >100 ms | Overlap read p99 / max (ms) | Write max (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 1M / before | 18 | 4.69 | 1,468 | 17 | 127.55/419.41 | 1816.11 |
| 1M / handoff | 16 | 2.71 | 377 | 15 | 147.59/186.20 | 356.54 |
| 10M / before | 60 | 30.38 | 10,633 | 59 | 5.66/1578.61 | 17822.26 |
| 10M / handoff | 73 | 17.43 | 1,559 | 72 | 224.11/493.79 | 486.06 |

The checkpoint-only samples and the fixed-window samples answer different
questions. The baseline retry can keep the writer waiting while reads
continue, whereas the candidate can complete writes while the checkpoint is
encoding. The fixed window holds the number of acknowledged writes and read
launch duration equal; it also reports the remaining latency during the
checkpoint instead of treating shorter checkpoints as a lower overlap p99.

## Recovery tests

The local tests cover interruption after the marker, after replacement WAL
sync, before base rename and after publication. The actual prior executable
resumes reads, commits a later deletion and checkpoints at each interruption
point. The deleted edge does not return. The candidate checks oversized tails,
a damaged marker, a different active lineage and preservation of unrelated
files. Separate real ENOSPC tests at zero, one and two free pages retain the
acknowledged tail and old base, then verify the exact state after a retry.
This is one opt-in concurrency step, not L3 acceptance or a latency guarantee.
