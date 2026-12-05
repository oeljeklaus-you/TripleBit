# L3: batch sequential index reads during full checkpoints

The bounded snapshot writer reuses its 4 KiB dictionary copy buffer to
read runs of whole term, lexical and posting records. Each record still
has its CRC verified individually, and the existing ID, order and bounds
checks remain. Sparse lookups, snapshot bytes, writer serialization,
flush/fsync and catalog publication are unchanged.

## Same-host comparison

Baseline: `51d55fb`. Both Make release builds use GCC and `-O2`. For each
input size, four naturally overlapping writers commit 120 two-edit
transactions each (two writers on the default graph, two on distinct
named graphs). Two disk-backed HTTP readers verify every observed marker
is committed and nondecreasing. The full checkpoint starts about 350 ms
after the writers; the readers continue through checkpoint completion.
Writer and checkpoint workspaces are 4 MiB and 64 MiB per graph.

| Edges | Build | Full checkpoint wall (s) | Encode by attempt (s) | Write edits/s | Write p95 / p99 (ms) | Overlapping reads | Read p95 / p99 / max (ms) |
| ---: | :--- | ---: | :--- | ---: | :--- | ---: | :--- |
| 1,000,000 | base | 2.950 | 1.566 / 1.220 | 285.22 | 62.73 / 154.27 | 68 | 17.42 / 19.53 / 19.53 |
| 1,000,000 | candidate | 1.005 | 0.935 | 316.17 | 63.82 / 124.93 | 24 | 28.94 / 29.28 / 29.28 |
| 10,000,000 | base | 15.831 | 8.096 / 7.327 | 282.71 | 63.47 / 141.57 | 358 | 21.72 / 33.39 / 39.81 |
| 10,000,000 | candidate | 11.613 | 5.871 / 5.029 | 263.17 | 64.60 / 192.14 | 264 | 16.96 / 29.10 / 44.05 |

Each run reopens the dataset and matches an independently constructed sorted
N-Quads digest of every input edge and the four final markers. The same
host ran one pair at each scale (baseline first at 1M, candidate first at
10M). Refer to the raw samples for conflicts, progress, and absolute windows.
Attempt count can change naturally during overlap. Percentiles are empirical,
and the shortened window can have fewer samples; these runs do not establish
a read-p99 improvement or close L3 acceptance. The Linux process read-call
counter in the raw file is sampled, not a per-path trace. In this run
the 10M writer p99 rose from 142 ms to 192 ms even though the checkpoint
finished sooner. A longer mixed workload remains necessary for L3.

The engine regression corrupts a non-first record in each batched index
without changing the sequential payload CRC, verifies the checkpoint rejects
it without publishing, then checks the valid checkpoint and old reader pins.
A cloned three-predicate standalone fixture produced byte-identical before/after
checkpoint files (3,101 triples, 1 MiB workspace); the managed recovery and
Linux filesystem-full drills also passed.

Run the same writer/read/checkpoint workload with each built CLI:

```sh
python3 tests/l3_checkpoint_index_scan.py "$FIXTURES" "$CLI" "$OUT"
```

[Raw timings, samples, and reopen digests](l3/checkpoint-index-scan.json.gz).
