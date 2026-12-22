# Installed mixed read/write and process-crash soak

This is a single-node correctness and recovery drill, not a maximum-throughput
benchmark. It exercises the actual installed HTTP launcher with bounded
recorded writes and background yielding WAL maintenance enabled.

## Reproduce

```sh
/path/to/venv/bin/python -I tests/installed_mixed_crash_soak.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 32768 --seconds 40 --rounds 3 --rate 2
```

The run on 2026-12-22 used the native source tree at
`f0a2c44cf979bdef5c9832dde6b1bbb1f064b882` and the matching installed
Python wheel. Native binary SHA-256:
`0960f8d719bc7dd8f4b496f521ae3e5b2c260a33cfff763e7c0c591e8e5efe8d`.
Environment: isolated Linux x86-64 cloud, numeric loopback, disposable
synthetic catalog. See [the raw JSON](p3-installed-mixed-crash-soak.json).
The three 40-second workload windows exclude setup, restart, receipt
reconciliation, offline verification and backup/restore.

| Round | Acknowledged writes | Confirmed reads (two readers) | Unread response: commit found on restart | WAL compactions | Read p95 range (ms) | Write p50 (ms) |
|---|---:|---:|---|---:|---:|---:|
| 1 | 80 | 629 | No | 10 | 137.406–144.422 | 30.195 |
| 2 | 80 | 595 | No | 10 | 149.216–151.614 | 42.951 |
| 3 | 80 | 633 | Yes | 10 | 100.827–113.530 | 41.556 |

All 240 acknowledged writes survived three process-group SIGKILL events.
Three additional writes had their replies deliberately left unread: two were
absent at reopen, one already committed. Resubmitting each identical key and
body converged to exactly 243 recorded batches, without corrupting or
duplicating the ledger. There were 1,857 confirmed snapshot queries, three
reader transport losses at intentional crash boundaries, zero observed busy
responses and zero confirmed precommit conflicts in this run. Each round
verified the exact live RDF and catalog generation after reopening.
Thirty background compactions were observed before the crash boundaries,
with zero timeout/failure counters. This is a count of observed completed
maintenance passes, not a claim about unfinished work at process death.

The final backup/restore contained exactly 33,019 quads and all 243
recorded request receipts. Its sorted RDF SHA-256 matched the live catalog:
`2a8447f04adb3520f2dcc79352e69933bacec5ccffa9f4797fc4d88649873276`.

The readers verify that a stable point and both transaction witnesses are
from one snapshot. The test uses a single serial writer and does not
measure maximum transaction throughput. Percentiles are reported only
when the sample counts meet the existing benchmark thresholds. The result
does not establish a production SLA, an exact crash instruction boundary,
storage-device failure recovery, power-loss durability, or distributed
availability. The short CI profile checks correctness without treating its
timings as performance evidence.
