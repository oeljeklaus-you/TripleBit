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
--smoke fixture. It tests correctness in both profiles, not speed.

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
