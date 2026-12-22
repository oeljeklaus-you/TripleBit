# Live subject-ID reuse for disk OPTIONAL

A nested single-triple OPTIONAL can reuse the subject dictionary ID
just obtained from its input scan if the active graph, variable and
live binding object are identical. The hint is scoped to the callback,
restored on every exit and not used for blank nodes, correlation,
copied rows or different variables/graphs. No lexical-string cache or
persistent state is introduced. A deterministic engine regression
counts actual reuse and checks fallback cases and RDF bags.

## Matched CLI profile

Same synthetic 294,912-triple graph and 2,048 exact rows as the
[seeded OPTIONAL binding experiment](p2-optional-seeded-profile.md),
with that optimization as the baseline. Rebuilt one snapshot shared
by both native binaries; 32 fresh CLI process measurements in reversed
order, 8 per binary/order, equal RDF bags and unchanged snapshot.
64 MiB workspace, Linux/ext4, nonexclusive host.

| Order | Baseline / candidate median elapsed ms | Baseline / candidate child CPU ms |
|---|---:|---:|
| A/B | 292.438 / 210.202 | 287.861 / 208.077 |
| B/A | 307.382 / 154.919 | 305.265 / 152.873 |

The child CPU median decreased in both orders by 27.7% and 49.9%,
but the magnitude is variable. Tracked workspace remained 708 bytes;
index operation counts were unchanged. The exclusive OPTIONAL phase
itself was mixed (0.575 → 0.979 and 1.093 → 0.731 ms), so the timings
do not isolate that phase's cost.

The small separate HTTP/Jena 5.4.0 correctness check (36,864 triples,
256 exact result rows, 32 timed reads) also matched; median and p95
both worsened in A/B and improved in B/A. This is neither a general
throughput claim nor evidence of a reproducible HTTP tail reduction.
[Raw measurements and exact binary digests](p2-optional-subject-hint.json).

Reproduce the CLI trial with
`tests/benchmark_optional_seeded_profile.py` and the two binaries,
and the HTTP check with `tests/benchmark_range_guard_cache.py --items
8192 --samples 8 --fixture distributed-997 --case optional_bound`.
