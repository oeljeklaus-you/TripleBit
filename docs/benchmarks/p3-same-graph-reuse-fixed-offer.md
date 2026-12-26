# Same-graph fixed-offer read/write tail diagnostic

This tests two existing opt-in configurations, not a product optimization.
The exact product source is `062deb56641e9e343e565572513589b536e7f413`,
native tree `cd3051191a1a263211241f6bdc87fb21edc3cf14`, Python tree
`febe70f1449fafb80f395d7207584228c233e7c0`; native SHA-256
`a7983127e482a134532e639dbeddd4dc8dce6e17ec301230c2a16f7d72485946`.
No native/server/default, credential, integrity or durability changes.

## Reason for this diagnostic

The exact [1M paced mixed pilot](p3-sustained-grid-pilot.md) established
correctness, not capacity or a latency attribution. A read whose request
interval intersects a recorded-writer POST has observed higher tails on
that particular run than one overlapping neither writer POST nor full
checkpoint. The strata do not control for scheduling, graph depth,
query phase, hardware effects, or completion-time selection.

| Read class | Writer-overlap samples / P95 ms | Neither-overlap samples / P95 ms |
| --- | ---: | ---: |
| Fixed endpoint ASK | 67 / 100.21 | 810 / 80.86 |
| Adjacency (1000 results) | 95 / 131.09 | 782 / 73.42 |
| Atomic witness | 84 / 125.21 | 791 / 37.33 |
| Graph catalog | 73 / 101.32 | 798 / 54.32 |
| Successful pinned GET | 52 / 302.30 | 803 / 49.74 |

Overlap with checkpoint was classified first (7–14 samples per class);
it is excluded from these rows. These are descriptive conditional
distributions from the existing raw evidence, not a new experiment or
proof of lock contention. In particular the small writer-overlap pinned
sample has a long tail but is not a measured causal effect.

One concrete mechanism worth isolating: with `--dataset-reuse-default-reads`,
the eligible active-WAL default read cache verifies the entire base and
each WAL component by SHA-256 every call. Admission/extension performs
a second full byte check. This is intentional integrity behavior; it is
not safe to drop a fingerprint, stamp, pin, CRC, receipt or replay check.
The cache declines more than 64 active WAL segments and other documented
ineligible states. Past [named reuse](p2-named-reuse-mixed.md) showed
worse observed tails in unmatched mixed-load trials; [WAL-free phase
diagnostic](p3-managed-read-phases.md) did not justify a cache change.
This experiment isolates only the existing default reuse flag while
keeping scoped default reads enabled. Fixed endpoint and adjacency
queries are the targeted eligible shapes, and cross-graph witness,
catalog and pinned GET serve as controls that do not use that cache path.
The timed 120-write interval crosses the 64-segment eligibility limit:
early/late and actual known nonoverlapped write-depth strata remain
distinct in the raw evidence.

## Fixed-offer protocol and deterministic controls

The standalone [test harness](../../tests/benchmark_same_graph_reuse_fixed_offer.py)
uses the same independent compact grid model and caps as the 1M sustained
pilot. A fresh generated seed is checkpointed and its entire sorted RDF
verified; each arm copies and checks the identical physical manifest.
A-B-B-A order, A = scope only, B = scope plus reuse. Six reader clients
offer one cycle every 250 ms each; one serial writer offers one fenced
DELETE/INSERT + receipt verification every 250 ms. Each arm fixes 120
cycles per reader, 120 writes and 30 seconds offered schedule. Each
fourth reader cycle has a catalog read and version-pinned small named
graph GET. No checkpoint or automatic maintenance runs during the timed
stage. Every point, adjacency, atomic witness and successful version
pin is exact; stale pins are typed 409, counted and never retried.
Dispatch lateness and scheduled-to-completion as well as wire latency
are recorded. A starting lag beyond a full period makes `matched_load`
false, even if all scheduled cycles ultimately complete. Unexpected
errors abort the experiment and are retained; not a latency pass.

Each arm then exercises same-catalog competing fresh IDs under actual
concurrent HTTP: exactly one commits the next epoch and one receives
stale-fence refusal. Verify the loser receipt absent, two concurrent
exact original-ID/body/fence replays recover the winner with unchanged
HEAD, altered body returns ID mismatch without mutation, invalid SPARQL
returns rejection/absent receipt/unchanged HEAD. A separate real socket
request is deliberately left without its acknowledgement while the
native admission gate is held; once native coordination owns it, close
the socket, release the gate, verify the committed receipt, then explicitly
replay the exact original request without a second commit. Final export
and native integrity verification must match the independently generated
RDF (static grid plus current two witnesses), every arm must have the
same final sorted hash, all expected receipts and a graceful service
exit; the immutable seed's manifest must be unchanged.

Linux/glibc operator envelope: `MALLOC_ARENA_MAX=2`, CPU affinity
client 0–3/native 4–8, seven HTTP workers and queue4. Same 4 GiB setup
child-AS/RSS guard, live per-process service AS512 MiB and sampled
child-tree RSS1 GiB, CLI AS1GiB, 3GiB private disk/2GiB free minimum,
fixed 480s overall experiment deadline. Recorded execution timeout 20s,
native admission/read timeout 15s; no auto retry. The earlier 10M
checkpoint time failure is not repeated or widened. Results are not
production throughput, security or SLA, and the opt-in cache has no
general recommendation from this synthetic fixture.

## Separate small correctness smoke

Both 10K-grid arms passed exit0 (two readers ×4 cycles, four timed
transactions, then the two deterministic additional committed epochs).
Exact final 10,002 quads in both arms:
`f1ef112fa7b04f4c97ff40a18fbf9fb21b8f52ada90695c02dc9efe4f7b02c2b`.
All above race, loss, replay, rejection and rollback controls passed,
seed manifest unchanged and process cleanup completed. Compiles were
active concurrently with the functional smoke; no timing claims are
made. [Raw smoke](p3-same-graph-reuse-fixed-smoke.jsonl.gz), unchanged
26,453-byte JSONL, SHA-256
`c7714259b31eaa8ccc50d5bcd20c6bb04701ad8b58290afa4483190d3bacf1f2`.
The 4,978-byte gzip SHA-256 is
`4b3449a1101dbcdaf5783e3fbc39648dd2dc86d8a30f0c7a2b628dabc4b33e50`.

## One-million-grid ABBA result: exact correctness, unmatched offers

A separate exclusive-CPU run completed all four predeclared arms in
228.434 seconds, outer exit 0, without a guard abort or rerun. It did
**not** meet the matched-load criterion in any arm. Each arm still
completed all 720 scheduled reader cycles (900 HTTP read requests
including catalog and pin), 120 fenced writes with exact receipts,
and the two deterministic additional committed epochs. Each arm
verified the same 1,000,002 sorted final quads, SHA-256
`3a8b3b1c4b445d4a7a8993ddd01873d76aca8c935f13964cb4d00f055a5b7a86`;
the initial full export and physical seed manifest also matched.
All four race, rollback, lost-ack and exact replay controls passed,
loser receipts stayed absent, native integrity verification passed
and each service exited 0. Across the four arms, 632 pinned GETs
exactly matched their version and 88 returned expected stale 409.
None was retried.

| ABBA arm | Timed elapsed s | Reader cycles ≥250ms late / 720 | Writer offers ≥250ms late / 120 | Completed cycles/s | Completed writes/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| A0 off | 29.921 | 2 (0.28%) | 12 (10.00%) | 24.06 | 4.01 |
| B1 on | 30.308 | 27 (3.75%) | 43 (35.83%) | 23.76 | 3.96 |
| B2 on | 39.331 | 631 (87.64%) | 115 (95.83%) | 18.31 | 3.05 |
| A3 off | 29.848 | 12 (1.67%) | 5 (4.17%) | 24.12 | 4.02 |

The target was 24 reader cycles/s and 4 writes/s at fixed 250ms offer
intervals, **not** a capacity measurement. The elapsed intervals above
include draining overdue scheduled work, relative to the first offer.
Even the two better scope-only arms missed offers. The second reuse arm
fell substantially behind. These measurements must not be described as
a matched throughput or latency improvement.

| Descriptive P95 / P99 (ms) | A0 off | B1 on | B2 on | A3 off |
| --- | ---: | ---: | ---: | ---: |
| Scheduled reader cycle (720 each) | 288.93 / 455.47 | 463.92 / 609.01 | 6998.74 / 7504.79 | 250.70 / 617.32 |
| Scheduled writer and receipt (120 each) | 829.43 / 1304.59 | 1607.19 / 1697.89 | 20304.87 / 20985.25 | 429.44 / 698.93 |
| Wire point ASK (180 each) | 80.85 / 198.93 | 248.87 / 423.92 | 513.93 / 710.71 | 84.93 / 145.57 |
| Wire adjacency (180 each) | 195.97 / 314.31 | 278.65 / 486.86 | 378.65 / 636.60 | 107.71 / 192.03 |
| Wire atomic witness (180 each) | 199.34 / 242.50 | 150.69 / 234.65 | 245.75 / 446.08 | 177.65 / 243.19 |
| Wire graph catalog (180 each) | 151.99 / 343.55 | 168.20 / 519.00 | 802.42 / 7378.16 | 200.11 / 486.79 |
| Wire successful pin (170/150/144/168) | 285.61 / 383.05 | 239.05 / 500.60 | 367.62 / 562.55 | 134.62 / 328.91 |
| Wire recorded POST (120 each) | 386.74 / 598.02 | 466.21 / 843.40 | 900.54 / 1598.34 | 239.48 / 620.19 |
| Wire receipt (120 each) | 29.84 / 86.09 | 53.74 / 169.47 | 141.54 / 284.90 | 28.03 / 41.52 |

Peak sampled arm child-tree RSS was 90,587,136 / 84,041,728 /
101,732,352 / 105,578,496 bytes. Seed setup peak sampled RSS was
183,341,056 bytes; highest reported arm private disk peak was
295,658,160 bytes and lowest reported arm free space 5,454,589,952
bytes. The caps stayed unchanged.

The non-overlapping read-depth stratification cannot support a latency
comparison either. Only 5 / 9 / 6 / 1 reads in the four arms had no
overlap with any recorded POST; among these, the counts with at most
64 completed writes were 5 / 4 / 6 / 1 and with more than 64 were
0 / 5 / 0 / 0. For these counts the successful pin class is included
and typed stale pins excluded. A read overlapping a POST does not
identify its exact component depth. The observed scheduled tails and
offer misses argue against enabling active-WAL reuse by default for
this workload; actual mechanism attribution and potential buffer
sizing changes require a new appropriately matched diagnostic. No
integrity validation was removed and no default or product behavior
changed.

[Raw 1M run](p3-same-graph-reuse-fixed-1m.jsonl.gz) contains the
unchanged synthetic JSONL (1,931,877 bytes), SHA-256
`4be0d3608a5f8685d670d8a19c0a36c293caf054cd23a7eeeff1a9d5b5023aab`.
The 328,791-byte gzip SHA-256 is
`368dd26c41722b6fddb10e844178904384186fa944e86ba9507ef08bc49707ad`.
The artifact contains synthetic receipt/version IDs, timing and
resource samples, no authorization values, user data or host paths.
Reproduce only on a suitably isolated host, using the exact verified
native binary and clean product source trees pinned above. The harness
checks the binary digest, not merely the version. A different build
requires a separate qualification; do not silently relax this check.
From the evidence checkout, copy the diagnostic harness to a new
detached historical worktree (the shared pilot helper already exists
in that revision). Use unused output and log paths:

```sh
git worktree add --detach /tmp/triplebit-grid-source \
  062deb56641e9e343e565572513589b536e7f413
cp tests/benchmark_same_graph_reuse_fixed_offer.py /tmp/triplebit-grid-source/tests/
mkdir -p /tmp/triplebit-grid-work
cd /tmp/triplebit-grid-source
timeout 540s taskset -c 0-3 env PYTHONPATH=python python3 -u \
  tests/benchmark_same_graph_reuse_fixed_offer.py /path/to/triplebit \
  --scratch /tmp/triplebit-grid-work \
  --output /tmp/triplebit-grid-1m.jsonl --logs /tmp/triplebit-grid-logs
```

A future run is a distinct qualification, not a retry to discard
this result. Do not increase caps or change offered schedule and
then compare the resulting tails as if they were matched.
