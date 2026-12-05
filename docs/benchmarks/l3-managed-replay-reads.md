# L3: reuse checked lexical index probes within WAL replay

A diagnostic build timed parsing, opening the captured disk-backed dataset,
and SPARQL execution separately on 391 HTTP reads during a 10M-edge mixed
load. Engine p99 was 0.36 ms for parsing, 48.53 ms for opening the view,
and 2.96 ms for execution. Opening accounted for 95.6% of the summed
engine time of its ten slowest samples. This does not attribute every
end-to-end outlier to the database: HTTP queueing and scheduling are
outside those three timers.

During one replay, successive lookups for different terms probe many of the
same immutable binary-search entries. The replay caches at most 31 short
lexical probes in addition to the existing cache of resolved terms. Each
cached probe has already passed lexical-index and term CRC checks. A
miss or a term beyond the slot goes through the usual checked read. There
is no sharing across snapshots, views, HTTP requests or processes. Both
caches fit in 8 KiB of the existing replay reserve. The cache does not
skip validating any WAL segment, reuse a stale graph, or change durability.

## Controlled comparison

The same frozen managed catalog has 600 committed marker replacements
across a default and a named graph, plus one initial marker transaction.
Each trial uses two persistent HTTP disk readers with 64 reads per client.
Each read checks the fixture point-query answer and matching committed
markers in both graphs. Each scale runs baseline, candidate, candidate,
baseline on the same host without changing HEAD. Both A/B binaries carry
the same local diagnostic instrumentation. The shipped CLI does not log
those per-query details.

| Edges | Baseline p99 (two trials) | Candidate p99 (two trials) |
| ---: | ---: | ---: |
| 1,000,000 | 44.13 / 70.52 ms | 33.86 / 32.64 ms |
| 10,000,000 | 77.07 / 132.35 ms | 33.90 / 29.51 ms |

Both scales match the independent sorted N-Quads digest after reopening.
These are fixed WAL, warm-file observations, not a guarantee of concurrent
read p99 or completion of L3. The test fixture also checks exact behavior
of terms already in the base, absent terms, long terms, new-view lexical
index corruption and WAL corruption.

```sh
python3 tests/l3_managed_replay_reads.py "$FIXTURES" "$BASE_CLI" "$CANDIDATE_CLI" "$OUT"
```

## One natural mixed-load pair

Both 10M trials overlapped a full checkpoint in the opt-in deferral mode,
800 successful two-graph transactions, and two disk readers. Both deferred
after two optimistic attempts. The baseline had diagnostic tracing on;
the candidate was a clean release build. This is a corroborating run,
not a controlled estimate of the effect during mixed load.

| Build | Overlap reads | Read p95 / p99 / max | Overlap write p99 / max |
| --- | ---: | ---: | ---: |
| Baseline | 239 | 32.49 / 59.88 / 137.87 ms | 94.97 / 265.21 ms |
| Candidate | 227 | 38.05 / 51.89 / 72.79 ms | 55.69 / 492.12 ms |

Both acknowledged every transaction and matched the same independent
sorted N-Quads digest before and after a quiet checkpoint retry. The p95
overlap read and slowest write did not improve. Whole-run read p99 also
rose from 59.88 to 86.21 ms, outside the overlap-only comparison. Neither
this run nor the fixed-catalog trial proves L3 tail acceptance.

[Raw paired samples and phase timings](l3/managed-replay-reads.json.gz).
