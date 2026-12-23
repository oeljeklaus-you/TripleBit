# Receipt point lookup optimization in persistent mixed HTTP workloads

Compare the exact native binary before and after the receipt-leaf
point lookup change, using the same installed HTTP service and default
unscoped query path in both arms. No change in durable recorded write
semantics, WAL threshold (32), maintenance cadence, memory budget or
offered traffic within each pair. Both experiments use 65,536 stable
points, eight epoch witnesses and a separate empty registered graph;
each transaction deletes eight triples, inserts eight replacements and
one ledger marker. Each run verifies read witnesses, independently
reopens the exact expected dataset for the actual committed epoch,
runs full dataset verification, and retrieves every confirmed receipt.

```sh
# Equal-completion load: 240 reads and 60 writes offered per arm.
TMPDIR=/path/to/ext4 taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/candidate /path/to/triplebit-serve --items 65536 --seconds 60 \
  --read-rate 2 --write-rate 1 --threshold 32 --baseline-binary /path/to/baseline
# Separate overload: 4,800 reads and 240 writes offered per arm.
TMPDIR=/path/to/ext4 taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/candidate /path/to/triplebit-serve --items 65536 --seconds 60 \
  --readers 4 --read-rate 20 --write-rate 4 --threshold 32 --baseline-binary /path/to/baseline
```

## Matched offered load

| Trial/order | Binary | Reads / 240 | Writes / 60 | Read scheduled-to-complete p50 / p95 ms | Write scheduled-to-complete p50 ms |
|---|---|---:|---:|---:|---:|
| 0 first | Baseline | 240 | 60 | 13.359 / 63.675 | 39.586 |
| 0 second | Candidate | 240 | 60 | 12.772 / 43.534 | 43.002 |
| 1 first | Candidate | 240 | 60 | 11.830 / 61.358 | 47.103 |
| 1 second | Baseline | 240 | 60 | 12.784 / 56.937 | 45.312 |

Both pairs are matched: no missed slots, busy/conflict responses or
transport losses; all 960 offered reads and 240 recorded writes completed.
Every arm reopened the same 65,604 quads. Write p95 is deliberately not
reported because each arm has fewer than 100 write samples. Candidate
write medians were slightly worse in both orders; read medians were
lower, with inconsistent tails. This is not an end-to-end write
improvement.

## Separate saturation load

| Trial/order | Binary | Reads / 4,800 | Writes / 240 | Read scheduled p50 / p95 ms | Write scheduled p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| 0 first | Baseline | 3,783 | 235 | 49.789 / 154.876 | 149.550 / 419.674 |
| 0 second | Candidate | 2,913 | 214 | 86.392 / 204.058 | 237.929 / 569.741 |
| 1 first | Candidate | 3,968 | 239 | 51.954 / 141.166 | 134.227 / 324.989 |
| 1 second | Baseline | 3,562 | 225 | 54.788 / 168.661 | 158.711 / 511.689 |

These arms are **not matched**: offered slots may expire before dispatch
and different numbers of writes commit. All attempted reads and writes
completed, with zero busy, conflict or transport-lost responses. No
expired slot is counted as a committed transaction. All 913 acknowledged
writes and exact expected RDF for each arm were verified after reopening;
cross-arm RDF differs because committed epochs differ. The shared host's
load also varied during the run. The candidate was worse in the first
order and better in the reverse order, so no repeatable saturation
throughput improvement or regression can be established from these runs.
The receipt-specific microbenchmark establishes lower point-read medians
without removing validation; it does not predict mixed writes. Keep the
existing durability and service defaults unchanged, and investigate the
next measured write bottleneck rather than weakening receipt integrity.

[Full raw reports with binary hashes, missed/attempted counts,
dispatch latency, maintenance and exact reopen proofs](p2-receipt-mixed-load.json).
