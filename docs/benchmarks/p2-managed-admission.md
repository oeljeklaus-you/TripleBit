# P2: Admit same-graph writers before opening a snapshot

The [phase profile](p2-managed-write-phases.md) showed that losing writers had
already opened the graph and staged a synced WAL. This benchmark tests whether
queueing **before** that work is worthwhile. It does **not** add a queue to the
engine or change when a write becomes durable.

## Design and scope

- **Control:** four writers use the current optimistic graph-edit transaction;
  the harness retries graph-version conflicts with a fresh transaction.
- **Candidate:** the same four writers take a FIFO ticket before opening that
  graph's transaction, then hold the ticket until commit or rollback. Each
  writer has at most one outstanding request. Writes to the other three graphs
  are not part of this comparison. The existing publication lock and version
  checks still run.
- **What we compare:** each fresh fixture has the same four graphs, 256 timed
  atomic status replacements and either zero or 64 committed segments on the
  active graph at the start. Prepare the 64 segments with distinct edits before
  timing. The two policies run on separate identical fixtures at each depth;
  their run order is reversed at the deeper start.
- **Read load:** two readers alternate scheduled slots 1 ms apart. They cycle
  through the same four graphs and skip missed slots instead of doing catch-up bursts, and we report skipped slots
  and completed samples. Read latency includes opening the committed graph
  and processing its WAL, but not scheduled idle time. Write timing starts
  **before** any queue wait, ends after the durable acknowledgement, and
  includes retries in the control. The candidate additionally reports queue
  wait on its own.
- **Correctness:** verify the old captured snapshot, atomic read values,
  expected WAL segment count, and every RDF term and graph name after reopen and
  checkpoint. No latency threshold in CI; `--smoke` uses 24 writes and the
  zero/eight starting depths, plus the existing deterministic conflict controls.

This is a policy experiment in one process for blind edits to one existing
graph. Neither cross-process isolation nor HTTP routing changes. An actual
service queue would need capacity limits, cancellation, crash and external
writer tests, and explicit multi-graph policy. A ticket taken after reading a
snapshot would not fix stale transactions. Batch commit or narrowing conflict
checks would change separate tradeoffs and are not implemented here.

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

Three paired runs on one Linux x86-64 virtual machine (AMD EPYC 9V74,
9 visible CPUs, GCC 14.2 at `-O2`, ext4). All 256 logical edits per row
committed, and reopened RDF matched the fixture after every run. These
are observed short-burst samples, not a steady-state capacity claim.

| Run | Start WAL segments | Policy | Conflicts / attempts | Commits/s | Write p99 ms | Queue p99 ms | Read samples / missed slots | Read p99 ms |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | optimistic | 661/917 | 176.7 | 180.7 | n/a | 1,443 / 5 | 3.60 |
| 1 | 0 | early-admission | 0/256 | 211.3 | 32.6 | 24.7 | 1,198 / 14 | 3.62 |
| 1 | 64 | optimistic | 620/876 | 118.7 | 231.8 | n/a | 1,916 / 238 | 5.66 |
| 1 | 64 | early-admission | 0/256 | 170.4 | 45.2 | 39.9 | 1,425 / 76 | 4.66 |
| 2 | 0 | optimistic | 638/894 | 160.5 | 196.3 | n/a | 1,568 / 25 | 4.11 |
| 2 | 0 | early-admission | 0/256 | 220.8 | 37.0 | 29.3 | 1,144 / 7 | 3.44 |
| 2 | 64 | optimistic | 613/869 | 162.1 | 287.7 | n/a | 1,455 / 122 | 4.54 |
| 2 | 64 | early-admission | 0/256 | 191.3 | 31.0 | 24.7 | 1,325 / 12 | 3.73 |
| 3 | 0 | optimistic | 509/765 | 200.3 | 202.8 | n/a | 1,269 / 8 | 3.73 |
| 3 | 0 | early-admission | 0/256 | 226.5 | 25.2 | 20.1 | 1,126 / 3 | 3.62 |
| 3 | 64 | optimistic | 600/856 | 174.0 | 224.2 | n/a | 1,367 / 102 | 4.48 |
| 3 | 64 | early-admission | 0/256 | 188.8 | 29.4 | 23.2 | 1,314 / 40 | 4.19 |

Early admission eliminated conflicts in these isolated runs. With zero starting
segments, write p99 was 25–37 ms instead of 181–203 ms; with 64 starting
segments it was 29–45 ms instead of 224–288 ms. These are logical write tails
including queueing, not just the cost of a successful commit call. Timed
windows were shorter under admission, so successful read counts cannot be
compared as though the workloads ran for the same duration. The same offered
arrival cadence and skipped-slot counts make that difference explicit.

The result supports prototyping bounded, explicit admission for known,
single-graph embedded edits, with queue wait exposed. It does not by itself
justify replacing optimistic writes, adding HTTP concurrency, or weakening
the publication lock or conflict policy.
