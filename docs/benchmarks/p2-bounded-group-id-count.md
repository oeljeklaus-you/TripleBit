# Bounded graph-ID grouping for disk COUNT

The fixed-predicate, single mandatory triple shape with a single endpoint group key and only non-DISTINCT COUNT of bound variables or COUNT(*) now counts dictionary IDs directly. The small PMR table is bounded by the lesser of one eighth of remaining query workspace and 64 KiB. It materializes and orders group terms only after scanning; if the trial cannot fit, it discards it before emitting anything and uses the existing spillable grouping. The cursor includes WAL insertions and tombstones; ordinary result processing still applies HAVING, projections, ORDER BY, DISTINCT, LIMIT and OFFSET.

## Same-host comparison, December 22, 2026

294,912 triples (the exact synthetic 65,536-item reference generator), frozen disk snapshot, 64 category groups, Jena TDB2 5.4.0 oracle. Both native binaries use the same source tree except algebra implementation. Loopback HTTP with one client and one server worker, 64 MiB workspace, one nonexclusive pinned logical CPU (4), ext4 scratch. Two reversed arms, 100 measured observations per query per arm and a first warmup. All 800 measured results exactly matched Jena's result bags; count and snapshot digest checked. Raw values and hashes are [here](p2-bounded-group-id-count.json).

| Order | Query | Baseline p50/p95 ms | Candidate p50/p95 ms |
|---|---|---:|---:|
| baseline, candidate | group count | 386.487 / 713.785 | 13.169 / 45.594 |
| candidate, baseline | group count | 396.404 / 761.648 | 15.113 / 44.934 |
| baseline, candidate | point control | 5.331 / 21.764 | 3.163 / 8.759 |
| candidate, baseline | point control | 3.991 / 9.519 | 3.879 / 10.272 |

Group-count p50 is 26.2–29.3 times faster, p95 15.7–16.9 times faster in these matched arms. Point control varies due to host noise; no separate point-path improvement is claimed. This is not an overall engine speedup, competing-engine comparison or a production service SLA.

Reproduce with:

```sh
TMPDIR=/path/to/ext4/work taskset -c 4 python3 tests/benchmark_group_id_count.py \
  /path/to/baseline/triplebit /path/to/candidate/triplebit /path/to/apache-jena-5.4.0/bin \
  --items 65536 --samples 100
```

Local engine (including pinned managed WAL, high-cardinality fallback, empty results, lexical term/order checks and cancellation), dataset CLI, installed bare HTTP and scoped named graph checks passed. Optional RDF-parser HTTP coverage and W3C Graph Store fixture run were not repeated on this native candidate: the required dependency download was blocked. The installed Python wheel is unchanged. Full CI remains a distinct gate.
