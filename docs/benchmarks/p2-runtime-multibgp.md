# Omit explanatory-only plans for streaming basic disk joins

December 25, 2026. Baseline `85376ca4337d95d2e7ba00b0d0a87ccae8eea429`
is the evidence-only successor of `a7f98ec`; the baseline binary is
built from the latter's identical engine source. This extends the
existing single-pattern runtime-profile omission to **nonempty simple
disk BGPs**, when used by streaming SELECT/ASK without complex algebra,
graph results, distinct SELECT, ordering, grouping or dataset clauses.
Explicit EXPLAIN, CLI/API profile, named graph routing outside the
default store, complex algebra, eager and parallel execution retain
their original paths.

The protocol renderer consumes output, actual runtime resource counters
and spill bytes, not the explanatory QueryPlan. The redundant
per-pattern cursor descriptions, endpoint estimates and explanation-only
seed are not constructed. Actual `costed_pair` selection and `JoinState`
cursor execution are unchanged. The plan-only seed cannot enter the
eager-only parallel join branch here. Full profile, real strategy,
actual worker count, output window, bag semantics and actual probe
counters remain intact. This does not disable CRC checking for records
actually touched, and is not a substitute for full dataset verification.

## Reproducible comparison

Real frozen wide checkpoint graphs with 65,536 or 1,000,000 rows in the
main predicate and two small additional predicates. Exact expected
result bags, same host/bytes, paired hot and rotating indices, reverse
worker launch order and balanced request order. Separate native protocol,
actual end-to-end loopback HTTP with persistent managed default disk
workers, and diagnostic-only builds. Native protocol measured 400
requests per case and arm, per scale/order; loopback HTTP 160; 20
warmups excluded. The HTTP driver includes HTTP round-trip and parsing
of the TSV response, with one worker and 64 MiB memory. It is not a
multi-client throughput or remote network benchmark. All 16,000
native and 6,400 HTTP timed requests and 2,000 instrumented checks
must match the exact expected result with complete file manifests
unchanged. Timing is median and nearest-rank p95: host scheduling affects
tails, especially already optimized point/control paths. No comparison
to another graph engine is implied.

Product binary hashes:
baseline `ece4ed96358b1cab5dca457fc8771db2c44031ce01f2f202d4b1535a46f7ed2f`;
candidate `c935e8d6cf7238d04e9599a7467eb077ffc9edba914b41b4cbaa48677066e4eb`.
Diagnostic baseline `c7b7d32201c4dc854a0a30ff45a5f817f693d986cb7929b13d74c54d5923a0c5`
and candidate `d4344af6cced958ae6c6234650cb0d0388a65feb854a2c4e256a939bea30bff8` use the same
instrumented snapshot translation unit and product remaining objects;
only deterministic calls, not instrumented latency, are evidence.

## Native protocol (milliseconds)

| Main predicate rows | Round | Query | Median ms | Change | p95 ms | Change |
|---|---:|---|---|---:|---|---:|
| 65,536 | 1 | point | 0.3182 → 0.3017 | -5.2% | 0.9025 → 0.7327 | -18.8% |
| 65,536 | 1 | three_constants | 0.4219 → 0.3657 | -13.3% | 1.2045 → 1.0010 | -16.9% |
| 65,536 | 1 | multi_pattern | 0.5303 → 0.4384 | -17.3% | 1.4533 → 1.0096 | -30.5% |
| 65,536 | 1 | absent | 0.2703 → 0.2477 | -8.4% | 0.6493 → 0.5654 | -12.9% |
| 65,536 | 1 | one_constant | 0.2494 → 0.2325 | -6.8% | 0.5656 → 0.5578 | -1.4% |
| 65,536 | 2 | point | 0.2916 → 0.3020 | +3.6% | 0.7758 → 0.8859 | +14.2% |
| 65,536 | 2 | three_constants | 0.4169 → 0.3619 | -13.2% | 1.1087 → 0.9387 | -15.3% |
| 65,536 | 2 | multi_pattern | 0.5075 → 0.4108 | -19.0% | 1.1678 → 1.0759 | -7.9% |
| 65,536 | 2 | absent | 0.2511 → 0.2468 | -1.7% | 0.6315 → 0.6409 | +1.5% |
| 65,536 | 2 | one_constant | 0.2357 → 0.2249 | -4.6% | 0.7253 → 0.5859 | -19.2% |
| 1,000,000 | 1 | point | 0.3674 → 0.3641 | -0.9% | 1.0875 → 0.9829 | -9.6% |
| 1,000,000 | 1 | three_constants | 0.5335 → 0.4452 | -16.6% | 1.4213 → 1.3128 | -7.6% |
| 1,000,000 | 1 | multi_pattern | 0.6717 → 0.5131 | -23.6% | 1.9224 → 1.4450 | -24.8% |
| 1,000,000 | 1 | absent | 0.3051 → 0.2782 | -8.8% | 0.8659 → 0.9315 | +7.6% |
| 1,000,000 | 1 | one_constant | 0.2656 → 0.2693 | +1.4% | 0.8184 → 0.9744 | +19.1% |
| 1,000,000 | 2 | point | 0.3572 → 0.3484 | -2.5% | 1.2289 → 1.1357 | -7.6% |
| 1,000,000 | 2 | three_constants | 0.5276 → 0.4450 | -15.7% | 1.5225 → 1.9670 | +29.2% |
| 1,000,000 | 2 | multi_pattern | 0.6542 → 0.5293 | -19.1% | 1.9256 → 1.6421 | -14.7% |
| 1,000,000 | 2 | absent | 0.2769 → 0.2944 | +6.3% | 0.9584 → 1.2989 | +35.5% |
| 1,000,000 | 2 | one_constant | 0.2851 → 0.2717 | -4.7% | 1.0635 → 1.5293 | +43.8% |

## End-to-end loopback HTTP (milliseconds)

| Main predicate rows | Round | Query | Median ms | Change | p95 ms | Change |
|---|---:|---|---|---:|---|---:|
| 65,536 | 1 | point | 5.5723 → 5.3504 | -4.0% | 18.5356 → 16.7916 | -9.4% |
| 65,536 | 1 | three_constants | 5.4976 → 5.4679 | -0.5% | 18.4849 → 17.2693 | -6.6% |
| 65,536 | 1 | multi_pattern | 5.5639 → 6.0765 | +9.2% | 20.5362 → 19.4848 | -5.1% |
| 65,536 | 1 | absent | 5.1550 → 4.9488 | -4.0% | 18.5155 → 17.4022 | -6.0% |
| 65,536 | 1 | one_constant | 5.2043 → 5.4520 | +4.8% | 15.9376 → 22.4222 | +40.7% |
| 65,536 | 2 | point | 4.4880 → 4.3171 | -3.8% | 15.2911 → 17.0052 | +11.2% |
| 65,536 | 2 | three_constants | 4.2908 → 4.7990 | +11.8% | 15.4906 → 16.9064 | +9.1% |
| 65,536 | 2 | multi_pattern | 4.6386 → 4.6158 | -0.5% | 18.1655 → 15.1402 | -16.7% |
| 65,536 | 2 | absent | 4.1802 → 4.8680 | +16.5% | 14.7993 → 14.8526 | +0.4% |
| 65,536 | 2 | one_constant | 4.6065 → 4.3601 | -5.3% | 15.4985 → 19.5171 | +25.9% |
| 1,000,000 | 1 | point | 3.1683 → 3.2702 | +3.2% | 14.7145 → 12.4246 | -15.6% |
| 1,000,000 | 1 | three_constants | 3.4538 → 3.3517 | -3.0% | 14.1113 → 12.8329 | -9.1% |
| 1,000,000 | 1 | multi_pattern | 3.9603 → 3.7448 | -5.4% | 15.9712 → 13.7920 | -13.6% |
| 1,000,000 | 1 | absent | 3.0456 → 3.2026 | +5.2% | 15.4838 → 12.3709 | -20.1% |
| 1,000,000 | 1 | one_constant | 3.1213 → 3.0722 | -1.6% | 15.3022 → 14.5793 | -4.7% |
| 1,000,000 | 2 | point | 3.0923 → 3.3292 | +7.7% | 10.3724 → 13.2651 | +27.9% |
| 1,000,000 | 2 | three_constants | 3.3517 → 3.3517 | +0.0% | 14.3555 → 8.4372 | -41.2% |
| 1,000,000 | 2 | multi_pattern | 3.4089 → 3.5380 | +3.8% | 9.7070 → 10.6159 | +9.4% |
| 1,000,000 | 2 | absent | 3.0673 → 3.3674 | +9.8% | 9.6002 → 10.0364 | +4.5% |
| 1,000,000 | 2 | one_constant | 2.9534 → 3.0366 | +2.8% | 11.2168 → 10.8689 | -3.1% |

## Separate deterministic I/O diagnostic (median calls)

| Main predicate rows | Query | Lexical lookups | Record calls | Read calls | Read change |
|---|---|---:|---:|---:|---:|
| 65,536 | point | 2 → 2 | 105 → 105 | 146 → 146 | +0.0% |
| 65,536 | three_constants | 3 → 3 | 361 → 179 | 421 → 239 | -43.2% |
| 65,536 | multi_pattern | 6 → 6 | 609 → 326 | 724 → 441 | -39.1% |
| 65,536 | absent | 2 → 2 | 72 → 72 | 111 → 111 | +0.0% |
| 65,536 | one_constant | 1 → 1 | 41 → 41 | 64 → 64 | +0.0% |
| 1,000,000 | point | 2 → 2 | 133 → 133 | 182 → 182 | +0.0% |
| 1,000,000 | three_constants | 3 → 3 | 465 → 227 | 537 → 299 | -44.3% |
| 1,000,000 | multi_pattern | 6 → 6 | 777 → 408 | 916 → 547 | -40.3% |
| 1,000,000 | absent | 2 → 2 | 88 → 88 | 135 → 135 | +0.0% |
| 1,000,000 | one_constant | 1 → 1 | 49 → 49 | 76 → 76 | +0.0% |

On the million-row three-pattern case, actual read calls decrease
916 → 547 (-40.3%); the two-pattern case 537 → 299 (-44.3%).
Already optimized point, absent and one-constant controls show
identical deterministic access counts. The native multi-pattern median
improves in all four pairs (17.3–23.6%) and p95 in all four pairs
(7.9–30.5%); the two-pattern median also improves, but its tail is
mixed. End-to-end HTTP three-pattern median is mixed (+9.2%, -0.5%,
-5.4%, +3.8% across the four pairs), with p95 improved in three
of four pairs but +9.4% in the fourth. Even unchanged control paths have
large HTTP tail variation. Retain for the deterministic elimination of
unused explanatory I/O and consistent native multi-pattern gain, not a
claim of universal HTTP wall-time improvement.

## Correctness gates

- Native complete engine, recovery and concurrency suite, with full
  vs runtime result and strategy/worker/per-pattern actual probe
  counts, repeated-variable and window semantics, ASK, missing/zero
  patterns, explicit plans, named fallback, eager, committed WAL
  old/new views, and cancellation.
- Real managed HTTP rare-last four-pattern join over 4,096 subjects:
  five duplicate bindings after a live WAL edit; exact ASK, point
  control and ordered slices. Explicit CLI EXPLAIN retains rare
  anchor initial pattern 4; full CLI profile's actual indexed join,
  worker=1, five solutions, probe counts and HTTP explanation are
  identical on both binaries. Corrupted active chunk index records
  produce HTTP 500 engine_error (not partial success) in separate
  disposable copies. All original file bytes stay unchanged.
- 71 CLI commands, full dataset CLI, source HTTP/SDK without
  PYTHONPATH, fresh offline installed wheel operator workflow passed.
  Optional RDF parser unavailable locally. No remote CI or publication
  claim, and no change to graph storage, write path or user data.

## Reproduction

```sh
python3 tests/benchmark_query_lexical_probes.py BASE_BINARY --candidate NEW_BINARY \
    --seeds NEW_SEEDS_DIR --points 65536 --points 1000000 \
    --samples 400 --warmup 20 --rounds 2 --output native.jsonl
python3 tests/benchmark_runtime_multibgp_http.py BASE_BINARY NEW_BINARY \
    --seeds NEW_SEEDS_DIR --points 65536 --points 1000000 \
    --samples 160 --warmup 20 --rounds 2 --output http.jsonl --request-log requests.log
python3 tests/runtime_multibgp_reference.py NEW_BINARY --baseline BASE_BINARY
```

The existing `tests/diagnostic_query_lexical_patch.py` separately
instruments `Disk::read`, record and lexical probes in isolated
diagnostic source worktrees. Use the native driver in
`--mode diagnostic --samples 100 --warmup 10 --rounds 1`
against the instrumented builds and same seeds. Raw observations in
the adjacent compressed JSONL preserve each measured request and
arm order.
