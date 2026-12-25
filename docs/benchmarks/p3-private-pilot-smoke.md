# Private pilot input synthetic disposable execution smoke

**Scope only: built-in fictional input validation and one read/write/backup/restore workflow. Not an application qualification, deployment certification, or latency/RPO/RTO SLA.** No real or de-identified user dataset has been supplied or accessed, no live endpoint, no production mutations, and no arbitrary manifest execution.

Source base `afacf84487a972f02830b646773edb21b6c1b2f2`, native SHA-256 `49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5` (same exact syntax/algebra native source as separately tested ORDER EXISTS candidate). Native source/include compare byte-identical to that candidate; no native or HTTP product source changes in this smoke. Explicit source revision and approved exact binary digest checked; executable bytes read through pinned regular file descriptor and copied privately, hashed again before each child launch. Only that known digest and equivalent native/service source may run this fixture. A changed engine needs its own qualification.

## Fixed tiny fixture

Shared [synthetic generator](../../tests/pilot_input_fixture.py) with independent explicit oracle and the existing [validator tests](../../tests/pilot_input_test.py). Default graph contains one typed integer triple; named g contains one language literal triple; a separate named graph is explicitly empty. Before epoch, ordered and bag SELECT with duplicate rows, typed integer and unbound cell each run one warmup and four measured reads (two clients). After a single ground named-graph INSERT DATA, ASK runs two measured reads. Restore runs the same before SELECT groups (eight exact measured and two warm verification reads, not additional business timing samples). No concurrent writes, no read/write overlap, no arbitrary update form, no retries, no DB fault injection. The selected backup predates the one acknowledged write; no pre-cut write receipts exist, so this smoke tests a zero-receipt archive and absent post-cut receipt, not recovery of nonzero archived receipts.

Build source and exact copied synthetic bundle in newly owned private temporary directories, preflight/reverify all bytes and expected manifest before execution and after recovery. Two-state full sorted N-Quads independent oracle, exact per-graph roster including empty graph, whole-catalog native verification and receipt usage for initial, before, after, restored and original-final states. No engine result generates the oracle.

Linux x86-64/glibc local ext4 host (observed nine effective CPUs, RAM 9967 MiB, initial free 7122 MiB). Local authenticated numeric-loopback HTTP port chosen by the service, separate random throwaway read/write tokens owner-only config file, anonymous refused and read credential denied write receipt lookup. One writer with a fresh opaque ID and original exact catalog fence. Server workers2/queue1/graph memory8MiB, managed disk reads and bounded recorded DATA write. Strict successful result media, singleton API version and no-store headers, declared content length and response cap64KiB. Exact typed lexical/unbound comparisons; ordered preserves full sequence, bag preserves multiplicity; ASK exact boolean.

## Safety and bounds

No input manifest/path or endpoint argument. Only approved artifact/source pin, scratch location and new direct-child report path. Scratch must be caller-owned and owner-only, with no symlink ancestor or traversal. Report created exclusively owner-only (0600), fixture/catalog/backup/restore all new private temporary paths; no external credential input. The reviewed smoke executes a private archive of the exact committed service source (not importable ignored files in the working tree). Every CLI and service launched without shell in own session, terminate/reap on all exits, bounded SIGTERM then own group SIGKILL for a still-running parent; the reviewed cleanup also checks creation-time-pinned members of the original Linux process session/group, including descendants the sampling monitor missed when a leader exits. A vanished group is never blindly signalled. Registered launched leaders are reaped and surviving members of the original private session are terminated or qualification fails; this is not a general arbitrary-descendant/subreaper or concurrent-attacker guarantee. Explicit 120 s smoke deadline (after artifact/source check), per-operation/HTTP timeouts, per-process AS128 MiB CLI /512 MiB service and children with glibc arena2, each file hard cap16 MiB, sampled process-tree aggregate RSS limit512 MiB and private disk64 MiB/256-file guard, free disk≥2 GiB. These sampled usage guards are not hard whole-service caps or guarantees for blocked physical I/O. Failure stops without replaying writes; a failed/unknown write records the original request-ID/body hash/fence as not qualified. No automatic reconciliation/re-execution is claimed. Report uses counts, synthetic identifiers and digests rather than auth tokens or response bodies.

## Final actual execution (exit 0)

- Exact source/copy manifest SHA `f0ff908e43409239a11c4fb72de7d489c1b45ee107b6f5968f700003420fd02e` unchanged, 10 unique file references (12 total references, 1,565 bytes referenced), 3 graphs, 2 epochs, 13 planned business requests including warmups and one recorded write.
- Exact typed SELECT/ASK before/after: **10 measured reads +2 warm**, and **one** accepted recorded write. Restored 8 measured verification reads +2 warm additional, all exact. No unexpected errors. Before and restored 2 quads, after and original-final 3 quads, exact sorted SHA `ce28701c576e29ca17e74aea42d0573ec9ec84121330482068c70b68400f0cfb` and `8b8d13043026ee585596bcf629b41c8546e674e53f7c7410360335e3fb6c02b4` respectively. Catalog graph roster always three (including empty).
- Selected source version `8239758088925785624-10052987493483761956`, exact archive ID `14320467952916620999-13207957124362200161`; exact backup pinned graph count and zero receipt inventory verified. Recorded receipt exact original selected version, fresh ID, inserted1/deleted0, committed version `12162370778964492418-14398619949770271014`. Original retains one receipt. Restore to a separate new catalog version `10642439006511687354-15971526198318872361` with zero receipt inventory, missing later ID returns receipt_not_observed, full exact before-state RDF, successful authenticated restored readiness and read verification. Original verified again at final state, unchanged.
- Observed synthetic RPO: one deliberately later acknowledged receipt absent from chosen earlier backup, backup-cut age **130.32 ms** (monotonic interval from before pinned backup request through final receipt acknowledgement, conservative fixture age, not sampled physical loss). Observed synthetic RTO: **1239.23 ms** from restore start through full RDF/receipt checks, authenticated restored service readiness and before exact read verification. No disaster/power-loss test and no production RPO/RTO claim.
- Overall observed wall **3.438 s** (setup through final verified original and immutable input, excludes final teardown). Sampled aggregate process-tree RSS peak **54,153,216 B**, private disk peak **3,421,365 B**, sampled minimum free disk7,464,460,288 B, 64 samples, no resource monitor failure. All illustrative fixed small-fixture targets met, no app-owner targets inferred. Started leaders and tracked descendants terminated, disposable fixture directory cleaned (the historical report used a broader completion label; the review below narrows and hardens that claim).
- Descriptive wire nearest-rank p95 only: ordered3.794ms (n=4), bag4.096ms (n=4), ASK4.942ms (n=2), recorded write29.755ms (n=1). With such small samples these are maxima, not statistically meaningful tail or comparative metrics.

All observations retained:

| Run | Outcome | Raw JSONL SHA-256 |
|---|---|---|
| [Initial setup](p3-private-pilot-smoke-initial.jsonl) | exit1 before business write; CLI sequential export requires an output file | `077567ec610f3b5be4666a60b762712cb19a91ecfd38301473e5dc20ea4ba8bc` |
| [First distinct corrected fixture](p3-private-pilot-smoke-first-exact.jsonl) | exit0, exact, observed backup age118.21ms and restore1083.01ms | `8be3218be9339ae12af907671004da4cf7b810da525d9fa0b16b2f55fd6aa0fd` |
| [Final distinct hardened fixture](p3-private-pilot-smoke-final.jsonl) | exit0, exact; private report and group cleanup checks tightened, read role denied receipt lookup | `d36d1b671a0e7e2311f549c4b9e03cce4768b50ed023fb8f02684141b431c9e0` |

Initial stderr traceback retained privately SHA `f69965c2b51e82121e8fc4f8724f77eb53f69d9d6b83403a12f0e5adc16ef3ad` (private path only there); source export parser explicitly requires `--output` with `--sequential-graphs`. Corrected to a unique private export file, not a repeated write. The two later successes used distinct catalogs and fresh request IDs, no retiming to choose more favorable figures. Checked raw public JSONL for private local paths/credential labels: none, byte-identical to originals.

Original safety tests: [four focused executor rejection/cleanup groups](../../tests/pilot_input_smoke_test.py) and [nine validator groups](../../tests/pilot_input_test.py) exit0 in normal and `python -O` modes. Wrong artifact digest/host refuses before subprocess/network, mutated input and changed valid manifest fail before copy, exclusive owner-only report path refuses existing/symlink/outside, force-kill path reaps only a deliberately created inert Python test child resistant to SIGTERM (not a database or real service). Native-backed success described above is distinct from these unit checks.

## Reproduce

Requires existing exact verified local candidate native binary and source-equivalent checkout, Python with psutil, Linux x86-64/glibc, `prlimit` and private scratch. No dependency download or installed-package claim.

```sh
python3 tests/pilot_input_smoke.py \
  --binary /local/path/to/verified/triplebit \
  --expect-binary-sha256 49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5 \
  --expect-source "$(git rev-parse HEAD)" \
  --scratch /private/scratch --output /private/scratch/new-synthetic-smoke.jsonl
python3 tests/pilot_input_smoke_test.py
python3 tests/pilot_input_test.py
```

This is intentionally restricted to the exact fixed synthetic generator. A configurable independent application manifest executor, representative owner-approved data, simultaneous read/write workload, actual application target machine, valid release artifacts and deployment authorization remain separate work.

## Independent review hardening and third distinct run

Independent review identified a failure-path gap: a leader could exit before
the 50 ms monitor observed a descendant. The review follow-up checks live
members of the original Linux session/group using creation-time identities,
defers the parent alarm while new Popen bookkeeping is installed, and tests
a deliberately owned inert descendant whose leader exits before it is
observed. It names the cleanup claim precisely in the report. It also
requires caller-owned private scratch, rejects traversal before creating any
output, executes a private archive of the fixed committed service source
(package tree SHA-256 `18e9203135bdf11948ff32cb728c51b30a2c70ad4cd48a66a09971fb5f3f5e41`),
and rejects HTTP encoding/redirect or ambiguous media/length framing.
No product changes. Five executor safety groups and nine validator groups
passed both normal and optimized Python. The intentionally noncanonical
scratch path refused before a report or process was created.

A third independent corrected run against the same exact native SHA and
the source-equivalent revision `3267be2` returned exit 0. It verified all
three graph names and the exact 2→3→2 RDF states, ten measured business
reads plus one acknowledged fenced write, and independent restored before
read verification. One deliberately post-cut receipt remained absent in
the restored catalog, while it stayed in the original. Backup-cut age
79.14 ms, restore-to-verified-ready 1335.42 ms, wall 3.604 s, sampled
aggregate RSS 49,025,024 B, sampled private disk 4,005,245 B; all illustrative
fixed tiny-fixture targets met. Launched leaders reaped and original private
session members terminated. [Reviewed raw report](p3-private-pilot-smoke-reviewed.jsonl)
SHA-256 `f57565ed6f80e38df5624bde8f10dbff6763d5c9e740ef3490bc24fb55d77b92`.
These are descriptive fixture observations, not real workload or disaster
recovery certification; no timing comparison between runs is claimed.
