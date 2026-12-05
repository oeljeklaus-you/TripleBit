# Managed checkpoint: group larger bounded WAL tails

Baseline: commit `7f6acb8`. Same host, compiler flags, pinned S3 data, and
driver. Two HTTP disk readers verify atomic visibility in the default and
named graph while one CLI writer replaces both graphs' markers, four edits per
transaction. Of 72 transactions, 64 are acknowledged during initial staging
and contribute 128 small WAL inputs. Transaction 65 waits for the first
`waiting_to_publish` event before beginning its first attempt.

| Edges | Variant | Rebuilds | Longest checkpoint lock hold (ms) | Checkpoint (s) | First gated writer attempt (ms) | Overlapping HTTP reads | HTTP read p99 (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | baseline | 1 | 1188.30 | 2.990 | 1191.55 | 58 | 24.62 |
| 1,000,000 | grouped | 0 | 10.80 | 1.755 | 12.04 | 34 | 26.06 |
| 10,000,000 | baseline | 1 | 8604.75 | 17.317 | 8643.66 | 325 | 24.56 |
| 10,000,000 | grouped | 0 | 8.46 | 7.569 | 10.47 | 142 | 29.38 |

All 72 transactions were acknowledged for each run; every first gated attempt
conflicted and its retry committed. Sorted N-Quads after reopen matched the
independently constructed expected contents for every run, including both graph
markers. The lock-hold and gated-writer numbers are separate observations.
The shorter checkpoint changes the read sample count; the results do not show
a read p99 improvement and are not a steady-state throughput claim.

When more than 32 input segments arrive during staging, the implementation
groups canonical batches in order into one WAL file per affected graph,
retaining independent checksums on input and atomic durable catalog publication.
Small tails retain the previous per-segment path. The aggregate limit is
256 input segments and 1 MiB of original bytes. Excess or incompatible changes
retain the existing lock-held rebuild. Engine tests cover alternating edits,
over-limit fallback, abrupt exit before and after HEAD publication, and old
pinned readers.

Use the pinned fixtures described in [the checkpoint benchmark](l3-managed-checkpoint-tail-rebind.md)
and the same driver for both binaries:

```sh
python tests/l3_managed_overlap.py "$FIXTURES" "$CHECKOUT" "$NEW_RESULTS" \
  --checkpoint-timing --commits 72 --gate-ordinal 65
```

[Raw samples, executable digests, and reopened digests](l3/managed-checkpoint-grouped-tail.json).
