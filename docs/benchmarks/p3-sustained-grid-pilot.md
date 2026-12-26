# Sustained compact-grid managed HTTP pilot

This is an opt-in **synthetic reliability and resource qualification**,
not a competitive benchmark or production acceptance. It is distinct from
the [158K mixed business workload](p3-business-mixed-constant-range.md),
the [1M additive short pilot](p3-managed-http-pilot-qualified.md), and the
[65K ten-minute installed crash soak](p3-installed-mixed-crash-soak-10min.md).
The new workload targets a much larger compact dictionary with a serial
DELETE/INSERT writer, concurrent readers, explicit full checkpoints and
original-fence receipt reconciliation; it does not represent a wide dictionary,
real industry workload, or production latency/capacity target.

## 10M attempt: stopped at initial checkpoint, no sustained pass

Tested product source `3b5c04cddbfe53f359c5b630b8a6fa23d9b0913e`,
native source tree `3fd35f74f04040a5f8ef43e15da26ee57ddea2ce`,
Python tree `febe70f1449fafb80f395d7207584228c233e7c0`.
Native binary SHA-256
`4194049aebe4ca42c89b22ceb2d9e2c9c2a69a746f79090cdd9b94464dd9467e`.
Linux x86-64, glibc process environment `MALLOC_ARENA_MAX=2`,
client CPU affinity 0–3, native/HTTP 4–8. No real application data or
external inputs. The separate tiny 10,002-triple/four-write smoke had
passed actual local LOAD, exact initial/final model, one full mixed
checkpoint, receipt replay and graceful exit; smoke latencies were
not measured under exclusive CPU and are not qualification metrics.

The generated 10M compact grid has 10,000 subjects × 1,000 objects and
one fixed predicate, 630,000,000 input N-Triples bytes; source SHA-256
`ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e95f8d40cbb534098e`.
The tiny mutable pair would add two graph-local witnesses, one default
and one named. Setup used actual native managed LOAD from the local
generated source, not a preexisting database.

| Stage | Result |
| --- | --- |
| Native LOAD | exit 0, 54.265371 s |
| Mutable witness and mirror initialization | exit 0, 23.904167 s |
| Initial full checkpoint (`--memory-mib 64 --timeout-ms 120000`) | exit 1, 135.097260 s; native diagnostic: `checkpoint timed out before publication` |
| Observed child process-tree peak RSS | 1,956,786,176 bytes (~1.82 GiB) |
| Observed private disk peak | 1,345,631,232 bytes (~1.25 GiB) |
| Observed minimum free disk | 5,641,011,200 bytes (~5.25 GiB) |
| Timed tracked writes/reads | 0/0; mixed phase **not reached** |

The run exited 1 at the declared initial checkpoint time gate without
increasing limits, retrying the large trial, or proceeding into the
workload. The resource sampler did not trip a memory/disk guard.
The native error is a before-publication diagnostic; a separate HEAD
comparison and full initial RDF verification were not reached, so no
claim of exact 10M installed state, verified unchanged HEAD or final RDF
is made. The 135 s command elapsed includes cooperative timeout and
cleanup; it is not a 120 s hard wall-clock guarantee or evidence of a
correctness bug. The private synthetic directory was removed, with no
user data or target catalog modified.

This establishes the setup/checkpoint bottleneck under this explicitly
bounded profile, **not** a 10M sustained workload pass, memory exhaustion,
or a throughput comparison.

## Test design and safeguards

The complete standalone [harness](../../tests/sustained_grid_pilot.py)
requires a known source and exact verified native binary. It creates a
fresh temporary synthetic catalog; the only source document is generated
inside that private directory. Planned workload: one writer with 120
unique original request IDs at 1 s target interval; each deletes and
inserts one ground mutable witness in each of two already registered
graphs (two triples inserted, two deleted per transaction); four fixed
reader loops check positive/negative points, exact 1,000-element adjacency,
atomic cross-graph snapshot visibility, and catalog + version-pinned small
named graph GET (stale 409 is separately counted, never silently retried).
The writer pauses for a full checkpoint after each 30 receipts, with
readers continuing and request/maintenance overlap observed from exact
start/end timestamps. Every successful receipt must bind the captured
previous catalog; checkpoints record the subsequent version/epoch.
The final proof requires exact first-ID replay, deliberate stale-fence
refusal and absent receipt, no HEAD change on those controls, exact
full sorted final RDF independently generated from the grid and current
two witnesses, final catalog integrity verification and graceful stop.

The declared setup per-process address space and sampled child-tree RSS
caps are 4 GiB; ordinary CLI/verification address space 1 GiB;
HTTP service and inherited native worker address space 512 MiB each,
sampled live child-tree RSS 1 GiB. Explicit recorded-write execution
timeout 20 s, native admission/read timeout 15 s, initial checkpoint
120 s cooperative deadline, mixed checkpoints 45 s, overall 900 s,
private regular-file disk guard 3 GiB and minimum 2 GiB free disk.
The parent writes generated RDF/consumes outputs incrementally.
The monitor samples every 0.2 s (resource events emitted each fifth
sample), and kills only owned process groups on guard failure. Sampled
RSS can count shared pages twice and miss instantaneous peaks; private
regular disk bytes are not a quota and anonymous scratch may be visible
only through the free-space guard. Neither these limits nor process
cleanup imply hard real-time limits.

Latency categories are actual loopback HTTP duration including response
serialization, with checkpoint span measured separately. P50/P95 are
nearest-rank; P99 only for at least 100 samples. No raw real data or
credential values are retained. The 10M initial checkpoint failure was
kept rather than hidden or retested with wider budgets.

## Raw evidence

- [10M failed setup event log](p3-sustained-grid-10m-initial-timeout.jsonl.gz).
  Contains exact source/native identity, resource observations, LOAD,
  mutable graph initialization and checkpoint refusal/stop.
- [Separate small functional smoke](p3-sustained-grid-10k-smoke.jsonl.gz).
  All four writes, verified checkpoint overlap, exact final 10,002
  triples, receipt replay and process shutdown passed. No performance
  claim from the smoke.

The logs are deterministic gzip of original JSONL, checked for raw
credential/header values and private absolute paths. The failure traceback
is not included; the native diagnostic is retained in the raw event log.

## Separate 1M long run: complete exact pass

After the failed 10M setup, a **fresh independent 1M fixture**, with
unchanged declared caps, same binary and product source trees, and new
recorded ID namespace, completed exit 0. This is not a retry of the 10M
catalog or a larger time/memory allowance. The test harness revision was
`044e7bee73c405e86f82fb6f681e768dde44d126`, based on public docs-only
revision `314264517bced7cced2521cdabee1330030273e5`; exact native and
Python tree IDs remain those above. The new source-tree checks allow the
reproducer to be committed separately from unchanged product files.
Harness SHA-256
`08e233fa8b711bb00790f0af4e63e69766c01be6c3f9280cbd35211f950ca911`.
No deliberate concurrent compilation or other benchmark was scheduled,
but this is one observed local run, not a paired hardware-controlled
comparison.

The smaller grid has 1,000 subjects × 1,000 objects, 63,000,000 generated
N-Triples bytes (input SHA-256
`9a77fdc04148352a19707cd7290932258c60bb716dd6f2d044723ee9c542ff24`).
Native LOAD completed in 6.779101 s; mutable graph initialization in
2.379545 s; initial full bounded checkpoint in 8.438609 s.
The initial full export was independently exact: 1,000,002 N-Quads,
sorted SHA-256 `f03807e914fe575a58839add9aaa19373dad60d90568730d90b12e160772b77c`.

| Mixed workload | Actual result |
| --- | ---: |
| Mixed interval (includes four maintenance checkpoints) | 119.423304 s |
| Exact acknowledged fenced DELETE/INSERT transactions | 120 / 120 (2 inserted + 2 deleted each) |
| Achieved paced writes / second | 1.005 |
| Independent reader cycles (four clients) | 881 / 885 / 889 / 884 |
| Measured read HTTP requests (including metadata and 409 stale pins) | 4,423 (37.036/s) |
| Exact version-pinned small graph GETs / expected stale 409 | 868 / 16 |
| Exact atomic witness read epochs observed | 120 distinct |
| Full checkpoints with real reader-request overlap | 4 / 4; 18, 15, 10, 12 overlapping requests respectively |
| Unexpected transport or semantic errors, resource guard stops | 0 / 0 |

The checkpoints compacted both written graphs between serial write
requests, while readers continued. Their measured native command spans
were 487.853, 357.903, 342.764 and 335.065 ms respectively. This does not
claim concurrent writers during checkpoint publication. All version pins
that succeeded matched their accepted receipt/checkpoint epoch; a stale
pin received 409 and was counted without retry. The 55 read requests
that intersected checkpoint spans included 10 point, 7 adjacency,
10 atomic-witness, 14 catalog and 14 successful pinned GET requests.

HTTP durations below include loopback transport and serialization, after
the verified initial model. Original-ID replay and stale controls after
the measured interval are excluded. These rates and percentiles describe
this paced synthetic workload, **not maximum throughput, real business
traffic, TLS or network latency, a production SLA or a competitive ranking**.
For a small sample P95 can be the maximum; no P99 is shown below 100 samples.

| Operation | Samples | P50 ms | P95 ms | P99 ms |
| --- | ---: | ---: | ---: | ---: |
| Fixed endpoint ASK (positive/negative) | 887 | 29.786 | 83.881 | 158.354 |
| Exact adjacency (1,000 rows/query) | 884 | 24.903 | 82.407 | 135.813 |
| Atomic cross-graph witness | 884 | 6.727 | 44.291 | 119.097 |
| Graph catalog metadata | 884 | 16.022 | 57.226 | 130.589 |
| Successful pinned named GET | 868 | 16.518 | 57.778 | 119.637 |
| Explicit stale pinned GET | 16 | 23.781 | 193.069 | — |
| Recorded write POST | 120 | 56.423 | 163.908 | 319.114 |
| Receipt GET | 120 | 4.150 | 19.626 | 34.564 |

Sampled child process-tree peak RSS: setup 190,861,312 bytes (~182 MiB),
mixed 80,551,936 bytes (~76.8 MiB), final verification 67,977,216 bytes
(~64.8 MiB). Private regular-file disk peak 301,553,801 bytes (~288 MiB),
minimum free disk 6,627,983,360 bytes. The same explicit caps remained in
force, with neither memory nor disk guard tripping. There were 716
resource sampling ticks; these are not hard whole-service RSS/disk maxima.

Receipt usage was exactly 120; explicit first-ID/body/original-fence
replay returned the same receipt and unchanged HEAD. A distinct
deliberately stale write ID returned 409/stale_write_catalog with no
receipt observed and no HEAD change. The stable terminal query and pinned
GET saw epoch 120. Graceful service stop returned exit 0. The final full,
independently sorted RDF export contained precisely 1,000,002 quads,
SHA-256 `f0dadbfcc32f062eb3222f9f93e984ee58b50584ef7d02d34c9c5f443dbddcc4`
for both the independent expected model and native observed output.
Version-pinned native dataset-verification exited 0 on that catalog.
The private synthetic fixture was removed.

This passes the scoped compact 1M sustained qualification only. It does
not supersede the failed 10M initial checkpoint, the historic constrained
default-allocator failures, or the requirement for target-data and
production acceptance. No product behavior change or new broad
performance claim follows from this test.

## Reproduce and retain evidence

Use only the exact verified product/native revisions and a fresh scratch
parent with sufficient free disk. Do not run against an existing catalog:
the harness makes and removes its own private temporary directory.
Source-tree checks deliberately refuse later product changes; the first
10M attempt used the original harness SHA-256
`826e4187bd1b344de62a95dc92ee7c278a32a5c09f6cf2975630b769a7681784`
from the initial evidence commit, and the later harness adds the separate
`--one-million` switch, exact product-tree checks and actual checkpoint
overlap assertions. The original 10M command used the same arguments without the scale flag;
it is documented for evidence, not as a recommendation to repeat or widen
the failed trial.

```sh
PYTHONPATH=python taskset -c 0-3 python3 tests/sustained_grid_pilot.py \
  /path/to/verified/triplebit --scratch /path/to/private-scratch \
  --output sustained-1m.jsonl --logs sustained-1m-logs --server-cpus 4-8 --one-million
```

Complete raw [1M events, intents, exact receipts, individual request timings and resource observations](p3-sustained-grid-1m.jsonl.gz)
and [synthetic service log](p3-sustained-grid-1m.server.log.gz) are retained
with no authorization values or private absolute paths. The smoke and
failed 10M raw logs above remain unmodified.

| Raw evidence | Uncompressed bytes | Uncompressed SHA-256 | Gzip SHA-256 |
| --- | ---: | --- | --- |
| Failed 10M setup | 26,590 | `52a9eaf462efb706e79a8bda756fb0e52bbac06e79f674b08bf4aad60c9c74db` | `03df477f2171455d35b1ce8d6963a9e133d4fe1ecc082db0fd560a05553f27f5` |
| Tiny smoke | 37,022 | `2e03d048ae6e17715fc7577a748fdcdd7c275d7b3763f8d9b058e57ec8449fda` | `9bfa4b80ff74ecd7600a0af91d9d8b9f8b07cd0efb40c3c5d4d30fbf7fe1b1fd` |
| Distinct 1M events | 1,122,680 | `c87721c42f4e4e7d7d15a2702733e1bb2a2318bef0349db77c2b727778f2d31d` | `ab7451521f60d8c7ab2134e378b99794e17e64e0e1293594979b02ca36aee418` |
| Distinct 1M service log | 317,651 | `eb15fd5993e5638d284ad85089a2437ee8c8a90642bc41350597f297ed515a7b` | `9a505da614dbcf5cf99ad5af1a220fe18537dedeffb14b4ceeddc565a833e83a` |

A later [single same-fixture 10M initial checkpoint retest](p3-checkpoint-10m-initial-retest.md)
after bounded replay optimizations still received the typed 120s
prepublication deadline refusal; exact HEAD and all eight catalog files
were unchanged, no resource guard fired, and no sustained workload was
attempted. The earlier 1M qualification and initial 10M failure evidence
remain distinct; no 10M capacity is claimed.
