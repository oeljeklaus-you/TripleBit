# L3: staging managed checkpoints outside the writer lock

On the initial attempt the checkpoint pins the committed catalog and builds
and syncs the replacement files without the writer lock. It takes the lock
to validate the exact staged graph generations and publish durably. A commit
to a different graph remains in the published catalog without a retry.
A commit to a compacted graph invalidates the attempt; one locked rebuild
guarantees progress. Vacuum refuses to reclaim components while the checkpoint
pins them. Publication is still atomic across the compacted graphs.

## Same-host pair

Baseline: `7eb428f` (disk-index reads already available). Same fixture, compiler
and release flags. Both use two disk-backed HTTP read clients, a CLI writer
with a 4 MiB workspace per edited graph, 12 atomic transactions of four RDF
edits each across two graphs, and a 64 MiB checkpoint workspace per graph.
The writer starts after the first `started` event. Client timings include
submission and any waits; these do not attribute every I/O syscall to a phase.
A failed conflict is counted in write attempts and retried only on explicit
conflict. Readers verify the same committed version across both graphs.

| Input edges | Variant | Commits during first staging pass | Write attempts | Write p95 / p99 ms | Acknowledged RDF edits/s | Overlapping reads | Read p95 / p99 ms | Checkpoint wall s | Rebuilds |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | before | 0/12 | 13 | 1581.99 / 1581.99 | 28.14 | 32 | 15.09 / 16.57 | 1.587 | 0 |
| 1,000,000 | after | 12/12 | 12 | 16.74 / 16.74 | 391.70 | 50 | 12.33 / 16.77 | 2.525 | 1 |
| 10,000,000 | before | 0/12 | 13 | 8088.87 / 8088.87 | 5.85 | 158 | 7.73 / 17.09 | 8.094 | 0 |
| 10,000,000 | after | 12/12 | 12 | 12.77 / 12.77 | 428.67 | 260 | 6.43 / 22.22 | 13.490 | 1 |

With 12–13 writes per trial the nearest-rank write p95/p99 are the slowest
observed attempts, not stable service percentiles. Edits/s covers the writer
window, not the full checkpoint. The overlapping reader window intentionally
continues until both the writer and checkpoint finish. A same-graph write
can require re-encoding and lengthen maintenance; sustained same-graph
writers can still wait during the locked retry. No synchronization or
conflict checks were disabled.

No missing data was observed: after reopen, sorted N-Quads match an
independent expected export of every input edge and both final markers at
both scales. The test suite also pauses staging deterministically, checks
that a transaction commits while the checkpoint is paused, and verifies
same-graph retry vs. disjoint-graph publication, old/new snapshots, vacuum
exclusion, and recovery before and after catalog publication.

[Raw paired samples](l3/managed-checkpoint-staging.json)
include query and writer latency, progress timestamps, and all digests.
To reproduce using the manifest and managed seed for each S3 scale:

```sh
python3 tests/l3_managed_overlap.py /path/to/fixtures /path/to/built-repo /path/to/new-output
```
