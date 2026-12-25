# Early standalone HTTP overload refusal: transport diagnosis

Source `f107f6e`, verified native binary SHA256
`ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1`.
This is a **separate** reproduction of the deliberate overload
(1 worker, queue0, 8 closed-loop clients, 240 attempts, no retries)
from [read scaling qualification](p3-local-http-read-scaling.md),
not replacement of its prior 10 OK / 219 busy / 11 unknown URLError.
No product code, queue/timeout or native binary changed.

The diagnostic rebuilt the canonical source and independently
verified full sorted RDF export at 999,999 triples,
SHA256 `89d4c7eb253ec0666794029e264d739d700ef5d8372a62936441ea55785f6662`.
Different physical snapshot SHA256
`e9110b25b6234bbbf8c56730a3bb3a653361d3ddf35909d0f7b872ee6170cb24`;
the [runner](../../tests/http_overload_transport.py) checked all six
arithmetic result bags and each successful payload against exact
oracle bytes or full bag normalization. Same native/server CPUs 4–7,
client harness 0–3, same query mix, admission and fresh connections.
Captures both complete HTTP error bodies and underlying transport
exception class/errno/reason and traceback frame function names.
No send/receive timing instrumentation in the production server.

## Reproduction result

| outcome | attempts |
|---|---:|
| exact 200 | 29 |
| complete 503 busy | 180 |
| client-side transport before HTTP response | 31 |
| total | 240 |

All 31 transport failures were `URLError` wrapping
`BrokenPipeError`, errno 32, `[Errno 32] Broken pipe`. Underlying
traceback is urllib `do_open` → `HTTPConnection.request` →
`_send_request` → `endheaders` → `_send_output` → `send`.
This is a client write of the request, not server query execution or
response-body parsing. No data mismatch; count pre/post exact.

Complete error bodies identify the two existing paths:

- `{"code": "busy", "message": "service queue is full"}`: **121**
  handler-level refusals.
- `{"code":"busy","message":"service queue is full"}`: **59**
  connection-level early refusals.

Service counters over the measured interval:
rejected connections +211, HTTP request/error accounting +150/+121,
native read worker samples +29. Thus handler accounting
150 = 29 exact OK +121 handler 503, and **early connection rejections
90 = 211−121 = 59 received compact 503 +31 request-write failures**.
This reconciliation strongly implicates the existing connection-level
`Endpoint.process_request` path: when `_slots` is full it sends a tiny
503 and immediately `shutdown_request` before reading the incoming
request. A client still sending POST headers/body can observe EPIPE
rather than successfully reading that 503. This is an inference from
matched counters, error body fingerprints and the call stack, not
individual TCP packet tracing.

Additional namespace counters deltas: ListenDrops, ListenOverflows,
TCPBacklogDrop, AttemptFails, TCPTimeouts and RetransSegs all 0;
OutRsts +105, EstabResets +105, TCPAbortOnData +50, TCPAbortOnClose +55.
Namespace counters are not individually attributable to service
sockets, but do not suggest an OS listen backlog overflow or timeout
in this reproduction. Server log shows no exception traceback.

Diagnostic harness exit0 means the bounded outcome was captured;
**clean-refusal acceptance remains failed**, since only 180/211
rejections reached the client as explicit 503. Do not claim database
corruption, guaranteed reliable busy signaling under overload, or
automatically retry a failed request.

## Narrow remediation hypothesis (not implemented)

A bounded refusal-only half-close/drain is preferable to enlarging
engine or admission queues: after emitting the existing compact
503 on the early connection path, shutdown the write half, retain the
read side briefly (e.g. 50–100 ms, ≤64 KiB input per socket) in a
fixed-capacity nonblocking drain collection, then close at EOF,
deadline or cap. One bounded draining executor/selector, not
unbounded per-rejection threads; no SPARQL parsing/execution or
auth bypass. Shutdown must close all retained sockets promptly. Full
drain slots or oversized/slow/incomplete requests remain bounded
and may still close. Preserve existing handler admission path,
query IDs, engine worker count, timeout, response framing and
write semantics. Do not infer success from client connection loss.

A candidate needs repeated exact overload comparison with the same
offered load, observed explicit 503 vs transport and resource bounds,
idle/slowloris/shutdown checks, ordinary read/write and client
cancellation/auth/managed full acceptance. No production change
until clean-refusal evidence passes.

[Raw exact error bodies/transport frames/service and TCP counter deltas](p3-http-overload-transport.jsonl.gz).
[Actual synthetic server log](p3-http-overload-transport-server.log.gz).
Reproduce with:

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/http_overload_transport.py \
  /absolute/verified/triplebit-final --server-cpus 4-7 \
  --output /private/overload-diag.jsonl --logs /private/overload-diag-logs
```
