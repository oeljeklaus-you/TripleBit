# L3: pin the standalone snapshot and WAL before preparing a checkpoint

With `--pin-inputs`, the initial v5 checkpoint holds the shared lock long enough to
open the base and committed WAL inputs (up to 64 segments). It prepares
from those descriptors, not from filenames reopened after releasing
the lock. This matters if another checkpoint replaces the snapshot and
unlinks the old WAL during the first attempt. Publication still checks
the exact base identity, file generation and committed WAL head under
the writer lock. Guarded and exclusive retries retain their old behavior.
No storage format, WAL publication or sync behavior changes.

## Same-fixture observations

Both modes ran through the same binary on the original 1M/10M S3 fixtures
and the unbounded standalone checkpoint command, starting with 4,096
deletions outside the point query. A second process repeatedly writes
64 new edges per transaction while an HTTP reader probes the benchmark
subject. These are one pair per scale and not steady-state throughput
measurements. The two modes differ only by `--pin-inputs`.

| Edges | Build | Checkpoint wall (s) | ACKs | First / max write (ms) | Write edges/s | Overlap reads | Read p95 / p99 / max (ms) | Reads >100 ms |
| ---: | :--- | ---: | ---: | :--- | ---: | ---: | :--- | ---: |
| 1,000,000 | default | 4.854 | 9 | 1259.58 / 2197.77 | 118.22 | 1961 | 1.77 / 3.70 / 502.39 | 8 |
| 1,000,000 | pin-inputs | 4.249 | 8 | 926.33 / 2069.05 | 119.73 | 1713 | 2.11 / 4.53 / 489.05 | 7 |
| 10,000,000 | default | 28.062 | 21 | 283.19 / 15223.78 | 47.87 | 14966 | 1.64 / 2.51 / 1651.42 | 19 |
| 10,000,000 | pin-inputs | 27.742 | 21 | 273.48 / 15005.89 | 48.41 | 14310 | 2.06 / 4.30 / 1648.17 | 21 |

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
