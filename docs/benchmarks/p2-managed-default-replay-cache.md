# Verified managed default disk replay reuse

The dynamic selectivity fixture from
[WAL-aware planning](p2-managed-wal-selectivity.md) has 50,100 triples,
20 committed bounded DATA transactions (10,000 deletes and 10,000
inserts), and a four-pattern join returning exactly 50 rows. Even
after the improved plan, repeated managed queries spent hundreds of
milliseconds opening/replaying the same committed WAL. The immutable
final-state oracle is also available as a separate checkpointed copy.

The experimental default-off worker cache is described in
[the HTTP operator documentation](../http.md#experimental-verified-default-graph-replay-reuse).
It is deliberately restricted to the existing eligible scoped
default SELECT/ASK path. Each request re-pins and rereads the native
catalog. The cache binds a single immutable graph entry and exact
version to verified base structure, file identities and raw-byte
hash chains of the base and every included WAL component. Initial
admission uses CRC-checked replay on the same pinned WAL descriptors,
followed by validation of the current components before retaining the
view. No shared reader lock survives the acquisition. Ineligible or
changed states use the normal checked path. This first slice declines
statistics sidecars, base files larger than 64 MiB, raw WAL larger
than 16 MiB, more than 64 segments and small workspaces. It does not
reuse a decoded view across changed committed versions.

## Paired native protocol and HTTP results

Exact candidate binary SHA-256
`c25e2c71c099042fe3d8dd43ead894a34543f9bc716e5a5c72448bf92f6b9b66`.
Both arms use the **same executable**, scoped default reads, same
frozen graph and 1 MiB graph workspace; only replay reuse changes.
The native protocol is measured as a persistent worker round trip,
not standalone CLI spawn or pure engine time. HTTP is measured
separately on loopback. Twenty-five measured requests per arm, per
state, per order and transport, with a separate first read and two
warmup pairs. Every one of 400 measured requests and the first and
warmup reads match the full independent 50-row bag; complete final
RDF and frozen file digests are also checked. The earlier diagnostic
native-only run had an HTTP harness naming error and is not included
in the following comparison.

| State / transport / first mode | Warm off → on p50 / p95 ms | First read off → on ms |
|---|---|---|
| WAL / native / off | 425.719/998.576 → 85.492/225.349 | 432.914 → 436.710 |
| WAL / native / on | 483.804/1047.579 → 78.219/172.726 | 435.692 → 895.697 |
| WAL / HTTP / off | 366.851/526.325 → 74.480/117.457 | 605.426 → 507.906 |
| WAL / HTTP / on | 284.512/327.665 → 54.600/75.871 | 298.942 → 360.057 |
| Checkpoint / native / off | 11.133/31.545 → 8.882/24.346 | 12.928 → 14.432 |
| Checkpoint / native / on | 18.628/46.784 → 21.528/57.223 | 6.480 → 29.559 |
| Checkpoint / HTTP / off | 11.668/21.091 → 12.975/34.147 | 49.038 → 64.371 |
| Checkpoint / HTTP / on | 11.589/28.906 → 12.840/51.440 | 17.265 → 29.825 |

Warm WAL-present native protocol median falls 80–84%, HTTP median
falls 80–81%, and HTTP p95 falls 77–78% for these two matched trials.
First requests are not guaranteed faster. The checkpoint control does
not use the cache and has mixed noise. No new-version or large-base
throughput claim is made.

On this Linux host, current native-worker RSS sampled through
`/proc/<pid>/status` after each timed reply remains approximately
4.9–5.0 MiB without reuse versus 5.8–5.9 MiB with reuse for the WAL
state. The warm samples span less than 8,192 bytes within each cached
arm. The process-reported historical peak is 46,862,336 bytes for
all arms (it may include the spawning process's high water mark);
do not interpret that number as the current resident view's size.
These bounds describe this one worker and test graph, not total host
memory, multiple workers or arbitrary catalogs.

```sh
PYTHONPATH=python python tests/benchmark_managed_default_read_cache.py \
  /path/to/candidate/triplebit --samples 25
```

Final local qualification: native cache cancellation and stale-version
test, focused HTTP cache fault/update/restore/readiness test including
sidecar bypass, all 66 public CLI commands and failure cases, full
native engine and full HTTP/SDK regression passed. The final Python
wheel SHA-256
`48ca670d9ac7a1bc3f835944917b9d1c76e5c55e0bd7dc0cc1cc037ce8cb6352`
was installed in an isolated environment and the actual installed
`triplebit-serve` flag produced three exact loopback responses. No
cross-platform CI or remote deployment was attempted for this local
candidate.
