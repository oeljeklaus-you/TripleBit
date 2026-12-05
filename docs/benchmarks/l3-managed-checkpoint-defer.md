# L3: defer instead of rebuilding under the writer lock

Both runs used the same build and the pinned 10M managed fixture, a two-graph
writer making 800 acknowledged four-edit transactions, and two HTTP disk
readers watching the committed marker in both graphs. The writer starts when
the first checkpoint attempt has pinned its catalog. There is no pause or
gate between the overlapping writes. The opt-in and default policies use
the same checkpoint logic until it would otherwise rebuild under the writer
lock.

| Policy | Checkpoint outcome | Checkpoint wall | Longest writer lock hold | Overlap write p95 / p99 / max | Overlap read p95 / p99 / max |
| --- | --- | ---: | ---: | ---: | ---: |
| Default | Published on final, locked attempt | 17.079 s | 5,682.77 ms | 34.79 / 49.70 / 5,685.22 ms (503 attempts) | 37.17 / 48.49 / 70.16 ms (276 reads) |
| No locked rebuild | Deferred, status 75 | 12.291 s | 34.73 ms | 33.83 / 43.67 / 450.69 ms (522 attempts) | 30.73 / 65.89 / 159.10 ms (204 reads) |

A deferred run does not complete a full checkpoint; these wall times are not
throughput comparisons for the same completed maintenance. A later idle retry
publishes the same logical data. The readers did not see partial writes.
The exact reopen digest is compared against independently constructed sorted
N-Quads, not just a row count. Under this load the option avoided the locked
rebuild, but the read tail got worse and ordinary lock/retry latency remained.
These tests do not establish L3 acceptance.

A separate gated 1M Linux CLI check committed 129 cross-graph transactions
during each of the two optimistic attempts. The default took a 912.99 ms
locked rebuild, while deferral held the lock at most 9.14 ms, returned 75,
and kept the exact last-writer HEAD. Both kept all 258 acknowledgments and
matched the same independent N-Quads digest; the opt-in quiet retry also matched.

From the repository root, use absolute paths to the S3 fixtures, built repo
and empty output directory. Run the same command twice with different output
paths, appending `--no-locked-rebuild` to the second run:

```sh
python3 tests/l3_managed_overlap.py "$FIXTURES" "$REPO" "$OUT" \
  --scales 10000000 --commits 800 --reads 12 --checkpoint-timing
```

[Raw samples, phase timings and reopen checks](l3/managed-checkpoint-defer.json.gz).
