# Root-cause diagnostic: named GRAPH inside OPTIONAL

Source `3c17d2d8947218ba79b3313ce50b2def029125f0`, native SHA-256
`bcfe3a08e723784ebfd2d941129ab19f5d3b1cf409addbdf7c4facf32be6631f`.
This is a diagnostic of the [fictional business-shaped workload](p3-fictional-business-workload.md),
not a product optimization, HTTP latency comparison, real workload or new SLA.
That fixed mix observed 240 shipping OPTIONAL reads return at most ten rows,
median 1,070.164 ms and p95 2,775.490 ms, accounting for all 60 slowest of
1,200 reads. The diagnostic uses the unchanged product and exact same generated
4,096-order seed, not a newly chosen faster fixture.

## Hypothesis and method

In `src/query/algebra.cpp`, `Evaluator::walk` passes a left row into a flat
OPTIONAL BGP, a narrowly gated UNION, or a transparent subquery wrapper. It
otherwise starts the OPTIONAL right-hand group with an empty binding. A sole
constant GRAPH wrapper, even if it contains a nonempty plain unfiltered BGP,
is not covered. The GRAPH operator already restricts a plain named-graph BGP
using compatible shared outer bindings **when the incoming binding is nonempty**.
The hypothesis is that the empty OPTIONAL seed forces repeated independent
right-side enumeration of the 13,107 shipping rows, rejecting incompatible
bindings after evaluation. This is distinct from the earlier
[flat named OPTIONAL scope optimization](p2-flat-optional-scope.md), which
changed graph opening scope but did not change evaluator behavior.

The [diagnostic source](../../tests/business_named_optional_diagnostic.py)
rebuilds the same deterministic synthetic model and bounded graph import/checkpoint.
Exact 158,625 initial triples, source SHA-256
`b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`,
reopened sorted native export SHA-256
`f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`.
The smallest distinct anchor satisfying each predeclared structural class
is taken from the fixed original shipping query parameter schedule, not by
ranking prior observed latency:

| Class | Order anchor | Number of shipments per line |
|---|---:|---|
| Missing order |4097|none (zero lines)|
| One line, no shipment |7|0|
| One line, single shipment |0|1|
| One line, split shipment |14|2|
| Four lines, mixed |570|1,0,0,1|
| Seven lines, mixed/split |13|0,1,1,2,2,1,1|

For each case run the *original* named OPTIONAL shipping query, the identical
left BGP with mandatory named GRAPH (same positive solutions, naturally no
unbound fallback rows), an explicit `VALUES ?line` right-hand named GRAPH
control when there are input lines, and original TRACE control. All 23 cases
independently checked against the same SQLite model and Apache Jena TDB2 5.4.0
before native profile. The existing local Jena archive SHA-256
`290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84`
and exact unpacked scripts/JARs were verified byte-for-byte (manifest retained).
No external downloads. Jena loads the same N-Quads; the unused empty audit graph
need not be represented by N-Quads in Jena. Neither reference computation nor
Jena startup is a timed competitor. Every native `dataset-profile` emits actual
result rows; convert the existing TSV output to typed RDF bindings and verify the
full result bag including lexical forms, multiplicity, language and unbound cells.

Linux CPUs 4–7 only, no overlapping heavy workloads, managed immutable disk
view (8 MiB graph workspace, pinned dataset version), 128 MiB native CLI address
space, 10 s native query timeout, 240 s whole-run guard, ≥2 GiB free initially,
1.25 GiB private fixture maximum. Jena is a separate untimed JVM at 256 MiB heap
and sampled 512 MiB process-tree RSS guard, not under the native CLI address-space
limit. Maximum sampled Jena process-tree RSS 333,934,592 bytes, private logical
files peak 301,572,009 bytes. One profiled execution per case, never an ABBA or
quantile benchmark. Native profile query, dataset open/parse, and full subprocess
wall measured separately in the same run. Profile counters represent actual
operations; `graph_operator_details=unavailable` explicitly reported by the
profiler, not replaced with invented per-operator counters.

## Preserve preflight failure

The initial harness incorrectly called `export("seed",...)` against the generated
`seed.nq` input path. The bounded native export had already produced the correct
158,625 sorted rows/SHA; its temporary raw-file cleanup removed the harness input
file before `sort` could read it. Initial run exited 1 at local `sort ... seed.nq:
No such file or directory`; no Jena oracle or native query profile executed.
This was a diagnostic fixture path collision, not a product data loss, query
failure or measured sample. Preserve the [initial raw record](p3-business-named-optional-diagnostic-initial.jsonl.gz),
[initial harness](p3-business-named-optional-diagnostic-initial-harness.py.gz)
and [terminal output](p3-business-named-optional-diagnostic-initial.log).
Correct only the export label to `initial` and run a fresh distinct private
deterministic fixture with the exact same frozen expectation and guards. The
corrected run exited 0; all 23 SQLite/Jena/native profile result bags matched,
source and pinned HEAD unchanged; private fixture cleaned. No earlier sample is
replaced because none existed.

## Actual measured profile

| Anchor | Shape | Result rows | BGP rows | Scan opens | Scan rows | Decoded bytes | Query elapsed ms | CLI wall ms |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
|4097|OPTIONAL|0|0|0|0|0|0.625|89.53|
|7|OPTIONAL|1|13,108|13,111|26,217|1,892,452|445.998|489.98|
|7|mandatory|0|1|3|3|307|4.604|41.71|
|7|VALUES|0|0|0|0|0|0.354|18.53|
|0|OPTIONAL|1|13,108|13,111|26,217|1,892,259|184.153|198.88|
|0|mandatory|1|2|5|5|170|0.611|14.76|
|0|VALUES|1|1|2|2|56|0.205|32.82|
|14|OPTIONAL|2|13,108|13,111|26,217|1,892,403|151.801|161.41|
|14|mandatory|2|3|6|7|545|0.382|6.90|
|14|VALUES|2|2|3|4|287|0.617|8.32|
|570|OPTIONAL|4|52,432|52,441|104,868|7,569,578|751.025|763.53|
|570|mandatory|2|6|13|16|1,411|0.690|12.08|
|570|VALUES|2|2|4|4|413|0.867|12.30|
|13|OPTIONAL|9|91,756|91,771|183,519|13,246,600|1,156.341|1,173.79|
|13|mandatory|8|15|29|37|2,907|1.898|10.38|
|13|VALUES|8|8|14|16|1,322|0.930|11.38|

All TRACE controls exact with 0–14 BGP rows; missing mandatory query also zero
BGP rows. Profile data establish **BGP rows = outer line count × (13,107 + 1)**
in the original OPTIONAL query. It enumerates the entire shipping relation
again for every left line even when zero/one/two shipments are compatible.
This is a directly observed execution-count relationship, not a hypothetical
performance inference. The corresponding mandatory GRAPH and VALUES controls
already perform bounded compatible probes. For example, seven lines produce
91,756 BGP rows versus 15 for the mandatory graph; OPTIONAL matches 8 and
fallback 1, exact 9 rows. Its native profile query time was 1.156 seconds,
JOIN phase 1.014 seconds, open 0.293 ms, parse 0.087 ms; the dominant observed
work is the repeated join enumeration, not HTTP, worker startup or catalog open.
Do not present the mandatory control latency ratio as a candidate speedup:
mandatory is a different algebra operator and omits unmatched fallback rows.

## Narrow follow-up decision

This evidence warrants a separate controlled candidate: pass the left row through
an OPTIONAL right wrapper with exactly one **constant** named GRAPH whose body
is a nonempty, plain, unfiltered BGP, on bounded disk views without anonymous
variables, paths, correlations, nested algebra or other filters. Reuse the existing
GRAPH shared-binding restriction and preserve ordinary `compatible`, matched
and fallback semantics. No change proposed for variable graph names, more general
OPTIONAL patterns, eager views or planner/storage/cache behavior. Exact bag tests
must include duplicates, unbound and mixed 0/1/2 results, named graph isolation,
blank scope, missing graph, filters/path/nested/variable-graph exclusions, cancellation
and touched-record validation as appropriate. Only then paired same-source and
same-host latency/scan-count evidence on the original workload, not a claim from
these baseline profiles. **No production code changed in this diagnostic.**

## Rerun / retained artifacts

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/business_named_optional_diagnostic.py \
  /path/to/triplebit --jena-bin /path/to/verified/apache-jena-5.4.0/bin \
  --scratch /private/scratch --output /private/new.jsonl --logs /private/new-logs
```

[Corrected complete raw records, including per-case profile and verified Jena manifest](p3-business-named-optional-diagnostic.jsonl.gz),
[corrected terminal output/exit](p3-business-named-optional-diagnostic.log).
