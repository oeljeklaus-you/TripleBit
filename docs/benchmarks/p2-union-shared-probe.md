# Selective outer bindings: independent UNION BGP probes

2026-12-24 UTC+08, Linux -O2, baseline `0384238`. One immutable
46,422-triple disk snapshot, 16,384 order-like subjects; 14 initial
VALUES bindings, including duplicates. Four alternating
baseline/candidate/candidate/baseline trials, eight measurements per
shape per trial. All 96 calls returned the independently calculated
12-row result bag, including overlapping branches and duplicate inputs.
The snapshot SHA-256 was unchanged.

| Shape | Baseline p50 (ms) | Candidate p50 (ms) | Baseline p95 (ms) | Candidate p95 (ms) | Scan rows before → after |
|---|---:|---:|---:|---:|---:|
| Different shared domains | 325.51–327.72 | 6.75–8.05 | 347.26–347.45 | 7.05–9.15 | 191,170 → 26 |
| Two-triple branch | 1,916.97–2,064.89 | 7.14–7.46 | 2,163.64–2,563.06 | 7.82–9.74 | 305,858 → 32 |
| One branch with local FILTER (fallback) | 393.74–398.59 | 160.88–185.30 | 586.71–801.80 | 173.93–217.41 | 191,170 → 76,488 |

Independent disk UNION branches consisting entirely of plain triple
patterns, without filters, anonymous variables or correlation, can use
each branch's shared bindings as index probes. The usual compatibility
join and branch multiplicity are preserved. Branches with no shared
variables are still evaluated without constraints. Filtered and other
algebra branches still evaluate independently. The third case demonstrates
this fallback rather than changing filter scope.

This is a selective join benchmark, not a general UNION speedup. It
includes CLI launch and profile overhead, not concurrent HTTP throughput.
It deliberately exercises the previous repeated scan on selective outer
bindings, rather than a broad unbound join.

Reproduce:
```sh
python tests/benchmark_union_shared_probe.py /path/baseline/triplebit /path/candidate/triplebit --output /tmp/union-probe.json
```
[Raw profiles and timings](p2-union-shared-probe.json).
