# Held-out rotating-subject writer control

2026-12-24 UTC+08. Compare the original replay-local two-way cache at
`c9372c7` to global LRU at `00a932f`. The original
[LRU report](p3-managed-writer-lru.md) held the same 16 subjects
hot even in its unique-value trace. Here 64 subjects are preseeded
into four groups, rotating which 16 rows are deleted and reinserted.
Predicate, value trace, durability, receipt count, graph workspace and
checkpoint positions remain identical between variants. Same immutable
65,536-point seed, 64 fenced writes per arm (16 deletes/inserts),
checkpoint every 64, outside timing. Both novel per-group and repeated
value traces, ABBA plus one separately instrumented arm per variant.
Each group's final epoch and all static triples are verified, as are all
768 recorded receipts across 12 arms; all passed exactly.

Uninstrumented p50 / p95 in ms:

| Trace | Arm | Open/replay all depths | Entire write | Open/replay 48–63 | Entire write 48–63 |
|---|---|---:|---:|---:|---:|
| run | baseline-a | 21.92/52.02 | 65.66/216.83 | 28.92/154.11 | 71.09/346.95 |
| run | candidate-a | 17.04/41.26 | 47.14/127.24 | 27.37/84.04 | 53.64/179.59 |
| run | candidate-b | 18.17/64.85 | 64.31/217.23 | 33.03/84.57 | 71.25/217.23 |
| run | baseline-b | 15.51/29.64 | 43.88/73.78 | 23.71/38.22 | 45.39/61.59 |
| run-reuse | baseline-a | 20.01/62.75 | 64.11/155.85 | 30.63/97.35 | 67.11/155.85 |
| run-reuse | candidate-a | 13.96/46.67 | 43.63/121.65 | 32.43/185.16 | 77.24/269.56 |
| run-reuse | candidate-b | 18.35/64.88 | 62.67/190.80 | 28.27/167.49 | 72.40/214.71 |
| run-reuse | baseline-b | 21.05/42.03 | 57.83/104.48 | 24.66/65.47 | 62.63/106.65 |

The diagnostic at depths 48–63 recorded base lexical probe count
1,114→904 (18.9% fewer) in novel trace and 1,104.5→898 (18.7% fewer)
in repeated trace; corresponding base-lookup medians were 19.50→19.50 ms
and 14.56→15.41 ms. These are instrumented single arms, not a paired
timing gain. Uninstrumented deep replay and full-write timings are mixed,
including adverse reverse-order comparisons in both traces. The
stronger hot-subject result does not generalize to this held-out working
set that exceeds cache capacity. No evidence of a reliable held-out
end-to-end speedup; shared-host latency varies substantially. Keep the
locality qualification and investigate lookup overhead before changing
the production cache further.

Reproduce with the existing pipeline driver using `setup-rotating` and
`run-rotating` / `run-rotating-reuse` modes added for this control.
[All raw data, counts and binary hashes](p3-managed-writer-lru-rotating.json.gz).
