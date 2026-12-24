# Replay-local lexical absent-gap experiment (not retained)

The candidate remembered one exact absent range bounded by adjacent checked
lexical records in the immutable base dictionary. Only managed WAL replay
used it, after checking the append-only WAL dictionary. Long, evicted and
equal boundary terms fell back to ordinary checked search. Scratch remained
within the existing 8 KiB replay reservation. No persistent format changed.

The same native recorded-write workload as the [medium dictionary experiment](p3-wal-dictionary-packed-experiment.md)
ran on fresh copies of 65,536 points plus eight witnesses, ABBA on CPUs 4–7.
Each arm issued 128 real recorded writes and 128 exact reads, ending with
65,672 RDF rows and the same sorted RDF digest. The checkpoint16 control
checkpointed outside request timing; accumulating arms reached 128 segments.
All 1,024 receipts, 1,024 reads and final graph contents verified exactly.
Median/p95 milliseconds:

| Mode | Arm | All write | All read |
|---|---|---:|---:|
| checkpoint16 | Base 1 | 1.994/3.145 | 1.277/2.127 |
| checkpoint16 | Candidate 1 | 2.077/3.373 | 1.288/3.138 |
| checkpoint16 | Candidate 2 | 1.968/2.946 | 1.252/1.733 |
| checkpoint16 | Base 2 | 2.095/4.450 | 1.259/2.819 |
| accumulating | Base 1 | 9.122/18.208 | 7.535/15.246 |
| accumulating | Candidate 1 | 7.593/18.100 | 6.616/15.231 |
| accumulating | Candidate 2 | 9.895/24.381 | 7.876/19.827 |
| accumulating | Base 2 | 9.585/17.924 | 7.700/15.295 |

Candidate engine, 71 CLI commands and installed HTTP regression passed.
The improvement was not repeatable: the second accumulating arm was slower
at both medians and both tails. **Product changes were reverted**. No HTTP
performance claim. Retain stronger independent intermediate pinned-view
validation across distinct WAL dictionary states.

[Raw observations](p3-wal-lexical-gap-experiment.jsonl).
