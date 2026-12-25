# Standalone local read-only HTTP scaling qualification

2026-12-25 UTC+08, exact main product sources
`f107f6ef7caa43e45b8b8dfeca6c6c75ce2a282b` (native code
`5bce0ed52876e76b49e1fd055b50fdcf6043b7b2`).
Native binary from verified active-WAL qualification:
SHA256
`ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1`.
No engine/HTTP or configuration defaults changed for this benchmark.

Goal: characterize current single-node service under an exact, bounded
mixed read workload, rather than claim cross-engine throughput or
production readiness. Previous [sequential cross-engine comparison](p2-reference-three-arm-905bb4e.md)
and [selective HTTP assessment](p2-selective-http-readiness.md) address
other scopes. This is **not** a concurrent Oxigraph/Jena comparison,
an isolated point-only workload, a mixed write test, a remote network
deployment, or an open-loop saturation capacity guarantee.

## Reproduction contract

[Runner](../../tests/benchmark_http_scaling.py) generates the existing
synthetic 222,222 item / 999,999 triple reference graph. Canonical input
SHA256 `567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`.
Native snapshot is built once and never modified. Every run verifies
source and snapshot hashes before/after; exact Python module manifest,
native binary hash, source/snapshot hashes, query strings and validated
oracle response hashes are retained in setup.

Six equally frequent shapes: indexed point, properties with OPTIONAL,
three-hop, numeric item-42 join, category-pair projection, GROUP BY count.
The same queries and arithmetic true RDF result bags as prior reference
comparison are used. Each oracle HTTP response is independently
normalized against arithmetic expected terms, datatypes, column order
and multiplicities. Every successful measured and warm response compares
**all bytes** with that validated payload; if different, independently
normalize and check the complete RDF bag again. Any mismatch aborts.
Full COUNT brackets every configuration. No client retry.

Normal matrix: workers 1,2,4 × client threads 1,4,8, queue size 8.
Each configuration has 480 measured requests (80 per shape), one
outstanding per closed-loop client, six warm requests per client,
reverse matrix order in the second round. Query shapes are rotated per
client and round to avoid requesting just one synchronized shape.
Each HTTP request uses its own connection; timed wire covers request
open to complete body receipt, excludes client verification. Completed
QPS includes elapsed wall through client validation and excludes setup,
warmup and source/snapshot guards. P50/P95 (nearest rank) only include
successful responses; 503/busy and all other statuses reported separately.
No change of workload or queue to hide refusal.

Separate deliberate overload: 1 worker, queue 0, 8 clients, 240 attempts;
single-client warm only. Expect bounded immediate 503 busy and some
exact successful results, not a normal-config throughput comparison.
The runner records response status and parsed error code with complete
body length checked, not verbatim error payload. Existing source emits
`busy` with message `service queue is full` on admission or connection
refusal; no automatic retry. Normal matrix acceptance requires zero
refusals/errors; if any occur the recorded matrix is still completed
for characterization and the acceptance exit is nonzero.

All servers on loopback, standalone read-only, no auth or managed
catalog, configured 64 MiB per native worker, 30s native timeout.
Fixed server/native CPU affinity 4–7, disjoint same-host client harness
0–3, actual process affinity checked. Other development lanes deferred
CPU-heavy work. This assignment avoids client GIL directly consuming
the selected server cores, but machine variability, shared memory/disk
and client scheduling still affect wall time. Each configuration starts
a fresh process and warms its own native workers. Peak RSS is
best-effort 200 ms sampling of server + child RSS summed (shared pages
may be counted multiple times, not PSS, and short peaks may be missed).
Server-reported protocol worker queue/duration histogram deltas separate
mean queued/worker duration and a **bucket upper bound** on queue p95,
not exact individual queue percentiles. No unbounded offered queue:
both fixed per-client outstanding count and native admission queue are
limited. Sampled live child count is required not to exceed configured
workers; full raw RSS and metrics snapshots retained.

Harness smoke: 4,608 triples, workers1/client1 and workers4/client8,
48 measured exact successes each, no refusals/errors, RSS sampling and
CPU affinity guards pass.

## Results

### Original physical fixture: 15 timed normal configurations

Snapshot SHA256
`b62a0d26532565b118251664d4172e17f1ae0eb7e6a5b9974a1c5cda8bf5d775`.
The forward nine and first six reversed configurations completed.
All 7,198 successful measured responses are byte-identical to exact
oracle; 2 explicit 503 busy in forward 1 worker/8 clients/queue8.
No other measured error. The first attempt stopped on the **next
reverse configuration's warmup**: 47 exact OK + one explicit busy
at 1 worker/8 clients/queue8. The original strict warmup assertion
exited nonzero before any measured sample for that mode. Original
terminal log and raw records retained, no measured request repeated.

|Round|Workers|Clients|Queue|OK/attempts|Busy/other|Completed QPS|Mix p50/p95 ms|Mean queue / p95 bucket bound ms|Mean worker duration ms|Sampled sum RSS MiB|Observed children|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|0|1|1|8|480/480|0/0|22.1|17.77/144.05|0.42/≤5|21.30|30.6|1|
|0|1|4|8|480/480|0/0|18.4|129.51/712.83|48.24/≤500|42.12|32.1|1|
|0|1|8|8|478/480|2/0|22.0|132.61/1344.84|76.00/≤500|33.38|32.1|1|
|0|2|1|8|480/480|0/0|37.7|13.54/87.57|0.27/≤5|12.46|30.5|1|
|0|2|4|8|480/480|0/0|37.9|30.67/482.33|1.43/≤25|16.89|37.7|2|
|0|2|8|8|480/480|0/0|22.9|67.04/1711.80|5.80/≤100|28.99|38.1|2|
|0|4|1|8|480/480|0/0|22.3|21.58/153.94|0.66/≤5|20.81|30.6|1|
|0|4|4|8|480/480|0/0|13.4|111.19/1331.50|4.96/≤25|73.27|49.5|4|
|0|4|8|8|480/480|0/0|23.8|63.31/1641.77|3.67/≤25|28.55|49.5|4|
|1|4|8|8|480/480|0/0|20.5|95.50/1918.44|4.06/≤25|37.79|49.4|4|
|1|4|4|8|480/480|0/0|20.8|61.74/936.64|2.18/≤25|36.79|49.1|4|
|1|4|1|8|480/480|0/0|21.8|20.79/152.64|0.51/≤5|22.16|30.6|1|
|1|2|8|8|480/480|0/0|19.1|101.42/2021.36|8.11/≤100|37.17|37.8|2|
|1|2|4|8|480/480|0/0|23.9|65.22/668.59|5.04/≤100|33.30|37.6|2|
|1|2|1|8|480/480|0/0|22.1|22.22/148.34|0.57/≤5|20.65|30.6|1|

Per-shape successful HTTP wire p50/p95 (ms), fixed mix:
|Round|Workers|Clients|Queue|Point|Properties|Three-hop|Numeric42|Category pair|Group count|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|0|1|1|8|4.63/17.74|4.61/27.26|4.32/35.96|49.34/129.03|102.34/319.84|26.49/68.19|
|0|1|4|8|87.10/259.60|64.28/191.26|61.23/164.87|179.43/406.18|542.52/1311.50|140.17/380.40|
|0|1|8|8|53.97/759.94|54.77/506.35|41.44/776.42|269.37/813.40|1230.25/1839.64|99.50/970.85|
|0|2|1|8|3.85/10.86|3.81/10.44|3.14/10.03|36.81/58.76|82.62/119.48|20.76/33.18|
|0|2|4|8|12.77/40.78|12.47/28.82|12.02/34.92|106.98/171.25|443.64/583.26|42.01/79.27|
|0|2|8|8|28.76/103.30|30.73/171.44|27.74/94.32|281.16/537.19|1504.05/2229.05|75.12/198.82|
|0|4|1|8|6.19/17.55|6.07/24.44|5.90/24.49|50.87/136.11|125.91/248.27|27.31/70.77|
|0|4|4|8|42.87/193.17|53.43/138.10|50.36/122.85|273.85/632.63|1147.51/1676.10|166.00/351.91|
|0|4|8|8|26.46/97.74|26.95/96.15|22.38/98.04|239.16/551.75|1447.19/2165.78|77.26/209.24|
|1|4|8|8|44.57/119.21|40.19/122.96|32.48/111.20|299.10/532.79|1672.54/2259.15|113.50/240.38|
|1|4|4|8|28.68/76.67|19.90/90.27|26.07/82.49|159.96/410.83|729.74/1352.16|77.87/185.93|
|1|4|1|8|6.66/15.80|7.04/20.49|6.73/24.05|70.05/123.40|122.13/220.95|32.57/71.33|
|1|2|8|8|48.30/142.60|46.67/133.22|43.70/117.57|324.81/546.67|1734.56/2503.65|116.08/263.43|
|1|2|4|8|21.96/114.24|24.43/105.68|25.58/119.17|156.39/300.51|564.89/1015.10|74.08/220.59|
|1|2|1|8|5.79/20.44|6.81/27.39|5.56/19.80|58.76/134.63|116.20/312.89|29.26/69.68|

Raw verification counts:
measured attempts 7200 success 7198 busy 2 other 0 warm/count 420 byte equal 7198

### Separately rebuilt logical fixture: remaining three modes and overload

Original temporary snapshot was deleted by the harness. A strict
physical identity continuation rebuilt the same canonical input but
stopped before any queries because native snapshot SHA256 differed
(`6f50611deb635bd93ed8af9496f0e2db6fef5866693f352e1535b188b608405b`);
no timed or warm attempts occurred. **Do not treat subsequent results
as the same physical snapshot.** Rebuilt qualification instead uses
an independently full-export-verified graph, physical SHA256
`4f1ced6faac58a5c795b7ca1433ed11c984c01e6b8e6c243573adf173436c513`.
Canonical input bytes match the original. Native streaming CONSTRUCT
export sorted in the C locale independently equals the independently
sorted canonical source: exactly 999,999 triples, 79,688,530 sorted
bytes both, SHA256
`89d4c7eb253ec0666794029e264d739d700ef5d8372a62936441ea55785f6662`.
All six exact oracle byte hashes also match original. Product binary,
Python manifest, query text, affinities, client/worker/queue/timeout,
attempt counts and remaining order unchanged. New warm guard only
records and permits deliberate busy responses; any other warm error
still aborts. All these rebuilt warmups accepted. The old failed warm
and physical guard failure remain in evidence.

Remaining three previously unmeasured normal modes completed:
1,436/1,440 exact successful; four busy at 1 worker/8 clients/queue8.
No other normal measured error. Separate overload follows.

|Round|Workers|Clients|Queue|OK/attempts|Busy/other|Completed QPS|Mix p50/p95 ms|Mean queue / p95 bucket bound ms|Mean worker duration ms|Sampled sum RSS MiB|Observed children|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1|1|8|8|476/480|4/0|20.1|125.85/1673.42|62.16/≤500|35.22|32.1|1|
|1|1|4|8|480/480|0/0|27.6|83.76/477.40|31.28/≤500|27.97|32.1|1|
|1|1|1|8|480/480|0/0|29.4|18.50/117.03|0.32/≤5|16.09|30.6|1|
|2|1|8|0|10/240|219/11|7.9|82.63/616.08|0.92/≤5|35.40|30.5|1|

Per-shape successful HTTP wire p50/p95 (ms), fixed mix:
|Round|Workers|Clients|Queue|Point|Properties|Three-hop|Numeric42|Category pair|Group count|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1|1|8|8|52.73/500.90|41.19/344.82|45.32/374.49|304.15/766.77|1363.81/2311.34|119.83/570.72|
|1|1|4|8|63.19/179.88|46.39/161.45|43.01/148.27|136.31/321.61|396.21/728.04|79.00/206.02|
|1|1|1|8|4.20/11.87|4.95/15.86|4.47/17.44|43.55/82.29|102.93/165.84|23.70/43.45|
|2|1|8|0|41.68/77.13|9.04/88.13|—|220.08/235.98|371.58/616.08|36.67/36.67|

Raw verification counts:
measured attempts 1680 success 1446 busy 223 other 11 warm/count 92 byte equal 1446

## Decisions and limits

- Across 18 configurations on two logically equal but physically
  distinct fixtures, 8,634/8,640 normal measured successes, all
  byte-identical exact RDF results. Six explicit busy, all at
  1 worker/8 clients/queue8. No other normal measured errors.
  Original failed warm adds one separate busy (not measured).
  This **fails the zero-refusal normal acceptance gate**; do not
  call it corruption or a clean production-readiness pass.
  Server rejected-connection counter deltas agree with all six
  normal refusals. No retry of measured or failed warm requests.
- More engine workers improved selective tail isolation under
  8-client mixed contention in the original forward physical fixture:
  point P95 759.94 ms (1 worker), 103.30 ms (2), 97.74 ms (4);
  three-hop 776.42→94.32→98.04 ms; but broad category still dominates,
  and no predictable aggregate throughput scaling. Reverse 2/4-worker
  point P95 142.60/119.21 ms, versus rebuilt logical fixture
  1-worker 500.90 ms (cross-physical comparison disclosed).
- Observed mixed completed QPS varies materially with order, including
  configurations with only one client. For 4 concurrent clients,
  2 workers yielded 37.9/23.9 QPS and aggregate P95 482/669 ms;
  4 workers 13.4/20.8 QPS and 1,332/937 ms. Use these as measured
  workload results only, not causal worker-count claims, host
  saturation capacity or guaranteed SLA. At 8 clients 2 workers
  22.9/19.1 QPS and 4 workers 23.8/20.5 QPS with no refusal in either
  order, but mix P95 1,642–2,021 ms. Do not expect linear scaling.
  Python broad-result JSON conversion and queue variation are prior
  measured bottlenecks, but this experiment alone does not causally
  attribute concurrent resource contention.
- Sampled server+native-child RSS sum roughly 30.5–49.5 MiB across
  normal modes, not PSS or total host memory. Observed active children
  never exceed configured workers (1/2/4); one-client requests use one
  worker. Fixed queue means no unbounded submitted backlog.
- Deliberate 1-worker/8-client/queue0 overload: 10/240 exact successes,
  219 explicit HTTP 503 busy, 11 client URLError (exact reason not
  retained by original harness). Server rejected counter delta **230**;
  request/error counters 125/115 because early connection refusal can
  precede handler request accounting. No retries or semantic mismatches;
  however transport errors **fail** clean-refusal overload criterion.
  10-success p50/p95 is descriptive only, not a stable percentile
  estimate per shape. No production-readiness claim.
- Scope is mixed loopback closed-loop requests with response validation,
  not dedicated point requests or remote real traffic. For initial
  pilot favor conservative bounded accepted concurrency and explicit
  overload policy; further real workload, host resource profiling,
  long soak/operating SLA and error-path characterization matter more
  than another synthetic micro-optimization.

## Artifacts and commands

[Original timed records](p3-local-http-read-scaling-initial.jsonl.gz),
[rebuilt logical fixture records](p3-local-http-read-scaling-rebuilt.jsonl.gz),
[original failed-warm terminal log](p3-local-http-read-scaling-initial.log),
[strict physical guard failure](p3-local-http-read-scaling-physical-guard.log),
[rebuilt/overload terminal log](p3-local-http-read-scaling-rebuilt.log),
[summary script](p3-local-http-read-scaling-summary.py), and
[initial harness](p3-local-http-read-scaling-initial-harness.py.gz)
retained. Do not concatenate records and describe as one physical-file
matrix.

Private synthetic workload only, with exact pinned source and binary:

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/benchmark_http_scaling.py \
  /absolute/verified/triplebit-final --server-cpus 4-7 --items 222222 \
  --attempts 480 --rounds 2 --stop-on-warm-busy \
  --output /private/initial.jsonl --logs /private/initial-logs
```

If and only if retaining an interrupted matrix, with originally measured
samples never replaced, use its exact raw records; strict physical hash
is required unless explicit independent full-export rebuilt validation
is authorized:

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/benchmark_http_scaling.py \
  /absolute/verified/triplebit-final --server-cpus 4-7 --items 222222 \
  --attempts 480 --rounds 2 --continue-from /private/initial.jsonl \
  --allow-rebuilt --output /private/rebuilt.jsonl --logs /private/rebuilt-logs
```

Nonzero acceptance exits are expected if any balanced run refuses, or
if deliberate overload yields transport errors. No source optimization
or production default change was made.
