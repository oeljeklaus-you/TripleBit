# Same-host reference reads at approximately one million triples

2026-12-24 UTC+08, TripleBit source `e43b60a`, executable SHA-256
`3243a19e2b6333cf5e2dde285adae101fa297bd9c82b969e24a1b7ac51a7045b`.
The [fixed synthetic reference workload](p2-reference-synthetic-reads-67dc180.md)
was scaled to 222,222 items (999,999 triples), same host, CPU affinity 4–7,
9.7 GiB RAM and temporary databases on `/tmp` tmpfs. One TripleBit worker with
64 MiB query workspace, sequential loopback HTTP client; stock Oxigraph
0.5.4 CLI/HTTP, Jena TDB2 5.4.0 as independent untimed result oracle. Two
reversed launch orders, 50 timed observations per engine/shape/order,
1,000 timed requests total plus warmups. Every result bag and imported count
matched Jena. TripleBit snapshot and input remained unchanged; input SHA-256
`567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`.

| Shape | Rows | TripleBit order 1 p50/p95 ms | Oxigraph order 1 | TripleBit order 2 | Oxigraph order 2 |
|---|---:|---:|---:|---:|---:|
| Point | 1 | 2.292/5.924 | 0.672/1.261 | 2.188/6.037 | 0.710/4.012 |
| Properties incl. OPTIONAL | 1 | 2.733/5.471 | 0.875/1.635 | 2.340/7.144 | 1.132/2.351 |
| Three hop | 1 | 2.163/4.222 | 0.961/2.505 | 2.635/6.619 | 0.729/1.614 |
| Numeric join | 494 | 118.537/208.787 | 52.198/118.731 | 127.296/184.734 | 60.392/101.996 |
| Group count | 64 | 18.034/35.632 | 142.347/254.378 | 21.271/28.189 | 145.742/219.606 |

Group-count median is 6.9–7.9 times faster for TripleBit on this specific
aggregation, with lower p95 in both orders. Oxigraph retains lower medians
for all four other shapes, including the correlated numeric join (about
2.1–2.3 times faster). This is not an earlier-commit A/B; fixture size,
affinity and host conditions differ from the 294,912-triple sample. Tmpfs
read tests are not persistent-device or concurrent production benchmarks,
and they do not measure import, crash recovery or write durability. Jena
has no timed latency here. No p99 at 50 samples.

Reproduce: `taskset -c 4-7 python tests/benchmark_reference_reads.py TRIPLEBIT OXIGRAPH JENA_BIN --items 222222 --samples 50`.
[Raw observations](p2-reference-synthetic-reads-million-e43b60a.jsonl.gz).
