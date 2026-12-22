# Installed 100,000-point mixed read/write and process-crash drill

A larger-catalog correctness rerun on the current native and HTTP source
after the disk write, inventory deadline and HTTP body deadline changes.
This complements the [ten-minute smaller-catalog drill](p3-installed-mixed-crash-soak-10min.md);
it is not a paired performance comparison.

```sh
/path/to/venv/bin/python -I tests/installed_mixed_crash_soak.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 100000 --seconds 60 --rounds 3 --rate 2
```

Run 2026-12-22 UTC on Linux x86-64 cloud, disposable synthetic catalog,
numeric loopback, the installed bare wheel (no RDF extra). Native binary
was built from `1bef85a658ab0fd9d4da6f1a2a3ba983c9bf414c`; the
matching HTTP change and native source tree are at
`1c8c49a98139222356963cbb7ef7980cd6325d61`. Artifact hashes and raw
observations are in [JSON evidence](p3-installed-mixed-crash-soak-100k.json).
Exit 0. The three 60-second windows exclude initialization, restart,
receipt reconciliation, full verification and backup/restore.

| Round | Acknowledged writes | Confirmed reads | WAL compactions | Read p95 range (ms) | Write p95 (ms) |
|---:|---:|---:|---:|---:|---:|
| 1 | 120 | 1,064 | 14 | 86.268–88.359 | 161.734 |
| 2 | 120 | 778 | 13 | 178.430–183.464 | 292.888 |
| 3 | 120 | 771 | 14 | 189.904–198.747 | 392.797 |

All 360 acknowledged writes survived three intentional process-group SIGKILL
events. Two of the three deliberately unread replies lacked a committed
receipt at reopen; one was already committed. Resubmitting each original
request ID and body converged to exactly 363 recorded batches. There were
2,613 confirmed snapshot reads and five reader transport losses at intentional
crash boundaries, with no busy responses or confirmed precommit conflicts.
There were 41 observed completed WAL compactions (10 deferrals, 115 skips,
zero failed and timeout counters). The counters do not include unfinished
maintenance work at process death.

Each round verified the exact reopened RDF and catalog generation. The
final backup/restore held all 363 durable receipts and exactly 100,371 quads,
with matching sorted RDF SHA-256:
`9ecadf87bada4f433939079253fced51615a629f0011fec2231227655b8aa2f3`.

This is a single-writer, two-reader workload at a target two writes per
second, not maximum throughput. Tail latency increased during the three
windows and is not a production SLA or an isolated comparison with earlier
runs. P99 remains omitted below the measured sample threshold. Process
termination and exact recovery do not establish power-loss durability,
storage-device failure recovery or multi-node availability.
