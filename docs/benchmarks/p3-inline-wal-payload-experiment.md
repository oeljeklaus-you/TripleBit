# Inline managed WAL payload experiment (not retained)

The candidate kept a 3,072-byte inline buffer for small managed disk
edit payloads within the existing 8 KiB charged spool allowance, spilling
exact bytes to the original scratch stream when full. Standalone and
maintenance paths remained file-first. WAL format, validation, sync and
HEAD publication were unchanged. The candidate did not show a
repeatable end-to-end improvement, so **the product change was reverted**.

Same native pipeline driver, -O2, nonexclusive CPU affinity 4–7;
65,536 and 1,000,000 static points plus 16 rotating witnesses, same
checkpointed starts; ABBA at each scale, 128 genuine fenced writes per
arm, 16 deletes plus 16 inserts, checkpoint every 32 writes outside
the timed interval. All 1,024 writes, their recorded receipts and exact
final RDF were verified. First inline migration write excluded only
from percentile summaries. All times milliseconds (p50 / p95).

| Points | Arm | Entire write | Edit to WAL stage | WAL stage |
|---:|---|---:|---:|---:|
| 65,536 | Base 1 | 13.983 / 27.304 | 1.335 / 2.863 | 2.100 / 5.053 |
| 65,536 | Candidate 1 | 12.052 / 17.784 | 1.194 / 2.046 | 1.775 / 2.960 |
| 65,536 | Candidate 2 | 12.044 / 18.797 | 1.216 / 2.510 | 1.835 / 3.639 |
| 65,536 | Base 2 | 11.683 / 18.973 | 1.188 / 2.270 | 1.740 / 2.793 |
| 1,000,000 | Base 1 | 12.802 / 18.603 | 1.510 / 2.323 | 1.814 / 2.586 |
| 1,000,000 | Candidate 1 | 13.161 / 19.174 | 1.497 / 2.748 | 1.876 / 3.731 |
| 1,000,000 | Candidate 2 | 13.666 / 21.603 | 1.526 / 3.067 | 1.998 / 4.003 |
| 1,000,000 | Base 2 | 13.081 / 21.237 | 1.407 / 2.814 | 1.817 / 3.702 |

The candidate's whole-write median rose in both million-point pairs,
and only one small-graph pair improved. Unrelated open/replay and
receipt-staging intervals also varied; do not attribute the observed
latency differences to inline buffering alone. No mixed HTTP speedup
is claimed; the candidate passed engine, 70 CLI surface cases and HTTP
regression. Retain the new recorded multi-batch regression (small and
large payload, later edits, exact pinned read, retry and malformed
input cannot advance HEAD) against the original implementation.

[Raw observations](p3-inline-wal-payload-experiment.json).

The raw JSON stores each sample as a row in the exact order of
`sample_columns`. The retained new regression also passed the original
engine after reverting the candidate.
