# Narrow constant named GRAPH OPTIONAL seed candidate

This is a narrowly accepted change and measured evidence on the exact synthetic
[heterogeneous business-shaped seed](p3-fictional-business-workload.md). It follows
[the proven repeated BGP enumeration diagnostic](p3-business-named-optional-diagnostic.md).
No real customer data, external corpus, production SLA or generalized graph-engine
performance claim. Baseline current native `3c17d2d` SHA-256
`bcfe3a08e723784ebfd2d941129ab19f5d3b1cf409addbdf7c4facf32be6631f`;
candidate from `a1da541` plus the one algebra change SHA-256
`7ba39ceb1af1ebe87e4948347092bf3faa17e24fcbd9ebf74fb4938d16b34f19`.
Verified native source trees (all src/include and Makefile) match the baseline
except `src/query/algebra.cpp`. Rebuilt that TU with the actual Makefile command
(GCC 14.2, `-O2`, C++20), linked unchanged validated core/CLI objects in Makefile
order; all 22 native object files compared bytewise, only query/algebra.o changed.
The new native engine test TU was separately rebuilt/linked.

## Candidate scope and correctness

Pass a left row through exactly one constant named GRAPH inside OPTIONAL
when its body is a nonempty plain unfiltered BGP on a bounded disk view and
at least one shared variable is bound. **Every bound shared variable must
hold an IRI**; literals and blank terms retain original independent evaluation.
No path, anonymous, nested, filter, variable graph, correlated group, eager
view, absent named graph or unrelated/no-shared-bound shortcut. The existing
GRAPH operator chooses and probes its shared bindings with the active graph
scope. The existing optional compatibility, matches and unbound fallback
remain in place. No new index, cache, or bypass of touched-record validation;
the existing mandatory GRAPH indexed probes avoid unrelated candidate rows.
Whole-dataset verification remains the separate integrity check.

The [14 focused exact native fixtures](../../tests/named_optional_seed.py)
passed on both binaries. Duplicated/unbound/zero-one-two results match, named
alternate/absent/empty graph isolation, graph-local identical-spelling blanks,
literal lexical/datatype mismatch, mixed IRI+literal, no-shared, variable GRAPH,
anonymous, path, nested and outer/inner filter are checked. All excluded shapes'
BGP rows, scan opens, scan rows and decoded bytes equal baseline. Eligible
mixed duplicate/unbound test BGP rows 335→71, scan opens340→75, scan rows670→142;
exact same 72 output rows. Both binaries reject touched corrupt disk term with
`disk term checksum mismatch` after valid intact named result. Full native engine
regression `triplebit_tests` exit0 including repeated left rows/unbound fallback
and deterministic cooperative stop-token cancellation after first emitted row.

Pinned local Jena TDB2 5.4.0, verified archive and scripts/JARs, independently
confirmed 13 focused cases. The first Jena run stopped at a separate **reference
lexical difference**: TDB2 canonicalizes VALUES `"01"^^xsd:integer` to `"1"`,
returning two integer matches instead of one `01` unbound and one `1` match.
Both native binaries match the independently constructed lexical RDF bag
(including plain string `"1"` matching separately), unchanged counters on this
literal-excluded path. A fresh reference-only check asserted exactly the observed
external canonicalized result and completed all other Jena cases. Do not claim
Jena equality on that one lexical case or relax the native exact oracle. Raw
first run and known difference are retained. No external downloads.

## Actual paired native profile (not timed benchmark)

Same original 158,625-triple frozen seed, source SHA-256
`b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`,
reopened sorted SHA-256 `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`.
Six exact structural anchors from original trace, 23 original query/control cases
per binary. Every result signature matched the independent SQLite bag and earlier
pinned Jena reference for the exact same query SHA; 46/46 exact, frozen source and
HEAD unchanged. Actual BGP scan counters, not estimates. All mandatory GRAPH,
VALUES-bound GRAPH, TRACE and missing-order control BGP rows/open/scan/decoded
counters unchanged. Matched/fallback counts equal on every eligible original
OPTIONAL query.

| Order anchor | Matched/fallback | BGP rows base→cand | Scan opens base→cand | Scan rows base→cand | Decoded bytes base→cand |
|---:|---:|---:|---:|---:|---:|
|4097 missing|0/0|0→0|0→0|0→0|0→0|
|7 (zero ship)|0/1|13,108→1|13,111→3|26,217→3|1,892,452→307|
|0 (one ship)|1/0|13,108→2|13,111→5|26,217→5|1,892,259→170|
|14 (split)|2/0|13,108→3|13,111→6|26,217→7|1,892,403→545|
|570 (four lines)|2/2|52,432→6|52,441→13|104,868→16|7,569,578→1,411|
|13 (seven lines)|8/1|91,756→15|91,771→29|183,519→37|13,246,600→2,907|

Seven-line same-frame query time 1,263.512→1.928 ms (one profiled query, not
latency distribution). The previously repeated 13,107-shipment BGP per left line
is removed, while output/fallback remain exact.

## Fixed two-order same-host timing

Same current Python HTTP implementation (native only differs), exact frozen
managed disk seed and fixed queries, graph workspace 8 MiB, warm persistent
native Q protocol and separate authenticated localhost HTTP JSON serial client.
Direct protocol uses stock parser flag order, same default disk scope/reuse
flags; HTTP service uses five workers/queue2 but one serial read client, no
writes enabled. Startup reversed across two orders, request arm order alternates
every repetition (both already running). Twenty measured samples per query,
arm, order and transport, two warmups each. 1,600 measured + 160 warm, all exact
independent typed bags, no timeout or unexpected transport/status, no retries.
No SQL or exact-result verification included in wire time, result payload receipt
included. Native mode includes pipe/protocol; HTTP includes fresh loopback
connection and JSON response bytes, not remote/TLS/managed writer latency.
Nearest-rank p50/p95; 20/cell tail estimates are descriptive and sensitive to
host scheduling. Linux CPUs 4–7, no competing heavy tests. Private fixture guard
1.25 GiB, initially ≥2 GiB free, CLI setup/export128 MiB, each service/process
512 MiB address-space cap and explicit process-start MALLOC_ARENA_MAX=2;
paired process-tree RSS sampled after each pair, aggregate sampled guard512 MiB
(not hard cap or unsampled peak guarantee), 360s total deadline. Observed pair
RSS maxima native order0 12,218,368/order1 12,275,712 bytes, HTTP order0
72,146,944/order1 63,201,280; private fixture peak98,763,381 bytes. Exit0 and
frozen source/HEAD unchanged, private fixture removed.

### Actual per-case p50/p95 (milliseconds)

| Transport | Order | Shape | Baseline | Candidate | Candidate/base p50/p95 |
|---|---:|---|---:|---:|---:|
|http|0|audit|4.347/8.662|4.446/11.258|1.023/1.300|
|http|0|four_line_mixed/optional|770.887/1013.360|6.826/17.907|0.009/0.018|
|http|0|group|59.809/83.499|62.717/110.550|1.049/1.324|
|http|0|missing_order/optional|3.863/8.209|3.729/11.975|0.965/1.459|
|http|0|one_line_split/optional|184.983/286.322|4.151/15.234|0.022/0.053|
|http|0|point|3.400/7.782|4.252/13.781|1.251/1.771|
|http|0|range|60.349/106.188|56.977/99.508|0.944/0.937|
|http|0|seven_line_mixed_split/mandatory_graph|7.639/16.945|6.919/13.692|0.906/0.808|
|http|0|seven_line_mixed_split/optional|1345.213/1636.702|7.189/13.181|0.005/0.008|
|http|0|seven_line_mixed_split/trace|6.243/13.633|6.179/12.008|0.990/0.881|
|http|1|audit|3.739/5.933|5.311/9.818|1.421/1.655|
|http|1|four_line_mixed/optional|750.912/1139.175|4.925/11.163|0.007/0.010|
|http|1|group|63.214/95.549|57.427/124.340|0.908/1.301|
|http|1|missing_order/optional|4.409/11.255|4.226/8.254|0.959/0.733|
|http|1|one_line_split/optional|190.379/269.476|6.383/10.586|0.034/0.039|
|http|1|point|3.580/11.190|4.703/13.040|1.314/1.165|
|http|1|range|62.749/110.455|61.870/121.291|0.986/1.098|
|http|1|seven_line_mixed_split/mandatory_graph|5.639/10.374|5.680/12.382|1.007/1.194|
|http|1|seven_line_mixed_split/optional|1258.954/1554.210|5.952/15.320|0.005/0.010|
|http|1|seven_line_mixed_split/trace|6.194/9.872|5.447/9.382|0.879/0.950|
|native|0|audit|0.700/3.625|0.721/2.327|1.030/0.642|
|native|0|four_line_mixed/optional|722.305/975.042|2.064/7.826|0.003/0.008|
|native|0|group|51.694/106.446|54.254/136.794|1.050/1.285|
|native|0|missing_order/optional|0.475/1.393|0.520/1.720|1.095/1.235|
|native|0|one_line_split/optional|180.976/331.403|1.422/9.114|0.008/0.027|
|native|0|point|0.663/1.687|0.457/2.452|0.689/1.453|
|native|0|range|51.461/108.473|57.615/107.720|1.120/0.993|
|native|0|seven_line_mixed_split/mandatory_graph|2.388/4.852|2.182/7.034|0.914/1.450|
|native|0|seven_line_mixed_split/optional|1201.958/1544.041|3.678/9.372|0.003/0.006|
|native|0|seven_line_mixed_split/trace|2.636/6.113|2.750/10.915|1.043/1.786|
|native|1|audit|0.605/2.367|1.153/3.235|1.906/1.367|
|native|1|four_line_mixed/optional|758.835/1005.768|2.586/8.289|0.003/0.008|
|native|1|group|55.301/135.405|50.601/119.946|0.915/0.886|
|native|1|missing_order/optional|0.616/6.078|0.799/3.228|1.296/0.531|
|native|1|one_line_split/optional|186.180/344.984|1.628/4.892|0.009/0.014|
|native|1|point|0.452/2.339|0.824/2.329|1.825/0.996|
|native|1|range|58.421/114.702|60.489/120.471|1.035/1.050|
|native|1|seven_line_mixed_split/mandatory_graph|2.366/8.030|2.582/4.572|1.091/0.569|
|native|1|seven_line_mixed_split/optional|1364.277/1979.925|2.472/7.923|0.002/0.004|
|native|1|seven_line_mixed_split/trace|2.891/6.972|3.609/7.767|1.248/1.114|

All three targeted shipping OPTIONAL cases improve strongly in both transports
and both orders. For HTTP seven-line case p95 1,636.702→13.181 and
1,554.210→15.320 ms; one-line split p95 286.322→15.234 and269.476→10.586 ms.
However controls are **not uniformly improved**. HTTP point median +25–31%
(absolute <1.2 ms), group tail +30–32%, audit tail +30–65% in these small cells;
other native/HTTP control comparisons vary. Native point p50 improves in one
order and regresses in the other. Exact no-OPTIONAL and missing controls do not
enter the new seed path; profile counters unchanged, but the observed latency
variation is retained, not explained away as proven host noise or claimed
universal non-regression. The separate higher-sample controls and fixed-workload qualification below
assess practical impact without replacing any of these original timed samples.
No larger 12,288-order run, production conclusion, or generalized latency claim.

## Separate high-sample unchanged-path controls

After the original targeted contrast, a separately predeclared 100-sample/cell
experiment covered exactly six unchanged paths: point, TRACE, mandatory GRAPH,
range, group and audit (no OPTIONAL target). Same two transports and alternating
request/startup orders, same frozen seed, verified exact query bags, 100 measured
and 2 warmups each cell. 4,800 measured +96 warm, all exact, exit0, frozen source
and HEAD unchanged. Maximum observed pair RSS63,369,216 bytes, private fixture
98,763,379 bytes, same prior guards. These are new independent observations,
not replacement samples for the preceding 20/cell data. No tuning of candidate
or query shape after results.

| Transport | Order | Shape | Baseline p50/p95 ms | Candidate p50/p95 ms | Cand/base p50/p95 |
|---|---:|---|---:|---:|---:|
|http|0|audit|3.931/15.545|4.284/14.495|1.090/0.932|
|http|0|group|62.090/122.629|56.893/123.710|0.916/1.009|
|http|0|point|3.511/12.934|3.409/10.958|0.971/0.847|
|http|0|range|62.491/129.037|65.080/131.348|1.041/1.018|
|http|0|seven_line_mixed_split/mandatory_graph|5.614/25.344|6.220/21.230|1.108/0.838|
|http|0|seven_line_mixed_split/trace|5.757/19.327|6.214/28.362|1.079/1.467|
|http|1|audit|4.052/9.934|4.140/11.353|1.022/1.143|
|http|1|group|64.965/110.738|66.346/110.405|1.021/0.997|
|http|1|point|3.596/8.369|3.575/9.960|0.994/1.190|
|http|1|range|68.342/126.090|72.135/115.125|1.056/0.913|
|http|1|seven_line_mixed_split/mandatory_graph|5.534/15.603|6.195/15.826|1.120/1.014|
|http|1|seven_line_mixed_split/trace|6.526/13.512|6.167/17.161|0.945/1.270|
|native|0|audit|0.728/4.514|0.700/2.924|0.961/0.648|
|native|0|group|55.660/114.157|54.703/101.773|0.983/0.892|
|native|0|point|0.642/3.821|0.626/2.765|0.976/0.724|
|native|0|range|55.732/94.122|54.770/100.683|0.983/1.070|
|native|0|seven_line_mixed_split/mandatory_graph|2.324/6.387|2.652/10.402|1.141/1.629|
|native|0|seven_line_mixed_split/trace|2.660/7.605|2.835/8.464|1.066/1.113|
|native|1|audit|0.677/3.348|0.693/5.562|1.024/1.661|
|native|1|group|62.289/118.144|58.367/139.331|0.937/1.179|
|native|1|point|0.631/2.663|0.562/2.257|0.889/0.848|
|native|1|range|60.171/129.362|59.971/128.801|0.997/0.996|
|native|1|seven_line_mixed_split/mandatory_graph|2.386/6.778|2.281/7.182|0.956/1.060|
|native|1|seven_line_mixed_split/trace|2.378/7.454|2.603/7.849|1.095/1.053|

The earlier HTTP point median and group p95 increases did not recur at this
sample count. Range median +2.589/+3.793 ms (4–6%), tails mixed; mandatory
GRAPH HTTP median +0.606/+0.661 ms, tails −4.114/+0.223 ms, native medians mixed.
HTTP TRACE p95 still higher 19.327→28.362 (+9.035 ms),13.512→17.161 (+3.649 ms),
medians mixed; native TRACE p95 +0.859/+0.395 ms. Native audit tail varies,
HTTP audit median increases <0.4 ms with mixed tails. No blanket control
non-regression claim. These queries' algebra does not pass through the new
OPTIONAL seeding predicate: TRACE and mandatory GRAPH take the existing Triple
and GRAPH branches, range/group/point existing mandatory BGP paths, audit existing
UNION branch. Actual profile counters for selected TRACE/mandatory GRAPH controls
were unchanged. That limits a direct source-path attribution; it does not prove
all observed latency differences are noise, because actual execution/scheduling
and binary layout can vary.

## Fresh fixed 4,096-order workload qualification

One subsequent separate run of the **unchanged original**
[`business_workload_pilot.py`](../../tests/business_workload_pilot.py) and model
(byte-compared both scripts) with this exact candidate binary. Source base
`a1da541ce506448b16968ffd19b2fdb99a940080`, exact applied algebra patch SHA-256
`287e0b4d02a8b03404f6140b2faa217ece9b32ddaa62f9cd426773b8ddf2bed4`
(patch and object manifests archived). The harness records base HEAD and candidate
binary SHA; provenance log adds the exact working patch identity. Same original
resource caps/guards, fixed schedule SHA-256
`a2834a0518ac3f5a24e6b2bf8e8a3a79aa5c40017e90cc3130023c64155426fb`, same
158,625 seed and full final NQ model. The earlier baseline is a separate original
qualification, not interleaved simultaneous A/B or a causal latency comparison.
No larger run or baseline replay is substituted. All 1,200 query SHA-256 values
match by reader/index across runs, and all 1,080 stable non-audit result signatures
match exactly. Dynamic audit observations remain exact independently checked
accepted prefixes, not expected to match by request index. Candidate exit0:
1,200/1,200 exact measured reads +10 controls, 120/120 fenced exact receipts
(4 inserted/0 deleted each), stale prewrite/postwrite409 with absent receipts,
exact first ID/body/original fence replay204 unchanged receipt, altered body409.
Final graph roster and all 159,105 RDF rows equal independent expected model,
SHA-256 `f185e7319b1385974707d21fc7ac0fd6b96a9fe9d1c3f7e21df1f459be5d9bfe`;
source unchanged, no unexpected error or retry, private fixture cleaned.

| Actual workload phase/resource | Prior baseline | Candidate |
|---|---:|---:|
| Import s |2.652|2.520|
| Checkpoint s |4.979|4.446|
| Whole setup s |11.490|9.798|
| Setup child maxRSS KiB |30,432|30,552|
| Mixed stage s |94.069|22.685|
| Writer interval s |30.291|13.948|
| Whole run s |109.285|36.134|
| Sampled service RSS bytes |67,600,384|62,496,768|
| Private peak bytes |170,135,005|170,135,291|
| Read overlap/postwriter counts |386 / 814|890 / 310|

| Actual query mix | Baseline p50/p95/p99 ms | Candidate p50/p95/p99 ms |
|---|---:|---:|
| Fixed 1,200 measured |47.060/1,778.454/2,775.490|34.130/269.895/469.692|
| Overlap subset (different counts) |52.843/2,006.509/2,855.773|24.977/244.954/404.149|
| Postwriter subset (different counts) |45.147/1,679.279/2,775.490|61.997/311.658/660.322|

| Query/operation | Samples | Prior baseline p50/p95 ms | Candidate p50/p95 ms |
|---|---:|---:|---:|
| Trace |480|28.488/107.825|22.914/160.326|
| Shipping OPTIONAL |240|1,070.164/2,775.490|24.917/175.959|
| Range |180|51.058/314.174|63.029/306.515|
| Group |180|93.014/353.931|90.783/357.594|
| Audit UNION |120|35.764/141.506|30.391/260.537|
| Fenced POST |120|123.352/252.447|45.331/437.448|
| Receipt lookup separately |120|38.889/498.156|7.325/52.018|

The overall synthetic mix p95 reduced 84.8%, p99 83.1% and elapsed mixed stage
75.9% in these two distinct observed runs, with a much larger portion of reads
concurrent with the writer in the candidate. Shipping improves strongly, but
TRACE p95 remains higher (+52.501 ms), audit tail +119.031 ms and write tail
+184.999 ms; group tail roughly unchanged. Same scheduled reader/index requests
can be compared in phase intersections descriptively: 386 were in writer overlap
in both runs, 310 postwriter in both, and 504 baseline-postwriter were candidate-
overlap. These subsets are not randomized or time-equivalent; candidate postwriter
stage is only ~8.737 s and the baseline postwriter stage ~63.778 s. Controls
complete under different load/scheduling, and audit response sizes depend on
observed prefix. Below are identical-index intersections (audit result prefix can
vary; stable business results match):

| Shape | Writer-overlap in both n; base→candidate p50/p95 ms | Postwriter in both n; base→candidate p50/p95 ms |
|---|---|---|
| Trace |153; 26.041/109.146→9.963/26.116|124; 27.077/61.436→49.704/125.084|
| Shipping |78; 973.839/2,855.773→10.445/34.024|61; 1,051.546/2,032.643→59.669/135.585|
| Range |58; 59.795/387.418→39.163/121.619|45; 40.933/291.496→81.662/445.760|
| Group |58; 93.014/289.270→51.819/129.203|48; 36.739/225.703→128.811/429.500|
| Audit |39; 36.221/106.464→11.714/32.322|32; 31.394/73.278→72.899/634.486|

Decision: accept only the narrowly gated seeding path based on deterministic
scan-count reduction, exact RDF/receipt/reopen/cancellation/touched-CRC evidence,
repeated targeted massive reductions and substantial overall synthetic workload
benefit. Most original small point/group control regressions do not repeat,
but TRACE/mandatory and distinct-workload postwriter/audit/write tails remain
explicit cautions. No assertion of universal non-regression or an attributable
cross-run SLA. Do not extrapolate the synthetic mixed-run speedups to new data
or actual application deployment; real representative corpus, realistic
concurrency/maintenance and owner acceptance thresholds remain separate gates.

## Preserved setup failures and reproduction

The first direct compile omitted the Makefile-specific `-Isrc`, exited1 before
object generation; corrected to the generated make compile/link command. The
first focused Jena reference stopped at literal canonicalization described
above; native exact lexical oracle was unchanged. The first paired profile
preflight exited1 before creating any fixture (missing `shutil` import). The
first ABBA preflight built/verified the exact seed and schedule but both native
workers refused a managed flag in the wrong option position: `unexpected or
duplicate query option --scope-default-reads`. No measured or warm samples
existed. Commands corrected to stock worker flag order and a distinct private
fixture was rebuilt with identical frozen source, sample schedule/guard. All
observed failures/successes retain actual raw records, not replacement samples.
The [compressed evidence archive](p3-named-optional-seed-evidence.tar.gz)
contains raw build/test logs, all focused/Jena profile records, both preflight
errors and verified paired-profile/timing records, higher-sample control records,
full fixed candidate workload, source patch and per-object hash manifest, plus
worker logs.

Run from a source checkout containing this test and the prior diagnostic/model,
with verified baseline and candidate binaries and the earlier raw successful
profile reference. First run `tests/named_optional_seed.py` (optional `--jena-bin`
with existing verified archive), native engine regression and `--timing`-free
paired profile; after correctness pass the fixed timing invocation:

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_named_optional_seed.py \
  /path/to/baseline /path/to/candidate \
  --reference /path/to/p3-business-named-optional-diagnostic.jsonl.gz \
  --scratch /private/scratch --output /private/new-timing.jsonl \
  --logs /private/new-logs --timing --samples 20 --warmup 2
```
