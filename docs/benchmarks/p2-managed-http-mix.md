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
ambiguous update. The explicit busy rejection is counted, not treated as
work completed. The JSON includes read and write p50/p95/p99 for completed
requests, counts, throughput, observed commit witnesses, WAL segment counts before and after, and the exact CLI
fingerprint. Client HTTP round trips include the connection and result
decoding; these are not engine-only SIMD or memory measurements. Very
small samples do not support a tail latency comparison.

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
