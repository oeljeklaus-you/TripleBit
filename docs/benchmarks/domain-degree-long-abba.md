# Exact SP/OP existential-degree reduction: longer interleaved ABBA

The eager in-memory semijoin reducer can use its existing endpoint posting
index instead of opening and decoding a predicate cursor to answer an
existential question. A positive exact degree establishes a witness, and
zero establishes absence, when the opposite endpoint is a distinct free
variable with no current candidate domain. Predicate IDs must be fixed and
nonzero; repeated endpoints, fixed opposite endpoints, an existing opposite
domain, variable predicates, and disk/WAL storage retain the original scan
check for the affected edge. Final query execution and bag multiplicities
are unchanged.

## Reproducible evidence

- Qualified source: `065b40da38e0e3c14460c249d7cabfb03a42ff19`.
- Longer compile-only pair: [workflow run 52673746033](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52673746033),
  source `6996a3a1e0347b6ed5ae232376eb4797d23caf45`, containing the
  [synthetic timing fixture](https://github.com/oeljeklaus-you/TripleBit/blob/6996a3a1e0347b6ed5ae232376eb4797d23caf45/tests/domain_degree_timing.cpp).
- Guarded runtime: [workflow run 52674484546](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52674484546),
  source `663352af5155a2fe2373593de350d9208a27886e`. Exact raw result
  artifact ID 18208799490, size 814,634 bytes,
  SHA-256 `e4481cfc9a78f001a569d2d505297c05e17a5c40928a29bd02723da2ff19a6d9`.
  CI artifacts have finite retention; the source and summary identify the
  comparison even after the artifact expires.
- Same GCC 15.2 Release compiler/flags and identical helper object in
  OFF and ON. The only differing core translation unit is
  `src/query/execution.cpp`; no diagnostic work-counter hooks.
- Same isolated Linux CI job, allocator and original resource caps.
  Each arm uses a fresh process, immutable pinned executable, positive
  pre-work identity/descriptor handshake and complete receipt/cleanup
  verification. Fixed order OFF, ON, ON, OFF; no retries.
- Synthetic eager graph with 459 triples, 128 candidate endpoints, six
  normal `Store::select` single-reader query classes. Rotating order
  across 256 rounds. Per arm 61,440 timed calls and 384 warmups, with
  complete exact projected RDF multiset verified on every call.
  Total 245,760 timed calls and 1,536 warmups.

## Raw results

Each cell is P50 / P95 / P99 latency in microseconds, then timed QPS.
Quantiles use nearest rank over the exact valid raw sample times, including
all accepted samples; timing includes result materialization but excludes
the subsequent sort and equality check. Timed QPS is calls divided by
the sum of the measured query intervals, not HTTP/server-wide throughput.

| Query | Samples per arm | Rows per call | OFF A1 | ON B1 | ON B2 | OFF A2 |
|---|---:|---:|---:|---:|---:|---:|
| SO free opposite | 8,192 | 136 | 81.913 / 90.967 / 113.531; 11,984.6 | 48.282 / 55.544 / 70.266; 20,112.8 | 48.243 / 55.104 / 60.892; 20,259.3 | 81.963 / 90.967 / 101.453; 11,987.5 |
| OS free opposite | 8,192 | 192 | 83.386 / 92.910 / 134.423; 11,756.1 | 52.369 / 60.151 / 69.355; 18,606.9 | 52.369 / 59.790 / 63.686; 18,710.5 | 82.354 / 91.658 / 102.165; 11,899.2 |
| Fixed opposite constant | 4,096 | 96 | 63.095 / 72.870 / 105.869; 15,343.9 | 64.357 / 73.040 / 107.132; 15,121.5 | 64.277 / 72.049 / 81.063; 15,255.6 | 65.159 / 73.390 / 83.265; 15,051.9 |
| Repeated endpoint variable | 32,768 | 8 | 30.827 / 33.550 / 43.996; 31,886.6 | 31.116 / 33.380 / 40.110; 31,662.6 | 30.986 / 33.260 / 39.710; 31,816.9 | 31.086 / 33.260 / 39.389; 31,751.8 |
| Variable predicate | 4,096 | 264 | 126.420 / 146.180 / 220.663; 7,632.3 | 128.323 / 144.097 / 216.125; 7,574.5 | 129.175 / 140.543 / 151.609; 7,621.8 | 127.262 / 139.790 / 159.381; 7,708.9 |
| Existing opposite domain (mixed) | 4,096 | 128 | 85.719 / 97.006 / 142.545; 11,343.9 | 87.002 / 95.835 / 106.330; 11,300.5 | 86.941 / 95.794 / 125.099; 11,266.7 | 88.744 / 97.457 / 107.922; 11,093.1 |

Both order pairs specified before timing show SO P95 reductions of
38.94% and 39.42%, timed QPS gains of 67.82% and 69.00%; OS P95
reductions of 35.26% and 34.77%, timed QPS gains of 58.28% and 57.24%.
Across the four control classes, the worst P95 regression was 0.539%
and the worst timed QPS loss was 1.45%, both within the predeclared
5% margin. The repeated-variable P95 results were 33.550 to 33.380
and 33.260 to 33.260 microseconds. A preceding shorter experiment's
17.5% relative repeated-variable P95 regression did not reproduce in
this longer interleaved experiment.

The mixed opposite-domain control P99 increased 15.92% in the reverse
order pairing despite meeting the P95/QPS gate. P99 was not a criterion
in that predeclared gate; it is disclosed rather than claiming all
latency percentiles improved. Per-arm aggregate supervisor-plus-native peak
RSS was 49.37 / 53.25 / 54.17 / 54.12 MiB, respectively. The first
pair increased and the reverse pair was approximately flat; this is
not a measurement of native-only heap usage or a memory benefit claim.

The eligible SO/OS target cursor opens were 128 to zero in each pair;
decoded target bytes decreased from 6,504 and 5,718 to zero respectively.
The repeated-variable target remained 128 opens and 3,127 decoded bytes
in both modes; an unrelated eligible prefix edge decreased from two
opens to one, and from 329 to 327 decoded bytes. The optimized path therefore
does not replace repeated-variable equality checks by an existential degree.

Six-class aggregate timed QPS was 17,197 / 20,101 / 20,200 / 17,179;
full body wall (including equality checks and output) was 3.855 /
3.334 / 3.316 / 3.853 seconds. Both are fixture-specific results.

## Interpretation

The experiment is a longer matched synthetic hot query comparison, but
still a small single-reader graph and one host. It does not establish an
advantage for arbitrary SPARQL patterns, large graphs, HTTP transport,
concurrent readers, writes, durability, production loads, or any other
graph database. Combining this change with a different reduction strategy
or a different storage representation requires separate correctness and
performance qualification; individual gains are not additive.
