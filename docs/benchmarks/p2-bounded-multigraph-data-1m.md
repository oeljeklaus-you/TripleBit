# Million-triple bounded multi-graph DATA writes

Repeat the [paired native recorded DATA test](p2-bounded-multigraph-data.md)
with 500,000 unchanged triples and eight mutable triples in each of two
registered named graphs: 1,000,016 total triples. Each write replaces
eight triples in each graph, 16 deletes and 16 inserts in one atomic
recorded request. Both binaries use a 64 MiB graph workspace, bounded
DATA enabled, coordinated writers and durable receipts. Every arm starts
from a copy of the same checkpointed catalog; each has 20 serial writes
with no checkpoint in the timed window.

```sh
python3 tests/benchmark_bounded_multigraph.py /path/to/baseline/triplebit /path/to/candidate/triplebit --items 500000 --batch 8 --writes 20
```

| Arm | Native p50 ms | Native p95 ms | Confirmed writes/second |
|---|---:|---:|---:|
| Baseline first | 4299.829 | 5533.2393 | 0.226 |
| Candidate second | 4.5078 | 12.0101 | 184.228 |
| Candidate first | 4.4249 | 8.1544 | 194.272 |
| Baseline second | 4333.5711 | 4852.8285 | 0.234 |

All 80 recorded commits and 80 reopened replays passed. Full N-Quads
exports match the expected data and hashes in each arm. The script
checks all receipt counts, the continuous version chain, dataset
integrity and unchanged HEAD on replay. The baseline loads the graphs
as ordinary SPARQL updates; the candidate uses the opt-in divided
bounded workspace.

These are **serial native request-to-acknowledgment measurements for an
eligible small update to two large registered graphs**, not an HTTP
throughput comparison, a long running workload, peak RSS, or
general SPARQL performance. The four 20-sample p95 values are descriptive
of these short arms, not stable tail estimates. Concurrent online
reads and checkpoint/rotation pressure need a separately matched test.

[Raw paired measurements and hashes](p2-bounded-multigraph-data-1m.json).
