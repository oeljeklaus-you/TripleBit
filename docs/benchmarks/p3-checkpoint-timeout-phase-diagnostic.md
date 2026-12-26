# Bounded checkpoint deadline: advisory partial phase diagnosis

The single same-fixture [10M initial retest](p3-checkpoint-10m-initial-retest.md)
still timed out before publication. The native command previously returned
no completed phase object on an exception: graph-open timing only assigned
after open/replay returns, encode and sync only after complete private
stage, the result held in the throwing function never returned. Existing
progress stops at whole-graph boundaries. As a result, **we do not know
where the previous 10M deadline was spent**. Earlier 1M measured replay
dominance does not establish a 10M bottleneck, especially where bounded
changes spill into external sort passes. This change improves observability,
not completed-checkpoint performance.

## Narrow opt-in contract

`dataset-checkpoint --timing --timeout-ms N` on the typed prepublication
deadline refusal may emit a single advisory bounded stderr JSON object
with event `checkpoint_timeout_phase`, last entered stage, partial wall
time and phase walls, attempts, fully staged graph count, replay operations
that reached successful overlay application, examined/effective changes
and spill graph count. These counters are cumulative across attempts,
including discarded private work. The last phase can include exception
unwinding and cleanup; phase walls are neither CPU times nor evidence
that a stage finished. No graph identities, paths, principals, terms or
data are printed. Fixed small thread-local pointer to caller-owned
diagnostic scope, no public API change, no per-record clock, no durable
format/CRC/validation/locking/deadline change. The normal success stdout
JSON schema, explicit progress, un-timed deadline errors, non-deadline
failures and authoritative exit codes are unchanged. The extra advisory
line may be dropped if the diagnostic sink is full/closed.

## Exact candidate evidence

Base public `c2b380d5e8daf6f308ae814b3a645010e6c3921e` includes the
earlier adverse 10M evidence and same exact product as OR+path+checkpoint
716a14e. Qualified source `da2fde5b2b167844fe17108be489a77e1517b9d8`, tree
`bba880ff9a29da0cbc1177e5710de6811c1bbe35`. Exact verified previous
native SHA256
`7b9dc8404b6adf075fd072cd3a95b403f1c3e470e48bf7cb15f1bb460a30823b`.
Candidate reuses 27 exact unchanged objects and dependencies from that
full qualified build, recompiles snapshot.cpp, CLI main.cpp and
managed_recovery_rounds.cpp with unchanged Make flags. Original candidate
compile failed due an unterminated diagnostic-output string literal;
fixed only that literal, preserved [failed compile](p3-checkpoint-timeout-phase-first-compile-failed.log.gz).
Final native CLI SHA256
`814be0e50ce6be63bbfb391e825fc7f205b18cb892eeaef575a0046e6b5db8f3`,
recovery test SHA256
`d704ced6edb34bbff7c8249c5cf9ab19856e46a98552b94ed7864f342c576120`,
snapshot object `0d272eaa6224082a3d6ff194b2ce21874ef9ba7c4b74f2dcedc549e4c77cfe9a`,
CLI object `a9468b87c96c865f7f47d29aa41afa2b6d0157d854560120cb292253285091bd`.
[Complete native Make all/test exit0](p3-checkpoint-timeout-phase-native.log.gz).

Deterministic cooperative stop hooks request cancellation at first WAL
refill (trace phase graph_open_replay, no completed replay operation),
and first bounded matrix output chunk (trace phase matrix_merge, exact
one replay/effective row, no staged graph). All private fixture catalog
files remain byte-identical; HEAD, old pinned RDF and recovery/retry
semantics are retained. This tests real cancellation paths independent
of host wall-clock variability.

[Focused actual CLI scope test exit0](p3-checkpoint-timeout-phase-cli-scoped.log.gz)
holds a real directory writer lock, verifies authoritative timed failure,
empty stdout, known phase accounting, unchanged complete catalog and
untimed exact legacy stderr. Successful timed scoped checkpoint returns
the existing stdout schema and emits no additional timeout event.
[Exact prior native baseline negative exit1](p3-checkpoint-timeout-phase-cli-baseline-negative.log.gz)
reaches the same forced timeout but fails the new diagnostic assertion;
it is not an I/O/data-integrity failure.

A second [actual CLI timeout sample](p3-checkpoint-timeout-phase-cli-actual-diagnostic.log.gz)
captures observed JSON with `phase=writer_wait`, partial wall
252,147,386ns, writer wait251,106,883ns, exactly one staged graph and one
applied replay/examined/effective change, zero spilling. Actual exit1,
empty stdout, all catalog component hashes unchanged. This deliberately
held-lock fixture identifies its phase, not a performance claim.
An actual corrupted WAL with timing+deadline flags returned existing
checksum mismatch, exit1, empty stdout, no timeout diagnostic and
unchanged damaged catalog bytes
([non-deadline negative control](p3-checkpoint-timeout-phase-cli-nondeadline-failure.log.gz)).

No new 10M run or larger capacity qualification. A separately guarded
small spill-phase diagnostic, if later performed, will report only its
own actual scale and not retrospectively attribute the failed 10M wall.
