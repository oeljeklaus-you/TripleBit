# Indexed probes into independent SELECT subqueries

2026-12-24 UTC+08, Linux -O2, baseline `e2bcdf1`. One immutable
40,960-triple synthetic snapshot, 14 outer bindings including repeated IDs
and a hidden variable with the same spelling as a subquery local. Each of
three shapes was measured in baseline/candidate/candidate/baseline order,
eight fresh sequential CLI profile invocations per shape per trial.
All 96 result bags matched independently generated expectations; the
snapshot SHA-256 was unchanged.

The candidate restricts an independent, modifier-free SELECT subquery
whose nonempty plain BGP always binds every projected variable, using
only shared, bound, projected terms. The transparent single-subquery
Group wrapper passes the left solution to the join; hidden locals are
never seeded. The general independent evaluation remains for modifiers,
filters, anonymous patterns, unbound projections, complex algebra and
correlation. OPTIONAL preserves its unmatched fallback.

Ranges of per-trial end-to-end p50 and p95 (milliseconds):

| Shape | Baseline p50 | Candidate p50 | Baseline p95 | Candidate p95 |
|---|---:|---:|---:|---:|
| Projected point | 405.06–408.44 | 4.83–5.25 | 451.23–508.04 | 5.54–6.73 |
| Hidden local join | 1658.76–1702.30 | 5.13–5.55 | 1737.29–1769.40 | 8.19–9.26 |
| Independent ORDER/LIMIT control | 258.24–273.70 | 222.51–241.26 | 297.58–299.44 | 247.56–266.24 |

The ORDER/LIMIT control retains independent evaluation; timing variation
does not establish a gain for that path. The old inner subquery profiler
did not count its scans in the outer profile, so scan counters are not
directly comparable. These are selective synthetic shapes, not a general
SPARQL throughput or HTTP latency claim. The engine regression exercises
hidden-variable independence, duplicates, missing keys, unbound projection,
ORDER/LIMIT independence and OPTIONAL; the selective profile verifies one
actual scan row. Full engine, 70-command CLI and source HTTP regressions pass.

Reproduce with `python tests/benchmark_subquery_shared_probe.py BASE CANDIDATE --output result.json`.
[Raw paired results](p2-subquery-shared-probe.json).
