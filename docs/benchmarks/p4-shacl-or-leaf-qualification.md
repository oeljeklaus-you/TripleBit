# SHACL bounded leaf disjunction qualification

## Supported boundary

The implemented profile is the [SHACL 1.0 sh:or constraint
component](https://www.w3.org/TR/shacl/#OrConstraintComponent) within
a narrow shape-list domain. It permits one well-formed list of 2–4
distinct, defined, targetless node shapes whose nonempty conjunction
uses only the existing datatype, nodeKind and/or class constraints.
The outer node/property shape can have its other already-supported
constraints. Nested logical shapes, child property shapes, paths
inside the branches, unknown constraints, targets, branch report
annotations and ambiguous/invalid lists are rejected when compiling
the shapes, even for inactive parents or branches. A valid deactivated
branch conforms to any input value.

The normative component tests a value for conformance to at least
one member shape and propagates processing failure from any member.
This implementation evaluates **all** branches and each constituent
check, sharing the existing class closure, value-step, stop, report
and 16 MiB lexical budgets. A later branch read/resource/cancellation
failure cannot become success merely because an earlier member
conforms. A genuine failed disjunction emits exactly one outer
finding for the value, retaining its source parent shape, focus,
optional path, original RDF value and shapes-graph list head
(`expected`). No individual branch findings are appended to the
outer report. The direct cardinality-only compatibility API is
unchanged. This does not implement general logical/recursive
SHACL.

The existing report envelope/version and old constraint shapes remain
unchanged. The native result enum appends `Or` without changing the
prior enum ordinals; Python, Node.js and Java recognise `or` with the
existing required `value` and resource-valued `expected` fields.
Older strict SDK decoders reject unknown kinds, not partial reports;
upgrade matching server and SDK before using this new constraint.
Native consumer code must rebuild with the matching header/library.
This is a post-v0.14.0 source feature, not part of the published
download.

## Exact independent fixture and processing failure evidence

The synthetic fixture in `tests/shacl_or_reference.py` uses the
W3C example of a string address or a resource that conforms to
an Address class, plus subclass closure, conjunctive leaf checks,
shared named list heads, four-member list, one/all/no match, direct
node targets, absent values and valid deactivation controls.
Apache Jena 5.4.0 and the exact native eager/disk readers strictly
agree on all 13 parent-shape/focus/path/constraint/value findings;
the native report additionally checks the exact list head and
parent messages. The local anonymous list/anonymous leaf test checks
the original graph-scoped list and data blank terms against graph
queries. Fifteen malformed/out-of-profile declarations fail closed.
No real application data is used.

The native budget fixture uses 128 plain RDF strings of exactly
65,536 bytes each and two candidate leaf checks per value, consuming
exactly 16,777,216 shared lexical bytes. The last lexically ordered
focus is replaced with a value one byte longer in a guarded update:
the first leaf still conforms, but charging the later leaf exceeds
the budget and the update refuses publication (including an
unrelated simultaneous graph insertion). This is a specific shared
budget failure, not a parser-size limit or ordinary nonconformance.
The test asserts the exact error category and unchanged catalog
HEAD. Other guarded invalid/valid cases verify whole transaction
rollback and accepted publication. The native engine cancellation
fixture orders the disjunction shape first, so a stop at the second
focus check follows a real first disjunction evaluation.

The real Python managed HTTP focus validates operator-only access,
pinned version, selected graph, exact outer report and blocked-reader
deadline without partial findings. A distinct actual recorded,
fenced guarded HTTP fixture additionally exercises:
- operator preview with exact disjunction rejection and no mutation;
- invalid write with selected graph nonconformance (its possible
  class witness is only in the archived graph), no durable receipt,
  and exact unchanged catalog and N-Quads;
- fresh valid guarded write with two graph insertions, exact observed
  receipt and exact final RDF model.

The related admission-sensitive requests use separate completed
endpoint lifetimes rather than retry a possibly active handler.

## Initial regression and correction

The first clean native build and focused OR/Jena/actual HTTP tests
passed (initial CLI SHA-256
`164237b83601314fcde9933970c9f835ab8d3d54787a282e67e8335d391d69b5`;
initial native full log SHA-256
`048354e9de7ee91219d4a9696cc8b5264b08449bf001dafb4c025b4dae3102a5`). Initial full dataset CLI stopped in the existing allowlist
negative case (an unreferenced RDF list cell). The isolated
reproduction confirmed exit 1 and no stdout, but the new diagnostic
wording removed the old stable substring `must belong to a sh:in or
sh:languageIn rule`. Preserve the initial [dataset CLI failure
log](fixtures/shacl-or-initial-dataset-cli-message-failure.log)
(raw SHA-256 `c909896c9a598b9e97032168317e72e6bd18f4cf749b344632ed9d219d8826f8`,
working directory prefix normalized SHA-256
`b74c56d0c998070d727e0508432b9ca0fbd4e0bd54472461b6582a58bb81a08b`)
and [exact diagnostic reproduction](fixtures/shacl-or-initial-orphan-list-message.log)
SHA-256 `19eaa0d869f4f2f544c298a5cba94c32da6ec97679ead7ab0875b1ca83cbc0dc`.
The correction restores the complete old diagnostic prefix and
appends the availability of bounded sh:or lists. No validation
predicate, previous test assertion, timeout, or failure policy
was weakened. Recompiled only shacl.cpp with exact existing flags,
relinked and reran the full gates on the final binary.

## Reproduction and qualification

```sh
make -j2 all test
python3 tests/shacl_or_reference.py build/triplebit --jena-home /path/to/apache-jena-5.4.0
python3 tests/dataset_cli.py build/triplebit
python3 tests/rdf_semantics.py build/triplebit
python3 tests/http_service.py build/triplebit
python3 tests/javascript_sdk.py build/triplebit
python3 tests/java_sdk.py build/triplebit
```

Initial exact public base `062deb56641e9e343e565572513589b536e7f413`
(tree `610f00fb7486ae10780fd6cde383124334788fdc`).
Because the public enum header changes, the first build recompiled
all 30 native objects from exact source with Make's existing flags
and at most two compile jobs. No incompatible prior-header object
was reused. The final corrected binary SHA-256 is
`38cb66f84c51d7d85bd03cd06eb4804aa561147d1905929a4e70aab5cb9f6a9e`.
All of these exact gates exit 0:

| Gate | SHA-256 of log |
| --- | --- |
| Full native Make after diagnostic correction | `f738cafe68f39ac1816384643d4962b12aedf2d40cb86238e8ba528f5857441f` |
| Full dataset CLI | `2d288cd904a2c5c9bbe43f6047f9418667b9a83499c3d4d0aa3e207b36da685b` |
| Full RDF native semantics | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Native/Jena exact OR focus | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |

The initial focused actual read and guarded recorded HTTP gate
(before the diagnostic-only correction) exited 0, SHA-256
`2b4ac2af63a5d3c41aafeacaca11304c337c588184747c01c04debbb12dac529`.
No timing numbers from these native functional suites are used
as performance evidence; no production/SLA claim is made.

The final corrected full Python source HTTP/SDK entry point
exited 0 (SHA-256
`2e174c12e30d618723998250ec4f09c8172284b895ebd7bd1a1ee581cba9b6e0`),
including the new real managed read and recorded guarded OR fixtures.
The full real Node.js SDK entry point also exited 0 (SHA-256
`10973cbc0640a1a93fce20171dfed2643a888db819bf0975bb97a4d69b0044cf`):
exact OR reports from the native service, a valid blank list-head
decoder control, and malformed/missing expected resource refusals.
Existing Node and Python API, graph scope, authorization, guarded
write, read cancellation, receipt and error fixtures remain covered.
The TypeScript declaration remains unchanged; the local environment
does not have a TypeScript compiler and no new dependency was
downloaded for this gate.

Java product semantics were also qualified with this exact base. The
environment did not provide Maven or a standalone javac executable,
so the pinned local Jackson 2.17.2 and JUnit Platform 6.0.3 artifacts
were hash-verified, and the JDK21 compiler module compiled all Java
sources/tests using source/target 17 (not a Java 17 API
`--release` proof). The [recorded direct build adapter](fixtures/shacl-or-java-direct.py)
(SHA-256 `24143d1d49757509cccf444115d2c42e0eb7465c2f63896b64e357661a7193fd`)
replaces only the unavailable Maven package/testing invocation in
the canonical Java fixture sequence, not the runtime assertions.
Its local layout expects the script in `build/` and the verified
dependency jars in the sibling `TripleBit-java-deps-pinned`
directory. A fresh packaged JAR (SHA-256
`2de65a05df5a2879ed3ef9d6facfdf79674df1f02f34997a74ce67ff3b9d5b59`)
was tested against the actual service:

- JUnit: 73 found, 73 started, 73 succeeded; zero failed, aborted
  or skipped, including the new strict disjunction decoder.
- Full canonical packaged Java runtime sequence: exit 0, including
  exact SHACL disjunction normal/recovery reports, update preview,
  guarded writes, TLS, staged sessions, graph-bound queries,
  verification and receipt/membership fixtures.
- Combined Java log SHA-256
  `7ac354712b65c82bdda02690dfb5044355dd97d3436bc49ba37e67c18ea733fc`.

This is direct JDK source/package/runtime qualification, not a
Maven build or later release-package/license notice certification.
All product/SDK gates above refer to the same final native binary
and exact product source base.

## Combined checkpoint, path and license integration

After the independent path repair was published on exact main
`af6e73f439987f228bf28b62dddde675dfff338b`, the OR candidate was
integrated onto that base as `c9e354fa266cf079acb1bec8d560323066a16265`
(tree `f45f494b54374ee658c1199a127f8f4ffcd42fa9`). Its prior static
integration `268179d0b8f38a941a00953292837ff03986a667`
(tree `554ebbc82b9123fecab926a4dcdc0344ba9073d6`) is the exact
product/test source used for the gates below. A tree comparison
after moving to the published base found only six path evidence and
conformance documentation files changed; all native sources and
headers, Make/CMake, Python/JavaScript/Java sources, fixtures, CI,
container files, LICENSE and NOTICE were byte-identical.

The corrected standalone OR build supplied 21 object/depfile pairs
after verifying every recorded dependency SHA-256 against combined
source, the unchanged Makefile and exact previous compiler flags.
The dry run and actual compile rebuilt these nine translation units:
`src/query/algebra.cpp`, `execution.cpp`, `explore.cpp`,
`parallel/parallel_scan.cpp`, `src/storage/storage.cpp`,
`wal_changes.cpp`, `scan.cpp`, `snapshot.cpp`, and
`tests/engine.cpp`. This includes every object depending on the
changed WAL header plus the path algebra and merged engine fixture.
All affected binaries were freshly linked. The compiler flags were
`g++ -Iinclude -pthread -Isrc -O2 -std=c++20 -Wall -Wextra -Wpedantic -MMD -MP`
for the changed units. The combined native CLI SHA-256 was
`7b9dc8404b6adf075fd072cd3a95b403f1c3e470e48bf7cb15f1bb460a30823b`,
engine-test binary
`dfd1dd46b93da23c85892abfbb3a4dc0d9ff9acd613f3b60cf144d27b1502d2d`.
Dependency/object provenance JSON SHA-256
`a6827bc0341283526d0cfae04da8b3a6a9335cdf1b12ee4c63f40eb6c8daf820`;
dry-run log SHA-256
`74f19fdaa20dca968d0725f86d78fe25737576c069c8bb31f5e48dd2e4854720`.

The combined functional gates ran sequentially after compile:

| Gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Full native Make all/test | 0 | `dacd193410a9bdc1e41a01707157ce0d78bafa9b922601ce4489fe8ace92299e` |
| Full dataset CLI | 0 | `2d288cd904a2c5c9bbe43f6047f9418667b9a83499c3d4d0aa3e207b36da685b` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes (196 comparisons) | 0 | `2f55ffc0477952db8352967f718f964f0cf8cbff01e5862307636f4a5dc9fe2c` |
| Independent path Jena 5.4.0 | 1 (documented divergences) | `70dcc02e225b8b48913cad736ace71560d389431be8558c1b84e38d74008ee03` |
| OR native/Jena (13 exact findings, 15 rejected invalid profiles, guard/budget) | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Actual managed Python HTTP OR read/guarded write | 0 | `2902f5b284b64e3d95d39db2603b13ee7602c50abd8dcb811b167f76821f4232` |
| Actual Node.js SHACL/preview SDK | 0 | `761f36af381e38cc1970366e2796c82d2fb1ea2cddd42946cadf559c95e5ce07` |
| Actual direct JDK-packaged Java SHACL/preview SDK | 0 | `835f37cb41aeb44a3c3835bb7202a1acc9c9afe2f1553e53194dc71ec3bcce34` |

The independent path Jena run completed all 49 variants, 21 exact and
28 differing. Its complete raw transcript was byte-identical to
the previously captured strict run described in
[the path evidence](p1-sequence-zero-length-domain.md), and that
inventory comparison exited 0. This is not a Jena parity pass; every
native/HTTP result still obeyed the independently derived expected bag.

The combined Java check compiled source/target17 using the available
JDK21 compiler module and the same hash-pinned Jackson jars, packaged
a fresh JAR with exactly one copy each of current root LICENSE and
NOTICE in META-INF and verified both byte-for-byte, then exercised
the actual canonical `shacl_report` fixture including pinned reads,
blocked-reader timeout, repeat, typed normal OR and preview responses.
JAR SHA-256
`e0d352b23b21eab618eab3f4b632c0200fec6a35e9e85939ba51149f08b1db96`.
This targeted check is not a new full Maven packaging, JUnit or Java17
API-level qualification; the earlier complete standalone OR tests
are described above. No performance measurements were inferred from
these functional runs.
