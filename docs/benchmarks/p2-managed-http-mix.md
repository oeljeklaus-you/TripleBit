# P2: managed HTTP point reads alongside durable writes

The standalone rotating-batch S3 comparison measures pure writes. This
separate probe measures query tail latency under a simultaneous managed
HTTP writer. The fixture is synthetic, single-host, numeric loopback only.
It always creates fresh disposable catalogs, never opens an
operator-supplied database, and does not alter the server's defaults.

Run:

    python3 tests/benchmark_managed_http_mix.py ./build/triplebit \
      --items 4096 --seconds 15 --readers 4 --batch 8

Run again with --reverse to vary profile order. Increase one parameter at
a time. The standard and optional bounded write profiles both use the same
managed disk reader, write-enabled worker allocation, queue, and seed data.
There is one writer, one durable transaction per acknowledged update, and
one graph per update. Each write replaces the batch with a new version
of those triples; deletes and inserts are both counted. Treat those two
rates as opposite sides of the same transaction, not as two independent
benchmarks. Both profiles start with the same checkpointed graph.

Each profile measures two closed-loop windows, first with no client writes
and then with one writer and the same reader count. The reported wall time
includes draining already-issued requests. There are no retries of an
ambiguous update. An explicit busy rejection is counted, not treated as
work completed. A query with a closed connection and no confirmed response
is counted separately as `read.transport_loss`, without a latency sample or
a retry of that request. Malformed responses and unknown update outcomes
still fail; each reader must complete at least one checked response. The
JSON includes read and write p50/p95/p99 for completed requests, counts,
throughput, observed commit witnesses, WAL segment counts before and after,
and the exact CLI fingerprint. Client HTTP round trips include connection
and result decoding; these are not engine-only SIMD or memory measurements.
Very small samples do not support a tail latency comparison.

Each point read checks a stable triple and two atomic commit witnesses in
one JSON result. The probe confirms the last acknowledgment over HTTP,
stops the service normally, verifies the committed catalog in a new CLI
process, starts a fresh read-only endpoint, and compares the full recovered
RDF dataset plus the registered empty graph roster. A missing, extra or
torn commit fails the probe. This is not a crash, power-loss, production
SLA, multi-writer, remote network, or alternative-engine result. There is no
checkpoint during the measured workload; growing WAL may affect latency.
The test deliberately imposes no performance pass/fail thresholds.

CTest's managed_http_mixed_workload invokes the tiny real loopback
`--smoke` fixture. It runs two attempts per active client instead of
churning connections for the timing window. It still validates both
write paths, exact acknowledged RDF and a fresh reopen. An unknown
write outcome still aborts without retry. This fixture is a correctness
check, not a speed measurement; ordinary runs still use the timing window.

For a separate test of overlapping clients and independent loopback writer
lanes, see [two HTTP writers on one or separate graphs](p2-managed-http-two-writers.md).
It verifies confirmed writes and conflict handling without changing default
writer semantics or claiming a supported shared deployment.

## Equal offered load

The saturated probe above can produce different WAL depths and read query
arrival patterns because each client waits for its previous request. To
compare latency at the same offered rates instead, run:

    python3 tests/benchmark_managed_http_mix.py ./build/triplebit \
      --seconds 15 --readers 4 --reads-per-client-second 12 --writes-per-second 4

Run again with `--reverse`. In that example each profile offers 48 reads
per second (12 per reader) and four durable batches per second in the
mixed phase; both begin with the same verified RDF and an empty WAL.
The idle phase offers the same reads and no writes. The per-reader
point sequence and the writer's edits are deterministic when all slots
complete. No checkpoint is scheduled during either phase.

Each thread has a fixed staggered sequence of due slots, independent of
earlier responses. A slot that cannot start by its next interval, or
before the window closes, is counted as missed before dispatch. There is
no catch-up burst or unbounded client queue. The report distinguishes
offered slots, missed slots, actual HTTP attempts, server-busy refusals,
unconfirmed query transport losses and successful responses. A missed,
refused, or unconfirmed read prevents a matched-load comparison. An unknown
update outcome still fails the experiment; updates are never replayed.
Successful end-to-end latency starts at the scheduled slot, not when the
HTTP request gets dispatched.
Separate timings show dispatch delay, the HTTP round trip, and how long
in-flight requests took to drain. The fixed-load report omits percentile
values when samples are insufficient (at least 2 for p50, 100 for p95 and
1,000 for p99).

Only compare the reported successful-response tails as matched-load
results when `comparison.matched_load` is true: both profiles completed
every offered request and reopened with the same RDF digest and WAL depth.
The start check also verifies identical RDF and zero WAL. Equal initial
and final depth do not mean that every individual read saw the same
number of segments; commit completion can still differ between profiles.
This mode does not establish a saturated limit, remove transport overhead,
or compare with a second engine. CTest's `managed_http_fixed_load` uses
the tiny real loopback fixture to check slot accounting and recovery,
not to enforce a performance SLA.

## One timed checkpoint amidst fixed HTTP traffic

To check the same two paths while maintenance runs, opt into a single
native checkpoint in the mixed phase of each profile:

    python3 tests/benchmark_managed_http_mix.py ./build/triplebit \
      --seconds 8 --items 65536 --readers 3 --reads-per-client-second 12 \
      --writes-per-second 8 --checkpoint-at 4.16

The flag schedules the command from the same monotonic start as the clients.
The control window still has no writer or checkpoint. Only the disposable
catalog for the current profile is checkpointed. It uses the existing
`dataset-checkpoint --timing` output. If the server explicitly reports a
publication conflict (HTTP 409, code `conflict`), this mode counts that
failed slot without replaying it. The next slot proposes a new epoch from
the last acknowledged epoch. An unknown update outcome or a failed
checkpoint aborts the run. Afterward it independently checks the
acknowledged edits and full recovered RDF as above.

The report distinguishes the native process's wall interval (which
includes launching the process) from its engine phase timings. It counts
only successful HTTP requests whose dispatch-to-response interval crosses
that CLI interval. These counts are not evidence of simultaneous lock
holding, and whole-window latencies are not checkpoint-only percentiles.
A no-op, a checkpoint finishing beyond the window, or no successful
overlap with either type of request makes the observation inconclusive.
Compare equal offered loads only when `matched_load` is true; checkpoints
can leave different remaining WAL depths even when recovered RDF agrees.
Reversing the profile order does not replace independent repeats.

### Reproduction result

Two orders (standard then bounded, and bounded then standard) on Linux,
one CPU and an ext4 temporary workspace used the command above with the
Release CLI from [d4eeee4](https://github.com/oeljeklaus-you/TripleBit/commit/d4eeee4e5700f29baefed9fb633f135a3c0f47cd).
Each mixed phase completed all 288 reads; each maintenance process
compacted one graph. The native process overlapped 8–9 successful reads
and one acknowledged write in the standard path, and three reads and
one acknowledged write in the bounded path. The two standard runs
acknowledged 61 and 63 of 64 offered writes (one explicit conflict and
two missed slots in the first; one missed slot in the second). The
bounded path acknowledged 64 writes both times. Both orders reopened at
the same final epoch and verified 65,544 exact quads, the registered
empty graph, and the catalog. The first pair reopened at different WAL
depths (29 vs. 31); the second pair both had 31. Both pairs correctly
reported `matched_load: false`, so these measurements do not establish
a latency or throughput advantage for either write path.

## Sustained maintenance and interrupted publication

Use the separate opt-in drill to run identical bounded durable writes and
managed disk reads over two 120-second mixed windows: one control without
maintenance, followed by one with two complete full checkpoints and a
test-only checkpoint interrupted immediately before publishing the synced
new catalog. Reverse the window order for a second observation.

    taskset -c 1 python3 tests/benchmark_managed_maintenance.py \
      ./build/triplebit ./build/triplebit_recovery_rounds
    taskset -c 1 python3 tests/benchmark_managed_maintenance.py \
      ./build/triplebit ./build/triplebit_recovery_rounds --reverse

Choose an available CPU on Linux; omit `taskset` when testing correctness
on macOS. All writes and fault injection are confined to fresh temporary
synthetic catalogs. The helper is not the installed CLI. It accepts only
the guarded maintenance fixture with the expected graph roster and uses
the existing recovery-test hook. Its own SIGKILL and flushed phase marker
are both required. This is a maintenance-process interruption, not a
service, machine, or power-loss test; the HTTP service continues and the
runner verifies subsequent acknowledgments and a separate read-only reopen.

Each acknowledged transaction replaces all epoch witnesses and appends a
permanent receipt in the same named graph. Explicit rejections and missed
slots are not receipts, a lost/unknown write outcome aborts the run, and
the runner verifies after shutdown that **every** receipt, every immutable
point, the latest epoch witnesses and the complete graph roster (including
the registered empty graph) are present, with no extras. The control and
maintenance runs share written data, initial zero WAL, offer rates and
durability semantics. Reopened WAL depth may differ by design.

Checkpoint wall intervals include CLI startup. The report distinguishes
attempted and successful HTTP requests crossing those intervals, plus
writes acknowledged after each maintenance window. These crossings do
not prove concurrent ownership of any lock. Checkpoint engine timings
are provided separately; the interrupted process reports its exact
publication boundary but no successful checkpoint timing. The successful
response latency distributions still separate scheduling delay, request
time, and scheduled-slot-to-response time. The minimum sample counts
above apply. Do not use different acknowledged receipts or missing
overlap as a matched-load latency comparison. The six-second CTest smoke
checks both checkpoints, the known interruption and exact recovered RDF;
it does not require overlap at that tiny scale or enforce a timing SLA.

For a write-priority trial, add `--yield-checkpoints`. This changes only
the scheduled full checkpoints, not the separately interrupted checkpoint
control. The report distinguishes published checkpoints from intentional
write-admission deferrals. On exit 75 it requires zero compacted graphs and
no locked rebuild. A deferred event is valid correctness evidence, but
cannot stand in for completed checkpoint work in a latency comparison.
Use `comparable_published_checkpoint_windows` in addition to checking
matched traffic before interpreting the measured latencies.

### Write-priority recovery: a matched synthetic observation

On one Linux AMD EPYC 7763 cloud host (ext4, no CPU pin), the
[5bd05df candidate](https://github.com/oeljeklaus-you/TripleBit/commit/5bd05df304ef6045e7ef6a4bc52431dc25a568bd)
ran two 120-second windows over 16,384 fixed points. The CLI binary's tested
SHA-256 was `1969660bb5ea00e0e02c677cde68913c4746e6b274427f7ae69791ef2ceccec3`.

```sh
python3 tests/benchmark_managed_maintenance.py build/triplebit build/triplebit_recovery_rounds \
  --seconds 120 --items 16384 --reads-per-client-second 6 --writes-per-second 4 --yield-checkpoints
```

Both the no-maintenance control and the maintenance window completed 2,160
reads and acknowledged 480 writes without a conflict. Both reopened with
the same exact 16,872 quads, including every acknowledged epoch marker.
The maintenance window published both scheduled checkpoints and observed
successful reads and writes overlapping each checkpoint, including the
separately interrupted fixture. There were **zero admission deferrals**
in this run; the deterministic probe, not this timing run, proves the
deferral behavior.

| Window | Scheduled-to-result read p95 | Scheduled-to-result write p95 | Reopened WAL segments |
| --- | ---: | ---: | ---: |
| No maintenance | 88.136 ms | 101.718 ms | 480 |
| Write-priority checkpoint mode | 40.157 ms | 45.083 ms | 221 |

This is a comparison with **no maintenance**, not with default-policy
checkpoints. It does not isolate the effect of write admission, predict
rates on other hardware, or support a production tail-latency guarantee.
The epoch markers are RDF data, not HTTP idempotency receipts.

Running the same command with `--reverse` preserved all 480 acknowledged
writes, all 16,872 quads and the same RDF digest in both windows. Both
checkpoints published with zero admission deferrals and successful
read/write overlap was again observed. The no-maintenance window missed
9 of 2,160 reads before dispatch; the maintenance window completed every
read. The reverse runs are not a matched-load latency comparison, so
the first ordering did not establish a repeatable latency effect.

### Observed sustained-run result

Two opposite orders on one AMD EPYC 7763 logical CPU and ext4 used the
Release engine from [82450db](https://github.com/oeljeklaus-you/TripleBit/commit/82450db765f88bf11cd07d37fd40f0f4a0534d29).
Each window offered 4,320 reads and 960 writes over 120 seconds, with
65,536 static points and a 64 MiB graph workspace. The first exploratory
run used fixed offsets of 30.16/64.96/93.76 s; the reverse run used the
current harness's nearby write-slot-aligned dispatch. Both verified
exact reopened RDF and the entire acknowledged receipt ledger.

| Window order / profile | Reads completed | Writes acknowledged | Conflicts | Reopened quads | Reopened WAL segments |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control first / control | 2,212 | 646 | 0 | 66,190 | 646 |
| Control first / maintenance | 3,746 | 930 | 2 | 66,474 | 413 |
| Maintenance first / control | 2,245 | 642 | 0 | 66,186 | 642 |
| Maintenance first / maintenance | 3,664 | 906 | 2 | 66,450 | 393 |

The two successful checkpoints crossed 20–25 confirmed read requests and
6–7 acknowledged writes each. The interrupted checkpoint crossed 27
confirmed reads and 8–9 acknowledged writes. In the same maintenance windows,
157–177 more writes were acknowledged after the interruption; all of those
receipts also survived reopening. There were no busy replies or unconfirmed
responses. The other offered slots were missed before dispatch, not lost
writes. Traffic was offered at exactly the same rate, but completions and
receipt sets differed, so both runs reported `matched_load: false`. The
large backlog is a reproducible limit of this test configuration, not a
matched p95 comparison, exact capacity limit, or production guarantee.

[The separate WAL-depth probe](p2-managed-wal-read-depth.md) isolates fresh
read opening while holding the final RDF constant.

A separate [Linux CPU-placement probe](p2-managed-http-cpu-layout.md) compares
shared versus split reader/writer CPUs with the same durable HTTP workload.
