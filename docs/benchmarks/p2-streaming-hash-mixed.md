# Streaming fingerprints under concurrent same-graph recorded writes

The scoped-cache microbenchmark showed lower median read latency and
worker CPU across unrelated-graph commits. This experiment isolates the
same native change under recorded writes to the queried graph, with
identical opt-in named scoping and replay reuse in both arms.

```sh
TMPDIR=/path/to/ext4 taskset -c 4-7 python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/streaming-triplebit /path/to/triplebit-serve --items 65536 --seconds 60 \
  --read-rate 6 --write-rate 2 --threshold 32 \
  --baseline-binary /path/to/pre-streaming-triplebit --reuse-both-binaries
```

Same ext4 Linux cloud host, fixed 65,536-point fixture, two readers and one
recorded writer, reversed arm order:

| Trial/order | Binary | Reads / 720 | Writes / 120 | Read p50 / p95 ms | Write p50 / p95 ms |
|---|---|---:|---:|---:|---:|
| 0 first | Baseline | 714 | 120 | 62.381 / 187.116 | 71.614 / 195.205 |
| 0 second | Streaming | 713 | 120 | 58.099 / 173.794 | 83.832 / 232.697 |
| 1 first | Streaming | 720 | 120 | 52.120 / 153.243 | 75.570 / 211.964 |
| 1 second | Baseline | 711 | 120 | 46.400 / 158.869 | 54.867 / 181.460 |

The candidate did not improve read medians in both rounds. It completed
all 720 offered reads in one arm but missed seven in the other; the
baseline missed six and nine. Observed write median and tail dispatch to
completion were higher in both streaming arms. Neither pair completed
all the offered load, so these are not matched latency comparisons.
All 480 recorded writes and acknowledgement receipts were fully verified
after reopening, and all arms yielded identical 65,664-quad RDF with
no maintenance failures. The evidence does not establish higher
mixed-write throughput or production tail improvement. Keep named
replay reuse opt-in; do not weaken fingerprint coverage or other
integrity checks to reduce this overhead.
[Raw evidence with binary digests](p2-streaming-hash-mixed.json).
