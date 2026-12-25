# Managed WAL-free read path phase diagnostic

**Decision: reject a graph-view cache change on this evidence.** This is a synthetic read-only diagnosis, not a new optimization, comparative benchmark, or production latency claim. No production C++/Python code or service flags changed. Existing safe cache admission, HEAD pin, CRC, replacement, cancellation and graph-scope checks stay intact.

## Fixed fixture and protocol

- Exact checkout `5d95df3e49f1d147c0880243905589099eccd9b3`; no changes in `src include python` from the [0b95865 business comparison](p2-current-reference-business-0b95865.md). Stock binary SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`; private diagnostic binary `47cd032b56ea360901b4dc6781d842a0bb5aca5d10d47befc54c03e9d9fe22ed`. Reused byte-identical stock objects except the two rebuilt translation units CLI and snapshot (same Make O2/C++20 flags, with private macro). Diagnostic source **patch only** archived, never part of product source.
- Same fictional 4,096-order model, exact source SHA `b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`; sorted N-Quads `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855` (158,625 rows). Fresh private catalog checkpointed. Before and after, `dataset-info --graph-memory-mib 8 --with-version` reports zero **active** WAL segments for default 106,478 triples, catalog 12,826, shipping 39,321 and audit 0. Retired delta payloads on disk do not imply active WAL. Full final sorted export and all persistent physical file hashes (excluding coordination lock files), source and HEAD unchanged; full run HEAD `7fbd265d112f9691529a4361ce0e5a143aa07331d21ed2622611ea88fc98cef4`; version `16855063500151257352-12446449667925152301`.
- Eight exact frozen business query bytes and ninth named-only shipping probe of line 52 (two rows). SQLite independent typed bag oracle, fresh pinned Jena 5.4.0 exact JSON on all nine for both smoke and full; every warm and measured response exact. No actual business data, updates, external downloads or retries.
- CPU affinity 4–7 shared client/workers, Linux same host exclusive engineering timing, serial client, graph budget 8 MiB, worker process AS 512 MiB with `MALLOC_ARENA_MAX=2`, CLI setup AS 128 MiB. Jena 256 MiB heap, sampled process-tree RSS ≤512 MiB. Native/HTTP process-tree RSS sampled once per complete query cycle (not an instantaneous or service RSS hard limit), 512 MiB per arm and aggregate sum of arm maxima ≤1 GiB; private disk fixture budget 1.25 GiB plus ≥2 GiB preflight free, 360s fixture deadline, native query 10,000ms. Full peak private disk 301,555,952 B; native per-arm peak 5,828,608–6,103,040 B, HTTP 31,514,624–32,677,888 B. Complete full and smoke gates exit0.
- Native persistent managed Q: full/no scope, default-only scope/no reuse, stock default+reuse, both scopes/no reuse, both scopes+reuse; all five traced and stock plain control. Loopback stock Python HTTP with one worker, stock flags vs both scopes with and without reuse, traced observer versus actual plain control for each. Fresh HTTP connection for each response; same request body, media, exact result check. Two reverse startup orders with alternated request order each repetition; 30 timed and two warm/cell. Full 2,700 traced direct Q +540 direct plain control, 1,620 each plain and observed HTTP = **6,480 measured +432 warm**, 4,320 matched measured traces. Smoke 432 warm-only and 288 matched traces; separate fresh identical logical fixture. This is not a throughput, cold-start, concurrent, or latency-SLA test.

## Actual paths

A reuse *route* is not a cache hit. Existing cache code declines empty active WAL and opens a fresh graph under the same HEAD pin. Every traced frame reported one pin and zero active WAL; actual graph opens equal layout opens. All counts below were constant across timed requests and both orders.

|Shape|Full|Default scope|Stock default reuse|Both scopes|Both reuse|
|---|---|---|---|---|---|---|
|Point, hot range, hot group|full 4|default 1|default reuse 1|default 1|default reuse 1|
|TRACE, OPTIONAL, missing OPTIONAL|full 4|full 4|full 4|named scope 2|named scope 2|
|BIND EXISTS, SELECT EXISTS|full 4|full 4|full 4|full 4|full 4|
|Named-only shipping|full 4|full 4|full 4|named scope 1|named reuse 1|

The native trace records body, parse, scope, view opening, query and response flush spans; opening contains HEAD canonical/lock/read pin plus graph opening; graph contains descriptor/layout. These nested spans must not be added twice. Query profile elapsed/output also nested, not an independent wire measurement. Python observer joins request IDs to actual native PID and ordered frame sequence; no timed HTTP child creation in stock observed controls. Same-frame shares below are medians of individual request duration / actual wire duration, not quotients or subtractions of independent medians. Distinct medians need not sum to 100.

## Stock traced HTTP phase ratios

| Shape | Order 0 open ms / share | Order 1 open ms / share | Native total share 0 / 1 | Python native protocol share 0 / 1 |
|---|---:|---:|---:|---:|
|Point|0.119 / 4.17%|0.116 / 3.19%|14.21 / 11.59%|22.97 / 18.49%|
|TRACE|0.159 / 2.88%|0.151 / 2.87%|40.79 / 41.47%|50.36 / 48.48%|
|OPTIONAL|0.145 / 2.82%|0.161 / 3.16%|37.45 / 35.36%|45.54 / 43.02%|
|Missing OPTIONAL|0.136 / 4.93%|0.153 / 5.38%|13.46 / 15.17%|24.96 / 21.69%|
|Hot range|0.108 / 0.30%|0.111 / 0.28%|90.06 / 89.78%|91.25 / 90.87%|
|Hot group|0.113 / 0.24%|0.178 / 0.32%|91.82 / 91.64%|92.51 / 92.30%|
|BIND EXISTS|0.138 / 3.90%|0.159 / 4.12%|24.81 / 24.57%|34.40 / 31.46%|
|SELECT EXISTS|0.167 / 3.87%|0.224 / 4.89%|23.29 / 29.90%|33.06 / 36.28%|
|Named-only shipping|0.139 / 4.42%|0.147 / 4.27%|16.64 / 15.72%|23.31 / 24.77%|

For point, pin alone ≈2.50/2.13%, layout ≈0.16/0.11%. For TRACE pin≈1.30/1.30%, layout≈0.27/0.21%. The broad hot range/group query execution is 87.8–90.8% of actual wire; opening is <0.4%. A hypothetically free graph open (not feasible without preserving correctness) cannot remove the observed prior selective gap. Scope reduces actual opens but affects only a small part of total wire latency.

## Non-native attribution, not a new bottleneck claim

The observer marks actual connection acceptance through first response write. Ordered consecutive server intervals per request: accept→handler, handler→SPARQL, SPARQL→execute, execute→dispatch, dispatch→protocol, protocol→return, native return→execute end, execute end→first write. Remaining measured wire duration is the combined uninstrumented client-start→accept and first-write→client-body completion, including transport/client/header/scheduling effects, not an estimate of network-only latency. It cannot be split without client timestamp instrumentation. No child creation in 540 stock observed timed calls (9×30×2); warm framing/engine entry remained persistent.

Median shares (%) for each stock traced shape/order, from individual requests:

|Shape|Order|Accept→handler|Handler→SPARQL|SPARQL→execute|Execute→dispatch|Dispatch→protocol|Protocol|Protocol→execute end|Execute end→write|Combined residual|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|bind_exists|0|3.6|10.5|2.1|2.8|0.3|34.4|2.6|10.0|22.0|
|bind_exists|1|3.5|10.9|2.8|2.9|0.2|31.5|2.1|10.1|21.0|
|group_hot|0|0.3|0.8|0.2|0.2|0.0|92.5|0.3|1.3|2.3|
|group_hot|1|0.4|1.0|0.2|0.2|0.0|92.3|0.4|1.2|2.6|
|named_only|0|4.0|13.9|2.8|3.2|0.4|23.3|3.3|10.3|25.7|
|named_only|1|3.3|14.6|2.2|3.5|0.3|24.8|3.2|10.4|23.5|
|optional|0|3.3|9.1|1.4|2.1|0.2|45.5|2.6|8.6|16.2|
|optional|1|2.8|9.8|1.6|2.4|0.2|43.0|2.3|9.7|19.4|
|optional_missing|0|4.6|13.7|2.6|3.8|0.4|25.0|3.5|8.9|27.2|
|optional_missing|1|5.1|14.3|2.8|3.3|0.4|21.7|3.6|8.2|25.1|
|point|0|4.9|14.5|3.2|3.4|0.4|23.0|3.6|11.0|24.4|
|point|1|4.8|11.4|2.9|4.6|0.3|18.5|4.2|9.4|27.9|
|range_hot|0|0.4|0.9|0.2|0.3|0.0|91.2|0.3|2.9|2.5|
|range_hot|1|0.4|1.1|0.2|0.2|0.0|90.9|0.3|2.8|2.7|
|select_exists|0|3.1|9.7|2.1|2.5|0.3|33.1|2.3|9.8|27.8|
|select_exists|1|3.0|12.2|1.8|3.3|0.2|36.3|2.6|11.2|25.0|
|trace|0|2.7|8.8|1.7|2.0|0.2|50.4|1.9|9.1|15.4|
|trace|1|3.0|6.6|1.6|2.2|0.2|48.5|2.2|11.8|15.1|

Observed protocol minus native total, calculated within the same frame, is about 4.3–7.1% for selective shapes; overlaps at native flush mean six individual residuals are negative, so do not treat it as an isolated pipe cost. Broad range/group native protocol accounts for ~91–93%, mostly native query. Selective paths have no dominant proven non-native stage: handler→SPARQL ~7–15%, engine queue ~2–5%, postengine→response write ~8–12%, and the larger residual combines both client-side edges. This observer does not isolate JSON encoder allocation, kernel transfer or exact pipe/reserve cost. Prior selective socket diagnosis already measured split client edges. A repeat on this fixture with explicit client start/accept/first-receive/completion clocks could partition the residual if needed, but no source change is justified.

## Actual plain/observed HTTP wire p50/p95 (ms)

30 samples/cell, median p50 and nearest-rank p95. Native and HTTP full 216-cell table plus all phase decomposition in [summary](p3-managed-read-phases-summary.txt). No inference of product improvement from observer overhead.

|Shape|Order|Stock plain|Stock observed|Both scopes plain|Both scopes observed|Both reuse plain|Both reuse observed|
|---|---:|---:|---:|---:|---:|---:|---:|
|bind_exists|0|4.917/8.246|3.759/8.710|4.326/14.745|4.569/7.223|3.719/17.716|3.872/6.673|
|bind_exists|1|4.674/10.617|5.182/10.911|6.365/11.795|5.461/10.641|5.553/11.943|4.560/11.347|
|group_hot|0|44.849/56.257|48.688/68.885|48.412/66.467|43.821/67.389|43.303/72.209|47.481/76.721|
|group_hot|1|53.487/125.258|54.892/121.571|50.875/177.372|50.732/104.986|47.311/102.990|52.746/106.015|
|named_only|0|3.491/5.949|3.270/6.979|3.040/5.805|3.586/10.526|3.202/5.942|2.768/8.049|
|named_only|1|4.287/13.696|4.977/9.482|3.834/14.441|4.245/11.005|4.693/12.107|4.226/10.755|
|optional|0|4.900/10.715|5.813/16.449|5.251/11.428|5.288/8.070|4.867/7.976|4.706/8.398|
|optional|1|5.417/14.767|5.721/10.416|5.873/15.947|6.161/16.386|7.873/14.763|6.452/15.864|
|optional_missing|0|2.743/5.460|3.023/6.355|3.023/7.905|3.221/7.693|3.022/8.478|2.635/6.638|
|optional_missing|1|3.854/16.366|3.930/11.321|3.909/12.197|3.858/8.853|3.780/9.492|3.675/11.693|
|point|0|2.796/11.268|3.173/9.040|2.886/6.570|2.745/7.987|3.156/9.681|3.325/17.561|
|point|1|3.707/31.769|3.992/15.523|3.329/16.296|4.454/20.234|3.580/11.164|4.383/13.208|
|range_hot|0|38.147/65.138|40.883/66.925|42.613/71.070|45.415/71.112|39.767/58.823|43.132/60.447|
|range_hot|1|42.788/109.789|41.402/94.097|47.970/133.549|46.236/89.750|44.362/83.461|42.641/63.968|
|select_exists|0|3.490/8.873|3.884/12.817|3.855/8.236|3.886/10.584|4.362/8.638|3.778/7.012|
|select_exists|1|4.108/13.156|5.169/24.987|4.596/13.877|5.425/19.241|4.470/9.974|4.926/14.267|
|trace|0|4.814/13.945|5.103/15.261|4.859/13.369|5.000/13.588|4.726/12.476|5.017/8.919|
|trace|1|6.833/20.570|6.433/25.573|6.214/19.469|6.321/13.645|6.040/16.109|6.524/18.578|

Observer changes tails materially: stock point plain p50/p95 2.796/11.268 and 3.707/31.769 versus observed 3.173/9.040 and 3.992/15.523. No single instrumentation correction should be applied to other measurements. Plain stock→both reuse TRACE p50/p95 4.814/13.945→4.726/12.476 and 6.833/20.570→6.040/16.109, but OPTIONAL 4.900/10.715→4.867/7.976 and 5.417/14.767→7.873/14.763. Point p50 first order 2.796→3.156 ms, second 3.707→3.580; range p50 worsens both (38.147→39.767 and 42.788→44.362). Changes vary even on unchanged paths. Do not enable different default flags, build a multi-graph cache, or remove descriptor/CRC checks from this evidence.

## Reproduction and evidence

[Diagnostic-only patch](p3-managed-read-phases.patch.gz), full raw merged frame/HTTP observations ([part 1](p3-managed-read-phases-part1.jsonl.gz), [part 2](p3-managed-read-phases-part2.jsonl.gz)), [smoke](p3-managed-read-phases-smoke.jsonl.gz), [all-cell summary](p3-managed-read-phases-summary.txt). Raw logs include exact synthetic query strings/result signatures, counts, timestamps, opaque request IDs and physical manifest hashes, not actual user data or credentials. Full and smoke original JSONL retained privately; published decoded data are byte-identical to originals (no path redaction needed). Full raw SHA-256 `f941187a16d2a7397dc75ae5291603c8275a3970b300470d2e69cff00ea19aca`; smoke `10ff31f88cae52ba6299c3c59ca4e861dbc44fdc773cec17bd88852fa457f1ff`. The published full JSONL is split on a line boundary for convenient transport; decompress the two parts in order to reproduce the exact original byte stream. Part checksums: `p3-managed-read-phases-part1.jsonl.gz` (482157 bytes) SHA-256 `59e5a832a5ec94481a68b69b799e9310e93b9c9272203cfaef0157a4b9cf568c`; `p3-managed-read-phases-part2.jsonl.gz` (592213 bytes) SHA-256 `a009bc8b6913035d6e21624a7accda815d04a4e44aadfc7494aa9451a3e2a4c8`.

From an isolated stock source/tree with exact pinned binary and Jena already installed, apply diagnostic patch to a separate clone, compile only changed CLI/snapshot objects against identical stock objects with `-DTB_MANAGED_READ_DIAG` and same build flags. Run:

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_managed_read_phase_diag.py \
  --stock /private/stock/triplebit --diag /private/diag/triplebit \
  --jena /private/apache-jena-5.4.0/bin --scratch /private/scratch \
  --output /private/new.jsonl --logs /private/new-logs --samples 0
# Separate fresh run after exact smoke, same flags with --samples 30
python3 tests/summarize_managed_read_phase_diag.py /private/new-full.jsonl
```

The source checkout for this evidence does not contain the macro instrumentation as production source; do not deploy the diagnostic wrapper or patched executable.
