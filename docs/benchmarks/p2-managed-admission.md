# P2: Admit same-graph writers before opening a snapshot

The [phase profile](p2-managed-write-phases.md) showed that losing writers had
already opened the graph and staged a synced WAL. This benchmark now calls
the [actual source-only C++ wrapper](../../experiments/write_admission/README.md),
not a stand-in, to test queueing **before** that work. It does not change
the engine's default policy or when a write becomes durable.

## Design and scope

- **Control:** four writers use the current optimistic graph-edit transaction;
  the harness retries graph-version conflicts with a fresh transaction.
- **Candidate:** the same four writers call `GraphEditAdmission::apply` with
  one active slot and up to four waiters. Each writer has at most one outstanding
  request; all four can be waiting briefly between active calls.
  The wrapper must report one applied delete and one applied insert
  per call; any rejected or conflicting call fails the run rather than
  retrying. The existing publication lock and version checks still run.
- **What we compare:** each fresh fixture has the same four graphs, 256 timed
  atomic status replacements and either zero or 64 committed segments on the
  active graph at the start. Prepare the 64 segments with distinct edits before
  timing. The two policies run on separate identical fixtures at each depth;
  their run order is reversed at the deeper start.
- **Read load:** two readers alternate scheduled slots 1 ms apart. They cycle
  through the four graphs and skip missed slots rather than catch up in bursts.
  Read latency includes opening the committed graph and processing its WAL,
  not scheduled idle time. Logical write timing starts **before** any queue
  wait and ends at durable acknowledgement, including retries in the control.
  The candidate also reports time acquiring its ticket and time in native
  `commit()` using the wrapper's opt-in timing; neither measures time waiting
  for the publication lock by itself.
- **Correctness:** verify the old captured snapshot, atomic read values,
  expected WAL segment count, and every RDF term and graph name after reopen and
  checkpoint. No latency threshold in CI; `--smoke` uses 24 writes and the
  zero/eight starting depths, plus the existing deterministic conflict controls.

This is a one-process experiment for blind edits to one existing graph.
It does not measure HTTP, multiple wrapper instances, external writers,
rejection under sustained overload or cross-process admission. The wrapper's
separate regression test covers queue capacity, cancellation and a conflicting
native writer. Batch commit and multi-graph admission are not implemented here.

## Reproduce

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target triplebit_contention --parallel
mkdir -p ./p2-data
for run in 1 2 3; do
  TMPDIR="$PWD/p2-data" build/triplebit_contention --admission > "p2-data/admission-$run.jsonl"
done
```

## Measured example

Three paired runs on one Linux x86-64 VM (AMD EPYC 9V74, 9 visible CPUs,
GCC 14.2 at `-O2`, ext4), with optional internal phase tracing off. Each
row completed all 256 logical edits and verified the exact RDF. The
[earlier stand-in experiment](https://github.com/oeljeklaus-you/TripleBit/blob/c4cd47b0852d99b538dab66b93689c55a9465fbd/docs/benchmarks/p2-managed-admission.md)
is kept separately; none of its measurements appear below.

| Run | Start WAL | Policy | Conflicts / attempts | Commits/s | Write p99 ms | Queue p99 ms | Native commit p99 ms¹ | Read samples / missed | Read p99 ms |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | optimistic | 629/885 | 110.2 | 218.3 | n/a | 16.01 | 2,202 / 122 | 4.75 |
| 1 | 0 | graph-edit-admission | 0/256 | 144.6 | 50.0 | 37.36 | 9.20 | 1,754 / 15 | 3.66 |
| 1 | 64 | optimistic | 675/931 | 132.8 | 338.5 | n/a | 12.34 | 1,654 / 272 | 5.67 |
| 1 | 64 | graph-edit-admission | 0/256 | 128.4 | 44.7 | 34.95 | 8.83 | 1,902 / 91 | 4.46 |
| 2 | 0 | optimistic | 685/941 | 158.7 | 157.7 | n/a | 12.16 | 1,559 / 53 | 4.35 |
| 2 | 0 | graph-edit-admission | 0/256 | 198.1 | 34.9 | 28.04 | 6.99 | 1,284 / 8 | 3.74 |
| 2 | 64 | optimistic | 645/901 | 146.8 | 222.4 | n/a | 10.26 | 1,583 / 158 | 4.59 |
| 2 | 64 | graph-edit-admission | 0/256 | 153.7 | 39.6 | 31.39 | 9.02 | 1,559 / 105 | 5.12 |
| 3 | 0 | optimistic | 707/963 | 173.7 | 206.0 | n/a | 7.50 | 1,440 / 33 | 4.13 |
| 3 | 0 | graph-edit-admission | 0/256 | 153.5 | 56.6 | 45.37 | 14.46 | 1,602 / 64 | 4.54 |
| 3 | 64 | optimistic | 683/939 | 145.5 | 299.9 | n/a | 11.53 | 1,592 / 165 | 4.60 |
| 3 | 64 | graph-edit-admission | 0/256 | 118.6 | 50.8 | 40.41 | 10.87 | 1,932 / 226 | 6.41 |

¹ Successful native `commit()` calls only, not end-to-end write latency.

With zero starting segments, end-to-end write p99 moved from 157.7–218.3 to
34.9–56.6 ms; with 64 segments, from 222.4–338.5 to
39.6–50.8 ms. The wrapper had no conflicts in these isolated runs.
It completed more commits per second in 3 of six pairs, so the tail
improvement did not guarantee a throughput gain. The measured write
windows varied, so do not compare completed read counts as if they
shared a duration. Missed slots and read p99 are samples, not an SLO.

These are short-burst results for an explicit embedded path, not evidence
of production capacity, service fairness or higher throughput at every load.
