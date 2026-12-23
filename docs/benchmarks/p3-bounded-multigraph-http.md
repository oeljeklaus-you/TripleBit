# Recorded multi-graph HTTP writes with concurrent reads and WAL compaction

This matched, disposable same-host loopback comparison follows the native
[multi-graph result](p2-bounded-multigraph-data.md). Two registered named
graphs hold 131,088 triples: 65,536 immutable points and eight mutable
epoch triples per graph. Both installed services use the same opt-in
bounded DATA, 64 MiB configured workspace, recorded receipts, coordinated
writers, disk reads, authorization, four workers and a 16-entry queue.
The baseline uses the ordinary path for multi-graph DATA; the candidate
uses bounded per-graph shares. Each arm copies the same checkpointed
catalog and starts with zero used of 1,024 receipt slots.

Over 48 seconds, one writer offers 24 atomic updates (16 deletes and 16
inserts per request) at two-second intervals. Two readers each offer 96
cross-graph queries at 2 Hz, checking stable data, equal epochs across the
graphs and nondecreasing epochs per reader. Two scheduled WAL-only
compactions use `--yield-to-writes --with-receipt`. Missed slots are never
retried within the offered schedule. Each arm checks acknowledged receipts,
missing IDs, the combined write/compaction version chain, exact reopened
N-Quads, and replay without moving HEAD.

```sh
python3 tests/benchmark_bounded_multigraph_http.py /path/to/baseline/triplebit /path/to/candidate/triplebit /path/to/installed/triplebit-serve --items 65536 --writes 24 --write-interval 2 --read-rate 2
```

## Matched traffic results

All four arms completed all 24 writes and 192 reads. No missed slot, busy
refusal, conflict or transport loss occurred. All eight compactions
published. All 96 receipts and 768 reads reconcile to the expected
epochs, with the same complete final RDF hash and exact reopened replay.

| Arm | Write service p50/p95 ms | Write due-to-reply p50/p95 ms | Read service p50/p95 ms | Read due-to-reply p50/p95 ms |
|---|---:|---:|---:|---:|
| Baseline first | 427.43 / 612.72 | 427.83 / 612.87 | 5.03 / 19.86 | 5.19 / 21.73 |
| Candidate second | 6.74 / 16.74 | 6.88 / 17.99 | 4.62 / 12.97 | 4.86 / 14.24 |
| Candidate first | 8.55 / 18.90 | 8.72 / 19.10 | 5.17 / 26.19 | 5.58 / 26.40 |
| Baseline second | 586.22 / 1133.42 | 586.35 / 1133.61 | 7.13 / 27.54 | 7.43 / 30.38 |

The offered rate, not the engine, limits completed writes to 0.5/s in
this test. This demonstrates lower write latency at the same offered
traffic, not a maximum sustainable write rate. Read p95 improved in
these two paired comparisons, but a candidate arm also had a worse read
p99 (144.79 ms due-to-reply versus 43.59 and 55.97 ms in the baseline
arms); no general read-tail improvement is claimed.

Each final scrape had a successful managed-metadata observation and 18
managed WAL segments. Two compactions per arm took 7.02–18.32 ms.
Final logical catalog bytes were about 29.94 MB and allocated bytes
30,167,040 in all four arms. The service RSS high-water mark was
103–106 MB; largest observed child was about 69.4 MB on the baseline
and 24.7 MB on the candidate. These separate observed metrics are not
an aggregate process or cgroup RSS limit.

[Raw per-slot measurements, version receipts and observed metrics](p3-bounded-multigraph-http.json).
