# Range guard cache expansion experiment (not retained)

The narrow integer range guard on one immutable disk BGP already has a fixed
64-entry exact-ID cache. The first candidate expanded to a charged 1,024-entry
PMR vector (approximately 12 KiB) when the algebra workspace was at least 4 MiB.
The second candidate attempted the same growth only after 64 cache misses,
retained previously cached IDs and used a power-of-two slot mask. Both kept
64 entries for smaller workspaces or failed optional allocation. Neither
changed stored data, filter semantics, or out-of-profile evaluation.

Same base native `e43b60a`, 64 MiB HTTP workspace, one worker, serial loopback
client, CPU affinity 4–7, `/tmp` tmpfs, untimed Jena 5.4.0 exact result oracle.
Identical per-pair snapshots, input hashes and nonempty bags. 50 timed requests
per arm, two reversed launch orders per fixture: 600 per candidate, 1,200 in
all. All timed and warm-up bags match the independent oracle. The distributed
997-value fixture is the existing reference numeric join; repeated-16 uses the
same graph shape. Complete request p50/p95 milliseconds:

| Candidate | Triples | Fixture | Pair | Baseline p50/p95 | Candidate p50/p95 |
|---|---:|---|---|---:|---:|
| Upfront | 999,999 | distributed-997 | A/B | 130.056/326.048 | 108.112/206.954 |
| Upfront | 999,999 | distributed-997 | B/A | 116.544/148.046 | 107.677/163.141 |
| Upfront | 294,912 | repeated-16 | A/B | 33.519/47.830 | 31.610/49.316 |
| Upfront | 294,912 | repeated-16 | B/A | 27.323/45.874 | 31.490/41.592 |
| Upfront | 294,912 | distributed-997 | A/B | 37.779/55.780 | 34.423/51.476 |
| Upfront | 294,912 | distributed-997 | B/A | 33.967/50.214 | 35.123/45.739 |
| Lazy | 999,999 | distributed-997 | A/B | 113.578/204.828 | 123.261/227.295 |
| Lazy | 999,999 | distributed-997 | B/A | 117.704/150.623 | 134.695/185.622 |
| Lazy | 294,912 | repeated-16 | A/B | 27.692/37.795 | 32.433/58.059 |
| Lazy | 294,912 | repeated-16 | B/A | 34.292/115.530 | 29.601/42.300 |
| Lazy | 294,912 | distributed-997 | A/B | 35.501/48.609 | 32.995/48.442 |
| Lazy | 294,912 | distributed-997 | B/A | 37.389/53.160 | 38.860/60.410 |

The upfront candidate improved both million-triple medians but had mixed
small-fixture results and a worse million-triple tail in one order. The lazy
candidate worsened both million-triple medians (8.5% and 14.4%) and tails.
Shared host variation, cache behavior and allocator overhead are not isolated
here, so no general speedup or memory-overhead claim is warranted.
**Both product candidates were reverted.** Candidate engine, 71 CLI and
installed HTTP regressions passed. Retain the independent exact result bag
regression across available query workspaces and the million-triple driver
option. The original fixed cache and budget remain unchanged.

[Upfront raw samples](p2-range-cache-expanded-experiment.jsonl) and
[lazy raw samples](p2-range-cache-lazy-experiment.jsonl).
