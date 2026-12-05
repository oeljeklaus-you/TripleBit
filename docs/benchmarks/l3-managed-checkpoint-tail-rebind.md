# Managed checkpoint: preserve a bounded concurrent WAL tail

Baseline: `6a9aca9`. Linux, same host and compiler flags, same pinned S3 data and
test driver. Two disk-backed HTTP readers and 12 transactions replace markers
in the default and a named graph. Each transaction adds one WAL segment per
graph. Both variants run with the same 64 MiB checkpoint and 4 MiB writer
budgets per graph and unchanged durability settings.

| Edges | Variant | Writes committed during first stage | Rebuilds | Longest writer lock hold, ms | Checkpoint total, s | Overlapping read samples |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | baseline | 12/12 | 1 | 1194.85 | 2.572 | 50 |
| 1,000,000 | bounded tail | 12/12 | 0 | 33.23 | 1.517 | 30 |
| 10,000,000 | baseline | 12/12 | 1 | 7702.98 | 14.915 | 287 |
| 10,000,000 | bounded tail | 12/12 | 0 | 30.29 | 6.967 | 136 |

Writer lock hold is measured inside the checkpoint, not client write latency.
These are individual paired runs, not a steady-state tail or throughput claim.
The candidate compacts the captured prefix and keeps the bounded tail as ordered
WAL for the new base generations. Over-limit or incompatible tails still use
the locked rebuild. Fresh reopen sorted N-Quads matched the independently
constructed expected contents at both scales. Engine regression checks ordered
insert/delete replay, fallback, abrupt exit on either side of the HEAD
publication, and vacuum with an old reader pinned.

Raw timings, client samples, and reopened digests:
[`managed-checkpoint-tail-rebind.json`](l3/managed-checkpoint-tail-rebind.json).
Run with the S3 fixture using:

```sh
python3 tests/l3_managed_overlap.py /absolute/fixtures /absolute/repo /absolute/new-output --checkpoint-timing
```
