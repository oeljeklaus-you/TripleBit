# P2: Managed graph-edit contention baseline

This is an embedded mixed-workload baseline for the current durable
publication policy, **not** an HTTP throughput claim or a change in writer
semantics. It compares three ways to submit the same count of edits: one
writer, four writers contending on one graph, and four writers each editing
a different graph. In the shared case, writers edit distinct subjects. Even
distinct subjects conflict when their transactions pin the same graph revision.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit_contention --parallel
mkdir -p ./p2-data
# Use a local filesystem. TMPDIR controls where the isolated fixture is created.
for run in 1 2 3; do
  TMPDIR="$PWD/p2-data" build/triplebit_contention > "p2-data/run-$run.jsonl"
done
```

The default run executes 256 logical writes per case, each an atomic delete
and insert of one subject's status. Each case starts with the same four
named graphs of 768 triples and an empty default graph. It uses the disk
graph reader and disk graph edits with a 4 MiB workspace per opened/touched
graph. All workers start through one gate. Two readers cycle through the
same graphs and point-query schedule in every case. The harness retries only
conflicts, starting a new transaction, with a finite bound. It does not change
the engine's retry policy. Conflicting attempts count in the measured write
window, but not in commits/s. Reader latency includes opening the committed
graph and reading through its WAL. Logical write latency includes retry;
commit-call timings separate accepted and conflicted attempts. The commit
call contains WAL staging, sync and publication and is not pure lock wait.

Separate deterministic checks start two transactions on the same base with
no retry and verify the reopened graphs after one same-graph winner and two
disjoint-graph winners. In the timed trials, readers must see exactly one
old or new value, never a partial replacement. The test compares the whole
pinned pre-write view, every resulting RDF tuple and graph name after reopen,
the indexes, and the complete checkpointed dataset. No recovery or verification
step is included in the timed write window. CI runs `--smoke` (24 writes per
case) with correctness assertions and **no timing pass thresholds**.
Percentiles use nearest rank and return null when the sample is too small
to observe that tail.

Use [the optional phase probe](p2-managed-write-phases.md) to distinguish WAL
replay, staging, lock acquisition and publication instead of treating commit
call time as lock wait.

## Measured example

Three consecutive runs used the same virtual Linux x86-64 host (AMD EPYC
9V74, 9 visible CPUs, GCC 14.2 with `-O2`) and a scratch ext4 volume.
Each row completed and verified all 256 logical writes. Times include real
filesystem calls on that volume, not a power-loss test or hardware guarantee.

| Run | Case | Conflicts / attempts | Logical writes retried | Commits/s | Read samples | Read p95 / p99 ms | Logical write p99 ms |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | single-writer | 0/256 | 0 | 216.5 | 8,858 | 1.04 / 2.78 | 10.35 |
| 1 | shared-graph | 573/829 | 78 | 168.8 | 11,103 | 0.86 / 3.09 | 172.09 |
| 1 | separate-graphs | 0/256 | 0 | 436.9 | 2,530 | 1.21 / 1.43 | 17.10 |
| 2 | single-writer | 0/256 | 0 | 222.0 | 8,747 | 0.99 / 2.57 | 12.05 |
| 2 | shared-graph | 663/919 | 64 | 162.1 | 10,706 | 0.96 / 3.06 | 205.84 |
| 2 | separate-graphs | 0/256 | 0 | 391.9 | 2,616 | 1.20 / 1.48 | 16.45 |
| 3 | single-writer | 0/256 | 0 | 192.7 | 10,355 | 0.90 / 2.61 | 11.70 |
| 3 | shared-graph | 665/921 | 84 | 167.3 | 11,731 | 0.63 / 3.08 | 145.99 |
| 3 | separate-graphs | 0/256 | 0 | 432.1 | 2,823 | 1.14 / 1.40 | 13.92 |

For this fixture, 69–72% of shared-graph attempts conflicted, versus none
with disjoint graphs. Shared-graph write p99 was about 146–206 ms, versus
10–12 ms for one writer. This is a reason to measure same-graph retries
before adding writer threads, not evidence that shard splitting is always a win.

The shared and single-writer cases accumulate 256 committed WAL segments in
one graph; the split case accumulates 64 in each. The split case can benefit
both from fewer conflicts and from shorter per-graph WAL histories. This
experiment does not isolate those effects. Rates, latencies and conflicts
vary with storage and scheduling. It does not cover HTTP queues, larger
edit sets, a concurrent checkpoint, or long-running steady state. Use those
separate workloads before changing the publication lock or claiming improved
multi-writer durability. The existing engine still serializes durable
publication of one catalog.
