# Indexed global LRU for managed canonical WAL writers

2026-12-24 UTC+08. Baseline `c22a41c`. The earlier 32-entry global
LRU searched every slot and chose the oldest by scanning timestamps.
The candidate uses a fixed hash chain and two compact recency links
per slot, preserving the same global LRU selection but avoiding that
full scan. It compares the full lexical key before accepting a hit,
does not cache negative lookups, and has strictly replay-local lifetime.
Mode transitions invalidate the cache and its link index. Direct/two-way
legacy and read paths keep their original semantics. The measured
structure size decreases from 4,112 to 3,984 bytes; the combined fixed
scratch remains within the existing 8 KiB bound. No persisted format,
CRC, memory limit or publication behavior is changed.

## Exact-cache kernel

Three deterministic synthetic request streams, each 1,048,576 exact
lookups per arm, ABBA. Cache fills use the same exact key and ID,
both variants return identical hits and cumulative ID checksums.
Wall milliseconds:

| Shape | Baseline A | Candidate A | Candidate B | Baseline B | Hits, every arm |
|---|---:|---:|---:|---:|---:|
| hot + novel | 126.69 | 78.86 | 36.31 | 87.15 | 1,015,791 |
| rotating | 124.95 | 64.03 | 42.46 | 186.75 | 677,204 |
| uniform cold | 318.52 | 88.82 | 87.01 | 148.90 | 65,788 |

Local cache computation improves in all six paired observations
(about 1.6–4.4x), not database latency. An independent 100,000-operation
reference LRU test matched every exact hit, miss and ID, including
mode transitions and long-term fallback. Reproduce the isolated
kernel against the original header:
```sh
git show c22a41c:src/storage/replay_term_cache.hpp > /tmp/linear-replay-term-cache.hpp
c++ -O2 -std=c++20 -Iinclude -Isrc -I/tmp tests/benchmark_replay_term_cache.cpp -o /tmp/benchmark_replay_term_cache
/tmp/benchmark_replay_term_cache
```
[Raw kernel samples](p3-indexed-writer-lru-kernel.jsonl).

## Native matched data and receipts

Four traces at 65,536 static points: fixed and rotating subjects, each
novel/repeated values. Same immutable seed per pair, ABBA, 64 fenced
writes per arm (16 deletes and inserts), checkpoint every 64 outside
timing. All 1,024 receipts and complete reopened RDF verified exactly.
Uninstrumented p50 / p95 (ms), omitting the first non-prestaged sample
only from summaries:

| Trace | Arm | Open/replay all depths | Entire write | Open/replay 48–63 | Entire write 48–63 |
|---|---|---:|---:|---:|---:|
| run | baseline-a | 4.87/10.69 | 28.28/70.39 | 7.47/12.07 | 30.96/52.59 |
| run | candidate-a | 4.51/9.46 | 23.97/56.85 | 7.86/14.17 | 30.19/65.86 |
| run | candidate-b | 3.69/10.00 | 27.13/63.72 | 8.79/16.89 | 42.24/70.06 |
| run | baseline-b | 6.02/32.78 | 44.17/111.52 | 19.69/40.99 | 84.86/293.80 |
| run-reuse | baseline-a | 4.59/18.54 | 50.13/189.67 | 5.46/21.52 | 32.13/81.99 |
| run-reuse | candidate-a | 4.62/17.44 | 40.83/112.68 | 5.71/17.91 | 37.96/93.08 |
| run-reuse | candidate-b | 2.06/12.50 | 19.57/70.09 | 4.30/20.50 | 26.78/84.17 |
| run-reuse | baseline-b | 4.20/20.69 | 43.76/135.75 | 4.83/40.02 | 36.04/135.75 |
| run-rotating | baseline-a | 13.02/28.70 | 34.42/249.35 | 17.98/23.73 | 34.86/60.65 |
| run-rotating | candidate-a | 9.21/18.95 | 24.81/47.66 | 15.16/30.61 | 29.90/47.99 |
| run-rotating | candidate-b | 10.29/25.02 | 25.94/54.20 | 14.29/52.00 | 37.62/77.49 |
| run-rotating | baseline-b | 9.83/21.19 | 25.20/71.94 | 13.65/20.83 | 28.34/45.16 |
| run-rotating-reuse | baseline-a | 7.13/23.19 | 24.24/81.02 | 16.17/25.20 | 33.15/52.56 |
| run-rotating-reuse | candidate-a | 7.98/18.61 | 20.89/46.23 | 12.50/30.95 | 30.35/46.75 |
| run-rotating-reuse | candidate-b | 7.38/13.63 | 22.25/35.32 | 12.84/18.36 | 23.66/34.26 |
| run-rotating-reuse | baseline-b | 8.37/21.66 | 22.85/39.12 | 14.59/24.04 | 33.69/109.65 |

Five of eight deep replay medians improved, and seven of eight entire
write medians improved over all depths. Tails and several deep writes
regressed, and the baseline varies materially across arm order; no
uniform or causal whole-database speedup is established. The exact-cache
kernel independently shows reduced local CPU work without different
hits, eviction semantics or memory growth.
[Raw native timings, binary hashes and exact verification](p3-indexed-writer-lru-native.json.gz).

## Installed service mixed read/write, initial repetition

Same installed wheel, four workers, 64 MiB, 65,536 points,
two readers offering two reads/s each and one fenced writer offering
two writes/s, 60 seconds per arm. Same durability, receipt limit and
threshold 4,096 (no compactions). ABBA. Table uses scheduled-to-completion
p50/p95 in ms.

| Trial | Arm | Reads / offered | Writes / offered | Read p50/p95 | Write p50/p95 |
|---|---|---:|---:|---:|---:|
| 0 | baseline | 240/240 | 120/120 | 54.535/365.763 | 69.893/407.964 |
| 0 | candidate | 240/240 | 120/120 | 45.098/227.297 | 56.589/201.780 |
| 1 | candidate | 211/240 | 106/120 | 43.560/1280.348 | 56.094/1438.582 |
| 1 | baseline | 240/240 | 120/120 | 29.655/124.684 | 33.482/124.667 |

All 466 acknowledged writes were verified with exact receipts and
each final RDF matched its own acknowledged work. Trial 0 matched work
and improved both medians/tails; trial 1 is not matched and is an
adverse completion observation: 29 read and 14 write slots missed.
The scheduled-to-dispatch p95 also rose to 271.6/215.5 ms in that
candidate arm and load average increased; this is consistent with
shared-host scheduling variation but not proof of cause. Do not treat
the lower matched latency as a universal gain. Repeat this exact
comparison before retaining the product change.
[Raw initial mixed observations](p3-indexed-writer-lru-http.jsonl).

## Repeated mixed comparison and final kernel

Re-run the exact same profile after the first verification. Again
both arms use identical durability and the same seed and native
binaries. Scheduled-to-completion p50/p95, ms:

| Trial | Arm | Reads / offered | Writes / offered | Read p50/p95 | Write p50/p95 |
|---|---|---:|---:|---:|---:|
| 0 | baseline | 227/240 | 111/120 | 20.505/748.917 | 24.539/1139.081 |
| 0 | candidate | 237/240 | 118/120 | 21.922/113.417 | 24.940/135.773 |
| 1 | candidate | 240/240 | 119/120 | 37.222/330.713 | 45.165/392.747 |
| 1 | baseline | 223/240 | 112/120 | 51.755/869.570 | 61.534/761.795 |

The candidate completed more offered reads and writes in both
repeat orders; every acknowledged write (460 across the repeat,
926 total across both experiments) reopened with its exact receipt and
the expected RDF at its actual epoch. Neither repeat pair met the
matched-work gate, so the observed faster candidate tails do not
establish a comparable latency gain. The earlier candidate-specific
shortfall did not recur; baseline shortfalls occurred instead. This
supports caution about shared-host variability, not proof that host
load caused any individual miss. There is still only one fully matched
pair, and no claim of a general mixed throughput or tail gain.

The final production header was separately retested with the same
exact 1,048,576-request kernel streams: all six paired observations
improved (about 1.8–5.3x), with identical hit counts and cumulative IDs.
Memory stays 128 bytes below the linear variant. The complete native
engine including the independent 100,000-operation LRU model,
71 CLI commands, guarded HTTP and installed full HTTP regressions
passed. Retain the indexed cache for the reproducible local computation
and space improvement, not an extrapolated write SLA.

[Raw repeated service observations](p3-indexed-writer-lru-http-repeat.jsonl)
and [final-header kernel samples](p3-indexed-writer-lru-kernel-final.jsonl).
