# Query-local exact base degree cache on large managed joins

The synthetic LUBM-shaped generator contains 64 departments and 2,048
students per department (131,072 students), affiliations, graduate
types, course participation, teachers and universities. It creates
920,209 distinct RDF triples with one duplicate input assertion.
Source SHA-256
`f18889e440a7b8eac5e9d07f98a61b12ff5fb92180054910590a72a738d77fe4`.
No inferred RDF or claimed production distribution. The graph was
imported into a managed dataset and checkpointed with 8 MiB memory.
Queries use a 1 MiB disk graph workspace; the same committed catalog
and immutable graph files are used by both binaries, with no writes
or background compaction during measurement. The live checkpoint
base is approximately 40 MiB; retained obsolete files do not participate
in these queries.

The initial single-query diagnostic for the prior candidate showed
Q1 (hot course and graduate type) 187.8 ms of join phase with 2,048
probe opens and only seven chunk reads. Q2 constrained to a single
department spent 408.0 ms in join with 1,317 actual solutions and
only 12 disk chunk reads. Q9 constrained to one teacher spent 164.1 ms
in join and 288 solutions with 22 disk chunk reads. That evidence
points to repeated degree/planning/index-bucket probes or decode work
rather than repeatedly fetching whole chunks. The existing fixed
predicate row cache eliminates redundant *bucket counts*, not
endpoint-specific degree lookups.

For fixed-predicate disk joins of 2–32 patterns, retain the base
predicate-row cache and add a bounded exact degree cache local to each
JoinState. It has two sets of 64 entries (incoming and outgoing), each
keyed by endpoint ID and predicate ID, tagged with the immutable Graph
view. A miss performs the usual CRC-checked index lookup; zero counts
are cached only for that exact base key. No unverified estimate replaces
a real lookup. Compute the WAL insertion adjustment and the final
minimum every time. Eager, variable-predicate and other unqualified
join paths retain the old behavior. Cache storage is under 4 KiB of
the existing fixed operator reserve; it does not survive a join or
become a shared server cache.

The independently generated result bags are checked for a point lookup,
two-hop chain, fixed-student star, Q1, Q2 with department d0, Q9 with
teacher d0/t0, and the scoped Q2 COUNT aggregate. The focused correctness
test uses repeated endpoint degrees, more distinct keys than cache slots,
both index directions, visible insertions/deletions in the WAL,
checkpoint/reopen, variable-predicate fallback and corruption of
posting record CRCs. Benchmark pairs alternate first binary,
two warmup pairs, two orders and 15 measured samples per arm per shape.
Timing for the native engine excludes CLI startup; loopback HTTP time
is measured separately. Exact expected bag and frozen file digests
are checked, including for the controls. Small p95 samples and cloud
variability do not establish a production latency bound.

```sh
PYTHONPATH=python python tests/benchmark_large_managed_joins.py \
  /path/to/previous/triplebit /path/to/candidate/triplebit --samples 15
```

## Paired observations

Baseline SHA-256
`90f08bfaf3019688e9a4842db3fe92314819c1f54410021ac373350c922235`,
candidate
`cb5e7aec81c83f615f3768010364b2b08697a08e27d4a7c4ec713b2ed88c215f`.
The paired run completed all 840 measured queries plus warmup queries.
Exact bags and frozen file digests matched. Native per-pattern scan
opens, returned rows, chunk visits, decoded-byte counts, chunk reads
and cache hits are identical across both builds and both orders for
the projected joins. The COUNT aggregate uses its own aggregate
profile. For two-pattern joins the change also extends the preexisting
base predicate row-count cache from three-or-more patterns to two;
do not attribute that shape's gain exclusively to the new endpoint
cache.

Median / p95 query time in milliseconds (15 measured samples per arm,
so the nearest-rank p95 is the largest observation in each small
sample):

| Transport/order | Q1 | Q2 d0 | Q9 t0 | Q2 d0 COUNT |
|---|---|---|---|---|
| Native forward | 111.211/358.461 → 99.340/186.004 | 197.665/238.167 → 152.124/227.412 | 61.994/91.069 → 44.893/86.043 | 190.177/604.383 → 132.389/164.258 |
| Native reverse | 137.674/218.996 → 117.125/310.798 | 266.107/479.909 → 173.286/281.660 | 91.948/169.752 → 80.215/203.872 | 216.971/548.598 → 163.342/235.225 |
| HTTP forward | 121.168/155.305 → 96.132/127.002 | 282.346/495.247 → 190.178/506.362 | 97.885/215.378 → 77.383/148.839 | 253.386/367.089 → 213.325/229.800 |
| HTTP reverse | 89.834/135.543 → 77.438/110.096 | 208.813/289.709 → 162.483/358.299 | 66.780/119.194 → 51.030/61.559 | 268.991/380.964 → 189.842/329.911 |

Native query medians for the selective Q1/Q2/Q9 shapes improve
11–35%; HTTP medians improve 14–33%. COUNT medians improve 25–30%
native, 16–29% HTTP. Native Q2 join-phase medians alone improve
189.005 → 141.428 ms and 256.053 → 157.902 ms. Tail behavior is mixed:
Q2 HTTP p95 is worse in both trials, as are some Q1/Q9 native tails.
Do not claim general p95 or throughput improvement.

Small control query time, native / loopback HTTP medians (ms):

| Order / control | Point | Chain | Star |
|---|---|---|---|
| Native forward | .398 → .549 | .411 → .314 | 1.643 → 1.406 |
| Native reverse | .344 → .486 | .254 → .516 | .998 → .688 |
| HTTP forward | 4.386 → 4.661 | 7.497 → 7.657 | 6.103 → 6.169 |
| HTTP reverse | 5.290 → 4.126 | 3.295 → 2.915 | 6.517 → 6.238 |

These controls are largely process, host and scheduling dominated;
their tails move in both directions and do not establish a gain.
Raw timing and probe counts remain in the checkpoint benchmark records.

## Broad, unscoped Q2 diagnostic

With the same 920,209-triple graph but 8 MiB disk graph workspace, run
the full six-pattern Q2 (no department constant) once per binary,
then reverse first-binary order and repeat. All four queries completed
with exactly 84,288 answer rows matching the generated multiset.
The six per-pattern probe counts, actual rows, chunks, decoded bytes,
reads and hits matched exactly in all four runs.

| First binary | Native query time, prior → candidate | Join phase, prior → candidate |
|---|---|---|
| Prior first | 14.193 s → 8.058 s | 13.528 s → 7.601 s |
| Candidate first | 13.972 s → 11.401 s | 13.185 s → 10.429 s |

The measured reductions are 18–43% for the broad query, consistent
with less repeated degree-index lookup work while keeping the join
order and output unchanged. This is a two-pair diagnostic rather
than a p95 estimate, an HTTP test, or a release-wide throughput claim.

Final local qualification: focused degree cache, bounded term read-ahead
and partial group COUNT tests; all 66 public CLI commands and failure
cases; full HTTP/SDK and native engine suite all passed. No
cross-platform CI or remote deployment was attempted for the local
candidate.
