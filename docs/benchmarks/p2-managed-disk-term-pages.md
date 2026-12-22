# Bounded managed query term descriptor read-ahead

A diagnostic synthetic graph contains 250,000 exact triples: 50,000
subjects, each with five relationships forming point lookups, three-hop
paths, large predicate scans, 250 aggregate groups and selective joins.
The RDF seed SHA-256 is
`7b2e6d64b9fc62b33c5dc92e36b670eea08474b6bcbe12c7963b7010d3a6f306`.
Both versions read the same checkpointed default graph (1 MiB query
workspace); no writes or maintenance run during measurement.
An initial profile on the previous candidate found the COUNT over 50,000
rows spent 179.3 ms of 196.1 ms in scanning, and grouping those rows
spent 170.2 ms scanning plus 168.6 ms grouping. Point and three-hop
engine time in that diagnostic was approximately 1 ms; the goal is
not to accelerate small random lookups.

The usual bounded algebra path continues to materialize terms with their
individual payload CRCs and exact binding semantics. For broad scans
(estimated at least 8,192 rows, neither endpoint bound), read up to 64
adjacent dictionary descriptor records in one operation, keeping two
query-local pages (under 8 KiB, part of the existing evaluator scratch
reserve). Each consulted descriptor is still decoded and individually
checksum-validated before its offsets are used. Pages are keyed by
immutable disk view and page index; nothing survives a query or becomes
shared mutable cache state. WAL dictionary reads are unchanged. Small,
random point and indexed join probes continue to use the original
single-record access. No CRC, RDF lexical check, graph scope, cancellation
or durability check is removed.

The benchmark verifies exact result bags against the generated fixture,
including 200 rows for the three-hop result, 50,000 COUNT, 250 groups of
200, and selective join COUNT of 200. It records immutable file digests
before and after each arm, both native CLI engine and process wall times,
and separately end-to-end loopback HTTP response latency. Each arm has 20
measured samples per shape per order, with two warmup pairs and alternating
first binary. Opposite-order repetition controls some, not all, shared
host noise. Small samples and this synthetic layout do not support a
production p95 guarantee or a competitor comparison.

```sh
PYTHONPATH=python python tests/benchmark_disk_term_pages.py \
  /path/to/baseline/triplebit /path/to/optimized/triplebit --samples 20
```

The exploratory all-algebra read-ahead improved COUNT medians in matching
native trials (158.061 → 123.548 ms and 174.017 → 129.838 ms) and HTTP
medians (245.838 → 176.382 ms and 168.316 → 154.743 ms). Group medians
were mixed. Random probes showed variable timing. That prototype was
not adopted: the final scope is deliberately limited to broad scans.

## Final scoped candidate

The same isolated Linux worker and compiler were used for the two
binaries; baseline SHA-256
`f675e4aae97d07c9dd53cd8264c53f59e05f1ea612aa7ce86fa1af5c8c46f226`
and final scoped SHA-256
`3277f524bcaae478bf9c78fc593171229e987bc18c5c76eec2e0a191e684270d`.
All 800 measured queries (five shapes, 20 per binary, two orders, two
transports) and warmups returned the exact expected result bags,
with no change to frozen catalog or graph files.

| Transport/order | Point p50 / p95 ms | 3-hop p50 / p95 ms | COUNT p50 / p95 ms | GROUP COUNT p50 / p95 ms | Join COUNT p50 / p95 ms |
|---|---|---|---|---|---|
| Native forward | .241/.758 → .344/2.731 | 1.030/4.035 → .764/4.542 | 238.322/556.207 → 182.038/360.456 | 263.001/481.137 → 260.790/621.225 | 14.802/23.794 → 10.316/31.982 |
| Native reverse | .214/.908 → .181/.671 | .757/2.189 → .628/1.481 | 152.083/266.842 → 127.003/187.647 | 308.832/534.740 → 394.819/706.149 | 14.929/42.425 → 21.944/37.641 |
| HTTP forward | 2.398/4.351 → 2.053/3.599 | 3.334/7.392 → 2.930/10.430 | 168.582/247.348 → 103.501/186.355 | 333.292/505.570 → 268.018/452.122 | 13.966/34.432 → 13.147/25.216 |
| HTTP reverse | 2.368/4.432 → 2.265/13.996 | 2.958/25.409 → 2.554/6.590 | 146.803/230.463 → 105.023/197.936 | 260.312/351.661 → 252.581/399.156 | 14.718/31.347 → 14.456/34.348 |

Native query timing excludes process startup; CLI wall time and per-scan
phase timings are in the raw results. COUNT's native p50 improved by
16–24% and p95 by 30–35%, HTTP p50 by 28–39% and p95 by 14–25% in these
matched repetitions. No comparable universal gain is established for
selective queries or grouping. Group native p95 was worse in both final
trials, despite mixed HTTP behavior; grouping deserves a separate
controlled investigation before any production performance claim.
Kernel tracing was unavailable in the sandbox (ptrace denied); no
measured syscall reduction is claimed.

The focused disk test checks an individually corrupted later descriptor
and independently corrupted dictionary payload, exact multi-graph
aggregation with graph-local dictionary IDs, subsequent WAL
insert/delete and unchanged read-only HEAD; the 8,400-row fixtures
cross the broad-scan threshold.

Local qualification of the final scoped candidate: focused disk test,
all 66 public CLI commands and failure cases, full loopback HTTP/SDK
suite, and full native engine suite passed. The code remains a private
local candidate; cross-platform CI has not run.
