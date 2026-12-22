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
