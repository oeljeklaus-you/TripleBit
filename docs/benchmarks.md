# Benchmarks

The local benchmark exercises TripleBit with a deterministic synthetic graph.
Each generated unit contains `<uI> <p> <vI>`, `<uI> <q> <wI>`,
`<vI> <r> <wI>` and `<wI> <s> <uI>`, with a distinct integer `I` per
unit. This graph is useful for regressions. The paper's LUBM, UniProt and
BTC datasets and results are separate workloads.

Recent [sustained single-node reliability evidence](benchmarks/p3-sustained-grid-pilot.md)
records the distinct exact 1M compact-grid, 120-write/4,423-read HTTP run
with periodic checkpoints, and preserves the failed initial 10M checkpoint
under the declared time budget. The separate [2.2M paced sustained qualification](benchmarks/p3-sustained-grid-2m2-qualified.md) passed on predecessor `b0a9374` with 120 exact receipts, 4,640 measured read HTTP requests (including metadata and expected stale 409s), four checkpoints with reader overlap, and exact full RDF verification. It does not establish maximum throughput, an overlap P95/P99 effect, or recovery at that scale. The independent [explicit managed retention qualification](benchmarks/p3-managed-retention-qualification.md) on `3124323` verified quiescent vacuum and backup-cut restoration with 200K and 2.2M base triples, not uninterrupted sustained workload recovery or physical disk savings. A separate [current-main fixed 10M initial checkpoint qualification](benchmarks/p3-checkpoint-10m-initial-qualified.md)
completed the checkpoint and exact full RDF export/verify under the same
64 MiB / 120 s bounds; a separate [10M staged recovery qualification](benchmarks/p3-checkpoint-10m-staged-recovery-qualified.md) passed on predecessor `b0a9374` with exact full RDF and backup-cut receipt restoration after named-only appends. The distinct [10M paced sustained finite-membership qualification](benchmarks/p3-sustained-grid-10m-finite-qualified.md) also passed on `b0a9374` (120 receipts, 5,248 measured read HTTP requests including metadata/stale pins, four dual-graph checkpoints, exact 10M initial/final RDF); the original sorted-run outcome remains preserved. No repeatable cross-host speedup or maximum throughput is established. These are
synthetic qualification results, not a competitive throughput or
production-capacity claim. The [exact Linux package upgrade/rollback qualification](benchmarks/p3-linux-package-upgrade-qualification.md) records installed artifact correctness, not query or deployment performance. The [previous Linux package qualification](benchmarks/p3-linux-package-current-qualification.md) separately passed all six guarded stages on exact unreleased CI artifact `bafd411` (Debian 13 x86-64). The [new `7476d01` package qualification](benchmarks/p3-linux-package-7476d01-qualification.md) passed eight stages on the same target, including both installed HTTP fixes and the original-backup rollback. The [exact `ea24dd4` Linux package qualification](benchmarks/p3-linux-package-ea24dd4-qualification.md) subsequently passed ten installed-artifact stages including strict AVG native/HTTP/SDK checks on Debian 13 x86-64. The [optional RDF parser qualification](benchmarks/p3-optional-rdf-offline-source-qualification.md) separately records local source-only and hosted installed profiles with distinct parser pins. The [fixed-arrival HTTP tail diagnostic](benchmarks/p3-http-fixed-arrival-diagnostic.md)
completed four same-runtime schedules, but negative overlap sample floors
were not met and matched directions differed. Its offered-denominator
whole-window percentiles are descriptive, not a maintenance speedup. A [separate replicated overlap diagnostic](benchmarks/p3-replicated-overlap-refusal-hold.md) stopped during the second arm at a 503 cache-header contract violation; a separate deterministic refusal correctness regression verified the narrow header remedy, with the original stopped study preserved. A [separate post-fix replicated diagnostic](benchmarks/p3-replicated-overlap-postfix-hold.md) on `bafd411` subsequently completed all 12 arms and all 24 event/stratum floors; finite pooled P95 is descriptive only, with mixed directions, eight typed pin busy controls and insufficient pooled P99 still holding tail qualification. A [supplementary post-checkpoint analysis](benchmarks/p3-post-checkpoint-read-diagnostic.md) uses matched post-command slots from that same ledger, not an additional test or causal speedup. A [separate private native read-phase attribution](benchmarks/p3-private-native-read-phase-attribution.md) reconciled all 520 synthetic responses and found full data fingerprinting consumed 95.12% of aggregate steady active-WAL worker-frame CPU in that instrumented run. This is attribution, not a public optimization or HTTP tail qualification. Two [separate private native subphase diagnostics](benchmarks/p3-private-native-subphase-diagnostics.md) each reconciled 20 exact responses; neither the ascending cold-replay hint nor a 32 KiB fingerprint read buffer met its predeclared evidence criterion. Both remain held; no product change.

Separate correctness evidence, not performance benchmarks: the [active-WAL checked-base descriptor qualification](benchmarks/p3-active-wal-descriptor-qualification.md)
records the deterministic replacement refusal and existing WAL/backup regressions,
while preserving the local full-engine compile HOLD. The [restricted synthetic v1 runner qualification](benchmarks/p3-synthetic-v1-pilot-runner-qualification.md)
records the bounded three-epoch exact synthetic and recovery checks; the [held-out fictional commercial workflow qualification](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md)
independently checks 96 fictional orders, four graphs, 17 reads plus six warmups,
two recorded writes and exact backup-cut recovery on public `4950d16`.
Neither fictional fixture is representative customer or performance acceptance.
The [fixed-record checkpoint spill candidate](benchmarks/p3-checkpoint-fixed-record-hold.md) passed the 200K mixed-predicate paired sorting gate but remains HOLD after one single-predicate checkpoint total regressed beyond the predeclared bound. No runtime change was admitted.
The [macOS receipt GET busy fixture qualification](benchmarks/p3-macos-receipt-get-busy-fixture-qualification.md) records the test-only recovery acceptance correction and exact branch/main outcomes. The [fixed-length HTTP request qualification](benchmarks/p3-http-fixed-length-request-qualification.md) records defensive framing validation, 24 refused and 13 ordinary local HTTP cases, exact data/receipt recovery and branch/main CI. Neither establishes production security, capacity or performance.

The separate [4df89fb Linux package qualification](benchmarks/p3-linux-package-4df89fb-qualification.md)
records ten installed stages; the [4950d16 Linux package qualification](benchmarks/p3-linux-package-4950d16-qualification.md)
records four actual installed stages and byte-identical runtime contents, not a new release or performance claim. The [exact eedd69c Linux CI package qualification](benchmarks/p3-linux-package-eedd69c-qualification.md) verifies the actual installed wheel and native executable, fixed-length HTTP controls, exact backup recovery and original v0.14.0 receipt-free backup upgrade/independent rollback; it is not a new formal release, broad compatibility or production certification.
The [exact d01f18f Linux CI package qualification](benchmarks/p3-linux-package-d01f18f-qualification.md)
adds actual installed Doctor, wheel, receipt and backup checks with exact
artifact identity. It is functional qualification, not a new performance
measurement or public release.
The [current-runtime 10M finite-grid qualification](benchmarks/p3-current-10m-finite-grid.md) passed one independent paced synthetic trial using the exact verified eedd69c native package and runtime-equivalent 4590580 HTTP source (120 committed writes, 5,388 measured read HTTP requests including metadata and 9 expected stale pins, four checkpoints, exact initial and final 10M RDF). Read and write latency percentiles have explicit limits; not saturation throughput or long-term production certification.

中文：独立正确性证据（非性能测试）：[活跃 WAL 基础描述符绑定验收](benchmarks/p3-active-wal-descriptor-qualification.md)保留本机完整引擎编译 HOLD；
[受限合成 v1 试点工具验收](benchmarks/p3-synthetic-v1-pilot-runner-qualification.md)及[独立虚构商业工作流验收](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md)分别验证受限三阶段恢复和独立96个虚构订单、四张图、
17次读取及6次预热、两笔记录写入与精确备份切点恢复。不代表真实客户业务或性能验收。

## Reproduce

Run from the project root with a C++20 compiler, GNU Make and Python 3.

```sh
make build/triplebit_bench
bench_dir=$(mktemp -d)
python3 tests/generate_benchmark.py 250000 > "$bench_dir/graph.nt"
build/triplebit_bench "$bench_dir/graph.nt" "$bench_dir/graph.tb"
```

To compare worker counts, pass `1`, `2`, `4` or `8` as the third argument
and use a new snapshot path per run. The full scan is eligible for parallel
decoding. The point, star and cycle workloads continue to use the serial
executor.

The benchmark accepts a new output path. The build measurement includes
text parsing, deduplication, encoding and in-memory indexing. Save measures
snapshot serialization and file and directory sync. Open measures reloading,
validation and index reconstruction immediately after save, with no cache
flush. Query parsing happens before timing. Each query runs once to warm up
and count an initial result, then reports the mean wall time over five runs.
Query timings include result callbacks that count rows and exclude formatting
and CLI I/O.

## Workloads and expected results

Compare the reported row counts against this table for 250,000 units. The
benchmark itself checks that the counts remain stable between iterations.

| Workload | Query | Expected rows |
| --- | --- | ---: |
| Full scan | `SELECT * { ?s ?p ?o }` | 1,000,000 |
| Point lookup | `SELECT * { <u500> <p> <v500> }` | 1 |
| Star join | `SELECT * { ?u <p> ?v . ?u <q> ?w }` | 250,000 |
| Cycle join | `SELECT * { ?u <p> ?v . ?v <r> ?w . ?w <s> ?u }` | 250,000 |

The generator and driver live in [generate_benchmark.py](../tests/generate_benchmark.py)
and [benchmark.cpp](../tests/benchmark.cpp). For comparisons, record the
TripleBit revision, hardware, filesystem, OS, compiler flags, dataset and
whether the cache was warm. The shipped workload measures steady-state
in-process queries and one build, save and open per invocation.

## Reference run

One run on macOS 26.3.1 arm64 with Apple Clang 21 and `-O2`, using the
250,000-unit graph. Results are wall-clock measurements on the local host.

| Metric | Result |
| --- | ---: |
| Build and index | 627.0 ms |
| Durable save | 136.7 ms |
| Snapshot size | 15,880,597 bytes |
| Open and rebuild indexes | 352.6 ms |
| Full scan | 19.3 ms |
| Point lookup | 2.1 μs |
| Star join | 15.5 ms |
| Cycle join | 319.2 ms |

## Parallel full-scan run

The same 1,000,000-triple synthetic workload on macOS arm64 with
Apple Clang 21 and `-O2`. Each value is the mean of five warm queries
in one benchmark invocation per worker limit. The callback counted all
1,000,000 rows. These measurements exclude CLI formatting and output.

| Worker limit | Full scan |
| --- | ---: |
| 1 | 19.16 ms |
| 2 | 12.37 ms |
| 4 | 12.80 ms |
| 8 | 12.19 ms |

The scan workers overlapped chunk decoding with serial result processing.
This run showed similar scan times from 2 to 8 workers. The star and cycle
queries in that run used the prior serial JOIN implementation.

## Parallel JOIN run

The following run used 25,000 units (100,000 triples) per graph on macOS
arm64 with eight logical CPUs. Each latency is the mean of five executions,
with 25,000 rows per JOIN. Divide that row count by elapsed seconds for
throughput. Peak RSS covers the benchmark process, including build and open.
Generate the skewed input with
`python3 tests/generate_benchmark.py 25000 --skew` to share one join hub
across 90% of units.

| Input | Workers | Star | Chain | Cycle | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Uniform | 1 | 2.72 ms | 2.81 ms | 51.22 ms | 53.5 MiB |
| Uniform | 2 | 13.72 ms | 13.21 ms | 26.88 ms | 53.1 MiB |
| Uniform | 4 | 7.98 ms | 8.59 ms | 14.50 ms | 53.0 MiB |
| Uniform | 8 | 7.92 ms | 7.75 ms | 11.33 ms | 53.0 MiB |
| Skewed | 1 | 2.83 ms | 2.89 ms | 60.41 ms | 38.8 MiB |
| Skewed | 2 | 15.74 ms | 15.71 ms | 31.45 ms | 39.0 MiB |
| Skewed | 4 | 8.43 ms | 8.48 ms | 16.36 ms | 39.1 MiB |
| Skewed | 8 | 7.30 ms | 7.48 ms | 11.68 ms | 39.6 MiB |

The cyclic query benefited from concurrent probes. The two-pattern star
and chain ran faster with the serial merge JOIN on these inputs.

## LUBM query correctness

Run the fixture suite from the project root after building the CLI.

```sh
python3 tests/lubm.py build/triplebit
```

It checks basic graph patterns adapted from LUBM Q1, Q2, Q9 and Q14 on a
small explicit N-Triples fixture. It also checks projected duplicates,
DISTINCT, and both ASK outcomes. SELECT rows are compared as multisets, so
row order is ignored and multiplicity is preserved. The fixture has
positive matches for both cyclic queries and includes edges that must be
rejected. It tests query correctness on asserted triples without OWL inference.

To check the same results against [Apache Jena TDB2](https://jena.apache.org/documentation/tdb2/tdb2_cmds.html),
pass the `bin` directory of a Jena binary distribution. Optionally supply
generator output converted to a single N-Triples file. When the file uses
another LUBM vocabulary namespace, supply it with `--ontology`.

```sh
python3 tests/lubm.py build/triplebit --jena-bin /path/to/apache-jena/bin
python3 tests/lubm.py build/triplebit --jena-bin /path/to/apache-jena/bin --data /path/to/lubm.nt
```

[LUBM query definitions](https://swat.cse.lehigh.edu/projects/lubm/queries-sparql.txt)

## Official UBA data: asserted LUBM queries

This opt-in run uses the [Lehigh University UBA 1.7 generator](https://swat.cse.lehigh.edu/projects/lubm/),
not the small LUBM-shaped fixture. It generates one and two universities
with starting index and seed both zero. It checks the complete result bags
for the published Q1, Q2, Q3 and Q14. The only query edits fix two missing
IRI brackets and comma-separated SELECT variables in the source text.

Apache Jena TDB2 5.4.0 loads the same frozen N-Triples as TripleBit and
serves as a correctness oracle, not a timed competitor. At one university
the bags must also match Lehigh's [published answers](https://swat.cse.lehigh.edu/projects/lubm/answers.htm)
for all four queries. Q2 has no matches at either measured size, so it tests
the empty result of a cyclic join, not the cost of emitting cyclic matches.
The synthetic Q2 and Q9 fixtures below still cover positive cyclic matches.
No ontology is loaded and no reasoning is applied. This is not a complete
LUBM score or a BSBM result.

Use the Jena 5.4.0 distribution verified with the SHA-512 already pinned in
[CI](../.github/workflows/ci.yml). Use a Jena-compatible Java installation,
Python 3 and a POSIX sort. Download the official inputs to a scratch
directory; the driver checks their fixed SHA-256 digests before using them.
It does not download or execute other tools from the network. Do not place
the external archive or answer copies in the source tree.

```sh
set -e
inputs=/path/to/scratch/lubm-uba-inputs
mkdir -p "$inputs" /path/to/scratch/lubm-uba-work
source_url=https://swat.cse.lehigh.edu/projects/lubm
for file in uba1.7.zip queries-sparql.txt answers_query1.txt answers_query2.txt answers_query3.txt answers_query14.txt; do
  curl -fLSs "$source_url/$file" -o "$inputs/$file"
done
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit lubm_scale
TMPDIR=/path/to/scratch/lubm-uba-work \
  python3 tests/lubm_uba.py build/triplebit build/lubm_scale \
  --inputs "$inputs" --jena-bin /path/to/apache-jena-5.4.0/bin \
  --disk-mib 1 --samples 20
```

The driver gives each generated RDF/XML document a deterministic base URI
on a temporary copy, so relative ontology header subjects keep separate
identities without incorporating temporary paths. RIOT then converts
the files to N-Triples and byte-sorts and deduplicates them. Both the unique
triple count and the input SHA-256 must match the expected values;
both readers open the same built snapshot and its SHA-256 must survive
the measurements.

The native sampler warms each open snapshot once, then measures full
lexical result delivery with eager-first and disk-first orders. JSON
records load and open times separately, p50/p95/p99, bytes and peak process
RSS. Output printing and result checking are outside measured execution.
Disk workspace is not the process RSS; warmed reads do not describe cold
storage or concurrent workloads. The number of universities and exact
input digest, not just the benchmark name, identify the dataset.

### Sample: one CPU, two official generated scales

This run used Linux x86-64 (AMD EPYC 9V45, one pinned logical CPU),
GCC 14.2 Release, ext4, 20 warm samples in each mode order and a
1 MiB configured disk workspace. The 100,573- and 230,129-triple
snapshots were 5,951,341 and 13,535,847 bytes respectively. Ranges
span the two mode orders, not confidence intervals.

| Universities | Query | Rows | p95 ms, eager / disk | Peak MiB RSS, eager / disk |
| ---: | :--- | ---: | ---: | ---: |
| 1 | Q1 | 4 | 0.004 / 0.151–0.152 | 17.53–17.59 / 4.32–4.33 |
| 1 | Q2 | 0 | 0.019–0.025 / 0.583–0.694 | 17.59 / 4.32–4.34 |
| 1 | Q3 | 6 | 0.004 / 0.194–0.244 | 17.59 / 4.32–4.33 |
| 1 | Q14 | 5,916 | 0.301–0.309 / 3.427–3.443 | 18.54–18.57 / 5.90–5.91 |
| 2 | Q1 | 4 | 0.004 / 0.137–0.279 | 33.69 / 4.33–4.34 |
| 2 | Q2 | 0 | 0.248–0.282 / 9.668–12.079 | 33.64–33.70 / 4.37–4.39 |
| 2 | Q3 | 6 | 0.004–0.011 / 0.193–0.196 | 33.69 / 4.32 |
| 2 | Q14 | 13,559 | 0.793–0.821 / 7.490–7.845 | 36.20–36.26 / 8.13–8.14 |

The joins with fixed course or author (Q1/Q3) return only a few rows.
Q14 shows the different trade-off for a much larger result: at two
universities disk mode used less driver memory, with higher warm
latency. Neither statement ranks engines or sets service expectations.

## BSBM Explore read-only slice on loopback

This test generates 100 and 1,000 products using the pinned
[BSBM Tools v0.2 release archive](https://sourceforge.net/projects/bsbmtools/files/bsbmtools/bsbmtools-0.2/bsbmtools-v0.2.zip/download).
The original generator writes N-Triples with `-fc` (materialized product
types); both engines receive the same bytes and perform no runtime
inference. Product search (Q1), product details (Q2), English reviews
(Q8) and offer links (Q11) come from the archive's original Explore
templates. The script binds one fixed case per template and scale. Q1
uses a type and two features of Product1 with a threshold of 500;
Q2 uses Product1, Q8 Product9, and Q11 Offer1. It does not use the
official mixed query driver or select the cases by timing.

The two HTTP servers must match [Jena TDB2](https://jena.apache.org/documentation/tdb2/tdb2_cmds.html)
on the complete RDF result bags before timing. Each engine's count must
also match the exact generated file; every warm sample is checked again.
Term type, lexical form, datatype, language and unbound values stay
distinct, except equivalent RDF 1.1 plain-string and language spellings.
For ordered queries the ordering-key sequence must also match; rows
with identical keys may be permuted. Jena is an untimed oracle.

For the supplied Linux x86-64 runner, use Java 21, Python 3 and verified
Apache Jena 5.4.0 (see the hash in [CI](../.github/workflows/ci.yml)).
Get the pinned archive and the matching
[Oxigraph release binary](https://github.com/oxigraph/oxigraph/releases/tag/v0.5.4).
The local runner checks both SHA-256 digests before use and does not fetch
external dependencies. An ext4 scratch directory avoids the OS's
potentially memory-backed default temporary directory.

```sh
set -e
work=/path/to/ext4/bsbm-work
mkdir -p "$work"
curl -fLSs 'https://downloads.sourceforge.net/project/bsbmtools/bsbmtools/bsbmtools-0.2/bsbmtools-v0.2.zip' \
  -o "$work/bsbmtools-v0.2.zip"
curl -fLSs 'https://github.com/oxigraph/oxigraph/releases/download/v0.5.4/oxigraph_v0.5.4_x86_64_linux_gnu' \
  -o "$work/oxigraph"
printf '439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2  %s\n' "$work/oxigraph" \
  | sha256sum -c -
chmod 0700 "$work/oxigraph"
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit
TMPDIR="$work" taskset -c 0 python3 tests/bsbm_reads.py "$work/bsbmtools-v0.2.zip" \
  --triplebit build/triplebit --oxigraph "$work/oxigraph" \
  --jena-bin /path/to/apache-jena-5.4.0/bin --samples 20
```

This measures POST through JSON parsing, using one serial client on
loopback and a new connection per request. TripleBit uses its standalone
disk-reader path with one worker and a 64 MiB workspace. Oxigraph uses
a newly loaded read-only disk store with no manual optimization step.
Each mode starts a fresh server, reads the count, and warms each query
once before collecting samples. The measurement orders are reversed;
there is no OS-cache flush. It is not an official BSBM score, update,
throughput, cold-storage, memory, or production comparison.

### Sample: one serial client on ext4

Both servers and the client ran on the same pinned logical CPU
(AMD EPYC 9V45, Linux x86-64; TripleBit GCC 14.2 Release). The pinned
inputs contained 40,377 and 374,911 triples. These are warm p95
ranges across two orders, with 20 samples per engine per order. Raw
nanosecond samples and p50 are in the runner's JSON output.

| Products | Query | Rows | TripleBit p95 ms | Oxigraph p95 ms |
| ---: | :--- | ---: | ---: | ---: |
| 100 | Q1 | 1 | 1.039–1.384 | 0.433–0.466 |
| 100 | Q2 | 19 | 4.774–4.911 | 0.916–1.100 |
| 100 | Q8 | 3 | 2.176–2.341 | 0.590–0.629 |
| 100 | Q11 | 10 | 0.921–1.019 | 0.387–0.428 |
| 1,000 | Q1 | 1 | 1.435–7.243 | 0.486–0.507 |
| 1,000 | Q2 | 23 | 5.790–5.858 | 0.959–1.041 |
| 1,000 | Q8 | 3 | 2.803–2.908 | 0.618–0.697 |
| 1,000 | Q11 | 10 | 0.930–1.209 | 0.336–0.444 |

Oxigraph was faster for each selected shape in this run. The product
details query (Q2) is a useful follow-up because it gathers many required
and optional properties of a single product, rather than returning a
large result. The reported latency includes server and client overhead;
it does not isolate the join implementation or predict other workloads.
The table above is from before the OPTIONAL change below.

### Small fixed OPTIONAL scans in Q2

The disk algebra evaluator now reuses a complete one-triple OPTIONAL scan
when the subject and predicate are fixed and the object is still unbound.
It keeps at most eight fully read probes of up to eight object IDs each, in
the same evaluator and graph. Empty scans are reusable; broad or partially
read scans are not. Each input row still performs its own binding checks,
filters and unmatched-row fallback.

Before/after against `46ac8b8`, same two files, one worker, 64 MiB disk path
and one pinned CPU. Each pair alternated the two builds; 30 warm pairs per
shape after five warmups. The complete HTTP bags matched the same Jena
TDB2 oracle on every read. Native profile time excludes CLI startup.

| Products | Q2 rows | Disk scans before → after | Native median ms | Loopback HTTP p50 ms | Loopback HTTP p95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 19 | 87 → 33 | 2.787 → 1.139 | 4.666 → 3.115 | 5.368 → 3.543 |
| 1,000 | 23 | 103 → 37 | 3.507 → 1.367 | 5.644 → 3.575 | 6.036 → 3.975 |

Physical reads fell from 31 to 13 and from 36 to 14 respectively.
The Q1, Q8 and Q11 controls retained identical scan counts and result
bags, with mixed small median changes and variable tails. This is an
isolated Q2 result, not a whole-suite speedup or an updated Oxigraph comparison.

### Language filtering before optional ratings in Q8

For the disk reader, a mandatory plain triple prefix can reject rows based
on one deterministic `LANGMATCHES(LANG(?variable), constant)` test before
its simple single-triple OPTIONAL suffix. The prefix must bind the variable
in every solution. An OPTIONAL cannot replace that value. This leaves
error, bag, and unbound behavior unchanged; multiple filters, optional-only
bindings, correlations, paths, and more general groups keep the original
filter placement.

Compared with `d73e7aa` on the same files, pinned CPU, one worker, and
64 MiB workspace as above. In two rounds of 30 alternating warm pairs
after five warmups, all four HTTP queries matched Jena's complete RDF
bindings on every read, including the Q8 review date order. Typical
after-versus-before latency for Q8:

| Products | Q8 rows | Disk scan opens | Physical reads | Native median ms | Loopback median ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 3 | 46 → 38 | 19 → 13 | 1.44–1.49 → 1.10–1.14 | 2.43 → 2.05–2.09 |
| 1,000 | 3 | 46 → 38 | 34 → 29 | 1.89–1.90 → 1.52–1.54 | 2.89–2.96 → 2.51–2.65 |

Q1, Q2, and Q11 retained their scan counts and result bags. Tails were
variable. This is a narrow Q8 comparison and not a new engine-wide score
or a rerun of the two-engine comparison above.

### Similar-product selection with numeric ranges (Q5)

Append `--query5-only` to the runner above to measure a separate
fixed case: the original Q5 template with `Product42` at both scales.
The default Q1/Q2/Q8/Q11 set is unchanged. Q5 traverses shared product
features, compares two numeric properties to values on the seed product,
then deduplicates and orders the result. Both engines matched the full
Jena TDB2 result, including the RDF term values and label order, on every
warm sample. Both sizes returned two distinct products.

This [sample and raw nanosecond timings](benchmarks/bsbm-q5-61b8d74.json)
use `61b8d74`, Oxigraph 0.5.4, Linux ext4, one pinned logical CPU, 20
warm observations per engine in each of the two reversed engine orders:

| Products | TripleBit p50 / p95 ms | Oxigraph p50 / p95 ms |
| ---: | :--- | :--- |
| 100 | 6.451–6.489 / 6.947–10.532 | 1.391–1.399 / 1.566–1.721 |
| 1,000 | 20.507–21.507 / 22.959–23.912 | 3.521–3.668 / 3.798–4.290 |

A separate native `profile` of the same query on rebuilt snapshots counted
438 → 1,345 TripleBit scan opens and 13 → 55 physical reads from the
smaller to the larger dataset. `DISTINCT` reduced 4 and 7 candidate
rows, respectively, to two. This makes the correlated numeric-range
join a useful optimization target; these counts do not establish which
operator causes the timing difference. It is not a benchmark score for
the full suite, cold-cache latency, concurrent throughput, or a change to
engine behavior.

### Checking integer ranges before the next Q5 join probe

The disk reader can precheck a strict window of the form
`?value < (?center + high) && ?value > (?center - low)` once both
variables have bindings in one mandatory basic graph pattern. The
precheck uses only signed 32-bit integer values and offsets, widened
before arithmetic. Other values stay on the ordinary filter path. It
does not move across OPTIONAL or volatile filters, and passing rows
still go through the original evaluator. Bag and strict-boundary
semantics remain intact.

Before/after `c24bf36`, using the same frozen snapshots, pinned CPU,
64 MiB disk path and one worker. Each of two rounds ran 30 alternating
warm pairs after five warmups. Every HTTP result matched the complete
Jena bag and label order. Native profile time excludes CLI startup.

| Products | Disk scan opens | BGP rows before final filters | Native p50 ms before → after | HTTP p50 ms before → after |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 438 → 354 | 137 → 28 | 5.484–5.811 → 4.610–4.813 | 6.474–7.087 → 5.512–6.119 |
| 1,000 | 1,345 → 983 | 439 → 32 | 19.568–19.642 → 15.047–15.419 | 21.459–21.873 → 16.662–16.867 |

Physical reads remained 13 and 55, respectively. Q1/Q2/Q8/Q11 control
bags and scan counts did not change. HTTP p95 moved in both directions,
so the two rounds do not support a tail-latency or full-suite claim.

## Serial multi-predicate reads at two scales

The native driver measures a repeated query on one opened snapshot, not repeated
CLI startup or HTTP. It builds a deterministic, skewed synthetic dataset based
on the LUBM Q1, Q2 and Q9 shapes, including a hot course, nonmatching links and
a duplicate input assertion. It also checks Q9 projected multiplicity with and
without DISTINCT. The data are asserted triples in one graph, not official LUBM
generator output and not an OWL entailment or BSBM result.

```sh
make all build/lubm_scale
python3 tests/lubm_scale.py build/triplebit build/lubm_scale \
  --departments 16 --students-per-department 128 --samples 100 --disk-mib 1
python3 tests/lubm_scale.py build/triplebit build/lubm_scale \
  --departments 32 --students-per-department 256 --samples 100 --disk-mib 1
```

Each scale builds one snapshot, measures both mode orders on that exact file,
and checks the file hash after each order. For every sample the runner checks
the complete SELECT bag against the first run, and the
harness then checks that bag against the fixture answers. Append
`--jena-bin /path/to/apache-jena/bin` to verify the same bags in Jena TDB2;
Jena is an optional correctness oracle, not timed here. Use `--smoke` for
a quick correctness run.

JSON includes input/snapshot bytes and SHA-256, build duration, the
separate snapshot-open duration, peak native-driver RSS, and nearest-rank
p50/p95/p99 in nanoseconds. The first query warms each open store. The timed
region includes serial execution and copying full lexical bindings, but
excludes parsing, sorting the parity check, opening the store, and output.
Linux RSS is the executable's VmHWM; on macOS it uses getrusage. The explicit
disk workspace is not a process RSS ceiling. Small sample counts make the
highest percentile a maximum; runner results are not capacity or latency
promises. The benchmark doesn't flush OS caches, exercise concurrent writes,
or measure cold-storage or remote-service latency. Set `TMPDIR` to an
existing directory on the filesystem you want to measure; the OS default
temporary directory may be memory-backed.

### Example: warm reads on ext4

On one Linux x86-64 cloud CPU (GCC 14.2, CMake Release), we ran the two
sizes above with a 1 MiB disk workspace and 20 warm samples per shape and
mode order. Ranges are the two observed orders on each identical snapshot,
not confidence bounds. The larger snapshot was 2,219,310 bytes; all five
larger result bags also matched Jena 5.4.0 on the same asserted input.

| Triples | Shape | Result rows | p95 ms, eager / disk | Peak MiB RSS, eager / disk |
| ---: | :--- | ---: | ---: | ---: |
| 15,013 | Q2 | 1,312 | 6.96–7.62 / 176.36–180.65 | 6.39–6.44 / 5.16–5.21 |
| 15,013 | Q9 | 512 | 10.74–16.09 / 362.57–477.86 | 5.95–5.98 / 4.70–4.77 |
| 58,697 | Q2 | 5,280 | 22.10–24.46 / 1150.85–1510.57 | 11.84–11.86 / 7.45–7.55 |
| 58,697 | Q9 | 2,048 | 21.84–45.74 / 902.95–1410.54 | 10.18 / 5.67 |

For these repeated multi-predicate queries, eager execution traded a higher
RSS for much lower warm latency. This is a baseline for inspecting the disk
join path, not an optimization result or a case for changing the default.

### Exact disk posting probes

When an endpoint and predicate are both known, the disk reader can search
the existing sorted (endpoint, predicate) key directly. This removes the
two searches for an endpoint's full posting range; scans without a known
predicate still use that range. The index format, workspace and defaults
are unchanged.

On the same 58,697-triple fixture, compare the prior reader at
commit 3e9d98191a10e16941a5e88bec2e47588e2679a3 with the single-probe reader.
Both opened the same ext4 snapshot on one Linux x86-64 CPU, with a 1 MiB
disk workspace and CMake Release. Each run warmed once, then measured
20 native reads; the order was prior/new/new/prior. Full result bags
matched the independent fixture on every round. A separate Linux build
with a link-time pread counter measured read calls from the start of a
query to result delivery, including index and result-term lookup but
excluding snapshot open. Counts are system calls, not physical disk reads.

| Shape (result rows) | Read calls, prior → new | Warm p95 ms, prior → new (ranges of two runs) |
| :--- | ---: | :--- |
| Q1 (192) | 35,755 → 18,758 | 11.94–15.21 → 6.82–7.43 |
| Q2 (5,280) | 2,531,142 → 1,271,683 | 948.02–1148.76 → 591.29–926.86 |
| Q9 (2,048) | 2,338,904 → 1,160,209 | 858.87–1044.83 → 580.64–620.60 |

These are warm native observations for one synthetic snapshot. They are not
cold-storage, HTTP, competing-engine, or production comparisons.

### Reusing immutable predicate counts during indexed joins

In a disk join with three to 32 patterns and fixed predicates, the planner
reads each pattern's immutable base bucket count at most once. It still reads
the actual bound endpoint degrees, accounts for the current WAL overlay and
chooses candidates with the same rule and tie order. The cache belongs to one
join on one pinned graph, not to the catalog or service. Two-pattern joins and
variable predicates keep the existing path.

Build the exact baseline `3bc584878125be1dbee7bff374a875011d74e967` and the
candidate in Release mode. On Linux, select one available CPU and run both
orders with [the managed join harness](../tests/benchmark_managed_join_counts.py):

```sh
taskset -c 1 python3 tests/benchmark_managed_join_counts.py /path/to/base/triplebit build/triplebit --jena-bin /path/to/jena/bin
taskset -c 1 python3 tests/benchmark_managed_join_counts.py /path/to/base/triplebit build/triplebit --jena-bin /path/to/jena/bin --reverse
```

A paired probe on one AMD EPYC 7763 logical CPU and ext4 used the same
baseline-built checkpoint per size, 1 MiB disk workspace, six warmup pairs and
60 alternating measured pairs per shape in each of two opposite orders.
It checks every complete result bag and preserves the original catalog and
snapshot bytes. These are asserted, synthetic LUBM-shaped triples with a Jena
TDB2 correctness oracle, not an official LUBM score or a Jena timing comparison.

| Triples / shape | Rows | Forward native p95, base → candidate | Reverse native p95, base → candidate |
| --- | ---: | ---: | ---: |
| 982 / Q1 control | 48 | 1.23 → 1.42 ms | 1.17 → 1.18 ms |
| 982 / Q2 | 82 | 4.71 → 4.27 ms | 5.87 → 5.55 ms |
| 982 / Q9 | 32 | 3.10 → 2.75 ms | 3.51 → 4.10 ms |
| 18,597 / Q1 control | 120 | 3.90 → 3.75 ms | 3.81 → 3.77 ms |
| 18,597 / Q2 | 1,648 | 124.58 → 103.67 ms | 118.29 → 108.78 ms |
| 18,597 / Q9 | 640 | 119.26 → 125.33 ms | 110.44 → 104.95 ms |

Native timing includes returning the results but excludes CLI startup and
dataset open. In the large fixture, a separate link-time `pread` probe
showed 53,983 → 24,127 predicate bucket record reads for Q2 and
57,123 → 21,507 for Q9; bound endpoint record counts and actual scan opens
were unchanged. These are file-read calls, not physical I/O. Q2 improved p95
in both orders; Q9 median improved (about 102 → 93 ms) but its tail did
not improve consistently. Q1 is deliberately outside the optimized shape.
This does not change the default mode or imply a universal tail improvement.

## Bounded disk queries

```sh
python3 tests/benchmark_disk.py build/triplebit --rows 240000 --memory-mib 8
```

The script builds a chain graph, checks that the file exceeds the budget
and compares disk and eager result digests. It reports end-to-end time,
peak process RSS and chunk reads. On Linux it also requests cache eviction
for the snapshot with `POSIX_FADV_DONTNEED` before a separate timed run.
The eviction request is advisory.

An Apple Silicon macOS run used a 29.41 MiB snapshot and an 8 MiB query
budget. These were warm-cache measurements.

| Operation | Eager time | Disk time | Eager peak RSS | Disk peak RSS | Disk chunk reads |
| --- | ---: | ---: | ---: | ---: | ---: |
| Open and count | 159 ms | 3 ms | 128.58 MiB | 1.31 MiB | 0 |
| Point lookup | 305 ms | 4 ms | 129.27 MiB | 1.39 MiB | 1 |
| Two-hop lookup | 344 ms | 7 ms | 130.98 MiB | 1.41 MiB | 2 |
| Full scan | 518 ms | 1,035 ms | 131.97 MiB | 1.41 MiB | 235 |

### Column scans and compression

The same benchmark profiles serial single-pattern scans in batches of up to
64 term IDs per column. A bit mask carries repeated-variable equality results
into projection. Small LIMIT windows cap read-ahead. The engine tests compare
result bags across batch boundaries on eager and disk readers, with a live WAL
and after checkpoint.

A Linux x86-64 run on the 240,000-edge chain used a 29.41 MiB v5 snapshot,
or 128.51 bytes per triple including the dictionary, both orders and indexes.
Both readers decoded 943,492 compressed pair bytes on the full scan, 122 on
the point lookup and 253 on the two-hop lookup. The counter includes range
searches and restart walks in query cursors. Dictionary access, snapshot
loading and verification, and WAL text are outside this counter.

| Reader | Cache condition | Scan rows/s | Point query | Full scan peak RSS |
| --- | --- | ---: | ---: | ---: |
| Eager | Eviction advised | 6,388,026 | 0.067 ms | 137.68 MiB |
| Eager | Warm | 6,767,174 | 0.052 ms | 137.61 MiB |
| Disk, 8 MiB workspace | Eviction advised | 1,223,208 | 0.172 ms | 25.61 MiB |
| Disk, 8 MiB workspace | Warm | 1,048,224 | 0.122 ms | 25.61 MiB |

Query timing includes projection and delivery to the CLI output stream. The
separate process timer also includes opening the snapshot. Each table entry
is one observation. The harness checks the output digest for each workload.

### WAL batches larger than the write budget

The disk benchmark also commits 3,000 effective insertions that reuse terms
from a 3,000-triple base, reopens the result in a fresh process and checkpoints
it. The 1,621,890-byte N-Triples payload exceeds the 1 MiB workspace. The test
checks the WAL segment size, the unchanged base after commit, the recovered
subjects with multiplicities and the verified snapshot after checkpoint. This
fixture exercises large serialized batches with a relatively small overlay.

Run both WAL fixtures with `python3 tests/benchmark_disk.py build/triplebit --wal-only`.
Linux runs it with eviction advice and with warmed files. On macOS arm64 one
warm run measured the following end-to-end times and process peaks.

| Operation | Seconds | Peak RSS (MiB) |
| --- | ---: | ---: |
| Commit | 0.246 | 1.95 |
| Reopen and query | 0.226 | 2.11 |
| Checkpoint | 0.235 | 2.17 |

The second fixture inserts 50,000 distinct triples with 100,000 new endpoint
terms into a one-triple base. Its 1,777,780-byte input is committed, replayed
and checkpointed with a 1 MiB engine workspace. The test compares every
projected subject/object pair and its multiplicity before and after checkpoint.
One Linux run measured the following end-to-end times and process peaks.
Eviction advice is applied before each measured operation on the indicated run.

| Operation | Eviction-advised seconds | Eviction-advised peak RSS (MiB) | Warm seconds | Warm peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Commit | 0.807 | 17.05 | 0.801 | 22.95 |
| Reopen and query | 0.734 | 17.05 | 0.679 | 22.95 |
| Checkpoint | 2.127 | 22.93 | 2.056 | 24.20 |

## Join estimates on analyzed snapshots

Run `python3 tests/optimizer.py build/triplebit` to build uniform and skewed fixtures and compare star, chain and
cycle result bags with an independent nested-loop evaluator. The test profiles
both readers before and after ANALYZE. For each analyzed plan it evaluates
the selected pair separately and compares its observed cardinality with the
estimate. The skewed star produces 623 rows, the chain 646, and the cycle 47.
A separate 2,100-row hub exceeds the merge group buffer and exercises the
switch from merge to indexed probes. These fixtures check plan decisions and
answers without depending on wall-clock thresholds.

For an unrestricted fixed-predicate pair with a single shared endpoint, the
planner separates the most frequent keys and estimates the remaining join
from row and distinct-key counts. It selects a starting pair by scan and
intermediate cardinality, then charges index probes by target distinct keys
and compares them with merge input size and buffering limits. Subsequent
probes use the actual bound terms. Two-pattern estimates describe the chosen
subjoin before projection or cycle closure. Plans with constants, repeated
endpoints, or more than 32 patterns keep their existing value-specific
planning path.

An analyzed graph can push a sameTerm variable-to-constant filter into the
opening mandatory triple patterns. The planner compares an indexed probe plus
its estimated matches with scanning the predicate and testing each row. The
profile reports filter_index_bindings and filter_evaluations. The selective
fixture evaluates the filter twice, down from 152 times. A hot value keeps
the scan. OPTIONAL-only variables, UNION alternatives and correlated bindings
retain their original filter scope.

## Comparing JOIN algorithms

Run `python3 tests/benchmark_joins.py build/triplebit` for seven observations
per eligible plan. Each comparison uses the same analyzed snapshot, query,
reader and single worker. The profiler accepts `--join indexed`, `merge` or
`candidate`. Candidate reduction builds selective shared-term domains before
index probing. Ordered merge requires a common ordered endpoint. Three-edge
triangles compare the other two methods and check rejection of an ineligible
merge. Every run checks projected multiplicities against fixture answers.

On Linux x86-64 the following median query times included result delivery.
Intermediate counts cover successful partial bindings passed to another join
leg. The script prints those counts, spill bytes, process peak RSS, median
and nearest-rank p95 latency for every case. These serial basic join paths
use memory and index probes with no temporary spill files. All three stayed
at 13.12 MiB process peak RSS on this run.

| Fixture | Output rows | Indexed median | Candidate median | Merge median |
| --- | ---: | ---: | ---: | ---: |
| Skewed star | 623 | 0.159 ms | 0.185 ms | 0.135 ms |
| Skewed chain | 646 | 0.147 ms | 0.187 ms | 0.128 ms |
| Skewed three-edge cycle | 47 | 0.077 ms | 0.114 ms | Ineligible |
| High-fan-out star | 2,200 | 0.388 ms | 0.363 ms | 0.459 ms |
| High-fan-out two-edge cycle | 2,200 | 2.495 ms | 2.515 ms | 2.415 ms |

A merge that exceeds its per-leg buffer replays the buffered prefix and
streams its remaining seeds directly. It reuses complete peer groups or
probes the remaining indexes when another group also exceeds its allowance.
In the high-fan-out star, indexed and candidate execution each pass one
partial binding across legs and merge passes 2,200. In the two-edge cycle all
three pass 2,200. The tests cover secondary-key equality and the next hub
after an oversized group.

## Global COUNT batches

Use `python3 tests/benchmark_counts.py /path/to/scalar/triplebit build/triplebit`
with the scalar reader at commit `ce637b49`. Both binaries read the same
100,000-triple snapshot. Five executions per reader count input rows, bound
objects and an unbound variable in the same query. The script checks all
three answers and reports the median throughput and largest process RSS.

| Reader | Scalar rows/s | Batched rows/s | Scalar peak RSS | Batched peak RSS |
| --- | ---: | ---: | ---: | ---: |
| Eager | 3,125,220 | 3,960,621 | 32.25 MiB | 32.33 MiB |
| Disk, 1 MiB query workspace | 780,512 | 864,654 | 12.62 MiB | 12.62 MiB |

The Linux x86-64 run consumed 1,563 batches. Global non-DISTINCT COUNT
reduces one validity mask per expression. Unbound terms and expression
errors clear the corresponding lanes. The engine regression crosses two full
batches and a partial one with unbound, numeric, zero and string inputs.

### Grouped COUNT batches

Use `tests/benchmark_counts.py` with `--grouped` and a scalar binary built
from `e4c87bdf`. The 100,000 rows interleave 128 group keys. Each run checks
all three counts per key, including a missing binding. Eager execution
intersects expression validity and group membership masks. The bounded
reader sorts groups externally and flushes the last partial batch per key.
On Linux x86-64, the eager reader processed 2.81 million rows/s with either
kernel. The bounded reader processed 417,000 rows/s with scalar counts and
373,000 with batched counts on this run. Peak RSS was 32.25/32.32 MiB
(eager scalar/batch) and 12.75 MiB for both bounded runs.

For bounded grouped COUNT, sort records now carry the group key and one
validity bit per count. The merge restores the projected grouping variables
from the key. A repeat of the same fixture measured 35,569,376 spill bytes
on the scalar baseline and 22,885,088 with packed records. Disk throughput
was 412,963 and 494,461 rows/s respectively, with 13.00 MiB peak process RSS
on both runs. The fixture also exercises the hash grouping path in memory.

### Integer SUM and AVG batches

Pass `--numeric` to `tests/benchmark_counts.py`, with a scalar binary from
`ec64d53b`. The query sums 100,000 signed integer objects, averages a
constant and counts bound objects. Add `--grouped` for 128 group keys.
Each observation checks every projected value. The integer kernel folds a
64-lane column into exact decimal subtotals, splitting a subtotal before a
signed overflow. Decimal and floating promotion, large integers and type
errors follow the aggregate's ordered evaluation rules.

| Reader and grouping | Scalar rows/s | Batched rows/s | Scalar / batched peak RSS |
| --- | ---: | ---: | ---: |
| Eager, global | 1,568,764 | 3,373,037 | 32.26 / 32.42 MiB |
| Disk, global | 532,336 | 761,291 | 13.00 / 13.00 MiB |
| Eager, grouped | 1,382,066 | 1,780,535 | 32.27 / 32.41 MiB |
| Disk, grouped | 336,390 | 329,508 | 13.00 / 13.00 MiB |

These Linux measurements use five executions per reader and kernel. The
bounded grouped plans both spilled 87,423,004 bytes in this fixture.

For arithmetic expressions, run the same script with `--expression` to
measure `SUM(?o * ?o)` alongside AVG and COUNT. Signed 32-bit operands feed
64-bit addition, subtraction and multiplication columns. Larger operands,
mixed numeric types and other expressions retain their ordinary arithmetic
semantics. The fixture checks the exact sum and the number of typed lanes.

| Reader and grouping | Scalar rows/s | Batched rows/s | Scalar / batched peak RSS |
| --- | ---: | ---: | ---: |
| Eager, global | 835,109 | 2,601,314 | 32.33 / 32.33 MiB |
| Disk, global | 465,505 | 735,335 | 12.75 / 12.75 MiB |
| Eager, grouped | 939,940 | 1,531,352 | 32.26 / 32.32 MiB |
| Disk, grouped | 285,182 | 355,891 | 12.88 / 12.88 MiB |


## Skewed joins with a variable predicate

Use [benchmark_predicate_binding.py](../tests/benchmark_predicate_binding.py)
with the same Jena 5.4.0 distribution pinned by CI:

```sh
taskset -c 0 python3 tests/benchmark_predicate_binding.py build/triplebit \
  --jena-bin /path/to/apache-jena-5.4.0/bin \
  --subjects 4096 16384 --samples 30 --work-dir /path/to/ext4
```

Each subject has one group edge, the same hot predicate and one of 15 rare
predicates. A group edge selects one subject in 16. Each query binds the
predicate either inline or with a variable and a `sameTerm` filter. Both shapes
return the same bag for a given predicate, including repeated output IRIs.
The fixture generator calculates the expected bags independently, checks eager
TripleBit and Jena TDB2 once per shape, then checks every profiled disk result.
Queries use one checkpointed managed default graph, a 1 MiB graph workspace
and one CPU; the runner checks that all reads left the committed version unchanged.
The runner skips four warmup pairs and alternates execution order in the 30
measured pairs for each case. The timing is native query-plus-output time
after opening the database. It excludes process and database-open latency.
The JSON includes raw samples, cache-block-read counts, query text, binary
and input hashes, and child peak RSS. Cache-block reads are not physical
device reads; the graph workspace is not an RSS cap.

Before disk predicate prebinding, two runs on a single Linux x86-64 CPU
(AMD EPYC 9V45, ext4) in opposite dataset size order produced these ranges. Every pair is **constant / variable**,
and times are in milliseconds.

| Triples | Predicate | Solutions | p50 ms | p95 ms | Scan opens | Records yielded by scans | Cache-block reads |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12,288 | hot | 256 | 2.31–2.51 / 14.64–15.32 | 2.62–2.70 / 19.26–22.94 | 257 / 257 | 512 / 1,024 | 5 / 769 |
| 12,288 | rare | 17 | 0.91–0.95 / 14.42–14.51 | 1.01–1.27 / 14.78–17.30 | 18 / 257 | 273 / 1,024 | 2 / 769 |
| 49,152 | hot | 1,024 | 10.41–10.73 / 76.62–79.07 | 10.95–11.85 / 81.42–87.24 | 1,025 / 1,025 | 2,048 / 4,096 | 17 / 3,073 |
| 49,152 | rare | 68 | 3.91–4.01 / 76.08–76.63 | 4.16–4.51 / 79.26–81.43 | 69 / 1,025 | 1,092 / 4,096 | 3 / 3,073 |

The constant form took the indexed-join path; the variable form used algebra
and scanned the same pattern candidates for both predicates before applying
the filter. The rare predicate is the clearest case: at 49,152 triples and
68 output rows, the constant query opened 69 scans while the variable form
opened 1,025. This is a measured gap, not an engine optimization or evidence
that the same rewrite is safe in arbitrary queries.

This isolates the cost of how a predicate enters one selective join. It is
not a Jena performance comparison, a cold-cache test, or evidence about
arbitrary SPARQL predicate discovery. CI runs the same bag checks at 256
subjects without a timing threshold.


### Disk predicate prebinding

For an input-free group of at least two mandatory plain triple patterns, a
single exact `sameTerm(?predicate, <iri>)` filter can now seed
the disk join with an existing predicate dictionary entry. The ordinary
filter still runs, and the bound column retains the dictionary term rather
than the query literal spelling. Missing dictionary entries, multiple or
compound filters, correlated inputs, OPTIONAL joins, and non-basic groups
keep their prior path. A named graph uses its own dictionary and committed
WAL. The optimization does not change eager execution or query syntax.

The comparison below uses exactly the same variable-predicate query and
checkpoint for both binaries, with the same CPU, ext4 and 1 MiB workspace as
above. Each of two runs checks 30 alternating pairs after four warmup pairs;
the second run reverses dataset size, predicate and starting binary. Jena
checks the expected bag and both binaries match it on every measured
execution. Timings are **previous / prebound**, in native milliseconds.

| Triples | Predicate | Solutions | p50 ms | p95 ms | Scan opens | Cache-block reads |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 12,288 | hot | 256 | 13.91–14.40 / 2.42–2.51 | 14.89–15.64 / 3.08–3.53 | 257 / 257 | 769 / 5 |
| 12,288 | rare | 17 | 14.01–15.24 / 0.91–1.15 | 14.88–18.61 / 1.00–1.38 | 257 / 18 | 769 / 2 |
| 49,152 | hot | 1,024 | 76.04–77.00 / 11.62–11.63 | 84.20–107.00 / 15.63–16.36 | 1,025 / 1,025 | 3,073 / 17 |
| 49,152 | rare | 68 | 76.29–76.80 / 4.16–4.42 | 85.30–97.30 / 5.05–5.31 | 1,025 / 69 | 3,073 / 3 |

For the larger rare-predicate case, prebinding changes the probes from 1,025
to 69 without changing the 68 results. The still-executed filter and
projection are included in timing; these are not HTTP or disk-device speeds.

### Disk object prebinding without predicate statistics

The disk reader can also prebind one exact IRI from a single
`sameTerm(?target, <iri>)` filter when `?target` is the object of a mandatory
fixed-predicate triple with a distinct variable subject. This applies to a
plain basic group with at least two triples and no input bindings,
correlation or predicate statistics. It uses the existing object-first
index and keeps the original RDF filter. Graphs with statistics still use
the existing costed object probe. Missing dictionary entries, literal
operands and compound, correlated or OPTIONAL-only filters do not use
this fallback.

[The reproducible driver](../tests/benchmark_object_prebinding.py) profiles
identical queries and one checkpoint per fixture for both binaries:

```sh
taskset -c 0 python3 tests/benchmark_object_prebinding.py \
  /path/to/before/triplebit build/triplebit --jena-bin /path/to/jena/bin
```

Use `--reverse` to reverse dataset size, selectivity order and the starting
binary. Jena TDB2 and a generator independently check the full projected
RDF result bag, including duplicates. Every timed run checks the same bag
and its prebinding counter; before and after each measurement set the
checkpoint receipt is unchanged. Native timing includes the still-executed filter; block
reads are cache fills, not physical disk I/O. These fixtures do not measure
HTTP, cold I/O, or graphs with statistics.

Two runs on one Linux x86-64 CPU and ext4 with a 1 MiB reader workspace
used four warmup pairs and 30 measured alternating pairs per case and
identical SPARQL on an immutable checkpoint. Times are native milliseconds.
Each counter and time column is **previous / prebound**; time ranges span
the two opposite run orders.

| Triples | Object | Solutions | p50 ms | p95 ms | Scan opens | Scan rows | Cache-block reads |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 25,631 | rare | 4 | 19.51–22.31 / 1.29–1.41 | 35.92–51.90 / 2.24–5.33 | 513 / 36 | 3,332 / 39 | 24 / 5 |
| 25,631 | hot | 256 | 19.26–20.96 / 14.29–14.84 | 29.12–36.81 / 23.18–23.71 | 513 / 513 | 3,332 / 768 | 24 / 24 |
| 102,523 | rare | 16 | 76.46–79.58 / 4.53–4.66 | 125.30–202.69 / 9.26–9.91 | 2,049 / 140 | 13,328 / 155 | 94 / 17 |
| 102,523 | hot | 1,024 | 82.18–85.22 / 63.01–65.94 | 110.60–115.99 / 93.41–99.43 | 2,049 / 2,049 | 13,328 / 3,072 | 94 / 94 |

For the rare target at 102,523 triples, scan rows went from 13,328 to 155
without changing the 16 solutions. For the common target at the same scale,
scan rows also dropped but cache-block reads and scan opens did not. This
is evidence for these selective queries, not a general latency claim.
The [paired loopback HTTP follow-up](benchmarks/p2-http-object-prebinding.md)
checks how much of this gain survives HTTP transport and contrasts SELECT with ASK.

## Concurrent aggregate queries

Build `triplebit_parallel_bench` and run
`python3 tests/benchmark_parallel.py build/triplebit build/triplebit_parallel_bench`.
The driver opens one immutable snapshot and starts one or four clients
together. Each profiles five queries. A generator computes every expected
group and count independently. The query selects equal subject/object IDs
with sameTerm and groups by predicate. The uniform fixture distributes
131,072 rows over 16 predicates. In the skewed fixture about 90% of rows
share a predicate and most objects share an ID.

A Linux run with nine available hardware threads produced these **queries
per second** for eager readers. Each cell gives single-client / four-client
aggregate throughput.

| Input | 1 worker | 2 workers | 4 workers | 8 workers |
| --- | ---: | ---: | ---: | ---: |
| Uniform | 820 / 2,548 | 1,403 / 2,788 | 2,212 / 2,773 | 2,095 / 2,733 |
| Skewed | 703 / 1,454 | 1,242 / 3,392 | 1,250 / 2,447 | 1,716 / 3,152 |

The script prints actual admissions, p95 query latency, peak process RSS
and peak tracked algebra workspace. With four clients requesting eight
workers, queries received one to eight workers. Uniform p95 was 2.11 ms
and skewed p95 was 1.48 ms. Four simultaneous 1 MiB bounded readers stayed
at 179,638 tracked workspace bytes per query and 11.25 MiB process peak RSS.
These bounded executions used external grouping. The engine tests exercise
pool saturation, cancellation, worker exceptions and reservation reuse.

### RDF term aggregate batches

Use `tests/benchmark_counts.py --terms` with the scalar binary from
`84c93538`. This workload checks all MIN, MAX, SAMPLE and COUNT(DISTINCT)
results. Each batch uses length-delimited RDF term slices, validity bits
and group membership. The variable-length buffer has a per-query byte cap.
An oversized term is folded in sequence. DISTINCT collectors retain their
existing ordered replay and bounded spill paths.

On 100,000 triples, the eager global query increased from 2,316,073 to
2,727,784 rows/s (32.27 to 32.32 MiB peak RSS). The bounded global query
increased from 620,357 to 700,104 rows/s (12.88 MiB for both). The bounded
grouped query measured 424,468 and 432,761 rows/s respectively. Eager grouped throughput fell from 2,222,916 to 2,193,570 rows/s. W3C
aggregate fixtures and regression tests include empty input, unbound lanes,
mixed DISTINCT collectors, GROUP_CONCAT order and oversized terms.

## HTTP readers during continuous commits

Run `python3 tests/benchmark_http.py build/triplebit` after `make all`. The
default fixture has 256 items and two version markers. Sixteen v1 SDK clients
each run 40 SELECTs while a writer replaces both markers in one transaction
and checks visibility over HTTP after every commit. Each SELECT must return
all 256 distinct subjects with the same marker value on both sides. Eight
HTTP workers handle the seventeen clients. Measurements include socket I/O
and SDK result decoding. The benchmark retries only explicit HTTP 503
`busy` admission refusals, at most three times with one second between
attempts. It reports retry counts by request type and includes retry delays
in the measured latencies and write throughput. Timeouts, other errors, and
repeated busy responses beyond the limit fail the benchmark. CI also runs a ten-round version and the engine
test commits and checkpoints after the first emitted row of an active scan,
refreshes its reader, then checks every remaining row of the original scan.

On an Apple M2 (8 GB), macOS 26.3.1 arm64, Python 3.13.9, with the engine
from `3c2257ed`, all 640 reads and 20 commits passed. The writer achieved
20.78 commits/s including its visibility check. End-to-end read p95/p99 were
47.395/52.346 ms; write p95/p99 were 29.603/38.263 ms. These numbers describe
this fixture and include the wait for an available service worker.
