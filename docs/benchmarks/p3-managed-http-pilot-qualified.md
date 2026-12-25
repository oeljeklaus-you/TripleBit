# Managed HTTP mixed pilot, explicit glibc operator envelope

2026-12-25 UTC+08. Product source 576cef6b1d060fb585fc1ff80b8dcf764ba14e8f;
unchanged native code 5bce0ed, verified CLI SHA256
ae50fe58e952873009c33d4788d0249db2c9da184a6fe451b9a3ce7772021eb1.
Linux host, glibc 2.41. No product source/default/configuration changes.

**Keep prior failures visible.** The [initial managed pilot](p3-managed-http-pilot-cap-failure.md)
did not finish at default allocator with 512 MiB process address space:
actual thread-start failures and a harness 204-length assumption
interrupted a tracked attempt before receipt attestation. The separate
fresh trial with corrected 204 handling and concurrent stale prewrite
failed at both 512/768 MiB with default allocator, before tracked data
writes. [Independent virtual-address diagnostic](p3-managed-http-address-probe.md)
reproduced those failures and verified explicit pre-process
MALLOC_ARENA_MAX=2 passed five-way exact stale/read smoke twice at512
and once at768, with materially reduced observed virtual reservations.
No prior tracked request or failed trial was retried.

This is a **new, distinct** private synthetic clone (fresh catalog
identity, namespace3 IDs; first tracked ID 30000000000000000000000000000001).
Before any tracked write, same explicit operator environment
MALLOC_ARENA_MAX=2 + hard per-process RLIMIT_AS512 MiB, concurrent four
reader + one known-stale fenced writer smoke passed: stale409
not_committed, absent receipt, exact reads, HEAD unchanged. Retained
the successful smoke service for the mixed load. No 768 fallback in
this trial. Aggregate process-tree sampled RSS guard512 MiB unchanged,
CLI/setup/final/sort RLIMIT_AS128 MiB, private fixture cap1.25GiB,
initial ≥2GiB disk headroom, overall monotonic limit240s. Client CPUs
0–3, server/native 4–7. Private seed copied, source file manifest
checked unchanged, exact initial full sorted export 1,000,002 triples
SHA256 811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d.
Authentication local read/write synthetic credentials via mode0600 hash
config; no raw secrets retained. Tests use direct HTTPConnection, no
redirects/retries.

## Actual concurrent result (exit 0)

One writer, four reading clients, five service workers, queue2,
8MiB native graph workspace, scoped/reused default disk reads, bounded
coordinated managed writes, persisted fenced receipt policy, 10s
native timeout. Writer issued 120 distinct fenced recorded POSTs,
each 204 and exact receipt inserted2/deleted0. Receipt previous version
equals previous committed version; each accepted transaction atomically
adds the same fresh marker to default and small named events graph.
Four readers ran until writer finished.

| Observed event | Count/result |
|---|---:|
| Tracked writes during mixed load | 120/120 exact receipt chain |
| Reader cycles | 419 (106 / 104 / 104 / 105) |
| Actual version-pinned named Graph Store GET success | 284, exact receipt-prefix matched |
| Legitimate stale pin 409 | 135, separately checked, no retry |
| Unpinned large-base point | 419 exact |
| Unpinned cross-graph UNION | 419 exact complete equal prefixes |
| Unexpected transport/refusal/semantic error | 0 |
| Mixed stage | 10.174 seconds |

Metadata returns exact catalog token, GET sends X-TripleBit-Expect-Version,
success requires singleton matching X-TripleBit-Dataset-Version and
exact N-Triples marker prefix corresponding to the accepted receipt
version. Stale is explicit stale_dataset 409 rather than read failure
or retry. All unpinned UNIONs independently checked default and named
subject sets equal/duplicate-free and contiguous accepted prefix
(1–120 observed); no claim of per-query version pin for ordinary
SPARQL. Stable post-load metadata/pin/union shows exact 120 prefix.

Sample p50 / nearest-rank p95 of HTTP wire operations (ms); one observed
synthetic run, **not** throughput, real production SLA or cross-engine
comparison:

| Operation | Samples | p50 | p95 |
|---|---:|---:|---:|
| Fenced POST (receipt lookup separate) |120|67.031|118.495|
| Metadata |419|22.939|50.995|
| Pinned successful GET |284|27.559|54.105|
| Pinned stale 409 |135|24.001|51.310|
| Point |419|15.519|33.463|
| UNION |419|17.321|42.999|

## Explicit controlled admission and fencing checks

After mixed service stopped, restarted same private catalog under same
operator envelope and queue0. Held WRITERS lock so one fresh fenced
write reached native coordination; second distinct fresh ID received
complete explicit 503 busy/Retry-After1, no receipt observed after
quiescence. Held write completed with exact receipt inserted2/deleted0.
Separate intentionally stale fresh fence returned409 stale_write_catalog
not_committed, receipt absent; stale initial graph pin409 stale_dataset.
Explicit exact replay of first committed ID/body/original fence returned
204 and unchanged receipt; altered body for same ID returned409
write_request_mismatch. These are deliberate idempotency/fencing tests,
not retries of failed attempts.

Final receipt usage exactly121 accepted tracked/control IDs; no additional
receipt from busy, stale, replay or changed-body request. Per-graph counts:
default1,000,123 (seed1,000,002 +121); named121. Full sorted native N-Quads
export under bounded CLI workspace equals independently merged sorted
seed plus exact 242 model additions: **1,000,244 rows**, SHA256
f0dbd77f809e7039a2f3017c850f29071eb7dfe9b361169396a4f4df1ea4fd94
both. Original seed unchanged, private fixture cleaned.

## Measured resource envelope

Mixed service sampled process-tree summed RSS peak86,028,288 bytes
(~82.0MiB), parent max observed virtual size240,570,368 bytes (~229.4MiB),
max16 parent threads, max10 sampled processes (may include transient
metadata CLI/fork). Control service summed RSS peak38,805,504 bytes
(~37.0MiB). Shared RSS pages may be double counted and short peaks
missed; this is a sampled guard, not hard aggregate memory cap.
Per-process address-space cap512MiB inherited by native children.
Private fixture disk peak592,621,752 bytes (~565.2MiB), minimum free
9,216,233,472 bytes. Whole qualification elapsed28.828s at final exact
model (29.409s including cleanup), under 240s budget. No guard trip.

## Operational acceptance boundary

This **passes the scoped synthetic managed HTTP pilot only under the
explicit Linux/glibc MALLOC_ARENA_MAX=2 operator-start configuration**.
Default allocator constrained five-way trial remains failed, no
cross-platform/default change. Do not set a product-wide allocator
default from one experiment or conflate per-process virtual address
limit with actual aggregate service memory. On each intended host,
record explicit environment/caps, use prewrite stale/read-only concurrency
smoke, then qualify real workloads, auth/backup/restore, resource headroom,
and SLA; preserve stale/busy/unknown semantics without blind retry.
No production readiness/capacity guarantee or new optimizer claim.

[Complete raw events/receipts/reader checks/resource samples](p3-managed-http-pilot-qualified.jsonl.gz),
[terminal result](p3-managed-http-pilot-qualified.log),
[synthetic server logs](p3-managed-http-pilot-qualified-server.log.gz).
[Standalone exact pilot harness](../../tests/managed_http_pilot.py) sets
the operator environment only when explicitly requested by the test:

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/managed_http_pilot.py \
  /absolute/verified/triplebit-final /private/verified/p2-lexical-validation/seeds/seed-1000000 \
  --scratch /private/scratch --output /private/arena2-pilot.jsonl \
  --logs /private/arena2-pilot-logs --server-cpus 4-7 --arena-max2
```

Do not run this test on any production catalog: it only accepts a known
flat synthetic seed, clones it, independently verifies full seed hash
before mutations and deletes only its own private temporary fixture.
