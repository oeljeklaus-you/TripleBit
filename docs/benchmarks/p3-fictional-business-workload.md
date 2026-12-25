# Fictional heterogeneous single-node application workload

2026-12-25/26. Exact observed source `3c17d2d8947218ba79b3313ce50b2def029125f0`, native executable SHA-256
`bcfe3a08e723784ebfd2d941129ab19f5d3b1cf409addbdf7c4facf32be6631f`.
This is a **synthetic business-shaped** workload, not a real customer dataset,
production deployment, official benchmark, SLA or cross-engine comparison.
No actual user, WPAC, supplier or order data, account, external dataset or network
access is used. The existing small [synthetic demo](../../examples/supply-chain/README.md)
and [one-million-triple managed receipt pilot](p3-managed-http-pilot-qualified.md)
remain distinct: this test stresses heterogeneous graph/query mix, not just one
homogeneous point relation, and keeps the same recorded-fence integrity discipline.

## Fixed deterministic model and query schedule

[Model generator and independent SQLite query oracle](../../tests/business_workload_model.py)
use `urn:tb:workload:*`, typed deterministic rows and SHA-256-derived field values.
Orders contain 1–7 lines. Line quantities/dates/destinations vary independently;
40% of line-item choices are deliberately among the top 64 of 4,096 SKUs (actual
observed share below), mapped to four of 128 suppliers. Other SKU assignments are
spread across suppliers. Sixteen categories, eight regions, multilingual labels
on selected SKUs and zero/one/two partially shipped records per line introduce
correlated joins, skew, bag multiplicities, unbound OPTIONAL terms and varied
selectivity. The catalog and shipping graph records are separate named graphs;
default graph contains orders/lines, plus a fourth initially empty named audit graph.
RDF serialization and SQLite typed relation evaluation share fixture data, not
query execution. All queries check exact RDF term type, lexical form, datatype,
language, unbound values and row multiplicity; ordered queries additionally check
full row sequence with explicit deterministic tie-breakers. No engine-derived
truth or performance-based parameter selection. Full sorted native dataset export
matches the independently serialized relation model before and after the run.

| Fixture | Smoke | Full |
|---|---:|---:|
| Orders |128|4,096|
| Lines |507|16,381|
| SKUs / suppliers |4,096 / 128|4,096 / 128|
| Labels |4,506|4,506|
| Shipment rows |414|13,107|
| Lines with 0 / 1 / 2 shipments |166 / 268 / 73|5,399 / 8,857 / 2,125|
| Lines among top 64 SKUs |215 (42.41%)|6,854 (41.84%)|
| Lines among top 4 suppliers |225 (44.38%)|7,163 (43.73%)|
| Default triples |3,298|106,478|
| Catalog triples |12,826|12,826|
| Shipping triples |1,242|39,321|
| Audit triples before writes |0|0|
| Total seed triples |17,366|158,625|

| Hash (SHA-256) | Smoke | Full |
|---|---|---|
| Source N-Quads bytes |`c898d3477a79b2006bb576791e5e4dbc264adea578845e094eb2b7813c2a1b5a`|`b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`|
| Independent sorted seed |`f214f578228c81ab2b00b5ef65c3752ce5af18b131168b8a816dc6c76bdfe87f`|`f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`|
| Fixed read parameter schedule |`be8ad86d81d0dc626b7480c8d3d7ce60851594b92e70fe7eb25ae42b33a59ed3`|`a2834a0518ac3f5a24e6b2bf8e8a3a79aa5c40017e90cc3130023c64155426fb`|

Each of four clients runs the fixed 20-entry weighted cycle, repeated with
client offset, hot/cold/missing ID parameters and deterministic range windows:

- 40% tagged order/line→SKU→supplier/region across default/catalog graphs, including multiple labels;
- 20% order lines with `OPTIONAL { GRAPH <shipping> { ... } }`, matching zero/one/two shipments;
- 15% supplier-scoped numeric quantity/date window, `ORDER BY ?due ?line LIMIT 40`;
- 15% supplier-scoped destination `GROUP BY`, COUNT and SUM, ordered by total and destination;
- 10% UNION of default and audit graph event-to-line links. Every observed mutable
  result must be exactly two branches of one contiguous accepted-write prefix.

One writer begins behind the same five-way barrier and submits each distinct
fresh recorded request at its original catalog fence. Each transaction adds one
default line→audit event and three named audit facts (4 inserted/0 deleted),
then looks up its durable receipt and uses that committed token for the next fence.
No blind retries. Ordinary SPARQL reads have no per-request version pin; only
complete audit prefixes are claimed. Stable business facts never mutate in this
first increment. Write chain checks and final independent model compare the exact
480 expected additions, graph roster and original source hashes. A concurrent
known-stale prewrite smoke must reject with absent receipt and unchanged HEAD;
postrun deliberately stale distinct ID and exact first-ID/byte/fence replay are
separate explicit controls, never retries after an ambiguous outcome. Altered-body
replay must refuse. Full unique request namespaces differ from smoke.

## Same-host resource and execution boundary

Linux x86-64/glibc 2.41, client CPUs 0–3, service/native CPUs 4–7, authenticated
localhost plaintext HTTP, five service workers, queue 2, 8 MiB graph workspace,
scoped/reused default disk reads, coordinated bounded managed DATA writes and
required recorded fences. Native timeout 10s, body capped by the synthetic harness.
Explicit pre-process `MALLOC_ARENA_MAX=2` and 512 MiB **per-process** address space
limit (see prior [allocator diagnosis](p3-managed-http-address-probe.md)); not
an imposed aggregate virtual-memory cap or changed product default. Aggregate
sampled process-tree RSS guard 512 MiB (shared pages can be counted repeatedly,
instantaneous unsampled peaks may be missed), 128 MiB CLI/sort address-space
limit, initially ≥2 GiB free disk, ≤1.25 GiB private fixture files and 240s overall
wall guard. No other heavy engineering load during the run. Model and graph
import/checkpoint, CLI reopen, exact export verification and actual timed service
are separate phases. Setup child `ru_maxrss` reports maximum child high-water
RSS so far (not process-tree sum or standalone load RSS). Raw timings use
`perf_counter_ns` around fresh local HTTP request through body receipt, excluding
SQL/JSON oracle verification. Some client processing and OS/network scheduling
is included. Nearest-rank percentiles, no hidden retries, one run per scale.

## Actual acceptance

Smoke exit0 first: 80 measured and 10 control reads exact, 12 accepted recorded
writes, 80 reads overlap the tracked writer, final 17,414 RDF rows and source
unchanged. Independent sorted final SHA-256
`394d47bc0126774f9a7840a1a2d5cda1ef652025e81b4ff0e525608ee919beff`.
Full fixed first qualification independently exit0:

- **1,200/1,200 measured reads + 10 control reads** exact; 120/120 fenced recorded
  writes all returned 204 and exact chained receipt with four inserted/zero deleted.
- 386 measured reads overlap the total writer interval; 814 begin after writer
  completion; zero earlier. Audit observed exactly complete prefixes 0–120;
  no unexpected status/transport/semantic error or resource guard failure.
- Known-stale prewrite and postwrite IDs returned 409/not_committed, no receipts;
  intentional exact replay204 matched original receipt; changed-body replay409.
- Final graph counts default106,598, catalog12,826, shipping39,321, audit360;
  **159,105 exact RDF rows** equal independent model, SHA-256
  `f185e7319b1385974707d21fc7ac0fd6b96a9fe9d1c3f7e21df1f459be5d9bfe`.
  All source graph hashes unchanged and private fixture cleaned.

| Actual measured resource/phase | Smoke | Full |
|---|---:|---:|
| Bounded import s |0.298|2.652|
| Checkpoint s |0.703|4.979|
| Whole setup+initial export s |1.618|11.490|
| Setup child max RSS KiB |27,040|30,432|
| Mixed read/write stage s |0.775|94.069|
| Full run s (before private cleanup) |3.565|109.285|
| Service sampled aggregate RSS bytes |70,160,384|67,600,384|
| Peak parent virtual size bytes |249,217,024|240,652,288|
| Parent thread max observed |16|16|
| RSS samples |8|426|
| Private logical file bytes peak |19,232,232|170,135,005|
| Minimum observed free disk bytes |9,454,080,000|9,301,139,456|

### Full measured reads (milliseconds)

Mixed p99 is reported on the predetermined 1,200-sample query distribution;
overlap/post subsets have fewer observations and their p99 is descriptive only.
Do not infer a stable rare-tail percentile per query class from ≤480 samples.

| Phase | Count | p50 | p95 | p99 (observed) |
|---|---:|---:|---:|---:|
| Fixed mix all |1,200|47.060|1,778.454|2,775.490|
| During writer |386|52.843|2,006.509|2,855.773|
| After writer |814|45.147|1,679.279|2,775.490|

| Query shape | n | p50/p95 all | n overlap | p50/p95 overlap | n after | p50/p95 after |
|---|---:|---:|---:|---:|---:|---:|
| Trace multi-hop |480|28.488/107.825|153|26.041/109.146|327|29.881/107.825|
| Named graph OPTIONAL shipping |240|1,070.164/2,775.490|78|973.839/2,855.773|162|1,105.748/2,775.490|
| Numeric range/order |180|51.058/314.174|58|59.795/387.418|122|48.717/291.496|
| Scoped group/count/sum |180|93.014/353.931|58|93.014/289.270|122|92.965/362.049|
| Audit UNION |120|35.764/141.506|39|36.221/106.464|81|35.764/163.282|

| Query shape | Actual output rows min–max | Empty replies | Max payload bytes |
|---|---:|---:|---:|
| Trace |0–9|44|3,031|
| Shipping |0–10|21|3,383|
| Range/order |0–40|18|10,023|
| Group/count/sum |0–12|10|3,147|
| Audit UNION |0–240|2|30,907|

Writer interval 30.291 seconds. Fenced POST (120 observations) p50/p95
123.352/252.447 ms; lookup of receipt separately 38.889/498.156 ms. A total
engine throughput figure cannot be inferred because readers use a fixed query
frequency distribution, writer and reads overlap only in part, and each writer
serially waits for the receipt to choose the next exact fence.

## Finding and next gate

Named-graph OPTIONAL shipping is a **new distinct measured bottleneck**: it
accounts for all 60 slowest (top 5%) and all 12 slowest (top 1%) of 1,200 reads,
while returning at most ten rows. Median remains over a second even after
writer completion. Empty shipping replies are much faster (21 zero-row replies,
observed median 28.017 ms); this is shape/parameter evidence, not root-cause
diagnosis. The data justify inspecting and profiling this bound multi-pattern,
correlated named GRAPH inside OPTIONAL operation with the exact seed/queries;
no unsupported inference about scan count, specific planner flaw, or speedup
before a verified diagnostic. Other measured query classes do not establish a
general graph engine ranking. No product changes, larger workload run or new
performance SLA follow from this evidence. The representative sanitized
application workload and owner acceptance targets remain a separate gate.

## Reproduce and artifacts

Run on an isolated source checkout with exact verified binary/source, in an
empty scratch directory with the documented resource headroom. Both commands
require installed Python `psutil` and Linux `prlimit`, `taskset`, GNU sort.
Use unique output/log destinations; do not retry a failed tracked experiment.

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/business_workload_pilot.py \
  /path/to/triplebit --expect-binary-sha256 bcfe3a08e723784ebfd2d941129ab19f5d3b1cf409addbdf7c4facf32be6631f \
  --expect-source 3c17d2d8947218ba79b3313ce50b2def029125f0 \
  --orders 128 --scratch /private/scratch --output /private/smoke.jsonl --logs /private/smoke-logs
```

After smoke exact exit0, the full single run uses `--orders 4096` and fresh
output/log paths, with all other settings unchanged. No larger run was made.
[Smoke exact raw records](p3-fictional-business-workload-smoke.jsonl.gz),
[full exact raw records](p3-fictional-business-workload-full.jsonl.gz),
[smoke server log](p3-fictional-business-workload-smoke-server.log.gz),
[full server log](p3-fictional-business-workload-full-server.log.gz),
[command exit evidence](p3-fictional-business-workload.log).
