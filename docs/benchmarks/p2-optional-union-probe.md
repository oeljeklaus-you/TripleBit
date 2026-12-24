# OPTIONAL over UNION: branch-specific shared-binding probes

2026-12-24 UTC+08, Linux -O2, baseline source `7bdd19a` (same native
engine as `536ea9a`). Same immutable 46,422-triple disk snapshot,
14 selective outer VALUES bindings including duplicates. Four alternating
baseline/candidate/candidate/baseline trials, eight calls per shape
per binary per trial. All 96 CLI profile calls returned the exact
independently computed 16-row bag, including unmatched rows with
unbound optional variables. Snapshot bytes unchanged.

| Shape | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) | Scan rows before → after |
|---|---:|---:|---:|---:|---:|
| Different shared domains | 414.10–530.34 | 8.05–8.93 | 430.98–849.62 | 11.83–34.34 | 191,170 → 26 |
| Two-triple branch | 1,982.50–2,051.08 | 8.67–9.23 | 2,086.38–2,359.70 | 11.83–15.19 | 305,858 → 32 |
| Filtered branch fallback | 458.79–518.06 | 468.45–474.40 | 498.69–559.64 | 537.11–619.93 | 191,170 → 191,170 |

For a disk OPTIONAL whose independent right group is exactly one UNION
of nonempty, unfiltered plain BGP branches, the left binding can seed
the existing branch-local indexed probes. If no compatible right row is
found, the original OPTIONAL fallback emits the left row. Empty or
filtered branches, anonymous variables, correlations and other algebra
retain the original evaluation; the filtered-fallback control confirms
identical scan-row counts, with noisy timings rather than a guaranteed
improvement. The regression checks local filter scope, matched and
unmatched rows, bag semantics, and branch probe counters.

These deliberately selective shapes exercise the previous repeated
full scans; no general SPARQL, broad unbound join or HTTP throughput
speedup is inferred. The reported latency includes CLI launch and profiling.

Reproduce:
```sh
python tests/benchmark_optional_union_probe.py /path/baseline/triplebit /path/candidate/triplebit --output /tmp/optional-union.json
```
[Raw timings and profiles](p2-optional-union-probe.json).
