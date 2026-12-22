# Matched single-node synthetic reads, December 22, 2026

This is a reproducible **synthetic** benchmark, not the BSBM score. The BSBM archive was not accessible in this environment. Oxigraph 0.5.4 and Jena 5.4.0 archives were verified against the pinned hashes. Jena TDB2 is an untimed reference: every SELECT result bag and triple count from TripleBit and Oxigraph must match Jena, including RDF lexical forms and datatypes. There were 4,000 timed reads across 2 scales, 2 reverse engine orders, 5 queries and 100 observations per engine/order/query; 4,608-triple smoke also passed. No timed or warmup mismatch.

Same ext4 scratch device, Linux host, one pinned logical CPU (not exclusive). One serial HTTP client, fresh loopback connection through JSON decode, fresh servers and first read warmup, no cache flush. TripleBit standalone disk-reader, one worker/64 MiB query workspace; Oxigraph disk read-only mode. Exact binary, generator, input digests and samples in [raw JSON](p2-reference-synthetic-reads.json). This is not a concurrent-write, durability, resource-equivalence or production SLA comparison.

```sh
TMPDIR=/path/to/ext4/work taskset -c 4 python3 tests/benchmark_reference_reads.py \
  /path/to/triplebit /path/to/oxigraph /path/to/apache-jena-5.4.0/bin \
  --items 8192 65536 --samples 100
```

| Triples | Query | Results | TripleBit p50 / p95 (ms) | Oxigraph p50 / p95 (ms) |
|---:|---|---:|---:|---:|
| 36,864 | point | 1 | 2.636–4.133 / 17.840–61.120 | 0.589–0.895 / 2.178–2.395 |
| 36,864 | properties | 1 | 2.942–4.828 / 7.859–10.717 | 0.643–0.969 / 1.604–2.844 |
| 36,864 | three_hop | 1 | 3.462–4.545 / 11.455–12.915 | 0.979–1.223 / 2.831–5.629 |
| 36,864 | numeric_join | 20 | 8.208–13.412 / 19.568–35.340 | 2.878–3.053 / 8.982–10.394 |
| 36,864 | group_count | 64 | 38.828–64.999 / 81.353–233.208 | 7.422–9.011 / 14.874–25.493 |
| 294,912 | point | 1 | 2.398–2.565 / 6.532–12.016 | 0.574–1.361 / 2.065–4.361 |
| 294,912 | properties | 1 | 2.288–2.954 / 5.284–69.639 | 0.651–1.115 / 1.766–4.018 |
| 294,912 | three_hop | 1 | 2.545–3.763 / 7.380–24.933 | 0.614–1.741 / 1.028–6.670 |
| 294,912 | numeric_join | 146 | 54.971–62.316 / 107.070–133.231 | 12.950–15.999 / 25.644–48.045 |
| 294,912 | group_count | 64 | 311.575–324.274 / 551.838–590.620 | 45.494–77.174 / 68.010–177.890 |

Ranges span the two opposite orders, not uncertainty estimates. P99 omitted; 100 samples per case are insufficient for a reliable tail estimate. Oxigraph is faster in these five read cases. At 294,912 triples the category group count returns 64 rows; TripleBit p50 311.575–324.274 ms vs Oxigraph 45.494–77.174 ms. Correlated numeric join returns 146 rows and is another measurable gap. Prioritize the single-pattern GROUP BY COUNT scan (avoid per-triple string bindings where safe), with memory and cancellation checks and full result validation; use the same binary-independent dataset and queries for the follow-up. Host variability affects latency, so compare both orders and record raw samples. No production default or code behavior changed in this benchmark commit.
