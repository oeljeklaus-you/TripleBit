# Fixed offered load with recorded writes and automatic WAL maintenance

This is a diagnostic follow-up to the [ten-minute crash recovery
drill](p3-installed-mixed-crash-soak-10min.md), not a speedup claim.
Both arms use the same installed native CLI and bare Python wheel,
coordinated bounded writes, durable recorded request IDs, the identical
copied checkpointed catalog (65,536 static points and eight witnesses)
and 4 workers. No durability configuration changes between arms. The
only intended treatment is the optional background WAL compactor
(8 segments, 1-second interval, 5-second native timeout) versus off.

```sh
taskset -c 4-7 /path/to/venv/bin/python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 65536 --seconds 60 --read-rate 6 --write-rate 2
```

The runner offers two independent readers at six slots/s each, one
writer at two slots/s, and four 60-second arms in two reversed orders.
It records both scheduled-to-completion and dispatch-to-completion
latency, every skipped slot and HTTP refusal; a lost write response is
never retried. Each read verifies a stable point and both epoch
witnesses from one snapshot, with nondecreasing epochs per reader.
Every arm verifies exact reopened RDF, highest write epoch, every
individual receipt and its insert/delete counts after a fresh service
start. A prior small functional smoke (64 points, 5 seconds, two reads
per client/s and two writes/s) passed both reversed pairs, with all
20 reads and ten recorded writes per arm confirmed.

The measured 2026-12-22 run used native revision
`0ad62bec162818b452a933a49c95cee5ac1922c3` (native unchanged from
`03ae830`) and the installed wheel. The benchmark itself is new.
The native and fixture script digests, source tree, wheel and complete
observations are in [raw JSON](p2-recorded-wal-fixed-load.json).
CPU affinity was restricted to logical CPUs 4–7, not exclusive
cores; the host was shared, and its 1-minute load average varied
substantially. Each arm offered 720 reads and 120 writes.

| Trial | Mode | Confirmed reads | Confirmed writes | Read p95 ms | Write p95 ms | WAL segments at reopen | Host load (start→end) |
|---:|---|---:|---:|---:|---:|---:|---|
| 0 | Off | 713 | 119 | 102.489 | 157.226 | 119 | 0.35→0.73 |
| 0 | Auto | 396 | 94 | 1024.045 | — | 6 | 0.75→2.90 |
| 1 | Auto | 470 | 103 | 798.311 | 1229.265 | 3 | 2.75→4.98 |
| 1 | Off | 389 | 83 | 904.840 | — | 83 | 4.66→5.04 |

Latency columns are scheduled-to-successful-completion percentiles; an
em dash means fewer than 100 successful measurements. No busy, conflict,
lost-response, maintenance failure or maintenance timeout was observed.
Every uncompleted offered slot was skipped before dispatch. The four
arms recovered their own exact 119, 94, 103 and 83 receipts, respectively
(and 65,663, 65,638, 65,647 and 65,627 quads). The auto arms completed
9 and 11 WAL compactions, deferred 6 and 5, leaving 6 and 3 segments;
the off arms did not compact. All four arms passed their individual
correctness and reopen checks.

**Neither pair is a matched workload result.** Completions and hence
final datasets differed, and host load was different across the arms.
The first pair shows worse observed auto tails; in the reversed pair
auto completed more reads and writes than off and had lower read p95.
We cannot infer the compactor caused the tails, declare a faster arm,
or infer a production threshold from these runs. The confirmed reduction
in WAL depth is implementation evidence, not a matched latency win.
To isolate the cause, instrument maintenance active/time and outcomes,
and repeat with process CPU accounting and comparable resource load.
Then tune bounded maintenance or request admission based on actual
overlap, not by disabling durable writes.
