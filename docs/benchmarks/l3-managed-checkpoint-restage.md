# Managed checkpoint: restage once outside the write lock

Baseline: `22c51af`. Same Linux host and pinned S3 fixtures, two disk HTTP
readers and a continuous CLI writer. The writer performs 400 two-graph
transactions, four edits per commit, without an artificial checkpoint gate.
Both binaries use the same 64 MiB checkpoint and 4 MiB writer workspace
per graph, and the same durable write and publication steps.

| Edges | Variant | Unlocked restages / locked rebuilds | Checkpoint (s) | Longest lock hold (ms) | Writes overlapping checkpoint, n | Write p95 / p99 / max (ms) | Acknowledged edits/s |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1M | baseline | 0 / 0 | 1.690 | 9.93 | 123 | 17.57 / 20.00 / 180.13 | 113.53 |
| 1M | restage | 0 / 0 | 1.587 | 7.85 | 111 | 19.29 / 76.14 / 96.85 | 107.92 |
| 10M | baseline | 0 / 1 | 15.571 | 7893.14 | 339 | 34.79 / 104.18 / 7894.94 | 97.77 |
| 10M | restage | 1 / 0 | 16.234 | 39.55 | 400 | 38.78 / 57.62 / 296.45 | 164.49 |

On the 10M dataset the first stage acknowledged 336 (baseline) and 354
(restage) transactions, each adding two WAL segments. The baseline rebuilt
under the writer lock; a writer attempt conflicted after 7.89 s and its
retry succeeded. The candidate finished with an unlocked restage and
acknowledged all 400 without a conflict. The 10M HTTP read p95/p99 was
34.32/54.06 ms (260 overlapping samples) versus 40.82/54.34 ms (261).
The 1M runs did not hit the restage path; their sample counts and results
show run-to-run variation. Every run acknowledged all 400 transactions
and matched its independently generated sorted N-Quads digest after reopen.

One unlocked restage is permitted only for append-only sources that exceed
256 segments or 1 MiB. A second conflict or a structural conflict falls
back to the final lock-held rebuild. The limits on lock-held copy are
unchanged, read snapshots stay pinned, and publication is atomic. The
benchmark shows a burst improvement, not a bounded maximum under all
loads or a steady-state throughput claim.

Use `tests/l3_managed_overlap.py` for both binaries:

```sh
python tests/l3_managed_overlap.py "$FIXTURES" "$CHECKOUT" "$NEW_RESULTS" \
  --checkpoint-timing --commits 400
```

[Raw samples, executable and reopened digests](l3/managed-checkpoint-restage.json).
