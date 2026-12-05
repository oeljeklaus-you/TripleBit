# Standalone bounded writes: moving committed WAL replay out of the writer lock

For direct standalone v5 edits with at least 1 MiB of workspace and 1–64 committed
WAL segments, the engine captures immutable snapshot and WAL descriptors under a
shared lock. It releases the lock before replay and then obtains the exclusive
lock to verify the base identity, file fingerprint and committed WAL sequence.
The engine does not consume the caller's input until it has a verified graph
under the writer lock. If the generation raced, the descriptor limit is too
low, or replay with the fixed 4 KiB pin reserve cannot complete, the engine
uses the original serialized path with the full budget and untouched input.
The base and WAL formats and the order of syncs are unchanged. Incoming stream
parsing, edit application and durable publication still hold the exclusive lock.

## Fixed-window check

The [harness](../../tests/l3_standalone_edit.py) uses the original S3 patent
citation fixtures on one Linux host. Each run copies the same base, commits
4,096 deletions as a seed WAL, then uses one HTTP client for an eight-second
read-start window and a separate CLI process per commit for 40 sequential
64-triple insertions with a 64 MiB budget. No checkpoint runs during this
measurement. Writes that finish after the read window still count toward
write throughput. Every read verifies the answer bag. An independent sort
of expected and freshly reopened results must yield the same row count and
SHA-256; the raw gzip includes both digests and individual sample offsets.

**Before:** previous engine at `96f3a638` (C++ unchanged since `f5f94c7`).
**After:** the edit path in this change. The repeat ran the candidate first.
All runs acknowledged 40 commits. [Raw samples](l3/standalone-edit-replay.json.gz).

| Fixture | Engine | HTTP reads (overlapping writes) | Read p95 / p99 / max (ms) | Reads >100 ms | Commits/s | Write p99 (ms) |
|---:|---|---:|---:|---:|---:|---:|
| 1M | before | 33 (33) | 381.30 / 387.97 / 387.97 | 29 | 4.11 | 377.60 |
| 1M | after | 1,587 (681) | 2.58 / 148.71 / 194.29 | 40 | 6.21 | 344.78 |
| 10M | before | 30 (30) | 374.28 / 431.58 / 431.58 | 27 | 3.89 | 355.35 |
| 10M | after | 942 (581) | 4.92 / 189.39 / 261.61 | 40 | 5.53 | 313.88 |
| 1M (reverse order) | before | 35 (35) | 323.65 / 375.06 / 375.06 | 30 | 4.12 | 318.60 |
| 1M (reverse order) | after | 716 (362) | 129.07 / 201.02 / 326.13 | 40 | 5.67 | 323.85 |

The number of requests over 100 ms can rise in a fixed window even while
the fraction of slow requests falls: the previous reader often completed
fewer than one request per commit while the writer held the lock for replay.
The candidate still sees delayed reads near committed-version changes. This
run does not establish checkpointing latency, a general p99 service guarantee,
multiwriter throughput, or L3 acceptance.

Deterministic engine coverage pauses after input pinning, then lets a competing
writer commit, with and without a checkpoint that unlinks the old WAL.
A non-seekable delete must use the newly committed data. It also verifies
malformed input and process death before and after WAL head publication.
The engine, 38 public CLI commands, managed recovery, HTTP/SDK regressions,
a 12-descriptor fallback, and an OS file-size-limit failure with prior-binary
readback were exercised locally.
