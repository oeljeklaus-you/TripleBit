# P2: Where embedded graph edits spend time

The [managed contention baseline](p2-managed-contention.md) records conflicts
and whole-transaction latency. Its optional phase probe separates the work
done before and during publication, without changing the transaction,
conflict, or retry rules. This is a private in-process benchmark, not a new
CLI, API, or production metric.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit_contention --parallel
mkdir -p ./p2-data
for run in 1 2 3; do
  TMPDIR="$PWD/p2-data" build/triplebit_contention --phases > "p2-data/phases-$run.jsonl"
done
```

The fixture and workloads are the same as in the [baseline reproduction](p2-managed-contention.md#reproduce).
Within each timed attempt, the probe measures:

| Field | Span |
| --- | --- |
| `open_and_replay` | Open the first touched graph's disk index and replay its pinned WAL. This is not a pure WAL decoding cost. |
| `stage_and_sync` | Encode the net batches into a temporary WAL segment and sync that file, before requesting the writer lock. |
| `acquire_lock` | Construct/acquire the catalog writer lock. This includes its file descriptor operations and is not just time blocked in the kernel. |
| `validate_catalog` | Reopen the pinned catalog under the lock and check that the edited graph has not changed. Ends at acceptance or the graph-conflict decision. |
| `publish_and_sync` | Install the accepted segment, sync the changed directory and publish a durable catalog. A conflicting attempt has no such duration. |

The listed spans do not add to end-to-end latency: transaction setup,
preparing the edits, conflicts' unwind and cleanup, and retry intervals are
separate. Per-run records report counts and p50/p95/p99 for committed and
conflicted attempts separately, plus a cohort that opened **0–63 committed WAL
segments** on the graph being edited. Use that cohort for comparisons across
the three cases. It controls the range, not an equal distribution of WAL
length or simultaneous writers. There are 256 accepted attempts in each
case: 64 in the common cohort for single/shared-graph, 256 for split (64 per
graph). Retried attempts can be concentrated at a few graph revisions.

The profile hook is unset in normal execution; the engine does not call
the clock, log, or allocate for profiling. The smoke covers exactly one
terminal outcome per attempt, nondecreasing phase marks, the deterministic
same-catalog conflict and disjoint controls, and equal RDF before and after
checkpoint. It applies no latency thresholds.

## Same-host sample

Three runs on an ext4 scratch volume in one Linux x86-64 virtual machine
(AMD EPYC 9V74, 9 visible CPUs, GCC 14.2 at `-O2`). Each case completed 256
logical edits with the same reopened graph contents. The table shows the
range of **run medians**, in ms, for the common 0–63-segment cohort.

| Case / outcome | Attempts per run | Open + replay | Stage + sync | Acquire lock | Revalidate | Publish + sync |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single writer / committed | 64 | 0.34–0.43 | 0.69–1.09 | 0.005 | 0.04 | 1.47–2.64 |
| Same graph / committed | 64 | 0.38–0.43 | 0.99–1.49 | 0.005–0.006 | 0.04 | 1.87–3.66 |
| Same graph / conflict | 192 | 0.47–0.51 | 1.33–2.22 | 1.458–2.938 | 0.05 | n/a |
| Separate graphs / committed | 256 | 0.46–0.52 | 0.89–1.43 | 4.391–8.300 | 0.13 | 1.83–3.28 |

The same-graph losers had already staged and synced a WAL file that they did not
publish. Across the entire history these were 480–617 failed attempts per run; opening
and replaying the graph on those attempts took 1.25–1.67 ms at the median. Contending
writers on different graphs still spent time acquiring the same catalog lock.
These are different bottlenecks: avoid wasted same-graph work before assuming
that reducing the hold time of the catalog lock fixes retries.

These are synthetic, short embedded tests. Filesystem, background load and
scheduling change the numbers. The data suggests which cost to examine
next; it does not establish that a cheaper early check, a different lock, or
a batching policy would preserve isolation, nor that it would improve
steady-state throughput. The next [paired admission experiment](p2-managed-admission.md)
compares that policy at matched starting WAL depth and offered read rate.
