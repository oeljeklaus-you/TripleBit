# Bounded constant integer FILTER precheck: exact paired qualification

## Decision and scope

Accepted narrowly: a canonical signed int32 constant-window check in the existing mandatory disk BGP join guard, with the original full FILTER evaluation retained. The compiler recognizes only conjunction leaves `?v >= constant` and `?v < constant`, exactly one of each per variable and a nonempty complete window; at most four windows. Unsupported expressions, relative guards, unbound or noncanonical/derived/invalid/overflowing RDF values fall back to unchanged evaluation. No planner reordering, storage change, HTTP protocol change, or general range-filter acceleration claim.

The same-view bounded 64-entry ID cache rejects a partial binding only when a canonical integer value is proven outside its window. The existing variable-relative guard takes precedence. Dictionary lookups still validate touched terms; skipping unvisited join branches follows existing scoped scan behavior, not full-store validation. Final FILTER semantics and result multiplicity/order remain authoritative.

## Exact scope, fixtures and gates

- Source baseline: `97f8c96c20771183915e1f263d4fa37d00404d36` (later independent calendar/SDK changes are not part of the timed pair). The preceding [constant-range diagnostic](p3-business-constant-range-diagnostic.md) is evidence-only commit `d5b172e2d2a48fbaab58892fcb2dde198b4b78f9`.
- Baseline binary SHA-256: `7ba39ceb1af1ebe87e4948347092bf3faa17e24fcbd9ebf74fb4938d16b34f19`; candidate `8f7ee3b9cc956e5bc1b894a93bd06d6692a21069a40fc9805175c0c8c9410f8e`. Exact source patch SHA-256: `214d37201ae7df44e8922fa3c9bf3eb70df65121cff57b274a2808ae77aad74b`. Same flags `g++ -Iinclude -pthread -Isrc -O2 -std=c++20 -Wall -Wextra -Wpedantic -MMD -MP`; byte comparison of all 22 core/CLI objects showed only query/algebra object changed. Candidate test executable rebuilt separately with full engine fixture.
- Frozen fictional 4,096-order business model, 158,625 RDF triples. Generator source N-Quads SHA-256 `b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`; exact sorted exported seed `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`. Fresh private dataset per run with identical logical contents, not identical physical files. Source and HEAD remained unchanged; no real customer data.
- All gates exit 0: candidate build, full engine regression, 32 paired profiles (16 anchored filtered/filterless per binary), first ABBA, separate replication with 16 additional paired profiles. Independent SQLite typed/ordered result signatures, prior 16 anchored Jena signatures and exact arithmetic controls. Native tests include complete-window boundaries, negatives/zero/int32 limits, invalid/overflow/noncanonical/derived/floating values, OR/NOT/extra/separate filters, duplicate bags, ORDER/LIMIT, grouping, OPTIONAL/GRAPH fallback, touched lexical CRC and deterministic cancellation. See [gate logs](p3-business-constant-range-candidate-gates.log).
- Exclusive CPU timing on same Linux/glibc host, taskset CPUs 4–7, serial native persistent Q vs managed loopback SPARQL JSON (five workers, queue 2, **serial** queries), graph-memory 8 MiB, per-process address-space cap 512 MiB and explicit MALLOC_ARENA_MAX=2, aggregate sampled pair RSS guard 512 MiB, private disk 1.25 GiB guard and 360 s deadline. No retries or timed-sample replacement. Native wire time includes request/response pipe; HTTP includes server/loopback transport/response serialization. Exact decoding/oracle checking after timing. Not throughput, cold-start, cross-engine, production or real-workload SLA evidence.
- First predeclared run: 14 shapes × 2 binaries × 2 orders × 2 transports × 50 samples = 5,600 exact timed + 224 warm. Replication: fixed eight shapes (audit, both hot and missing range/group, both filterless controls, relative-window guard) × 100 = 6,400 exact timed + 128 warm; 16 exact structural preprofiles. Each study separate, not pooled. Nearest rank p50/p95 from per-cell raw milliseconds, warmup excluded.

## Structural profiles (counts only, not concurrent elapsed times)

| Query | BGP rows | scan opens | scan rows | decoded bytes | final FILTER evals |
|---|---:|---:|---:|---:|---:|
| Range supplier 0 | 1802→198 | 3605→2766 | 5406→4567 | 554618→427690 | 1802→198 |
| Range hot supplier 1 | 1779→168 | 3559→2689 | 5337→4467 | 539525→410665 | 1779→168 |
| Range cold | 62→5 | 125→95 | 186→156 | 19615→14865 | 62→5 |
| Group supplier 0 | 1802→593 | 3605 unchanged | 5406 unchanged | 545565 unchanged | 1802→593 |
| Group hot supplier 1 | 1779→581 | 3559 unchanged | 5337 unchanged | 530428 unchanged | 1779→581 |
| Group cold | 69→25 | 139 unchanged | 207 unchanged | 21643 unchanged | 69→25 |

Grouping reduces intermediate materialization/filter work; no grouping scan reduction. Replication independently repeated these hot structural counters. Audit and both missing rows had zero matching BGP/scan counters in both versions; filterless controls and the pre-existing relative-window guard had identical structural counters in both versions. Output, sort and aggregate inputs matched exact expectations.

## Timed results and limitations

Both studies show repeatable hot range improvement: supplier 1 native p95 reductions 22.4%, 18.9%, 36.9%, 31.5% and HTTP 13.1%, 36.9%, 24.6%, 27.9%, respectively. Group hot median improves all eight comparisons, but native p95 in the second replication order increases 3.0%; group scans unchanged. First fixed group native p95 +46.5%/−11.5% and fixed range +9.7% in one native order. Cold/missing/bookkeeping/control tails fluctuate; no universal improvement/no-regression claim.

The first audit HTTP p95 increased 60.7% and 24.2%; in higher-sample replication it decreased 7.0% and 30.4%; native audit second replication order increased 21.9%. The audit query contains no eligible FILTER. Point and TRACE tails varied in the first study. Native range-missing p95 increased in all four orders (first +10.7%/+44.7%, replication +12.3%/+13.7%) with sub-millisecond absolute changes: 1.776→1.967, 1.484→2.147, 2.134→2.396, 2.535→2.884 ms. Initial HTTP missing range +137.9%/−14.6% did not repeat (−0.6%/−34.4%). Relative-window HTTP p95 first +2.5%/−10.2%, replication +13.6%/+12.5%, although its medians decreased in both replication orders and structural counters are unchanged. Replication range/filterless native p95 +9.9%/+3.4%, HTTP +2.9%/−1.5%; no eligible new guard in these controls. All original adverse samples retained below, not selected away. Small tail variation cannot be assigned causally solely from these measurements.

Sampled paired RSS peaks: initial 72,912,896 bytes, replication 63,627,264 bytes; private disk peak 98,763,386 and 98,763,385 bytes respectively. Initial/replication completed inside 360 s. No claim of production memory maxima. No full mixed workload rerun after this change.

### Initial ABBA (50 per cell)

All milliseconds; baseline → candidate; delta is candidate vs baseline p95.

| Transport/order | Shape | p50 | p95 | p95 delta |
|---|---|---:|---:|---:|
| native/0 | audit | 0.371→0.427 | 2.306→2.063 | -10.5% |
| native/0 | group/cold | 3.217→3.202 | 9.333→7.938 | -14.9% |
| native/0 | group/filterless | 44.721→41.761 | 66.114→59.343 | -10.2% |
| native/0 | group/fixed_control | 43.347→38.007 | 63.343→92.772 | +46.5% |
| native/0 | group/hot | 41.347→37.902 | 57.436→56.495 | -1.6% |
| native/0 | group/missing | 0.474→0.521 | 1.425→1.787 | +25.4% |
| native/0 | point | 0.441→0.373 | 2.161→1.363 | -36.9% |
| native/0 | range/cold | 3.528→2.621 | 6.664→9.077 | +36.2% |
| native/0 | range/filterless | 41.901→40.429 | 75.611→60.556 | -19.9% |
| native/0 | range/fixed_control | 45.582→32.465 | 85.765→47.574 | -44.5% |
| native/0 | range/hot | 45.506→31.400 | 67.343→52.269 | -22.4% |
| native/0 | range/missing | 0.484→0.453 | 1.776→1.967 | +10.7% |
| native/0 | relative_window_control | 35.550→35.885 | 68.479→59.987 | -12.4% |
| native/0 | trace | 1.960→1.841 | 5.214→4.536 | -13.0% |
| native/1 | audit | 0.427→0.400 | 0.952→1.509 | +58.5% |
| native/1 | group/cold | 3.634→3.147 | 7.192→6.720 | -6.6% |
| native/1 | group/filterless | 41.181→41.995 | 70.285→74.386 | +5.8% |
| native/1 | group/fixed_control | 43.143→37.792 | 62.795→55.559 | -11.5% |
| native/1 | group/hot | 43.189→36.271 | 68.671→46.246 | -32.7% |
| native/1 | group/missing | 0.458→0.509 | 1.669→1.694 | +1.5% |
| native/1 | point | 0.394→0.411 | 2.021→2.765 | +36.8% |
| native/1 | range/cold | 3.212→2.421 | 7.759→6.127 | -21.0% |
| native/1 | range/filterless | 42.968→39.731 | 60.949→54.510 | -10.6% |
| native/1 | range/fixed_control | 43.512→31.943 | 64.370→70.628 | +9.7% |
| native/1 | range/hot | 44.122→30.876 | 66.426→53.877 | -18.9% |
| native/1 | range/missing | 0.452→0.427 | 1.484→2.147 | +44.7% |
| native/1 | relative_window_control | 35.959→36.576 | 67.734→62.522 | -7.7% |
| native/1 | trace | 1.960→2.048 | 6.007→6.720 | +11.9% |
| http/0 | audit | 2.685→2.981 | 5.720→9.191 | +60.7% |
| http/0 | group/cold | 6.741→6.371 | 14.862→13.847 | -6.8% |
| http/0 | group/filterless | 48.763→49.060 | 87.416→74.342 | -15.0% |
| http/0 | group/fixed_control | 50.053→42.559 | 79.698→57.191 | -28.2% |
| http/0 | group/hot | 49.120→43.630 | 89.034→70.553 | -20.8% |
| http/0 | group/missing | 2.879→2.981 | 8.861→7.136 | -19.5% |
| http/0 | point | 2.707→2.344 | 6.447→8.803 | +36.5% |
| http/0 | range/cold | 7.707→5.399 | 12.431→9.470 | -23.8% |
| http/0 | range/filterless | 46.179→49.072 | 71.781→69.751 | -2.8% |
| http/0 | range/fixed_control | 53.365→38.247 | 93.476→56.286 | -39.8% |
| http/0 | range/hot | 51.636→39.285 | 69.913→60.753 | -13.1% |
| http/0 | range/missing | 3.006→2.996 | 6.070→14.439 | +137.9% |
| http/0 | relative_window_control | 43.755→43.828 | 67.273→68.932 | +2.5% |
| http/0 | trace | 4.107→4.150 | 14.063→9.168 | -34.8% |
| http/1 | audit | 3.426→3.037 | 9.813→12.188 | +24.2% |
| http/1 | group/cold | 6.728→6.532 | 18.926→18.367 | -3.0% |
| http/1 | group/filterless | 48.300→51.879 | 80.001→88.834 | +11.0% |
| http/1 | group/fixed_control | 51.007→46.245 | 83.284→79.389 | -4.7% |
| http/1 | group/hot | 54.299→45.629 | 86.704→78.186 | -9.8% |
| http/1 | group/missing | 2.997→2.891 | 11.045→9.841 | -10.9% |
| http/1 | point | 2.614→2.483 | 8.964→8.882 | -0.9% |
| http/1 | range/cold | 5.984→5.358 | 19.702→15.215 | -22.8% |
| http/1 | range/filterless | 52.027→50.206 | 81.372→96.935 | +19.1% |
| http/1 | range/fixed_control | 53.661→44.193 | 90.031→81.126 | -9.9% |
| http/1 | range/hot | 54.982→38.190 | 96.032→60.622 | -36.9% |
| http/1 | range/missing | 2.661→2.630 | 7.233→6.176 | -14.6% |
| http/1 | relative_window_control | 43.816→47.449 | 81.519→73.175 | -10.2% |
| http/1 | trace | 4.904→5.101 | 16.474→16.177 | -1.8% |

### Replication ABBA (100 per cell)

All milliseconds; baseline → candidate; delta is candidate vs baseline p95.

| Transport/order | Shape | p50 | p95 | p95 delta |
|---|---|---:|---:|---:|
| native/0 | audit | 0.546→0.590 | 2.315→2.329 | +0.6% |
| native/0 | group/filterless | 46.989→47.139 | 88.423→87.889 | -0.6% |
| native/0 | group/hot | 48.250→42.663 | 84.934→67.974 | -20.0% |
| native/0 | group/missing | 0.446→0.504 | 2.973→2.329 | -21.6% |
| native/0 | range/filterless | 44.482→45.236 | 75.219→82.656 | +9.9% |
| native/0 | range/hot | 48.233→35.078 | 92.045→58.083 | -36.9% |
| native/0 | range/missing | 0.463→0.433 | 2.134→2.396 | +12.3% |
| native/0 | relative_window_control | 39.290→40.822 | 69.424→69.254 | -0.2% |
| native/1 | audit | 0.699→0.647 | 2.358→2.875 | +21.9% |
| native/1 | group/filterless | 51.539→49.323 | 89.411→82.053 | -8.2% |
| native/1 | group/hot | 50.243→45.379 | 86.434→89.051 | +3.0% |
| native/1 | group/missing | 0.552→0.674 | 3.639→3.206 | -11.9% |
| native/1 | range/filterless | 47.592→49.790 | 94.640→97.833 | +3.4% |
| native/1 | range/hot | 52.717→38.184 | 100.004→68.522 | -31.5% |
| native/1 | range/missing | 0.572→0.563 | 2.535→2.884 | +13.7% |
| native/1 | relative_window_control | 43.105→40.586 | 75.048→83.642 | +11.5% |
| http/0 | audit | 3.523→3.644 | 9.015→8.384 | -7.0% |
| http/0 | group/filterless | 52.673→54.822 | 79.717→84.875 | +6.5% |
| http/0 | group/hot | 57.173→50.110 | 93.145→88.555 | -4.9% |
| http/0 | group/missing | 3.185→3.231 | 8.635→7.904 | -8.5% |
| http/0 | range/filterless | 53.622→52.444 | 78.512→80.777 | +2.9% |
| http/0 | range/hot | 58.553→43.246 | 99.570→75.063 | -24.6% |
| http/0 | range/missing | 3.043→2.883 | 8.090→8.040 | -0.6% |
| http/0 | relative_window_control | 46.925→45.939 | 74.172→84.266 | +13.6% |
| http/1 | audit | 3.305→3.050 | 10.668→7.427 | -30.4% |
| http/1 | group/filterless | 54.616→54.765 | 93.692→89.951 | -4.0% |
| http/1 | group/hot | 54.154→47.174 | 99.774→91.199 | -8.6% |
| http/1 | group/missing | 3.156→3.047 | 8.998→9.339 | +3.8% |
| http/1 | range/filterless | 52.569→51.894 | 81.477→80.263 | -1.5% |
| http/1 | range/hot | 57.028→41.639 | 101.293→73.030 | -27.9% |
| http/1 | range/missing | 2.985→3.068 | 13.588→8.915 | -34.4% |
| http/1 | relative_window_control | 48.481→47.256 | 77.333→87.029 | +12.5% |

## Raw evidence and reproducibility

Raw files are deterministic gzip with complete original rows and exact SHA-256 (decompress to verify original).

| Artifact | raw bytes | raw SHA-256 | gzip bytes | gzip SHA-256 |
|---|---:|---|---:|---|
| [p3-business-constant-range-candidate-paired-profile.jsonl.gz](p3-business-constant-range-candidate-paired-profile.jsonl.gz) | 103334 | `11be30c1426340076636abf5521b28e33bee8dfd7a900033386d86e4c54b7d05` | 8932 | `b88674be91cb1750a12f3efcaff77c60b5d802e9f1758b22ce895cd8a1d59ac5` |
| [p3-business-constant-range-candidate-abba.jsonl.gz](p3-business-constant-range-candidate-abba.jsonl.gz) | 1496615 | `46a09a73d036a8ce89f9094c66011ebb84b0f32086aadcd9fd5bf5ce14413e6e` | 57465 | `c893ddacc4d205bd7884abf278905066b66de5b8cf1e0382950e6cbab905e18c` |
| [p3-business-constant-range-candidate-replication.jsonl.gz](p3-business-constant-range-candidate-replication.jsonl.gz) | 1731323 | `d48a899b1b25f5a22872063278193f8b86421e94b1833108aa9d65120c212aea` | 68029 | `85b05f4064eae7645ab2f3817e94dd63d64d6d34c66a2a68220c2ae7ccc5cbb3` |

The three standalone scripts retain all original guard/assertion details. From checkout with exact binaries, verified prior diagnostic reference and private scratch/log paths:

```sh
taskset -c 4-7 env PYTHONPATH=python python3 tests/business_constant_range_candidate.py BASE CAND --candidate-sha256 8f7ee3b9cc956e5bc1b894a93bd06d6692a21069a40fc9805175c0c8c9410f8e --reference REF --scratch SCRATCH --output PROFILE.jsonl --logs PROFILE_LOGS
taskset -c 4-7 env PYTHONPATH=python python3 tests/benchmark_business_constant_range.py BASE CAND --reference REF --scratch SCRATCH --output ABBA.jsonl --logs ABBA_LOGS
taskset -c 4-7 env PYTHONPATH=python python3 tests/benchmark_business_constant_range_replication.py BASE CAND --reference REF --scratch SCRATCH --output REPLICATION.jsonl --logs REPLICATION_LOGS
```

Use fresh output/log paths and the original verified fixture generator. REF may be the preceding compressed diagnostic artifact. Run without competing benchmarks/builds.
