# Keep bounded concurrent writes during managed WAL-only compaction

Baseline: `e15e033`. Each run seeds 300 durable two-graph marker transactions
on the pinned managed fixture. A second thread commits 12 more transactions
after compaction has staged but before publication. The baseline refuses
the changed catalog; the candidate can preserve compatible appended batches.
A single writer then commits 120 more transactions, four edits each, with the
same 4 MiB writer budget. The maintenance scope uses 64 MiB per graph.

| Edges | Variant | Maintenance (ms) | WAL segments after maintenance | Post-maintenance edits/s | Write p95 / p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000,000 | base | 239.89 | 626 | 195.35 | 23.93 / 28.49 |
| 1,000,000 | candidate | 231.35 | 4 | 625.90 | 9.08 / 10.76 |
| 10,000,000 | base | 278.82 | 626 | 164.22 | 35.84 / 50.16 |
| 10,000,000 | candidate | 262.80 | 4 | 596.70 | 9.74 / 11.48 |

Both variants acknowledge the 12 staged and 120 later writes. Every run
matches the independent sorted N-Quads digest on reopen and leaves the
base files byte-for-byte unchanged. The staged pause is intentional and
included in maintenance time; this is not a wall-clock comparison under an
arbitrary continuous multiwriter load. A structural change or a tail beyond
256 source segments or the remaining 1 MiB output allowance still refuses
publication without losing acknowledged transactions.

The engine tests cover ordered appends, unrelated graphs, structural
replacement, and overflow. The fault probe in
`tests/managed_wal_overlap_fault.cpp` covers real ENOSPC with no or one
free page, and SIGKILL before and after HEAD while preserving an appended
batch after a net-zero prefix. Run each fault mode (`zero`, `one`, `before`,
`after`) on a fresh, dedicated Linux 8 MiB tmpfs.

Use `tests/l3_managed_wal_overlap_probe.cpp` linked separately to each
build as `probe-base` and `probe-candidate`, plus the original
[disk writer probe](l3-managed-disk-wal-term-cache.md) as `seed-probe`. Link
with the same includes (`-Iinclude -Isrc`) and core object flags.

```sh
python tests/l3_managed_wal_overlap.py "$FIXTURES" "$BASE" "$CANDIDATE" "$TOOLS" "$OUT"
```

[Raw samples and digests](l3/managed-wal-overlap.json).
