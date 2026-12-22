# Coordinated durable recorded DATA write phases at fixed WAL depths

Diagnostic, not a throughput or speedup claim. The probe is private to
native tests; the normal write path does not collect phase timestamps.
The existing coordination, receipt validation, WAL/HEAD ordering and
fsync calls are unchanged.

Run from a Release build (with testing enabled):

```sh
TMPDIR=/path/to/ext4 taskset -c 4 ./build/triplebit_recorded_write_phases
TMPDIR=/path/to/ext4 taskset -c 4 ./build/triplebit_recorded_write_phases --paged
```

Each arm builds a synthetic named graph of 16,384 stable triples and
eight toggle triples. At starting depths 0, 8, 32 and 64, the seed
has the same RDF; each of 100 samples copies the same seed at that depth
outside the timed interval. The timed operation is the direct native
bounded coordinated recorded DATA update (64 MiB workspace, 15s
admission timeout) deleting eight and inserting eight triples. The
first arm has no prior receipts; the second has 32 prior zero-change
recorded commits, so a receipt page already exists without changing
the starting WAL depth. After every measured commit, reopen and verify
all RDF, exact receipt digest, versions and effect counts; also verify
the first prior receipt in the paged arm. Validate the starting seed
again before moving to the next depth. Both small fixtures are CTest
smokes. No test data is taken from user systems.

The time intervals are recorded in order, from the start of the public
call through OpenGraph, OpenedGraph, StageWal, StagedWal, AcquireLock,
AcquiredLock, Validated, Published and return. The individual medians
and percentiles are independent order statistics, not additive; total
also includes return overhead. StageReceiptHead is the between-WAL-and-lock
interval, not a fine-grained fsync measurement. For the first receipt,
page/HEAD preparation is inside PublishSync; the paged path pre-stages
the receipt and candidate HEAD outside the publication lock. Both
profiles include all normal durability checks before acknowledgement.

## Results

Linux 6.18.64 / ext4, GCC 14.2 -O2, logical CPU 4 affinity, shared
host. Both runs used the same binary; its exact digest, base commit
and the complete phase percentiles are recorded in [JSON](p2-recorded-write-phases.json).
Each cell below is p50 / p95 milliseconds. All 800 commits and their
reopened RDF and receipts passed; native engine, CLI and installed
HTTP/SDK regression also passed.

| Prior receipts | WAL depth | Total | Open/replay | Apply | Stage WAL | Stage receipt/HEAD | Lock wait | Validate | Publish |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 18.199 / 56.397 | 0.020 / 0.046 | 0.989 / 3.342 | 3.844 / 9.672 | 0.011 / 0.016 | 0.028 / 0.096 | 0.032 / 0.119 | 11.005 / 45.428 |
| 0 | 8 | 16.261 / 30.976 | 1.310 / 4.007 | 0.939 / 2.437 | 3.253 / 8.119 | 0.011 / 0.013 | 0.026 / 0.083 | 0.042 / 0.073 | 9.298 / 19.442 |
| 0 | 32 | 28.008 / 69.309 | 5.303 / 14.684 | 0.959 / 5.485 | 4.682 / 11.494 | 0.011 / 0.016 | 0.025 / 0.110 | 0.068 / 0.500 | 13.558 / 42.772 |
| 0 | 64 | 29.516 / 73.711 | 9.904 / 24.247 | 0.916 / 4.048 | 4.033 / 11.121 | 0.011 / 0.068 | 0.026 / 0.189 | 0.099 / 0.773 | 11.080 / 34.370 |
| 32 | 0 | 20.591 / 37.943 | 0.023 / 0.083 | 1.246 / 3.851 | 4.306 / 10.491 | 8.606 / 18.693 | 0.024 / 0.073 | 0.033 / 0.110 | 4.308 / 8.938 |
| 32 | 8 | 20.721 / 47.642 | 1.316 / 3.509 | 0.800 / 2.825 | 4.175 / 11.416 | 7.619 / 18.067 | 0.024 / 0.055 | 0.042 / 0.092 | 3.948 / 13.467 |
| 32 | 32 | 20.981 / 34.733 | 4.370 / 7.793 | 0.852 / 2.412 | 3.483 / 7.987 | 6.063 / 12.658 | 0.021 / 0.052 | 0.064 / 0.195 | 3.190 / 9.258 |
| 32 | 64 | 27.301 / 53.143 | 9.805 / 24.612 | 0.904 / 2.877 | 3.866 / 11.513 | 7.036 / 18.445 | 0.022 / 0.061 | 0.094 / 0.411 | 3.539 / 9.691 |

Deep WAL replay becomes material: at depth 64 the median opens take
approximately 10 ms, up from less than 0.03 ms at depth zero. At shallow
depth, WAL staging and receipt/HEAD/directory durability are the major
measured intervals. Median lock acquisition and validation remain below
0.11 ms in this serial fixture. The next experiments should target
replay at depth and overlapping independent staging I/O, preserving
all fsyncs and authoritative validation. This serial diagnostic is not
a concurrency test, power-loss durability proof, or production SLA.
The two receipt scenarios are not a controlled performance A/B.
