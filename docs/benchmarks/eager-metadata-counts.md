# Exact count metadata for the eager graph engine

TripleBit already supports the native eager read view: `Store::open` /
`DatasetStore::open` construct immutable, compressed in-memory graph indexes
that execute the supported SPARQL algebra. Writes are ordinary snapshot/WAL
transactions, not mutations of a shared in-memory query server. The optional
resident HTTP traversal helper is a separate shortest-path-only accelerator;
it is not a general resident SPARQL server.

This incremental optimization uses counts that the eager graph already maintains:
the graph's triple count, predicate bucket sizes, and incoming/outgoing endpoint
posting totals and per-predicate degrees. No second index or stored format is
introduced. For a simple mandatory triple pattern with distinct variable names,
at most one fixed endpoint, no filters, and non-distinct term or star COUNT
aggregates, the `eager-index-count` plan avoids decoding triple blocks entirely.
For grouping by an unbound predicate, it visits at most 4096 predicate buckets
or endpoint posting entries (single pass even when compressed). The new
temporary vector is bounded by that many ID/count pairs; ordinary aggregate
output sorting and the eager graph's existing allocations still apply. This is
not a total RSS limit or new in-memory write mode.

Empty patterns return the usual aggregate zero row, or no groups for an
explicit GROUP BY. Unbound COUNT variables count zero; an absent constant
matches no rows. Aggregate continuation still performs applicable HAVING,
projection, ordering, offset and limit. Distinct counts, repeated variables,
two fixed endpoints, filters, general grouping, graph joins, paths, anonymous
patterns and wide predicate groups use existing execution paths. Disk views
retain their existing scan and bounded aggregate behavior; WAL planner
estimates must never be mistaken for exact counts. Eager views reconstruct
a committed generation, so old readers remain isolated from later commits.

## Reproduce (warm native read latency, not startup or HTTP)

Build baseline and candidate from their own clean checkouts with identical
C++ toolchain and flags. The benchmark harness is in
`tests/benchmark_eager_metadata_counts.cpp`. Copy only this harness to a
disposable baseline checkout and build using an equivalent link target,
or use its identical source when linking baseline core objects. From the
candidate checkout:

```sh
make -j2 build/triplebit_eager_count_bench
build/triplebit_eager_count_bench 262144 80
```

Both versions generate the same deterministic fixture and independently
verify every ordered result against analytical counts before accepting timing
samples. They construct one eager graph per process, parse each query once,
warm three times, then time each complete SELECT with one worker (including
result collection, excluding graph open/build and query parsing). Each
query class reports nearest-rank p50 and p95 in nanoseconds, the actual
metadata operator indicator, and decoded scan rows from a separate profile.
Interleave baseline/candidate process runs using ABBA order on an otherwise
idle host, record RSS and retain the repeated-variable fallback control.
Do not extrapolate these measurements to other SPARQL, HTTP, writes or
competing databases.

## Same-host measured results (December 25, 2026)

Baseline `576cef6`, optimized engine `ff45f0c` (tested with regression-only fix
`32a21fd` and identical final benchmark harness from `a3823c4`). Linux x86-64
with g++ 14.2.0, `-O2`, one worker, CPU affinity 0. Both sizes ran interleaved
ABBA, 80 samples per case per run, after all seven independent ordered analytical
results were verified. Each reported quantile is the median of two per-run
nearest-rank quantiles, not a quantile over pooled samples. Full native
`make all test` passed, including the new correctness coverage. See the
[raw run evidence](eager-metadata-counts-results.json).

All six eligible cases used exact existing index metadata, decoded zero
triple rows, matched every ordered result, and retained the existing index
memory footprint. The repeated-variable control remained on the old scan
operator and decoded all graph triples. Latency of this control and several
grouped tails varied across runs on the shared host; no control speedup claim
is made. Values below cover **only warm eager COUNT**, not general SPARQL,
HTTP, graph startup/build, disk service, or writes.


### 262,144 triples

| Query | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| global | 7.104961 | 0.001157 | 24.684780 | 0.002054 |
| predicate | 0.122315 | 0.001213 | 0.735786 | 0.001979 |
| subject | 87.070189 | 0.001192 | 221.000308 | 0.001218 |
| object-predicate | 0.603863 | 0.001228 | 2.303688 | 0.002840 |
| predicate-group | 5.055359 | 0.042715 | 8.254814 | 0.872007 |
| subject-predicate-group | 111.952128 | 0.042525 | 244.879519 | 0.358723 |
| repeated-control | 7.299078 | 5.498270 | 27.975388 | 15.565862 |

Peak process RSS (maximum of the two runs; includes graph fixture construction): baseline 90.79 MiB, candidate 90.90 MiB.


### 1,048,576 triples

| Query | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| global | 20.172819 | 0.001157 | 33.238272 | 0.001307 |
| predicate | 0.483357 | 0.001203 | 0.923528 | 0.003252 |
| subject | 262.066013 | 0.001192 | 420.250725 | 0.001218 |
| object-predicate | 3.077219 | 0.001242 | 6.556059 | 0.001262 |
| predicate-group | 18.599536 | 0.043120 | 31.082586 | 0.099547 |
| subject-predicate-group | 458.299705 | 0.042811 | 674.358981 | 0.127304 |
| repeated-control | 25.986384 | 20.979854 | 47.487369 | 35.173533 |

Peak process RSS (maximum of the two runs; includes graph fixture construction): baseline 352.93 MiB, candidate 352.94 MiB.
