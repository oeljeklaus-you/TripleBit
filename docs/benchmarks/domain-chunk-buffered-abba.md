# Domain–chunk coalescing: buffered ABBA qualification

For eager in-memory semijoin reduction with distinct endpoints, a fixed nonzero predicate and a **pre-existing nonempty opposite domain**, the bounded coalescer groups candidate keys within admitted compressed predicate chunks. It reuses the existing directional chunk index to plan ordered seeks, checks exact opposite-domain witnesses, and returns absent/witness/unresolved decisions rather than changing the query result iterator. Unresolved or rejected clusters use the original point scan. The original domain budget, cancellation, equality handling and RDF bag semantics are preserved. Disk/WAL and unsupported shapes retain original paths. This change contains no exact-degree shortcut.

## Reproducible standalone evidence

- Measured independent product source: `1b772639d791ba72836d48390a25620ccc15bcda`.
- Buffered guarded runtime: [workflow run 52675319294](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52675319294), source `3d93bdf82146ece7096451a76e13f575c1a554c4`, artifact ID 18208464137, 230,339 bytes, SHA-256 `122f02d368827005983f8aa21993ec4464e9bb5401166eb1d31caad6bc849e00`. CI artifacts expire; the source and summary identify the comparison.
- Four actual same-job OFF/ON/ON/OFF protected arms; exact matched synthetic eager single-worker query shapes, 1,024 timed samples per class per arm and full projected RDF multiset checks. Raw timings were buffered so per-sample receipt formatting was outside the measured batch. Each class accumulated at least 100 ms timed query intervals. These are independent DCC measurements, not a degree+DCC combined timing result.
- Same source mechanism, no diagnostic hooks in timing, actual pre-work identity/descriptor/resource proof and cleanup for each arm. No sample exclusion.

Orientation 0 places the clustered B endpoint in subject position (SO); orientation 1 places it in object position (OS).

## Actual raw results

Each cell is P50 / P95 / P99 latency in microseconds, then timed QPS. Nearest-rank quantiles, result materialization inside the timer; verification and sorting outside. QPS is calls divided by the sum of timed query intervals, not service throughput.

| Query | Rows per query | OFF A1 | ON B1 | ON B2 | OFF A2 |
|---|---:|---:|---:|---:|---:|
| Orientation 0 clustered | 1024 | 1317.179 / 1356.629 / 1378.429; 757.2 | 655.838 / 673.729 / 691.651; 1522.7 | 648.440 / 667.035 / 682.029; 1538.0 | 1313.402 / 1355.782 / 1377.835; 759.3 |
| Orientation 0 sparse | 64 | 192.746 / 205.277 / 211.025; 5160.6 | 194.440 / 206.131 / 211.492; 5120.1 | 194.705 / 206.899 / 212.417; 5117.4 | 192.774 / 204.724 / 209.244; 5161.6 |
| Orientation 0 broad | 32 | 99.161 / 107.486 / 112.138; 10049.5 | 101.088 / 109.500 / 113.833; 9832.5 | 100.866 / 109.136 / 113.438; 9849.4 | 99.557 / 107.734 / 111.210; 9977.7 |
| Orientation 0 split boundary | 33 | 128.886 / 137.619 / 141.262; 7707.6 | 108.386 / 116.905 / 120.354; 9128.2 | 108.492 / 116.518 / 119.830; 9165.6 | 126.214 / 137.047 / 164.593; 7780.0 |
| Orientation 1 clustered | 1024 | 1304.639 / 1347.103 / 1376.894; 763.6 | 635.839 / 655.856 / 668.861; 1569.8 | 634.666 / 655.840 / 673.314; 1571.3 | 1315.689 / 1368.414 / 1540.760; 756.1 |
| Orientation 1 sparse | 64 | 191.121 / 202.848 / 208.348; 5205.8 | 193.212 / 204.980 / 212.133; 5150.2 | 193.387 / 204.936 / 208.958; 5155.4 | 192.857 / 205.056 / 220.646; 5156.7 |
| Orientation 1 broad | 32 | 99.618 / 107.671 / 111.387; 9993.4 | 100.803 / 109.503 / 113.368; 9848.8 | 100.567 / 109.318 / 131.471; 9839.9 | 99.653 / 108.775 / 117.191; 9931.9 |
| Orientation 1 split boundary | 33 | 125.869 / 135.193 / 138.960; 7873.0 | 107.711 / 116.307 / 119.868; 9178.8 | 107.635 / 116.133 / 119.788; 9214.5 | 125.354 / 136.946 / 177.196; 7822.1 |

## Paired relative results

| Query | P50 change A1→B1 / A2→B2 | P95 change A1→B1 / A2→B2 | P99 change A1→B1 / A2→B2 | QPS change A1→B1 / A2→B2 |
|---|---:|---:|---:|---:|
| Orientation 0 clustered | -50.21% / -50.63% | -50.34% / -50.80% | -49.82% / -50.50% | +101.09% / +102.56% |
| Orientation 0 sparse | +0.88% / +1.00% | +0.42% / +1.06% | +0.22% / +1.52% | -0.78% / -0.86% |
| Orientation 0 broad | +1.94% / +1.31% | +1.87% / +1.30% | +1.51% / +2.00% | -2.16% / -1.29% |
| Orientation 0 split boundary | -15.91% / -14.04% | -15.05% / -14.98% | -14.80% / -27.20% | +18.43% / +17.81% |
| Orientation 1 clustered | -51.26% / -51.76% | -51.31% / -52.07% | -51.42% / -56.30% | +105.57% / +107.82% |
| Orientation 1 sparse | +1.09% / +0.27% | +1.05% / -0.06% | +1.82% / -5.30% | -1.07% / -0.02% |
| Orientation 1 broad | +1.19% / +0.92% | +1.70% / +0.50% | +1.78% / +12.19% | -1.45% / -0.93% |
| Orientation 1 split boundary | -14.43% / -14.14% | -13.97% / -15.20% | -13.74% / -32.40% | +16.59% / +17.80% |

The eight classes met the predeclared control thresholds. Clustered shapes improved QPS by 101.1–107.8% (2.011–2.078×), with P95 reductions of about 50.3–52.1%; split boundary shapes improved QPS by 16.6–18.4%, with P95 reductions of roughly 14.0–15.2%. Sparse and broad controls had QPS losses up to 2.16% and P95 regression up to 1.87%, within the 5% bounds. Broad-control P99 increased as much as 12.19% in one pair (131.47 vs 117.19 microseconds); P99 was reported, not part of the predeclared P95/QPS gate. This residual tail behavior must not be hidden or treated as uniform improvement.

| Arm | Aggregate supervisor+native peak RSS MiB | Guard elapsed s |
|---|---:|---:|
| 1 OFF | 50.41 | 8.987 |
| 2 ON | 50.45 | 7.562 |
| 3 ON | 50.25 | 7.549 |
| 4 OFF | 50.55 | 9.004 |

RSS is aggregate supervisor plus native peak, not native-only heap usage; approximately flat for these measured arms. This is a controlled internal single-worker synthetic read test. No universal graph/database, hardware, HTTP, durable/WAL, writes, concurrent readers, or production throughput claim. These measurements predate the current B1 integration and are not a measurement of the new source. Do not add these gains to exact-degree gains. A separate combined degree+DCC experiment, [workflow run 52687803826](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52687803826), completed every receipt and guard but passed only seven of eight performance controls: OS sparse P95 increased 55.02% in one matched pair, and P99 increased roughly 47–50% in both. That combined default was not promoted. This DCC-only candidate excludes the degree shortcut and requires a fresh matched qualification on the exact current source before promotion.

For source-level comparison builds, this DCC-only code supports explicit
compile definition `TRIPLEBIT_DISABLE_MEMORY_DOMAIN_CHUNK=1` to select
its original fallback path. Apply the definition uniformly to all
translation units and linked correctness fixtures. Ordinary builds leave
this disable flag absent. This is an internal build control for
qualification, not a runtime query option. Existing optional frozen
dictionary, endpoint posting and B1 fusion flags are unchanged.
