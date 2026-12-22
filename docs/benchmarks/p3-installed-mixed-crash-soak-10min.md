# Ten-minute installed mixed read/write and crash recovery drill

This extends the [two-minute installed drill](p3-installed-mixed-crash-soak.md)
with a larger synthetic catalog and five two-minute workload windows.
It is a correctness and recoverability exercise, not a controlled
performance comparison or a production soak/SLA qualification.

```sh
/path/to/venv/bin/python -I tests/installed_mixed_crash_soak.py \
  /path/to/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 65536 --seconds 120 --rounds 5 --rate 2
```

Tested native revision `03ae8305cb530913c2b1c0c9571dd92a63374118`,
tree `cee50a0e9917a21d946f66742eb0e854d9ed1bc5`, installed bare wheel
(no RDF extra), Linux x86-64 cloud, one disposable local dataset and
loopback traffic. Start 2026-12-22 12:46:49 UTC; finish 12:58:44 UTC
(exit 0). The five 120-second windows exclude setup, restart,
reconciliation, full verification and backup/restore. Other work on
the shared cloud environment was not excluded from this run, so do not
compare latency against an isolated run as evidence of a regression or
speedup. The target write rate is 2/s, not a guaranteed achieved rate.
Exact native and wheel SHA-256 hashes and raw results are in the
[JSON evidence](p3-installed-mixed-crash-soak-10min.json).

| Round | Acknowledged writes | Confirmed reads | WAL compactions | Read p95 range (ms) | Write p95 (ms) |
|---:|---:|---:|---:|---:|---:|
| 1 | 204 | 944 | 21 | 735–768 | 898 |
| 2 | 133 | 602 | 12 | 1729–1843 | 2399 |
| 3 | 123 | 509 | 10 | 2041–2178 | 3763 |
| 4 | 229 | 1202 | 26 | 265–278 | 389 |
| 5 | 235 | 1308 | 27 | 208–212 | 421 |

All 924 acknowledged writes survived five intentional process-group
SIGKILL events. All five additionally submitted write replies were
deliberately unread; none of those five requests had a committed receipt
at reopen, and each original request ID and body was resubmitted and
committed exactly once. This run did not sample the already-committed
unread-reply case observed in the shorter drill; both cases are tested
by the reconciliation logic. The two readers checked the stable point
and both transaction witnesses in a single snapshot. There were 4,565
confirmed reads, nine reader transport losses at intentional crash
boundaries, zero busy responses, zero confirmed precommit conflicts,
and 96 observed completed WAL compactions (70 deferrals, 268 skips,
zero timeout/failure counters). These counters do not describe work
interrupted by process death.

The final backup/restore verified all 929 recorded receipts and the
exact 66,473 quads. Sorted live/restored RDF SHA-256:
`8c1985fda2a970f43fcf196b8100c69185366bcd21217df31f8f09a3433df646`.

The read/write tails vary substantially; the slowest measured round
has p95 reads above two seconds and writes above three seconds. This
does not establish a commercial latency target. Isolated, repeated
same-host workloads with fixed arrival rates, resource accounting,
and concurrent read/write timing are required to investigate the
tails. Per-reader P99 is not reported where sample thresholds are
unmet. The result is not evidence of power-loss durability, storage
device failure recovery, maximum throughput, or multi-node availability.
