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

## Same completed work under concurrent writes

The isolated read improvement does **not** imply a shorter tail during
sustained writes. A separate open-loop comparison on the same host used
one explicitly selected named graph and a three-pattern read that checks
the point and both ends of a write's epoch. The baseline was
`e772579ce135a92ad69617428adc33ba7b3b6332` and buffered reader
`ab52f1c580e8f27ef73e8d692bcdaaba3f43aa71`, both Release. Each run copied
the same committed files at 512 segments (16,384 static points plus
eight epoch triples) and accepted one durable write per second and six
reads per second. No checkpoint ran during a measured window. Each
120-second leg completed all 720 reads and 120 writes: no skipped slots
or rejected updates. Reopening each copy yielded the same 16,512
N-Quads, all 120 durable write witnesses, and the same three graph
entries, including the empty graph. End depth was 632 segments.

| Both variants completed the same work | Baseline read p95 | Buffered read p95 |
| --- | ---: | ---: |
| Baseline first | 303.830 ms | 304.297 ms |
| Buffered first | 288.591 ms | 283.057 ms |

The end-to-end read p95 moved in opposite directions in the two test
orders. That is not a repeatable material gain under this read/write
schedule. It does not explain the bottleneck, measure saturation, or
establish a production latency bound. An unscoped short pilot missed read
slots and is not a latency comparison. An interrupted reverse execution
was discarded in full and retried in the same order on the unchanged
starting seed, without mixing runs into a single pair.

To reproduce this scope and acceptance protocol with same-host binaries:

```sh
taskset -c 1 python3 tests/benchmark_managed_wal_mixed.py \
    "$BASE/build/triplebit" "$CAND/build/triplebit"
```

Choose an available logical CPU. The program returns one JSON record per
order with offered/completed counts and the full receipt lists. Only
compare latency if both records show `matched_load: true`. `--smoke`
checks correctness with a small synthetic run and is not a timing sample.

## Keep two frequently used terms in the same set

The managed buffered reader can repeatedly evict a hot term when two exact
lexical keys hash to the same slot. Give that path 16 two-way sets rather
than 32 direct slots. It still holds 32 short terms for one replay only,
checks the entire key and positive ID, and stays inside the existing
scratch allowance. It does not share views, cache failures, skip segment
validation or alter the unbuffered read and writer paths in that reader experiment.
The later [managed writer cache comparison](p2-managed-writer-paired-replay.md)
measures the separately scoped writer change.

In the collision fixture, two frequently used keys displaced one another
8,191 times during a single 512-segment replay with the old layout on
this Linux build. Other dictionaries, graph shapes and hash libraries
need not have that collision. With non-instrumented Release builds on one
logical AMD EPYC 7763 CPU and ext4, warm loopback read p95 was:

| Comparison | Forward p95, base → candidate | Reverse p95, base → candidate |
| --- | ---: | ---: |
| Zero WAL | 1.51 → 1.39 ms | 1.25 → 1.30 ms |
| Low-collision 512-segment control | 10.97 → 11.12 ms | 12.17 → 10.50 ms |
| Repeated-key collision, 512 segments | 132.00 → 13.16 ms | 121.50 → 12.37 ms |
| Repeated-key collision plus sustained writes | 273.55 → 40.51 ms | 280.11 → 37.75 ms |

The baseline was
[649a9a7](https://github.com/oeljeklaus-you/TripleBit/commit/649a9a775fd60da01fe11b7e62fbd4fce6c1c429).
The frozen loops each measured 48 requests per build and order after
warmup and compared their full query rows and reopened datasets. The
zero and collision runs used the same named graph and exact witness
query. The low-collision control used the related point/group join on a
separate existing frozen graph with the same number of WAL segments.

The fixed mixed windows each started on a byte-identical 512-segment
seed with 16,384 static points and eight epoch triples, used six scoped
reads and one bounded durable update per second for 60 seconds, and ran
no checkpoint. All builds completed all 360 reads and 60 writes in each
leg. Both reopened the exact same 16,452 N-Quads, three graph entries
including the empty graph, and all 60 committed write receipts. There
were no missed slots or rejected requests. The existing command above
repeats this workload shape with its default 120-second window.

The collision case shows a benefit in this workload, not a generalized
latency guarantee, saturation result or a multicore production result.
