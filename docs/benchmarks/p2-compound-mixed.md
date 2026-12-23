# Compound scalar-filter queries under recorded writes

Extend the fixed-offer recorded WAL workload with one mandatory quantity
and date conjunction and 32 unrelated named graphs (32,768 triples).
The synthetic hot graph contains 8,192 stable points, two filter facts
and eight transaction witnesses. Each write replaces eight witness
triples and inserts one ledger entry; each successful read checks the
stable point and both witnesses from one snapshot. Every arm checks
the roster, full RDF including unrelated graphs, full integrity with
the reopened catalog token, and all acknowledged write receipts.

Both 30-second trials reverse arm order; the same native executable,
installed HTTP wheel, seed within each comparison, threshold 8 and
durability options are retained. The two-core higher-rate profile
offers 360 reads and 60 writes per arm; a legacy control has no compound
filter or unrelated graphs. The lower-rate four-core profile offers
120 reads and 30 writes, comparing scope **plus replay reuse** rather
than scope alone. It is a separate experiment, not a matched comparison
to the earlier higher-rate profile. Host load varies on the shared
Linux environment.

| Profile | Trial | Arm | Reads completed | Writes completed | Read p50/p95 ms | Write p50 ms |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| compound | 0 | unscoped | 286/360 | 60/60 | 154.365/474.896 | 170.516 |
| compound | 0 | named-scope | 207/360 | 58/60 | 292.692/723.306 | 397.280 |
| compound | 1 | named-scope | 162/360 | 47/60 | 328.369/1228.183 | 429.876 |
| compound | 1 | unscoped | 254/360 | 58/60 | 221.285/641.935 | 262.043 |
| legacy | 0 | unscoped | 282/360 | 58/60 | 152.353/493.159 | 175.801 |
| legacy | 0 | named-scope | 248/360 | 59/60 | 268.827/579.318 | 301.853 |
| legacy | 1 | named-scope | 198/360 | 58/60 | 320.919/823.604 | 377.323 |
| legacy | 1 | unscoped | 285/360 | 58/60 | 41.743/463.560 | 96.467 |
| reuse-lower | 0 | unscoped | 102/120 | 30/30 | 372.885/1248.306 | 387.906 |
| reuse-lower | 0 | named-reuse | 110/120 | 30/30 | 46.896/1021.522 | 47.983 |
| reuse-lower | 1 | named-reuse | 115/120 | 30/30 | 72.909/925.529 | 96.187 |
| reuse-lower | 1 | unscoped | 120/120 | 30/30 | 64.182/559.657 | 57.651 |

All 2,369 completed reads and 576 confirmed writes across these
three profiles passed their checks; the full RDF for each arm matched its
own recorded outcome. The separate 5-second smoke profile completed
all offered traffic and all 40 write receipts across four arms.
All four benchmark invocations exited 0.

**No sustained performance improvement is established.** Neither
higher-rate pair completed all offered traffic; scope-only arms
completed fewer reads in both compound and legacy trials, with higher
observed read medians and tails. The lower-rate replay-reuse profile
has equal final RDF and all writes acknowledged, but still misses
read slots, and read latency improves in one order and worsens in the
other. Do not compare unmatched latency as if offered load had
completed; the observed write counts and host load differ. Write p95
and read/write p99 are omitted where sample thresholds are not met.
The data do not establish a regression attributable solely to code,
or a production SLA. All optimizations remain opt-in.

Reproduce with the installed wheel and the same native candidate:

```sh
taskset -c 4,5 python -I tests/benchmark_recorded_wal_mix.py /path/to/triplebit /path/to/venv/bin/triplebit-serve --items 8192 --seconds 30 --readers 2 --read-rate 6 --write-rate 2 --threshold 8 --compare-named-scope --compound-unrelated 32 --noise-size 1024
taskset -c 4,5 python -I tests/benchmark_recorded_wal_mix.py /path/to/triplebit /path/to/venv/bin/triplebit-serve --items 8192 --seconds 30 --readers 2 --read-rate 6 --write-rate 2 --threshold 8 --compare-named-scope
taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py /path/to/triplebit /path/to/venv/bin/triplebit-serve --items 8192 --seconds 30 --readers 2 --read-rate 2 --write-rate 1 --threshold 8 --compare-named-reuse --compound-unrelated 32 --noise-size 1024
```

[Raw run evidence, per-arm host observations and executable hashes](p2-compound-mixed.json).
