# Managed bulk TSV export: functional qualification

This is **unreleased source qualification**, not a latency benchmark,
performance promise, public-network serving profile or SDK release. The
[optional local HTTP contract](../http.md#opt-in-managed-disk-bulk-tsv-export)
retains the interactive 16 MiB result limit and existing roles.

## Exact large result

The [synthetic functional fixture](../../tests/bulk_tsv_export.py) creates
24,000 subjects, each with two distinct three-hop witnesses to one payload,
and an OPTIONAL field bound for one subject and unbound otherwise.
The independent oracle checks the literal, optional value and exactly two
occurrences of every subject. Both the explicitly version-pinned managed
CLI and the authenticated managed disk export return exactly **48,000
rows and 37,824,039 bytes (36.07 MiB)**, and their SHA-256 digests agree.
The unmodified interactive API refuses the same result with HTTP 413.

The fixture also verifies:

- single registered default or named graph, empty graph, missing graph
  refusal, parsed scope restrictions in all solution/expression clauses,
  exact old catalog rejection, and a frozen successful response across
  a later change to the selected graph;
- disabled route, incompatible startup options, broad read/operator vs
  write/scoped authorization, exact request/version headers, and verified
  local TLS with version-2 authorization audit;
- original 1 MiB native workspace refusal, optional 1 MiB export cap,
  selected corrupt payload refusal and unrelated corrupt graph isolation;
- an actual hard 1,024-byte file-size limit in an isolated test process
  (507 from real spool writes), injected ENOSPC/EDQUOT (507), and a child
  that writes partial bytes then exits unsuccessfully (500, no result);
- waiting on all four shared admission permits and the separate export
  slot, deliberate concurrent busy refusal, pre-header cancellation and
  child reaping even when the test child ignores SIGTERM, observed peer
  disconnect, deadline refusal, slow incomplete transfer and post-header
  cancellation without a second HTTP response.

A client must verify length and SHA-256. The successful headers certify a
complete server-side spool; a subsequent network failure or cancellation
is not a successful client download.

## Local source and regression provenance

Baseline native source and objects were checked against the qualified
receipt-quota-fence predecessor. Twenty-nine unchanged object dependencies
were reused and only the CLI translation unit was recompiled. Relinking
the unchanged predecessor reproduced SHA-256
`5bcbceb15db40e27d76486eceb917315fc3cd38b8297bf2cb01044a6d350bf28`.
The tested candidate CLI SHA-256 is
`f80371fee895ed8e4c8f51ed97aa7be7ea368e41e1c4d183effade9581d4cb47`;
its native source tree is
`0cd259b0c0e6215345cff194bbcd359b53d3c248`.
Both public command inventories and public help are unchanged. Startup
uses an exact internal native capability probe instead of adding
an internal transport command to the public inventory.

The first focused run observed a generic 500 for an absent scoped graph.
The correction maps the exact native `unknown scoped graph` diagnostic
to 404, without exposing native diagnostics. Two subsequent fixture
failures were not product changes: the hard-file-size test inherited the
already-large redirected parent log, and independent requests raced the
previous response handler's terminal admission release. Diagnostics now
use pipes and fixtures wait on observed cleanup before new independent
requests (without retrying a refusal). The original limits and deliberate
concurrent busy test remain unchanged.

The prior standalone bounded-export regression initially observed
65,753,088 bytes of `wait4` peak RSS, above its existing 32 MiB limit, despite
correct 37,776,016-byte output. The unchanged qualified stock fixture
passed at 27.61 MiB. A separate same-parent, same-snapshot functional
diagnosis produced the same exact bytes and SHA-256
`97d08eeddda66670db4e943adf28648b3e37fcd5a93699d429ef3ffecae0dc2a`
for both binaries. Both `wait4` readings were 28,889,088 bytes, near
the parent's high-water usage; sampled post-exec child high-water RSS was
5,402,624 bytes (119 observations) for stock and 5,791,744 bytes (116)
for the candidate. This demonstrates that the isolated wait4 reading
can reflect pre-exec/parent high-water memory, rather than native
post-exec memory. The initial parent's high-water was not recorded; the
original adverse result is retained. One fresh unchanged candidate
regression then passed its original limit (27.55 MiB), with correct
48,000 rows and interactive 413 plus a successful subsequent request.
These numbers are a functional resource-diagnostic observation, not a
performance improvement or general memory ceiling.

Final focused bulk, full native engine/recovery/receipt/contention and
other native tests, bilingual command-surface, managed CLI, complete RDF
suite, prior standalone and managed RDF format export, full HTTP/Python
and Node SDK regressions all completed with exit 0 locally.

The unchanged Java product source was packaged locally with the existing
JDK 21 compiler with `-source 17 -target 17` and checksum-pinned
dependencies (all 88 packaged class files have major version 61).
These flags establish the classfile target, not the Java 17 API guarantee
of `--release 17`. The actual package carried exact LICENSE and NOTICE,
and 26 canonical
installed runtime fixture groups passed, including authenticated local
HTTPS, cancellation, staged and recorded writes, graph-bound queries and
exports, query control, versioned verification, receipts and SHACL.
The generated-graph-writes Java fixture requires a standalone
`javac --release 17`, which was unavailable. The direct existing compiler
module with the identical `--release 17` option also refused that release
in the local runtime image before executing the fixture. Both environment
failures are retained; no compiler shim, changed fixture assertions or
weaker option was used to mark it passed. This is not a full Maven or
hosted Java 17 qualification. The corresponding native and HTTP/Node
operation regressions passed.

The new Linux CI step runs the exact focused bulk TSV fixture without
retries or relaxed limits. Hosted qualification of that new step and
the canonical Java 17/Maven gate is pending; the local results above
must not be treated as hosted CI outcomes.
