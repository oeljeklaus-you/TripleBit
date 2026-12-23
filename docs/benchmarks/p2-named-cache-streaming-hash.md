# Streaming component fingerprint for scoped replay reuse

The replay cache previously chained SHA-256 of each 8 KiB payload block
with the preceding hexadecimal hash. It now streams SHA-256 over exactly
the same bytes, using one digest context and a raw 32-byte fingerprint.
The fingerprint is in-process only; no persisted formats, integrity CRCs,
component stamps, version pins or second-pass validation are changed.

Run the existing exact-result benchmark with the pre-change and candidate
native binaries on the same host:

```sh
TMPDIR=/path/to/ext4 taskset -c 4 python3 tests/benchmark_named_cache_unrelated.py \
  /path/to/baseline --candidate /path/to/candidate --items 65536 \
  --depth 32 --samples 120 --repeats 2
```

65,536 stable graph points, 32 rotating hot-graph triples, 32 WAL segments,
and a separate graph updated between samples. Each arm checks every
query result, alternates invocation order, measures both the first read
after an unrelated commit and the repeat read at the same version, and
independently compares the full 65,569-quad export. The Linux host was
shared with regression testing; workers used one pinned CPU.

| Round | Binary | After commit p50 / p95 (ms) | Repeat p50 / p95 (ms) | Worker CPU (s) |
|---|---|---:|---:|---:|
| 0 | Baseline | 41.518 / 104.284 | 40.205 / 116.988 | 11.97 |
| 0 | Streaming | 33.160 / 81.260 | 31.080 / 80.473 | 9.46 |
| 1 | Baseline | 41.110 / 107.659 | 42.264 / 109.609 | 11.73 |
| 1 | Streaming | 34.091 / 113.865 | 36.385 / 90.008 | 10.09 |

Both rounds returned identical query results and full RDF, and all 960
timed queries completed. Median-of-round medians improved by 18.6% after
unrelated commits and 18.2% on repeat reads. Worker CPU fell by 17.5%.
The first-read p95 increased in round 1; this is not a consistent tail
latency claim. The workload isolates an opted-in cache with a largely
unchanged hot graph, not sustained concurrent same-graph writes or an
unscoped production workload. Default service flags remain unchanged.
[Raw results, binary SHA-256 and affinity](p2-named-cache-streaming-hash.json).
