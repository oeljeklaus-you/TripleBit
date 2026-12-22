# Scoped constant multi-graph disk JOINs

The opt-in `--dataset-scope-named-reads` now also covers a basic
conjunction of up to 16 distinct constant named graph IRIs, optionally
with ordinary default-graph triples. It opens all required graph views
under the same committed catalog pin; repeats share a view, missing names
keep SPARQL GRAPH semantics, and required damaged payloads still fail.
The default graph is opened only when needed. It does not rewrite the
JOIN or alter RDF term identities or bag multiplicities.

## Reproduce the paired measurements

```sh
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --unrelated 128 --iterations 120 --joins
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --unrelated 512 --iterations 120 --joins --reverse
/path/to/venv/bin/python -I tests/benchmark_named_disk_scope.py \
  /path/to/bin/triplebit --unrelated 128 --iterations 120
```

Each JOIN fixture contains two small named graphs and one default
triple, plus 16 triples in each unrelated named graph. The two-named-graph
JOIN returns the same term twice; the default-plus-two-named-graph JOIN
returns it once. The single-graph control uses the earlier one-graph
fixture unchanged.

On 2026-12-22, two loopback one-worker services ran the identical native
binary, one standard and one scoped, against each frozen catalog. Every
response was checked byte-for-byte with its expected TSV, including both
duplicate JOIN rows. After 20 warm-up pairs, 120 pairs per shape were
measured, alternating mode order; the 512-noise fixture starts in the
opposite mode. All catalog HEAD bytes remained unchanged. The binary
SHA-256 was
`54a45503d17845ccfd3178ff0d84e30cfe463f825ab7497922067b8181289aab`.
The wheel was installed locally in the isolated Linux x86-64 environment.
See [raw paired JSON](p2-multi-named-disk-scope.json).

| Named graphs | Shape | Standard p50 (ms) | Scoped p50 (ms) | Standard p95 (ms) | Scoped p95 (ms) |
|---:|---|---:|---:|---:|---:|
| 130 | Two named JOIN | 12.806 | 7.387 | 35.992 | 37.218 |
| 130 | Default + two named JOIN | 11.935 | 6.687 | 46.151 | 25.222 |
| 514 | Two named JOIN | 26.223 | 9.601 | 56.663 | 28.902 |
| 514 | Default + two named JOIN | 24.098 | 9.313 | 72.577 | 26.755 |
| 129 | Single named point | 12.159 | 7.533 | 42.976 | 26.844 |
| 129 | Single named three-hop | 11.838 | 7.331 | 40.706 | 26.677 |

At 514 named graphs, median latency decreased by 63% and 61% for the
two JOIN shapes, respectively. The small two-named JOIN's p95 was
slightly higher (35.992 to 37.218 ms), so the evidence is not a claim
of universal latency improvement. All 1,440 measured responses in
the JOIN and single-graph control tests matched, with no catalog writes.

The engine and HTTP regression tests separately verify multi-graph
scope and version/cancellation behavior, missing names and required
payload failure, repeated graph clauses, shared blank-node identity,
duplicate results, default-plus-named dependencies, precise fallback,
external commits and drops, fixed-catalog staleness and independent
whole-catalog readiness. Full native/CLI/HTTP/SDK and the pinned W3C
indirect Graph Store suite passed locally, as did the bare wheel
specialized test.

These are synthetic serial-client measurements, not P99, throughput,
production SLA, or evidence that other algebra shapes use the optimization.
