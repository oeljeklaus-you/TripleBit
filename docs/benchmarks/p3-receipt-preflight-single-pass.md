# Single-pass receipt rotation preflight

Full integrity verification already reads all referenced active and cold leaves and rejects duplicate IDs. Rotation preflight now counts the active page references from its pinned catalog instead of reading active leaves a second time. Staged receipt-page and fenced-policy verification also use the existing strict parser without allocating owned row strings. All checksum, range, count, term, ordering, file type and cross-segment duplicate-ID checks remain; no fsync, publication or receipt format change.

```sh
cmake --build build --target triplebit_receipt_preflight_bench
# Build the driver against the baseline and candidate source trees.
taskset -c 4 /path/to/baseline/triplebit_receipt_preflight_bench --setup /path/to/fixture
taskset -c 4 /path/to/baseline/triplebit_receipt_preflight_bench --bench /path/to/fixture
taskset -c 4 /path/to/candidate/triplebit_receipt_preflight_bench --bench /path/to/fixture
# Repeat in reverse order.
```

Single Linux x86-64 shared host, CPU 4 affinity, same ext4 fixture containing 1,024 durably recorded zero-change IDs and 63 referenced pages; all receipt fields rechecked in every arm. The fixture and exact file SHA inventory remain unchanged across all runs. Ten warmups per arm excluded; 240 timed preflights per arm. The second group was run after rebuilding both affected native translation units; the candidate binary hash matched the first group exactly.

| Group | Order | Baseline p50/p95 ms | Candidate p50/p95 ms |
|---:|---|---:|---:|
| 0 | baseline first | 5.196 / 14.607 | 4.112 / 14.697 |
| 0 | candidate first | 6.545 / 24.707 | 5.053 / 12.472 |
| 1 | baseline first | 7.767 / 18.068 | 3.615 / 13.291 |
| 1 | candidate first | 8.682 / 38.930 | 2.573 / 7.382 |

All 1,920 timed preflights returned the same pinned result. Median was lower in every paired arm (21–70%); shared-host variability is substantial, so no stable magnitude is claimed. One p95 was slightly worse. This measures read-only operator preflight, not sustained write throughput, production latency, or power-loss durability. The validation-only staging path was not separately timed.

[Raw measurements and exact binary and file-inventory hashes](p3-receipt-preflight-single-pass.json).
