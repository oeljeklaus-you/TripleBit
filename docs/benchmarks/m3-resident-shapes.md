# Resident HTTP paths by graph shape (M3)

Source-only measurements on 2026-12-10. The engine, HTTP service and helper
were built from [c4707fb](https://github.com/oeljeklaus-you/TripleBit/commit/c4707fb18490f3f025ecee9b4066fb59d3c031b6)
with GCC 14.2.0, `-O2`, Linux x86-64 (AMD EPYC 9V74 VM), and Python 3.12.16.
This is one host and one serial client, not a production or generic SPARQL benchmark.

## Fixture and checks

Each synthetic named graph has 64,000 edges split between two predicates. The
large component is either a binary tree (max out-degree 2) or a hub with 63,936
outgoing edges. The remaining edges are in two smaller, disconnected
components: a two-hop dependency/owner path and a 62-edge tree. A different
named graph contains a direct shortcut excluded from every request.

The first disk-only process establishes the full reference payloads for four
cases: the two-hop path crossing both predicates, a conclusive `unreachable`
after 62 edges, a capped search in the large component (`edge_limit` at 512
edges), and a one-predicate subset (`unreachable` after one edge). Each
subsequent response, including the first and readiness probes, is compared to
the disk response for the same request. Equality covers the snapshot version,
status, ordered RDF edges and examined-edge count. Warm requests explicitly
pin the snapshot version.

Runs launch new loopback services in disk/resident/resident/disk order, per
shape. After one warm-up per case, each process receives 128 serial requests
per case, interleaved in fixed order. Time includes HTTP and JSON decoding.
Percentiles are nearest ranks within each run and observed route. No caches
are dropped; fixture creation and prior requests can warm OS caches. These
numbers are **fresh process**, not cold storage, and do not measure query
distribution, concurrent load, peak build RSS or long-running updates.

## Observations

All 4,096 timed replies matched the disk reference. All 1,536 warmed,
eligible requests to configured services reported `memory`. All 512
one-predicate subset requests to those same services reported `disk`;
their p95 ranged from 4.99 to 6.71 ms, separately from memory-path timings.

Each cell lists the range over two per-mode runs in milliseconds. Memory
columns contain only actual memory hits.

| Shape | Case | Disk p50 / p95 / p99 | Resident p50 / p95 / p99 |
| --- | --- | --- | --- |
| Binary tree | Mixed path | 3.73–4.03 / 5.11–5.85 / 5.69–7.07 | 0.75–0.76 / 1.02–1.17 / 1.33–2.15 |
| Binary tree | Unreachable | 8.17–8.34 / 9.68–11.33 / 10.74–14.43 | 0.69–0.71 / 1.03–1.25 / 1.46–2.23 |
| Binary tree | Edge limit | 30.93–30.99 / 37.29–38.73 / 41.05–44.66 | 0.69–0.72 / 0.98–1.07 / 1.98–2.11 |
| High-degree hub | Mixed path | 3.44–3.58 / 4.29–4.86 / 5.45–6.20 | 0.74–0.80 / 1.49–1.56 / 2.80–2.83 |
| High-degree hub | Unreachable | 7.24–7.38 / 8.85–9.26 / 11.43–19.31 | 0.67–0.71 / 1.01–1.09 / 1.69–2.29 |
| High-degree hub | Edge limit | 4.43–4.53 / 5.72–5.73 / 7.00–17.06 | 0.66–0.73 / 1.02–2.08 / 2.02–4.42 |

| Shape | First HTTP response after process launch, disk / enabled (ms) | First observed memory response after launch (ms) | Ready helper RSS (MiB) |
| --- | --- | --- | --- |
| Binary tree | 76.2–78.6 / 74.0–80.6 | 189.6–200.6 | 5.93–6.00 |
| High-degree hub | 96.1–97.1 / 72.9–77.3 | 190.6–195.7 | 5.93–5.93 |

The initial request on all eight launches used disk; its own round trip
took 4.91–7.48 ms, separate from process startup. Readiness includes a
25 ms sleep between completed probes, alongside scheduling and request time.
RSS is one Linux `VmRSS` sample of the matched helper process just after the
first memory hit. It includes shared pages and is not total service memory,
peak usage, or the 16 MiB index-array budget. Even with the same edge cap,
disk p95 differs substantially between shapes, so a pooled speedup would
hide the workload dependency. These fixtures do not extend the earlier 10M
benchmark to named graphs or constitute release acceptance for M4.

## Reproduce

From the source checkout on Linux (requires `/proc`):

~~~sh
make -j4 -f Makefile -f experiments/memory/Makefile build/triplebit build/memory_worker
python3 experiments/memory/shape_bench.py build/triplebit build/memory_worker > m3-shapes.jsonl
~~~

[Raw JSONL](../../experiments/memory/m3-shape-measurements.jsonl) includes every
timed sample split by route, per-run startup/readiness and the RSS samples.
The script constructs temporary graphs and does not open user datasets.
