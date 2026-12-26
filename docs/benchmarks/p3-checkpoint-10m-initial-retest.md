# 10M initial bounded checkpoint retest: still refused at 120s

One exclusive, guarded synthetic retest after the checkpoint stop-token,
large-canonical buffered input and checked ascending scratch-overlay
append changes. **The 10M initial checkpoint still did not finish within
the predeclared deadline.** Neither an initial full-export/verify pass
nor a sustained workload was reached. The typed refusal returned close
to the deadline and all pre-checkpoint catalog bytes stayed unchanged.
No retry, expanded caps, user/business data or 10M sustained capacity claim.

## Matched input and guard

The [earlier 10M initial failure](p3-sustained-grid-pilot.md) used
10,000 subjects × 1,000 objects, a compact single canonical local LOAD
and a small default/named mirror marker transaction. This retest used
the same original generator and exact 630,000,000-byte source, SHA256
`ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e`.
Exact public source `af6e73f439987f228bf28b62dddde675dfff338b` tree
`6d7fa9ecbdeddfe28677bfd26b63d051eab7783c`, equal to qualified local
`97ea72ab8c01d52d49df7628783e9dbb0d78cee8`; Linux native SHA256
`e53ed49be0125ff4ec1da4887b16725905ccb08831dbc733fe7d721dfcf9172b`.
Full native/actual scoped query gates passed on this product tree before
retest. Compare the previous baseline native
`4194049aebe4ca42c89b22ceb2d9e2c9c2a69a746f79090cdd9b94464dd9467e`.

Same graph workspace 64 MiB, native checkpoint deadline 120,000 ms,
outer checkpoint subprocess timeout 140s, setup AS and sampled child
process-tree RSS limit 4 GiB, private logical disk cap 3 GiB,
workspace free-space floor 2 GiB, preflight >=5 GiB free, overall
900s deadline, glibc MALLOC_ARENA_MAX=2, client affinity0–3 and
native4–8. One additional approved, stricter host-protection guard:
the /tmp tmpfs containing anonymous native scratch must retain at
least 2 GiB free. It is separate from the original workspace disk cap.
No scratch relocation or increased allowance. The original guard and
initialization functions are byte-identical to the previous original
harness (Git blob `053048ad7260ecfc40b6546c677a3c8c5937e3b8`,
SHA256 `826e4187bd1b344de62a95dc92ee7c278a32a5c09f6cf2975630b769a7681784`).
The wrapper adds native --timing, exact before/after refusal catalog
hash inventory, separate tmpfs guard and full pinned verifier only
if original initialization succeeds; it never runs the sustained mix.
Initial precheck workspace free5,795,909,632B and tmpfs free5,202,726,912B.

[Executed wrapper](p3-checkpoint-10m-initial-retest-driver.py) SHA256
`c8cc267301e58246e8afb02fc394abe5f677505dcd75e99efa3b8237858a81de`.
Decompress the [exact prior harness](p3-checkpoint-10m-initial-retest-original-harness.py.gz)
as `original_sustained_grid_pilot.py` beside it to inspect/reproduce the
exact executed harness. Its source/native hash pins are deliberately
specific to the qualified build; future independent builds must record
their own exact provenance, not silently change the resource contract.
This is a retrospective guarded test driver, not a default CI benchmark.

## Actual result

| Phase | Previous 10M baseline | Single retest |
|---|---:|---:|
| Generated rows/source bytes | 10,000,000 / 630,000,000 | identical |
| Compact LOAD (seconds) | 54.265 | 102.005 |
| Small mirror update (seconds) | 23.904 | 30.193 |
| Initial bounded checkpoint wall (seconds) | 135.097 | 120.215 |
| Initial checkpoint outcome | typed deadline refusal | typed deadline refusal |
| Full exact export/verify | not reached | not reached |
| Sustained write mix | not reached | intentionally never run |

The retest returned native exit1 at 120.214963s with exact diagnostic
`checkpoint timed out before publication`; outer timeout did not fire.
Before checkpoint the bounded driver hashed all eight private catalog
files. On refusal all file sizes and SHA256 digests, HEAD bytes and
component names matched the pre-checkpoint inventory exactly (no changed,
added or removed files). Cleanup removed the whole disposable fixture.
No resource guard triggered. Sampled peak child process-tree RSS
1,899,814,912B (previous1,956,786,176B), private logical disk peak
1,345,321,590B (previous1,345,631,232B), minimum workspace free
4,449,492,992B, minimum tmpfs free3,780,202,496B. The stricter tmpfs
floor never stopped the run.

The observed refusal returned about 0.215 seconds after the 120s
configured deadline rather than the previous 15.097-second overrun.
This is an observed deadline/cleanup result, not a hard deadline
guarantee or a completed-checkpoint speedup. LOAD wall time changed
substantially across runs despite identical input, so do not treat the
two failed checkpoint walls as a matched throughput benchmark.
The failed native command produced no completed native phase summary;
we cannot attribute this 10M deadline to a particular internal phase
from this test. The independent earlier 200K/1M [ascending replay
measurements](p3-checkpoint-ascending.md) remain valid only for those
measured fixtures; the 10M case can spill and has not qualified.
No further 10M retry under this task.

[Raw retest evidence](p3-checkpoint-10m-initial-retest-raw.jsonl.gz)
SHA256 before compression
`b21e8c4b8f2a8a0c5feb0501fd1ec71316729563168b795a6e514c65c882c973`;
[driver failure exit1](p3-checkpoint-10m-initial-retest-driver.log.gz).
The earlier failure evidence remains [separate and unchanged](p3-sustained-grid-10m-initial-timeout.jsonl.gz).
