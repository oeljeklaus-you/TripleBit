# Resident protocol worker deadline

2026-12-24 UTC+08, baseline `c22a41c`. A persistent protocol worker
previously constructed and joined a separate timer thread for every
deadline-bound read. Keep one timer thread per worker instead, create
a fresh stop source per request and use an absolute deadline. Arm
generation, disarm-on-scope-exit and waiting for any already-started
cancellation callback prevent a prior request's deadline from
cancelling its successor. Other CLI deadline paths and durable write
admission remain unchanged. No timeout is disabled or extended.

Native persistent request/response ABBA, 20 warmups and 1,000 measured
point queries per arm, the same frozen 65,536 and 1,000,000 static point
seeds, per-graph and response workspaces 64 MiB, timeout 15,000 ms.
All 8,000 timed point result rows matched the expected exact IRI and
committed HEAD was unchanged in every arm. A separate sequence per
binary and scale holds the real dataset reader pin for 100 ms timeouts
and then releases it for a successful query **in the same worker**,
eight repetitions: all timeout errors and subsequent reads were exact.

Client protocol elapsed p50/p95 in ms:

| Points | Arm | p50 / p95 |
|---:|---|---:|
| 65,536 | baseline A | 0.8089 / 9.0812 |
| 65,536 | candidate A | 0.3162 / 1.2400 |
| 65,536 | candidate B | 0.6734 / 4.3884 |
| 65,536 | baseline B | 1.1876 / 5.1046 |
| 1,000,000 | baseline A | 7.1832 / 36.0296 |
| 1,000,000 | candidate A | 0.7069 / 3.5755 |
| 1,000,000 | candidate B | 0.6736 / 3.2383 |
| 1,000,000 | baseline B | 0.9951 / 4.3345 |

The candidate p50 and p95 improve in all four paired comparisons.
In the reversed million-point order, the median falls 32.3% and
p95 25.3%; the first million-point baseline shows substantial host
latency drift, so do not generalize its apparent 10x gain. These are
native protocol reads, not a direct comparison to another database or
a claim about all HTTP or write performance.

[Raw timing samples and binary hashes](p3-resident-worker-deadline-native.json.gz).
The candidate measured here carries the same resident timer design as
the intended product source. To reproduce, use the frozen seeds from
`benchmark_recorded_write_pipeline` setup at 65,536 and 1,000,000 points
in a common directory named `seed-65536` and `seed-1000000`:
```sh
python tests/benchmark_resident_worker_deadline.py BASELINE_CLI CANDIDATE_CLI SEED_ROOT
```

## Final implementation on the updated baseline

Repeat the same ABBA driver against the newly merged indexed LRU
baseline `20643e6` and the final product timer. All another 8,000
timed point result rows, immutable HEAD checks and the 32 additional
same-worker locked-timeout/unlocked-read sequences passed. p50/p95 ms:

| Points | Arm | p50 / p95 |
|---:|---|---:|
| 65,536 | baseline A | 0.7997 / 7.4464 |
| 65,536 | candidate A | 0.3344 / 1.4770 |
| 65,536 | candidate B | 0.3435 / 1.8632 |
| 65,536 | baseline B | 0.8307 / 4.5523 |
| 1,000,000 | baseline A | 6.0087 / 77.7054 |
| 1,000,000 | candidate A | 1.0873 / 6.1136 |
| 1,000,000 | candidate B | 0.7600 / 5.3647 |
| 1,000,000 | baseline B | 1.6455 / 18.0955 |

Again all four paired medians and p95 improve. The smaller graph
medians are 58.2% and 58.7% lower; the reversed million-point
median is 53.8% lower. The wide baseline tail and first large-scale
baseline noise are retained, not used to make a universal claim.
[Final binary exact timing samples](p3-resident-worker-deadline-final.json.gz).

Final product acceptance: native deadline test (1,000 immediate
successes, 64 real timeouts with exactly one callback and next-request
recovery, exception propagation and disabled timer), repeated native
benchmark, all 71 CLI command checks, guarded recorded HTTP, guarded
Python SDK and the full installed HTTP API/SDK suite passed. The
optional multipart RDF parser was unavailable in this local build.
