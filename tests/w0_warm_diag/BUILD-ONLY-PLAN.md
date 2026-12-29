# W0 warm-up-only OOM attribution (private, Linux)

Status: exact source and static verification only. No build, artifact, CI,
native run, public ref, performance result or allocator intervention.

## Confirmed source and failure

The actual comparison ELF was built from ac9dbb4140525bbd7e50972cd3349577878e1458
(tree 1163600d5b005c2ade9a73f59a64c28fc970f78d, 1494 leaves)
with the original W0 product commit 1d730b1a5c44a2802ef7362557faf750bbd68248
on c659ad79740804313959d580304361ee31010796. The pinned writer.cpp
(blob 465a6c2d4058c2e1f36e368e593f4c2d013b976b,
SHA be957b8d577314e1dcb7da2dce019b86425f1bff47515bd393a1ebb3cf154a65)
seeds all four independent 8192-triple lanes, checks exact bags, then launches
N std::jthreads and performs 16 warm updates per lane at gate phase 1.
Main opens gate phase 2 only after all warm loops and bags succeed; only
phase 2 changes the issued/returned/valid counters and active spans.
Worker catch(std::bad_alloc) reports ERROR <worker> OOM; main setup failure
reports ERROR 4 SETUP. N=4 maps worker w to exactly lane w. Thus raw
ACCOUNT 4 1024 0 0 0 0 / ERROR 0 OOM / ERROR 2 OOM proves workers 0 and 2
threw bad_alloc before measured work (during warm path); which warm
operation/substage failed remains unknown. No timed result for N4.
Peak aggregate RSS 126468096 bytes for whole A1+B1 run includes parent
and both sequential arms; AS soft limit 256 MiB; not a physical RAM
exhaustion proof. N1/N2 ABBA arms all accepted 1024 and validated exact
final state. Logical limits did not emit BUSY; W0 is fixed independent
graphs, not named-graph or same-logical-graph multiwriter.

An address-space budget covers reserved virtual maps as well as committed
resident bytes. Four std::jthreads can reserve stacks and allocator heaps;
glibc anonymous no-access regions may be large, but no original VmSize,
VmPeak, maps, stack-size or failing allocation category was captured.
The original M1 MemorySession::stage copies a whole Graph including
dictionary, IDs, buckets, derived postings/statistics, then applies and
rebuilds. Four overlapping private stages can increase temporary memory.
These possibilities coexist; no root-cause claim from the OOM label alone.

## Diagnostic source

Five changed paths in payload/ all independently hash-pinned by
manifest.json. Exact parent reconstructed from the W0 product tree and
six pinned ac9 benchmark-related paths, then checked against actual tree.
Diagnostic source tree f08b4b96890c1f7829bb1e5f99881559cdb0ccb4
(1496 leaves, BEFORE adding any new CI workflow/proof files).
Regular builds keep TRIPLEBIT_W0_WARM_DIAGNOSTIC OFF. Removing only the
six opt-in macro guards from each modified product file recovers exact
original source bytes (owner header and both old/S3 snapshot source).
No product API, quota or default path changes; original writer unchanged.

The new private diagnostic target retains all fixture requests including
timed request strings, exact original seed sequence and per-lane bag
validation, four fixed lanes and original logical limits. Starts the same
N std::jthreads and only 16 warm edits per lane. No phase-2/timed loop.
Requires current RLIMIT_AS exactly 256 MiB soft / 1 GiB hard before doing work.
Uses fixed-size status buffer; maps parsing up to 2 MiB / 4096 lines with
fixed-size read/line buffers, never emits addresses, paths, or graph data.
Main phases: seeded, ready (all active workers waiting), warm_or_failed
(advisory, concurrent unwind may be in progress), quiesced (workers wait
before return), joined. Status values KiB, maps byte counts. Anonymous
no-access/rw categories are aggregate inode-zero regions, not a definitive
allocator classification. Stack span is the mapping containing a known
live worker local marker, not guaranteed full pthread stack configuration
or guard reservation; joined mapping may remain cached. No stack address
is emitted. Stage marker identifies last *entered* substep, not exact
allocation call. The first update on each worker has fixed per-stage
VmSize/VmPeak/RSS samples; later warm operations mark without per-stage
sampling. Failure sample after unwind is advisory; VmPeak remains process
high-water virtual memory, may miss an unsuccessful reservation request.
The diagnostic distinguishes BUSY, STALE, OOM, typed cancellation by
stop+exact message, and other exceptions. No allocator behavior change.
On failure, stop peers immediately, wait and join all workers.
After join, verify actual lane token, exact 16+k revision, exact RDF prefix
for each lane by independent deterministic index/bitset oracle.
Successful warm prefix = 64 commits. A verified failed prefix may end with
WARM_FAILED (exit2) and is evidence of the failure without a passing arm.
If proof cannot complete, including OOM during verification, HOLD (exit3),
never treat as accepted. No retries and no timed request.

Diagnostic sampling can affect thread scheduling, memory map layout, stack
pages and libc internals. It is not a performance artifact or an exact
reproduction of heap layout. No per-row clock; fixed arrays and bounded
raw reads; existing fixture allocation intentionally retained. No direct
pthread_getattr_np or malloc_info in warm path (could create arenas or
take allocator locks); a separate control might inspect them only if
needed. Main sample obtains advisory map/status snapshots, not atomic
allocation traces. No exact mmap failure size is observed. N4 success in
this diagnostic would mean this instrumented warm workload completed,
not the original timed workload fixed.

## Next independent build-only CI (requires appropriate branch scope)

Do not change main, release, or existing benchmark branches. Suggested
validation/w0-warm-attribution-cachetype-20261229 with sole parent ac9dbb4 (pins
above), exact five source changes plus narrowly-scoped private proof and
workflow files; compute and verify final full tree if/when those are
prepared. Current tree hash is SOURCE ONLY without future CI edits.
Linux-only push/ref check, no release and no hosted warm/native workload.
Existing ordinary correctness jobs use option OFF; verify full stock
Linux/Mac and sanitizer/container progress separately; do not claim
macro-on runtime from ordinary CI. Build the private target under existing
420s compiler cap, 2 parallel build slots, 1500s total qualification cap
(or tighter) and existing artifact size bounds. Fresh exact source archive,
verify mode + SHA256 + Git blob of every changed file and full tree; no
working source changes after compile.

Configure CMake Unix Makefiles Release with actual C++ driver path,
BUILD_TESTING=OFF, TRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF,
TRIPLEBIT_W0_CONCURRENT_BENCHMARK=OFF,
TRIPLEBIT_W0_WARM_DIAGNOSTIC=ON,
CMAKE_EXPORT_COMPILE_COMMANDS:BOOL=ON (explicit cache type), no compiler launcher
or other ad hoc flags. Verify the exact Boolean cache entry immediately
after configuration; stop before building if it does not match.
The optional CMake block adds one global compile definition,
TRIPLEBIT_PRIVATE_W0_WARM_DIAG=1, and an EXCLUDE_FROM_ALL diagnostic target.
Check every configured TU has exactly that definition and preserves
baseline common flags (-O3 -DNDEBUG -std=c++20) and include paths; diagnostic
has only extra private src include. Do NOT combine with other experiments.
Build target triplebit_w0_warm_diagnostic and the ordinary CLI in that same isolated diagnostic build solely for actual link comparison; the CLI is never executed or uploaded. Prove exact 21 core archive
object members/order, diagnostic source dependency, exact C++ driver,
same archive at link, no unexpected object, exact link flags, no normal
benchmark or excluded targets built. Option OFF configuration must not
introduce definition or diagnostic target. No native launch on hosted CI.
Upload ELF + manifest + SHA256SUMS only after proof, retention 1 day.
Artifact is a diagnostic build, not release/performance proof.

## Later exclusive diagnostic execution (not authorized/executed by this plan)

Use the exact verified build artifact under existing positive preexec gate:
open/pin descriptor SHA, fexecve and executable inode, owned PID/session/
pgid/pidfd + original RLIMIT_AS 256MiB soft /1GiB hard, 1GiB aggregate RSS,
5GiB workspace /2GiB tmp floors, fixed output cap 32KiB, original deadlines
and owned cleanup. No cap changes. One fresh process each N=1,2,4 under
quiet host, not concurrent and not a benchmark; stop on guard failure.
Adapt verifier to allow native exit2 ONLY with exact WARM_FAILED prefix
protocol and proof1 (not PASS); exit0 must prove 64 exact warm commits
and absence of worker errors. Exit3/HOLD or malformed output is not a
qualified diagnostic success; retain raw evidence and no retry.
verify_diagnostic.py tests these exact positive/failure frames and rejects
bad statuses, references, missing samples, wrong call counts/versions,
unknown output. Model-only checks passed; no native run. Preserve stderr
empty for qualified complete/failed protocol. Observe only at unchanged cap.
Record VmSize/Peak and maps, failure stage/lane/j and partial-prefix checks;
report process-wide virtual vs resident separately, no throughput/P95.

## Separate W0 rebased on S3

S3 b8ddc81585c3192c654962ce5ad6ae70fe18848c source path
snapshot.cpp SHA df6ee82d58f7b410dd7e27cb5c59f9b3487c621ed27c36a91152e63433412b7f
and tests/memory_session.cpp SHA c8e1f365f51cce3f9ab108af3c4cf3bf4e327bef2e8420158c571946b5b6caa8
are exact nonoverlapping changes relative to W0 product paths.
Rebased W0 product-only tree 7e206c9383dc355915aa0c39b08903b0b7cc7591
(1490 leaves); W0 plus original benchmark payload and S3 two paths =
9e480e2255320007cc21818be9d1080cc24220c4 (1494 leaves; source combination,
not separately published). Dedicated diagnostic old-vs-S3 variant swaps
only S3 snapshot and memory_session regression, then same five diagnostic
changes with S3-specific exact snapshot marker placement. Expected source
tree before CI additions 4e1725e137e8e3f97e72b5dac9d3117d7b97a057.
Old and S3 snapshot static syntax pass with same diagnostic macro.
No W0+S3 runtime/CI/merge. Prefer independent branch anchored on exact
already-merged S3 b8dd for any future W0 integration (not moving main).
Verify independent source/tree/test correctness first. S3 avoids copying
old postings/statistics, but copies dictionary, IDs, buckets and later
allocates posting hash capacity then rebuilds; possible peak heap reduction,
not guaranteed N4 fix. Run diagnostic old/source-S3 separately at unchanged
caps to compare memory layout and prefix results. Only later, in separately
approved equal-work benchmark, same N1/2/4, same fixture, same caps, same
compiler optimize flags (NOT diagnostic macro), same final RDF/receipts.
Never compare partial N4 to accepted work or extrapolate from one warm pass.
Any allocator/stack policy experiment must be separate single-variable
control at unchanged cap, not a silent guard relaxation or new default.
