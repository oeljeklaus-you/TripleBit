# Standalone HTTP reader: replay only a verified new WAL suffix

A long-lived single `DiskReader` may now extend its cached v5 disk overlay
when the committed head advances. Under the shared snapshot lock it checks
the base identity and file fingerprint, then the file fingerprints of the
previously replayed prefix (device, inode, size, mtime and ctime). New
segments still go through the original checksum and payload validation.
This does not change WAL files, write acknowledgement, or checkpoint
publication.

The engine mutates an overlay only if the reader cache is its sole owner.
Returning another `Store` keeps the earlier view immutable and forces a
separate full replay. Changed prefix, base replacement, no verified prefix,
a statistics sidecar, legacy format or more than 64 segments also use the
full path. On suffix replay failure, the cache discards the partial view
and reopens from the full verified log. A one-shot `Store::open_disk` keeps
the original full replay without recording prefix fingerprints.

## Same-host evidence

The baseline is commit `05bc3c5` (already includes the opt-in durable
checkpoint handoff). Every operation is compared against the original
S3 citation fixtures and an independent sorted reopen check. Both
binaries acknowledge forty 64-triple edits in each run. Workloads are the
[standalone raw edit test](../../tests/l3_standalone_edit.py) and the
[fixed checkpoint overlap test](../../tests/l3_standalone_checkpoint_fixed.py).
The latter invokes the actual `--pin-inputs` option in both binaries.
[Raw samples and digests](l3/standalone-read-suffix.json.gz) are included.

### Edits without a checkpoint

The closed-loop HTTP client submits its next query as soon as the previous
one completes. The faster reader can therefore submit substantially more
queries within the same window. This is not a constant-rate comparison of
writer throughput. The paced `--paced` case schedules exactly 160 requests
at 50 ms nominal intervals and catches up after slow responses rather than
dropping requests. It is a separate, lower-demand control.

| Workload | Engine | Verified reads | Read p95 / p99 / max (ms) | Reads >100 ms | Commits/s |
|---|---|---:|---:|---:|---:|
| 1M closed-loop | before | 1,391 | 4.14/141.66/197.91 | 40 | 6.19 |
| 1M closed-loop | suffix | 3,939 | 4.25/8.89/18.36 | 0 | 5.44 |
| 10M closed-loop | before | 1,662 | 2.55/149.91/187.44 | 40 | 5.97 |
| 10M closed-loop | suffix | 5,701 | 1.90/5.63/63.77 | 0 | 5.20 |
| 1M closed-loop (reverse order) | before | 1,427 | 2.60/154.50/235.01 | 40 | 6.34 |
| 1M closed-loop (reverse order) | suffix | 4,934 | 1.96/5.89/77.94 | 0 | 7.08 |
| 1M paced (same 160 requests) | before | 160 | 152.37/198.96/200.81 | 40 | 6.42 |
| 1M paced (same 160 requests) | suffix | 160 | 5.84/16.83/35.40 | 0 | 7.21 |

### Fixed-window checkpoint overlap

The 1M window is 12 seconds and the 10M window is 30 seconds. “Both”
counts reads that overlap the checkpoint and at least one in-flight CLI
write process (including any process wait). At 10M the whole-window
read p99 rises slightly even though the tail while both operations were
in flight, the worst read, and the count over 100 ms all improve.

| Fixture / engine | Verified reads | Fixed-window p99 (ms) | Checkpoint p99 (ms) | Both: p99 (samples) | Fixed-window reads >100 ms | Write max (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 1M / before | 6,040 | 7.10 | 170.45 | 170.45 ms (374) | 15 | 351.54 |
| 1M / suffix | 7,966 | 5.14 | 7.91 | 7.91 ms (1,540) | 0 | 249.61 |
| 10M / before | 17,064 | 3.97 | 6.16 | 214.24 ms (330) | 41 | 348.61 |
| 10M / suffix | 20,905 | 4.26 | 4.90 | 6.12 ms (5,442) | 2 | 359.28 |

The engine suite verifies retained-reader isolation, multi-segment append,
changed prefixes with restored mtime, corrupt suffix rejection without
exposing a partial view, sidecars, checkpoints and the 64-segment cap.
CLI, managed recovery and HTTP/SDK regressions were also exercised.
These are measured bounds for the documented single-node scenarios,
not general multiwriter performance or L3 acceptance.
