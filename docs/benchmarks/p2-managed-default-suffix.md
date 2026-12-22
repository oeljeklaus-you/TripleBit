# Verified append-only reuse of managed default disk reads

This extends the opt-in `--dataset-reuse-default-reads` profile
([same-version results](p2-managed-default-replay-cache.md)). It is not
enabled by default, a replacement for durable storage, or a generic
multi-graph in-memory cache. Each request still captures a fresh catalog
version under the native reader pin.

A previously validated graph can be extended only if its sole owner is the
worker cache, the new version has the identical base, identity and blank
namespace, and the old ordered WAL list is a strict component prefix of the
new list. The base and every old/new WAL file are verified by bounded raw
content fingerprint and file identity/size/timestamps under the fresh pin.
Only the appended files' pinned descriptors are fed to native WAL replay;
their batch header, sequence and CRC checks remain intact. A second raw
content check over the current catalog before admission still protects the
view. All earlier workspace and cache admission limits remain.

A retained older Store forces a new graph. The cache gives up ownership
before mutation; a replay failure or cancellation cannot leave a partial
readable cached view. Physical blank labels are used during replay, then
the unchanged visible blank namespace is restored. Checkpoint/base swaps,
WAL compaction, changed prefix, stats sidecar, restore and caps decline
extension or fail checked recovery as before. No persistent reader lock is
added.

## Dynamic regression and paired benchmark

`tests/engine.cpp` directly observes suffix admission using a test-only hook,
checks a two-segment suffix with insert/delete of blank-node relationships,
and compares every result with a fresh native read. Retained old Store,
damaged new suffix, cancellation during its second payload refill, fresh
recovery, stale expected version and checkpoint/vacuum all have explicit
assertions. `tests/managed_default_read_cache.py` checks missing, corrupt and
replaced inputs, corruption of a former validated prefix and appended
suffix, concurrent writes, worker-local writes, restore and fixed catalog
mode through the installed HTTP client.

Reproduce from the same binary with the HTTP package installed:

```sh
python tests/benchmark_managed_default_suffix.py build/triplebit --batch-size 500
```

A synthetic graph starts with 50,101 triples and reverses the selectivity
of two anchors with 20 durable, bounded HTTP DATA transactions. Each
transaction deletes/inserts 500 anchor relations plus one generation marker.
The marker advances on every commit; each five-pattern SELECT must return
the same 50 correct solution rows with that exact new generation. One
separate write worker publishes the commit before two readers (reuse off/on)
query that same catalog. The two readers alternate order, and the full
experiment is repeated with reversed initial order, for both native
persistent protocol and loopback HTTP. Hashes confirm that reads do not
change catalog, base or WAL files. Reopened N-Quads must match the
independently constructed final 50,101-row RDF oracle in every round.
First-commit admission is measured separately because it cannot extend
a previously cached graph. The remaining times are sequential post-commit
end-to-end read latency, not an offered-load throughput or production
concurrency claim. Workspace is 1 MiB in reader/writer profiles.

## Observed results

One Linux x86-64 cloud host, exact binary SHA-256
`eb01f7cbcd4ce9c28404739fbdacab4063fd9693e5c50a48df27c27dedf4ffe5`.
Each comparison uses the same binary and configuration apart from the
reuse flag. All 80 writes and 160 post-commit reads completed; 152 measured
reads exclude the eight cold admissions. Every query matched its exact
generation and 50-row bag; the four reopened RDF digests all equal
`4318108940a864c8461f87f8d8d6be1de3ee755b2730241fe66447074ab95ed4`.

| Transport / first mode | Post-commit off → on p50/p95 (ms) | Cold off → on (ms) | Shared write p50/p95 (ms) |
|---|---:|---:|---:|
| Native / off | 448.361/1093.551 → 214.138/1644.439 | 87.646 → 140.183 | 393.519/1279.351 |
| Native / on | 440.602/971.852 → 233.153/398.717 | 60.007 → 95.410 | 400.187/935.528 |
| HTTP / off | 516.083/959.308 → 286.750/795.553 | 61.797 → 148.239 | 432.740/912.644 |
| HTTP / on | 428.231/590.088 → 295.135/693.220 | 233.103 → 244.336 | 364.761/708.530 |

Native median decreased about 47–52%; HTTP median decreased about
31–44%. Tails are mixed and first reads are slower; no p95 improvement
or throughput guarantee is claimed. The benchmark does not time internal
open/replay separately or isolate the cost of hashing prefix components.
The shared writer sees both readers sequentially on the same commits,
so its measurements are workload context, not a write-mode comparison.

Linux current RSS sampled after replies via `/proc/<pid>/status` was
4.977–5.016 MiB without reuse, 5.867–5.918 MiB and 5.949–6.000 MiB
with reuse across the two native rounds. This is one native worker, not
HTTP process memory or an all-workload RSS cap.

Full native engine, public managed CLI, full HTTP/SDK and focused HTTP
fault tests passed locally. The unchanged installed wheel
(`48ca670d9ac7a1bc3f835944917b9d1c76e5c55e0bd7dc0cc1cc037ce8cb6352`)
was also used through its installed launcher with three exact queries
across two external durable updates. No remote push, CI, release or
deployment was performed for these changes.
