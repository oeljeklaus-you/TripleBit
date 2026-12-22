# Persistent mixed HTTP observation, TripleBit vs Oxigraph

A fixed offered workload on the same nonexclusive four-CPU affinity (4–7), ext4 scratch, 65,536 static points and eight rotating epoch witnesses. Every acknowledged SPARQL update deletes eight previous epoch rows and inserts eight new ones plus one RDF ledger marker. Each read checks the expected point value and matching epoch witnesses; per-reader observed epochs cannot regress. Two opposite engine orders, 60 seconds per arm, two readers offering six requests/s each plus one writer offering two/s. Fresh copies of identical starting data. The first pair stops the service after draining requests, the reverse pair kills each entire service process group with SIGKILL after completed acknowledgments. Exact complete RDF is compared on disk after each stop and after restart a witness is checked; every TripleBit write receipt is queried after restart.

TripleBit uses bounded persistent recorded writes with auth, auto WAL compaction threshold 32, one-second interval, four workers and 64 MiB query workspace; Oxigraph 0.5.4 is a persistent standard HTTP SPARQL update server, default RocksDB configuration. The same resource affinity does not equate the implementation-specific worker limits, fsync configuration, or write acknowledgment contract. Oxigraph's RDF ledger marker is not an engine idempotency receipt. This is not a test of power failure, in-flight unknown outcomes, or equivalent per-ack durable guarantees.

| Pair (order) | Engine | Reads / 720 | Writes / 120 | Read p50/p95 ms | Write p50/p95 ms | Reopened quads | Engine receipts |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 (first) | TripleBit | 708 | 120 | 19.435 / 91.814 | 67.038 / 207.202 | 65,664 | 120 |
| 0 (second) | Oxigraph | 720 | 120 | 3.780 / 21.286 | 3.663 / 18.385 | 65,664 | n/a |
| 1 (first) | Oxigraph | 720 | 120 | 4.163 / 20.117 | 4.445 / 24.609 | 65,664 | n/a |
| 1 (second) | TripleBit | 697 | 118 | 22.905 / 153.349 | 74.955 / 414.369 | 65,662 | 118 |

Latencies are dispatch to completed response, not scheduled time. Neither pair completed identical offered traffic, and the second did not have equal ending RDF. Thus **neither is a matched latency comparison**. At the same offered load Oxigraph completed every offered operation; TripleBit missed 12 and 23 read slots and two write slots in the second arm. Exact RDF recovered every acknowledged update in each arm, including after SIGKILL; no lost acknowledged receipt. Raw operation tallies, nonexclusive host load and digests are [here](p2-reference-persistent-mix.json). No p99 is reported (fewer than 1,000 per operation/arm).

Reproduce (pinned Oxigraph binary verified by runner; installed TripleBit wheel):
```sh
TMPDIR=/path/to/ext4/work taskset -c 4-7 python -I tests/benchmark_reference_mixed.py \
  /path/to/triplebit /path/to/triplebit-serve /path/to/oxigraph \
  --items 65536 --seconds 60 --read-rate 6 --write-rate 2 --threshold 32
```

The gap is substantial in observed offered-load completion and motivates tracing persistent recorded write publication costs without relaxing persistence or replay guarantees. A later controlled comparison must match offered completions and recovered RDF, or report the mismatch, and distinguish the services' acknowledgment contracts.
