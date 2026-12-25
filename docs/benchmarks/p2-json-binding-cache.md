# HTTP SELECT bounded JSON fragment/cache experiment (not retained)

Source `905bb4e71ccbbd04d9a0a853791ca17dc97b40e3`, 2026-12-25
UTC+08; [stage diagnosis](p2-http-phase-diagnostic.md) identified Python
TSV-to-JSON serialization as the dominant observed broad category-pair
span. This experiment attempts to avoid per-row dict/JSONEncoder churn
without protocol or native query changes.

The [candidate patch](p2-json-binding-cache.patch.gz) prequotes unique
column names, uses CPython's same JSON string quoting primitive and
direct fixed binding keys, retains the existing RDF lexical parser,
and caches at most 1,024 short encoded literal bindings (key <=256
characters, encoded value <=1 KiB) per response. It does not cache unique
URI subjects or share state across requests. Duplicate header variables
and malformed-value error precedence fall back to original row dict
serialization. Native raw result limits, handler 16 MiB encoded cap,
authorization, cancellation/deadline, and negotiated alternate media
remain unchanged. Product source was **restored**, and this is a
negative-result evidence-only change.

## Correctness before timing

- [Reference-byte unit](../../tests/json_bindings_encoder.py): exit0
  using the exact original serialization as reference. Escaped Unicode
  and controls, bnodes, typed lexical and ill-typed values, language,
  unbound, duplicate headers, malformed input, error precedence and
  cap boundaries; distinct short-literal churn exercises 1,024 slots
  and non-retained longer terms. With a counting output sink, traced
  process allocations for 2,048 vs 8,192 unique rows plateaued at
  572,609 vs 572,593 bytes. This is a focused Python allocation
  observation, not process RSS or a concurrent memory limit.
- [Focused actual HTTP](../../tests/json_bindings_http.py): exit0,
  existing native CLI/HTTP byte parity and media-format checks, actual
  queued/running client query cancellations. Dedicated synthetic native
  TSV result injection through the real Handler isolates encoded-only
  overflow: raw input below 16 MiB, JSON above cap, complete HTTP 413
  error (no partial binding payload) and next valid SELECT 200. This
  overflow-only fixture is not a real native broad-result query.
- 4,608 triple smoke: 64 exact requests across both orders.
- Main two-scale [paired runner](../../tests/benchmark_json_bindings.py):
  2,800 measured requests; 2,984 including three warmups per shape,
  count checks before/after, both orders and scales. Every same-query
  HTTP JSON result byte-for-byte equal with independent arithmetic
  RDF result bag checks. Source and snapshot SHA before/after each order
  unchanged. All four orders exited0.

Same native binary SHA256
`6bbb4736898a4e44094f225f06d7c7ae8174cfff7934a0560a41ff558e4e94e3`;
both Python source manifests verified identical except `results.py`
(and recorded in raw setup). One worker, 64 MiB native memory, 30s
timeout, loopback fresh HTTP connection per serial request, same host
CPU 4–7, other development lanes deferred CPU-heavy activity.
Interleave baseline and candidate per step and reverse startup order.
Wall wire time measures request through response body read, not client
JSON parsing. Nearest-rank p95, median p50, 50 observations per arm,
query, scale and order.

New unique-label control is the same category pair relation, but
projects distinct string labels instead of reused numeric terms, to
exercise low-reuse literal cache pressure. Point/properties/three-hop,
numeric-42 and group count retained as controls.

## Decision

**Do not merge candidate.** Million-triple category-pair median
observations improve 75.548→54.668 ms (27.6%) and 83.332→74.007 ms
(11.2%), but corresponding p95 131.975→114.852 (13.0% lower) and
159.359→224.135 (40.6% higher). Small category medians and p95 are
mixed, including a 42.5% p95 regression in the reverse order. Numeric
million p95 improves 8.7%/12.8%, but selective controls and the
distinct-label control show mixed and sometimes material regressions.
Noise and tails especially varied between orders. This does not prove
an underlying regression caused by the candidate, nor a repeatable
large-result p95 gain without control regression. Keep existing
serialization; no universal or production speedup claim. A direct native
negotiated JSON structural alternative must independently prove the
same exact lexical contract and both caps, protocol compatibility and
latency improvement; do not remove safety checks to chase results.

## Full paired results
|Triples|Order|Query|Baseline p50/p95 ms|Candidate p50/p95 ms|p50 / p95 decrease|Response bytes|
|---:|---:|---|---:|---:|---:|---:|
|294,912|0|point|9.238/109.822|7.349/29.564|+20.4% / +73.1%|148|
|294,912|0|properties|8.173/68.138|7.977/39.571|+2.4% / +41.9%|317|
|294,912|0|three_hop|8.977/54.092|7.005/39.789|+22.0% / +26.4%|213|
|294,912|0|numeric_42|23.700/134.876|22.329/97.669|+5.8% / +27.6%|22,554|
|294,912|0|category_pair|52.503/187.747|56.149/185.181|-6.9% / +1.4%|150,294|
|294,912|0|unique_label|47.982/107.955|46.300/112.580|+3.5% / -4.3%|106,208|
|294,912|0|group_count|18.067/65.070|16.938/94.986|+6.3% / -46.0%|9,841|
|294,912|1|point|5.901/26.782|6.565/33.204|-11.3% / -24.0%|148|
|294,912|1|properties|8.634/27.619|8.100/18.015|+6.2% / +34.8%|317|
|294,912|1|three_hop|6.868/19.472|8.703/23.674|-26.7% / -21.6%|213|
|294,912|1|numeric_42|25.075/62.694|22.302/62.992|+11.1% / -0.5%|22,554|
|294,912|1|category_pair|48.917/129.712|44.308/184.899|+9.4% / -42.5%|150,294|
|294,912|1|unique_label|43.984/115.910|39.976/124.316|+9.1% / -7.3%|106,208|
|294,912|1|group_count|19.312/49.199|17.658/41.662|+8.6% / +15.3%|9,841|
|999,999|0|point|2.463/7.366|2.698/7.464|-9.6% / -1.3%|148|
|999,999|0|properties|2.839/5.907|2.856/7.752|-0.6% / -31.2%|317|
|999,999|0|three_hop|2.393/7.947|2.837/10.043|-18.5% / -26.4%|213|
|999,999|0|numeric_42|30.395/70.932|31.075/64.754|-2.2% / +8.7%|76,495|
|999,999|0|category_pair|75.548/131.975|54.668/114.852|+27.6% / +13.0%|511,791|
|999,999|0|unique_label|73.683/104.637|60.180/116.873|+18.3% / -11.7%|364,620|
|999,999|0|group_count|19.486/32.697|19.526/33.706|-0.2% / -3.1%|9,841|
|999,999|1|point|3.700/12.991|3.528/22.295|+4.6% / -71.6%|148|
|999,999|1|properties|3.209/11.302|4.222/12.135|-31.6% / -7.4%|317|
|999,999|1|three_hop|3.574/14.392|3.557/10.610|+0.5% / +26.3%|213|
|999,999|1|numeric_42|39.398/79.336|34.395/69.182|+12.7% / +12.8%|76,495|
|999,999|1|category_pair|83.332/159.359|74.007/224.135|+11.2% / -40.6%|511,791|
|999,999|1|unique_label|78.035/154.396|76.704/127.605|+1.7% / +17.4%|364,620|
|999,999|1|group_count|22.413/49.036|23.148/50.490|-3.3% / -3.0%|9,841|

[Full raw timing/fixture records](p2-json-binding-cache.jsonl.gz).
[Summary script](p2-json-binding-cache-summary.py).
Reproduce by applying the candidate patch to a private checkout at
the source revision (keep an unchanged Python checkout of that exact
revision), then:

```sh
PYTHONPATH=python python3 tests/json_bindings_encoder.py
PYTHONPATH=python python3 tests/json_bindings_http.py /absolute/triplebit
PYTHONPATH=python taskset -c 4-7 python3 tests/benchmark_json_bindings.py \
  /absolute/triplebit /absolute/baseline/python /absolute/candidate/python \
  --items 65536 222222 --samples 50 --warmup 3 \
  --output /private/path/pairs.jsonl --logs /private/path/logs
```
