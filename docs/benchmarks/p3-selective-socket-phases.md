# Warm selective HTTP socket and scheduling phase attribution

Source `fd1f5601a428d6aed5b1f2350ee480b843568136`, 2026-12-25/26.
Native binary SHA-256 `e1606785987d615503cfd377a6f2472b885c33adfbdee64a241ac6df83b3197d`.
This is a **diagnosis, not a new optimization, cross-engine ranking, or production latency claim**.
The exact current native binary and Python HTTP service are unchanged.
Prior [three-arm comparison](p2-reference-three-arm-905bb4e.md) identified a
selective latency gap against Oxigraph, and [HTTP phase diagnosis](p2-http-phase-diagnostic.md)
showed warm native child reuse, submillisecond native query work, and little
JSON encoding cost for one-row results. [Selective architecture assessment](p2-selective-http-readiness.md)
deferred unsafe connection reuse/executor changes. This follow-up measures the
previously unexplained same-request path before attempting any new product change.

## Method and limits

- Same Linux host, CPUs 4–7 shared by Python clients, servers and workers,
  no overlapping builds or engineering benchmarks. Python 3.12.16.
  Standalone immutable snapshots; 64 MiB configured native graph workspace,
  localhost plaintext HTTP, no authentication, no managed writers, no TLS or remote transport.
- Same query bytes as the earlier reference workload (point, four-property with
  OPTIONAL, three-hop chain); same independently generated reference RDF and
  exact arithmetic lexical/datatype/language/multiplicity oracle for each query.
  Source and newly built physical snapshot checksums verified before/after each round.
- Fresh raw HTTP/1.1 TCP connection per request, exact content length, response
  status, media, API version, close and EOF framing. Wire duration starts before
  connecting and ends on complete response body; parser/oracle and EOF verification
  occur afterward (header parsing is included). This is not directly comparable
  to the prior benchmark's ordinary Python HTTP client timings.
- Stock server versus private observed Python wrapper, two startup orders,
  100 measured requests per shape per arm per order per scale. Rotate arm request
  order every repetition, 5 warmups per shape, full-count checks bracket each arm.
  No retries. Separate four-client/four-worker sanity uses 20 calls per client,
  warmup and bounded queue; its arms are sequential, not an interleaved throughput
  or tail-latency comparison. Three worker creations per concurrent observed arm
  occurred during the timed sanity; they are retained in wire metrics but excluded
  from warm-stage attribution. No observed child churn on serial measured requests.
- The diagnostic observer emits fixed phase timestamps and synthetic opaque request IDs,
  linked by connection ID and synchronous engine output identity. It records process and
  worker thread IDs, and wraps only already-existing synthetic child pipes so warm
  frame flush/read timing is not inferred from a separate native query. No query
  body, real credentials or real data in the experiment. Header parsing/request
  admission, pipe protocol, response writes remain stock. Raw client events are
  retained immediately; raw server traces and joined samples are archived.
- `perf_counter_ns` is monotonic on the same Linux host across both processes;
  client connect completion and server accept may overlap. Server-first-write
  means Python write invocation (not hardware packet transmission); accept return
  is after socket accept and timeout configuration. First receive is a Python
  `recv` return. Scheduling and observer timing perturb spans, particularly tails.
  All ordered observed warm serial spans below were nonnegative. Stage shares
  are **medians of per-request fractions**, not differences of independent medians,
  and their separate medians do not necessarily sum to 100%. No inferred OS/kernel
  microphase or network-only latency from these clocks.

## Exact fixture/result acceptance

| Triples | Source SHA-256 | Snapshot SHA-256 |
|---:|---|---|
|294,912|`de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`|`3c902e03aac400817bb053812f348d9bc7eeb679d0228f1f9f75689d3315de43`|
|999,999|`567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`|`800fab03788fcf54363038711ebb321455810c0b4f98331d28688356b7365534`|

Smoke: 4,608 triples, 92 exact responses including 48 measured calls, exit 0.
Serial pooled smoke p50 1.897 plain vs 1.964 ms observed (small sample, not an
observer overhead estimate). Full: 2,400 serial measured, 320 concurrent
measured, 196 warm/count checks = **2,916 exact responses**, all successful.
Both full fixture checks passed, no retry, no content mismatch or unexpected
transport failure. The complete command exited 0 within the 240 s guard.

## Serial wire p50/p95 (milliseconds)

Nearest-rank quantiles, 100 samples/cell. P50 observer/plain ratios measure
actual paired arms (not isolated instrumentation cost); changes are not product speedups.

|Triples|Order|Query|Plain p50/p95|Observed p50/p95|Observed/plain p50|
|---:|---:|---|---:|---:|---:|
|294,912|0|point|1.471/4.186|1.531/2.948|1.04x|
|294,912|0|properties|1.775/3.664|1.704/3.792|0.96x|
|294,912|0|three_hop|1.699/4.859|1.690/4.367|0.99x|
|294,912|1|point|2.003/5.913|2.076/6.192|1.04x|
|294,912|1|properties|2.295/10.082|2.566/7.224|1.12x|
|294,912|1|three_hop|2.185/4.962|2.381/7.143|1.09x|
|999,999|0|point|2.558/6.639|2.962/5.687|1.16x|
|999,999|0|properties|2.924/7.368|2.974/8.269|1.02x|
|999,999|0|three_hop|2.581/6.577|3.294/6.721|1.28x|
|999,999|1|point|1.792/6.483|2.005/6.768|1.12x|
|999,999|1|properties|2.174/5.569|2.413/7.748|1.11x|
|999,999|1|three_hop|1.863/4.311|2.035/4.547|1.09x|

## Same-frame median latency shares (percent)

All three selective shapes pooled per scale/order, 300 observed warm requests.
The consecutive intervals partition actual observed wire time request-by-request:
client start→accept, accept→handler start, handler→admitted SPARQL, SPARQL→engine
execute, execute→engine dispatch, dispatch→native entry, native entry→native return,
native return→engine execute return, engine return→first response write, first
response write→client complete body. Native protocol includes Python work, pin,
query and pipe IO; it is not pure engine runtime. All intervals include scheduling
where applicable. Readiness/startup and workload setup are not timed.

|Triples|Order|Client→accept|Accept→handler|Handler→SPARQL|SPARQL→engine|Engine queue|Dispatch→native|Native protocol|Native→execute end|Postengine→write|Write→client body|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|294,912|0|7.9|3.2|14.5|3.2|4.8|0.5|29.9|4.5|12.7|6.4|
|294,912|1|7.5|5.2|16.0|3.2|3.9|0.4|27.2|3.8|11.2|6.1|
|999,999|0|9.3|4.6|13.8|2.6|3.7|0.4|28.4|3.8|10.1|5.0|
|999,999|1|7.9|4.3|14.6|2.8|4.5|0.4|28.6|4.0|11.6|6.1|

Typical selected-query native protocol p50 spans 0.366–0.950 ms by scale/order/shape.
The socket connect itself is only 0.044–0.058 ms median; accept return after client
start is 0.112–0.250 ms. The measured first server write→first client receive
is 0.073–0.103 ms median. These overlap other intervals and must not be added.
The largest measured single enclosing stage is native protocol, but prior
native-stage diagnostic already established very small query work; the remainder
is distributed among admission, Python scheduling, serialization and transport.
Of the 15 slowest wire observations per serial order, median native-protocol
share ranges 14.6–28.3%, accept share 3.2–13.1%, handler→SPARQL share 5.0–10.9%;
individual tail paths vary and the median of each tail share is not a single
representative request. No isolated, repeatable narrow bottleneck of sufficient
magnitude follows from these observations.

## Separate concurrent sanity (not a comparison)

All calls use the same exact oracle; all four worker children observed and no
retries or unexpected status errors. Worker creations are part of this short
burst qualification, not steady-state latency. Sequential arms show large host
variation, so the following p50/p95 are retained only as actual observations.

|Triples|Query|Samples per arm|Plain p50/p95 ms|Observed p50/p95 ms|
|---:|---|---:|---:|---:|
|294,912|point|27|7.574/46.527|8.512/20.066|
|294,912|properties|27|6.704/43.316|7.916/23.492|
|294,912|three_hop|26|5.945/29.269|8.883/32.151|
|999,999|point|27|12.901/51.279|6.783/15.453|
|999,999|properties|27|18.200/55.616|7.621/20.655|
|999,999|three_hop|26|11.922/28.988|7.732/20.675|

## Decision

Do **not** change HTTP keepalive, bypass the engine executor or alter native
frame semantics from this evidence. Accept→handler is 3–5% and engine queue
about 4%; even eliminating those completely would not resolve the historical
cross-engine gap, and the instrumented-vs-plain p50 varies 0.96–1.28×. Disabling
admission/cancellation/pin checks would trade away confirmed correctness for an
unproven latency benefit. The larger handler/response stage shares remain
multiple distinct operations, not a proven isolated candidate. Prior rejected
JSON alternatives and unsafe connection shortcuts remain rejected. Focus next
on real pilot workload, operational stability and a stronger measured workload
bottleneck rather than speculative micro-optimization. No product source or
configuration changed.

## Reproduction and raw evidence

From an isolated exact source checkout, using the verified native executable:

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_selective_socket_phases.py \
  /path/to/triplebit --items 65536 222222 --samples 100 --warmup 5 \
  --concurrent-samples 20 --max-seconds 240 --output /private/new.jsonl \
  --logs /private/new-logs
```

Run a small smoke first (`--items 1024 --samples 2 --warmup 2 --concurrent-samples 3`).
The wall-time alarm was added after the initial successful smoke for the full run.
The wrapper intentionally supports only bounded synthetic local experiments,
not diagnostic deployment or arbitrary production traffic. The tool places
private synthetic fixtures in a temporary directory and cleans them afterward.

- [Full raw client and matched server observations](p3-selective-socket-phases.jsonl.gz)
- [Preliminary smoke](p3-selective-socket-phases-smoke.jsonl.gz)
- [Per-service stderr logs/traces](p3-selective-socket-phases-server-logs.tar.gz)
- [Terminal output and exit](p3-selective-socket-phases.log)
