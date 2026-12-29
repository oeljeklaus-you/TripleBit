# S3 focused fixture and frozen build control, static preparation only

Exact c659 candidate tree 97240de15d38759317b81cbff3d0cd828a55921a,
one changed snapshot.cpp only. Base and candidate MANIFEST pins must pass.
This fixture is independent of S1/S2/delta/wait and docs. No compile or
native execution performed yet. Build and execution separate approvals.

## Product build A/B

Make two independent complete fresh copies of the exact candidate source
(leaves 1488, independently check every Git blob/SHA/size/mode). Both use
one resolved compiler binary/version, matching dependencies/linker/build
flags and empty build trees; no ccache, incremental reuse, source fetch or
donor objects. Append to test-only build metadata (only in a staging copy
and recorded as a separate build-system overlay, never the product patch):

    # B only (A has no definition):
    set_source_files_properties(src/storage/snapshot.cpp PROPERTIES
      COMPILE_DEFINITIONS "TRIPLEBIT_EXPERIMENTAL_MEMORY_EDIT_COPY=1")

Conditional references exist only in this TU. Macro does not alter shared
headers/class layout, function signature or public API; product CLI and all
other 20 core TUs compile under identical macros/flags in independent builds.
Rebuild all 21 anyway to ensure exact compiled provenance. B is private;
A uses original stock stage branch from otherwise identical candidate source.
CMake BUILD_TESTING=OFF, TRIPLEBIT_INSTALL_MEMORY_EXPLORER=OFF, CMAKE_EXPORT_COMPILE_COMMANDS=ON,
CMAKE_BUILD_TYPE=Release, same CMAKE_CXX_COMPILER absolute path and
CMAKE_CXX_FLAGS; explicit empty CMAKE_CXX_COMPILER_LAUNCHER. Run the
verify_compile_abi.py static check against actual compile DB before build,
require exact configured file list (27 product, 28 friend including five EXCLUDE_FROM_ALL benchmark sources; actual build is 21 core + CLI / fixture only), no response files, single compiler invocation and resolved hash, macro only
snapshot.cpp on B, no undefine or duplicate/other mode definition. Compare A/B
compile/link/archive normalization allowing only build/source paths and
expected single macro. Build target triplebit parallel1; preserve exact
compiler and link commands, binary/checksum proof, all dependency hashes. Preserve g++/clang++ invocation basename instead of canonicalizing symlinks; verify actual __cplusplus and dry driver C++ runtime linker flag, CMake cache/compile DB/link argv. Do not pass extra runtime flags to repair a wrong compiler driver.
No native product test/benchmark during build. Failure HOLD/no retry.

## Independent fixture builds

Separate two source directories pinned to same candidate, apply exact
friend-fault-overlay.patch (checked with git apply --check), add
tests-private/edit_copy.cpp and friend-target.cmake only in test copies.
Add matching macro to snapshot.cpp and B fixture source (so test knows expected
clone path); A neither; full rebuild all core + CLI + fixture under exact
consistent compiler flags. Friend declarations consistent all TUs, never
escaped into product binary. Use ASan+UBSan+LSan in a separately approved
build and resource guard; do not presume sanitizer can fit original M0 AS.
Require actual trace and process ownership. verify_compile_abi.py --friend
requires both marked files for B and neither A. All test hook state is
thread_local and local to fixture process. It records actual clone state,
after actual edit and after actual rebuild. Throws injected bad_alloc at
each checkpoint for private-discard rollback; not a real allocator OOM test.
Requests cancellation after changed edit and after rebuild; existing stop
check must reject before publication. No timing from instrumented code.

Fixture structural mode: fresh graph with analyzed stats, row oracle for
RDF and every decoded SO/OS bucket, exact bytes/restarts/index segments
against rebuilt stock encode of independent sorted pairs, actual compressed
and literal postings in BOTH directions; exact encoded posting bytes/entries/
counts/totals against independent degree map and stock seal, independent
decoded iterator+eager metadata, recalculated stats tie rules, exact full
query bag, join, typed count, point hit/miss. An isolated 7169-row Store::build control activates exactly eight SO/OS blocks and two index entries for each direction, independently checks full bytes, chunk-range and point hit/miss without changing parser staging budget. A separate four-triple directional oracle verifies endpoint-only outgoing/incoming results, removed predicate, old view and new view, true duplicate/missing no-op, delete-then-reinsert one revision, then actual 2-delete/1-insert revision. Stable dictionary bijection,
duplicate/absent/canonical no-op exact same Graph/stats, positive net-zero
receipt and new graph, new predicate/term insert delete and orphan IDs,
actual old stats untouched, disk/dataset-blanks and unsupported named/WHERE
reject pre-clone. M1 small seed within original 4MiB workspace, no-op and
positive net-zero revisions, deterministic rollback version unchanged,
active pinned old callback long lexical view with concurrent new publish and
stale expected revision refusal. Existing broader suite and legacy/blank
isomorphism tests remain required separately. No actual runtime claim.

Durable fixture command modes (all fresh synthetic owned dirs):
A seed -> B read-seed -> B wal -> A checkpoint-backup -> B read-restored;
B seed -> A read-seed -> A wal -> B checkpoint-backup -> A read-restored.
Each exact full bag/typed counts/eager/disk queries, WAL actual 1 delete/2 insert,
old disk pin unchanged, stale pending edit refused exact conflict, checkpoint
/backup/restore/restart; original data and expected rows independent of stage.
These friend fixture binary results are structural checks only, not product
qualification. Repeat independent cross-version durable smoke and unchanged
normal regression suites from untouched A/B product binaries before promotion.

No unbounded workload or partial benchmark. Future positive preexec PID/AS/RSS,
original 180s/12s/5s and scratch/free/quiet guards; build/sanitizer separately
bounded. Exact same-source 4096/65536 high/low endpoint fixtures only after
semantic PASS; no P95 n8, no claim of old generation destructor improvement.
