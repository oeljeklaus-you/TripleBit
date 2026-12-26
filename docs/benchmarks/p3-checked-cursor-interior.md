# Checked immutable disk cursor interior probes — bounded synthetic contrast

Base public v0.14.0 commit `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60`.
This experiment concerns ordinary repeated fixed-predicate, one-bound-endpoint
disk cursor probes only. No new cache, file format, graph-wide validation or
SPARQL planner change. It does not establish a production or all-query SLA.

## Hypothesis and qualification

The frozen fictional 4,096-order/158,625-triple seed from the earlier business
range study reuses ordinary decoded chunks within an immutable graph. An
instrumented baseline counts eligible strict interior keys without changing the
probe. Existing CRC/order-checked block bounds cannot overlap other chunks for a
strictly interior key; exact predicate bucket, orientation, same-graph cursor
reuse and no live overlay are required. Missing/both-bound/endpoint/variable
predicate probes fall back to the original path. The native fixture tests both
orientations, repeated chunk-boundary keys, missing targets, multi-valued bags,
ORDER/LIMIT/OFFSET, ASK, stop-token cancellation, touched CRC failures, untouched
distant payload scoping, old pinned immutable views, WAL and checkpoint reopen.
Identical baseline and candidate fixture passes; earlier fixture oracle failure
rendered IRI brackets instead of lexical URI value, corrected before timing.

All three binaries matched independent SQL or explicit control oracles for 14
predeclared shapes; range/group anchors also match previously recorded exact
Jena signatures. All scan opens/rows, BGP rows, disk reads/hits and decoded
bytes match between product arms in all 14 profiles. In hot range 2,656 of
2,689 ordinary fixed probes (98.8%) and in hot group 3,526 of 3,559 (99.1%)
have a strict cached interior. The candidate avoids two descriptor lower-bound
function calls per eligible probe (5,312/7,052 respectively), not that many row
reads. Both hot cases have 34 actual decoded block reads.

## Method

Same host, GCC 14.2 C++20 -O2; exact baseline core/CLI objects obtained from
8ca90fc, with identical src/include at base 4b7f88d. Candidate changes only scan
object, identical compile flags and link objects. Diagnostic changes only the
baseline scan object, see instrumentation patch. Hashes and full raw samples
are in the compressed JSONL. Native persistent framed Q and managed
authenticated loopback HTTP measured separately on CPUs 4–7, 8 MiB graph
workspace, 512 MiB process AS and sampled pair RSS guards, MALLOC_ARENA_MAX=2.
50 samples per arm, 2 warmups, 14 shapes, two reversed startup orders and
alternating serial request order for each transport. All 5,600 measured and
224 warm requests matched complete bags/order, including response signatures.
All catalog files and the source hash stayed byte-identical. No actual user data
or concurrent writes; no claim on throughput. Sampled aggregate pair RSS peak:
native 12,001,280 B; HTTP including child processes 83,091,456 B. Scratch peak
98,763,384 B; free minimum 5,103,984,640 B. These are paired fixture guard
observations, not independent measurements of memory improvement.

## Full observed latency (ms)

P50 median and P95 nearest rank per 50-sample cell. Negative percentage is
faster. Both reversal arms are shown rather than averaging away adverse results.

|Transport / shape|A P50 baseline→candidate|A P95 baseline→candidate|B P50 baseline→candidate|B P95 baseline→candidate|
|---|---:|---:|---:|---:|
|native / range/fixed_control|40.459→31.451 (-22.3%)|83.754→63.293 (-24.4%)|41.302→29.895 (-27.6%)|76.287→44.529 (-41.6%)|
|native / range/filterless|55.239→39.403 (-28.7%)|102.700→96.232 (-6.3%)|50.445→35.248 (-30.1%)|86.405→57.815 (-33.1%)|
|native / range/hot|41.981→33.209 (-20.9%)|64.505→57.001 (-11.6%)|38.446→28.136 (-26.8%)|67.499→65.549 (-2.9%)|
|native / range/cold|3.297→3.619 (+9.8%)|8.647→6.941 (-19.7%)|3.220→3.458 (+7.4%)|6.005→7.705 (+28.3%)|
|native / range/missing|0.695→0.659 (-5.1%)|2.339→2.641 (+12.9%)|0.685→0.645 (-5.8%)|3.397→2.074 (-38.9%)|
|native / group/fixed_control|44.916→35.321 (-21.4%)|88.491→54.180 (-38.8%)|46.081→33.103 (-28.2%)|78.355→56.542 (-27.8%)|
|native / group/filterless|51.725→42.594 (-17.7%)|132.223→71.082 (-46.2%)|50.898→38.879 (-23.6%)|81.416→48.484 (-40.4%)|
|native / group/hot|45.483→34.813 (-23.5%)|78.666→64.170 (-18.4%)|42.964→30.292 (-29.5%)|68.665→52.146 (-24.1%)|
|native / group/cold|4.344→3.972 (-8.6%)|9.156→7.541 (-17.6%)|4.146→3.346 (-19.3%)|7.799→8.733 (+12.0%)|
|native / group/missing|0.721→0.717 (-0.5%)|2.479→3.104 (+25.2%)|0.772→0.647 (-16.2%)|3.410→2.660 (-22.0%)|
|native / trace|2.740→2.707 (-1.2%)|7.723→6.760 (-12.5%)|2.830→2.361 (-16.6%)|6.599→6.605 (+0.1%)|
|native / audit|0.703→0.630 (-10.4%)|3.454→1.914 (-44.6%)|0.640→0.695 (+8.6%)|1.977→2.320 (+17.4%)|
|native / point|0.812→0.627 (-22.7%)|3.986→2.896 (-27.4%)|0.519→0.477 (-8.0%)|2.538→3.534 (+39.2%)|
|native / relative_window_control|48.258→30.967 (-35.8%)|69.823→61.511 (-11.9%)|45.205→29.917 (-33.8%)|68.450→50.109 (-26.8%)|
|http / range/fixed_control|35.804→28.859 (-19.4%)|56.875→48.708 (-14.4%)|46.758→36.230 (-22.5%)|65.801→69.888 (+6.2%)|
|http / range/filterless|42.194→33.682 (-20.2%)|66.966→60.239 (-10.0%)|56.041→42.135 (-24.8%)|75.047→73.808 (-1.7%)|
|http / range/hot|34.800→28.328 (-18.6%)|57.920→61.887 (+6.9%)|43.888→34.856 (-20.6%)|79.396→64.769 (-18.4%)|
|http / range/cold|5.079→5.264 (+3.6%)|10.484→10.798 (+3.0%)|6.291→6.202 (-1.4%)|16.750→11.975 (-28.5%)|
|http / range/missing|2.278→2.240 (-1.6%)|9.217→5.774 (-37.4%)|3.443→3.400 (-1.3%)|8.546→8.376 (-2.0%)|
|http / group/fixed_control|40.100→31.267 (-22.0%)|88.143→48.815 (-44.6%)|48.236→38.428 (-20.3%)|89.814→56.913 (-36.6%)|
|http / group/filterless|46.151→34.001 (-26.3%)|66.933→51.777 (-22.6%)|54.750→42.569 (-22.2%)|105.066→76.074 (-27.6%)|
|http / group/hot|38.914→29.593 (-24.0%)|59.822→46.041 (-23.0%)|47.002→36.750 (-21.8%)|77.575→77.553 (-0.0%)|
|http / group/cold|5.530→5.250 (-5.1%)|12.882→10.314 (-19.9%)|7.886→6.906 (-12.4%)|15.604→12.551 (-19.6%)|
|http / group/missing|2.213→2.388 (+7.9%)|6.079→5.889 (-3.1%)|2.984→3.002 (+0.6%)|8.531→9.467 (+11.0%)|
|http / trace|4.156→4.002 (-3.7%)|12.371→8.768 (-29.1%)|5.933→6.777 (+14.2%)|16.210→13.661 (-15.7%)|
|http / audit|2.653→2.398 (-9.6%)|11.934→7.975 (-33.2%)|3.418→3.738 (+9.3%)|7.519→7.235 (-3.8%)|
|http / point|2.468→2.365 (-4.2%)|8.156→6.496 (-20.4%)|3.728→3.864 (+3.7%)|7.411→8.562 (+15.5%)|
|http / relative_window_control|41.989→29.831 (-29.0%)|68.373→63.615 (-7.0%)|47.157→34.441 (-27.0%)|69.045→54.037 (-21.7%)|

## Interpretation / remaining limits

Dense repeated range/group probes have repeatable P50 gains across both
transports/orders; hot group native P95 improves 18.4% and 24.1%, hot range
native 11.6% and 2.9%. HTTP P95 is mixed: hot range +6.9%/−18.4% and hot
group −23.0%/approximately flat. Cold range native P50 regresses +9.8%/+7.4%
(roughly 0.32/0.24 ms); its P95 is mixed, as are many short controls. Group
cold, point, trace, audit and missing paths do not establish general P95
improvement. The fixed-control, filterless and variable-relative control
queries can also use the same storage path; their gains do not demonstrate
new filter optimization. Keep the actual scope and adverse observations.

No production data, mixed concurrent write, large-dataset or external engine
comparison in this contrast. Current full integrated native/hosted test results
must be qualified independently before claiming shipment.

Subsequent exact isolated complete `make -j2 BUILD=build-exact test` at
`2d7cb98` passed (exit 0). Full log and exact hashes included in the gate
files. This is local Linux verification, not integrated-main or hosted CI.

Integrated local source `99a993873a21747a8af0863b344ad158c5ce2883`
(tree `db982092d1d3e1f02e63c3a006bdce7aebc9fcf6`) also passed
`make -j2 BUILD=build-exact all test` (exit 0) and all 20 focused HAVING
EXISTS cases on eager/disk native readers and Jena TDB2 5.4.0 (exit 0).
Integrated CLI SHA-256 `4194049aebe4ca42c89b22ceb2d9e2c9c2a69a746f79090cdd9b94464dd9467e`;
full gate log SHA-256 `740ac3448d71788651df36411eb1b09ddab85566c8da5297f69260c3937fd4d1`;
focused oracle log SHA-256 `1c24752d704373ddeb3bceac91ecc3d2b6a2f81dfb9c1e7d727581ef0f7cc00d`.
This qualification covers the integrated native source, not a hosted CI
result or a new performance measurement.
