# Flat UNION disk graph scoping

The opt-in managed HTTP switches for default and named reads now admit a
single flat UNION of 2–16 nonempty branches, either within a constant
named graph or in the outer group. Each branch may contain ordinary
triples and, at the outer level, constant named graph basic groups. The
complete reference set (up to 16 named graphs plus default if required)
is opened under the existing catalog pin; the original algebra evaluates
the query without rewriting UNION, changing bag multiplicities, or
eliding a branch because it appears empty. SELECT/ASK only; modifiers,
filters, anonymous patterns, variable graphs, OPTIONAL, property paths,
nested UNION and other unsupported combinations retain normal full
catalog reads. The default service configuration is unchanged.

The installed HTTP correctness test compares exact bags, including
duplicate bindings, unbound variables and a join across a shared RDF
blank node. It checks absent/empty names, required-file verification even
for ASK with an earlier successful branch, independent switches,
cache and no-cache cases, committed changes, stale catalog responses,
fallback for unsupported queries and whole-catalog readiness.

## Synthetic warm loopback benchmark

One Release-style C++20 -O2 native executable was used for both service
configurations. Linux x86-64 shared AMD EPYC 7763 host, logical CPU 4,
one HTTP worker. The fixture has 130 named graphs, including 128
irrelevant graphs with 1,024 triples each (131,072 irrelevant triples).
Each order uses one unchanged committed catalog for both configurations;
the harness alternates request order per iteration after 20 warmups.
Four query shapes, 120 timed results per shape and configuration in each
of two opposite orders: all 1,920 timed outputs matched the exact expected
TSV headers and row bags. HEAD did not change in either order.

| Shape | Standard first p50/p95 ms | Scoped first p50/p95 ms |
| --- | ---: | ---: |
| cross_named_union | 2.656/4.508 → 1.247/1.982 | 2.692/3.855 → 1.324/2.356 |
| default_named_union | 2.624/4.333 → 1.301/2.456 | 2.605/3.844 → 1.332/2.092 |
| default_union | 2.564/4.445 → 1.247/2.136 | 2.545/3.760 → 1.256/2.045 |
| local_named_union | 2.561/4.374 → 1.228/2.337 | 2.695/4.005 → 1.268/2.167 |

Every observed median and p95 was lower with scoping; median reductions
were about 49–54% for these particular queries and irrelevant graph set.
The measurement is a same-binary opt-in comparison, not a general SPARQL
speedup, cache-only speedup, concurrent-write throughput or production
latency claim. It does not retest a release artifact.

```sh
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit     --unions --unrelated 128 --noise-size 1024 --iterations 120
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit     --unions --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

[Exact binary and catalog HEAD hashes and raw phase summaries](p2-flat-union-scope.json).
