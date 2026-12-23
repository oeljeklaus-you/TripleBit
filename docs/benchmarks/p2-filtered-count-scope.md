# Count filtered mandatory bindings within selected disk graphs

The opt-in default and constant named graph scopes now admit the bounded
scalar-filter conjunction already available to basic SELECT/ASK for
`COUNT(*)`, `COUNT(?variable)` and DISTINCT counts, including variable-only
GROUP BY, ORDER BY and paging. Every recognized filter leaf must refer to
a mandatory triple variable in its own group; no VALUES, EXISTS, OR,
arbitrary expressions, HAVING or non-COUNT aggregates enter this slice.
The original SPARQL evaluator computes the aggregate; this is not a
precomputed count, and it does not change RDF or graph identity.

Two synthetic runs on a shared Linux x86-64 host (CPU 4) compare the same
binary with scoped reads disabled/enabled. There are 130 named graphs,
128 of which hold 131,072 irrelevant triples. Each of four query shapes
has 120 samples and 20 warmups per mode per run. All 1,920 measured and
320 warmup responses match exact TSV including grouped ordering and
distinct counts. The catalog HEAD remains unchanged during each run.
Executable SHA-256: `4bf11f0cbc20794ab950b3b71a2e2027f9b8d414187b688c156329c7a49a0e77`.

| Query | Standard-first p50 (ms) | Scoped-first p50 (ms) | Standard-first p95 (ms) | Scoped-first p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| cross_named_distinct_count | 9.163 → 4.153 | 9.274 → 4.838 | 29.812 → 15.752 | 18.446 → 14.168 |
| default_range_count | 8.366 → 3.677 | 9.106 → 4.927 | 29.248 → 19.874 | 23.127 → 16.044 |
| mixed_grouped_count | 8.927 → 4.565 | 9.676 → 5.897 | 25.672 → 20.068 | 23.212 → 15.307 |
| named_date_count | 8.741 → 3.961 | 9.712 → 5.160 | 25.382 → 13.686 | 22.777 → 25.883 |

Median reductions range from 39.1% to 56.0%. Seven of eight
p95 pairs improved, with reductions up to 47.2%; the reversed
named-date-count p95 increased by 13.6%. Shared-host tails vary;
this is a read-only synthetic small-result workload, not sustained
read/write throughput, a production SLA, or evidence of universally
improved tail latency.

Focused checks in both replay-cache modes verify exact numeric/date
filters, duplicate and DISTINCT counts, unbound count arguments,
grouped order, empty and missing graphs, unsupported shapes, required
payload failures, unrelated payload isolation and stale catalog pins.

```sh
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --filtered-counts --unrelated 128 --noise-size 1024 --iterations 120
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --filtered-counts --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

[Raw summaries and binary hash](p2-filtered-count-scope.json).

## Regression environment

The complete dataset CLI program passed. The complete HTTP program passed
all cases through direct Graph Store; the next existing optional RDF
normalizer structural-cap fixture timed out at its 10-second HTTP client
deadline on the 131,073-duplicate Turtle case. Isolated retries on both
the candidate executable and the immediately preceding native executable
(`ace8d41ecb7a1cd210846b8c2f2425ca34218745335002dd301081652b868ccd`)
reproduced that same client timeout using the installed service package.
The remaining eight HTTP fixture functions all passed on the candidate
in their original order.

The structural-cap fixture alone now uses a 60-second service and
65-second client budget, allowing the parser to reach the original
unchanged size/count limits on a shared host. Both the preceding and
candidate executable passed that complete fixture: the two real
oversized inputs returned 413, the injected normalizer deadline
returned 504, the existing graph remained intact and the subsequent
valid write succeeded. No service default, production deadline,
parser limit or timeout assertion changed. All HTTP cases are covered
in segments, not a single uninterrupted successful suite run.
