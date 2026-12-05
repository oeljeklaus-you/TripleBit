# Compact a managed WAL without rewriting the base

Two named/default graph fixtures use the pinned S3 data and 300 sequential
two-graph marker replacements. Starting state has 602 durable WAL segments.
Both modes use identical input copies and a 64 MiB per-graph workspace.
Post-maintenance prepare samples are 100 identical transactions rolled back
before publication; they do not measure fsync or concurrent throughput.

| Edges | Mode | Maintenance wall time (ms) | WAL segments after | Median prepare before / after (ms) |
| ---: | --- | ---: | ---: | ---: |
| 1,000,000 | wal-only | 22.80 | 2 | 12.00 / 0.10 |
| 1,000,000 | full | 1359.01 | 0 | 12.00 / 0.17 |
| 10,000,000 | wal-only | 126.84 | 2 | 12.17 / 0.11 |
| 10,000,000 | full | 7745.60 | 0 | 12.17 / 0.18 |

Both modes independently match sorted N-Quads after reopen. WAL-only leaves
the base files byte-for-byte unchanged and writes only the surviving edits.
This fixture consists of repeated replacements; workloads with many net
inserts or deletions may exceed the 1 MiB bound and need a full checkpoint.
WAL-only also rejects a concurrent catalog change; the timings above are
not a claim about completing during a continuous writer burst.

Reproduce with the managed seed fixtures and two C++ probes described in
[the disk replay benchmark](l3-managed-disk-wal-term-cache.md). Make sure
`TOOLS` contains `probe` (`l3_disk_replay_probe.cpp`) and `prepare`
(`l3_disk_replay_prepare.cpp`), linked to the same checkout. For each scale:

```sh
python tests/l3_managed_wal_only.py "$FIXTURES" "$CHECKOUT" "$TOOLS" "$OUT" 10000000
```

[Raw samples and digests](l3/managed-wal-only.json).
