# Bounded partial grouping for a single COUNT(*)

The frozen managed dataset from [disk term pages](p2-managed-disk-term-pages.md)
contains 250,000 triples, 50,000 matching rows and 250 distinct group keys.
The previous candidate's 1 MiB workspace profile reported 25 spill runs,
five merge passes, 10,890,408 cumulative temporary bytes and 179,494
peak algebra workspace bytes. A single diagnostic query spent
92.8 ms grouping, versus 139.3 ms scanning (241.5 ms total).
This identifies repeated sorting of duplicate group keys as a distinct
cost even after dictionary descriptor read-ahead.

The bounded top-level path for a single non-DISTINCT COUNT(*) now
accumulates duplicate exact encoded group keys in a PMR map. The
combiner is admitted only with at least 256 KiB of remaining workspace;
its allocation cap is the lesser of 64 KiB or one eighth of that
workspace, charged against the existing query budget. The map is not
used for other aggregate shapes, nested queries, or the smaller-workspace
fallback. A cardinality probe can disable the combiner, and exhausting
its allocation cap flushes accumulated records before resuming the
original per-row external sort. Each counted row belongs to exactly one
record, including the row encountering the exhausted cap. Singleton
groups use the same one-byte packed representation as the original;
a partial count for a duplicate group occupies eight bytes. The merge
adds partial counts and the original packed rows, preserving all input
multiplicities. Exact lexical keys, unbound keys, blank-node identity,
HAVING, ORDER BY and pagination continue using the existing group and
output logic; DISTINCT and non-COUNT(*) aggregations are unchanged.
No changes to persisted data, RDF decoding/checksums or WAL.

The focused qualification covers duplicate groups, mixed partial/ordinary
records, high cardinality, DISTINCT fallback, unbound keys, computed keys,
HAVING and sorted windows, a key larger than the partial-table cap, and
separate graph blank scopes. The full engine suite also covers the
existing 64 KiB spill path and aggregate expression semantics.

```sh
PYTHONPATH=python python tests/benchmark_disk_term_pages.py \
  /path/to/prior/triplebit /path/to/optimized/triplebit \
  --samples 20 --group-focus
```

The focused benchmark checks all expected output rows against the generated
fixture. It adds a high-cardinality control of 50,000 unique groups
sorted by key with a 100-row result window (all input groups must still
be evaluated), plus the unchanged global COUNT. Native engine time and
process wall time are separate from HTTP end-to-end time. Each has
20 samples per arm per shape, two warmup pairs and two opposite orders;
every query pair alternates first binary. Both read one frozen graph,
the same durability and query memory, and verify the immutable file
digests. The raw native profiles include grouping time, spill bytes,
merge passes and peak workspace. The earlier all-groups prototype was
only diagnostic: grouping reduced from 25 runs to zero, while high-cardinality
singleton groups incurred a small unnecessary eight-byte record overhead.
The refined implementation retains the original packed singleton record.

## Refined local candidate

Baseline SHA-256
`3277f524bcaae478bf9c78fc593171229e987bc18c5c76eec2e0a191e684270d`
and refined candidate
`90f08bfaf3019688e9a9a4842db3fe92314819c1f54410021ac373350c922235`.
All 480 measured queries and warmups returned the expected complete
result bags for their specified result windows; no frozen files
changed. Query latency (ms, p50 / p95):

| Transport/order | 250-group COUNT(*) | 50,000-group COUNT(*) / 100-row window | Global COUNT control |
|---|---|---|---|
| Native forward | 283.793/366.331 → 161.545/238.851 | 285.124/394.980 → 304.180/405.851 | 90.342/111.872 → 85.537/100.448 |
| Native reverse | 232.599/302.101 → 148.809/189.373 | 235.889/330.701 → 232.538/336.390 | 86.982/119.323 → 85.983/119.968 |
| HTTP forward | 216.545/307.827 → 137.997/202.527 | 238.571/310.879 → 232.908/355.598 | 96.615/135.710 → 101.248/140.894 |
| HTTP reverse | 248.643/359.137 → 140.443/222.075 | 260.988/322.230 → 268.596/373.209 | 101.776/154.313 → 100.327/138.285 |

All native 250-group samples processed 50,000 input rows, 250 result
groups. The median grouping phase fell from 120.584 to 21.351 ms
(forward) and 98.562 to 18.410 ms (reverse). Spill runs 25 → 0,
merge passes 5 → 0, cumulative spill bytes 10,890,408 → 0,
and peak measured algebra workspace 179,494 → 35,183 bytes in both
orders. Native p95 improved by 35–37%, HTTP p95 by 34–38%.

The high-cardinality control processed 50,000 input rows and 50,000
groups in every native sample. The refined singleton encoding returned
the **same** 25 runs, five passes, 11,444,858 spill bytes and 179,494
peak workspace in both versions; median grouping-phase times were
131.688 → 133.562 ms and 99.098 → 99.993 ms. Native p95 was slightly
worse (1.7–2.8%); HTTP p95 was 14–16% worse despite mixed medians.
Thus there is no established high-cardinality latency benefit or
evidence of universal acceleration. Investigate the shared-host
HTTP tail and high-cardinality group strategy separately.

Final local qualification: focused partial count and disk term checksum
tests, all 66 public CLI commands and failure cases, the full HTTP/SDK
suite and full native engine suite passed. No cross-platform CI or remote
deployment was attempted for this private candidate.
