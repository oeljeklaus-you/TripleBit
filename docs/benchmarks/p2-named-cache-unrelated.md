# Verified named graph reuse across unrelated commits

The [constant named replay cache](p2-named-cache.md) originally invalidated
on every catalog version, even when the selected graph was byte-identical.
This optimization admits reuse across an unrelated commit only after the
fresh catalog pin, exact selected graph identity and entry, base layout,
base and WAL raw byte fingerprints and file identities all match.
A stale expected catalog version is still refused before using the cache;
the same immutable graph is returned with the **current** version.
Default graph reuse remains unchanged.

```sh
taskset -c 4 python3 tests/benchmark_named_cache_unrelated.py \
  /path/to/baseline/triplebit --candidate /path/to/candidate/triplebit
```

The fixture has 16,384 static points plus 32 toggle rows in the hot named
graph with 64 committed WAL segments. A separate graph has one marker.
Each epoch durably updates only that unrelated marker, then both native
workers issue one post-commit query followed by another same-version
query. Request order alternates by epoch and round. Both workers use the
same copied catalog in each round, identical query/expected witness and
no concurrent writer. Each round checks 120 measured queries per kind
per worker, plus eight warm epochs. Each durable update and reopened
full RDF is checked, with 16,417 exact quads and identical digest; the seed
manifest did not change. Two complete rounds yielded 960 measured reads.

The first execution completed round zero, then the executor interrupted
round one (no partial observations used). A second independent run used
`--repeats 1 --round-offset 1` to reproduce the reversed round on the
same logical seed. Raw data records this distinction and the standalone
baseline. Linux x86-64 shared cloud, one logical CPU; hashes and arm
details in [raw evidence](p2-named-cache-unrelated.json).

| Read condition | Baseline p50 / p95 ms | Candidate p50 / p95 ms |
|---|---:|---:|
| After unrelated durable commit | 56.818 / 92.429 | 8.499 / 18.024 |
| Same catalog version | 7.899 / 13.307 | 8.021 / 15.035 |

The values are medians of the two per-round quantiles. After unrelated
commits p50 fell 85.0% and p95 80.5% in this serial workload; median
worker CPU per round was 8.40→2.185 seconds. Same-version medians did
not materially improve. This is not offered-load throughput or a
production concurrency/SLA claim; the write path and consistency
semantics were unchanged.

Full native engine, managed CLI and installed RDF-capable HTTP regression
passed. The engine asserts no WAL replay across an unrelated publication
using its private recovery probe, verifies the new token, immutable
prior view, and rejects the old expected version. HTTP tests recheck
exact result after unrelated changes and missing/corrupt selected WAL.
