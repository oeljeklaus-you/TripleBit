# Query-local lexical midpoint reuse: measured, not retained

December 25, 2026. Baseline `a7f98ec7859b63ae05d1fb16047063c1696bd9c9`.
Two read-only experiments explored reuse of independently CRC-validated
short lexical midpoint terms during a single basic-pattern constant
binding phase. Neither product candidate is retained. This is an
evidence-only checkpoint, **not** a query-speed release, competitor
comparison, or a statement that fewer I/O calls guarantee lower latency.

## Setup

Real committed 65,536 and 1,000,000 distinct wide-predicate fixtures
plus two small predicates, checkpointed via the managed CLI. Warm
scoped native protocol workers, identical frozen dataset and exact
expected result row/bag. For each scale and phase, 400 samples per
shape per implementation, 20 warmups per shape per round, two reverse
worker launch orders, interleaved and balanced first/second request order
for hot/rotating indexes. No concurrent builds or regressions. Median
and nearest-rank p95 include native protocol transport but exclude
startup/HTTP network; host scheduling variability is visible. All
32,000 timed requests across the two independent candidates returned
the exact expected row/bag and preserved complete file manifests.
250 initial diagnostic + 2,000 paired diagnostic per candidate also
matched exactly, for 4,250 diagnostic queries total. Diagnostic counts
are separate instrumented runs, not latency observations.

The broad candidate enabled a 31-entry short-term memo for two or
more distinct lexical constants where optional workspace fit. The
narrow candidate restricted it to at least three BGP patterns and
four distinct constants. Scratch was charged to the bounded query
resource only during constant binding and released before execution.
Ineligible cases, long terms, canonical lexical and visible blank
mapping, WAL precedence, immutable owner identity and actual CRC probes
were preserved. Both complete local native suites passed, including
exact result, tight budget, CRC, alias, old/new WAL view and repeat
queries. The narrow control paths show unchanged deterministic reads.

The baseline/product binary SHA-256 values are
`ece4ed96358b1cab5dca457fc8771db2c44031ce01f2f202d4b1535a46f7ed2f` (baseline),
`690b3ee4fc1b526a7067ddced52d5b8e4f35eabcbf8942f148899354da12d979` (broad),
`63b6b0f2eb412f5e0fa3c67433ffefbd681eb763e356a9f129acee8962a2b930` (narrow).
Instrumented binaries were independently linked from the same product
objects except the explicitly instrumented snapshot translation unit.
Their SHA-256 values are `c7b7d32201c4dc854a0a30ff45a5f817f693d986cb7929b13d74c54d5923a0c5`,
`c5a723c603e2a832219d83108adc79d3d0ac0086d35649484cc36374e34def94`,
`633d4ab67ac963df34f29f92c66c5279c6982d0574c0439d3a0d355dbe59ecca`.

## Broad candidate: non-instrumented timing

| Fixture | Round | Query | Median ms | Change | p95 ms | Change |
|---|---:|---|---|---:|---|---:|
| 65,536 | 1 | point | 0.7544 → 0.7662 | +1.6% | 6.7645 → 7.8815 | +16.5% |
| 65,536 | 1 | three_constants | 1.0330 → 1.1569 | +12.0% | 9.1150 → 10.7118 | +17.5% |
| 65,536 | 1 | multi_pattern | 1.2101 → 1.1285 | -6.7% | 13.9276 → 11.9713 | -14.0% |
| 65,536 | 1 | absent | 0.6227 → 0.6761 | +8.6% | 6.5190 → 7.0521 | +8.2% |
| 65,536 | 1 | one_constant | 0.6214 → 0.5766 | -7.2% | 5.9905 → 4.5277 | -24.4% |
| 65,536 | 2 | point | 0.3912 → 0.3778 | -3.4% | 1.9845 → 2.5089 | +26.4% |
| 65,536 | 2 | three_constants | 0.5304 → 0.5357 | +1.0% | 2.9925 → 3.9169 | +30.9% |
| 65,536 | 2 | multi_pattern | 0.6531 → 0.6029 | -7.7% | 3.7501 → 4.1228 | +9.9% |
| 65,536 | 2 | absent | 0.3273 → 0.3207 | -2.0% | 2.6785 → 2.8471 | +6.3% |
| 65,536 | 2 | one_constant | 0.3055 → 0.2948 | -3.5% | 2.5288 → 2.3388 | -7.5% |
| 1,000,000 | 1 | point | 0.4819 → 0.5372 | +11.5% | 2.7626 → 2.7777 | +0.5% |
| 1,000,000 | 1 | three_constants | 0.6772 → 0.7065 | +4.3% | 2.9930 → 3.1930 | +6.7% |
| 1,000,000 | 1 | multi_pattern | 0.8605 → 0.7898 | -8.2% | 4.0492 → 3.2492 | -19.8% |
| 1,000,000 | 1 | absent | 0.3647 → 0.3534 | -3.1% | 1.8970 → 2.0916 | +10.3% |
| 1,000,000 | 1 | one_constant | 0.3399 → 0.3325 | -2.2% | 1.6924 → 2.3328 | +37.8% |
| 1,000,000 | 2 | point | 0.5268 → 0.5123 | -2.8% | 2.8011 → 3.2564 | +16.3% |
| 1,000,000 | 2 | three_constants | 0.7243 → 0.7274 | +0.4% | 3.5922 → 3.1364 | -12.7% |
| 1,000,000 | 2 | multi_pattern | 0.8653 → 0.7930 | -8.4% | 4.2923 → 3.3053 | -23.0% |
| 1,000,000 | 2 | absent | 0.3996 → 0.3876 | -3.0% | 2.6103 → 1.9222 | -26.4% |
| 1,000,000 | 2 | one_constant | 0.3255 → 0.3690 | +13.4% | 2.1459 → 1.9050 | -11.2% |

## Narrow candidate: independent non-instrumented timing

| Fixture | Round | Query | Median ms | Change | p95 ms | Change |
|---|---:|---|---|---:|---|---:|
| 65,536 | 1 | point | 0.4874 → 0.5070 | +4.0% | 3.0737 → 2.8938 | -5.9% |
| 65,536 | 1 | three_constants | 0.6832 → 0.6595 | -3.5% | 3.3324 → 3.6650 | +10.0% |
| 65,536 | 1 | multi_pattern | 0.8019 → 0.8093 | +0.9% | 3.3027 → 3.5566 | +7.7% |
| 65,536 | 1 | absent | 0.4328 → 0.4214 | -2.6% | 2.3103 → 2.5712 | +11.3% |
| 65,536 | 1 | one_constant | 0.4058 → 0.4097 | +1.0% | 2.6132 → 2.7664 | +5.9% |
| 65,536 | 2 | point | 0.5622 → 0.5550 | -1.3% | 2.9081 → 4.1150 | +41.5% |
| 65,536 | 2 | three_constants | 0.7478 → 0.7774 | +4.0% | 3.2101 → 3.4950 | +8.9% |
| 65,536 | 2 | multi_pattern | 0.8036 → 0.8271 | +2.9% | 4.1521 → 4.2809 | +3.1% |
| 65,536 | 2 | absent | 0.4234 → 0.4200 | -0.8% | 3.0507 → 3.1842 | +4.4% |
| 65,536 | 2 | one_constant | 0.4087 → 0.3892 | -4.8% | 2.7644 → 2.6024 | -5.9% |
| 1,000,000 | 1 | point | 0.3880 → 0.4143 | +6.8% | 2.6676 → 2.8018 | +5.0% |
| 1,000,000 | 1 | three_constants | 0.5550 → 0.5516 | -0.6% | 3.2777 → 3.6493 | +11.3% |
| 1,000,000 | 1 | multi_pattern | 0.6918 → 0.6715 | -2.9% | 4.6943 → 4.0687 | -13.3% |
| 1,000,000 | 1 | absent | 0.3447 → 0.3186 | -7.6% | 3.2543 → 3.5013 | +7.6% |
| 1,000,000 | 1 | one_constant | 0.3017 → 0.2786 | -7.6% | 2.0277 → 2.1925 | +8.1% |
| 1,000,000 | 2 | point | 0.4269 → 0.4452 | +4.3% | 2.0282 → 2.4868 | +22.6% |
| 1,000,000 | 2 | three_constants | 0.5750 → 0.5979 | +4.0% | 2.1880 → 2.6320 | +20.3% |
| 1,000,000 | 2 | multi_pattern | 0.7799 → 0.7503 | -3.8% | 3.3605 → 2.9444 | -12.4% |
| 1,000,000 | 2 | absent | 0.3439 → 0.3684 | +7.1% | 1.8371 → 1.9778 | +7.7% |
| 1,000,000 | 2 | one_constant | 0.3193 → 0.3166 | -0.8% | 1.7590 → 2.3791 | +35.3% |

## Paired deterministic diagnostic counts (median, not timings)

Broad:
| Fixture | Query | Lexical misses | Candidate hits | Read calls | Record calls |
|---|---|---:|---:|---:|---:|
| 65,536 | point | 36 → 33 | 3 | 146 → 137 | 105 → 99 |
| 65,536 | three_constants | 54 → 50 | 4 | 421 → 403 | 361 → 349 |
| 65,536 | multi_pattern | 108 → 94 | 14 | 724 → 680.5 | 609 → 578.5 |
| 65,536 | absent | 36 → 32 | 4 | 111 → 99 | 72 → 64 |
| 65,536 | one_constant | 18 → 18 | 0 | 64 → 64 | 41 → 41 |
| 1,000,000 | point | 44 → 42 | 2 | 182 → 175.5 | 133 → 128.5 |
| 1,000,000 | three_constants | 66 → 62 | 4 | 537 → 523.5 | 465 → 456 |
| 1,000,000 | multi_pattern | 132 → 100 | 32 | 916 → 820 | 777 → 713 |
| 1,000,000 | absent | 44 → 32 | 12 | 135 → 99 | 88 → 64 |
| 1,000,000 | one_constant | 22 → 22 | 0 | 76 → 76 | 49 → 49 |

Narrow:
| Fixture | Query | Lexical misses | Candidate hits | Read calls | Record calls |
|---|---|---:|---:|---:|---:|
| 65,536 | point | 36 → 36 | 0 | 146 → 146 | 105 → 105 |
| 65,536 | three_constants | 54 → 54 | 0 | 421 → 421 | 361 → 361 |
| 65,536 | multi_pattern | 108 → 94 | 14 | 724 → 680.5 | 609 → 578.5 |
| 65,536 | absent | 36 → 36 | 0 | 111 → 111 | 72 → 72 |
| 65,536 | one_constant | 18 → 18 | 0 | 64 → 64 | 41 → 41 |
| 1,000,000 | point | 44 → 44 | 0 | 182 → 182 | 133 → 133 |
| 1,000,000 | three_constants | 66 → 66 | 0 | 537 → 537 | 465 → 465 |
| 1,000,000 | multi_pattern | 132 → 100 | 32 | 916 → 820 | 777 → 713 |
| 1,000,000 | absent | 44 → 44 | 0 | 135 → 135 | 88 → 88 |
| 1,000,000 | one_constant | 22 → 22 | 0 | 76 → 76 | 49 → 49 |

The million-row multi-pattern example reduces actual `Disk::read`
calls from 916 to 820 (-10.5%) in both candidates, with 32 memo hits.
However broad point p95 worsens repeatedly, and narrow multi-pattern
median improvements on the million fixture are only 2.9–3.8%, with
small regressions in both 65k rounds. Narrow p95 improves on the
million fixture but worsens at 65k. Several ineligible controls have
unchanged read counts but noticeably different p95, showing noisy
host behavior. The wider candidate's 6.7–8.4% multi-pattern median
improvements did not reproduce consistently when activation was narrowed.
Do not generalize these results. Rather than accept a mixed result,
**both product changes were reverted**. The clean product engine remains
the previously verified baseline; no additional full HTTP or installed
qualification is claimed for these discarded candidates.

## Reproduction

Raw compressed JSONL includes every measured request, first worker order,
hot/rotating assignment, exact counts and diagnostic event aggregates.
The two compressed source patches can be applied to separate worktrees
of `a7f98ec`; they are archived experimental patches, not active code.
Run the shared driver:

```sh
python3 tests/benchmark_query_lexical_probes.py BASE_BINARY \
  --candidate EXPERIMENT_BINARY --seeds NEW_SEED_DIR \
  --points 65536 --points 1000000 --samples 400 --warmup 20 --rounds 2 \
  --output new-timing.jsonl
```

For probe-count-only runs, generate a diagnostic patch for each source
tree using `python3 tests/diagnostic_query_lexical_patch.py CHECKOUT`,
apply only to separate diagnostic worktrees, rebuild, and use
`--mode diagnostic --samples 100 --warmup 10 --rounds 1` on the
same already built seeds. Instrumented wall times must not be used as
product performance. No remote branch or user dataset was changed.
