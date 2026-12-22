# Bounded recorded receipt page pre-staging: fixed offered load

Local Linux/ext4 synthetic experiment (2026-12-22). Baseline
`e0e280c1b758cb86dbe8d8bffba9758c3cf72b26` (WAL pre-staging),
candidate `0578e70718ea35b2144f78d09d48572bc74f4208` (also stages
paged receipts), both using the same installed HTTP wheel, bounded DATA,
durable recorded writes, coordinated writers, disk reads, four workers,
64 MiB workspace and auto WAL maintenance threshold 32. No fsync or
receipt checks were disabled.

Run with the same starting dataset copied for each arm:

```sh
TMPDIR=/path/to/ext4 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/candidate/triplebit /path/to/venv/bin/triplebit-serve \
  --baseline-binary /path/to/baseline/triplebit --threshold 32 \
  --items 8192 --seconds 30 --read-rate 6 --write-rate 4
```

Two readers; 360 read and 120 write offers per arm. Each arm reopened
the dataset and verified its own exact RDF and every acknowledged
receipt. Offered completion was not matched; the full final RDF differs
when the number of successful writes differs. Do not interpret latency
differences as a controlled speed ratio.

| Pair | Binary | Reads completed | Writes completed | Receipts verified | Read p95 ms | Write p95 ms |
|---|---|---:|---:|---:|---:|---:|
| A/B | Baseline | 324/360 | 101/120 | 101 | 366.920 | 707.484 |
| A/B | Candidate | 351/360 | 112/120 | 112 | 209.434 | 512.248 |
| B/A | Candidate | 335/360 | 106/120 | 106 | 323.267 | 479.456 |
| B/A | Baseline | 294/360 | 84/120 | 84 | 470.909 | unavailable (<100 observations) |

A preceding 65,536-item run with 60 seconds, two readers at 6/s and one
writer at 2/s completed only its first pair before the executor
disconnected: baseline 700/720 reads, 118/120 writes; candidate 648/720
reads, 111/120 writes. Every successful receipt and each arm's exact
reopened RDF were checked. This result points in the opposite direction
from the smaller test; neither pair completed all offers. No reliable
overall speedup or regression percentage can be inferred. The
deterministic engine concurrency tests independently establish that
old-catalog readers can make progress while receipt pages are staged,
and a stale catalog cannot publish its prepared pages.
