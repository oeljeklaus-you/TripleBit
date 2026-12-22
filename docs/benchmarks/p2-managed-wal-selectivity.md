# Replan selective bounded joins after WAL changes

This independent synthetic diagnostic starts with 20,000 subjects and
two alternative fixed predicate anchors: A matches 100 and B 10,000,
with 50 subjects overlapping. Each subject has a link to a distinct
node, which has a value edge. There are 50,100 triples throughout.
The query is a four-pattern join over A, B, link and value, returning
the fixed 50 subject/value pairs.

A checkpointed seed is updated through 20 real bounded durable HTTP
UPDATE requests of 500 changed subjects each, replacing the old anchor
with the other for every subject outside the overlap (10,000 deletes
and 10,000 inserts). Both HTTP operations in each request commit
together, with no maintenance running. A separate copy of that same
final committed dataset is checkpointed. Both reopen and export the
exact generated 50,100-triple final oracle; sorted N-Quads SHA-256
(without trailing newline)
`a35ded2b9ed1c13ba90d225b09bf79cf45622d0ff861ecc5bf30355a41c7a423`.
The before state is **not** a matching-data speed comparison. Queries
in both final states have 1 MiB per-graph workspace.

The initial diagnostic of the previous local candidate found:

| State | A/B estimated rows | Initial anchor | Actual first intermediate | Query engine ms | Dataset opening ms |
|---|---|---|---:|---:|---:|
| Before reversal, checkpointed | 100/10,000 | A | 100 | 4.34 | 1.14 |
| After reversal, WAL present | 10,100/20,000 | A | 10,000 | 425.82 | 364.61 |
| Same final state, checkpointed | 10,000/100 | B | 100 | 7.46 | 1.19 |

Every result bag matched. The WAL-present join uses the stale anchor
despite the known new distribution, and replay contributes independently
to end-to-end latency. A single diagnostic is not a performance claim.

## Bounded planner metadata

Track signed effective WAL insert/delete deltas in three small tables
for exact predicate, (predicate, subject) and (predicate, object) keys.
The summary is query-planning-only, stored in a lazy, copy-on-write
per-immutable-view object under 4 KiB in the existing per-disk-view
64 KiB fixed reserve. It never persists or changes the format of
WAL/catalog/graph files. Every replay and live effective operation
updates the summary; reversal and repeated delete/insert cancel in
signed deltas. A key has exactly one slot, and any collision permanently
poisons that slot for the base generation. Unknown, overflowing or
inconsistent deltas fall back to the original conservative global
insert bound. A zero hint does not introduce new pruning if the original
upper bound was nonzero. CRC checks, exact results, original degree cache,
and variable-predicate planning remain intact.

Each known adjusted predicate/endpoint marginal is an upper bound on
the intersection of constraints. Their minimum updates the ordering
estimate without treating the intersection as an exact count. Missing
keys in never-collided slots have an exact zero delta. The independent
unit test exercises signed cancellation, untouched keys, collision
poisoning and repeated changes; focused managed tests reverse two
different predicates and two fixed objects of the same predicate,
including durable cancellation and colliding unrelated keys.

```sh
PYTHONPATH=python python tests/benchmark_managed_selectivity_reversal.py \
  /path/to/prior/triplebit /path/to/candidate/triplebit --samples 15
```

Paired queries check the precise result multiset and frozen file hashes.
Native engine time, dataset open/replay time and process wall time
are separate; HTTP measures end-to-end only. Two warmup pairs,
15 measured per arm per state/transport/order, alternating first
binary and reversed state order mitigate some shared-host noise.
Fifteen samples' nearest-rank p95 is the maximum observation;
do not treat it as a production latency bound.

## Final paired results

The prior binary SHA-256
`cb5e7aec81c83f615f3768010364b2b08697a08e27d4a7c4ec713b2ed88c215f`
and candidate
`31273b9b53daf99ac96ef95934da88e596708fbda5615e82848525186ebd3faa`
use the same compiler and optimization settings. All 240 measured
queries plus warmups returned the exact 50-row bag and retained the
same immutable file digests. In all 30 native samples per binary/state:

| Final state | Build | Estimated A, B, link, value | First anchor | Actual intermediates by pattern |
|---|---|---|---|---|
| WAL | Prior | 10,100 / 20,000 / 30,000 / 30,000 | A | 10,000 / 50 / 50 / 0 |
| WAL | Candidate | 10,000 / 100 / 20,000 / 20,000 | B | 50 / 100 / 50 / 0 |
| Checkpointed | Both | 10,000 / 100 / 20,000 / 20,000 | B | 50 / 100 / 50 / 0 |

P50 / p95 milliseconds:

| State / order | Native query engine | Native opening/replay | Native CLI wall | HTTP wall |
|---|---|---|---|---|
| WAL forward | 457.199/723.674 → 42.175/157.446 | 297.564/719.432 → 275.668/777.080 | 782.077/1269.350 → 336.129/1094.635 | 1083.915/1652.248 → 463.676/1072.238 |
| WAL reverse | 463.992/543.412 → 31.961/59.975 | 257.479/477.809 → 286.355/433.665 | 739.347/1025.327 → 338.653/492.495 | 916.444/2400.619 → 459.460/937.099 |
| Checkpoint forward | 6.615/20.733 → 7.130/28.425 | .436/4.423 → .379/3.086 | 19.926/52.682 → 26.237/46.517 | 23.112/41.964 → 20.751/63.883 |
| Checkpoint reverse | 5.195/20.874 → 6.076/13.652 | .266/1.500 → .244/2.401 | 19.663/52.318 → 19.507/97.212 | 15.497/34.966 → 15.054/29.885 |

On this particular reversal, the candidate eliminates the 100-fold
unnecessary first intermediate. WAL-present native **query phase**
median falls 91–93% and HTTP median falls 50–57%; HTTP p95 falls
35–61% in these two small samples. This is not a general latency
claim: opening/replay is still hundreds of milliseconds and its
measurements move in both directions, checkpoint-only controls are
mixed, and a different selectivity distribution or collided summary
may not benefit. The planning improvement and remaining replay cost
must be treated separately.

A separately generated dataset subjected to the same 20 actual bounded
transactions through the **candidate** HTTP server also reopened with
the exact final RDF oracle and selected B in both WAL and checkpointed
states. This independently validates the write-side effective-operation
summary, not only the candidate's replay of the prior binary's WAL.
The focused test additionally deletes an entire anchor, keeps the
nonzero conservative planning hint, and verifies that a later
insertion becomes visible rather than being pruned.

Final local qualification: overlay summary unit test, focused managed
selectivity test, disk term, join degree and partial group regression,
all 66 public CLI commands and failure cases, the full HTTP/SDK suite
and full native engine suite passed. No cross-platform CI or remote
deployment was attempted for this private local candidate.
