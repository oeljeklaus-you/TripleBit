# Fixed numeric window diagnostic on the fictional application workload

Current published source `97f8c96c20771183915e1f263d4fa37d00404d36`, native
SHA-256 `7ba39ceb1af1ebe87e4948347092bf3faa17e24fcbd9ebf74fb4938d16b34f19`.
This is an actual execution-count diagnosis, not a candidate optimization,
latency benchmark, official workload or production claim. The relevant
[fixed synthetic workload](p3-fictional-business-workload.md) and
[accepted named OPTIONAL optimization](p3-named-optional-seed.md) leave
supplier-scoped range and group queries among the slowest stable mandatory
patterns, with unchanged-path native medians roughly 55–62 ms in 100-sample
controls. The question is whether constant numeric FILTER windows currently
reject only after constructing complete BGP solutions.

In `src/query/algebra.cpp::Evaluator::disk_group`, existing `compile_range`
recognizes a strictly bounded **variable-relative** integer window such as
`?value > (?center - n) && ?value < (?center + n)`; the original synthetic
range query has `?qty >= 20 && ?qty < 100 && ?due >= low && ?due < low+60`,
and group has `?qty >= 25 && ?qty < 75`. Both are pure mandatory BGPs of
three triples and constant numeric bounds, not the earlier variable-relative
range optimization. A separate narrow guard might reject provably outside
integer windows after binding one value, before materializing full bindings
or probing another endpoint, without changing the final filter. We first
measure actual current execution work rather than assume such a change helps.

## Exact method

[Source diagnostic](../../tests/business_constant_range_diagnostic.py) regenerates
same fictional 4,096 orders/16,381 lines and 158,625 RDF seed; source bytes SHA-256
`b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`,
reopened sorted RDF SHA-256 `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`.
Use the exact existing fixed control supplier0/low183 for range and supplier0
for group, plus the first distinct original-schedule hot (0–3), cold (4–127)
and missing (129) supplier parameters by reader/index, not timing rank.
For each of eight anchors, profile the exact original FILTER query and a
separate no-filter diagnostic query with its own independent ordered SQL
oracle. Range preserves `ORDER BY ?due ?line LIMIT 40`; group preserves
COUNT/SUM and `ORDER BY DESC(?total) ?dest`. No-filter is a **different query**,
not a candidate timing comparison. Independent SQLite counts also give pre-
filter supplier cardinality, quantity-window passes, due-window passes and
intersection; then pinned local Jena TDB2 5.4.0 independently verifies full
ordered RDF result bags. Existing Jena archive and extracted bin scripts/JARs
verified byte-for-byte SHA-256 `290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84`.
No external download or actual customer data. All 16 Jena references exact;
all 16 native profile output bags exact including lexical values, datatype,
language, multiplicity and full ordered row sequence. Original seed and pinned
HEAD unchanged; exit0; private fixture cleaned.

Linux CPU affinity 4–7, no overlapping heavy workloads, bounded native CLI
128 MiB address space/8 MiB managed graph workspace, one worker, 10s native
query timeout, originally frozen managed checkpoint, exact version pin.
Jena separate untimed JVM 256 MiB heap and 512 MiB sampled process-tree RSS
stop, actual peak sampled332,333,056 bytes. Overall 240s guard, initially ≥2GiB
free and private fixture cap1.25GiB; observed private logical bytes peak
301,635,088; no failures. CLI process elapsed, dataset open, parse, query
phase times retained separately. One profile per case, not repeatable p50/p95
or a pure timing contrast.

## Fixed anchors and independent expected cardinalities

|Shape|Anchor label|Original lane/index|Supplier|Due lower|Supplier rows|Quantity passes|Due passes|Both / final filter passes|
|---|---|---|---:|---:|---:|---:|---:|---:|
|range|fixed_control|fixed|0|183|1,802|963|343|198|
|range|hot|0/3|1|271|1,779|909|340|168|
|range|cold|0/8|65|236|62|32|12|5|
|range|missing|0/63|129|66|0|0|0|0|
|group|fixed_control|fixed|0|n/a|1,802|593|n/a|593|
|group|hot|0/5|1|n/a|1,779|581|n/a|581|
|group|cold|0/12|83|n/a|69|25|n/a|25|
|group|missing|0/98|129|n/a|0|0|n/a|0|

## Actual executed profile counters and same-frame phases

The following actual BGP rows, scan opens, scan rows and decoded bytes are
**identical for the filtered and filterless versions of each of the eight
anchors** (raw counters preserved for both). Filtering only changes the
surviving rows passed to sorting or aggregation; it does not avoid this BGP work.

|Shape|Anchor|BGP rows both modes|Scan opens|Scan rows|Decoded bytes|Filter eval/pass (filtered)|Filtered sort/aggregate input|Filterless sort/aggregate input|Filtered result rows|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|range|fixed_control|1,802|3,605|5,406|554,618|1,802/198|198|1,802|40|
|range|hot|1,779|3,559|5,337|539,525|1,779/168|168|1,779|40|
|range|cold|62|125|186|19,615|62/5|5|62|5|
|range|missing|0|0|0|0|0/0|0|0|0|
|group|fixed_control|1,802|3,605|5,406|545,565|1,802/593|593|1,802|12|
|group|hot|1,779|3,559|5,337|530,428|1,779/581|581|1,779|12|
|group|cold|69|139|207|21,643|69/25|25|69|11|
|group|missing|0|0|0|0|0/0|0|0|0|

|Shape|Anchor|Variant|Dataset open ms|Parse ms|Query elapsed ms|JOIN phase ms|FILTER phase ms|Sort or group phase ms|CLI wall ms|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
|range|fixed_control|filtered|1.500|0.334|127.155|112.054|10.891|1.298|167.638|
|range|fixed_control|filterless|1.668|0.077|44.874|42.727|0.000|1.814|60.090|
|range|hot|filtered|0.601|0.088|53.902|45.815|6.919|0.756|66.452|
|range|hot|filterless|0.230|0.065|47.746|44.273|0.000|2.730|56.051|
|range|cold|filtered|0.353|0.084|4.000|3.554|0.378|0.018|15.635|
|range|cold|filterless|0.462|0.066|2.755|2.466|0.000|0.164|10.294|
|range|missing|filtered|0.346|0.080|0.114|0.100|0.000|0.001|16.426|
|range|missing|filterless|0.802|0.074|0.080|0.068|0.000|0.001|13.442|
|group|fixed_control|filtered|1.042|0.222|50.972|43.958|4.325|2.184|64.702|
|group|fixed_control|filterless|0.448|0.074|35.012|30.934|0.000|3.600|43.015|
|group|hot|filtered|0.326|0.078|41.015|36.860|2.675|1.050|48.711|
|group|hot|filterless|0.277|0.075|42.716|36.409|0.000|5.782|55.469|
|group|cold|filtered|0.493|0.085|2.931|2.550|0.098|0.078|10.601|
|group|cold|filterless|1.128|0.087|3.231|2.927|0.000|0.133|15.132|
|group|missing|filtered|0.457|0.086|0.093|0.067|0.000|0.001|17.625|
|group|missing|filterless|0.330|0.103|0.094|0.069|0.000|0.001|10.876|

For hot supplier0 range, 1,802 full bindings and 5,406 scanned rows are created,
then only 198 pass (89.0% reject); for hot supplier1, 1,779→168 (90.6% reject).
Group supplier0 passes 593 of 1,802 (67.1% reject), supplier1 581 of 1,779.
In actual hot filtered profiles JOIN 45.815–112.054 ms for range and 36.860–43.958
ms for group dominates FILTER itself (6.919–10.891 and 2.675–4.325 ms), sort/group
smaller. No-filter query time is not used as speedup or as an upper bound. Because
known integer constants can be checked as soon as bound, many full lexical row
materializations could be avoided; avoiding a downstream probe depends on actual
unchanged join order. Group may only avoid the final materialization if quantity
is bound last. No estimate of actual candidate timing from these profiles alone.

## Narrow follow-up design

A conservative candidate can use existing indexed `JoinGuard` for deterministic
constant integer conjunction bounds in one mandatory disk BGP; keep existing
relative-range guard and join ordering. Only provably supported checked
`xsd:integer` lexical values/int32 constants and comparisons; leave other term
kinds, malformed/large/derived integer, float/decimal, unbound, expression,
OR/NOT, anonymous, OPTIONAL, correlation or unsupported cases to the existing
final filter. Final original FILTER must still evaluate all surviving rows;
no reinterpretation of numeric semantics, no skipped validation of touched
records, no claim of index-range seek or a new stored index. Verify exact result
bags, order, grouping/aggregation, equality boundaries, malformed/overflow and
noninteger fallback, cancellation and touched-record integrity before paired
same-host timing. Gate candidate on actual count reduction and retention of
selective and unchanged controls; no product change made by this diagnostic.

## Reproduce / evidence

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/business_constant_range_diagnostic.py \
  /path/to/triplebit --jena-bin /path/to/verified/apache-jena-5.4.0/bin \
  --scratch /private/scratch --output /private/new.jsonl --logs /private/new-logs
```

[Complete raw anchors, SQL counts, exact Jena references/manifest, native profile
records and guards](p3-business-constant-range-diagnostic.jsonl.gz),
[terminal exit](p3-business-constant-range-diagnostic.log).
