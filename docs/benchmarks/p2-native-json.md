# Opportunistic native SELECT JSON response (experimental)

Source `905bb4e71ccbbd04d9a0a853791ca17dc97b40e3`, 2026-12-25
UTC+08. [Warm HTTP stages](p2-http-phase-diagnostic.md) show Python
JSON conversion alone accounted for roughly 57–63% of observed
category-pair wire time. The [Python cache experiment](p2-json-binding-cache.md)
did not meet the paired tail-latency gate. This experiment attempts a
narrow native conversion while **keeping the existing exact raw result**,
not replacing RDF parsing or rerunning queries.

## Contract

An internal J frame (same framing as Q) executes the existing native
parse, pin, deadline and query/profile/TSV generation path. Raw result
cap remains 16 MiB. The completed immutable TSV is still available.
After the existing query deadline boundary, opportunistically convert
only a logical raw result of 16 KiB–1 MiB, printable ASCII excluding
backslashes, simple distinct variable names (at most 64), exact row
arity and conservative URI, bnode, literal, datatype and lang-tag
syntax. Values are lexical, not cast or normalized: an ill-typed
integer surface form is preserved exactly. Native output has the
original JSON member order and bytes. Additional logical encoded
storage is capped at 2 MiB; a single reserve avoids progressive copy
growth. The original TSV stays available until conversion succeeds.
If unsupported lexical, malformed header/row, non-ASCII, escaping,
size/column limit or allocation refusal occurs, send the **original
TSV bytes**, with the original media; the existing Python encoder
handles the exact fallback. There is no re-execution or second pin,
no direct partial JSON frame, and no full RDF lexical parser copied
into the CLI.

Only an explicit single JSON media type (no other ranges/parameters),
standalone read-only unscoped unauthenticated endpoint and no explicit
client query ID selects J. All other paths retain Q/D/etc. Standalone
ASK/graph J replies retain the original media and original HTTP
negotiation. An exact read-only capability command precedes use; old
CLI or replaced executable falls back to Q. Base endpoint subclasses
retain their existing execute signature. Implicit query UUID remains
registered and cancellable, with the same CancellableRead worker
attachment; native conversion is accounted as worker activity before
the reply. The explicit query ID path uses Q unchanged.

Both native and Python retain the 16 MiB existing response caps.
No native CLI/HTTP route exposed to public users is changed. The
internal capability probe checks a known local executable and touches
no snapshot. No extra engine workers or query concurrency.

## Correctness

- Fresh CLI TU compiled with the exact baseline core object/link set.
  Base SHA256
  `6bbb4736898a4e44094f225f06d7c7ae8174cfff7934a0560a41ff558e4e94e3`;
  candidate CLI SHA256
  `23a5bd0ac350dcf4cb13ba87e4e0fa66d6aeb0bddcf42a074c94b719d1b16c05`.
- Test-only [ASCII driver](../../tests/native_json_ascii_driver.cpp)
  and [byte parity fixture](../../tests/native_json_ascii.py): exit0,
  exact Python output even typed/ill-typed terms/blank/unbound/language,
  malformed and uncertain forms, duplicate/overwide header,
  raw/encoded caps, exact floor and missing newline fallback.
- [Native/HTTP fixture](../../tests/native_json_protocol.py): actual
  persistent mixed Q/J, exact Q TSV→existing Python JSON bytes and
  unchanged workspace/spill, actual Unicode/escape, too-small and
  too-large TSV fallback, graph/ASK; raw beyond existing 16 MiB
  returns complete error with Q and J then a following Q succeeds.
  Both old and replaced CLI use Q, as do alternate negotiation,
  explicit query ID, authenticated, writable, managed/scoped.
  Existing native format byte parity and cancellation checked.
  Initial HTTP fixture caught the server's preexisting generated UUID
  for unlabelled reads; corrected gate distinguishes absence of an
  explicit header without deleting the generated ID. Final separate
  actual anonymous J request is listed, cancelled (409), removed,
  and followed by valid SELECT. Final fixture exit0.
- 4,608 triple smoke: 64 exact calls including warm/count.
- [Paired runner](../../tests/benchmark_native_json.py): 2,800
  measured, 2,984 with pre/post counts and warm calls; every request
  raw HTTP JSON bytes equal, independent arithmetic result bags equal,
  immutable source and snapshot SHA before/after exact. Baseline and
  candidate use same core objects and Python tree manifest differs
  only in server.py. One worker, 64 MiB native workspace, 30s timeout,
  one serial client on loopback with fresh HTTP connections; CPU 4–7,
  no concurrent heavy lane work during timing. Two scales, two reversed
  startup/alternating request orders, 50 samples per arm/shape/order,
  nearest-rank p95, median p50. Wire includes request and full response
  read, excludes client decoder. Actual source hashes are in raw setup.

In the previous attribution fixture the category TSVs are 78,568 and
268,705 bytes; numeric item-42 is 11,120 and 37,917 bytes; point 56,
properties 129, three-hop 88 and group count 4,867 bytes. The gate
therefore converts broad category and million numeric, and not
selective controls. Distinct-label category is a second broad control
with entirely unique string values rather than repeated numeric terms.
No improvement claim for selective or unhandled results.

## Full initial paired observations
|Triples|Order|Query|Baseline p50/p95 ms|Candidate p50/p95 ms|p50 / p95 decrease|Response bytes|
|---:|---:|---|---:|---:|---:|---:|
|294,912|0|point|5.187/22.154|4.582/25.510|+11.7% / -15.2%|148|
|294,912|0|properties|5.041/20.984|4.545/23.403|+9.8% / -11.5%|317|
|294,912|0|three_hop|5.035/19.022|4.566/13.526|+9.3% / +28.9%|213|
|294,912|0|numeric_42|21.853/45.558|19.519/48.614|+10.7% / -6.7%|22,554|
|294,912|0|category_pair|39.670/125.877|20.528/51.280|+48.3% / +59.3%|150,294|
|294,912|0|unique_label|38.630/97.391|16.255/61.218|+57.9% / +37.1%|106,208|
|294,912|0|group_count|15.295/86.630|14.217/33.525|+7.0% / +61.3%|9,841|
|294,912|1|point|2.469/6.543|2.407/7.135|+2.5% / -9.0%|148|
|294,912|1|properties|2.557/7.779|2.643/7.490|-3.4% / +3.7%|317|
|294,912|1|three_hop|2.517/6.819|2.649/6.371|-5.2% / +6.6%|213|
|294,912|1|numeric_42|11.722/24.695|12.044/38.717|-2.8% / -56.8%|22,554|
|294,912|1|category_pair|24.897/49.926|12.267/27.872|+50.7% / +44.2%|150,294|
|294,912|1|unique_label|22.605/42.136|9.574/17.600|+57.6% / +58.2%|106,208|
|294,912|1|group_count|8.667/18.366|8.343/12.797|+3.7% / +30.3%|9,841|
|999,999|0|point|2.925/17.552|3.374/13.025|-15.3% / +25.8%|148|
|999,999|0|properties|3.258/12.313|3.027/13.818|+7.1% / -12.2%|317|
|999,999|0|three_hop|3.156/11.776|3.297/13.686|-4.5% / -16.2%|213|
|999,999|0|numeric_42|34.791/56.607|26.751/45.937|+23.1% / +18.8%|76,495|
|999,999|0|category_pair|81.954/228.100|32.222/53.601|+60.7% / +76.5%|511,791|
|999,999|0|unique_label|71.094/111.658|27.899/51.289|+60.8% / +54.1%|364,620|
|999,999|0|group_count|20.862/48.653|20.878/61.832|-0.1% / -27.1%|9,841|
|999,999|1|point|5.575/19.943|6.006/32.567|-7.7% / -63.3%|148|
|999,999|1|properties|7.079/24.728|6.530/25.363|+7.7% / -2.6%|317|
|999,999|1|three_hop|5.680/19.578|5.216/20.420|+8.2% / -4.3%|213|
|999,999|1|numeric_42|53.233/121.865|40.307/167.032|+24.3% / -37.1%|76,495|
|999,999|1|category_pair|115.777/266.488|48.962/105.747|+57.7% / +60.3%|511,791|
|999,999|1|unique_label|105.092/262.993|43.884/95.300|+58.2% / +63.8%|364,620|
|999,999|1|group_count|29.278/64.952|30.566/51.161|-4.4% / +21.2%|9,841|

## High-sample fallback-only controls

Initial broad category and unique-label results have lower p50 and
p95 in all eight shape/scale/order combinations. Category pair p50
decrease 48.3–60.7%, p95 decrease 44.2–76.5%; unique-label p50 decrease
57.6–60.8%, p95 decrease 37.1–63.8%. Numeric42 million p50 also lower,
but its p95 is mixed. Crucially initial selective fallback controls
show inconsistent and occasionally material regressions. Do not
accept solely from broad target measurements.

The final native/HTTP focused fixture additionally counts actual
process starts: 20 alternating broad/small/identified/TSV requests
caused **one** capability probe and **one** persistent worker. No
per-request process spawn.

A separate [high-sample control runner](../../tests/benchmark_native_json_controls.py)
measures three HTTP arms (old CLI/server, candidate forced-Q, candidate
J) and direct Q/J on the same candidate persistent native worker.
The forced-Q arm disables only capability negotiation at startup in
a test-only wrapper; no timing instrumentation or product configuration
switch. The same exact query and immutable dataset are shared.
All direct J replies are TSV under 16 KiB, byte-identical to direct
Q with unchanged workspace/spill. All three HTTP JSON bodies also
match direct TSV→existing Python conversion byte-for-byte and the
independent arithmetic normalized bag. Narrow numeric query replaces
the ±100 filter with ±2 to guarantee a fallback at million scale;
the original numeric42 is additionally included at 294,912 where raw
TSV is below the gate. Balanced cyclic and reversed request order,
reversed startup, one serial client, 100 measured observations per
shape/arm/order/scale and 5 warmups. Direct wire is persistent pipe
header/body, HTTP wire is fresh loopback request/body, both exclude
client decoding. These are distinct paths and not subtracted as
causal estimates. 11,000 measured calls / 11,590 exact including
warm/count all four orders exit0, plus 140-call smoke.

**Control acceptance fails.** Of 22 shape/order/scale controls,
candidate J vs same candidate forced Q p50 lower in 12, p95 lower
in 10. Million point J HTTP vs forced Q reproducibly worsens median
5.368→5.969 and 5.023→5.466 ms (+11.2%/+8.8%) and p95
14.730→25.856 and 14.144→24.250 ms (+75.5%/+71.4%). Small
numeric42 fallback p95 worsens 30.9% and 20.9%. Other control tails
vary. Direct million point J/Q p50 and p95 are actually lower both
orders, which does not support blaming native ASCII converter's
early-size test. These observations do not identify a causal
HTTP dispatch bottleneck; scheduler variance is material even with
other agent workloads deferred, but the repeated endpoint tail
difference is too large to dismiss. Do not ship this version or
claim a general query improvement. Further work would need remove
the extra HTTP hint threading or establish another narrowly scoped
design, then pass the same broad/control gate.

|Triples|Order|Control|Old HTTP p50/p95 ms|Same candidate Q HTTP p50/p95|Candidate J HTTP p50/p95|J vs old median/p95 change|J vs same Q change|Direct Q p50/p95|Direct J p50/p95|Paired J−Q median HTTP / direct ms|Raw TSV bytes|
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|294,912|0|point|7.453/37.695|7.739/40.845|7.388/42.344|+0.9%/-12.3%|+4.5%/-3.7%|1.216/6.981|1.205/6.632|+0.457/-0.013|56|
|294,912|0|properties|9.329/36.289|9.405/43.522|8.344/45.118|+10.6%/-24.3%|+11.3%/-3.7%|1.974/9.771|1.653/12.133|-0.143/+0.109|129|
|294,912|0|three_hop|8.188/31.461|7.446/29.262|7.755/22.583|+5.3%/+28.2%|-4.1%/+22.8%|1.506/11.193|1.166/9.779|+0.253/-0.123|88|
|294,912|0|group_count|17.838/68.974|17.718/48.295|16.436/53.085|+7.9%/+23.0%|+7.2%/-9.9%|8.805/26.318|9.322/36.429|-0.133/-0.162|4,867|
|294,912|0|numeric_narrow|20.864/79.722|19.081/61.717|18.408/58.638|+11.8%/+26.4%|+3.5%/+5.0%|10.339/36.034|10.185/41.959|-1.188/+0.542|242|
|294,912|0|numeric_42|26.568/65.937|26.437/66.855|27.259/87.539|-2.6%/-32.8%|-3.1%/-30.9%|12.148/46.080|13.092/40.494|+0.967/-0.053|11,120|
|294,912|1|point|6.642/18.512|6.404/34.809|6.171/20.446|+7.1%/-10.4%|+3.6%/+41.3%|0.891/4.341|1.087/7.231|+0.055/+0.106|56|
|294,912|1|properties|7.116/22.060|6.948/25.560|7.280/29.331|-2.3%/-33.0%|-4.8%/-14.8%|1.295/7.272|1.733/9.767|+0.023/+0.180|129|
|294,912|1|three_hop|6.920/26.732|6.620/26.278|6.210/26.169|+10.3%/+2.1%|+6.2%/+0.4%|1.290/4.728|1.319/6.764|+0.161/+0.076|88|
|294,912|1|group_count|15.062/44.028|16.190/71.485|16.693/50.532|-10.8%/-14.8%|-3.1%/+29.3%|8.321/23.844|8.231/39.181|+0.381/-0.102|4,867|
|294,912|1|numeric_narrow|16.862/68.963|17.614/59.928|17.013/49.664|-0.9%/+28.0%|+3.4%/+17.1%|9.581/36.224|10.187/28.332|+0.824/+0.517|242|
|294,912|1|numeric_42|23.027/60.662|21.212/58.877|22.879/71.174|+0.6%/-17.3%|-7.9%/-20.9%|12.862/34.037|13.369/52.486|+1.427/+0.747|11,120|
|999,999|0|point|4.861/14.329|5.368/14.730|5.969/25.856|-22.8%/-80.4%|-11.2%/-75.5%|1.044/4.358|0.855/3.666|+1.052/-0.120|56|
|999,999|0|properties|5.478/22.670|5.920/23.387|6.521/27.158|-19.0%/-19.8%|-10.2%/-16.1%|1.361/5.474|1.337/6.027|-0.498/-0.018|129|
|999,999|0|three_hop|5.710/24.730|5.163/24.273|6.359/23.972|-11.4%/+3.1%|-23.2%/+1.2%|1.136/4.313|1.280/4.449|+0.957/+0.002|88|
|999,999|0|group_count|33.662/80.740|30.425/67.466|32.873/94.162|+2.3%/-16.6%|-8.0%/-39.6%|22.473/49.811|23.448/53.347|-0.460/+0.673|4,867|
|999,999|0|numeric_narrow|31.348/77.771|33.193/86.679|30.000/73.811|+4.3%/+5.1%|+9.6%/+14.8%|24.515/56.041|23.993/46.039|-1.967/+0.151|780|
|999,999|1|point|4.755/15.569|5.023/14.144|5.466/24.250|-15.0%/-55.8%|-8.8%/-71.4%|0.938/4.802|0.888/4.546|+0.653/-0.057|56|
|999,999|1|properties|6.237/24.868|6.280/20.459|5.749/17.396|+7.8%/+30.0%|+8.4%/+15.0%|1.439/5.017|1.282/5.532|-0.758/-0.097|129|
|999,999|1|three_hop|6.215/20.069|6.326/23.372|5.535/21.769|+10.9%/-8.5%|+12.5%/+6.9%|1.067/3.980|0.993/4.008|+0.162/-0.066|88|
|999,999|1|group_count|32.590/70.250|30.707/64.328|30.404/65.498|+6.7%/+6.8%|+1.0%/-1.8%|22.739/46.592|24.580/48.075|-0.566/+2.791|4,867|
|999,999|1|numeric_narrow|34.030/78.874|33.080/65.121|32.164/65.484|+5.5%/+17.0%|+2.8%/-0.6%|25.636/65.876|26.711/59.518|+1.179/+0.348|780|

## Artifacts/reproduction

[Initial timing raw records](p2-native-json.jsonl.gz), [initial summary script](p2-native-json-summary.py),
[high-sample controls raw records](p2-native-json-controls.jsonl.gz), [control summary script](p2-native-json-controls-summary.py).
The [candidate patch](p2-native-json.patch.gz) preserves this exact
non-retained source. Use a private checkout of the source revision;
apply candidate patch and compile its CLI TU with the same engine
objects/flags; compile the standalone ASCII helper with C++20. Keep an
unmodified CLI/Python tree of exact baseline. Examples:

```sh
g++ -O2 -std=c++20 tests/native_json_ascii_driver.cpp -o /private/ascii-driver
PYTHONPATH=python python3 tests/native_json_ascii.py /private/ascii-driver
PYTHONPATH=python python3 tests/native_json_protocol.py /private/new-cli /private/old-cli
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_native_json.py \
  /private/old-cli /private/new-cli /private/old/python /private/new/python \
  --items 65536 222222 --samples 50 --warmup 3 \
  --output /private/native.jsonl --logs /private/logs
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_native_json_controls.py \
  /private/old-cli /private/new-cli /private/old/python /private/new/python \
  --items 65536 222222 --samples 100 --warmup 5 \
  --output /private/controls.jsonl --logs /private/control-logs
```
