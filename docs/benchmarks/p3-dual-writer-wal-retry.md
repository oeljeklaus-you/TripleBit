# Bounded publication retry with two concurrent writer clients

One managed authenticated loopback HTTP endpoint, four workers,
coordinated durable recorded DATA writes, 64 MiB worker setting,
4096 receipt slots. Same binary (product 64b3799, SHA-256
62adc4b9b8016392fa6e189a8538486cc81629e6ce815e1352fb43bbf4b14214)
and installed Python wheel across all arms. Two registered named
graphs, each 65,536 static points and four rotating witnesses.
Each writer has its own two witnesses and ledger, deterministic
offered-slot receipt IDs, 10 offered writes/s per writer,
8 reads/s per reader; 60 seconds per arm, affinity 4–7 on a shared
host. Both clients use the same reserved writer lane. Two opposite
orders per layout, cloned exact seed/catalog for each layout.
Existing auto-WAL threshold 32, interval 1000 ms, timeout 5000 ms;
only optional 1000 ms publication retry changes. No default change.

| Layout / order | Retry | Writes / 1200 (lane 0 / 1) | Reads / 960 | Compacted / deferred / skipped | End WAL | Write due p50/p95/p99 ms | Read due p50/p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| Shared AB first | off | 1099 (550/549) | 960 | 13/30/14 | 71 | 50.489/215.227/250.525 | 42.426/100.955 |
| Shared AB second | 1000 | 1165 (582/583) | 960 | 27/0/29 | 33 | 54.221/184.219/226.542 | 39.751/76.595 |
| Shared BA first | 1000 | 1154 (577/577) | 960 | 27/0/28 | 1 | 48.054/196.114/225.131 | 36.385/78.572 |
| Shared BA second | off | 968 (485/483) | 922 | 12/30/13 | 294 | 57.358/306.188/– | 46.328/240.688 |
| Disjoint AB first | off | 1200 (600/600) | 960 | 16/8/34 | 36 | 28.519/71.325/83.407 | 36.043/74.636 |
| Disjoint AB second | 1000 | 1200 (600/600) | 960 | 30/0/28 | 29 | 30.114/74.448/99.281 | 35.275/80.868 |
| Disjoint BA first | 1000 | 1200 (600/600) | 960 | 28/0/30 | 39 | 31.498/76.884/107.709 | 40.466/79.969 |
| Disjoint BA second | off | 1200 (600/600) | 960 | 13/16/29 | 50 | 30.222/80.919/103.982 | 34.357/89.550 |

Across eight arms **9,186 acknowledged writes, 414 absent offered
IDs, 7,642 reads**, every receipt and exact reopened RDF verified.
No attempted busy/conflict/transport loss or failed/timeout maintenance.
The two writer lanes are closely balanced in observed completions
(all gaps <=2 in this fixture). The receipt edges form acyclic
fragments: maintenance can publish its own versions, so do not claim
a contiguous receipt-only chain here. The maintenance-disabled
regression still requires the continuous chain.

Shared layout: retry completed +66 and +186 slots, or +6.0% and
+19.2%, and eliminated 30 deferrals in both directions. The second
comparison also completed 38 more reads. Both shared pairs have
different completed work and RDF; not matched latency comparisons.
Disjoint layout: all four arms completed exactly the same offers
and final RDF digest. Retry eliminated deferrals, but write median
rose in both pairs (28.519→30.114 and 30.222→31.498 ms); read and
write tail results were mixed. This is a useful operational option
for a hot shared graph, not a universally faster setting. Neither
a maximum TPS benchmark nor a multi-node or power-loss guarantee.

The 128-point maintenance ABBA smoke verified 80 writes and 80
reads; the original no-maintenance case also passed. Each raw
archive is losslessly gzip-compressed JSON from the harness, including
every offered event, both lanes, service/due percentiles and receipt
proof. Decode with `gzip -dc FILE.json.gz`.

```sh
taskset -c 4-7 python tests/benchmark_managed_http_two_writers.py BINARY \
  --coordinate-writes --recorded --endpoints 1 --layout shared \
  --auto-wal-segments 32 --compare-maintenance-retry-ms 1000 \
  --items 65536 --seconds 60 --reads 8 --writes 10
# Repeat with --layout disjoint.
```

[Shared raw](p3-dual-writer-wal-retry-shared.json.gz) ·
[Disjoint raw](p3-dual-writer-wal-retry-disjoint.json.gz).
