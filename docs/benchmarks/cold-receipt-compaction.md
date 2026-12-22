# Cold receipt lookup amplification (single-node, opt-in)

Measure the effect of immutable cold segment fan-out independently of the
graph workload. This is not a general graph query or update throughput
benchmark. The native fixture has exactly 64 committed recorded writes with
distinct spaced-out request IDs and one RDF triple. All 64 are real native
recorded writes (the first inserts, the rest are RDF no-ops); the version
changes and receipts are durably committed. Create five copies with 0, 1, 8,
32 or 64 cold segments. At zero segments all 64 receipts remain active. For
the others all 64 are archived and active usage starts at zero; all quotas
are 1,024, and each graph is checkpointed to the same single triple.

Build an optional CMake target:

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit_cold_receipt_bench triplebit --parallel
build/triplebit_cold_receipt_bench /tmp/tb-cold-before setup
cp -a /tmp/tb-cold-before /tmp/tb-cold-after
for n in 0 1 8 32 64; do
  data="/tmp/tb-cold-after/segments-$n"
  version=$(build/triplebit dataset-write-receipts "$data" | python3 -c 'import json,sys;print(json.load(sys.stdin)["version"])')
  build/triplebit dataset-write-receipt-segments-compact "$data" --expect-version "$version"
done
```

Run alternating after/before/before/after iterations using independent scratch
copies:

```sh
build/triplebit_cold_receipt_bench /tmp/tb-cold-after run 0 80
build/triplebit_cold_receipt_bench /tmp/tb-cold-before run 0 80
build/triplebit_cold_receipt_bench /tmp/tb-cold-before run 1 80
build/triplebit_cold_receipt_bench /tmp/tb-cold-after run 1 80
```

The output records source fan-out and actual segment count, and sample p50 /
nearest-rank p95 milliseconds for known receipt lookup, absent ID lookup between
recorded keys, same-ID replay, and new ID with an RDF-no-op body. Version
acquisition is excluded from fresh commit timing. The native benchmark runs
ordinary and bounded-configured write modes in-process, not through a spawned
CLI. The separate HTTP benchmark uses the installed CLI and isolated wheel
with the same fixtures, loopback HTTP service and ordinary/bounded-configured
workers; its overhead includes the API and native worker invocation, not setup
or startup. It generates 30 samples per operation per round:

```sh
/path/to/isolated-env/bin/python -I tests/benchmark_cold_receipts_http.py \
  /path/to/installed/bin/triplebit /path/to/isolated-env/bin/triplebit-serve \
  /tmp/tb-cold-after 0 30
```

Repeat in the same alternating order for the before and after fixtures.
Use the same machine, actual durability settings and graph state. Rotation and
compaction do not delete cold object files, so the before/after copies
retain the old objects; only the current catalog's reference count differs.
Each measured worker starts from a clean copy and receipt usage increases by
exactly the number of fresh writes. Do not infer a general-purpose TPS number
or speedup for a large RDF update from this no-op test. Shared cloud CPU
scheduling makes HTTP p95 especially noisy. A single-run tail improvement is
not a performance guarantee.

## Qualification sample (local Linux x86_64, GCC 14.2, -O2)

Two alternating trials on one temporarily provisioned cloud host. Numbers
below are the range of the two trial statistics, in milliseconds; not pooled
percentiles. The most fragmented fixture (64 one-row cold segments) compacts
to one 64-row segment and retains all 64 IDs. Initial 1,024 active quota and
zero active usage are identical. This is the same new binary before and
after compaction; the lookup implementation is unchanged.

| Worker / operation | Before p50 | After p50 | Before p95 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| Native ordinary known ID | 0.497–2.934 | 0.054–0.070 | 1.231–8.879 | 0.662–0.839 |
| Native ordinary fresh no-op | 2.091–5.163 | 0.390–0.548 | 3.964–12.289 | 1.845–4.088 |
| Native bounded-configured known ID | 0.514–1.138 | 0.053–0.056 | 1.748–4.939 | 0.483–1.087 |
| Native bounded-configured fresh no-op | 2.503–4.732 | 0.450–0.571 | 5.264–11.378 | 1.526–5.576 |
| HTTP ordinary known ID | 10.086–14.143 | 5.278–11.541 | 21.194–52.039 | 20.112–23.899 |
| HTTP ordinary fresh no-op | 9.908–14.848 | 5.630–9.774 | 35.686–46.434 | 15.525–72.934 |
| HTTP bounded-configured known ID | 8.336–12.539 | 6.367–7.911 | 21.558–34.126 | 9.989–20.030 |
| HTTP bounded-configured fresh no-op | 11.025–23.445 | 8.378–9.596 | 50.169–88.839 | 18.703–29.419 |

Native medians consistently fall, while HTTP tails vary with host scheduling.
In particular ordinary HTTP fresh-write p95 worsened in one trial. The gain
comes from reducing referenced manifest fan-out, not bypassing checks or
altering commit durability. Full 4,096-row segments cannot necessarily be
merged, so the above gain does not characterize that saturated workload.

## Full-size history qualification

The optional `setup-large` form creates two independent managed datasets
with the same 4,096 real recorded-write IDs, same one-triple RDF state,
4,096 active-slot limit and zero active usage after rotation. Layouts are
one 4,096-row segment and 64 segments of 64 rows each. Both run all 4,096
actual commits, not imported or generated receipt bytes. The benchmark's
large mode additionally distinguishes oldest and newest receipt hits, spread
hits and absent-ID gaps, plain graph ASK and ordinary no-op update as controls.
Warm native samples exclude catalog-token acquisition, and warm HTTP samples
exclude service startup, fixture setup and token acquisition.

```sh
build/triplebit_cold_receipt_bench /tmp/tb-large-before setup-large
cp -a /tmp/tb-large-before /tmp/tb-large-after
for n in 1 64; do
  data="/tmp/tb-large-after/segments-$n"
  version=$(build/triplebit dataset-write-receipts "$data" | python3 -c 'import json,sys;print(json.load(sys.stdin)["version"])')
  build/triplebit dataset-write-receipt-segments-compact "$data" --expect-version "$version"
  build/triplebit dataset-write-receipt-segment-status "$data"
done
build/triplebit_cold_receipt_bench /tmp/tb-large-before run-large 0 80
build/triplebit_cold_receipt_bench /tmp/tb-large-after run-large 0 80
build/triplebit_cold_receipt_bench /tmp/tb-large-after run-large 1 80
build/triplebit_cold_receipt_bench /tmp/tb-large-before run-large 1 80
```

The HTTP benchmark accepts the extra final argument `large` with the same
ordering; it records the first archived lookup after each new service
startup separately from warm samples. The native process-first mode is
`build/triplebit_cold_receipt_bench /tmp/tb-large-before/segments-64 first`:
each invocation measures the first library call inside a new process,
not CLI launch overhead. This does not flush OS page caches and is not
an uncached-disk restart measurement. For the qualification use repeated
invocations, recording first-operation samples separately.

An optional full-segment refusal/packing drill is
`build/triplebit_cold_receipt_bench /tmp/tb-large-before full-limit`.
It operates only on a copied fixture, commits 4,096 additional recorded IDs
and rotates them. Two full generations cannot combine; their exact version
and IDs remain unchanged. Two further small rotations can combine without
altering either full generation. All 8,194 receipt IDs are verified.

### Full-size qualification sample (same Linux GCC 14.2 -O2 build)

ABBA on the 4,096-ID actual-history fixtures. All eight RDF exports have the
same SHA-256. Segment status verifies 4,096 archived receipts and 4,096
available active slots both before and after the 64-to-1 merge. Two sample
ranges below (80 native / 30 HTTP observations of each operation per trial),
in milliseconds:

| Worker / operation, source 64 segments | Before p50 | After p50 | Before p95 | After p95 |
| --- | ---: | ---: | ---: | ---: |
| Native ordinary oldest ID | 1.053–1.100 | 0.149–0.155 | 3.523–4.240 | 0.561–0.569 |
| Native ordinary newest ID | 1.292–2.015 | 0.195–0.338 | 4.361–9.984 | 0.508–1.860 |
| Native ordinary gap | 0.490–1.705 | 0.149–0.175 | 1.760–10.903 | 0.388–0.867 |
| Native ordinary replay | 0.549–1.213 | 0.152–0.194 | 2.197–6.221 | 0.373–2.943 |
| Native ordinary fresh no-op | 2.423–6.331 | 0.575–1.202 | 7.558–16.769 | 1.114–6.568 |
| Native ordinary ASK control | 0.082–0.085 | 0.029–0.029 | 1.528–1.810 | 0.153–0.165 |
| Native ordinary no-op graph update control | 0.065–0.073 | 0.025–0.026 | 0.786–1.119 | 0.056–0.690 |
| Native bounded-configured oldest ID | 0.571–0.753 | 0.139–0.180 | 1.589–2.824 | 0.206–0.858 |
| Native bounded-configured newest ID | 0.666–0.733 | 0.148–0.168 | 1.939–3.042 | 0.958–1.025 |
| Native bounded-configured fresh no-op | 3.516–5.502 | 0.695–0.794 | 10.156–15.650 | 1.840–1.892 |
| HTTP ordinary fresh no-op | 5.913–9.830 | 3.459–3.805 | 9.009–35.493 | 17.840–27.173 |
| HTTP bounded-configured fresh no-op | 3.958–10.045 | 5.662–9.959 | 9.239–26.079 | 24.030–46.003 |

The one-segment fixture before compaction had native ordinary known lookup
p50 0.196–0.572 ms and fresh no-op p50 0.871–1.360 ms, versus
0.149–0.158 ms and 0.697–1.198 ms for its unchanged copy in the after trials.
The plain graph controls also vary by trial; the magnitude of a speedup
cannot be separated cleanly from cloud scheduling. Warm native lookup
medians favor the consolidated catalog, not every HTTP metric. Native
process-first oldest lookup (20 new processes, in-process timed interval,
OS cache not flushed) for source 64 segments: before p50 5.032 ms and p95
11.636 ms, after p50 8.595 ms and p95 54.569 ms. HTTP first-service oldest
lookup samples for ordinary workers were 12.616 and 48.402 ms before,
16.277 and 45.606 ms after; two samples are not a restart percentile.
Do not claim a cold-start win.

A final independent field comparison used
`build/triplebit_cold_receipt_bench /tmp/tb-large-before compare /tmp/tb-large-after`:
all 4,096 receipt IDs in each source layout matched the corresponding
post-compaction digest, previous/committed catalog versions and change counts.
The separate two-full-segment drill verified all 8,194 real receipts after
merging only the two small segments. Native capacity regression filled both
64 segment slots and 1,024 active slots: ordinary graph writes and old-ID
replay still succeeded; fresh recorded IDs refused while active slots were
full. Compaction freed segment slots but not active slots; only verified
rotation released active slots. New recorded writes then resumed, and all
1,089 historical plus active receipts were found.
