# Default graph cache across unrelated catalog publication

The existing opt-in single-default-graph read cache now uses the same
byte-verified reuse rule as a constant named scope: a catalog publication
alone does not invalidate a graph whose exact metadata, base layout,
bytes and WAL components match. Every read still checks expected catalog
version before reuse; the token returned is the current catalog. Changed
components, sidecars, workspace, graph identity, cancellation and errors
retain the existing validation/fallback. This is not unrestricted
dataset-query caching.

```sh
taskset -c 4 python3 tests/benchmark_named_cache_unrelated.py \
  /path/to/baseline/triplebit --candidate /path/to/candidate/triplebit \
  --scope default
```

Linux/ext4 shared host, logical CPU4 affinity, GCC14.2 -O2. A default
graph with 16,384 stable points plus 32 toggles and one marker in a
separate named graph. Default has 64 WAL segments; each epoch modifies
only the named marker. Same starting seed copied for each reversed trial;
120 measured cycles per variant per trial, two queries exactly checked
per cycle. All 960 measured graph queries matched. Both rounds exported
exactly 16,417 quads with identical digest, and seed files were unchanged.
Native tests confirm no WAL replay on an unchanged default graph
following a named commit, fresh token, stale version refusal and immutable
prior views.

| Round | Variant | After commit p50/p95 ms | Repeat p50/p95 ms | Worker CPU s |
|---:|---|---:|---:|---:|
| 0 | baseline | 78.478/144.489 | 8.862/18.938 | 11.150 |
| 0 | candidate | 10.379/24.250 | 9.166/26.572 | 2.820 |
| 1 | baseline | 84.404/145.857 | 9.302/21.986 | 11.750 |
| 1 | candidate | 11.121/27.336 | 9.818/27.151 | 2.960 |

Median of the two measured medians fell from 81.441 to 10.750 ms
(86.8%) following an unrelated commit; median p95 fell from 145.173 to
25.793 ms. Ordinary repeat queries had similar medians and higher p95
in these trials; no repeat-query speedup is claimed. Worker CPU fell
from 11.45 to 2.89 seconds in this serial workload. These figures do
not establish concurrency throughput, overall database performance or
a production SLA. [Complete evidence](p2-default-cache-unrelated.json).
