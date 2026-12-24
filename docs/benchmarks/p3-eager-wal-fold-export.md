# Fold small canonical WAL batches during eager recovery

Eager replay previously decoded and re-encoded each modified predicate
bucket for every committed batch. A large, hot predicate was rebuilt
many times even when a batch touched a few triples. For at least two
WAL segments, fold consecutive canonical batches of at most 64 KiB by
final tag, retaining original dictionary allocation order. Drain at
16,384 distinct tags, merging each affected bucket once per drain;
large and legacy batches keep the original eager application path.
The budgeted disk reader/writer, WAL bytes, checksum/parser validation,
catalog pinning, receipt protocol and durability are unchanged.
The final eager postings and cardinality reflect only the final graph.

Same -O2 native builds, baseline product code 4ac9107 (unchanged
through 53b8f8b), nonexclusive CPU affinity 4–7. Two opposite orders
at each scale and depth. 65,536 and 1,000,000 static points plus 16
rotating epoch witnesses in one predicate; 63 real fenced commits
of 16 deletes and 16 inserts without checkpoint on the live-WAL fixture.
The fixture driver checks all 126 receipts and every RDF row via the
disk reader before timing. The zero-WAL seed is an unaffected control.
Version-pinned full eager N-Quads export elapsed time includes subprocess
opening, recovery and emitting all RDF to stdout; exact sorted comparison
and digest occur outside timing. Every one of the 16 exports matches
the full expected RDF (not sampling) and each same-fixture digest matches.

| Points | WAL segments | Order | Base ms | Candidate ms |
|---:|---:|---:|---:|---:|
| 65,536 | 0 | AB | 110.09 | 190.14 |
| 65,536 | 0 | BA | 166.48 | 190.97 |
| 65,536 | 63 | AB | 488.88 | 128.08 |
| 65,536 | 63 | BA | 478.64 | 192.71 |
| 1,000,000 | 0 | AB | 4736.88 | 4188.02 |
| 1,000,000 | 0 | BA | 3469.02 | 3754.16 |
| 1,000,000 | 63 | AB | 10364.81 | 4240.69 |
| 1,000,000 | 63 | BA | 10005.26 | 3090.74 |

At 63 WAL segments, observed full-export speedup is 2.48–3.82x
at 65,536 points and 2.44–3.24x at one million. The zero-WAL path
does not invoke the fold, yet timings vary (65k control is slower
in both arms); this is shared-host synthetic evidence, not a claim
of universal latency, maximum throughput, or reduced process RSS.
Do not extrapolate to on-line disk queries or write acknowledgements.

Regression covers cancellation of insert/delete tags, aliases,
18,000 distinct small-batch inserts crossing the bounded tag cap,
large-batch fallback, later edits, exact eager/disk agreement
and explicit verification. Full engine, 70 CLI commands and HTTP tests
passed.

```sh
taskset -c 4-7 python tests/benchmark_eager_wal_export.py \
  BASE CANDIDATE FIXTURE_DRIVER SEED_ROOT --scratch SCRATCH
```

Use the existing recorded write pipeline fixture driver's
`setup SEED_ROOT/seed-65536 65536` and
`setup SEED_ROOT/seed-1000000 1000000` first.
[Raw observations](p3-eager-wal-fold-export.jsonl).
