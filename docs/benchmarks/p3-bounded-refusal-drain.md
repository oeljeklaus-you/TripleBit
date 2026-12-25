# Bounded connection-level refusal drain

2026-12-25 UTC+08. [Reproduced transport diagnosis](p3-http-overload-transport.md)
reconciled early connection-level overload refusal with client request-write
BrokenPipeError (errno 32), rather than listen backlog or native query
corruption. [Local read scaling](p3-local-http-read-scaling.md) remains
a failed zero-refusal/clean-overload qualification for the prior source;
the results are not replaced by this narrow response-path fix.

## Change and resource contract

Previous connection-level semaphore rejection sends the usual tiny HTTP/1.0
503 with Connection: close and immediately shuts down/closes the socket,
so a POST client still sending request bytes can receive EPIPE rather than
read the complete busy response. Candidate changes only this early
connection-refusal branch. Existing HTTP handler admission, queue size,
native workers, deadlines, authorization, cancellation, queries and writes
are unchanged. No rejected socket receives an engine or handler slot.

A single refusal-only selector thread per endpoint has **16 total
pending+active sockets** (fixed-capacity queue plus one semaphore for both
states), one wake socket pair. Transfer is nonblocking; no thread per
refusal or unbounded queue. It sends the exact previous compact 503
nonblocking, half-closes the write side after the complete response, and
briefly keeps the read side open. Input is discarded in ≤8 KiB transient
chunks, never retained, parsed, logged, authenticated, queried or applied.
Every socket is capped at 64 KiB discarded and a monotonic deadline of
100ms from offer; stop on EOF, cap, deadline, send/receive error or
server shutdown. Deadlines checked before each I/O, with bounded selector
wait; scheduling is not a hard real-time guarantee. Shutdown wakes the
selector, closes all pending and active sockets and joins its one thread.
No new public route/configuration or engine admission slot. Compact
response bytes, HTTP status and Retry-After unchanged.

If drain initialization fails, the drain is shutting down, the fixed
capacity is full, socket transfer fails, request is large/slow or socket
errors, use bounded immediate close/best-effort nonblocking 503 or finish
the capped drain. **Transport failure is still possible** at these limits
or peer disconnect; not a universal guarantee under arbitrary overload.
Handler-level busy path is intentionally unchanged.

## Focused verification

[Socketpair and real endpoint fixture](../../tests/http_refusal_drain.py)
checks exact compact 503 including half-close before a late request-body
write, truncated input/EOF, exact 64 KiB discard cap with observed release,
100ms absolute idle deadline, capacity16 with overflow not transferring
ownership, queue/active socket closure on shutdown, a real endpoint
holding all existing connection slots with a burst of 20 rejected
connections, then fresh exact ASK and no engine child created by those
refusals. The fixture's deadline assertions permit host scheduling
observation slack; the implementation uses the fixed absolute monotonic
deadline and cannot reset it with drip input.

## Actual bounded overload A/B

[Runner](../../tests/benchmark_http_refusal_drain.py), same physical
snapshot across both arms/orders, native binary from verified 5bce0ed
qualification SHA256
ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1.
Canonical 999,999 triples, full independently sorted native CONSTRUCT
export byte-identical to canonical source, SHA256
89d4c7eb253ec0666794029e264d739d700ef5d8372a62936441ea55785f6662;
physical snapshot SHA256
30edbd18902923f6df2dbba95327648682d1500bfc8c58baaeb26148db89477b.
Same Python source manifest except modified server.py and added
refusal_drain.py. All six exact arithmetic oracle payloads equal. One
native worker, zero engine queue, 8 closed-loop clients, 240 attempts
per arm/order, rotate arm start order, no retries; server/native CPUs
4–7 and client harness 0–3 on same host. All OK replies byte-equal or
independently exact normalized RDF bags; error bodies/reasons, service
counters, namespace TCP counters and full raw attempts retained.

| Order | Arm | Exact OK | Complete 503 busy | Transport errors | Rejected delta | Namespace OutRsts delta |
|---:|---|---:|---:|---:|---:|---:|
| 0 | prior | 20 | 184 | 36 | 220 | 106 |
| 0 | drain | 16 | 224 | **0** | 224 | 10 |
| 1 | drain | 7 | 233 | **0** | 233 | 0 |
| 1 | prior | 15 | 193 | 32 | 225 | 101 |

Prior transport errors all underlying BrokenPipe errno 32 during client
request send. Candidate 0/480 transport vs prior 68/480 in two orders,
every candidate refusal complete explicit 503 with original compact
(early path) or spaced (handler path) body. All successful results exact,
snapshot unchanged, no retry. Namespace listen overflows zero in all
four arms; namespace OutRsts not attributable per-socket, not eliminated
universally. A/B clean-refusal gate **passed in this bounded workload**.

Candidate has fewer accepted queries in these closed-loop overload
bursts (23 vs 35), because faster legitimate refusals alter subsequent
closed-loop attempt timing; do not claim throughput improvement or
compare accepted count as a controlled arrival-rate benchmark. Prior
actual warm-normal busy observations remain valid. This is an overload
response transport fix, not a query speedup.

## Final acceptance

- Final focused socketpair + actual endpoint bounds fixture exit0.
  Capacity proof uses a test-only selector scheduling pause to fill the
  pending slots deterministically before the overflow offer, then
  resumes and checks complete cleanup. Real endpoint includes
  late/truncated input, 64 KiB cap and idle release, 20/20 burst
  responses, no engine child for connection rejects and fresh exact
  ASK. Shutdown joins the single drain thread and closes retained
  sockets; test-only timing allows bounded scheduler slack.
- Complete existing HTTP API and SDK regression using exact candidate
  Python source and verified unchanged native CLI: exit0, including
  authorization, cancellation, managed/recorded writes, receipt
  status, scoped reads, query formats, slow header/body deadlines,
  concurrent writer isolation, Graph Store, and exact RDF reopen.
- Normal candidate smoke, 4,608 synthetic triples, workers1/client1
  and workers4/client8 with normal queue8: each 48/48 exact OK, no
  busy or transport errors, source/snapshot hashes stable. RSS and
  child count checks passed. This is a correctness smoke, not a
  normal throughput regression benchmark.
- Standalone focused command is documented below; existing GitHub
  workflow configuration remains unchanged. Linux host evidence
  only; no claim of macOS/Windows execution.

[Full paired raw attempts, exact bodies, transport reasons/frames, counters](p3-bounded-refusal-drain-ab.jsonl.gz).
[Four synthetic overload server logs](p3-bounded-refusal-drain-ab-server.log.gz).
[Final focused log](p3-bounded-refusal-drain-focused.log).
[Full existing HTTP regression log](p3-bounded-refusal-drain-http.log.gz).
[Normal smoke raw records](p3-bounded-refusal-drain-smoke.jsonl.gz).

Reproduce with exact verified native binary and separate unchanged
baseline/candidate Python trees from the source lineage:

```sh
PYTHONPATH=python python3 tests/http_refusal_drain.py /private/triplebit-final
PYTHONPATH=python taskset -c 0-3 python3 tests/benchmark_http_refusal_drain.py \
  /private/triplebit-final /private/old/python /private/new/python \
  --server-cpus 4-7 --output /private/ab.jsonl --logs /private/ab-logs
PYTHONPATH=python python3 tests/http_service.py /private/triplebit-final --python-root python
PYTHONPATH=python taskset -c 0-3 python3 tests/benchmark_http_scaling.py \
  /private/triplebit-final --server-cpus 4-7 --items 1024 --attempts 48 \
  --rounds 1 --smoke --output /private/smoke.jsonl --logs /private/smoke-logs
```

Decision: accept narrowly bounded early connection-refusal drain based
on exact A/B clean-refusal and focused/full correctness passes. This
does not eliminate legitimate 503 busy, change admission capacity,
certify a production SLA, or guarantee transport success outside the
configured bounds.
