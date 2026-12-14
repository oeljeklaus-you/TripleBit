# Managed disk reads at increasing WAL depth

A managed read opens a fresh version under its reader pin. That is
different from joining triples in an already opened view. This probe
separates native open time from query execution, and separately measures
real loopback HTTP end to end. The queries use only one active named
graph; the fixture also registers an empty graph and the default graph.

Generate 0, 64, 256 and 512 genuine durable WAL segments by alternating
eight values and returning to the same values at each measured depth.
Every frozen catalog has the same 16,394 N-Quads and base snapshot file
hashes. The harness verifies the entire catalog before measuring,
compares full result bags for an IRI point lookup and a three-pattern
join, and checks that neither variant changes the frozen files.
Each native comparison uses one process per block, exchanges the
variant order between blocks, and warms both query shapes before timing.
The loopback comparison reuses two read-only endpoints and alternates
requests; it does not measure concurrent write admission.

To reproduce on Linux, build the baseline
[e772579](https://github.com/oeljeklaus-you/TripleBit/commit/e772579ce135a92ad69617428adc33ba7b3b6332)
and candidate with the same Release settings, with `BASE` and `CAND`
set to their checkout paths:

```sh
for tree in "$BASE" "$CAND"; do
    c++ -std=c++20 -O3 -DNDEBUG -I"$tree/include" "$CAND/tests/p2_wal_read_depth.cpp" \
        "$tree/build/libtriplebit_core.a" -lpcre2-8 -lcrypto -pthread -o "$tree/build/wal-read-depth"
done
taskset -c 1 python3 "$CAND/tests/benchmark_managed_wal_read_depth.py" \
    "$BASE/build/triplebit" "$CAND/build/triplebit" "$BASE/build/wal-read-depth" "$CAND/build/wal-read-depth"
```

Repeat with `--reverse` for opposite depth and variant order. Choose an
available logical CPU. Add `--smoke` only to check result parity quickly,
not to report latency.

## Recorded observations

Warm single logical CPU, AMD EPYC 7763, Linux/ext4 and 64 MiB per graph.
Two opposite orders used 60 measured samples per shape and variant,
with the exact same frozen files within each comparison. In the original
baseline, fixed one-graph point reads spent about 0.018, 1.52, 6.05 and
11.52 ms median opening at 0/64/256/512 segments, respectively; once
opened, execution remained under 0.10 ms median. A separately instrumented
512-segment baseline reported median per-read sums of about 0.79 ms
opening segment files, 0.49 ms header processing, 9.35 ms parsing and
applying batches (including batch reads), and 0.27 ms finishing and
closing segments. Those sums are diagnostic, not comparative timings.

At 512 segments:

| Metric | Forward p95, base → candidate | Reverse p95, base → candidate |
| --- | ---: | ---: |
| Fresh one-graph view open, point shape | 21.04 → 14.48 ms | 16.81 → 9.03 ms |
| Scoped HTTP point | 16.51 → 13.09 ms | 16.97 → 12.89 ms |
| Scoped HTTP three-pattern join | 16.57 → 12.63 ms | 17.30 → 11.75 ms |

A separate zero-segment control of 160 paired samples per order placed
the HTTP point median at 0.91–0.92 ms for both builds and the join median
near 1.0 ms, with p95 differences within about 0.04 ms. The comparison
does not establish cold storage, saturation capacity, or improved
fixed-offer read/write throughput.

The managed indexed reader now feeds its already length-bounded canonical
WAL batch buffer to the existing tokenizer directly. It does not cache
a managed view across requests, change budget checks or lexical rules,
use a different parser grammar, relax checksum/version/truncation
checks, or change durability. Standalone and write opens keep the
previous stream path.
