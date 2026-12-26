# Recorded native child phase attribution (private diagnostic)

The [100K concurrent HTTP observer](p3-concurrent-http-attribution.md)
showed recorded-POST P95 67.25ms, protocol P95 50.76ms, nested
recorded one-shot child P95 50.71ms, service writer gate P95 0.003ms.
A narrower native-stage observer is a useful next diagnostic, not
evidence to change the writer lock, queues, durability, or reuse.

The [generator](../../tests/prepare_native_recorded_phase_probe.py)
constructs one private CLI source copy from exact pinned source.
The [header](../../tests/native_recorded_phase_probe.hpp) registers
the engine's existing thread-local managed-write and recovery test
hooks for the actual recorded R/T update call only. A fixed 64-entry
array records names and monotonic timestamps; graph-open samples
include only the WAL count. Callbacks do not allocate, block, throw
or re-enter the engine; the single bounded line is emitted after
the update returns/unwinds. It contains numeric child PID, return
status, overflow flag and fixed phase labels, never request IDs,
payloads, digests, versions, paths, terms or credentials. The observer
is private; do not deploy it or the generated executable.

The [PID observer](../../tests/http_native_recorded_phase_observer.py)
uses the prior synthetic concurrent HTTP observer and records numeric
PID at the actual one-shot child spawn. The [new runner](../../tests/benchmark_native_recorded_phase.py)
joins each expected private worker trace by PID and synthetic HTTP
trace ID. The direct lost-ack control deliberately has no synthetic
header; exactly one such native trace is expected and classified as
control. The original bounded resource envelope, offer scheduling,
RDF oracle, recorded receipt/replay/fence/race/rollback and held native
gate/lost-ack controls remain identical. The only additional work is
diagnostic instrumentation. Missing/truncated, duplicate, overflowed
or unordered traces fail the diagnostic, not the product.

The [summary](../../tests/summarize_native_recorded_phase.py) partitions
each fresh recorded-child interval into disjoint spans from parent
start to native entry/frame/update, first/pinned/locked receipt lookup,
time between first and pinned lookup (includes coordinated native
admission and pinning, **not** isolated lock acquisition), graph opens
and other apply work, WAL staging, receipt and HEAD staging intervals,
actual HEAD publication lock acquisition, locked reads/lookup/validation,
component publication/sync, HEAD publish, return cleanup, and native
update exit through parent completion. The recorded-child interval
sum is checked for every measured fresh write. First receipt migration
has no pre-staged receipt/head hooks and is kept separate. Receipt
staging and publication intervals include surrounding code; individual
fsync calls, file hash and replay are not separately measured.
Parent/child timestamps share the monotonic clock on this Linux host;
the harness validates the actual order and containment. Inferences
about production or other hosts are not supported.

## Private build provenance and exact smoke

Pinned source `3df1a4a43427be919e728f2ac0a9a00983f18855`; native tree
`0501882503b437656fa193d5a100538eb6dac150`, Python
`a142e7550ef80a7c76bc3ec1b1019793d8241746`, include tree
`f24fa5fd356d28e4cddf9bebb2738af18de00ca4`. Stock source
`src/cli/main.cpp` SHA-256
`bbb869836f5a8f2970f6d18c6e34382d58266e16fa14ea271c88ada902c4664b`.
Exact original stock core/main objects relinked to the byte-identical
qualified executable SHA-256
`814be0e50ce6be63bbfb391e825fc7f205b18cb892eeaef575a0046e6b5db8f3`.
Only a separate generated CLI copy was compiled with GCC 14.2.0 using
the same `-O2 -std=c++20 -Wall -Wextra -Wpedantic` flags (additional
include search paths for relocated CLI and private header). Generated
CLI source SHA-256
`0ab77e455610d0fbacf828115f37a390e3b5ec7a5464a948ce8093a50ee4028b`;
linked against the exact unchanged core objects, private executable
SHA-256 `fcbefcccf4f382eafadc82d533ef06de4489c5a412b9f10d7149e5470f6cb02f`.
Compile and relink succeeded; the initially appended unsupported
`--version` command returned 2 with identical usage in stock/private.
Both actual `--help` outputs are byte-identical and exit0. This is
a diagnostic binary, not a new product version or release asset.

10K-grid exact functional smoke exit0 in 3.543 seconds. 36 paired
HTTP traces and 13 native traces (12 PID-paired plus raw deliberate
lost ACK), seven fresh commits, three exact replays, three refused
attempts. Exact final 10,002 sorted quads SHA-256
`34e4b4705db6ff37f901767233d86c427287811c516f8b34c06ae4a77b6a500d`.
Native verify, actual held gate, stale/invalid refusal, same-fence race,
exact recovery and replay, graceful service exit and immutable seed all
pass. The deliberate 200.177ms hold lies inside the 207.634ms interval
between first lookup completing and pinned lookup beginning; this validates
the instrumentation's ability to locate the held coordination interval,
not a performance estimate. No tiny-fixture comparative latency claim.
[Raw unchanged smoke](p3-native-recorded-phase-smoke.jsonl.gz) JSONL
68,161 bytes SHA-256
`8ff4b6b91a3b8d45b5102c354fb81fa50302f957f2e17654c325e891e9c8b9e9`;
gzip 13,094 bytes SHA-256
`097600308572a896935418f75f896b88b14e91a93e221c2c5fdaea49cdf33cf5`.
Decoded contents passed private-path/credential marker scans.

## Separate exact 100K/60-write native-instrumented arm

One exclusive-CPU diagnostic completed exit0 in 18.923s overall
(14.814s mixed). All 360 reader cycles/450 HTTP reads and 60 recorded
writes/60 exact receipts completed, with zero offers starting a
whole period late. Expected version pins were 77 exact successes
and 13 stale 409, never retried. All 588 client/server traces paired;
69 native attempts comprise 68 PID joins plus one raw lost-ack
control, 63 successful fresh commits, three exact replays and three
properly refused attempts. Same independent final 100,002 quads SHA-256
`d370f74f656be1980f2aafaf54013333e4460c87ff3501c38c680bc19854952d`.
Native verify, exact race/refusal/rollback/receipt/lost acknowledgement
and replay, immutable seed, graceful exit0 and scratch teardown pass.
The controlled 200.155ms native gate hold fell within the corresponding
204.764ms interval between receipt lookups. Peak arm sampled child-tree
RSS 83,791,872 bytes, private disk peak 22,757,622 bytes, free space
minimum 5,414,637,568 bytes, unchanged limits and no guard trip.

Scheduled reader-cycle P50/P95/P99 17.91/68.23/94.53ms and writer+receipt
P50/P95 41.92/101.32ms. Recorded HTTP POST P50/P95 37.76/73.62ms.
These are instrumented observations, not comparative speed results.

First-write migration (one sample) child total 33.16ms; it is excluded
from the following 59 pre-staged receipt samples, independently
partitioned into disjoint spans of the same child interval.

| Phase (59 fresh writes) | P50 ms | P95 ms |
| --- | ---: | ---: |
| Recorded child total | 29.90 | 67.28 |
| Parent start → native worker entry | 7.87 | 19.70 |
| Worker entry → frame ready | 0.172 | 0.359 |
| Frame → update | 0.010 | 0.030 |
| Update → first lookup | 0.200 | 0.769 |
| First receipt lookup | <0.001 | 0.001 |
| Between first and pinned lookup (includes coordinated admission/pin) | 0.084 | 0.349 |
| Pinned receipt lookup | <0.001 | <0.001 |
| Two graph opens | 1.001 | 3.489 |
| Other apply work | 0.377 | 1.283 |
| WAL staging | 5.849 | 13.013 |
| Receipt staging interval | 4.773 | 13.521 |
| HEAD staging interval | 2.335 | 6.031 |
| Other pre-lock work | 0.007 | 0.017 |
| Actual HEAD lock wait | 0.012 | 0.135 |
| Locked read before lookup | 0.084 | 0.392 |
| Locked receipt lookup | <0.001 | <0.001 |
| Locked validation after lookup | <0.001 | 0.001 |
| Component publication/sync interval | 1.417 | 3.533 |
| HEAD publication interval | 1.513 | 5.075 |
| Publication→update return cleanup | 0.058 | 0.340 |
| Update exit→parent done | 1.400 | 6.583 |

Percentiles are distributions of individual spans, not additive.
Of the three slowest child samples (top 5%), WAL staging was the
largest disjoint span for two, receipt staging for one. Parent→worker
entry (includes input setup, spawn and process initialization) also
has significant observed P95. The measured native HEAD lock and
receipt lookup are not the largest observed intervals on this fixture.
There is no measured isolated fsync time, and neither data serialization
nor disk-write time may be inferred by subtracting medians.

Source confirms each affected graph's WAL is staged and synced before
the HEAD lock, then paged receipt and candidate HEAD staging continue.
Potential bounded work is a separate investigation of independent
per-graph staging. In particular, WAL batches can refer to shared
seekable scratch spools: naive per-graph threading would race seek/read
and is unsafe without proven isolation or a distinct safe read design.
Do not broaden threads, skip a flush/fsync or verification, or change
publication/receipt ordering based on this evidence. Such a product
candidate requires deterministic failure/rollback/replay tests and
matched measurements. Otherwise retain the current implementation.

[Raw unchanged 100K](p3-native-recorded-phase-100k.jsonl.gz) JSONL
959,392 bytes SHA-256
`68dd5248e9ad15b774681f87ba40e7004bb8a5a61d879a1cc6cd20093c77d8e4`;
gzip 148,548 bytes SHA-256
`3aba561c3ec2545ea1860fc637a9dca816fadf82a2676810f0b1ca2c1199c2d7`.
No private path/credential markers in decoded evidence. The summary
can be reproduced from this artifact without running the observer.

To regenerate the private CLI copy, use a separate detached worktree
with pinned unmodified source and exact stock core objects. Copy the
private diagnostic scripts/header from the evidence checkout; its
product source may already have advanced. Then use the generator:

```sh
git worktree add --detach /tmp/triplebit-recorded-native-source \
  3df1a4a43427be919e728f2ac0a9a00983f18855
cp tests/{benchmark_concurrent_http_attribution,http_concurrent_phase_observer,summarize_concurrent_http_attribution,benchmark_native_recorded_phase,http_native_recorded_phase_observer,prepare_native_recorded_phase_probe,summarize_native_recorded_phase}.py \
  tests/native_recorded_phase_probe.hpp /tmp/triplebit-recorded-native-source/tests/
cd /tmp/triplebit-recorded-native-source
mkdir -p /tmp/triplebit-recorded-native-build
python3 tests/prepare_native_recorded_phase_probe.py \
  /tmp/triplebit-recorded-native-build/main.cpp
g++ -Iinclude -Isrc/cli -Itests -pthread -O2 -std=c++20 -Wall -Wextra -Wpedantic \
  -c /tmp/triplebit-recorded-native-build/main.cpp \
  -o /tmp/triplebit-recorded-native-build/main.o
# Link the private main.o in place of the stock CLI main.o with the
# same stock core objects, in Makefile CORE order, and original link flags.
# The runner requires the exact qualified private executable digest.
mkdir -p /tmp/triplebit-recorded-native-work
timeout 540s taskset -c 0-3 env PYTHONPATH=python python3 -u \
  tests/benchmark_native_recorded_phase.py /path/to/exact/private-triplebit \
  --scratch /tmp/triplebit-recorded-native-work \
  --output /tmp/triplebit-recorded-native-100k.jsonl \
  --logs /tmp/triplebit-recorded-native-100k-logs
python3 tests/summarize_native_recorded_phase.py \
  /tmp/triplebit-recorded-native-100k.jsonl
```

The private source and binary are not product runtime changes.
