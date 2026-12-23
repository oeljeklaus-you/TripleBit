# Bounded WAL publication retry under offered HTTP pressure

On the same host and fixture as the multi-graph HTTP benchmark, compare
the immediate-yield default with the opt-in 1,000 ms publication retry.
The four sequential arms alternate default/retry/retry/default, each with
131,088 starting triples, 400 offered recorded writes (20/s), 160 offered
cross-graph reads, and two scheduled compactions. No offered slot is
retried after a miss; all completed operations and exact receipts,
version ancestry, retry identity and reopened RDF were checked.

| Arm | Writes confirmed / offered | Reads checked / offered | WAL compactions | Final WAL segments | Write due p95 ms | Read due p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| Default | 227/400 | 154/160 | 0/2 | 454 | 249.96 | 439.89 |
| Retry | 314/400 | 158/160 | 2/2 | 252 | 182.67 | 290.62 |
| Retry | 352/400 | 160/160 | 2/2 | 254 | 132.41 | 152.60 |
| Default | 263/400 | 152/160 | 0/2 | 526 | 244.57 | 462.64 |

No busy rejection, conflict or transport loss was observed. Across
successful compactions, four to six appended segments were retained.
The candidate missed some offered slots, so this is **not** evidence of
sustaining 20 writes/s. The write-/read-latency figures include offered
slot lateness for completed operations only, and the shared host is not
a controlled production capacity environment. No claim about other
engines follows. The default stays immediate-yield; bounded retry is
opt-in and does not guarantee publication under sustained contention.

Reproduce with the two binaries and the same installed HTTP package:

    python3 tests/benchmark_bounded_multigraph_http.py BASELINE CANDIDATE SERVE \
        --items 65536 --writes 400 --write-interval .05 --read-rate 4 \
        --publication-retry-ms 1000

Run summaries, binary and full raw observation hashes:
[p3-wal-publication-retry.json](p3-wal-publication-retry.json).
