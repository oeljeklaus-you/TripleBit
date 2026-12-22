# Matched reference read rerun after bounded grouping and numeric-window optimization

Fresh same-host rerun on 2026-12-22 of the prior [synthetic five-case benchmark](p2-reference-synthetic-reads.md), using main 6a56e33 and pinned Oxigraph 0.5.4/Jena 5.4.0. Identical generated triple counts and queries. Jena TDB2 is the untimed oracle; both engines matched every RDF result bag and count. 4,000 timed loopback HTTP reads, 100 observations per query/engine/reversed order, one pinned but nonexclusive logical CPU, ext4 scratch, standalone disk reader (one worker, 64 MiB query workspace), Oxigraph disk read-only. [Raw data and build hashes](p2-reference-synthetic-reads-6a56e33.json).

| Triples | Query | Results | TripleBit p50 / p95 (ms) | Oxigraph p50 / p95 (ms) |
|---:|---|---:|---:|---:|
| 36,864 | point | 1 | 1.644–1.769 / 3.546–4.349 | 0.620–0.660 / 2.769–4.181 |
| 36,864 | properties | 1 | 1.816–2.011 / 4.202–5.052 | 0.779–1.220 / 1.534–4.121 |
| 36,864 | three_hop | 1 | 1.974–2.491 / 5.224–6.075 | 0.656–0.763 / 1.755–1.952 |
| 36,864 | numeric_join | 20 | 6.544–7.485 / 13.029–15.915 | 2.059–2.080 / 4.541–4.567 |
| 36,864 | group_count | 64 | 3.761–6.505 / 8.148–16.486 | 7.195–7.352 / 13.134–16.051 |
| 294,912 | point | 1 | 1.825–2.097 / 4.111–10.755 | 0.923–1.110 / 4.817–5.901 |
| 294,912 | properties | 1 | 3.010–3.528 / 7.960–12.065 | 0.637–1.558 / 1.940–6.887 |
| 294,912 | three_hop | 1 | 1.941–3.437 / 3.855–16.013 | 0.701–1.007 / 2.570–3.133 |
| 294,912 | numeric_join | 146 | 40.885–58.365 / 68.898–195.263 | 18.281–19.080 / 34.872–55.980 |
| 294,912 | group_count | 64 | 10.727–12.762 / 23.497–27.427 | 59.957–68.958 / 117.661–161.214 |

In the new matched comparisons at 294,912 triples, the 64-group count now has a lower TripleBit median in both orders: 12.76 vs 68.96 ms and 10.73 vs 59.96 ms (approximately 5.4–5.6× faster). The small 36,864-triple group count has lower median in both arms as well, but the ranges of p95 overlap. This is evidence for **one specific grouped-count shape**, not a general graph database performance claim. Point reads, property gathering, three-hop traversal and numeric joins still show higher TripleBit medians in this benchmark. Host load is nonexclusive; do not compare absolute latencies across the earlier and current run as controlled A/B. The standalone group-count and numeric-window A/B reports separately isolate our code changes. No production SLA, BSBM score, memory equivalence or durable write claim is made here.

Next: matched fixed-offer persistent HTTP read/write workloads with both engines, exact acknowledged RDF recovery, and explicit separation of TripleBit's application-level idempotency receipts from ordinary SPARQL update acknowledgment.
