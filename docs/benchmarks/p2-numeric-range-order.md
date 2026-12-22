# Disk numeric range precheck: nested conjunction and bound order

The strict integer-window precheck now recognizes matching upper/lower bounds in either order inside a bounded pure conjunction, including simple term equality/inequality alongside complete windows. Unsupported or unpaired leaves disable the guard; it does not partially prune a disjunction or volatile expression. Each window caches its last parsed center term by dictionary ID within its immutable BGP. Wider or non-integer values continue to the full evaluator. No durability or final RDF comparison behavior changes.

## Matched previous/candidate run

Same exact synthetic 294,912 triples and frozen disk snapshot, 146 numeric-join result rows. Jena TDB2 5.4.0 supplies exact reference bags. Same ext4 scratch, pinned CPU 4 (nonexclusive), serial loopback HTTP client, fresh connections, 64 MiB query workspace, one worker. Two engine orders, 100 observations each for numeric join and point control, plus warmups. All 800 timed results matched the independent oracle. [Raw observations](p2-numeric-range-order.json) include binary/source hashes and native profiles.

| Order | Query | Baseline p50/p95 ms | Candidate p50/p95 ms |
|---|---|---:|---:|
| baseline, candidate | numeric join | 47.744 / 68.250 | 40.466 / 60.945 |
| candidate, baseline | numeric join | 51.314 / 97.303 | 40.729 / 83.364 |
| baseline, candidate | point control | 2.092 / 4.080 | 1.819 / 9.016 |
| candidate, baseline | point control | 1.443 / 2.606 | 1.181 / 1.782 |

The matched numeric-join p50 decreased 15.2% and 20.6%; p95 decreased 10.7% and 14.3%. The native profile had 1,024 → 147 BGP rows and filter evaluations (85.6% reduction), identical 146 rows, identical 1,027 scan opens and 2,050 scanned rows. This is pruning after binding the endpoints, not an index-range seek or a reduction in physical reads; the single profiled wall time was slower, so the two-arm HTTP timings and noisy point control matter. No whole-engine or competitor speedup is claimed.

```sh
TMPDIR=/path/to/ext4/work taskset -c 4 python3 tests/benchmark_group_id_count.py \
  /path/to/baseline/triplebit /path/to/candidate/triplebit /path/to/apache-jena-5.4.0/bin \
  --items 65536 --samples 100 --case numeric_join
```

The first candidate recognized the reversed window but did not prune the actual nested benchmark; it was not published. The final candidate also corrects the grouped-ID profile's peak logical group rows, discovered in Ubuntu CI #561. The old binary reproduced the unchanged 1 MiB fixture's assertion and the corrected binary passed the entire same fixture, including high-cardinality spill and DISTINCT fallback. Native engine, dataset CLI, installed bare HTTP and native exact TSV comparison passed. Optional RDF parser/W3C extra coverage could not be repeated locally due to blocked dependency download. Full CI remains a separate gate.
