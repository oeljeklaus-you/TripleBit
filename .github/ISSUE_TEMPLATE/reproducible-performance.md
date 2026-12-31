---
name: Reproducible performance report
about: Share a benchmark or regression that others can repeat without unsupported comparisons.
title: ""
labels: ''
assignees: ''
---

**Source and workload**
- Exact commit/release and enabled options:
- Input source, legal usage/attribution, checksum, triple count and query text:
- Mode/transport: resident or disk, embedded or HTTP, durable or volatile:

**Environment**
CPU/cores/workers/clients, OS/filesystem, memory and compiler flags, competitor versions/checksums if applicable.

**Protocol and results**
- Exact command(s), warmup, repetitions, order, timeout and sample counts:
- Complete result bag/graph correctness check (including zero rows):
- QPS and p50/p95/p99, import/open wall time and peak RSS; accepted write transactions and inserted/deleted edges separately:
- Raw observations and adverse/failed/insufficient cases:

Compare equal semantics on the same host. Do not treat prior historical results, short/noisy samples or volatile/durable paths as matched comparisons. See `docs/benchmarks/current-scorecard.md` in the repository (current comparison status) and the [historical reproducibility guide](https://github.com/oeljeklaus-you/TripleBit/blob/c488ccf8c06819e51d739878225f368909c0ad56/docs/benchmarks.md).
