# Three-minute installed multi-graph transaction and crash drill

The installed service ran three 60-second windows with 65,536 static
points and eight epoch witnesses in each of two registered graphs:
131,088 initial triples. Each recorded update atomically replaces all
16 witnesses and adds a receipt-ledger triple. Two concurrent readers
check both graphs' point values and first/last epoch witnesses in one
query. The paced writer targets four requests/s; this is not an
open-loop maximum-throughput benchmark. The optional WAL maintenance
profile enables a one-graph cap, graph rotation, 1,000 ms publication
retry and byte-budget skipping.

Reproduce using the installed package:

    python -I tests/installed_mixed_crash_soak.py NATIVE SERVE \
        --multi-graph --items 65536 --seconds 60 --rounds 3 --rate 4

| Round | Acknowledged writes | Confirmed snapshot reads | WAL compactions | Write p95 (ms) | Read p95 range (ms) |
|---|---:|---:|---:|---:|---:|
| 1 | 240 | 1,207 | 57 | 58.27 | 41.03–44.34 |
| 2 | 240 | 1,053 | 58 | 75.42 | 63.16–69.07 |
| 3 | 235 | 798 | 55 | 208.35 | 164.85–165.19 |

All 715 acknowledged writes survive three deliberate service
process-group SIGKILL events. One additional submitted write per round
had its reply deliberately left unread. At reopen one already had its
recorded committed receipt; the other two were not observed and their
original IDs and bodies were resubmitted. All three were reconciled
without duplicate application. All 3,058 confirmed reads contained
consistent cross-graph epochs. Two reader transport interruptions
occurred at intentional crash boundaries, with no busy responses or
confirmed precommit conflicts. There were 170 completed WAL
compactions, one skipped pass, no deferrals, budget-blocked outcomes,
timeouts or failures in the sampled counters (in-flight work at death
is not represented in a completed-pass count).

After backup and restore, all 718 recorded receipts and exactly 131,806
quads were checked. Sorted reopened/restored RDF SHA-256:
`401fb2a01ce185b9cf1df6a6a473aa82f12f9ec65b5a01b02857d70df3aa8c18`.

Native revision `89ffd8a81a9b1939e9c82eb71ae713cfadf9d637`, Linux x86-64
shared cloud host, installed wheel and binary hashes in the
[raw observations](p3-installed-multigraph-crash-soak.json). The
single-graph and multi-graph installed smoke drills also passed; both
are wired into CI. This is a synthetic process-crash recovery exercise,
not evidence of physical power-loss durability, sustained maximum
throughput, cross-engine superiority, high availability, or a production
SLA. Read/write tails increased in the third window; the reported
p95 is for confirmed operations only.
