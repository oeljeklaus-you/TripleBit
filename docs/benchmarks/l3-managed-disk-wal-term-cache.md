# Managed disk replay: exact term ID reuse

Baseline: `19169f6`. Each run executes 400 serial transactions with four
effective edits each across two graphs. A CLI run launches one process per
transaction; the C++ probe keeps one process and measures the same begin,
prepare, and durable commit calls. No checkpoint or HTTP readers run in
these isolated measurements. Workspace is 4 MiB per graph.

| Edges | Entry point | Variant | Acknowledged edits/s | Transaction p95 / p99 (ms) | Total prepare (s) |
| ---: | --- | --- | ---: | ---: | ---: |
| 1,000,000 | cli | base | 193.75 | 30.57 / 39.21 | not measured |
| 1,000,000 | cli | candidate | 207.80 | 33.07 / 55.08 | not measured |
| 1,000,000 | direct | base | 246.51 | 25.43 / 32.38 | 3.978 |
| 1,000,000 | direct | candidate | 269.46 | 28.42 / 45.70 | 3.893 |
| 10,000,000 | cli | base | 193.83 | 31.56 / 39.70 | not measured |
| 10,000,000 | cli | candidate | 212.43 | 27.60 / 35.13 | not measured |
| 10,000,000 | direct | base | 285.78 | 22.92 / 25.35 | 3.733 |
| 10,000,000 | direct | candidate | 282.00 | 22.72 / 26.11 | 3.646 |

All variants acknowledged 400 commits and independently matched sorted
N-Quads after a fresh reopen. These are single paired runs; the CLI result
includes process launch, and the prepare phase includes replay and staging.
A throughput gain is not a general p99 or concurrent-workload improvement.

To isolate preparation from process launch, fsync, and catalog evolution, a
second control uses the same immutable 1M catalog for both builds after 300
marker transactions. Each round runs 100 preparations of the identical next
transaction, rolling back before publication, with variants alternated. The
catalog digest was unchanged. Per-round preparation medians were
13.73/14.04/14.25 ms before and 12.41/12.16/12.33 ms after; p95 was
15.72/16.40/15.83 ms before and 13.90/15.03/14.81 ms after. Use the write probe
to seed 300 commits and `tests/l3_disk_replay_prepare.cpp` to reproduce the
rollback-only control against each build. Its raw samples are kept separately
from the fully committed runs in the JSON.

The cache exists only for one disk replay. It keeps up to 32 short canonical
spellings and their successfully resolved term IDs, with an exact check on
every hit. It does not cache misses, skip WAL checksums, change the format, or
change commit locking and sync behavior. Longer or evicted terms follow the
previous checked lookup path. The fixed scratch is within the existing disk
replay reserve. Independent tests cover replacements, terms longer than the
cache key, pinned readers, and rejection of a corrupt WAL segment.

Reproduce with the pinned managed seeds from
[the checkpoint benchmark](l3-managed-checkpoint-restage.md). Build each
checkout with the same options and link the probe to its core objects:

```sh
make -C "$CHECKOUT" all
mkdir -p "$NEW_RESULTS"
c++ -std=c++20 -O2 -I"$CHECKOUT/include" tests/l3_disk_replay_probe.cpp \
  $(find "$CHECKOUT/build/src" -name '*.o' ! -path '*/cli/*' | sort) \
  -lpthread -lcrypto -lpcre2-8 -o "$NEW_RESULTS/probe"
python tests/l3_disk_replay.py "$FIXTURES" "$CHECKOUT" "$NEW_RESULTS"
```

[Raw samples, executable and reopened digests](l3/managed-disk-wal-term-cache.json).
