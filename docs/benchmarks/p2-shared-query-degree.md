# Reuse checked base degrees between join planning and scans

For fixed-predicate disk joins of 2–32 patterns, the planner already uses a
bounded exact base-degree cache. The cursor now borrows that same join-local
cache, keyed by graph view, direction, endpoint and predicate. A hit reuses
an already checked base-index record; misses and collisions use the original
checked lookup. Neither WAL adjustments nor final estimates are cached.
Uncached scans retain the original path, and no cache crosses a graph or
query. No file-format or durable-write change. The internal cursor gained a
borrowed pointer, so the native engine and tests were rebuilt in full.

Same source corpus, one immutable snapshot per comparison, CPU affinity 4–7,
`/tmp` tmpfs, 64 MiB query workspace, loopback HTTP with one worker per server.
Baseline native SHA-256 `3243a19e2b6333cf5e2dde285adae101fa297bd9c82b969e24a1b7ac51a7045b`;
candidate `75265fdd25f1eb0b20638449582880d4a28d24f17fc8756a7848a099c1e64b6e`.
Independent untimed Jena TDB2 5.4.0 oracle. All 1,600 timed result bags and
warmups, input hashes and final unchanged snapshots verified. Engine,
71 CLI commands and installed HTTP tests passed, including actual scan-cache
reuse, both directions, absent keys, committed WAL, pinned old view and
checkpoint reopen. Whole HTTP request p50/p95 in milliseconds:

## Initial sequential ABBA, 50 samples per shape and arm

| Triples | Numeric anchor (rows) | Order | Base p50/p95 | Candidate p50/p95 | p50 reduction |
|---:|---|---|---:|---:|---:|
| 999,999 | 42 (494) | A/B | 122.604/362.111 | 93.516/159.517 | 23.7% |
| 999,999 | 42 (494) | B/A | 110.842/154.035 | 97.702/153.463 | 11.9% |
| 294,912 | 42 (146) | A/B | 34.391/58.207 | 31.976/54.184 | 7.0% |
| 294,912 | 42 (146) | B/A | 34.184/55.874 | 33.292/48.628 | 2.6% |

## Held-out anchors, sequential ABBA, 25 samples per shape and arm

| Anchor (rows) | Order | Base p50/p95 | Candidate p50/p95 |
|---|---|---:|---:|
| 42 (494) | A/B | 121.443/150.886 | 129.771/258.473 |
| 500 (692) | A/B | 133.306/278.366 | 160.291/558.227 |
| 996 (345) | A/B | 137.068/236.092 | 145.573/298.570 |
| 42 (494) | B/A | 161.660/230.805 | 181.691/310.879 |
| 500 (692) | B/A | 144.888/190.630 | 172.834/333.779 |
| 996 (345) | B/A | 143.249/169.854 | 110.020/135.376 |

These results contradict the initial measurement. The point control even
changed from 3.742 to 8.442 ms median in the first order, and 3.378 to
2.359 ms in the second, despite no applicable join cache in that shape.
Host and time-of-run effects cannot be separated from engine effects in the
sequential run. We retained these observations rather than discarding them.

## Interleaved read-only comparison, 25 samples per shape and arm

Two local servers share the same immutable snapshot. Requests are strictly
serial, alternating which engine goes first each repetition, with reversed
server startup order in the second run. This controls for more temporal
drift than the sequential benchmark but is still a nonexclusive host.

| Anchor (rows) | Startup | Base p50/p95 | Candidate p50/p95 | p50 reduction |
|---|---|---:|---:|---:|
| 42 (494) | A/B | 119.508/206.832 | 95.174/143.393 | 20.4% |
| 500 (692) | A/B | 112.923/168.877 | 89.901/148.525 | 20.4% |
| 996 (345) | A/B | 110.251/203.718 | 88.789/131.462 | 19.5% |
| 42 (494) | B/A | 109.886/154.482 | 91.766/136.233 | 16.5% |
| 500 (692) | B/A | 121.556/162.185 | 93.248/204.171 | 23.3% |
| 996 (345) | B/A | 111.437/138.894 | 86.899/127.985 | 22.0% |
| Point control (1) | A/B | 2.733/9.113 | 2.726/5.604 | 0.2% |
| Point control (1) | B/A | 2.460/6.659 | 2.413/6.449 | 1.9% |

All six interleaved numeric-join medians improved (16.5–23.3%), while point
medians were essentially unchanged. Five numeric p95 observations improved;
the second center-anchor p95 worsened from 162.185 to 204.171 ms. The
interleaved result and independent exact reuse regression justify retaining
this narrowly scoped optimization, not a uniform tail improvement, maximum
throughput claim or speedup across all queries. These are read-only tmpfs
experiments, not durable-write, physical-device or production benchmarks.

Reproduce the initial arms with `tests/benchmark_group_id_count.py BASE CANDIDATE JENA_BIN --items 222222 --samples 50 --case numeric_join`
(and `--items 65536` for the smaller scale). The held-out comparison adds
`--anchors 42 500 996 --samples 25`; the interleaved version adds
`--interleaved`. Raw: [million](p2-shared-query-degree-million.json),
[small](p2-shared-query-degree-small.json), [anchors](p2-shared-query-degree-anchors.json),
[interleaved](p2-shared-query-degree-interleaved.json).
