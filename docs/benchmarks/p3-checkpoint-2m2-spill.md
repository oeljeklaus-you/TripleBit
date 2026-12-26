# Guarded 2.2M initial checkpoint spill phase diagnosis

After the earlier [10M initial deadline refusal](p3-checkpoint-10m-initial-retest.md)
and the scoped [timeout phase diagnostic](p3-checkpoint-timeout-phase-diagnostic.md),
perform one smaller same-shape diagnostic deliberately beyond the
two-vector in-memory change-sort threshold at the original 64 MiB
workspace. This tests actual spill, not a retry of 10M and not a
matched performance comparison.

## Exact source, fixture and guard

Public product `3df1a4a43427be919e728f2ac0a9a00983f18855` tree
`9b96cacb5c8ab23846612cdb16cfabf3932af211`, equal to qualified local
`f273f7c9855aed44d526b0cb22fdf0b6f8ea9a85`; actual native CLI SHA256
`814be0e50ce6be63bbfb391e825fc7f205b18cb892eeaef575a0046e6b5db8f3`.
A [private small helper](p3-checkpoint-2m2-spill-private-helper.cpp) links
the exact already-qualified core native objects, invokes
DatasetStore::checkpoint_interruptible with 64 MiB graph workspace,
EnsureProgress and native 120,000ms cancellation in the same manner as
the CLI, and retains the internal phase trace on success. Helper source
SHA256 `c4bd6ee5ddb97552e1b63fce7812a8717845408ca20a97f84cfc3052160ece8d`,
binary `5f810b775d79eb7ee8f2f5cb7232ffb006bd9d0b51b86063be4bff9681912787`;
[build log](p3-checkpoint-2m2-spill-helper-build.log.gz) exit0,
[one-triple exact smoke](p3-checkpoint-2m2-spill-helper-smoke.log.gz) exit0
(not a timing sample). This is not an additional public command or
change in normal CLI success stdout.

The [single-run wrapper](p3-checkpoint-2m2-spill-driver.py) SHA256
`373d5646beb37fdf916bab51ff5efbf5e37ced43456d3eb6a7af16c2a703f931`
imports unchanged [original guarded harness](p3-checkpoint-10m-initial-retest-original-harness.py.gz)
and [initial-only driver](p3-checkpoint-10m-initial-retest-driver.py)
from the adjacent private helper directory. For reproduction use the
same source/object flags, place those two files in a sibling directory
named `tb-10m-initial-gate` as original_sustained_grid_pilot.py and
initial_gate.py (the wrapper verifies their exact hashes), build the
private helper and specify exact qualified/public source and both binary
hashes. These are optional diagnostic scripts, not default CI benchmarks.

Fixture: 2,200 subjects × 1,000 objects with same fixed-width generated
IRI shape, local LOAD and small default/named mirror marker. Generated
2,200,000 rows, 138,600,000B SHA256
`0df7fdc4ed51d600f96042a3b51bf2eb63fa77ebd2223fad1bc6656e9e9db27e`.
Original graph64MiB, native120s/outer140s checkpoint deadlines, setup
4GiB AS and sampled child-tree RSS, 3GiB logical disk cap and 2GiB
workspace headroom (preflight>=5GiB), previously approved separate
/tmp tmpfs free floor2GiB, 900s overall, MALLOC_ARENA_MAX=2/client0–3
/native4–8, exclusive quiet host. Actual precheck workspace5,494,362,112B,
tmpfs5,202,726,912B. No cap change, no sustained workload, no repeated
attempt.

## Actual phases: one successful observation

LOAD exit0 10.948s, mirror update4.084s. Native checkpoint14.378759s,
outer helper wall14.394185s; one graph compacted and one graph actually
spilled, 2,200,001 effective replay operations, examined changes and
effective changes. No deferred result. The trace is coarse wall time
(including overhead and final unwind), not CPU time. The four sort
passes consume the largest aggregate share in this specific spill fixture.

| Native/diagnostic phase | Seconds |
|---|---:|
| open + replay WAL | 6.113 |
| bounded snapshot encode, native aggregate | 8.212 |
| effective change collection | 0.912 |
| subject/object (SO) sort | 1.430 |
| object/subject (OS) sort | 1.442 |
| outgoing sort | 2.099 |
| incoming sort | 1.999 |
| matrix merge | 0.147 |
| lexical index | 0.082 |
| actual snapshot sync | 0.029 |
| **four spill sorts combined (inside encode)** | **6.970** |

Four sorts ~48.5% of total trace wall and ~84.9% of encode; replay
~42.5% of total. Other phases and complete integer-nanosecond observations
are in raw evidence. This suggests investigating redundant order changes
and scratch sort work *on this measured spill path*. It does not establish
the cause or exact phase breakdown of the failed 10M case, nor does one
observation establish P50/P95 or a speedup.

Catalog published new version, sorted full RDF export matched independent
model exactly: 2,200,002 rows SHA256
`2434165a5367472946558ea4aa8152cab2fe24fd93fc4b083c6c960900c2825c`.
Actual full pinned dataset verifier returned verified, two graphs. No
resource guard fired: sampled aggregate child RSS peak439,410,688B
(setup LOAD), logical disk peak599,297,287B, workspace minimum free
4,894,482,432B, tmpfs minimum free4,900,679,680B. Synthetic catalog and
fixture removed. No further attempt or sustained mix performed.
[Raw full exact evidence](p3-checkpoint-2m2-spill-raw.jsonl.gz) SHA256
before compression `b7550379533ba259a7e828a5a38da1899a2c598920539e64ec13396ad6e5914f`;
[driver exit0](p3-checkpoint-2m2-spill-driver.log.gz).
