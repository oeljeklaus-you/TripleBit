# Observing automatic WAL maintenance and worker-call overlap

The service now exposes a controller active gauge and elapsed attempt
histogram, and partitions native worker durations by whether that call
overlapped this service's automatic WAL maintenance. This permits
diagnosis without changing scheduling, write admission, or durability.

The deterministic metric test exercises complete maintenance attempts
inside a worker call, active maintenance at either boundary, idle
calls and every maintenance outcome. It verifies the two partitions
sum to the original worker counts and sums; each completed maintenance
attempt increments exactly one outcome and one duration observation.
The installed controller test also exercises real writer-lock
deferral, multiple compactions, skips, damaged WAL refusal, recovery
and exact RDF/backup, while checking the new metrics invariants.

## Real installed recorded-traffic observation

```sh
taskset -c 4-7 /path/to/venv/bin/python -I tests/benchmark_recorded_wal_mix.py \
  /path/to/installed/bin/triplebit /path/to/venv/bin/triplebit-serve \
  --items 65536 --seconds 15 --read-rate 6 --write-rate 2
```

On 2026-12-22, the same native binary (core revision
`03ae8305cb530913c2b1c0c9571dd92a63374118`) and newly built installed
bare wheel ran four short fixed-offer windows with reversed off/on
order. The worker partition is scraped before post-window verification
calls. The [raw results](p2-wal-overlap-observed.json) record native and
wheel digests and hashes of the changed source files.

| Trial | Mode | Completed maintenance attempts | Attempt wall s | Reads idle / overlap | Updates idle / overlap | WAL at reopen |
|---:|---|---:|---:|---:|---:|---:|
| 0 | Off | 0 | 0 | 180 / 0 | 30 / 0 | 30 |
| 0 | Auto | 14 | 0.826 | 166 / 12 | 29 / 1 | 6 |
| 1 | Auto | 14 | 0.725 | 155 / 15 | 28 / 2 | 8 |
| 1 | Off | 0 | 0 | 178 / 0 | 30 / 0 | 30 |

All four arms reopened with exactly 30 request receipts and the same
65,574 quads. Old total counts and the new overlap partition agree in
the deterministic and installed checks, and the real workload records
both overlapping and non-overlapping read and update calls. There were
no observed maintenance failures or timeouts. The read counts differ
from the offered 180 in three arms, so neither pair is a matched offered
workload. This short observation is not a service latency comparison.
There were only 27 overlapping reads and three overlapping writes in
the auto arms; reporting overlap-specific tail percentiles or making a
causal claim would be misleading. The counters enable longer,
comparable runs to distinguish maintenance overlap from dispatch and
queue delays before tuning a production policy.
