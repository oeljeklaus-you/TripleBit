# Checked ascending overlay append in initial full bounded checkpoints

The earlier synthetic 10M initial full checkpoint failed its 120-second
native deadline, returning typed refusal before publication. The
[large canonical buffered input change](p3-checkpoint-grid-phase-diagnostic.md)
modestly improved the 1M bounded initial checkpoint; it did not resolve 10M.
This follow-up isolates a different measured replay cost. No 10M retry,
expanded memory allowance, new persistent format, general write throughput,
or production SLA claim.

## Private diagnosis, exact source ae490495

Use the same constructed grid with 1,000 objects per subject, 200 or 1,000
subjects and the same small default/named mirror tail. Exact baseline
binary SHA256 `944aa94367e671f254831d092d806972fa4b3a8e7147cc8a3bb7a0f5b4ceab29`.
Private instrumented binary
`2e6373db078fee47025fcd5f62715d84fa1849bb6f1f12a0d269de88d5646177`.
The reproducible [private instrumentation patch](p3-checkpoint-ascending-private-profile.patch.gz)
is not product code (decompress before applying to exact source); the first compile had an ordinary diagnostic-local
variable name collision, fixed before any measurements
([failed compile](p3-checkpoint-ascending-compile-first-failed.log.gz),
[successful compile](p3-checkpoint-ascending-compile.log.gz)).
[Private driver](p3-checkpoint-ascending-private-driver.py): pass the same
baseline executable in the first and second positional arguments and the
diagnostic binary in the third. The output mode `candidate` is the second
baseline repetition, not a product candidate. Run on an otherwise quiet
host, CPU affinity 4–8, MALLOC_ARENA_MAX=2, 4 GiB AS / sampled process-tree
RSS guard, 2 GiB logical private disk guard and free-space headroom,
64 MiB graph workspace, 120s native checkpoint deadline.

Both scales complete original baseline, instrumented and repeated baseline,
all six sorted exact RDF exports, full verifier, original catalog
byte inventory unchanged. Per-row nested timers sample every 127th
row; extrapolate sampled subphase arithmetic means by row count only
as diagnostic estimates. Counts, actual whole replay and refill timers
are exact process observations. Nested timers and instrumentation overhead
are not independently additive or a speedup measurement.

| Scale | Total baseline / diagnostic / baseline (s) | Replay baseline / diagnostic / baseline (s) |
|---|---:|---:|
|200k|1.769 / 2.254 / 1.422|1.472 / 2.007 / 1.226|
|1M|8.768 / 6.793 / 8.126|7.141 / 5.730 / 6.277|

| Scale | overlay rows | strict increasing physical-ID prefix | tree reads / writes / splits | approx. sampled overlay time | approx. sampled local dictionary lookup time | actual refill incl. CRC |
|---|---:|---:|---:|---:|---:|---:|
|200k|200,001|200,001|883,138 / 242,653 / 14,217|0.871s|0.344s|0.073s|
|1M|1,000,001|1,000,001|4,940,025 / 1,213,314 / 71,104|3.056s|1.157s|0.177s|

At 1M the overlay subphase is the largest sampled contributor, estimating
53% of diagnostic replay; 4.94 scratch tree-page reads per operation.
There are 2,004 new terms, 1,005,174 successful local dictionary probes,
1,992,825 term cache hits; existing base is initially empty. Actual
refill timer includes reading and CRC calculation, not just the checksum.
There is no evidence here to weaken CRC or to expand dictionary storage.
Earlier general writer page-cache and dictionary rehash experiments did
not yield reliable gains; this proposal is a private strictly ascending
prefix, not either of those general caches.
[200k raw](p3-checkpoint-ascending-diagnostic-200.jsonl.gz),
[1M raw](p3-checkpoint-ascending-diagnostic-1000.jsonl.gz).

## Product candidate and safety

Only full bounded checkpoint replay, with an initially empty *overlay*,
may use a fixed <=64B replay-local hint. A canonical physical insert batch
>=8 MiB is the conservative scope selection for the measured 12.6MB and
63MB grids, not a demonstrated universal crossover. Existing parser
selection (the separate 16MiB threshold), lexical canonicalization,
every WAL frame/CRC/generation/sequence/limit check, overlay budget
charging, change tags, counts/estimates and checkpoint validation remain.
A strictly increasing physical triple key and unique overlay ownership
are verified; the anonymous scratch page is read again, requiring valid
count/leaf/link bounds, actual rightmost leaf, exact prior maximum and
a nonfull leaf before appending and using the normal checked pwrite.
No dirty cache or skipped durable write. On full leaf or unusable hint,
normal tree traversal/splitting records its actual rightmost leaf only
after a new maximum was successfully inserted. Unexpected prior value,
delete, reversal, shared tree, or unselected batch disables the hint.
No unbounded dynamic cache, schema or format change. This is not a
general sorted LOAD assumption: every physical ID key is checked.

Complete native Make gate passed on exact base ae490495 + candidate
(native CLI SHA256 `6d367327a7ef613c8046c711b41536d9007c6dfcb3c00db3dd1098c8ae8cd91c`).
Deterministic exact sorted scans/point reads and prior tags across
leaf/internal splits, invalid hint leaf ID, reversed/duplicate/delete,
copy-on-write old reader; existing large canonical recovery old/new pins,
checkpoint cancellation, corrupted persistent index/CRC and full native
regression passed. Actual 19,227,903B canonical batch plus small tail
with 8,199 distinct exact RDF rows, paired baseline and candidate,
including valid-CRC reordered body with repeated first subject moved
to end (true nonmonotonic physical ID after spill); seven fail-closed
controls include duplicate effective operation with valid CRC, CRC
damage, valid-CRC malformed body, wrong generation/sequence/length and
managed legacy header. All refused with identical diagnostics and
unchanged damaged catalog bytes.
[Native gate](p3-checkpoint-ascending-candidate-native.log.gz),
[actual CLI gate](p3-checkpoint-ascending-wal-fixture.log).

## Exact matched checkpoint performance

Use existing `tests/benchmark_checkpoint_grid_abba.py`, same host,
guards, baseline and candidate as above. ABBA four arms per scale
with identical immutable original input. All 12 arm results independently
sorted full RDF matched, actual verifier passed, originals unchanged.
Two observations per arm are not P50/P95 statistics; do not extrapolate
to arbitrary data, sustained workloads or 10M.

| Scale | Pair | Total base→candidate (s) | Replay base→candidate (s) |
|---|---|---:|---:|
|1k fallback|A|0.1304→0.0614 (−52.9%)|0.0687→0.0258 (−62.4%)|
|1k fallback|B|0.0204→0.0851 (+318.3%)|0.0084→0.0389 (+363.8%)|
|200k selected|A|1.979→1.581 (−20.1%)|1.653→1.215 (−26.5%)|
|200k selected|B|1.850→1.547 (−16.4%)|1.619→1.187 (−26.7%)|
|1M selected|A|9.633→6.079 (−36.9%)|7.475→4.665 (−37.6%)|
|1M selected|B|10.404→5.909 (−43.2%)|8.857→4.693 (−47.0%)|

Both large scales show repeated directional improvements. The untouched
1k tiny control has substantial relative variation on sub-0.14s absolute
operations, not a stable speedup/regression. Encoding at 200k worsened
in both pairs (0.324→0.363s and 0.226→0.359s); the optimization concerns
replay only. At 1M checkpoint peak sampled RSS was 37,900,288→37,998,592B
and 37,883,904→38,072,320B. No measurable material resident saving is
claimed. Maximum sampled entire fixture RSS 190,910,464B, logical
private disk peak 381,666,959B, minimum filesystem free 4,821,032,960B.
No guard hit, no matched 10M claim.
[1k raw](p3-checkpoint-ascending-abba-1.jsonl.gz),
[200k raw](p3-checkpoint-ascending-abba-200.jsonl.gz),
[1M raw](p3-checkpoint-ascending-abba-1000.jsonl.gz).

## Integration on timestamp-corrected main

Own candidate `c11c8b0f439de260100f77b4b9ae2cd0a8ef7e17` integrated
onto exact `062deb56641e9e343e565572513589b536e7f413`; product-qualified
tip `e9e8a054ae708f01567798d97d20111f831e1d55`,
tree `b6556c9656df357fb7a469fac415f90b4656147b`.
Complete integrated Make all/test exit 0. Existing 28 object source/
dependency bytes unchanged from own full qualification; exact timestamp
SHACL object `7fe1eb352e49f4d64a626b1660c5b95fec946c878bc480ef086a6624abdaecae`
reused only after byte-for-byte source, declared header and Makefile/flag
verification. Combined engine test TU recompiled. Integrated native CLI
SHA256 `396ddb700a8e4af37fcd1b26b7025c8da3d5f2e4828651379a8656afbcc49812`;
combined engine test
`9fba22d91c32d703ad09a56a73b1a98e1c776eb6de402e5e1b32f8f69eab4849`.
Matched exact timestamp baseline native
`a7983127e482a134532e639dbeddd4dc8dce6e17ec301230c2a16f7d72485946`
versus integrated actual canonical fixture exit 0: 19,227,907B batch,
8,199 exact rows in both normal/reordered tests; seven refusal controls
with unchanged catalog bytes. No additional timing after integration.
[Integrated full native log](p3-checkpoint-ascending-integrated-native.log.gz),
[integrated actual fixture](p3-checkpoint-ascending-integrated-wal-fixture.log).
