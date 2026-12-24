# Current fixed-arrival mixed HTTP comparison, 20 offered writes/s

2026-12-24 UTC+08, source `67dc180`, native SHA-256
`87547746811f5ff18688988d6ea545c8e2306877ce65ab08fc7f8f230cfbee62`.
Same 65,536 static points and eight rotating epoch witnesses as the
[prior reference mixed test](p2-reference-persistent-mix.md). Two readers
offer eight queries/s each; one writer offers 20 SPARQL transactions/s
(each eight deletes, nine inserts including one RDF ledger marker).
Four 60-second arms in opposite engine orders, nonexclusive CPU affinity
4–7, same generated starting RDF. The second pair is SIGKILL after
completed acknowledgements. TripleBit uses its installed source-matching
authenticated bounded recorded service, 4,096 active receipt slots and
automatic WAL-only maintenance threshold 32. Oxigraph 0.5.4 uses its
stock HTTP server and default RocksDB configuration.

| Trial / termination | Engine | Read confirmed/offered | Write confirmed/offered | Write missed | Read due p50/p95 ms | Write due p50/p95/p99 ms |
|---|---|---:|---:|---:|---:|---:|
| 0 normal | TripleBit | 960/960 | 1,055/1,200 | 145 | 44.907 / 99.847 | 41.280 / 121.351 / 146.474 |
| 0 normal | Oxigraph | 960/960 | 1,200/1,200 | 0 | 2.334 / 4.897 | 1.726 / 3.946 / 7.945 |
| 1 SIGKILL | Oxigraph | 960/960 | 1,200/1,200 | 0 | 2.182 / 4.054 | 1.646 / 2.984 / 6.750 |
| 1 SIGKILL | TripleBit | 960/960 | 1,155/1,200 | 45 | 28.545 / 71.171 | 28.585 / 95.102 / 113.645 |

No attempted busy, conflict or transport loss in any arm. Read p99 not
reported (fewer than 1,000 per arm). TripleBit service-only write p95
90.034/67.846 ms; Oxigraph 3.618/2.636 ms. Actual completed writes per
offered second 17.58/19.25 for TripleBit vs 20/20 for Oxigraph. Every
acknowledged mutation appeared in the independently computed complete
RDF after reopen, and all 2,210 TripleBit receipts were verified (1,055
normal, 1,155 SIGKILL). Final quads differ because confirmed counts differ.
Neither pair is an equal-completion/equal-final-RDF latency comparison.
This is not a maximum-throughput, power-loss or equally durable
acknowledgement benchmark.

**Acknowledgement contract:** the pinned stock Oxigraph v0.5.4 HTTP
[Update handler](https://github.com/oxigraph/oxigraph/blob/v0.5.4/cli/src/main.rs#L1467-L1473)
executes then returns success without an explicit flush, and its
[RocksDB options](https://github.com/oxigraph/oxigraph/blob/v0.5.4/lib/oxigraph/src/storage/rocksdb_wrapper.rs#L197-L207)
and [commit path](https://github.com/oxigraph/oxigraph/blob/v0.5.4/lib/oxigraph/src/storage/rocksdb_wrapper.rs#L918-L926)
do not enable synchronous writes by default. The operating system may
retain WAL data across a process kill; the two observed successful
recoveries do not establish parity across power loss. TripleBit's
recorded response additionally binds the request ID/digest and durable
catalog publication to a replayable receipt. The RDF ledger marker in
Oxigraph is not an engine receipt. See
[RocksDB synchronous writes](https://github.com/meta/rocksdb/wiki/Basic-Operations#synchronous-writes).
The observed stock HTTP gap motivates optimization but cannot quantify
the difference at equal stable-storage and idempotency guarantees.

An initial attempt used a 1,024 active quota (fewer than 1,200 offered)
and produced no usable arm result; a peer-aborted exception hid the
initiating error. The new script refuses incompatible offered/quota
configuration before starting and reports the initiating client exception.
No initial-attempt performance or verified root cause is claimed.

Reproduce with the installed service and pinned binaries:
```sh
taskset -c 4-7 python -I tests/benchmark_reference_mixed.py \
  TRIPLEBIT TRIPLEBIT_SERVE OXIGRAPH --items 65536 --seconds 60 \
  --read-rate 8 --write-rate 20 --threshold 32 --receipt-limit 4096
```
[Raw operation tallies and RDF digests](p2-reference-persistent-mix-67dc180.jsonl).
