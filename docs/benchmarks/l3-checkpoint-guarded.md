# Follow-up: shared-lock retry under mixed load

The initial L3 change made an uncontended v5 checkpoint reader-friendly,
but rebuilt under an exclusive lock when a writer invalidated the staged
copy. The next attempt now rebuilds under a shared lock. Readers can still
open a committed view; writers wait. Publication takes the exclusive
lock and revalidates the captured inputs again. A second conflict still
falls back to the exclusive rebuild.

One additional mixed observation per scale on the same Linux/ext4 host,
using verified identical graph and base snapshot digests, the old probe
and the same write batches. The original rows below are from the
[1M/10M experiment](l3-checkpoint-ab.md). These samples are not a change
to that archived record.

| Scale | Revision path | Checkpoint interval (s) | Overlap reads | Read p99 (ms) | Max read (ms) | Reads >100 ms | Writer triples/s | Exclusive retries |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1M | original exclusive checkpoint | 2.149 | 5 | 2121.320 | 2121.320 | 1 | 117.8 | — |
| 1M | first lock-scope change | 4.750 | 649 | 7.111 | 2238.102 | 4 | 67.1 | — |
| 1M | shared retry | 5.301 | 1,787 | 4.793 | 830.229 | 5 | 72.2 | 0 |
| 10M | original exclusive checkpoint | 11.991 | 25 | 10852.668 | 10852.668 | 1 | 127.0 | — |
| 10M | first lock-scope change | 26.290 | 3,861 | 3.989 | 13746.058 | 11 | 31.6 | — |
| 10M | shared retry | 26.593 | 13,817 | 3.639 | 1560.986 | 10 | 26.5 | 0 |

At 10M, the worst observed read in this follow-up was 1.561 s
(previous lock-scope change: 13.746 s). Writer throughput was
26.5 triples/s, versus 31.6 in the first revision
and 127.0 before the original optimization. A shared retry can still
delay writers, and the last-resort exclusive rebuild remains possible.
The benchmark is a standalone v5 case, not managed multi-graph evidence.
Every reopened count and sorted content digest matched the independent
expected contents, including all acknowledged writes.

[Raw follow-up archive](l3/guarded-mixed.zip) SHA-256: `deeaeb9f2e546e5f601f2e433024dc0b9006ab105fac9936c1ab5aeb54313f9a`.
