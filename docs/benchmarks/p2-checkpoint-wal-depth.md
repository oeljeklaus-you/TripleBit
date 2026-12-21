# P2: Avoid rebuilding shallow graphs during a full checkpoint

This Linux single-host observation measures **maintenance work**, not query
latency or a durability trade-off. Both modes use the same binary and
checkpoint implementation. The threshold only changes which graph snapshots
are rebuilt. The existing default remains unchanged.

A synthetic seed has 4,096 static triples per graph, one hot named graph
with 96 durable segments, 12 shallow named graphs with one segment each,
and an empty default graph. Each trial uses fresh clones of the exact same
committed files. Both modes rewrite the hot graph. The threshold mode
uses 32 segments as the floor and retains the 12 shallow WALs.
Four paired trials alternated which mode ran first, pinned to two Linux
guest CPUs. Every fresh reopen verified all 14 graphs and the exact
53,356 N-Quads, and verified the expected post-checkpoint WAL depths.

To reproduce, use a local scratch directory on the filesystem under test:

```sh
mkdir -p ./checkpoint-scratch
taskset -c 0,1 python3 tests/benchmark_checkpoint_wal_depth.py \
  build/triplebit --scratch ./checkpoint-scratch --repeats 4
```

Change the CPU IDs to match the host. Times include CLI process startup and
checkpoint publication, but not cloning, full verification or export.
New snapshot bytes are the logical sizes of the newly written base files,
not filesystem write amplification, physical disk usage after vacuum, or
an estimate of total I/O.

| Trial | Full checkpoint wall ms | 32-segment threshold wall ms |
| ---: | ---: | ---: |
| 1 | 155.299 | 28.070 |
| 2 | 149.584 | 23.654 |
| 3 | 153.324 | 28.642 |
| 4 | 148.168 | 32.175 |

The full checkpoint wrote 13 new base files totaling 7,512,079 bytes per
trial. The threshold wrote one, totaling 575,921 bytes: about 92% fewer
new snapshot bytes on this particular skewed fixture. All final exports
matched (SHA-256 of the sorted newline-terminated N-Quads:
`b5e8a7181de2cb6489d063b8aff21300633382c391874be5d73c6268c781aa28`).
The observed native binary was built from `e7b9df0`'s exact tree; its SHA-256
was `04e528736beddf1a1905b567a5054e45067c529ef0c51d13be0acf383802cff0`.
No writers ran during the checkpoint measurements and no vacuum ran. Do not
interpret this as an end-to-end read speedup, an optimal production threshold,
or a bound on time spent waiting to publish.
