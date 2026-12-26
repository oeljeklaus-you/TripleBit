# Bounded SHACL leaf negation qualification

This is post-v0.14.0 source functionality, not a published package or full
SHACL conformance claim. [SHACL 1.0 NOT](https://www.w3.org/TR/shacl/#NotConstraintComponent)
negates conformance of each value to one shape. This profile deliberately
reuses the [bounded OR](p4-shacl-or-leaf-qualification.md) and
[AND/XONE](p4-shacl-and-xone-leaf-qualification.md) leaf compiler and evaluator:
one defined, targetless node shape (a named IRI or blank resource, not an RDF
list), containing a nonempty conjunction of supported datatype, node-kind
and class constraints. Recursion, nested logical constraints, members with
targets, property/path constraints, other unsupported member constraints,
and member-level report annotations are refused, even if deactivated.

A value fails NOT when all active leaf conditions conform; a valid
deactivated leaf also conforms and thus causes a NOT finding. A
deactivated outer rule is not checked, and no path value means no
finding. A false ordinary member condition is not a processing failure.
All active leaf conditions still execute and consume the same step,
class-closure and lexical work budgets, including after one condition
is false; actual failure, cancellation, and storage/read errors abort
rather than turning a failure into conformance. No new inference/policy,
storage or general recursive SHACL behavior.

One failing value produces one outer `not` finding with original source,
focus, path, value and exact referenced leaf resource in `expected`;
no leaf finding pollution. The enum appends Not, leaving the prior
ordinal ordering intact, and all existing SDK decoders accept the new
kind with the same strict resource field. Old clients reject unfamiliar
kinds; update client/server together for newly added logical rules.
Graph/version pinning, immutable reports and guarded write rollback
are unchanged.

## Exact independent reference, malformed and resource fixture

The [fixture](../../tests/shacl_not_reference.py) explicitly defines
expected typed RDF findings for node and property values, class and
subclass closure, multi-condition conjunction, resource/literal datatype
and node-kind, deactivated leaf and parent, absent path, mixed
NOT/OR with shared leaf definition, and distinct named data/shapes
graphs. Native eager/disk and Apache Jena 5.4.0 matched **15 outer
finding tuples** (14 NOT and one OR) and conformance exactly. Native
separately asserts expected shape resources and explicit parent message.
A named-graph blank-data/blank-leaf control retrieves the original
graph-local terms and checks both readers exactly. There was no new
reference divergence in this fixture.

All 16 invalid profiles were actually rejected, including undefined or
empty shapes, literal/list object, multiple NOT objects, targeted and
property/path leaf shapes, unsupported constraints, deactivated malformed
rules, nested/cyclic NOT or AND leaves, report annotations and direct
self-reference. The prior OR and AND/XONE fixtures still match 13
and 29 findings respectively with Jena, including 15 and 32 invalid
profile controls.

The same shared 16 MiB lexical budget is tested using 64 values, each
65,536 bytes in canonical RDF lexical form, and four simple leaf checks
per value (64 × 4 × 65,536). The leaf's datatype matches but its IRI
kind fails early, so NOT already logically succeeds. Both readers
return zero findings at the exact budget. Increasing only the last
value by one byte must fail on later class-check work; validation is
refused without ordinary success and the guarded two-graph update
preserves the entire earlier HEAD. Deterministic native cancellation
covers an early sorted parent with all four logical components, next
focus stop, pre-cancel check and exact retry under both reader budgets.

The actual managed HTTP checks verify the new kind, selected graph,
current/stale version, operator authorization, both conforming and
nonconforming real results, and all strict SDK negative response
forms. A guarded NOT preview and independently recorded invalid write
return the exact outer finding with no rejected receipt or data
change; a distinct accepted two-graph write commits two triples with
the exact receipt and final N-Quads. A prohibited class assertion in an
archived graph does not contaminate live validation. Prior OR and
AND/XONE guards are retained.

## Exact source and actual gate evidence

Original public base `248caff63969f7d18b7177d84296b2a1ba5bf83f`, tree
`f56d724e4dba7be422ca76ada386aa3fcf5690bb`. Its independently qualified
CLI SHA-256
`b99dc384312690df5726d75deaf49f92450c0756d89be91e91fca5b746189863`
actually loaded the new fixture but refused validation with exit 1,
empty stdout and unsupported sh:not (baseline negative log SHA-256
`30604dfe0cf2b780a29a865aff60c05a5ca2cd2998b3da294c440075e5ab704f`).

Candidate `11c89a505439aa7edac3f1ae507379a319164f83`, tree
`a09a9010a766f3b14f8ddbc54a9be9d104b9d355` was a clean fresh
Make -j2 all/test build of all 30 translation units after the public
enum change; no object reuse. CLI SHA-256
`b741aeac0c8618cc24db2075dea65f0a153556d8cd89ad58af5c873be783493d`.
The release-independent metadata integration `fba97b97781ecfa49925edb162cd9ec69531ca63`,
tree `928ac21caadba7368a53d792e42e093f09d083e6`, has exact parent
`b1dd8914a7cc1e97deb2b0993eae00a64444ec01`. Its product source, all
headers, SDKs, Make/CMake/CI, license/container files and every
pre-existing test are byte-identical to the tested candidate, verified
by tree diff. The differences consist only of the independent diagnostic
evidence and eight newly added standalone probe/benchmark source files
from that public base. They do not change any registered gate, native
object dependency or product behavior. No redundant build was needed.

| Actual gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Full clean native Make all/test | 0 | `d3819a256454b03b5852a82dc3f06e61288e10d45e34e693ec705028e4259151` |
| New native/Jena NOT fixture | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| Prior AND/XONE native/Jena | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Prior OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full dataset CLI (including checkpoint diagnostics) | 0 | `6e9e9858980dd00568fd980549323df2545a3b4f40e5c1435265b16b2c1d7d00` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `eaec690f63fba1a95e14b14c3eab7f5ce9f7736cdc7667bf86dc09e81c2dbf1d` |
| Full actual Python HTTP/API/SDK | 0 | `919473d06696fbf256d23789621c2d07b51eb5392c58e4f8489e3128098e2313` |
| Full actual Node.js SDK | 0 | `53b26d0bf72c5cc8d18b4efecc81fc9413a2a3e1b832735d3781165b077340ce` |
| Direct JDK selected decoder unit and actual packaged SHACL/preview SDK | 0 | `620aa98029eeca81166a8afa8e6905236d0d52c0b3f56e6568236fbdf32468a5` |

The full actual Python HTTP entry point completed once, including
the existing recorded execution deadline shutdown verification,
old OR/AND/XONE guards and the distinct new NOT guarded receipt/model
check. No test failure or retry occurred in this round. The previous
logical qualification's preserved standalone marker-wait failure
is not erased; see the earlier report.

Java used the same [direct focused adapter](fixtures/shacl-logical-java-direct.py)
as AND/XONE, source/target17 via JDK21 compiler module with the
verified previously installed Jackson/JUnit jars. All three selected
ShaclReportTest cases passed; the fresh JAR included a byte-for-byte
LICENSE and NOTICE and the canonical actual `shacl_report` normal,
blocked, repeat and preview fixtures passed. JAR SHA-256
`92a169d5cf0a5f7111c4ac38c421263a9b5b3ca955c3faa47ef737c81204510f`.
No Maven or Java 17 `--release` API-level or full Java suite claim.

All inputs were generated synthetic local fixtures. No functional
suite timing is performance evidence, no broad standards compliance
is claimed and no production certification follows.

## Combined compact diagnostic integration (Linux)

The previously reported macOS dataset CLI failure in the earlier
AND/XONE release line was diagnosed independently as truncation of a
best-effort checkpoint timeout diagnostic on a 512-byte pipe. Its
compact atomic FIFO emission and complete regular-file output fix
was published as `e8d2fb766c7e949c5d592bb0847cbdda2835332d`, after
the actual standalone Mac native and dataset CLI gates. That fix is
independent of NOT. See the [operations guide](../operations.md) for
the compact diagnostic semantics.

The accepted standalone NOT source and qualification were rebased
onto that exact public commit as
`e2884eae68454757c4d74306e71883ed9386dbf4`,
tree `da00e0f7cb9f3a66e9183dbbc3a8cc939eea81ab`.
The only product/test differences from the prior NOT integration
were the new private CLI diagnostic JSON header, CLI serializer,
dataset CLI assertion and recovery-test fixture for compact output;
the operations documentation also changed. The automatic merge of
the CLI and dataset CLI preserved the disjoint NOT hunk and both
the small-pipe and regular-file exact diagnostic assertions. All
other native source, public headers, SDK and test bytes remained
unchanged.

Every preceding NOT object dependency was checked for byte equality,
and Makefile/flags were identical. 28 object/depfile pairs from the
full fresh NOT build were copied; exactly two TUs were recompiled
(`src/cli/main.cpp` and `tests/managed_recovery_rounds.cpp`).
All affected binaries were relinked. The dependency/object manifest
SHA-256 is
`1db4852bd717be16d304831d14950464c4d811266c61ce3498c376604aaec274`,
dry-run SHA-256
`e88d86125620c1411fc4d7ce6df3ab182368b84dc8c469f6af335ed55a5ea4f0`.
The actual Make log confirms exactly those two rebuilt units.
Fresh combined CLI SHA-256
`74ff88421e4ec36a49b79a9c5556f5f7753f464cfc01265bedd290163f8c6432`.

| Exact Linux combined gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Full native Make all/test | 0 | `f4801798a0de507adb103e5ca37579c8f4c5bab38d29985f694bd941266fd30e` |
| NOT native/Jena 15 exact outer findings and 16 invalid profiles | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| Prior AND/XONE native/Jena | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Prior OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full dataset CLI (including compact/file output and NOT) | 0 | `6e9e9858980dd00568fd980549323df2545a3b4f40e5c1435265b16b2c1d7d00` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `f68b3b4537660b543e42f1f24275362f35db63db3ce00b3da30b4e75681fc71e` |
| Full actual Python HTTP/API/SDK (including shutdown and NOT guard) | 0 | `18a4304b25b09f558bae39953c2921f51e6ce35afa03b357cccfefc24afcb63c` |
| Actual focused Node.js SHACL/preview SDK | 0 | `ed0dd7249c7efb1a7c81e4368910f4a0c675f1748bf6142c7ce4db318467c773` |
| Direct JDK selected decoder unit and actual packaged SHACL/preview | 0 | `d15e1ca72217f16dd48a30c36ef42acb26abb3e83181ad58d8ff57d970893bed` |

The full actual Python suite completed once, including recorded
execution deadline shutdown/reaping, old/new guards and the exact
NOT rejected report/absent receipt/accepted model. All selected Java
decoder tests succeeded (3/3); fresh direct JDK artifact
`16988b334f4645f71a2f334ed285a9ccb525744d9d1692cf3329a594f035f1b5`
contained exact LICENSE/NOTICE and passed the real packaged
SHACL and preview fixture. No Maven or Java 17 API-level claim.
There were no failed or retried gates in this combined Linux round.
This is exact local Linux combined correctness evidence, not a claim
that the combined commit has passed hosted macOS CI or that all
platforms or production are qualified. No performance comparison.
