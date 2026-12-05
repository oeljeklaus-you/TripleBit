# L3: pin the standalone snapshot and WAL before preparing a checkpoint

**Benchmark correction:** The initial report mislabeled runs because
the harness accepted `--pin-inputs` without forwarding it. The table
and raw data below replace those numbers. The corrected harness records
the flags used to launch each checkpoint.

With `--pin-inputs`, the initial v5 checkpoint holds the shared lock long enough to
open the base and committed WAL inputs (up to 64 segments). It prepares
from those descriptors, not from filenames reopened after releasing
the lock. This matters if another checkpoint replaces the snapshot and
unlinks the old WAL during the first attempt. Publication still checks
the exact base identity, file generation and committed WAL head under
the writer lock. Guarded and exclusive retries retain their old behavior.
At this revision the option did not rebind the WAL or change the on-disk encoding.

## Same-fixture observations

Both modes ran through the same `f5f94c7` binary on the original 1M/10M S3 fixtures
and the unbounded standalone checkpoint command, starting with 4,096
deletions outside the point query. A second process repeatedly writes
64 new edges per transaction while an HTTP reader probes the benchmark
subject. These are one pair per scale and not steady-state throughput
measurements. The two modes differ only by `--pin-inputs`.

| Edges | Build | Checkpoint wall (s) | ACKs | First / max write (ms) | Write edges/s | Overlap reads | Read p95 / p99 / max (ms) | Reads >100 ms |
| ---: | :--- | ---: | ---: | :--- | ---: | ---: | :--- | ---: |
| 1,000,000 | default | 4.556 | 7 | 1186.67 / 2320.18 | 97.91 | 1907 | 1.71 / 3.67 / 525.61 | 6 |
| 1,000,000 | pin-inputs | 4.481 | 11 | 246.63 / 2412.87 | 156.36 | 1385 | 1.70 / 6.70 / 361.84 | 11 |
| 10,000,000 | default | 27.844 | 19 | 8193.82 / 14789.07 | 43.63 | 15384 | 1.87 / 3.73 / 1572.57 | 19 |
| 10,000,000 | pin-inputs | 27.663 | 42 | 297.55 / 15449.16 | 97.09 | 9581 | 2.27 / 4.59 / 1598.63 | 41 |

Every run matches an independently constructed sorted digest including
all its acknowledged writes. Successful write counts differ because the
writer stops when the checkpoint ends. Tail behavior remains workload
dependent. Earlier writes can add work to the guarded retry, so the
maximum wait or read p99 can increase despite faster initial writes.
This is why the default remains unchanged and the option does not close L3.

A deterministic test pauses the initial checkpoint just after releasing
the shared lock and before loading any rows. A writer then commits and a
second checkpoint replaces and cleans up the inputs before the first
one resumes. Both eager and bounded preparation complete without using
a stale pathname, and neither can publish the obsolete view. A Linux
soft descriptor limit of 12 with 20 segments exercised the locked
fallback and the previous binary could verify, write and checkpoint
the new snapshot without changing the RDF result.

Run each pair with the same built binary and pinned fixtures. Append
`--pin-inputs` and use a new output path for the opt-in run:

```sh
python3 tests/l3_checkpoint_concurrency.py "$CLI" --dataset-dir "$FIXTURE" --output "$OUT"
```

[Raw reads, writes, and reopen digests](l3/standalone-pinned-prep.json.gz).
