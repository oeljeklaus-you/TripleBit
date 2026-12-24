# Managed writer buffered replay: no reliable gain

2026-12-24 UTC+08, baseline `0dbcc0b`. Experimental one-line
change: managed disk writers use the same checked buffered lexer as
managed read replay on canonical WAL batches (and its large-batch cache
warmup), rather than the existing stream lexer. No file format or
durability change. Reuse the [write pipeline benchmark](p3-recorded-write-pipeline.md)
on the same immutable 65,536- and million-point seeds, ABBA, 128 real
16-delete/16-insert writes per scale per arm. All 1,024 receipt field sets
and exact reopened RDF passed; checkpoint every 32 commits outside
timing, first non-prestaged commit excluded only from summaries.

| Scale / metric | Baseline p50/p95 ms | Experimental p50/p95 ms |
|---|---:|---:|
| 65,536 open/replay | 2.54–2.79 / 5.18–5.54 | 2.55–2.79 / 5.11–5.15 |
| 65,536 entire write | 12.06–12.63 / 16.58–20.62 | 13.07–13.68 / 20.83–20.93 |
| 1,000,000 open/replay | 3.01–3.11 / 6.10–6.50 | 2.99–3.11 / 6.18–7.85 |
| 1,000,000 entire write | 13.04–13.39 / 18.88–21.89 | 14.78–14.81 / 27.41–34.80 |
| 1,000,000 open/replay at depths 24–31 | 5.02–5.25 / 7.15–9.54 | 5.10–5.64 / 7.24–12.77 |

No reproducible median or tail benefit on these real native writes;
overall write medians were worse, with shared-host timing variation.
The experimental product code was discarded, retaining the original
managed writer parser and its existing checksum validation. The new
regression for escaped and typed values and fail-closed corrupted WAL
writer remains useful independently. [Raw timings](p3-writer-buffered-replay-experiment.json).
