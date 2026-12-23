# Two coordinated recorded writers: exact reopen and catalog chain

The existing [two-writer comparison](p2-managed-http-two-writers.md)
has a separate optional `--recorded` profile. It uses a disposable
authenticated loopback service, bounded DATA writes and the existing
native writer coordinator. Two clients maintain distinct transaction
witnesses and ledger entries, either in the same graph or different
graphs. Each offered write has a unique deterministic request ID.
No write with an unknown outcome is retried; the workload aborts on
such an outcome. Confirmed conflicts require explicit precommit refusal.

After normal service shutdown, the harness reopens the data, verifies
the full graph roster and RDF, and obtains each offered ID from the
native recorded-receipt lookup. A confirmed write must have exactly
three inserts and two deletes; every other offered ID must be
not-observed. Receipt usage must agree with the number of confirmed
writes. With maintenance disabled, the previous and committed catalog
versions must form one continuous, acyclic chain from the checkpointed
starting version to the final HEAD, with no branch, missing link or
duplicate committed version. The reopened read-only service must serve
each writer's final committed witnesses.

## Results

A Linux x86-64 shared host, CPUs 4–7, [scalar-filtered COUNT native source](https://github.com/oeljeklaus-you/TripleBit/commit/15858718ca4948341ee25363b9ce31b6943c2253), executable SHA-256
`4bf11f0cbc20794ab950b3b71a2e2027f9b8d414187b688c156329c7a49a0e77`, installed HTTP wheel.
The 25-second windows start with 4,096 static points and four witness
triples per populated graph, two readers at 3/s each and two writers at
2/s each. Each arm offers 150 reads and 100 writes. Two local endpoint
instances are tested in both graph-layout orders; a one-instance control
runs the same and separate graph layouts. The writer coordinator and
bounded recorded path remain opt-in.

| Profile | Graphs | Confirmed reads | Confirmed writes | Not-observed IDs | Read p50/p95 ms | Write p50 ms | Overlapping worker calls |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| two-forward | shared | 119/150 | 88/100 | 12 | 64.145/1228.988 | 219.834 | 37 |
| two-forward | disjoint | 150/150 | 100/100 | 0 | 25.646/384.264 | 34.711 | 45 |
| two-reverse | disjoint | 139/150 | 99/100 | 1 | 41.566/713.531 | 81.834 | 46 |
| two-reverse | shared | 113/150 | 93/100 | 7 | 534.655/1047.254 | 610.324 | 49 |
| one-forward | shared | 121/150 | 88/100 | 12 | 343.543/1039.281 | 424.429 | 0 |
| one-forward | disjoint | 119/150 | 88/100 | 12 | 49.200/1203.720 | 73.377 | 0 |

All 761 completed reads and 556 confirmed writes in the six main
profiles passed their RDF and receipt checks. The other 44 offered
write IDs were not observed, and no confirmed result conflicted,
reported busy, or lost transport. All six committed version chains
were contiguous. The five-second 128-point recorded smoke also
verified 58 completed reads and 40 receipts. The separate original
unrecorded smoke exited successfully.

This is an exact correctness test during concurrent requests and
normal reopen, **not** a crash/power-loss guarantee, isolated throughput
comparison or evidence of shared-production/multi-node operation.
Only one larger arm completed all offered reads and writes. Missed
slots and different total work, shared-host variation and different
numbers of endpoint workers prevent matched performance claims.
Latency is from the intended request due time. Write p95 and read/write
p99 are not reported where sample thresholds are unmet.

```sh
taskset -c 4-7 python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit --coordinate-writes --recorded --items 4096 --seconds 25 --reads 3 --writes 2 --endpoints 2
taskset -c 4-7 python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit --coordinate-writes --recorded --items 4096 --seconds 25 --reads 3 --writes 2 --endpoints 2 --reverse
taskset -c 4-7 python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit --coordinate-writes --recorded --items 4096 --seconds 25 --reads 3 --writes 2 --endpoints 1
```

[Raw run evidence, host settings, per-slot outcomes and receipt-chain
summaries](p3-recorded-dual-writers.json).

## Concurrent identity and fence regression

The separate `tests/recorded_write_races.py` CI fixture holds the native
writer admission gate until two independent authenticated writer lanes
have entered dispatch. On three consecutive runs against the preceding
published native executable
(`ace8d41ecb7a1cd210846b8c2f2425ca34218745335002dd301081652b868ccd`),
the following outcomes were exact:

* Identical unfenced ID and blank-node INSERT: two acknowledgements,
  one committed receipt and one triple.
* Same ID but different request bodies: one acknowledgement and one
  `write_request_mismatch`, with no second publication.
* Different IDs with the same original catalog fence: one committed
  write and a typed precommit stale-fence refusal; the losing ID has
  no observed receipt. Replaying the winning original request is safe.
* Identical fenced ID/body: two acknowledgements, one commit.

Every run independently verified four distinct persisted blank-node
triples, four receipts, the continuous catalog-version chain, and
the missing losing receipt after reopening. This tests the concurrency
and replay contract without changing native transaction behavior.
