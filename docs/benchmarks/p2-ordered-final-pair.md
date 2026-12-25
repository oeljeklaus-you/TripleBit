# Exact monotone target probes for a broad final fixed-predicate pair

## Scope

[Large fixed-predicate managed joins](p2-large-managed-join-degrees.md)
and [paired reference joins](p2-reference-interleaved-current.md) show
that repeated endpoint probes remain expensive even when only a few
compressed chunks are actually loaded. Earlier
[checked upper index reuse](p2-degree-prefix-cache.md) reduced some
repeated degree reads, but the
[final leaf-page experiment](p2-degree-leaf-page-experiment.md)
reduced a leaf read counter without a repeatable latency benefit.
Rather than another small page cache, use a different final-pair
execution algorithm for an exact known pattern shape.

On an immutable disk base, consider only the last two unchosen
patterns of an existing fixed-predicate indexed join. The seed has
one already bound subject/object endpoint and one unbound shared
key. Exactly one RDF triple per distinct seed key can match the
fixed seed endpoint and predicate, and the seed index orders those
keys monotonically. The target shares that key and has one other
distinct, unbound variable. Require at least one full chunk (1,024)
of estimated seed rows and no more than the exact target predicate
row count; this keeps the original smaller/tie-broken seed choice.
No buffered groups, semijoin domains, variable predicates, live WAL
overlay or changed seed selection. Small and ineligible joins retain
the original indexed path.

Reuse the two existing frame cursors. Open the seed once as before,
and lazily open the target's fixed predicate once in the shared-key
direction. For each admitted ascending seed key, restrict the target
cursor to the exact range of checked chunk descriptors with that key
in min/max bounds. A currently checked block with the new key strictly
inside its min/max contains every possible target for that key; reuse
it. At either boundary, search the exact spanning chunk interval;
a monotone floor avoids looking at earlier impossible chunks.
Use the existing exact restart-anchor lookup inside each selected
chunk, never scan the entire target predicate, and never allocate
a materialized hash table or retain a query-global cache. An absent
key can still require a checked candidate chunk if it lies within
that chunk's range, but unrelated target payloads outside all
candidate ranges are not loaded. This access path does not consult
unneeded degree estimates; it does not use unverified posting values
as membership proofs. Every accessed chunk descriptor and block uses
the normal CRC/format validation.

Keep seed/target binding, deterministic guard, cancellation, limit,
and emission order unchanged. The target may emit arbitrarily many
matches, including keys spanning block boundaries, without buffering
their groups. Both frames use the normal actual scan statistics, with
one target cursor open rather than one per seed. No on-disk format,
query workspace limit, shared cache, or persisted bytes change.

Focused native tests construct 1,200 ascending seed keys, absent
targets and one 1,300-value key crossing block boundaries in both
S/O directions. An independent nested single-pattern exact lookup
checks the full ordered result sequence (not just a sorted bag),
eager/disk result parity, LIMIT/OFFSET window, early ASK and
cancellation after the first callback. Actual profile verifies one
target cursor and only candidate block reads. Damage the first target
block payload and consulted descriptor CRC separately: both fail in
fresh views; corrupt far-away target payload outside every candidate
range: exact scoped output remains. Live WAL falls back, the old
pinned base retains its exact rows, checkpoint reactivates the ordered
path. The separately extracted focused function, managed degree
CLI, all 71 public CLI commands, scoped bound-comparison/OPTIONAL
real loopback HTTP and paired reference smoke passed. Full native
regression result follows below.

## Experiment

The isolated checkout is `a5c27552463f59253aff3456e28372c6ad583089`;
all changes between source `bc2e362` and this commit are SDK and
evidence documentation, and `git diff bc2e362 a5c2755 -- src include
tests/engine.cpp` is empty. Use the previously accepted native
integrated base CLI SHA-256
`6ed76384eb198f6f026aa8757955a10345ad8305f56ccee50616ed1e9a66bd60`.
New candidate CLI SHA-256
`c436b93c0ce8dc52e7e430789cc2a61f3be2ae29ae0090600a8258adce2943ce`.
Recompile all seven production translation units depending on the
Graph declaration with the same GCC 14.2 `-O2 -std=c++20` flags,
reuse unchanged core and CLI objects, and freshly compile engine tests.
Both timing workers use the exact same public Store worker and sorted
core object link order. Actual profile counts are collected separately
by baseline and candidate diagnostic workers, with candidate-only
ordered-pair observations.

- Baseline timing worker SHA-256:
  `63e9f9033d813a9cc4cc159110682621ff0a197e63772395b148cb45ac31ffa7`
- Candidate timing worker:
  `e525dd53f21b00fd4e57fdc80ee097087383f8ec223397808e83c9114b899580`
- Baseline profile worker:
  `319a95a2ecaf6940acefc49c58dbf92f19e5489978410798472bf9b2da64daf3`
- Candidate profile worker:
  `1d93e5b55b4a09e2afe73752e6a9138dd6c11186e9e5116aea45228b02dc8de4`

Native execution on shared Linux x86-64 CPU4, /tmp tmpfs, one pinned
64 MiB disk Store per worker, strictly serial requests, alternating
first arm and reversed worker startup in the second order. No competing
project builds/tests during the timed interval; the shared host itself
is not exclusive. Native steady clock covers query execution and
result collection, excludes parse, Store opening, process creation,
IPC and output presentation. 50 observations per order, shape, arm,
size; nearest-rank p95, no p99. 2,800 measured native SELECTs, 280
warmups, 140 separate profiled diagnostic calls. Same immutable
fixture per pair, independent arithmetic exact result bags including
numeric constraints, outgoing/incoming target join, rotating category
and direct point/three-hop controls. This does not measure physical
disk cold storage, HTTP latency, concurrency, or cross-database
throughput.

|Triples|Input NT SHA-256|Snapshot SHA-256|
|---:|---|---|
|294,912|`de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`|`2e6b618a0740d289d69c0c973e7dd4120b511fbeabc6d38c53dbfa119f477143`|
|999,999|`567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`|`f7bdf3d00f3d3088b85e998026ceaa5c335dc2645631f0a447a2bd38c973cb4a`|

Native full engine regression exit 0, including prior selective
degree-cache regression and the new ordered pair fixture. Entire HTTP
suite and installed SDK suites are not run in this isolated candidate;
the focused HTTP contracts above passed.

### 294,912 triples, native p50/p95

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|17.473/27.822|6.064/10.604|15.374/23.734|5.197/8.438|
|numeric_996|15.300/25.274|5.897/7.634|14.512/24.765|5.372/11.072|
|category_pair|17.202/29.385|6.109/12.808|16.380/24.388|5.997/11.845|
|rotating_category_pair|16.004/25.775|6.381/15.688|16.412/37.119|6.534/15.196|
|reverse_category_pair|15.001/29.595|5.738/8.812|14.703/23.529|5.572/9.272|
|three_hop|0.220/0.705|0.260/1.114|0.237/1.235|0.237/0.822|
|point_control|0.071/0.174|0.070/0.208|0.069/0.368|0.071/0.178|

Five paired diagnostics (totals):

| Shape | Scan opens base→candidate | Actual returned scan rows base→candidate | Disk block reads base→candidate | Decoded bytes base→candidate | Candidate ordered keys / block reuses / chunk seeks |
|---|---:|---:|---:|---:|---:|
|numeric_42|5,135→20|10,250→10,250|335→335|709,580→709,580|5,120 / 4,800 / 320|
|numeric_996|5,135→20|10,250→10,250|335→335|887,900→887,900|5,120 / 4,800 / 320|
|category_pair|5,125→10|10,240→10,240|325→325|708,815→708,815|5,120 / 4,800 / 320|
|rotating_category_pair|5,125→10|10,240→10,240|325→325|744,606→744,606|5,120 / 4,800 / 320|
|reverse_category_pair|5,125→10|10,240→10,240|325→325|505,646→505,646|5,120 / 4,800 / 320|
|three_hop|20→20|20→20|20→20|1,845→1,845|0 / 0 / 0|
|point_control|5→5|5→5|5→5|579→579|0 / 0 / 0|

### 999,999 triples, native p50/p95

| Shape | A/B base | A/B candidate | B/A base | B/A candidate |
|---|---:|---:|---:|---:|
|numeric_42|79.476/163.468|24.942/79.087|76.860/139.215|25.891/43.059|
|numeric_996|83.475/141.913|23.300/66.799|69.878/130.461|21.815/36.030|
|category_pair|92.954/226.133|25.729/60.302|74.825/121.338|22.475/44.162|
|rotating_category_pair|81.653/234.827|27.407/141.453|80.200/130.531|25.116/45.612|
|reverse_category_pair|79.733/234.320|22.574/63.850|69.210/109.460|21.999/44.964|
|three_hop|0.272/2.057|0.274/3.703|0.293/2.111|0.272/1.083|
|point_control|0.086/0.558|0.085/0.600|0.076/0.545|0.075/0.436|

Five paired diagnostics (totals):

| Shape | Scan opens base→candidate | Actual returned scan rows base→candidate | Disk block reads base→candidate | Decoded bytes base→candidate | Candidate ordered keys / block reuses / chunk seeks |
|---|---:|---:|---:|---:|---:|
|numeric_42|17,375→20|34,730→34,730|1,115→1,115|2,460,715→2,460,715|17,360 / 16,275 / 1,085|
|numeric_996|17,375→20|34,730→34,730|1,115→1,115|3,079,665→3,079,665|17,360 / 16,275 / 1,085|
|category_pair|17,365→10|34,720→34,720|1,105→1,105|2,459,950→2,459,950|17,360 / 16,275 / 1,085|
|rotating_category_pair|17,367→10|34,724→34,724|1,109→1,109|2,584,715→2,584,715|17,362 / 16,275 / 1,087|
|reverse_category_pair|17,367→10|34,724→34,724|1,109→1,109|1,750,537→1,750,537|17,362 / 16,275 / 1,087|
|three_hop|20→20|20→20|20→20|1,845→1,845|0 / 0 / 0|
|point_control|5→5|5→5|5→5|579→579|0 / 0 / 0|

## Interpretation and acceptance

All 20 targeted median comparisons improve **60.13–72.32%** and
all 20 targeted p95 comparisons improve **39.13–73.33%**, across both
fixture sizes and startup orders (five targeted shapes per arm).
On the 999,999-triple numeric_42 case, medians fall 79.476→24.942
and 76.860→25.891 ms (68.6% and 66.3% reductions); p95 falls
163.468→79.087 and 139.215→43.059 ms (51.6% and 69.1%).
Numeric_996 medians fall 83.475→23.300 and 69.878→21.815 ms;
p95 falls 141.913→66.799 and 130.461→36.030 ms. The million-triple
unfiltered category pair median falls 92.954→25.729 and
74.825→22.475 ms; p95 falls 226.133→60.302 and 121.338→44.162 ms.
These repeatable improvements also cover the reverse target direction.

Five exact million-triple numeric_42 profiles reduce actual scan opens
from 17,375 to 20 (99.88% fewer opens), while scanned rows (34,730),
disk block loads (1,115) and decoded bytes (2,460,715) are exactly
unchanged. There are 16,275 checked-block reuses and 1,085 exact
chunk seeks for 17,360 keys. All profiled shapes have matching row,
block-read and decoded-byte counts between arms for these reference
fixtures, so the measured latency difference reflects avoiding
repeated target index probes, degree estimation and cursor reset
rather than scanning fewer result rows or silently widening the
predicate scan. This is not a measurement of all underlying I/O or
physical storage throughput.

Tradeoffs: unqualified three-hop and direct point controls do not use
the new ordered path and have **identical** deterministic profile
counts. Their sub-millisecond medians vary: small three-hop first
order 0.220→0.260 ms; million three-hop first order 0.272→0.274 ms
but p95 2.057→3.703 ms; direct point medians within 2.4% with mixed
tails. No claim of a universal latency reduction. The candidate
is retained for the narrowly qualified ordered final-pair path,
not a generic SPARQL/HTTP/graph-database performance ranking.
The native source diff is isolated; after building all Graph
declaration consumers only `execution.o` and `scan.o` bytes
differ from the exact baseline objects.

Reproduce with `tests/benchmark_ordered_pair.py` and the same
`tests/benchmark_restart_anchor_seek.cpp` timing-worker source
linked against the sorted core objects in each build. Compile
`tests/benchmark_ordered_pair_diagnostic.cpp` for both versions,
using `-DTB_ORDERED_DIAGNOSTIC -Isrc` only for the separate
candidate diagnostic worker. The runner takes BASE_CLI,
BASE_TIMING_WORKER, CANDIDATE_TIMING_WORKER, BASE_DIAGNOSTIC_WORKER
and CANDIDATE_DIAGNOSTIC_WORKER and `--output RAW.jsonl`.
The raw paired observations are `p2-ordered-final-pair.jsonl.gz`.

Raw gzip SHA-256: `adbbdb792c9940f38472980fe2301bfbbdbac6dc2f274c6597c5ac80c0a88647`.
