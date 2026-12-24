# Native managed writer WAL replay phase diagnostic

2026-12-24 UTC+08, source `6a0d5fb` (product identical to `3fefc53`).
The [private diagnostic patch](p3-wal-replay-phase-diagnostic.patch) instruments only
one bounded managed writer's open/replay, using per-thread steady-clock counters.
It is not compiled into shipped code. The same seeded 65,536 and 1,000,000
static-point catalogs as [the write pipeline benchmark](p3-recorded-write-pipeline.md)
were used. Each trace issues 64 real fenced recorded writes, each 16
deletes and 16 inserts, checkpoint outside timing at the end.
The unique trace changes to a novel epoch value on every write; the
reuse trace cycles among known terms. One baseline and one diagnostic
arm per scale and trace; all 512 receipts and full RDF verified.
The initial smaller unique trace used the earlier driver binary with
the same unique workload; the other arms use a fresh build that supports
both traces. Timing noise and instrumentation overhead mean this is
a diagnosis, not an A/B speedup claim.

Median measurements for the 16 writes with WAL depth 48–63 (ms):

| Points | Trace | Writer open | Replay | Apply | Base lexical probes (time) | Overlay | Base probe count |
|---:|---|---:|---:|---:|---:|---:|---:|
| 65,536 | unique | 15.459 | 15.343 | 11.309 | 8.054 | 1.918 | 458.5 |
| 65,536 | reuse | 20.516 | 20.501 | 15.266 | 13.298 | 0.195 | 502 |
| 1,000,000 | unique | 30.452 | 30.437 | 21.330 | 14.187 | 5.600 | 458.5 |
| 1,000,000 | reuse | 13.064 | 13.051 | 9.944 | 8.332 | 0.191 | 502 |

These timings are nested: base/local are inside lookup, and lookup,
normalization, interning and overlay are inside apply. Replay includes
apply, parsing, CRCs and input handling. Writer open here does not
include the preceding catalog construction in the caller. Independent
medians cannot be added or subtracted as if they were one observation.
Base lexical probes are the dominant measured subphase in both
million-point traces; the overlay spill is appreciable only in the
unique trace. A prior overlay expansion did not reliably improve
whole writes. Focus on avoiding repeated checked base searches for
hot terms; do not relax any CRC, memory boundary or durable publication.

Reproduce by applying the diagnostic patch in a temporary checkout of
the above source, building the existing native pipeline driver
alongside an unmodified baseline, and invoking `run` and `run-reuse`
with the same immutable seed, 64 writes, checkpoint interval 64.
The `REPLAY_DIAG` stderr rows are in order of sequential write.
[Full raw baseline and diagnostic timings, counters and binary hashes](p3-wal-replay-phase-diagnostic.json.gz).
