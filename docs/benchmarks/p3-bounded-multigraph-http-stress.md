# Candidate-only multi-graph HTTP offered-load stress

Unlike the [matched HTTP comparison](p3-bounded-multigraph-http.md),
this is one candidate-only 20-second offered-load run. The same two
registered 65,544-triple graphs, recorded writes, authorization, workspace
and scheduled WAL maintenance are used. The writer offers 400 updates
(20/s) and two readers each offer 80 cross-graph reads (4/s).

```sh
python3 tests/benchmark_bounded_multigraph_http.py /path/to/baseline/triplebit /path/to/candidate/triplebit /path/to/installed/triplebit-serve --candidate-only --items 65536 --writes 400 --write-interval .05 --read-rate 4
```

- 347 of 400 offered writes completed (53 slots missed, no busy refusal,
  conflict or lost reply). All 160 reads completed with valid
  cross-graph snapshot epochs. There were no duplicate receipts or
  unobserved IDs that later appeared.
- Write due-to-reply p50/p95: 45.33/118.59 ms; actual service p50/p95:
  42.57/87.72 ms.
- Read due-to-reply p50/p95: 41.21/79.76 ms; service p50/p95:
  41.01/79.51 ms.
- Both scheduled WAL-only compactions deferred, after 51 and 118 ms.
  Successful managed metadata probes observed 248 and 502 WAL segments
  before the attempts, and 694 at the final scrape. Receipt usage was
  347/1024, so receipt capacity was not yet the limiting factor. Final
  logical catalog bytes were 32,333,064; allocated bytes were 35,258,368.
- Final reopened full RDF, the combined version chain and all 347 recorded
  replays matched; replays did not change HEAD. The observed service RSS
  high-water mark was 103 MB and largest observed child about 25 MB.

This run is useful for identifying maintenance pressure: at 20 offered
writes/s, the candidate missed 13.25% of write slots and grew its WAL
without a successful compaction. 347 confirmations in a nominal
20-second window are not a sustained throughput guarantee, and the run
does not establish superiority to another engine. Longer, controlled
maintenance-inclusive schedules and workload-specific admission
limits are required before a production capacity claim.

[Raw per-slot observations](p3-bounded-multigraph-http-stress.json).
