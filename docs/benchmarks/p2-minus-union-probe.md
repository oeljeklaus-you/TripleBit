# MINUS over independent UNION branches: branch-specific indexed probes

2026-12-24 UTC+08, Linux -O2, baseline `45216cd`. Same immutable
46,422-triple disk snapshot, containing 16,384 subjects with order-like
edges and independent exclusion relations. Four alternating runs, eight
measured CLI profile calls per shape and revision per run. All 96 result
bags match independently calculated results, including duplicate left
rows. The snapshot SHA-256 was identical before and after.

| Shape | Rows | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) | Scan rows before → after |
|---|---:|---:|---:|---:|---:|---:|
| Different shared binding domains | 4 | 286.65–306.13 | 5.84–6.02 | 325.59–353.27 | 7.73–7.81 | 158,381 → 24 |
| Disjoint branch and shared branch | 8 | 621.18–623.61 | 5.04–5.14 | 667.74–714.05 | 5.47–6.95 | 344,063 → 20 |
| Two-triple shared branch | 4 | 1,691.20–1,818.51 | 6.04–6.22 | 1,827.99–1,899.08 | 7.41–9.60 | 273,054 → 30 |

The previous general right UNION path independently enumerated branch
solutions per left binding, even if a whole branch had no shared domain.
MINUS requires at least one shared variable and compatibility, not the
whole bag of right-side matches. For a disk MINUS with precisely one
independent UNION of nonempty, unfiltered, plain BGP branches, each branch
now reuses the existing shared-binding indexed probe. Other operators,
filters, anonymous variables, correlated scopes and empty branches retain
the general path. The engine tests cover distinct domains, disjoint
branches, duplicate left rows, fallback and short-circuit profile counts.

These are intentionally sparse, selective queries exposing the previous
repeated full-scan cost. The large gain is not a general SPARQL speedup;
queries with different shapes or many unbound variables may not benefit.
Measurements include CLI process launch, not concurrent server throughput.

Reproduce:
```sh
python tests/benchmark_minus_union_probe.py /path/baseline/triplebit /path/candidate/triplebit --output /tmp/minus-union.json
```
[Raw timing and profiles](p2-minus-union-probe.json).
