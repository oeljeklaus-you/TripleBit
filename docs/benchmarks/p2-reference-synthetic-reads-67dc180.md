# Matched current reference reads after selective query changes

2026-12-24 UTC+08, main `67dc180`. Repeat the
[December 22 benchmark](p2-reference-synthetic-reads-6a56e33.md) on
one nonexclusive pinned logical CPU (4) with identical generated data
and five existing query shapes, 100 observations per engine per query
in each of two reversed launch orders. Jena TDB2 5.4.0 is an untimed
correctness oracle; every timed HTTP query returned the same complete
RDF result bag. The runner verified the Oxigraph 0.5.4 binary and version;
TripleBit executable SHA-256
`87547746811f5ff18688988d6ea545c8e2306877ce65ab08fc7f8f230cfbee62`.
No source or snapshot modification. 4,000 timed reads.

| Triples | Shape | Rows | TripleBit p50 / p95 ms | Oxigraph p50 / p95 ms |
|---:|---|---:|---:|---:|
| 36,864 | point | 1 | 1.061–1.302 / 1.583–2.032 | 0.544–0.582 / 0.887–1.071 |
| 36,864 | properties | 1 | 1.457–1.463 / 2.187–3.029 | 0.597–0.692 / 0.875–1.046 |
| 36,864 | three_hop | 1 | 1.310–1.410 / 2.054–2.382 | 0.652–0.674 / 1.005–1.130 |
| 36,864 | numeric_join | 20 | 4.097–4.663 / 5.979–7.361 | 1.581–1.720 / 2.132–2.797 |
| 36,864 | group_count | 64 | 2.585–3.033 / 4.281–5.772 | 4.765–5.063 / 5.862–8.564 |
| 294,912 | point | 1 | 1.216–1.464 / 2.725–3.220 | 0.453–0.531 / 0.662–0.979 |
| 294,912 | properties | 1 | 1.391–1.582 / 2.274–2.747 | 0.524–0.599 / 0.749–2.574 |
| 294,912 | three_hop | 1 | 1.348–1.419 / 1.924–2.313 | 0.543–0.571 / 0.758–1.119 |
| 294,912 | numeric_join | 146 | 25.141–25.901 / 35.368–40.156 | 8.043–9.471 / 10.443–14.332 |
| 294,912 | group_count | 64 | 5.467–5.883 / 6.869–12.844 | 28.772–29.562 / 53.343–57.083 |

At 294,912 triples the group-count median is 5.0–5.3 times faster in both
matched orders and p95 is also lower. Oxigraph still wins the other
four shapes on median. Both engines' latency changed since December 22,
so the difference across days is **not** a controlled code-change A/B.
These shapes do not independently isolate the recent selective subquery,
MINUS or GRAPH improvement. This comparison establishes neither maximum
concurrent throughput nor durable-write performance or general SPARQL
superiority; Jena is not a timed competitor in this run.

Reproduce: `taskset -c 4 python tests/benchmark_reference_reads.py TRIPLEBIT OXIGRAPH JENA_BIN --items 8192 65536 --samples 100`.
[Raw observations](p2-reference-synthetic-reads-67dc180.json).
