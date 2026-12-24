# Rejected experiment: WAL-only term proof in disk writes

A disk writer holds an immutable base and an exact WAL overlay. After all
three term IDs resolve, an exact overlay lookup may find a live insert or a
deleted tag; those tags remain authoritative. On an exact overlay miss, if
one ID is greater than the base dictionary term count, the triple cannot
exist in the base. The candidate skips the redundant base and overlay cursor
probe on that path only. All-base IDs retain the original scan; unknown terms,
canonical terms and blank encoding retain their original treatment. No durable
file format, visibility, locking, replay or acknowledgement policy changes.
The candidate engine regression verifies positive/negative overlay states, duplicate
inserts, WAL-only subject/predicate/object no-op deletion, pinned old view
and checkpointed exact eager/disk RDF; actual proof hooks were asserted.

## Matched native fenced writes

2026-12-24, Linux -O2, CPU affinity 4–7, 64 MiB graph workspace, fresh tmpfs
copies of the immutable checkpointed 65,536 and 1,000,000 static-point seeds
plus 16 mutable epoch edges. ABBA, 128 commits per arm (16 deletes and 16
inserts), checkpoint every 32 outside the timed interval. All 1,536 recorded
receipt fields and reopened RDF triples verified in each arm. No network
or concurrent callers. Tmpfs exercises the same publication path but does
not establish physical-device or power-loss performance. Baseline source
`4f592d7`; native novelty driver binaries SHA-256 `310d919e2941bb58486bd8732b4e3753996834282523ef882a1df19e3b42f310`
and `4ad17daa675fa74e062e90bcb4d1d5770d0b0d4664e3444fe1042c3204f0bdf2`.
The reuse driver counts proof hits without an extra clock call. Its binaries
are `d43974ff2b462b4f79a9ac5070968e84b8734ac9fb27201a42c3485702a00ae7`
and `32527c139f8870c18c9d8f343c0503d81346761980b1457fa99c04f90b5d19d5`.

The novelty trace changes epoch RDF value every commit; the 16 subjects
remain fixed. The independent reuse control alternates two already-present
base values (`urn:v:0`, `urn:v:1`) with a previously encountered epoch term,
`urn:epoch:1`. Unique receipt IDs are independent of term novelty. The
reuse trace has only 15 exact skip hits per candidate arm, not one per
transaction; subsequent edits use exact overlay tags or the checkpointed
base vocabulary. Baseline records zero hits. Report matched entire-write and
edit-to-WAL-stage p50/p95, including the first commit (milliseconds):

| Trace | Arm | Total p50/p95 | Edit p50/p95 | Open/replay p50/p95 | Proof hits |
|---|---|---:|---:|---:|---:|
| 65536 | base1 | 5.672/12.149 | 1.578/3.863 | 2.840/7.581 | not sampled |
| 65536 | candidate1 | 4.729/17.947 | 1.077/3.652 | 2.525/11.484 | not sampled |
| 65536 | candidate2 | 5.814/19.865 | 1.382/4.232 | 3.500/12.864 | not sampled |
| 65536 | base2 | 5.375/20.834 | 1.647/5.052 | 2.945/13.479 | not sampled |
| 1000000 | base1 | 7.498/15.293 | 1.915/5.342 | 3.701/9.843 | not sampled |
| 1000000 | candidate1 | 6.029/14.565 | 1.721/4.267 | 3.355/10.426 | not sampled |
| 1000000 | candidate2 | 6.289/15.809 | 1.801/4.965 | 3.405/9.938 | not sampled |
| 1000000 | base2 | 8.500/24.578 | 2.286/11.998 | 4.699/12.526 | not sampled |
| reuse | base1 | 8.650/19.400 | 2.166/5.909 | 5.000/15.723 | 0 |
| reuse | candidate1 | 6.553/24.811 | 1.448/6.063 | 4.111/15.630 | 15 |
| reuse | candidate2 | 6.664/13.959 | 1.659/3.976 | 4.236/10.163 | 15 |
| reuse | base2 | 7.082/19.093 | 1.715/5.305 | 4.281/11.459 | 0 |

The edit median improves in both startup orders at both novelty scales and
in the reuse control. Reuse itself has almost no proof hits, and open/replay
(a path not changed by this candidate) also varies. Thus some elapsed-time
changes are attributable to host/time-of-run effects rather than this proof.
Total and tail medians are not uniformly improved (notably the second
small novelty arm and first reuse p95). These observations warrant a second
matched HTTP comparison before claiming a practical performance gain.

Reproduce with `tests/benchmark_recorded_write_pipeline.cpp` built against
both cores. Use `run SEED FRESH_COPY POINTS 128 32` for each novelty arm, and
`run-reuse SEED FRESH_COPY 65536 128 32` for the reuse arms.
[Native raw observations](p3-wal-only-write-proof-native.jsonl.gz).

## Installed mixed HTTP test

Same installed wheel, 65,536 points, 8 offered recorded writes/s and two
readers each offering 8 reads/s, 30 seconds per arm, threshold 32,
receipt capacity 4096, common immutable seed, reversed startup order.
The baseline CLI SHA-256 is `a1dc036888ca8b0710dc3640350d0ab881384e63ec9a2bc1a9898a9f6b25fc97`;
candidate `d1778822c94370179979e67ab0a992e0ffd526e49ca1d4a9542214eeccaec567`.
Due-to-completion p50/p95 milliseconds:

| Trial | Arm | Writes | Reads | Write p50/p95 | Read p50/p95 | Final WAL depth |
|---|---|---:|---:|---:|---:|---:|
| 0 | baseline-binary | 239/240 | 479/480 | 34.495/93.244 | 27.838/83.180 | 10 |
| 0 | candidate-binary | 236/240 | 474/480 | 37.892/190.143 | 31.315/173.788 | 39 |
| 1 | candidate-binary | 236/240 | 472/480 | 23.254/84.463 | 20.271/93.368 | 34 |
| 1 | baseline-binary | 240/240 | 480/480 | 21.506/73.555 | 18.687/60.895 | 28 |

All 951 acknowledged writes and 1,905 completed reads were verified; each
arm recovered its own exact RDF and receipt set. Neither pair completed
identical work or had identical final RDF, so these are not matched
latency measurements. The candidate completed fewer writes and reads in
both pairs, with worse write/read medians and tails. The candidate passed
engine, 71-command CLI and installed HTTP/SDK regressions, but the measured
results do not justify retention. **Product changes were reverted.** The
independent WAL-only RDF regression and the `run-reuse` driver mode remain.
The candidate-only `DiskWalOnlyWriteProof` hook and its private proof count
were removed with the candidate; the archived raw data includes those
counts from the experimental driver. No durable-write speedup claimed.

[HTTP raw observations](p3-wal-only-write-proof-http.jsonl).
