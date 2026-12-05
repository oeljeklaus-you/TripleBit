# L3: measured managed checkpoint phases

The [same 1M/10M experiment](l3-managed-checkpoint-staging.md) was
repeated with the managed checkpoint's `--timing` option and the same
durability and workspace settings. Two readers verify consistent disk-backed
results during the checkpoint; all 12 writer commits finish during the
initial staging attempt. The same-graph commits cause a single rebuild.

| Input edges | Attempt | Writer wait ms | Writer held ms | Open + WAL replay ms | Encode ms | Snapshot sync ms | Install ms | Catalog publish ms |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | First attempt | 0.026 | 7.195 | 0.195 | 1178.174 | 331.534 | 0.000 | 0.000 |
| 1,000,000 | Locked rebuild | 0.005 | 1177.470 | 0.546 | 1115.697 | 57.199 | 1.873 | 1.806 |
| 10,000,000 | First attempt | 0.024 | 32.687 | 0.324 | 8995.755 | 151.799 | 0.000 | 0.000 |
| 10,000,000 | Locked rebuild | 0.007 | 6913.113 | 0.693 | 6900.661 | 8.657 | 1.338 | 1.440 |

The first attempt's time holding the writer lock is mostly revalidation and
discarding files, not writing the new snapshot. On retry, the snapshot and
indexes are encoded under the writer lock. A command can therefore still
delay a writer arriving during a rebuild; the earlier throughput result
does not measure that arrival pattern. Lock hold spans other columns and
must not be added to their totals. This is a paired workload continuation,
not a broader estimate of lock contention.

The independently sorted N-Quads digests after reopen match the prior run
at both sizes. [Raw measurements](l3/managed-checkpoint-timing.json)
include the other timing fields and individual read and write samples.

```sh
python3 tests/l3_managed_overlap.py /path/to/fixtures /path/to/built-repo /path/to/new-output --checkpoint-timing
```
