# Exact-object prebinding over loopback HTTP

The existing [native comparison](../benchmarks.md#disk-object-prebinding-without-predicate-statistics)
checks whether one exact IRI can be prebound in a disk-reader join without
predicate statistics. This experiment checks the same predicate, filter and
default graph through a real managed HTTP worker. No service code or defaults
changed for this measurement.

## Reproduce

Build the two native revisions with the same compiler and flags. The before
revision is the sole parent of the after revision; the native change is in
the query algebra, not the HTTP transport.

- Before: `0554c6e20886324cd5f079135263e4a65c4e1fe3`.
- After: `f183f46bb60f4c1e5e7ffde7ab30ecc17721b825`.
- Current correctness-only smoke: `ff7f5bb2092a7b55a39654ffef9bf4f1e53c093a`.

Use one CPU allowed by your host, the same Python HTTP server checkout for
both native binaries, and a verified Jena distribution:

~~~sh
taskset -c 0 python3 tests/benchmark_http_object_prebinding.py \
  /path/to/before/triplebit /path/to/after/triplebit \
  --current /path/to/current/triplebit --jena-bin /path/to/apache-jena-5.4.0/bin
~~~

Repeat with `--reverse` to reverse the first binary in each pair and the
rare/hot workload order. The sample uses AMD EPYC 7763, one logical CPU,
ext4, GCC 14.2.0 `-O2`, and two otherwise identical read-only loopback
services, each with one worker and a 1 MiB disk-reader workspace. It uses
regular managed disk reads: the separate default-graph-only shortcut is
not needed and does not apply to this filter expression.

Both workers read the same 102,523-triple checkpoint within each run,
with no concurrent writes and an unchanged verification receipt afterward.
The native SELECT profile checks the expected prebinding marker on each
binary. It counted **13,328 → 155** scanned rows for the rare IRI and
**13,328 → 3,072** for the hot IRI. Each measured HTTP response is compared
to a deterministic RDF bag or Boolean independently verified using Jena
TDB2; an absent IRI is checked outside timing. The optional current
binary is a correctness smoke test only.

## Measured results

Each run has four warmup pairs and 30 measured alternating pairs per
case. The table gives the range across the two run orders, with values in
milliseconds. The HTTP timer covers the request through receipt of the
full body, excluding client JSON decoding and oracle checks. The full
[raw samples and worker metric deltas](p2-http-object-prebinding.json)
include p50, p95 and p99, where p99 of 30 observations is the maximum.

| Request | Before HTTP p50 | After HTTP p50 | Before HTTP p95 | After HTTP p95 |
| --- | ---: | ---: | ---: | ---: |
| Rare GET SELECT, 16 rows | 69.00–73.26 | 5.48–5.80 | 82.57–85.43 | 7.37–10.01 |
| Hot GET SELECT, 1,024 rows | 82.35–82.85 | 65.53–65.62 | 88.28–101.69 | 70.79–79.70 |
| Rare POST ASK, true | 1.04–1.08 | 1.09–1.14 | 1.42–1.54 | 1.40–1.52 |
| Hot POST ASK, true | 1.05–1.08 | 1.06–1.08 | 1.46–3.03 | 1.38–1.49 |

Rare SELECT's p95 was **8.3× and 11.6×** faster in the paired runs; hot
SELECT's p95 improved **about 20%** in each. For rare SELECT the mean
server worker duration went from **69.25–73.65 ms** to **4.55–4.79 ms**,
while mean queue delay stayed below **0.06 ms**. These are separately
measured server aggregates, not subtracted or summed percentiles. The
ASK cases show no stable p50 gain and no consistent p95 gain across the
two orders. They confirm Boolean behavior, not that the SELECT probe's
prebinding strategy must also be used for ASK.

This supports the existing optimization for these warm, read-only,
selective GET SELECT requests. It does not estimate concurrent throughput,
cold I/O, network latency outside loopback, or performance versus Jena or
other engines. Jena was an untimed correctness reference.
