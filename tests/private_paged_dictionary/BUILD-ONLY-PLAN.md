# S4 private, independent COW paged lexical directory

Status: **private source prototype + static/syntax verification only**. No
public branch, CI, native product or performance run. Do not combine this
prototype with S1 bucket sharing, S2 monolithic dictionary COW, S3 derived
copy removal, posting delta, or M1 retention changes.

## Exact scope

Base `c659ad79740804313959d580304361ee31010796`, tree
`e5b4f93474c3ae36ff1c90fa969428acd4b6fa9a`, 1488 verified leaves.
`candidate-manifest.json` pins each byte, Git blob and mode plus complete
candidate tree; 1489 leaves, exactly 4 changed paths (graph.hpp, storage.cpp,
snapshot.cpp, new paged_memory_dictionary.hpp under src/storage).
`paged-dictionary.patch` and test-only `tests-private/friend-overlay.patch`
apply checks against their corresponding exact trees passed.

Default macro absent/OFF. Same source is the control and candidate;
`TRIPLEBIT_EXPERIMENTAL_PAGED_MEMORY_DICTIONARY=1` must be applied uniformly
to every translation unit in the candidate build, never mix private Graph
layouts at link time. Public Store representation, APIs and snapshot/WAL
format are not changed. Off path retains the vector and hash map, with
mechanically equivalent inline dictionary accessors for snapshot serialization
and verification. No observed off-path binary/timing equivalence yet.

## Ownership and intended work reduction

Only the private MemorySession DATA staging path converts a directory, after
the ordinary Graph copy. First conversion of a populated inline graph costs
the old deep copy plus building pages and shards. That conversion is not an
optimization result and must be measured separately. A no-op returns the
actual original Store and does not retain the privately converted directory.

A converted immutable Store has a shared root directory. Subsequent stages
copy the shared root pointer, not the whole term vector/map. Existing lexical
IDs perform lookup only. The first genuinely new lexical key in a private
stage copies the directory spine (vector of page pointers and 64 shard
pointers) once. Only an affected append page (maximum 128 terms) and affected
lexical hash shard detach if shared. Full pages are not copied when a new page
is allocated. More additions to a private page or shard reuse that allocation.
This is not O(1) for novelty: the pointer spine is O(number of pages), a shard
copy is O(terms in that shard), and adversarial hash skew can concentrate many
terms in one shard. No theoretical bound on speed from those counts.

Importantly, MemorySession retains its source Store throughout staging.
Every alias to an old generation's page/shard therefore remains shared
during a writer's private stage; a count of one on the private allocation is
not used as a standalone shared_ptr concurrency primitive. No weak-pointer
exposure and no public mutable page references. Existing readers are immutable.
Use_count is C++20-standard; unique() is deliberately not used. Term
lookup and enumeration preserve ID order and lexical identity; ID 0 remains
unbound. Both maps and pages maintain matched key/ID/value; injected throw
after map insert rolls back that insert.

Cancellation from first conversion is checked every 128 terms and at exit;
old published state remains untouched. Any actual stage parse/alloc/cancel
failure unwinds before MemoryGenerationOwner publication. Graph generation,
reader count, query/input and retained-generation caps are absolutely unchanged.

Durable loaded/built graphs remain inline. Serialization uses read-only ID
accessors. Rare mutable inline-only paths (blank translation / noncanonical
normalization) materialize the paged directory first; this is intentionally a
full copy on those paths. MemorySession still rejects disk/visible-blanks/
unsupported writes. S4 does **not** eliminate copies of buckets, postings,
statistics or rebuild work, and does not create independent multiwriter
concurrency. No default activation proposal before performance qualification.

## Private fixture checks (prepared, not executed)

- `tests-private/paged_dictionary.cpp` with exact friend overlay (3 headers;
  test-only deterministic bad_alloc hook after lexical index insert).
- Both OFF/ON same fixture syntax, product storage.cpp/snapshot.cpp syntax,
  C++20 GCC only. Need full build with Clang/GCC, real runtime and sanitizers.
- Test modes: structural; write/read/edit/read-edited with bound temporary
  snapshot path. Structural accepts no path or one ignored scratch path.
  Fixture requires exact START, prints READY paged-dict-test-v1, runs checks,
  flushes exact PASS <mode>, waits exact EXIT before returning, so a strict
  hosted sanitizer guard can prove the observer authorized exit before
  exit-time leak helper. No test-only code in product candidate.
- Direct directory: seed 127 entries including unbound sentinel, long term,
  and seeded shards; first new key ID127 detaches old last page / only touched
  shard; ID128 creates new page retaining full page, independently touches a
  different shard; another same private shard/page insertion keeps identities;
  exact prefix ID mapping and stale lexical lookup. Actual map bucket collision
  with two unequal lexical strings in same shard and actual bucket; preflight
  requires no resize. No claim of a full 64-bit hash collision.
- Actual MemorySession: populated inline first conversion and first no-op;
  explicit cancel/fault during conversion; existing-ID next generation shares
  exact directory pointer, novel term increments size by one and detaches
  exactly page and shard; old lexical references, exact old/new RDF,
  materialization and stable IDs, cancel and allocation failure rollback.
- Owner: old pinned reader with a borrowed long string_view stays correct
  while authoritatively committing a new term; retained-generation cap still
  returns Busy with cap2, releases old pin, then next write succeeds.
- Durable bidirectional matrix: OFF write, ON read and edit WAL, OFF read
  edited/checkpoint/backup/restore; reverse direction too. Verify exact RDF,
  initial persisted ID order, receipt and old disk pin. Need actual durable
  canonical literals, blank-node translation and legacy normalization
  regressions through existing product CI, including Mac and sanitizer job.
- Add explicit validation for large lexical literals, arbitrary canonical
  typed literals and invalid/no-op releases if qualification reveals gaps.
  Presence of a test case is not a runtime PASS.

## Required independent CI and performance gates

First obtain explicit owner approval for a separate validation-only branch.
Use exact source commit/tree proof; normal build Linux/macOS, stock sanitizer
and container regression jobs unmodified. Custom candidate builds OFF/ON on
same compiler/flags except exact macro in all TUs (21 core + CLI or fixture);
verify compile database, compiler invocation, actual C++ runtime and core
archive members, reject mixed macro/ABI. Fresh release and Clang ASan/UBSan/
LSan builds. No weakening of current strict bounded-process/exit helper
proof: adapt exact START/READY/PASS/EXIT modes only. Run fixture structural
on both then durable directions, product protocol and cross-version checks.
Only publish private comparison artifacts on exact PASS with all hashes;
not a release. No hosted benchmark.

Local existing-ID, first-conversion, and novelty costs must be **separate**.
Use independently verified exact stock previous main and same-source
macro-OFF/ON artifacts. Control same-source OFF vs stock to catch accessor
or compiler drift; ON vs OFF is the optimization comparison. Use 4k and
65536 triples, both many distinct endpoints and dense graph; one existing-ID
edit vs one genuinely novel lexical edit at equal request lengths, exact
receipt and exact row oracle. Novel cases include page boundary/partial page,
different shard versus colliding same shard, large existing label and tiny
graphs. Runtime-generated shard labels (compiler's exact std::hash) pinned
outside timed interval; no mixing of incomparable work. Measure median/range
initial controlled 8 samples per arm, separately adequate fixed sample for
P95 only after capacity/time guard. Read-only point lookup and broad queries
before/after warm graph, plus normal inline eager/durable adverse controls.
Hash routing adds an extra hash/indirection, novelty can still copy a large
shard, pointer/reference-count overhead and small/tail-page overhead may
regress reads or tiny graphs. Small initial or aggregate RSS deltas do not
isolate per-arm savings. Run one native load slot only, preserve existing
resource/time/positive process proof and no automatic retry/guard relaxation.
No performance claim until real repeatable results. No architecture-wide
claim from a single dictionary container optimization.

## Bound CI payload

This validation branch uses `validation/s4-paged-dictionary-20261229` only.
The source-proof runner requires exact sole parent, full product and friend
tree identities and all fixture/runner bytes. It builds fresh same-source
GCC Release and Clang Debug ASan/UBSan/LSan with an exact global CXX macro in
every configured TU on the ON build, absent in OFF. The only corresponding
literal macro operand accepted on link lines is the exact expected ON
definition and none OFF. All other flags and operands match after only the
verified source/build path normalization. Actual 21-object core archive and
CLI/fixture identities are checked; 5 configured excluded benchmarks never
build. The validated source Mac and generic CI jobs retain their original
OFF mode; they do not claim S4-on execution.

The CI fixture adds real end-to-end page boundary across IDs 127 and 128,
exact outgoing/incoming old/new graph checks, actual directory/shard identities,
and the existing direct bucket collision, rollback and M1 old borrowed
string_view/retention tests. The strict observer EXIT handshake is unchanged
except for the fixture mode/marker names. Two structural modes plus two-way
five durable modes per direction (write, read, edit WAL/checkpoint/backup/restore,
read-edited both binaries). Product OFF/ON standalone memory protocol and
managed durable two-way CLI checks also run. No source modification post-build.

No hosted benchmark. Existing 1500-second overall qualification cap,
420-second build cap, 2 build threads, 120-second friend guard with 1 GiB
aggregate RSS and CPU/owned-child proof, 125-second guard command cap, 27-minute
step, and 16 MiB per ELF artifact caps remain. Failed guard evidence remains
HOLD. Only exact successful custom qualification writes two comparison ELF
files plus manifest/checksums (artifact retention one day); no release.
