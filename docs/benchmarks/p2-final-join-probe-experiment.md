# Last fixed-predicate join estimate experiment (not retained)

The candidate omitted the cardinality estimate for the last remaining pattern
in an unprofiled 3–32 pattern fixed-predicate disk index join without buffered
groups. The usual exact pinned cursor still checked the pattern and WAL; there
was no change to prior pattern selection, the two-pattern path, profiling,
file format or storage. The hypothesis was to remove an estimate incapable of
altering final join order.

The baseline was main `3407e39f0be5d824202c9cc984a10127aeaf611a`. Baseline
native SHA-256 `7b4193702124464d010cacf7212dfe4d34566bbbbaf55384ff766eb17f6a928f`;
candidate `c5a6905f009dde01dae7005b2d81bfb94cc6fa7a500bd5f53af159739a8e8ba5`.
Same immutable snapshot per comparison, CPU affinity 4–7, /tmp tmpfs,
loopback HTTP, alternating strictly serial requests to two live servers
with reversed startup order. Three fixed numeric join anchors and a point
control; 25 samples per arm, two orders, two dataset sizes. Every one of
800 timed solution bags and warmups matched untimed Jena TDB2 5.4.0.
Snapshot integrity was checked after the runs. No throughput, physical disk
or general database ranking is implied.

## Whole HTTP request p50/p95 (milliseconds)

| Triples | Startup | Shape | Rows | Baseline p50 / p95 | Candidate p50 / p95 | p50 reduction |
|---:|---|---|---:|---:|---:|---:|
| 999,999 | A/B | numeric_join_42 | 494 | 157.796 / 752.064 | 152.451 / 835.184 | 3.4% |
| 999,999 | A/B | numeric_join_500 | 692 | 150.999 / 453.983 | 167.872 / 649.094 | -11.2% |
| 999,999 | A/B | numeric_join_996 | 345 | 147.710 / 366.366 | 144.981 / 725.587 | 1.8% |
| 999,999 | A/B | point | 1 | 4.270 / 29.731 | 5.521 / 37.510 | -29.3% |
| 999,999 | B/A | numeric_join_42 | 494 | 155.014 / 313.999 | 164.639 / 333.691 | -6.2% |
| 999,999 | B/A | numeric_join_500 | 692 | 187.219 / 322.755 | 174.894 / 339.717 | 6.6% |
| 999,999 | B/A | numeric_join_996 | 345 | 149.587 / 256.266 | 151.471 / 355.235 | -1.3% |
| 999,999 | B/A | point | 1 | 6.276 / 35.910 | 6.097 / 35.937 | 2.8% |
| 294,912 | A/B | numeric_join_42 | 146 | 39.623 / 72.738 | 39.622 / 67.506 | 0.0% |
| 294,912 | A/B | numeric_join_500 | 204 | 41.769 / 159.570 | 45.349 / 124.398 | -8.6% |
| 294,912 | A/B | numeric_join_996 | 101 | 39.608 / 65.302 | 45.700 / 122.000 | -15.4% |
| 294,912 | A/B | point | 1 | 4.234 / 10.108 | 4.157 / 21.332 | 1.8% |
| 294,912 | B/A | numeric_join_42 | 146 | 41.060 / 60.983 | 43.656 / 75.277 | -6.3% |
| 294,912 | B/A | numeric_join_500 | 204 | 42.258 / 87.328 | 38.783 / 80.156 | 8.2% |
| 294,912 | B/A | numeric_join_996 | 101 | 38.301 / 93.391 | 36.577 / 233.287 | 4.5% |
| 294,912 | B/A | point | 1 | 4.363 / 16.503 | 5.852 / 43.760 | -34.1% |

## Decision

The million-triple numeric medians are mixed (3.4%, −11.2%, 1.8%,
−6.2%, 6.6%, −1.3% reductions); every corresponding p95 worsened.
The smaller graph also shows mixed medians and tails. Even the point
control, to which the candidate does not apply, has substantial run-to-run
latency variation. These results do not justify retaining the optimization.
The product change was reverted in full.

Both complete native engine regressions passed, including the new independent
8,400-triple numeric join check with a changed RDF result bag, absent
triple checks, committed WAL, pinned old view and checkpoint reopen. Retain
that correctness regression on the original engine. No profiling or
durability behavior changed.

[Million-triple raw samples](p2-final-join-probe-million.json) ·
[Smaller raw samples](p2-final-join-probe-small.json).
