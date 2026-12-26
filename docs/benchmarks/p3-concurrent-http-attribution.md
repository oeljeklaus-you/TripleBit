# Concurrent HTTP phase attribution (diagnostic only)

This is a private synthetic diagnostic, not a deployed profiler or
performance improvement. The [1M fixed-offer reuse diagnostic](p3-same-graph-reuse-fixed-offer.md)
had unmatched offers in every arm and adverse observed tails with
active-WAL reuse; no default change was justified. The current diagnostic
isolates where individual requests wait using scope-only reads, with the
same 250ms offered schedule and no measured checkpoint. It is not a
retry of that 1M trial.

## Mechanisms and limits

The unchanged Python endpoint admits a bounded number of connections into
a handler pool. Its read engine pool and single writer engine pool are
separate when updates are enabled. In `Endpoint._dispatch`, the service
writer lock is acquired before `_execute_measured`, so the existing
aggregate protocol queue metric does not distinguish writer-gate wait
from executor queue. With the configured recorded execution deadline,
each recorded R/T frame uses a dedicated child process owned until
reaped; read Q/K frames use per-engine persistent children. Catalog and
pinned graph GETs invoke a bounded managed CLI. No latency or native
phase attribution follows solely from these source facts.

The [private observer](../../tests/http_concurrent_phase_observer.py)
wraps existing methods and executors only in a separate synthetic
process. A bounded per-request event record is propagated to the actual
connection and engine workers. It records a synthetic trace identifier,
status, and fixed labels with monotonic timestamps, never request
bodies, authorization values, graph paths or peers. The client logs the
same synthetic identifier and already-existing wire timing. The
[runner](../../tests/benchmark_concurrent_http_attribution.py) requires
exact source trees and binary digest, native affinity 4–8 and client
affinity 0–3, glibc allocator limit two arenas, original 4 GiB setup
and 1 GiB sampled live RSS guards, 512 MiB service address space, 3 GiB
private disk/2 GiB minimum available, 480s overall limit, original
native/service deadlines, unchanged exact independent grid oracle,
fenced recorded writes, expected stale pins, receipt/replay/race/rollback
and lost acknowledgement controls. Only synthetic data and local
processes/locks are used.

Request-wise ordered spans are validated before summarization. The
[summary](../../tests/summarize_concurrent_http_attribution.py) partitions
each wire interval into disjoint phases: client to accept, connection
queue, headers/auth, pre-engine, engine queue, actual service writer
gate acquire, protocol exchange or managed CLI, other engine time,
post-engine to response headers, and response edge to client completion.
These sum exactly to the same wire interval. A nested recorded-child
span includes input and worker-process creation, native work, pipe
exchange and child reap. It is deliberately **not** treated as native
commit, file hash, replay, durability or lock time. Neither subtract
percentiles nor use the observer to infer production SLA. The observer
itself can perturb scheduling. If native work dominates, separate
private native stage instrumentation may be warranted; not yet measured.

## Exact source and tiny functional control

Evidence parent `c2b380d5e8daf6f308ae814b3a645010e6c3921e`, native tree
`5b246106959ce604326d8a773d0d39027bf5937c`, Python tree
`a142e7550ef80a7c76bc3ec1b1019793d8241746`, native binary SHA-256
`7b9dc8404b6adf075fd072cd3a95b403f1c3e470e48bf7cb15f1bb460a30823b`.
The previous fixed-offer harness is the actual inherited fixture.

The 10K-grid, two reader ×4 cycles, four timed writes functional run
completed exit0 in 5.706s; 37 paired client/server traces with ordered
events and no overflow. On one additional traced fresh POST, the
synthetic test holds WRITERS for 200ms after observing ownership of
HTTP-WRITER, confirms that its request has not finished, releases the
lock, and validates the actual committed receipt. Exactly one observed
recorded-child span encloses the held interval. Then inherited concurrent
same-fence competition, explicit exact replay, altered-body refusal,
rollback, actual lost acknowledgement/replay and stale receipt absence
all pass. Seven committed epochs, final exact 10,002 sorted quads,
SHA-256 `34e4b4705db6ff37f901767233d86c427287811c516f8b34c06ae4a77b6a500d`;
native integrity verifies, graceful server exit0, seed immutable.
No tiny-workload latency conclusions. [Raw tiny smoke](p3-concurrent-http-attribution-smoke.jsonl.gz)
unchanged JSONL 58,906 bytes SHA-256
`7291968aa20b5acb904761af49bb214ca05318eeefe8dd5655361f130e2dbfdc`;
gzip 11,265 bytes SHA-256
`5e95767b800530aab1770953e9a7bbd0dfcad6e126e0059a8c59adaaf967a717`.
No credentials or private host path markers in decoded evidence.

## Separate 100K/60-write observed diagnostic

One exclusive-CPU run completed exit0 after 18.846s overall and
14.802s offered mixed interval. Six readers completed 360 scheduled
cycles (450 HTTP reads), one writer completed 60 fenced writes and
60 exact receipt reads. Zero of 360 reader cycles and zero of 60
writer offers started a full 250ms interval late. Of 90 version-pinned
reads 69 matched and 21 got expected stale 409 without retry. The
profile is one noncomparative scope-only arm on a smaller synthetic
dataset, not an independent proof of capacity or causation for the
unmatched million-grid workload.

Scheduled-to-completion P50/P95/P99 for reader cycles was
18.90/74.19/84.42ms; writer+receipt P50/P95 was 44.08/87.54ms
(60 samples, no P99). All 570 mixed HTTP observations and 18
additional traced control requests paired exactly with the private
observer; all 588 passed timestamp ordering and overflow checks.
The independent oracle verified 63 committed epochs and 100,002
final sorted quads, SHA-256
`d370f74f656be1980f2aafaf54013333e4460c87ff3501c38c680bc19854952d`.
The deterministic 206.296ms observed native gate hold lay within
one 277.231ms recorded-child span; it is excluded from mixed timings.
All competition, altered-body refusal, invalid-SPARQL rollback,
lost acknowledgement and exact replay checks passed, including no
additional commit on replay. Native integrity verified, graceful
server exit0, unchanged seed, empty scratch after teardown.
Peak sampled arm child-tree RSS 88,784,896 bytes, private disk peak
19,812,596 bytes, minimum arm free space 5,461,131,264 bytes; no
cap changes or guard trip.

| HTTP class | n | Wire P50 / P95 ms | Client→accept P95 | Connection queue P95 | Engine queue P95 | Protocol P95 | Managed CLI P95 | Actual largest disjoint phase among top 5% wire samples |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Point ASK | 90 | 13.22 / 55.28 | 24.76 | 6.59 | 4.14 | 10.50 | — | client→accept 5/5 |
| Adjacency 1000 | 90 | 16.51 / 25.75 | 4.09 | 4.53 | 3.73 | 12.27 | — | protocol 3/5; post-engine 1; reply→client 1 |
| Atomic witness | 90 | 11.86 / 17.45 | 7.18 | 5.09 | 2.78 | 5.68 | — | protocol 3/5; client→accept 2 |
| Catalog | 90 | 21.94 / 56.13 | 16.47 | 10.05 | 5.95 | — | 28.31 | managed CLI 4/5; client→accept 1 |
| Pinned success | 69 | 15.71 / 23.28 | 3.94 | 3.25 | 2.79 | — | 16.07 | managed CLI 4/4 |
| Expected stale pin | 21 | 15.28 / 30.26 | 3.79 | 10.86 | 1.61 | — | 23.01 | managed CLI 2/2 |
| Recorded POST | 60 | 39.84 / 67.25 | 7.03 | 4.85 | 3.34 | 50.76 | — | protocol 3/3 |
| Receipt GET | 60 | 2.49 / 6.73 | 1.66 | 0.53 | 0.32 | 3.76 | — | protocol 1/3; post-engine 1; reply→client 1 |

The table shows percentiles of *individual spans*, not additive
percentiles; the top-tail column instead compares disjoint spans
within the same selected wire samples. Sample counts are small.
Service writer lock acquisition P95 was 0.003ms for recorded POST,
whereas the nested recorded-child span P50/P95 was 32.59/50.71ms.
This does not identify native WRITERS lock contention, commit
fsync, hashing, serialization, child startup or reap as an
individual cause within that span. The actual controlled hold shows
that native admission wait is observable inside child execution.
On this lower-rate fixture, the next most useful diagnosis is
child lifecycle versus native receipt lookup/log staging, admission,
and durable publication, not altering the service writer lock or
widening queues. Catalog/pinned work also merits narrower managed
CLI/native attribution; point ASK top-tail timing predominantly
occurred *before server admission* (client scheduling, transport,
accept loop are not separately resolved). No improvement or
default change is justified from this instrumented run.

[Raw 100K](p3-concurrent-http-attribution-100k.jsonl.gz) unchanged
synthetic JSONL 888,715 bytes SHA-256
`1e9b4b1a669eb2cd36fe0ebf219a526163dd096c897fc2d432e1c56cb51881df`;
gzip 136,081 bytes SHA-256
`0866f713076ef55375c2fde9f2bc2566cd6b9f2475586f2d9d31330b7bc535c9`.
Full disjoint-phase summary can be regenerated from the artifact.
Decoded evidence passed the private-path/authorization/key/email
marker scan. No user workload, data, secrets or raw native error
logs are included.

Reproduction uses the exact qualified native executable (specified
digest, not merely the same release version) and source trees pinned
above. If the current evidence checkout has newer product source,
create a separate detached worktree at the pinned revision and copy
only the three diagnostic scripts (the earlier fixed-offer helper is
already present there). Use a distinct scratch directory and unused
logs/output paths. Do not deploy the private observer.

```sh
git worktree add --detach /tmp/triplebit-http-profile-source \
  c2b380d5e8daf6f308ae814b3a645010e6c3921e
cp tests/{benchmark_concurrent_http_attribution,http_concurrent_phase_observer,summarize_concurrent_http_attribution}.py \
  /tmp/triplebit-http-profile-source/tests/
cd /tmp/triplebit-http-profile-source
mkdir -p /tmp/triplebit-http-profile-work
timeout 540s taskset -c 0-3 env PYTHONPATH=python python3 -u \
  tests/benchmark_concurrent_http_attribution.py /path/to/exact/triplebit \
  --scratch /tmp/triplebit-http-profile-work \
  --output /tmp/triplebit-http-profile-100k.jsonl \
  --logs /tmp/triplebit-http-profile-100k-logs
python3 tests/summarize_concurrent_http_attribution.py \
  /tmp/triplebit-http-profile-100k.jsonl
```
