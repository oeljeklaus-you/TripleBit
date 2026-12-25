# Raw local HTTP client-clock comparison: business selective queries

**Decision: stop speculative incremental latency changes.** Direct client-side connection, framing, JSON decode times are small against measured request-to-first-response wait. This is a diagnostic of two stock service paths, not a pure engine benchmark, global ranking, latency guarantee or production claim. No source/configuration changes in either engine.

## Frozen comparison

- Exact TripleBit checkout `e524576a873d2edfce922834ad2a5594dc114696`, identical native/Python source to `0b95865`, stock native SHA `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. Local installed Oxigraph 0.5.4 SHA `439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2`; pinned local Jena 5.4.0 used only as untimed independent reference.
- Same fictional 4,096-order model as [the eight-shape stock comparison](p2-current-reference-business-0b95865.md) and [managed read diagnostic](p3-managed-read-phases.md), exact source SHA `b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`, sorted N-Quads SHA `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855` (158,625 rows). Checkpointed managed catalog; all four graph active WAL counts zero before/after. Full run version `10674714206851588008-11582786012966231236`, HEAD SHA `de1d3c26f2b7c4262ba0623db591bff8346a11bac12ca952f6dff3f858011484`. Full final export, source and both engines' recorded persistent-file manifests unchanged.
- Predeclared four shapes: point, TRACE (three-hop style business query), BIND EXISTS, and hot range control. Exact independent typed SQLite bag for every response, and first preflight Jena equivalence of all four on both separate smoke/full fixtures. No actual business data, downloads, writes during timing, retries or excluded samples.
- Same host, CPUs 4–7 for client and services, quiet exclusive engineering timing. Stock managed TB disk/scope-default/reuse-default, one worker, graph memory 8 MiB, per-process AS 512 MiB and glibc arena2. Ox stock serve-read-only. Jena heap256 MiB, sampled RSS≤512 MiB. 360s fixture deadline, 1.25 GiB private disk cap and 2 GiB preflight free; setup CLI AS128 MiB, loader/service sampled per engine RSS≤768 MiB, sum of service arm sampled peaks≤1 GiB. RSS sampled once per query cycle, not a hard whole-service cap. Full private disk peak318,721,693 B; free minimum7,885,443,072 B; TB sampled tree peak31,866,880 /31,858,688 B, Ox25,247,744 B each order.
- Preflight 32 exact warm-only responses exit0. Full 50 timed + two warm per engine/shape/order, alternate request order each cycle, reverse startup order: **800 measured +32 warm**, both complete exact exit0. Separate fresh physical fixture per smoke/full. Serial and warm, not cold-start or throughput.

## Actual response phases

One new TCP connection per request; identical HTTP/1.1 POST bytes except endpoint and host port. Same Accept and query body. Both engines receive `Connection: close`; actual TB response HTTP/1.0 Content-Length, Ox HTTP/1.1 chunked; both consumed exact payload, terminal framing and socket EOF with no extra bytes. Body byte length equal for both engines in each shape (144/2381/1164/10023 respectively); byte length equality does not assert lexical JSON byte equality. TB response bytes including headers 356/2594/1377/10237, Ox 273/2523/1299/10208; actual receive calls including EOF TB2–3, Ox2. Client explicitly parses both framing methods, checks content type, status and TB API version.

Raw monotonic stamps: start, connect start/end, send start/end, first nonempty recv return, header delimiter and parse completion, body framing complete, EOF, JSON decode start/end, exact RDF bag oracle completion. Wire time start→body complete; decoded total start→JSON decoded includes EOF, excludes expensive independent semantic oracle. First recv is a Python recv return, not hardware first-byte arrival. It can include headers and part or whole body on the same recv. Duration shares are median **of per-request** ratios against actual same-request decoded total; distinct medians need not add to 100. Header/body framing differences genuine; earlier urllib benchmark also differs in client and schedule, so no subtraction of old independent medians. This experiment did not pair an uninstrumented client; clock overhead itself cannot be isolated. All clocks use same code and client parser for both engines, with actual measured parse/decode spans retained.

## Full observed wire p50/p95 (ms)

|Shape|Order|TripleBit|Oxigraph|
|---|---:|---:|---:|
|Point|0|5.280/16.010|1.860/5.189|
|Point|1|5.113/12.550|1.756/3.916|
|TRACE|0|7.726/29.259|3.648/12.732|
|TRACE|1|6.675/29.566|2.949/12.274|
|BIND EXISTS|0|7.018/15.582|2.418/10.617|
|BIND EXISTS|1|6.037/18.229|2.315/8.602|
|Hot range|0|66.409/176.717|54.064/117.299|
|Hot range|1|61.328/209.888|51.744/97.304|

Oxigraph faster across all four p50/p95 in these two warm stock service orders. These tails are actual outcomes for this small fixture/host/50 samples per cell, not general performance bounds. [All cells, decode-total timing, exact framing/bytes and same-frame shares](p3-reference-client-phases-summary.md).

### Where the measured time occurs

|Shape|TripleBit send→first recv share, orders 0/1|Oxigraph send→first recv share, orders 0/1|
|---|---:|---:|
|Point|88.64/90.40%|75.14/78.21%|
|TRACE|92.36/93.65%|85.04/81.70%|
|BIND EXISTS|92.14/89.17%|81.69/79.06%|
|Hot range|98.63/98.45%|98.55/98.39%|

TB median connect0.063–0.096ms, header parsed→body0.006–0.013ms and EOF→JSON decoded0.075–0.311ms. Ox median connect0.076–0.105ms, header→body0.028–0.075ms, EOF→JSON decoded0.067–0.223ms. Server and client scheduling contribute to all these spans. The largest single interval is send→first successful recv: this contains server admission, handler/request parsing, engine scheduling/execute, response formation, transport and scheduling; not an isolated engine or kernel wait. Chunked and Content-Length servers can publish initial bytes differently, so no inference about engine compute from TTFB alone. Here body-complete comparison still shows a gap. Neither client connection, framing, parse nor decode presents a large enough isolated observed cost to justify touching production code.

Previous managed same-frame diagnosis found view opening <5.4% of selective and <0.4% of hot range/group wire, and distributed native/HTTP stage shares. Rejected reuse-cache, connection lifecycle/executor bypass, and serialization experiments remain rejected; this report does not reattribute all send→first time to a single cause. The benchmark cannot prove one safe next optimization. Prefer actual application workload and deployment validation over further speculative micro-optimizations. No source/cache/keepalive/auth change.

## Reproduce and inspect evidence

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_reference_client_phases.py \
  --triplebit /private/stock/triplebit --oxigraph /private/oxigraph \
  --jena /private/apache-jena-5.4.0/bin --scratch /private/scratch \
  --output /private/new.jsonl --logs /private/new-logs --samples 0
# New, distinct full run after exact smoke, same parameters --samples 50
python3 tests/summarize_reference_client_phases.py /private/new-full.jsonl
```

[Raw full](p3-reference-client-phases.jsonl.gz), [raw smoke](p3-reference-client-phases-smoke.jsonl.gz). Decoded original SHA full `8226a243a577a3b594e0cfb682c89351f2522e7870a09a34d94a5e1e8630b3cf`, smoke `628c0f776a60642974382e58aa4a303cb34d4a57eb8d3fda73c8910058a3a41b`. Synthetic request query bytes and actual local unauthenticated response headers, no machine-local absolute checkout prefixes or credentials. Decoded public artifacts byte-identical to privately retained originals.
