# Bounded DATA writes spanning registered graphs

An opt-in ground DATA request may target up to eight already registered
graphs. The configured graph workspace is shared equally among the distinct
targets, with at least 64 KiB per target. The whole request retains the
existing catalog fence, WAL, receipt and atomic publication semantics.
Requests outside the restricted shape use the existing ordinary path.

A same-host paired native protocol test starts each arm from the same
checkpointed catalog with two populated named graphs and the empty default
graph. Each named graph contains 65,536 unchanged triples and eight mutable
triples (131,088 triples total). Every write atomically replaces eight
triples in each graph (16 deletes and 16 inserts) with one durable receipt.
Both binaries use the same bounded option, 64 MiB graph workspace, coordinated
writers and recorded receipts. The baseline does not take the bounded path
for two graphs; the candidate allocates 32 MiB per graph.

```sh
python3 tests/benchmark_bounded_multigraph.py /path/to/baseline/triplebit /path/to/candidate/triplebit --items 65536 --batch 8 --writes 48
```

| Arm | Native p50 ms | Native p95 ms | Confirmed writes/second |
|---|---:|---:|---:|
| Baseline first | 523.7497 | 807.1937 | 1.848 |
| Candidate second | 6.5593 | 10.786 | 154.665 |
| Candidate first | 5.1986 | 8.126 | 189.736 |
| Baseline second | 541.8177 | 887.6096 | 1.744 |

Each arm verifies all 48 receipts (exact counts and continuous version chain),
the complete exported N-Quads, whole-dataset verification and exact replay
from a reopened worker without moving HEAD. All four arms (192 actual
commits, 192 replays) have identical initial and final RDF hashes. Recovery
tests independently interrupt recorded multi-graph writes before publication
and after publication and recover all changes and the receipt atomically.
These are process interruption tests, not power-loss evidence.

This measures serial native request-to-acknowledgment latency over 48 commits
per arm, not sustained HTTP write throughput, concurrent writers, memory RSS,
or general SPARQL updates. WAL accumulates during the test and long-running
maintenance and read latency remain separate.

[Raw paired measurements](p2-bounded-multigraph-data.json).
