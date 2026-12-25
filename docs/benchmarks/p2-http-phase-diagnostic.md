# Warm standalone read HTTP phase diagnosis

Source: `905bb4e71ccbbd04d9a0a853791ca17dc97b40e3`, 2026-12-25 UTC+08.
This is a stage attribution experiment, **not** a production optimization or
cross-engine comparison. It relates only to a warm, standalone immutable
snapshot with one serial client, one engine worker, one query thread and
64 MiB configured native memory. In particular it does not establish
behavior under managed writer contention, remote transport, TLS, auth,
large concurrent connections or cold catalog opening.

The prior [reference comparison](p2-reference-three-arm-905bb4e.md) identified
remaining HTTP point, multi-property and three-hop latency gaps.
Source inspection established that the HTTP endpoint leases a cached native
protocol subprocess via the engine executor; it does not spawn a CLI on
every warm read. Native `DiskReader::view` pins and checks current identity,
metadata and HEAD, retaining an unchanged immutable view; it does not
fully reopen the snapshot on every Q frame. The diagnostic therefore
measures the actual warm path: HTTP connection executor and request parser,
engine executor submission, persistent protocol Q frame, native parse,
view pin, deadline and query/TSV generation, Python temporary spool,
content negotiation and TSV-to-JSON encoding, response headers/file copy.

A [temporary diagnostic CLI patch](p2-http-phase-diagnostic.patch.gz) adds
steady-clock phase marks only under `TB_HTTP_PHASE_DIAGNOSTIC`. It emits
one single stderr line after a native response flush, not into the wire
frame. The [Python server wrapper](../../tests/http_phase_diagnostic_server.py)
adds timing around the actual existing endpoint methods and emits one
separate trace after each synthetic serial SPARQL handler ends. It is not
a live service tracing feature. The [runner](../../tests/benchmark_http_phases.py)
issues identical SPARQL bytes and verifies independent normalized RDF
bags, including datatype, language and unbound/URI distinctions; the same
parser for TSV normalization is used outside client wire timing. The
plain HTTP JSON arm uses the original production server and unmodified
binary. Every worker and dataset is private to the experiment. No
instrumentation will be merged into product source.

The six shapes are point, properties with OPTIONAL, three-hop, numeric
join anchored on item 42, category pair and GROUP BY count. Same immutable
generated source and snapshot are checked by SHA256 before/after every
order. Warm-up is three calls per shape/arm; two full counts bracket each
arm. Four arms are interleaved by rotating permutations and the initial
startup order is reversed in the second run. Direct Q is persistent native
stdin/stdout and includes pipe IO through raw TSV receipt. HTTP wire
includes loopback HTTP open/send/header/body read with a fresh connection,
but excludes client decoder. It is not a pure engine time or a connection
pool benchmark. JSON and TSV arms share the instrumented HTTP endpoint
and persistent native worker; the plain arm has its own unchanged
endpoint. Warm HTTP subprocess PID and frame sequence are checked.

Reported milliseconds are medians of 20 observed requests per
shape/arm/order/scale. Same-frame phase shares—not subtraction of unrelated
workload p50s—provide attribution. Spans overlap: Python protocol includes
native work and pipe transfer; native deadline includes native query; query
profile output is nested; executor overhead is per request execute minus
dispatch duration, not dispatch time alone. Header/admission time is
handler start to SPARQL start (not socket/client setup). Temp creation is
the combined observed file creation times across handler and engine.
Logging, wrappers, observer clock and the serial synthetic fixture may
perturb timing; the uninstrumented arm is solely an indicator of that
variation, not proof of overhead free measurement.

Baseline binary SHA256:
`6bbb4736898a4e44094f225f06d7c7ae8174cfff7934a0560a41ff558e4e94e3`.
CLI diagnostic binary SHA256:
`1d5728d69dddc4d5987e5ced786b556eaa0d89914fb0163d9c66dbe7954742f4`.
The CLI translation unit was rebuilt with the diagnostic macro and linked
against the byte-identical fresh baseline core object set. No new
dependencies or network downloads. CPU affinity 4–7 on the same host;
other engineering lanes deferred CPU-heavy tests during the run.

The initial full command completed three orders then failed during the
million-triple reverse order with `http.client.RemoteDisconnected`.
Its temporary server logs were deleted by the runner; the cause was not
verified. The complete prior orders were retained. The missing reverse
order alone was rerun with the **same binary and server instrumentation**,
adding only optional round selection and failure log retention to the
runner; all 560 calls in that order completed. The initial exception log
is retained separately; do not interpret it as a confirmed product or
fixture defect. Results below are the complete successful orders,
1,920 measured plus 320 warm/check requests, plus an independent
112-request exact smoke. There were no result-bag or manifest mismatches
in those completed orders. Rebuilt million input is byte-identical; the
runner checks its snapshot checksum before and after every order.

## Decision

For point, properties and three-hop, all four paired orders show native
parse/view/query spans much smaller than full HTTP wire time: native
query medians 0.154–0.450 ms versus full observed HTTP JSON
3.008–7.022 ms (do not subtract these as causally isolated costs).
Per-request median JSON encoding shares are only 1.1–2.5%, view pin
0.8–1.5%, executor outer overhead 5.2–10.2%, and temp creation 1.9–3.8%.
The observed protocol span (including native and pipe work) is
16.3–30.4%. Remaining time is not fully attributed: it includes loopback
socket, request/response handling and scheduling, with no measured
proof that a fixed lease replacing the second executor is a worthwhile
change. Neither native reopen nor child spawn occurs for each query.
Do not optimize those stages based on assumed gaps or remove pin checks.

**Large result JSON conversion is the stronger target.** Category pair
JSON encoding alone takes 16.979, 26.382, 54.849 and 94.069 ms in the four
orders, 56.8–63.3% median per-request wire share. Million observed JSON
wire 89.754/155.861 ms versus TSV wire 30.550/42.541 ms. This is a
diagnostic difference between response types, not a demonstrated
optimization while returning the same media. Numeric item-42 join's
encoding also takes 1.966–9.373 ms (14.6–22.6% share). Count remains
primarily engine/protocol. A direct JSON response candidate or a more
efficient lexical conversion is worth testing for broad SELECT; no
small-read win is predicted. Preserve every RDF lexical form and
datatype/language/unbound rule, raw TSV and encoded response size limits,
deadlines, error framing, and existing alternate media/ASK/graph routes.
Do not relax protocol pin, cancellation or authorization. Test exact
typed result bags with adversarial escaped/ill-typed lexical strings,
and paired JSON wire measurements (including point/control shapes);
reject if correctness, resource envelope or reproducible performance
does not hold.

The instrumented-to-plain p50 ratio varies from 0.80 to 1.19; timing noise,
observer overhead, and order effects are material. This is why
within-request shares from two scales/orders, not relative medians alone,
inform the decision. No production patch or speedup claim from this run.

## Full stage observations

### 294,912 triples, same-request median stages (ms)

Order 0, 20 diagnostic requests / shape / mode (unless smoke)
|Query|Plain HTTP JSON wire|Observed HTTP JSON wire|HTTP TSV wire|Direct Q frame|Native body/parse/view/query/flush (within HTTP JSON)|Python protocol|Dispatch wait|Executor outer overhead|JSON encode|Temp create|Header & admission|Response copy|Client JSON decode|
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|point|3.856|4.106|3.422|0.562|0.003/0.024/0.047/0.187/0.032|0.684|0.087|0.162|0.059|0.089|0.365|0.018|0.030|
|properties|3.494|3.008|3.706|0.849|0.003/0.036/0.042/0.311/0.021|0.837|0.081|0.170|0.069|0.096|0.310|0.017|0.028|
|three_hop|2.956|3.428|3.496|0.712|0.003/0.034/0.040/0.211/0.020|0.822|0.086|0.147|0.059|0.111|0.385|0.018|0.027|
|numeric_42|15.430|14.734|11.078|7.869|0.004/0.059/0.054/7.109/0.074|7.823|0.088|0.304|1.966|0.121|0.401|0.029|0.318|
|category_pair|29.264|32.332|13.086|9.590|0.005/0.031/0.058/7.549/0.565|8.814|0.097|0.241|16.979|0.150|0.463|0.138|1.887|
|group_count|10.067|9.752|8.309|6.195|0.005/0.033/0.053/5.227/0.035|5.779|0.133|0.311|0.930|0.128|0.394|0.022|0.133|

Per-request median shares of full HTTP JSON wire time, not differences between separate p50s:
|Query|Protocol share|Executor outer overhead share|Native pin share|JSON encode share|Temp creation share|Instrumented/plain wire p50 ratio|
|---|---:|---:|---:|---:|---:|---:|
|point|19.1%|5.2%|1.2%|1.9%|3.4%|1.06x|
|properties|25.3%|5.8%|1.5%|2.5%|2.7%|0.86x|
|three_hop|21.6%|5.8%|1.5%|2.4%|3.4%|1.16x|
|numeric_42|60.1%|2.0%|0.4%|14.6%|0.9%|0.95x|
|category_pair|30.8%|0.9%|0.2%|58.6%|0.6%|1.10x|
|group_count|56.2%|3.6%|0.6%|10.0%|1.2%|0.97x|

Order 1, 20 diagnostic requests / shape / mode (unless smoke)
|Query|Plain HTTP JSON wire|Observed HTTP JSON wire|HTTP TSV wire|Direct Q frame|Native body/parse/view/query/flush (within HTTP JSON)|Python protocol|Dispatch wait|Executor outer overhead|JSON encode|Temp create|Header & admission|Response copy|Client JSON decode|
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|point|5.625|4.839|7.787|0.927|0.004/0.026/0.060/0.154/0.032|0.962|0.129|0.258|0.077|0.123|0.632|0.023|0.031|
|properties|6.892|7.022|4.842|1.658|0.005/0.041/0.058/0.398/0.078|1.304|0.169|0.496|0.079|0.109|0.418|0.023|0.038|
|three_hop|6.549|5.260|5.607|1.171|0.005/0.038/0.052/0.223/0.029|1.187|0.168|0.337|0.061|0.106|0.411|0.021|0.032|
|numeric_42|19.361|20.847|18.986|9.999|0.005/0.060/0.056/10.164/0.077|11.346|0.210|0.639|3.072|0.204|0.481|0.038|0.563|
|category_pair|49.218|43.345|18.127|14.651|0.005/0.033/0.059/9.034/0.919|10.936|0.408|0.962|26.382|0.145|0.644|0.125|3.467|
|group_count|16.999|13.819|17.915|8.642|0.005/0.035/0.058/5.988/0.042|7.009|0.121|0.394|1.274|0.162|0.462|0.026|0.157|

Per-request median shares of full HTTP JSON wire time, not differences between separate p50s:
|Query|Protocol share|Executor outer overhead share|Native pin share|JSON encode share|Temp creation share|Instrumented/plain wire p50 ratio|
|---|---:|---:|---:|---:|---:|---:|
|point|19.7%|6.7%|1.2%|1.9%|3.8%|0.86x|
|properties|25.6%|10.2%|1.0%|1.5%|1.9%|1.02x|
|three_hop|19.7%|8.9%|1.2%|1.2%|2.2%|0.80x|
|numeric_42|55.5%|3.7%|0.3%|15.3%|1.0%|1.08x|
|category_pair|27.8%|2.0%|0.2%|56.8%|0.4%|0.88x|
|group_count|54.5%|3.0%|0.4%|7.9%|1.2%|0.81x|

### 999,999 triples, same-request median stages (ms)

Order 0, 20 diagnostic requests / shape / mode (unless smoke)
|Query|Plain HTTP JSON wire|Observed HTTP JSON wire|HTTP TSV wire|Direct Q frame|Native body/parse/view/query/flush (within HTTP JSON)|Python protocol|Dispatch wait|Executor outer overhead|JSON encode|Temp create|Header & admission|Response copy|Client JSON decode|
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|point|3.756|4.194|4.702|0.793|0.004/0.024/0.053/0.160/0.025|0.524|0.107|0.297|0.058|0.124|0.357|0.024|0.028|
|properties|4.344|4.375|3.385|1.022|0.004/0.040/0.050/0.435/0.029|1.144|0.144|0.298|0.072|0.088|0.331|0.024|0.031|
|three_hop|3.851|3.779|3.648|0.918|0.003/0.039/0.045/0.257/0.024|0.862|0.095|0.292|0.058|0.080|0.339|0.018|0.032|
|numeric_42|39.738|41.347|27.804|27.544|0.005/0.055/0.054/25.898/0.164|27.736|0.185|0.579|8.220|0.174|0.478|0.067|1.066|
|category_pair|88.002|89.754|30.550|27.145|0.006/0.030/0.058/26.092/1.460|29.204|0.126|0.293|54.849|0.133|0.410|0.703|8.080|
|group_count|21.700|22.375|20.474|17.551|0.005/0.034/0.055/15.905/0.037|16.616|0.111|0.318|0.743|0.118|0.489|0.027|0.177|

Per-request median shares of full HTTP JSON wire time, not differences between separate p50s:
|Query|Protocol share|Executor outer overhead share|Native pin share|JSON encode share|Temp creation share|Instrumented/plain wire p50 ratio|
|---|---:|---:|---:|---:|---:|---:|
|point|16.3%|9.7%|1.3%|2.1%|3.0%|1.12x|
|properties|26.7%|7.4%|1.3%|2.3%|2.2%|1.01x|
|three_hop|24.9%|6.7%|1.5%|1.9%|3.1%|0.98x|
|numeric_42|68.3%|1.2%|0.2%|20.7%|0.5%|1.04x|
|category_pair|32.4%|0.4%|0.1%|63.3%|0.2%|1.02x|
|group_count|80.1%|1.4%|0.3%|4.4%|0.7%|1.03x|

Order 1, 20 diagnostic requests / shape / mode (unless smoke)
|Query|Plain HTTP JSON wire|Observed HTTP JSON wire|HTTP TSV wire|Direct Q frame|Native body/parse/view/query/flush (within HTTP JSON)|Python protocol|Dispatch wait|Executor outer overhead|JSON encode|Temp create|Header & admission|Response copy|Client JSON decode|
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
|point|6.730|6.806|6.894|0.994|0.005/0.029/0.056/0.313/0.033|1.097|0.240|0.616|0.062|0.173|0.393|0.020|0.032|
|properties|6.251|6.593|5.257|1.632|0.004/0.051/0.054/0.450/0.034|2.038|0.260|0.474|0.076|0.112|0.667|0.024|0.041|
|three_hop|7.449|6.918|5.567|2.200|0.005/0.045/0.055/0.440/0.030|1.475|0.172|0.395|0.065|0.124|0.613|0.025|0.034|
|numeric_42|64.806|51.694|36.080|44.636|0.005/0.057/0.056/29.678/0.196|32.877|0.130|0.764|9.373|0.161|0.491|0.102|1.760|
|category_pair|131.246|155.861|42.541|38.629|0.006/0.033/0.061/41.997/4.008|46.410|0.200|1.284|94.069|0.162|0.659|0.923|11.718|
|group_count|26.794|31.679|30.398|23.410|0.005/0.041/0.059/22.269/0.048|22.899|0.204|0.638|1.066|0.146|0.494|0.029|0.173|

Per-request median shares of full HTTP JSON wire time, not differences between separate p50s:
|Query|Protocol share|Executor outer overhead share|Native pin share|JSON encode share|Temp creation share|Instrumented/plain wire p50 ratio|
|---|---:|---:|---:|---:|---:|---:|
|point|17.7%|8.7%|1.2%|1.1%|3.4%|1.01x|
|properties|30.4%|8.0%|0.8%|1.4%|2.1%|1.05x|
|three_hop|20.5%|7.2%|0.9%|1.3%|2.2%|0.93x|
|numeric_42|66.7%|1.2%|0.1%|22.6%|0.3%|0.80x|
|category_pair|33.2%|0.9%|0.0%|59.4%|0.1%|1.19x|
|group_count|76.6%|1.8%|0.2%|3.4%|0.5%|1.18x|

## Reproduction / artifacts

Obtain the exact source revision and fresh baseline build first, apply
the diagnostic patch only in a private checkout, and build CLI with
`-DTB_HTTP_PHASE_DIAGNOSTIC` and the same flags/core objects. From that
checkout run:

```sh
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_http_phases.py \
  /absolute/base/triplebit /absolute/diagnostic/triplebit \
  --items 65536 222222 --samples 20 --warmup 3 \
  --output /private/path/trace.jsonl --failure-logs /private/path/error-logs
```

For the missing-order retry only, use `--items 222222 --rounds 1`.
[Completed measured requests with per-request stage records and setup checks](p2-http-phase-diagnostic.jsonl.gz),
[initial failed attempt's terminal log](p2-http-phase-diagnostic-initial.log),
and [summary script](p2-http-phase-diagnostic-summary.py) are retained.
