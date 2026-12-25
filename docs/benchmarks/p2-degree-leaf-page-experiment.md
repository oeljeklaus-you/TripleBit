# Bound the final posting-search interval to a checked leaf-page read (not retained)

## Scope

The prior [degree prefix cache](p2-degree-prefix-cache.md) avoids repeated
checked upper posting comparisons by reusing the first five binary
decision levels. A miss for a new fixed-predicate endpoint still reads
each deeper comparison separately. As binary search narrows, the final
comparison records become adjacent. The existing same-host projected
numeric and category joins still spend significant time probing these
distinct endpoint degrees; the reported reductions in upper-node reads
were not the entire query latency improvement.

Retain the exact search and its checked upper records. When an eligible
join's remaining interval contains 2–8 records, read that interval once
into a small raw page for the corresponding posting direction. Decode
and CRC-check every **consulted** record separately, taking the same
comparison branches. A later comparison/interval fully covered by the
raw page reuses the bytes but still checks its own record CRC. For a
one-record miss, use the normal checked reader; larger intervals
continue one record at a time. Raw bytes fetched but never consulted
must not alter the outcome of a valid scoped query. This does not imply
global database integrity. No learned index, approximate count, WAL
estimate, cross-query owner, dynamic page allocation, or on-disk
format changes.

Two raw pages retain at most 8×28 bytes each, plus interval metadata,
inside the existing 4 KiB fixed degree cache reserve. The new state is
only used by existing eligible fixed-predicate disk joins of two to 32
patterns and is reset with the immutable owning Graph. A single
predicate lookup or unsupported query does not allocate/fetch a degree
leaf page. The native test records reads and checked records of a
multi-pattern numeric join, compares eager/disk exact bags, and
damages page bytes in a fresh snapshot copy (consulted record must
fail, an unconsulted fetched record must not). Existing focused checks
also cover upper prefix, 64 KiB workspace, visible WAL inserts/deletes,
pinned prior view and checkpoint.

The complete native engine, 71 public CLI command-surface checks,
focused managed join degree test (both directions, CRC refusal, WAL,
checkpoint, variable predicate), and actual scoped bound-comparison
and OPTIONAL HTTP tests passed for this **candidate**. Cache size was
4040 bytes. The unconsulted CRC fixture and consulted CRC fixture
were both exercised successfully. No production change is retained
unless qualified by the observed timing.

## Experiment

Base source `bc2e362891a1d52c6a3b982029c58c5226154991`,
integrated CLI SHA-256
`6ed76384eb198f6f026aa8757955a10345ad8305f56ccee50616ed1e9a66bd60`.
Candidate CLI
`430104d9168c272297fadd7fbc013658bbcdeda819878818c504f2bdce3ae105`.
Recompile all seven production translation units depending on the
changed Graph definition (same GCC 14.2 `-O2 -std=c++20` flags),
and native engine regression. Other integrated core and CLI objects
are byte-identical. Among recompiled production objects, only
`execution.o`, `storage.o` and `snapshot.o` differ in bytes.
Both timed workers use exactly the same public native Store worker,
sorted core object link order, and disabled diagnostic callbacks.
The candidate diagnostics use a separate worker.

- Baseline worker SHA-256:
  `63e9f9033d813a9cc4cc159110682621ff0a197e63772395b148cb45ac31ffa7`
- Candidate worker:
  `a2ec2c785bf5adc911b4500b6c529ea019f63e0349442b7a7525d2fe74ca4f9d`
- Candidate diagnostic:
  `e0a85da75d18120087a6cb5f8656abd2b17062402048d79b04eb7dc4fa506915`

|Triples|NT SHA-256|Snapshot SHA-256|
|---:|---|---|
|294,912|`de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`|`6bd431c7d95df95a952bed657e766308f422fc217b14e6eb182920eed62200ff`|
|999,999|`567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`|`2250768655ff3b7e6a0902df7cd68bca34e98fd8bd5a4d1b80bb87ff577fc6d5`|

One shared Linux x86-64 host pinned to CPU4, ext4 scratch, one read-only
64 MiB disk Store per worker. No competing project builds/tests during
timing; host itself not exclusive. Same immutable snapshot for both arms
with matching final SHA-256. Alternate which arm runs first, reverse
worker startup in the second warm order. The native steady clock
includes execution and collecting result rows, excludes parsing, Store
opening, process creation, pipe transfer and result presentation.
50 measured observations per shape, order and arm (nearest-rank p95),
five warmups, six shapes, two sizes: 2,400 timed warm and 240 warmup
calls. Compare every bag against the independently generated exact
reference result.

Separate first-query controls start a fresh native process for every
request and use file-local `POSIX_FADV_DONTNEED` after Store opening
on a clean synthetic ext4 fixture. This is a best-effort kernel hint,
not physical-device cold-cache proof. No other file or global cache is
evicted. Ten observations per shape/order/arm, four shapes, two sizes:
320 additional timed calls; report median and max, not a robust p95.
Five diagnostic calls per shape/size (60 total), no timing claim.
Their baseline leaf read count is **derived** from the candidate's exact
binary decision sequence: each previously consulted record would
require one read in the old leaf loop. The candidate counts actual
leaf page reads + single-record reads; fetched record counts indicate
raw bytes read within that interval. This is not total index I/O or
physical storage reads. Unchanged direct point controls use no
degree leaf page at all.

## Native SELECT p50/p95 or median/max (milliseconds)

### 294,912 triples, warm native (median/p95)

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|13.858/21.396|14.506/23.886|17.202/39.295|17.414/33.050|
|numeric_996|13.690/22.152|14.552/18.902|15.654/39.707|17.464/36.024|
|category_pair|15.202/23.093|15.301/33.164|17.155/28.311|17.002/32.343|
|rotating_category_pair|14.368/22.391|14.979/21.212|16.993/39.086|17.037/28.621|
|three_hop|0.239/0.459|0.249/1.067|0.261/1.251|0.267/0.878|
|point_control|0.073/0.249|0.070/0.141|0.074/0.248|0.072/0.270|

### 294,912 triples, fresh file advice (median/max)

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|238.006/670.054|260.464/599.140|342.392/696.321|326.313/515.480|
|rotating_category_pair|141.008/600.151|123.363/375.210|134.638/449.747|145.605/336.977|
|three_hop|40.394/90.637|32.450/82.917|42.252/96.006|49.762/115.913|
|point_control|48.454/119.472|35.284/189.004|40.762/71.138|41.954/73.581|

| Shape | Baseline derived leaf reads | Candidate page+single reads | Fetched records | Consulted records |
|---|---:|---:|---:|---:|
|numeric_42|25|10|75|25|
|numeric_996|25|10|75|25|
|category_pair|10|5|35|10|
|rotating_category_pair|2,064|2,054|16,424|2,064|
|three_hop|39|11|80|39|
|point_control|0|0|0|0|

### 999,999 triples, warm native (median/p95)

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|70.802/159.604|74.923/140.485|68.930/124.300|70.281/184.188|
|numeric_996|77.546/136.450|73.471/213.554|69.115/111.354|63.097/149.753|
|category_pair|79.694/158.106|78.229/140.300|68.397/111.106|66.291/121.427|
|rotating_category_pair|82.011/133.394|76.792/238.585|68.634/125.292|63.792/113.678|
|three_hop|0.298/4.303|0.314/3.956|0.245/1.540|0.239/0.711|
|point_control|0.082/0.556|0.086/0.680|0.082/0.248|0.077/0.232|

### 999,999 triples, fresh file advice (median/max)

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|1359.244/2263.588|1387.474/3835.455|877.446/1283.851|880.993/1637.877|
|rotating_category_pair|490.417/1283.367|545.212/1077.992|298.801/488.921|282.278/516.034|
|three_hop|116.636/240.322|107.529/540.572|45.447/97.076|56.378/97.047|
|point_control|90.330/626.942|86.241/178.531|47.844/99.832|50.774/77.274|

| Shape | Baseline derived leaf reads | Candidate page+single reads | Fetched records | Consulted records |
|---|---:|---:|---:|---:|
|numeric_42|36,215|15,120|100,780|36,215|
|numeric_996|36,405|15,120|100,755|36,405|
|category_pair|36,215|15,120|100,780|36,215|
|rotating_category_pair|36,135|15,085|100,532|36,135|
|three_hop|39|12|81|39|
|point_control|0|0|0|0|

## Decision

The candidate is rejected. Only 7/16 targeted warm median comparisons
improve (−11.56% to +8.71% reduction), and 8/16 targeted warm p95
comparisons improve. The million-triple numeric_42 median regresses
in both orders (70.802→74.923 ms and 68.930→70.281 ms); the other
million-triple warm target medians improve modestly, but tails are
mixed. Three of eight fresh advice target medians improve; both
million-triple numeric_42 fresh median and maximum observations
regress. The direct control is not a leaf-page user but also shows
host/run variation. There is no repeatable broad benefit sufficient
to justify the added branch, read amplification or cache storage.

The operation diagnostic explains why the hypothesis does not
immediately translate to a speedup. For five million-triple numeric_42
diagnostics, the candidate replaces 36,215 derived individual leaf
reads with 15,120 page/single reads (58.2% fewer read calls), but
fetches 100,780 raw records versus the original 36,215 (2.78× raw
leaf-record bytes). On the smaller exact-size fixture the fixed
numeric shape consults only 25 leaf records across five queries;
the rotating category shape exposes 2,064 consulted records but
2,054 page/single loads and 16,424 fetched records. Thus even this
leaf-read metric varies with endpoint distribution and binary-tree
alignment; we cannot infer actual query latency from syscall counts.
The fresh file-advice experiment has considerable scheduling/storage
variability and does not establish physical-cold usage, SLA, or
general graph-engine performance.

**All product source and diagnostic changes were reverted**. The
candidate patch is archived solely for reproducibility on the exact
source baseline, and is not part of the active build. The original
degree cache size, branch behavior and workspace contract remain
unchanged. The exact-results experiment and failed performance
hypothesis should prevent repeating this same tuning. Further
optimization should investigate a different bottleneck or a
workload/physical-index design with less read amplification.

Reproduction in a *separate* checkout of the above baseline:
decompress and apply `p2-degree-leaf-page-candidate.patch.gz`, build
both versions with the same flags, link the existing
`tests/benchmark_restart_anchor_seek.cpp` worker against sorted core
objects (no CLI main), and the candidate-only
`tests/benchmark_degree_leaf_diagnostic.cpp` worker with `-Iinclude -Isrc`.
The patch includes the full independent native test and runner.
Run `taskset -c 4 python3 tests/benchmark_degree_leaf.py BASE_CLI
BASE_WORKER CANDIDATE_WORKER DIAGNOSTIC_WORKER --fixture-dir
EXT4_SCRATCH --output RAW.jsonl`.

Raw paired samples: `p2-degree-leaf-page-experiment.jsonl.gz`.

Artifact SHA-256:

- `p2-degree-leaf-page-experiment.jsonl.gz`: `f409743c137ed7edc8cec9a0e991afd5483d809a8cbeef54b216eed3b8db636d`
- `p2-degree-leaf-page-candidate.patch.gz`: `da900b0a9097ad658e764924f5b9fc4887948dea4613b2f9cb90aea61491000a`
