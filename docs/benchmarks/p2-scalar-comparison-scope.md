# Scope elementary RDF value comparisons

For opt-in managed disk graph reads, the existing scalar-filter guard
now also admits one elementary comparison (`=`, `!=`, `<`, `<=`, `>`,
`>=`) per eligible group between a mandatory triple-bound variable and
a recognized RDF constant term, in either operand order. Existing
sameTerm-with-IRI rules remain unchanged. This is graph selection only:
the ordinary evaluator handles promotion, RDF type errors and value
comparisons. The guard excludes nested expressions, unbound variables,
two-variable comparisons, unsupported constants, aggregates with filters,
variable GRAPH names and other noneligible algebra. No default service
configuration changes.

The installed HTTP regression compares exact result bags across numeric
promotion, reverse operand order, string inequality, typed date bounds,
incompatible RDF types, named/outer and cross-graph filters, absent and
empty graphs, required-file errors, whole-catalog readiness, fresh
commits and exact catalog versions, with and without the reuse cache.

## Warm synthetic loopback

Same freshly built C++20 -O2 native executable for standard and both
scope switches enabled, shared Linux x86-64 host with logical CPU 4
affinity, one worker. 130 named graphs, 128 unrelated graphs × 1,024
triples = 131,072 irrelevant triples. Each order used one unchanged
catalog for both configurations and alternated request order. After
20 warmups per shape and configuration, 120 timed requests per
shape/configuration/order; all 1,920 results matched the exact expected
TSV header and row bag. Duplicate join rows were retained and HEAD
was unchanged in each run. This build and all measured records were
recreated following a transient development environment restart; no
results from the earlier environment are pooled here.

| Shape | Standard first p50/p95 ms | Scoped first p50/p95 ms |
| --- | ---: | ---: |
| cross_named_numeric | 9.063/21.136 → 4.490/12.551 | 9.743/29.687 → 4.752/15.188 |
| default_named_numeric | 9.043/29.975 → 5.314/11.462 | 9.630/24.773 → 5.210/21.776 |
| default_numeric | 8.448/21.230 → 4.515/9.703 | 10.025/25.565 → 4.906/17.760 |
| named_date | 8.895/19.423 → 4.756/9.657 | 9.654/25.693 → 4.810/15.960 |

All eight paired medians and p95s improved; median reduction about
41–51% in this fixture. This is an optional same-binary graph-open
optimization, not a claim about arbitrary filters, general query
throughput, concurrent writes, production latency or a released artifact.

```sh
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit     --comparisons --unrelated 128 --noise-size 1024 --iterations 120
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit     --comparisons --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

[Raw summaries and exact binary/catalog HEAD hashes](p2-scalar-comparison-scope.json).

## Regression environment note

In the restarted shared development environment, the initial full HTTP
run failed on a normal SHACL validation whose fixture configured 350 ms
for launching and completing a native subprocess. A second isolated
candidate run also failed on a normal validation. With the exact
pre-change CLI source linked against the same rebuilt core,
the original isolated fixture passed, failed on a normal validation
deadline, and passed again in three runs (baseline executable SHA-256
`649a2580b86af1e265b10d2c3a0d796c639ccf740ea248b54e5268472932bf03`).
The comparison guard is not part of `dataset-validate`.
The fixture now uses an ordinary 3-second budget for normal validation
and retains a separate 350 ms held-reader deadline check, including
the 504/no-result response, sub-two-second observation and a subsequent
successful read after releasing the lock. This changes only test
configuration, not server defaults or production deadline enforcement.

The full HTTP suite was covered in segments on the same candidate
executable. The first run completed the cases preceding SHACL. A
separate rerun stopped at an intermittent five-second process startup
timeout in authentication (which passed in the first run). Authentication,
the corrected SHACL fixture, and all 20 subsequent original cases then
passed in their original order, including Graph Store. CLI and focused
comparison tests also passed. This is complete case coverage across the
recorded segments, not an uninterrupted single successful suite run.
