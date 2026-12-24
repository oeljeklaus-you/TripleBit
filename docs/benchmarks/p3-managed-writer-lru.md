# Managed canonical writer LRU: reduced checked dictionary probes

2026-12-24 UTC+08, baseline `c9372c7`. Follow-up to the [replay phase
diagnostic](p3-wal-replay-phase-diagnostic.md). The 32-entry exact
resolved-term cache uses global LRU placement only for canonical
managed writer replay. Hashes are hints; a hit still requires the
complete lexical spelling. The scratch remains within the previous
8 KiB combined cache limit and is destroyed at the end of each replay.
Legacy/standalone/read paths keep their existing placement. No file
format, CRC, graph budget, receipt, or fsync change.

## Native paired observations

Same immutable seeds, ABBA at each of 65,536 and 1,000,000 points and
for both unique epoch and repeated-term traces. Each arm issues 64
recorded writes (16 deletes and 16 inserts), checkpoint every 64
outside timing, with exact reopened whole RDF and all receipts checked.
An extra instrumented candidate arm at each scale and trace confirms
the checked base lookup count. All 1,280 receipts and exact RDF passed.
The first non-prestaged commit is excluded only from summaries; the
extra instrumented arms are excluded from timing comparisons.

Per-arm p50/p95, ms:

| Points | Trace | Arm | Open/replay, all depths | Entire write | Open/replay, 48–63 | Entire write, 48–63 |
|---|---|---|---:|---:|---:|---:|
| 65,536 | run | baseline-a | 17.95/55.83 | 50.96/141.75 | 26.66/105.47 | 56.23/141.75 |
| 65,536 | run | candidate-a | 5.67/17.56 | 25.99/80.90 | 8.40/52.46 | 26.80/136.67 |
| 65,536 | run | candidate-b | 8.51/33.63 | 41.36/170.70 | 11.50/33.63 | 39.54/338.71 |
| 65,536 | run | baseline-b | 7.65/15.65 | 24.60/48.67 | 14.79/19.58 | 29.28/42.00 |
| 65,536 | run-reuse | baseline-a | 16.21/37.17 | 47.60/103.97 | 18.84/44.32 | 39.65/112.41 |
| 65,536 | run-reuse | candidate-a | 6.41/34.27 | 48.63/125.24 | 13.49/49.08 | 71.78/128.10 |
| 65,536 | run-reuse | candidate-b | 8.18/38.49 | 53.83/208.71 | 15.26/97.20 | 81.50/387.53 |
| 65,536 | run-reuse | baseline-b | 18.37/52.33 | 59.17/156.48 | 19.73/60.70 | 54.30/88.93 |
| 1,000,000 | run | baseline-a | 15.54/63.72 | 59.30/136.46 | 31.36/69.56 | 93.51/195.95 |
| 1,000,000 | run | candidate-a | 6.25/25.79 | 43.53/164.60 | 17.02/67.08 | 47.01/179.15 |
| 1,000,000 | run | candidate-b | 6.62/22.90 | 46.94/125.67 | 12.01/104.67 | 48.32/340.67 |
| 1,000,000 | run | baseline-b | 9.18/31.26 | 38.53/142.43 | 20.15/56.42 | 56.27/161.70 |
| 1,000,000 | run-reuse | baseline-a | 12.54/41.67 | 52.60/130.96 | 21.60/610.41 | 58.55/675.16 |
| 1,000,000 | run-reuse | candidate-a | 5.29/23.97 | 53.70/175.45 | 9.42/40.78 | 77.80/249.42 |
| 1,000,000 | run-reuse | candidate-b | 4.57/43.23 | 53.45/204.48 | 9.23/218.55 | 109.34/757.24 |
| 1,000,000 | run-reuse | baseline-b | 9.80/23.21 | 31.11/67.36 | 13.54/24.06 | 38.19/67.51 |

At depths 48–63 the candidate reduced actual base lexical probes
from median 458.5 to 73.5 in the unique trace (84.0% fewer) and from
502 to 21 in the repeated trace (95.8% fewer), in both scales. All
eight matched deep-WAL open/replay p50 comparisons improved. On the
million-point graph the unique trace's median improved 31.36→17.02 ms
and 20.15→12.01 ms; repeated trace 21.60→9.42 ms and 13.54→9.23 ms.
These are local phase reductions, not an end-to-end write or throughput
claim. Full write medians and tails are mixed, and in several repeated
trace deep-WAL arms the total latency worsens despite the local reduction.
Shared-host scheduling/storage drift is substantial.

[Exact native raw samples and binary hashes](p3-managed-writer-lru-native.json.gz).

## Installed service mixed read/write check

The exact same installed HTTP wheel and shared seed of 65,536 points;
four workers, 64 MiB, two readers offering two reads/s each and one
writer offering two fenced recorded writes/s, 45 seconds per arm.
The same native write durability and receipt verification are enabled
throughout. Threshold 4,096; zero maintenance compactions. Baseline
first then candidate, reversed in the second trial. Due-to-completion
latency, ms:

| Trial | Arm | Reads completed / offered | Writes completed / offered | Read p50 / p95 | Write p50 |
|---|---|---:|---:|---:|---:|
| 0 | baseline | 180/180 | 90/90 | 39.571 / 240.958 | 49.951 |
| 0 | candidate | 180/180 | 90/90 | 21.811 / 103.242 | 23.636 |
| 1 | candidate | 176/180 | 87/90 | 15.668 / 130.467 | 18.143 |
| 1 | baseline | 180/180 | 90/90 | 25.018 / 115.992 | 35.456 |

All 357 acknowledged writes were reopened with the exact receipts and
each final graph matched its acknowledged epoch. Trial 0 completed equal
work and had a lower candidate write median; trial 1 is **not matched**:
the candidate missed four read slots and three write slots, so the
observed latency distributions cannot establish a comparable gain.
The harness intentionally does not report write p95 for fewer than 100
completed observations. The read path was not changed, so the read
latency improvement in trial 0 alone is not causal evidence. Keep this
candidate for the deterministic probe reduction and repeated native
deep-WAL replay gain, not for a claimed general sustained-write,
read-tail or throughput improvement. Full native-engine, 71 CLI,
installed HTTP and guarded HTTP/Python SDK regressions passed.

[Raw installed-service observations](p3-managed-writer-lru-http.jsonl).
