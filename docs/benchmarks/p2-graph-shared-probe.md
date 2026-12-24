# Selective GRAPH joins on a managed disk dataset

2026-12-24 UTC+08, Linux -O2, baseline `a04cb30`. The same checkpointed
49,152-quad catalog (two named graphs and empty default graph) was used
for alternating baseline/candidate/candidate/baseline trials. Each
shape has eight measured CLI profile calls per binary per trial. All
128 calls match the independently computed 14-row result bag, including
duplicate input subjects. Exact HEAD bytes are unchanged and native
dataset verification passes.

| Shape | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) | Scan rows before → after |
|---|---:|---:|---:|---:|---:|
| Fixed named graph | 329.23–341.71 | 5.09–5.45 | 365.19–385.78 | 6.92–7.03 | 229,376 → 14 |
| Cross-graph join | 656.90–674.04 | 5.19–7.26 | 707.49–739.25 | 6.52–8.89 | 458,752 → 28 |
| Bound graph-name variable | 353.57–396.61 | 4.46–4.52 | 368.62–399.19 | 5.03–5.25 | 229,376 → 14 |
| Filtered second graph (fallback) | 745.83–751.08 | 447.86–454.54 | 785.83–796.77 | 479.19–492.95 | 458,752 → 229,390 |

A disk named GRAPH with an independent plain unfiltered BGP can
restrict probes to already-bound shared variables. Graph selection,
blank scopes, compatible merge and final binding of the graph name
remain unchanged. Graph-local FILTER and other algebra, correlated and
anonymous groups, and eager graph execution retain the original path.
The regression verifies matching local blank nodes, nonmatching
cross-graph blanks, filter scope and duplicated graph-name bindings.

These selective shapes deliberately trigger the previous repeated
full-scan behavior. The measurements include CLI launch/profile, not
concurrent HTTP throughput or a general cross-graph speedup. A
filtered graph still executes independently.

Reproduce:
```sh
python tests/benchmark_graph_shared_probe.py /path/baseline/triplebit /path/candidate/triplebit --output /tmp/graph-probe.json
```
[Raw profiles and timings](p2-graph-shared-probe.json).
