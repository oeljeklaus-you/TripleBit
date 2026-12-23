# Named graph replay reuse under same-graph concurrent writes

This is a workload-level comparison of two already available configurations,
not a write engine change. Use the same installed service and native binary,
65,536 static points, eight rotating epoch witnesses, a separate empty
registered graph, and two reversed arms. Each has two readers offering six
requests per second each and one writer offering two durable recorded
transactions per second, for 60 seconds. The writer deletes eight triples
and inserts eight replacements plus one ledger marker at each epoch.
The read checks the current point value and identical epoch witnesses.
Each configuration runs auto WAL maintenance with threshold 32, the same
workspace, worker count, and admission policies. The experimental arm adds
`--dataset-scope-named-reads --dataset-reuse-named-reads`; the control does
not enable these flags.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/triplebit /path/to/triplebit-serve --items 65536 --seconds 60 \
  --read-rate 6 --write-rate 2 --threshold 32 --compare-named-reuse
```

## Observation (one shared ext4 Linux cloud host)

| Trial and order | Configuration | Reads / 720 | Writes / 120 | Read p50 / p95 ms | Write p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| 0 first | Unscoped | 720 | 120 | 13.782 / 47.622 | 47.133 / 101.810 |
| 0 second | Named reuse | 717 | 120 | 65.159 / 183.219 | 67.358 / 219.490 |
| 1 first | Named reuse | 718 | 120 | 61.612 / 158.672 | 72.998 / 208.243 |
| 1 second | Unscoped | 719 | 120 | 18.285 / 74.020 | 64.745 / 167.032 |

Latency is dispatch to completion. Neither pair completed identical offered
read traffic, so these are **not matched latency comparisons**. All 480
recorded writes were acknowledged, the exact dataset was independently
reopened in every arm (65,664 quads, same SHA-256), and all receipts were
verified. The unscoped arms missed one read between them; the named reuse
arms missed five. No maintenance failure occurred. [Complete evidence](p2-named-reuse-mixed.json).

For this synthetic same-graph write workload, opt-in named replay reuse
is not preferable: observed median and tail read service time were worse
in both orders, and read-slot completion was not improved. The result is
consistent with the full component fingerprint checks needed for safe
reuse, but this run does not isolate their CPU cost or prove their cause.
Keep the default unchanged; verify selected workload and integrity before
enabling experimental reuse. Scope-only versus scope+reuse should be
isolated in future measurements, and large-base hashing can be optimized
only if every byte remains covered and native corruption checks remain
intact. This is not a production SLA or competitor comparison.
