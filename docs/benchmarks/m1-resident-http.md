# Experimental resident HTTP traversal (M1)

Measured on 2026-12-08, Apple M2 arm64, 8 GiB, macOS 26.3.1, with the
same pinned 10M patent citation graph and exact 144-case corpus as
[M0](memory-traversal.md). These results apply to default-graph shortest
paths with the explicit indexed predicate. They are not generic SPARQL,
production concurrency, or write performance results.

Two runs per mode, in disk/resident/resident/disk order. Each run exercised the
same 144 cases once for warm-up, then measured 288 serial loopback requests.
Timing includes the HTTP round trip and JSON decode, not worker build. All
measured responses were verified against the corresponding native status,
path order, RDF terms, and examined-edge count. Responses also had to identify
the intended disk or memory route. The worker runs remained version-pinned.

| Mode | Run | p50 (ms) | p95 (ms) | p99 (ms) | Observed start until first memory response (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Disk | 1 | 43.83 | 215.62 | 258.08 | — |
| Resident | 1 | 7.27 | 9.90 | 11.84 | 4.42 |
| Resident | 2 | 7.19 | 9.17 | 11.17 | 3.82 |
| Disk | 2 | 32.74 | 105.70 | 120.32 | — |

Disk latency varied across the two runs. Do not extrapolate the ratio or compare
it as a paired measurement with the earlier M0 run. Raw timings:
[HTTP M1 measurements](../../experiments/memory/http-m1-measurements.txt).

The engine and existing HTTP/SDK suites passed. The targeted HTTP suite
covered route/payload parity, concurrent requests, real commit invalidation,
stale-token rejection, cancellation and timeout fallout to disk. A headless
Chrome session executed three shortest-path requests through the actual
workbench; each was served by the resident worker and rendered the same path.

M1 is opt-in and unreleased. After a committed version changes, the old index
does not serve current requests. Disk fallback continues until a clean
snapshot is used at restart; automatic rebuild and atomic version replacement
are M2. The helper leaves the write, WAL and recovery paths unchanged.
See the [reproduction instructions](../../experiments/memory/README.md#m1-opt-in-resident-http-traversal).
