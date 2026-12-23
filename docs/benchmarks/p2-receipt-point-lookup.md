# Fully validated receipt leaf point reads

Previously, receipt point lookup loaded and materialized every entry in
the selected receipt leaf before finding one record. The shared parser now
validates the checksum, every field and key order, and the pinned reference
count and endpoints, but only materializes the matching record for a
point lookup. Full leaf loads still materialize all entries through the
same parser. Both active and archived lookup retain full selected-leaf
validation, including rows after a match. Storage formats, durability,
scope and locking are unchanged.

Use the same `tests/benchmark_receipt_point_lookup.cpp` driver linked
against baseline and candidate native cores. Create the fixture once
with the baseline executable and run both against it:

```sh
/path/to/baseline --setup /path/to/ext4/fixture
# Alternate order for each independent pair.
taskset -c 4 /path/to/baseline --bench /path/to/ext4/fixture
taskset -c 4 /path/to/candidate --bench /path/to/ext4/fixture
```

The fixture is 256 actual recorded zero-change transactions with immutable
paged receipts and intentional ID gaps. Each arm validates all 256
independent expected receipts first, then 4,096 matching and 4,096 missing
point reads in alternating order. All timed reads check exact values or
absence. The entire fixture's file SHA-256 inventory is identical before
and after all six arms.

| Round | Binary | Hit p50 / p95 (µs) | Gap p50 / p95 (µs) |
|---|---|---:|---:|
| 0 | Baseline | 48.901 / 591.911 | 47.820 / 607.199 |
| 0 | View | 48.060 / 837.050 | 47.308 / 791.556 |
| 1 | Baseline | 48.241 / 827.854 | 47.529 / 802.085 |
| 1 | View | 43.912 / 374.784 | 43.412 / 534.512 |
| 2 | Baseline | 59.753 / 817.173 | 58.530 / 827.222 |
| 2 | View | 44.614 / 622.368 | 43.913 / 774.834 |

All arms completed 49,152 timed point lookups in total. The median of
round medians decreased about 8.8% for hits and 8.2% for gaps. Tail
latency worsened in round 0; this shared Linux ext4 host experiment
does not establish a tail, archived lookup, or write throughput gain.
[Raw results and exact binary hashes](p2-receipt-point-lookup.json).
