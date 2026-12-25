# Managed HTTP virtual-address/thread exhaustion diagnosis (no tracked writes)

2026-12-25, [failed managed pilot cap criteria](p3-managed-http-pilot-cap-failure.md)
retained separately. Exact 576cef6 product Python/native ae50 verified
binary, Linux host glibc 2.41. No prior MALLOC_ARENA_MAX or GLIBC_TUNABLES
setting. No product defaults changed.

Same private independently verified synthetic checkpoint and empty
named event graph, persisted fenced receipt policy. Each trial uses
same configuration of 5 workers / queue2 / four concurrent read clients
plus one intentionally stale-fenced writer control. Strict stale refusal
and receipt absence, or transport failure then offline receipt absence;
HEAD hash verified unchanged after every trial. No tracked data writes,
no reuse of prior pilot's attempted IDs. Explicit separate operator
environment variant sets MALLOC_ARENA_MAX=2 **before** service processes
start (inherited by native children). Other caps, queue, corpus, workload
unchanged.

[Probe](../../tests/managed_http_address_probe.py) samples parent
/proc/status, /proc/task count, /proc/limits and /proc/maps every 20 ms
or explicitly at startup/sequential/concurrent boundaries. Mapping
histograms sanitize file paths, retaining sizes/permissions/categories.
Adjacent 64 MiB aligned anonymous RW + no-access reservations and
approximately 8 MiB writable mappings with preceding guard pages are
**heuristic signatures** of glibc malloc arenas and thread stacks,
respectively; not allocator instrumentation or exact attribution.
Aggregate sampled server/child RSS guard512MiB unchanged (not a hard
whole-service cap; shared pages may be counted, short spikes missed);
hard per-process RLIMIT_AS is 512 or 768 MiB.

| RLIMIT_AS MiB | Arena env | 5-way prewrite | Thread-start errors | Parent max VmSize MiB | Parent max RSS MiB | Max tasks | Arena-like pairs at VmSize peak | No-access portion MiB | Stack-like pairs | Sampled process-tree RSS MiB |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|512|default|failed|3|509.1|25.3|11|6|383.2|10|60.4|
|768|default|failed|2|764.9|25.2|11|10|638.7|10|43.4|
|512|2|passed|0|196.9|24.3|12|1|63.9|11|50.1|
|768|2|passed|0|204.9|24.3|13|1|63.8|12|49.4|
|512|2 (repeat)|passed|0|196.9|24.3|12|1|63.9|11|49.8|

Hard address-space limits confirmed in sampled process limits. Default
allocator approaches each cap with many large reserved no-access
segments despite small real RSS. Intervention sharply reduces virtual
mapping reservation, supports more tasks and preserves small RSS,
with no thread-start errors or transport failure in all three
explicit-arena five-way controls. This strongly supports virtual-address
reservation exhaustion, consistent with glibc per-thread malloc arena
reservations plus ordinary thread stacks, rather than physical-memory
exhaustion or wrong query semantics. Exact attribution of every map is
not claimed. No allocator/stack product change, no throughput/tail
extrapolation and no cross-platform claim.

Every trial's offline stale ID receipt absent and catalog HEAD unchanged;
final full independent sorted native RDF exactly equals original synthetic
1,000,002 rows, SHA256
811af07073ad81b7928e7ce8a4c8f3fd77c883e1fe045eee594dfd471c68b80d.
Original fixture manifest unchanged, private clone cleaned. Diagnostic
elapsed 46.427s, peak private disk bytes592,095,438, no aggregate guard trip.
Diagnostic exit0 means all experiments including intentional failed
default cap controls were captured and state invariant passed,
**not** that default 512/768 concurrent resource configuration passed.

## Operational decision

A specific Linux/glibc operator-start environment MALLOC_ARENA_MAX=2
with cap512 is now qualified only for concurrent *prewrite* smoke.
It is not a default or a general deployment requirement. Application
memory/allocator behavior differs across hosts and workloads; allocator
contention effects not measured. For a tracked pilot, require explicit
resource envelope, prewrite five-way smoke and unchanged HEAD, bounded
aggregate RSS/fixture/deadline and exact final receipt chain/model;
any default-cap failure remains documented. No product fix is warranted
solely from allocator reservations under an intentionally constrained
operator envelope. Consider graceful reporting of real system thread
creation failures separately if required, rather than raising memory
or shrinking thread stacks indiscriminately.

[Raw sanitized proc samples and all trial/receipt/resource outcomes](p3-managed-http-address-probe.jsonl.gz).
[Trial terminal log](p3-managed-http-address-probe.log).
[Server diagnostics](p3-managed-http-address-probe-server.log.gz).

Standalone private requalification:

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/managed_http_address_probe.py \
  /absolute/verified/triplebit-final /private/verified/p2-lexical-validation/seeds/seed-1000000 \
  --scratch /private/scratch --output /private/address-probe.jsonl \
  --logs /private/address-probe-logs --server-cpus 4-7
```
