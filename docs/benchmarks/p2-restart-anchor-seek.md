# Restart-anchor seeks in compressed blocks (2026-12-25)

## Scope and correctness

The existing cursor's binary search at arbitrary row ordinals repeatedly
decoded up to eight varint pairs per comparison. Its exact-pair path
separately searched the two end points. Search only restart anchors (one
pair per comparison), then scan no more than the bracketing restart group;
for both endpoints bound, seek the lexicographically ordered pair and
confirm it directly. Pair uniqueness follows from the resident graph's
sorted, deduplicated buckets and the bounded reader's strictly ordered
chunk validation. Both SO and OS use the same mechanism. No storage
format, checksum coverage, WAL overlay, planner, cache, or memory-budget
changes; the finishing scan and comparisons retain exact decoded-byte
accounting. Disk block loading and validation continue unchanged.

The native engine regression tests include a new synthetic triple-set
oracle for selected SO/OS probes, present/missing exact pairs with existing
terms, variable predicates, small and partial restart groups, duplicate
input, repeated keys across chunks, multi-pattern gates, and pinned views
before and after committed deletes/inserts and checkpoint. A dense 1,024
two-byte-pair resident block's ASK returned true with 226 baseline versus
50 candidate checked decoded bytes; the fixture checks <=64 bytes rather
than wall-clock latency. Candidate full native engine tests, all 71 public
CLI command-surface tests and the full managed dataset CLI test passed.
Focused real source HTTP exercise/concurrent-client, bound comparison,
OPTIONAL and property-path tests also passed; the entire HTTP/installed
suite was not run in this isolated candidate.

## Same-host experiment

Base native source is the exact published main `852e54866fdcb342e985e583971747405abfd9ab`;
candidate changes only `src/storage/scan.cpp` in the native engine.
Both worker binaries link the same native objects except the candidate
cursor object, compiled by GCC with `-O2 -std=c++20`. Worker hashes:

- Baseline: `e401ba924274013902dbcdae9eba29ae0bfb34a349c88023064eeb70fd8e0e2c`
- Candidate: `5e13f3f14534a95f873d8ce16effb89f3cecab4e53f6a5644fcfcaaf58377150`

Two independent immutable synthetic snapshots include 3 triples per point
plus two 1,033-neighbor skewed hubs and one tiny control:
68,067 triples (SHA-256 `5cda823f1d98840f832f6263fefdaaf754fb5bb9b9785ddd4c805bb20925ff24`)
and 1,001,067 triples (SHA-256 `7f9a2d0fcf54b96402b61055743abbe19227ed34e4ddd3e9cf51941386d4abcc`).
They remained byte-identical after both variants and modes.
Two resident stores or two pinned disk readers with 64 MiB workspace
are retained for each comparison. The two requests run strictly serially;
same anchors, expected results, alternating first arm, two reversed startup
orders, and alternating hot and dispersed keys per shape. Both processes
and the driver pinned to CPU 4 of the same shared Linux AMD EPYC host.
No other project timing or build was run concurrently; the host itself is
not exclusive. No external network, physical-device or HTTP measurement.

The worker parses before timing; the interval covers native Store query
execution and result collection, excludes subprocess startup, dataset
opening, query parsing, presentation and pipe transfer. Every one of
128,000 timed results, 8,960 warmups and 5,120 separately profiled
diagnostic results matched the generated exact result bag. The driver
checks the returned rows rather than comparing only counts/digests.

## Latency (µs)

Each cell lists p50 / p95 / p99 in microseconds (1,000 samples per
shape, arm and order). p99 can reflect host scheduling, and the tiny
unchanged control highlights timing variability. Decoded bytes below are
summed over a separate 80-query untimed diagnostic arm. This is decoded
cursor work (including seek work), **not bytes read from storage**.

### 68,067 triples

|Mode|Shape|Baseline A/B|Candidate A/B|Baseline B/A|Candidate B/A|Decoded bytes (base→candidate)|
|---|---|---:|---:|---:|---:|---:|
|resident|point_so|7.46/13.29/55.66|6.98/14.36/340.60|7.58/31.69/477.43|6.84/14.59/292.75|16,389→6,819|
|resident|point_os|6.55/13.36/203.48|6.22/10.90/49.97|6.71/17.10/423.92|6.06/13.22/175.20|16,406→6,819|
|resident|pair_present|4.19/11.28/295.71|3.53/8.86/52.56|4.35/10.63/113.94|3.73/10.57/268.89|18,529→5,099|
|resident|pair_missing|3.98/9.97/173.90|3.39/7.46/21.08|3.97/12.12/439.22|3.37/10.61/262.58|16,389→4,045|
|resident|multi_pattern|18.45/62.55/834.09|15.81/62.14/677.81|18.87/164.03/711.67|16.25/66.41/570.73|88,399→28,935|
|resident|skew_pair_so|5.64/11.38/91.45|4.76/9.87/249.17|5.77/11.83/297.20|4.84/9.65/60.70|28,431→7,442|
|resident|skew_pair_os|4.49/10.29/308.71|3.31/7.44/51.37|4.13/9.93/113.32|3.57/8.21/187.84|28,431→7,442|
|resident|tiny_control|4.11/8.37/124.32|3.94/7.92/53.25|4.33/7.88/71.42|3.89/8.45/249.07|320→320|
|disk|point_so|66.75/520.17/2061.96|66.70/699.17/2231.88|71.47/470.40/2157.71|69.86/505.34/1941.39|16,389→6,819|
|disk|point_os|63.81/639.20/2087.26|62.39/592.59/1990.91|66.62/343.94/1534.04|64.97/464.34/1750.06|16,406→6,819|
|disk|pair_present|72.13/726.41/2298.34|70.80/659.83/1471.17|84.85/654.41/1712.65|75.45/652.84/1591.99|18,529→5,099|
|disk|pair_missing|68.62/579.64/1450.69|66.56/699.87/2270.40|77.98/646.76/1787.63|75.84/794.17/2251.55|16,389→4,045|
|disk|multi_pattern|189.96/1482.22/3203.01|188.64/1469.70/3089.95|216.28/1401.89/2743.03|207.05/1479.54/3280.26|53,464→17,017|
|disk|skew_pair_so|85.99/666.52/2176.17|81.76/616.68/1508.50|92.90/684.68/2109.55|93.71/749.24/2740.50|28,431→7,442|
|disk|skew_pair_os|75.26/724.05/1910.51|73.84/702.94/2137.78|87.89/704.41/1955.85|82.63/580.63/2335.14|28,431→7,442|
|disk|tiny_control|39.29/427.16/1228.38|38.53/418.33/1381.42|41.71/295.44/1619.10|40.64/409.75/1238.89|320→320|

### 1,001,067 triples

|Mode|Shape|Baseline A/B|Candidate A/B|Baseline B/A|Candidate B/A|Decoded bytes (base→candidate)|
|---|---|---:|---:|---:|---:|---:|
|resident|point_so|7.52/11.16/100.53|7.06/11.07/116.12|7.59/16.22/164.01|7.12/14.79/210.26|17,229→7,144|
|resident|point_os|6.68/11.24/63.17|6.26/10.00/86.95|6.77/16.44/191.98|6.32/12.98/357.97|17,246→7,144|
|resident|pair_present|3.92/7.83/69.61|3.23/6.86/14.19|3.96/10.18/149.12|3.21/8.15/43.79|19,453→5,295|
|resident|pair_missing|4.08/7.26/53.65|3.50/6.58/53.85|3.97/7.58/65.08|3.46/7.86/98.23|17,229→4,212|
|resident|multi_pattern|17.39/68.06/165.88|15.04/55.73/172.55|17.71/94.33/329.22|15.30/60.70/324.53|92,851→30,173|
|resident|skew_pair_so|5.00/7.79/111.62|4.29/7.00/80.29|5.04/9.01/100.32|4.45/8.29/136.94|28,431→7,442|
|resident|skew_pair_os|3.54/6.43/83.29|2.74/5.13/39.14|3.55/8.63/82.74|2.81/6.06/39.48|28,431→7,442|
|resident|tiny_control|3.35/5.46/51.49|3.51/5.73/14.29|3.62/6.57/122.30|3.58/6.71/56.05|320→320|
|disk|point_so|78.05/449.78/1144.52|76.56/409.83/1178.97|75.14/468.02/2254.66|73.12/557.00/2119.31|17,229→7,144|
|disk|point_os|76.46/434.91/1420.62|77.80/440.75/2083.58|74.80/527.93/1716.05|71.86/475.78/1441.66|17,246→7,144|
|disk|pair_present|90.66/472.50/1813.12|89.04/445.86/1587.29|87.63/523.11/1655.77|84.07/388.41/1045.78|19,453→5,295|
|disk|pair_missing|83.52/420.60/1580.46|82.28/408.73/1329.03|83.26/470.49/1610.18|80.19/399.13/1454.33|17,229→4,212|
|disk|multi_pattern|231.61/873.12/3000.95|227.91/934.00/2394.47|226.70/987.94/3002.80|218.82/955.15/2906.37|56,152→17,734|
|disk|skew_pair_so|87.28/440.80/2028.51|87.71/384.56/1575.73|86.57/417.71/1706.01|85.04/406.19/1359.68|28,431→7,442|
|disk|skew_pair_os|84.37/393.00/1178.63|83.74/403.85/998.13|85.14/443.37/1553.63|81.88/426.06/1576.43|28,431→7,442|
|disk|tiny_control|44.98/287.33/1485.98|45.15/237.36/791.71|44.70/220.96/604.92|44.00/215.59/1357.83|320→320|

## Interpretation

All 28 targeted resident query medians (seven indexed shapes, two scales,
two orders) improved. On 1,001,067 triples the exact present pair's p50
fell 3.92→3.23 and 3.96→3.21 µs (17.6%/18.9%), while the multi-pattern
p50 fell 17.39→15.04 and 17.71→15.30 µs (13.5%/13.6%). Its p95
68.06→55.73 and 94.33→60.70 µs (18.1%/35.7%) also improved in both
orders. One-endpoint medians improved around 6–7% on that graph, not
hundreds of times. The million resident exact-pair profile consumed
19,453→5,295 bytes (-72.8%) and the multi-pattern profile 92,851→30,173
bytes (-67.5%); the tiny one-row control retained identical work.
Resident p95 improved in 26 of 28 targeted observations, but p99 was
mixed. In pinned disk mode the same seek work decreases and the number
of block reads is unchanged; median changes are much smaller and
some p95 observations regress. No claim of a generalized disk-tail,
HTTP, write or concurrent throughput improvement. Deterministic work
reduction, exact regressions and consistent resident medians justify
the narrowly scoped cursor optimization.

## Reproduction

Build baseline and candidate with the same native build settings (no
external engine or network dependency). For example with the Makefile:

```sh
# BASE and CAND are clean checkouts before/after the cursor change.
# Use the same worker source in both builds; the benchmark worker emits actual
# native results but is not a distributed service or product executable.
WORK=/tmp/tb-restart-seek
mkdir -p "$WORK"
make -C "$BASE" BUILD="$WORK/base" "$WORK/base/triplebit"
make -C "$CAND" BUILD="$WORK/cand" "$WORK/cand/triplebit"
c++ -O2 -std=c++20 -I"$CAND/include" -c \
  "$CAND/tests/benchmark_restart_anchor_seek.cpp" -o "$WORK/worker.o"
for arm in base cand; do
  c++ -O2 -std=c++20 "$WORK/worker.o" \
    $(find "$WORK/$arm/src" -name '*.o' -not -path '*/cli/*' | sort) \
    -pthread -lcrypto -lpcre2-8 -o "$WORK/worker-$arm"
done
taskset -c 4 python3 "$CAND/tests/benchmark_restart_anchor_seek.py" \
  "$WORK/base/triplebit" "$WORK/worker-base" "$WORK/worker-cand" \
  --points 22000 --points 333000 --samples 1000 --warmup 70 \
  --diagnostic-samples 80 --output "$WORK/paired.jsonl"
```

Raw paired samples and diagnostic work: [p2-restart-anchor-seek.jsonl.gz](p2-restart-anchor-seek.jsonl.gz).
