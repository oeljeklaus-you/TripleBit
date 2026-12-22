# Managed mixed-write qualification and opt-in WAL controller

## Larger managed HTTP baseline

A synthetic named-graph point workload on a single temporary Linux x86_64
host. The initial RDF has 50,000 stable points and 8 epoch markers; the
catalog begins checkpointed with zero WAL. Four readers offer 5 requests
per second each; one writer offers eight batches per second (replace
eight statements). 12.5-second windows offer 248 reads (integer slots per
reader) and 100 writes. Each profile verifies the read witnesses, latest
acknowledged epoch, complete reopened catalog and precise RDF set. The
ordinary and bounded-configured engines are measured separately.

```sh
python tests/benchmark_managed_http_mix.py /path/to/triplebit \
  --seconds 12.5 --items 50000 --batch 8 --readers 4 --workers 4 --queue 16 \
  --reads-per-client-second 5 --writes-per-second 8
```

Repeat with `--reverse`. A diagnostic local comparison used the exact
released v0.13.0 archive (SHA-256
`cbc7023e883431e90c926d22ff35f2a31b850005882d5991cf5b975547aa20b1`,
manifest source `81879f045b1be8be6e19e3afdcdc39c49adda829`) and the
isolated current candidate CLI (source tree
`2d430ebe18641739ebddb5bd862f6b90bc87cdcf`, binary SHA-256
`f675e4aae97d07c9dd53cd8264c53f59e05f1ea612aa7ce86fa1af5c8c46f226`).
The benchmark uses the repository's compatible loopback harness and both
binaries passed the short fixed-load smoke before the measured runs. The
released CLI and current CLI use different build toolchains; the new
optional maintenance controller was disabled. This is a diagnostic, not a
matched release qualification or a competitor benchmark.

| Binary / profile | Read completed /248 (two trials) | Write committed /100 (two trials) | Write p50 ms | Read p95 ms |
| --- | ---: | ---: | ---: | ---: |
| v0.13.0 ordinary | 248 / 247 | 15 / 22 | 989.778 / 548.213 | 209.320 / 112.427 |
| v0.13.0 bounded | 248 / 248 | 100 / 100 | 17.730 / 21.251 | 117.937 / 70.596 |
| candidate ordinary | 248 / 248 | 38 / 26 | 368.249 / 434.536 | 23.762 / 79.696 |
| candidate bounded | 230 / 248 | 80 / 99 | 60.796 / 21.971 | 448.736 / 195.708 |

Every arm reopened with precisely its own confirmed writes, but
not all offered slots completed and final RDF/WAL therefore differ among
profiles. Do not infer a release-over-release speedup or use ordinary write
p95 when fewer than 100 samples completed. The bounded path admitted
substantially more updates; the much deeper WAL (80–100 segments vs
15–38) and shared-cloud CPU variability are confounders on read tails.
For the controller qualification below, a common nonzero starting WAL
depth and exact per-arm durable receipts are necessary to assess the
maintenance effect. No safety check, durability setting, or request cap
was relaxed.

## Auto WAL maintenance qualification

The installed-wheel benchmark `tests/benchmark_auto_wal_maintenance.py`
compares the new opt-in scheduler and the default-off control on identical
copied starting catalogs, coordinated bounded DATA writes, identical
offered rates and exact acknowledgment-ledger verification. It records
native per-graph maintenance outcome counters, the WAL depth immediately
before/after measurement and after restart, and all receipt-ledger rows in
the recovered RDF. Auto compaction does not vacuum obsolete files or change
logical triple contents. Baseline and enabled profiles use the same new
binary and wheel, with opposite ordering across two trials.

```sh
/path/to/isolated-env/bin/python -I tests/benchmark_auto_wal_maintenance.py \
  /path/to/installed/bin/triplebit --items 50000 --depth 64 --threshold 16 \
  --interval 1000 --seconds 12.5
```

A result labeled unmatched still verifies each acknowledged write but
cannot establish a comparable throughput/latency win. The benchmark
records failures and deferrals rather than silently retrying a write.

### High offered load, local qualification

Same 50,000 points, 64 starting WAL segments, 248 offered reads/100
offered durable batches per arm, threshold 16, controller interval 1s.
Both trials used the same starting WAL depth and no unknown write outcome.
Native CLI is the exact current candidate listed above; wheel contains
the automatic controller. Datasets reopen with the exact set of rows
corresponding to each arm's own acknowledged batches.

| Trial / arm | Reads completed | Writes committed | Reopened WAL segments | Read p50 / p95 ms | Write p50 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 manual | 191 | 51 | 115 | 132.201 / 504.987 | 195.091 |
| 0 auto | 248 | 100 | 3 | 11.242 / 49.739 | 14.143 |
| 1 auto | 243 | 98 | 26 | 12.519 / 127.165 | 14.541 |
| 1 manual | 237 | 80 | 144 | 48.711 / 320.602 | 104.170 |

Auto completed 6 and 5 actual compactions during the respective measured
windows, each with one deferral and no failed/timeout passes. These
opposite-order trials indicate useful backlog reduction and more completed
requests at the tested offered load, without relaxing persistence. They do
not give an equal-completion latency ratio: workloads were unmatched because
manual missed offered slots, and the second auto trial also missed slots.
Only trial 0 auto has at least 100 acknowledged write samples (p95
77.920 ms); the other write p95 values are deliberately withheld.
The first release/current pair used the earlier default-off harness; the
reverse pair used the controller-aware harness but left maintenance off.
Neither pair establishes a release-wide throughput improvement.

### Matched lower offered load, final installed wheel

Repeat with `--seconds 15 --reads-per-client-second 2 --writes-per-second 2`.
Both reverse-order trials completed all 120 reads and all 30 durable
batches in each arm. Each started at WAL depth 64 and both arms reopened
with identical exact RDF and acknowledgment-ledger validation.

| Trial / arm | Reads / writes | Reopened WAL segments | Read p50 / p95 ms | Write p50 ms |
| --- | ---: | ---: | ---: | ---: |
| 0 manual | 120 / 30 | 94 | 33.285 / 227.757 | 81.109 |
| 0 auto | 120 / 30 | 14 | 14.749 / 105.332 | 19.914 |
| 1 auto | 120 / 30 | 13 | 12.723 / 76.808 | 20.278 |
| 1 manual | 120 / 30 | 94 | 17.599 / 113.107 | 59.939 |

Two actual compactions per enabled arm, zero deferral/failure/timeout.
Within these matched workloads, read p95 falls by 54% and 32%, and write
median by 75% and 66%. These are two short single-host synthetic trials,
not a universal service latency guarantee. Write p95 is not reported
because each arm has only 30 samples. The final installed CLI/wheel
qualification verifies default-off, real writer-lock deferral, threshold
selection, repeated compaction, corruption refusal/recovery, shutdown
and portable exact RDF; the complete HTTP/SDK regression also passed.
