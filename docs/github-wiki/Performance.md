# Performance

[Home](Home) · [Architecture](Architecture)

TripleBit benchmarks report exact result checks, dataset shape, storage,
runtime, latency distributions and memory. A result is valid for its tested
revision and workload; native runtime and end-to-end HTTP are separate.

| Workload | Evidence |
| --- | --- |
| 10 million distinct patent citation edges | TripleBit 468 MiB logical storage; Jena TDB2 1,480 MiB; Oxigraph 1,058 MiB ([same-host comparison](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/v0.2-acceptance.md#s3--single-node-comparisons)) |
| Warm 2–4-hop traversal on 10M edges | Native prototype p95 0.288 → 0.105 ms ([method and scope](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/benchmarks/memory-traversal.md)) |
| Million-row three-pattern disk join | Latest source-only native p95 lower 24.8% and 14.7% in paired rounds; actual read calls 916 → 547 ([report](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/benchmarks/p2-runtime-multibgp.md)) |

The last two experiments compare TripleBit implementations, not other
engines. Earlier same-host tests showed faster selected warm HTTP queries in
Oxigraph, with sustained writes and checkpoint tails weaker in TripleBit.
The latest native join result does not imply a universal HTTP speedup.

[Benchmark catalog and reproducibility](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/benchmarks.md) ·
[Comparison methodology](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/competitors.md) ·
[Roadmap](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/roadmap.md)
