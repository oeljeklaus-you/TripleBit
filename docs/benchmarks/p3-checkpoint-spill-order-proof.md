# Spilled checkpoint sort-order proof: correctness-only, held candidate

The existing [2.2M synthetic spill diagnostic](p3-checkpoint-2m2-spill.md)
observed four spilled sort phases totaling 6.970s out of 14.379s native
checkpoint wall time. That was a single diagnostic, not a comparison. The
following isolated experiment tests whether some of those order changes can
be proven redundant without changing persisted indexes or correctness rules.
**The runtime candidate is held, not merged into main. This report is not a
speedup or 10M capacity claim.**

## Narrow proposal and safeguards

Track strict numeric key order for four permutations (predicate/subject/object,
predicate/object/subject, subject/predicate/object, object/predicate/subject)
on each file-backed effective-change spool. A new record updates the proof
only after a successful scratch append. Equality or inversion permanently
clears the affected bit for that stream. A real external sort can create a
new proof only from its complete, successfully emitted stream and exact
emitted count. No heap allocation: two proofs, temporary replacement proof,
emitted count and selected stream reference are constrained by a static
64-byte bound within the existing disk scratch reserve. Nonspilled vectors
retain their original sort behavior.

A requested spilled sort may be skipped only when the spool has more than
one record and independently proves that exact strict order. Incoming
postings may reuse the independently proven reverse-matrix spool only when
its exact effective-change count matches the original spool. Both spools
originate from the same effective-change stream. All other cases retain the
original sort, including unproven permutations and mixed-order input. Stop
checks precede any skip/replacement; existing checked matrix, posting and
cardinality merges, base verification, checksum, workspace, durability and
publication paths remain in place. The extra per-record comparisons may
outweigh the saved external sorts on some workloads; this is why matched
performance acceptance is still required.

## Actual isolated correctness evidence

Public base `1f9360563291ed99e443cb70e62e2ada85fe180d`, tree
`ff7f436f3e732fdc405fe5e3f2084e9257afd691`.
Qualified baseline CLI SHA256
`74ff88421e4ec36a49b79a9c5556f5f7753f464cfc01265bedd290163f8c6432`.
Held integrated candidate `1e8898759818224bda716148328d8158473070f5`,
tree `b3bed48aba90a04ccf7cd0b59cdf53e6f3468253`, CLI SHA256
`b7bb3ff01f0a3d40296739df98e6b66cb675b6d4281b046610db5df8c861ae9f`.
The source identifier refers to the isolated candidate, not a public release.
27 unchanged objects were checked by object, dependency and exact compile
command hashes. The verified snapshot object was reused after comparing all
of its source/header bytes to the held, corrected source; CLI and recovery
translation units were freshly compiled with the exact Make flags on the
integrated base. All nine native Make-equivalent test invocations completed
with exit 0 on the integrated candidate.

A 200-subject by 200-object, single-predicate grid forced an actual spill at
1 MiB graph workspace. A mixed-predicate control used reversed input, an
existing base, duplicate input, delete/reinsert and net-unchanged changes.
The independent strict-comparator checks include equality, inversion and
untracked permutations. These are observed sort request counts, not
throughput or timing measurements:

| Actual forced-spill fixture | Examined changes | Effective changes | Performed sorts | Proven skips | Reverse spool reuse |
|---|---:|---:|---:|---:|---:|
|Single predicate|40,000|40,000|1|3|1|
|Mixed predicates|40,002|40,000|4|0|0|

The original expected single-predicate counters were not relaxed. The
initial native test exited 1; a test-only printed trace showed 2 performed,
2 skipped, zero reverse reuse. Root cause: incoming postings uses endpoint
index 2 but the newly added reverse reuse condition checked index 1. The
one-line endpoint correction retained the strict count/order guard. The
original 1/3/1 assertion and mixed 4/0/0 control then passed.

Actual native tests independently verify exact full RDF, old and reopened
pinned views, eager/disk results and both endpoint posting indexes. A
controlled cancellation at first matrix output after spilled sorts leaves
all prior catalog bytes and HEAD unchanged, preserves the old reader, and
allows a subsequent successful checkpoint. Paired baseline/candidate actual
CLI tests each verified 40,000 exact rows for both fixture shapes, exact
version-pinned export and full verification. The valid-CRC physical WAL
reversal completed with exact rows in both arms. CRC corruption and a
valid-CRC duplicate-effective change refused before publication, with
identical pre/post damaged catalog bytes. Focused actual compact checkpoint
diagnostic scope/pipe/file tests also passed after integrating the public
compact diagnostic change. The [sanitized actual gate excerpt](p3-checkpoint-spill-order-proof-gates.log)
retains the failed counter observation, exact final counters and exit
statuses. Earlier test fixture compilation and private dependency harness
failures were corrected before qualification; they were not successful
native tests or accepted measurements.

## Performance acceptance blocked, no publication

The planned single paired 2.2M same-source ABBA timing run was **not
launched**: final observed workspace free space 5,221,076,992 bytes was
below the predeclared 5 GiB (5,368,709,120 bytes) launch guard. `/tmp` had
5,202,710,528 bytes free, but satisfying that separate precondition does
not waive the workspace guard. No budget/limit enlargement or second
large control was used. The correctness candidate remains isolated pending
a repeatable matched result including resource measurements, exact RDF
and control/adverse results on a quiet host. No wall-time reduction, P95,
10M completion, or production capability is established by a reduction in
sort counts alone. This documentation changes no runtime or default.
