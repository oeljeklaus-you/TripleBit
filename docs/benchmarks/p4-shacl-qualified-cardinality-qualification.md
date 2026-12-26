# Bounded qualified SHACL cardinality qualification

This is bounded post-v0.14.0 source correctness evidence, not a package,
performance comparison or full SHACL conformance claim.
[SHACL 1.0 qualified cardinality](https://www.w3.org/TR/shacl/#QualifiedValueShapeConstraintComponent)
counts distinct value nodes conforming to a referenced shape, rather than
all property values. This profile uses the existing direct predicate or
single inverse property paths, one defined targetless leaf node shape
with a nonempty conjunction of supported datatype, node-kind and class
checks, and at least one nonnegative unsigned-64-bit qualified bound.
Sibling exclusion is not supported: `sh:qualifiedValueShapesDisjoint`
is absent or explicit false only. Nested/recursive members, target or
property/path-bearing members, other unsupported leaf checks and
member-level result annotations, complex paths and malformed/orphan
parameters fail closed, including on a disabled shape. The separate
legacy cardinality-only API is unchanged.

For each admitted direct or inverse scan, the fixed focus and predicate
identify one RDF triple per distinct value. Both qualified bounds share
one complete leaf evaluation per value; no threshold short-circuit.
A valid deactivated leaf conforms; a missing path value gives count
zero. Ordinary min/max counts are independent. Actual processing
failures, cancellation and shared class/step/lexical budget refusal
abort, rather than appearing as a normal nonconforming leaf.

One failing qualified bound gives one outer finding with
`qualifiedMinCount` or `qualifiedMaxCount`, original shape, focus, path,
matching count, required bound and exact referenced leaf resource in
`expected`, no per-value field or leaf findings. This count and shape
payload is the engine's typed report enrichment; the standard reference
comparison asserts the outer source/focus/path/constraint identities.
The enum appends two kinds, preserving previous ordinal values.
Python, Node.js and Java strictly require count/bound as unsigned 64-bit,
resource-valued expected field and actual inequality. Older SDKs
reject unknown kinds; coordinate the client/server upgrade before
using these shapes. Graph/version pin and atomic guarded rejection
semantics are unchanged.

## Independent semantic, malformed and resource fixtures

The [fixture](../../tests/shacl_qualified_reference.py) uses explicit
expected counts, not native truth evaluation. Apache Jena 5.4.0 and
native eager/disk agree on nine outer finding tuples (three qualified
minimum, four qualified maximum, one ordinary minimum and one ordinary
maximum). Native checks the exact counts, bounds, source-shape leaf
references, parent messages and inverse path/predicate. The Jena
projection normalizes only the newly allocated inverse-path blank
identifier for that one known inverse shape. The controls include
missing, under-bound, exactly equal and over-bound sets; ordinary and
qualified cardinality on the same path; shared overlapping sibling
profiles without exclusion; class subclass closure; valid deactivation;
direct and inverse paths; and distinct RDF lexical terms (01 and
1 typed integer) versus duplicate triples and equivalent plain/
xsd:string representations of the same RDF term. Named-graph archive
assertions are not consulted. Separate native eager/disk controls
verify original blank data/shape terms and the precise maximum unsigned
64-bit minimum parameter 2^64-1. No reference disagreement on the
nine common tuples.

The 27 actual malformed profile refusals include undefined/empty/literal,
multiple, nested, recursive and target/property-bearing shapes,
orphan/missing bounds or referenced shape, negative, nonintegral or
out-of-range bounds, duplicate bounds/shape/flags, true or malformed
disjoint flags, node/complex/repeating paths and disabled malformed
rules. The existing leaf matcher evaluates all its conditions even
after an ordinary one fails. At precisely 64 × 4 × 65,536 bytes the
shared lexical work reaches 16 MiB with a zero qualified count and
both bounds zero. Increasing only the last lexical value by one byte
must refuse the late work rather than return success. Both readers
produce the exact at-bound result; rejected two-graph update keeps
the earlier HEAD unchanged. Native cancellation regression includes
both new qualified failures with all previously implemented logical
components on an early-sorted shape, deterministic next-focus stop,
pre-cancel and exact re-read at both reader budgets.

Actual managed HTTP exercises both new typed findings independently,
one conforming path, stale/scope and operator authorization, with
strict SDK malformed reports including incorrect inequalities, invalid
count types/ranges, missing/non-resource expected shape and unexpected
value. A separately recorded minimum-bound rejection removes a matching
class fact, and independently a maximum-bound rejection adds a second
matching resource. Exact outer reports from read-only preview and
guarded recorded update, absent rejected receipts and unchanged HEAD/
N-Quads verified. A distinct accepted update introduces a nonmatching
live value (its class fact exists only in archive) and an unrelated
graph triple; exact two-insert receipt and final N-Quads verified.
Earlier OR/AND/XONE/NOT guarded controls and reference fixtures remain
exact.

## Exact source and actual local Linux evidence

Original review base `385db6d1cc3ed2ff8e45bd5ec54dc46565b3a7d9` was
published as exact tree `ff7f436f3e732fdc405fe5e3f2084e9257afd691`
on main `1f9360563291ed99e443cb70e62e2ada85fe180d`. Static review
candidate `d5a67c9bf5713416cd5628aea4433d6a269d073f` was moved to
that exact public base as `5e2d70ee00150e44a94a6ced1da1766b71ad65a0`,
with the identical source tree
`3470b15149862735fd5df91af2a2815c0f0d6f8f` (zero diff).
The prior qualified NOT/compact-checkpoint CLI SHA-256
`74ff88421e4ec36a49b79a9c5556f5f7753f464cfc01265bedd290163f8c6432`
actually loaded the new shapes, then refused validation with exit 1,
no stdout, unsupported qualifiedValueShape. Baseline negative log
SHA-256
`6a3813f4d15a17e0600a294ebfd825a9085066f54ae2ea48f8f9edda6bd037cc`.

This candidate was built once from clean source using native Make -j2
all/test; all 30 translation units freshly compiled after the public
enum change, no object reuse. Actual CLI SHA-256
`38dbbf13de1955bcc5cbdc2079a8da1f6a3ae2a79fcc1c188f376bca6a6b34e2`.
Functional resource preflight 5,098,708 KiB free exceeded the prescribed
4 GiB functionality guard, not the separate 5 GiB benchmark guard.
Only the existing correctness caps and small synthetic tests were used;
no resource-guarded performance benchmark ran.

| Actual gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Fresh full native Make all/test | 0 | `83f6703b2162e2cae09b9cd2e24dd5e91a0c794ef25db52d9bcaf75ae5322714` |
| New qualified native/Jena | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| Prior NOT native/Jena | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| Prior AND/XONE native/Jena | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Prior OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full dataset CLI incl. compact checkpoint controls | 0 | `8b557ab0f168596ba3f152d6db7622dba1f7bc354e18c0b547525562187e147b` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `f3b68d01be76acc39869b7c1c0bd12904370c57873630329bdae1131df3c23e2` |
| Full actual Python HTTP/API/SDK | 0 | `a0275ea41f8b6341c66fca476c84f284864d5ec40bf6ac38c63914a8f48ec1f9` |
| Full actual Node.js SDK | 0 | `2794d184f1411634667eebe46c0fe3f400cdc8c5966bac973b41418f078c10f3` |
| Direct JDK selected decoder unit and actual packaged SHACL/preview | 0 | `4549b86f76aff388f3bba49b94c90cc0085b0671a155208a605d2505adaf8a9a` |

The full actual Python suite reached the recorded execution deadline
shutdown/reaping test, all earlier logical guards and the new exact
qualified min/max rejection and accepted model. There were no failed
or retried gates in this local Linux round. The direct Java gate uses
the same [focused adapter](fixtures/shacl-logical-java-direct.py)
as the earlier logical profile with hash-pinned installed Jackson/JUnit
jars, JDK21 compiler module source/target17 and no Maven claim. The
selected ShaclReportTest suite found 4, ran 4 and all 4 passed. Fresh
JAR SHA-256
`f317b4839bd7f29a6617fca3326f03f685cc7db271cb4be43d73b439d46265c3`
contained exact LICENSE and NOTICE and passed canonical actual SHACL/
preview fixture, including expected failure at blocked-reader deadline,
typed qualified min/max report and scope controls. No Java 17 API-level
release check, full Maven or hosted platform claim.

All data were small synthetic local fixtures. No functional test runtime
has been interpreted as performance evidence. Qualified sibling
exclusion, general recursive conformance, hosted macOS combined
qualification and production certification are not claimed.

## Combined operator-read lifecycle repair verification

After the separate server lease-release ordering repair was published
as `7ed1cc50652e821dda2829d898426ffebd231af4`, tree
`d0af6bfef09a18e382e96294c1df577896526d2b`, the qualified source and
its earlier attestation were rebased onto that exact public source as
`7adf4f9ef1206d9e8e735c068620bc210224cdb3`, tree
`28f55a2ca59daaa766369c58337375a120ebc53d`.
The diff from the earlier qualified candidate `33472b1` is only the
[operator lifecycle evidence](../operator-read-execution-lifecycle.md),
Python server.py, the new deterministic operator-execution
fixture and its two-line full HTTP suite invocation. The server and
new test are byte-identical to the separately qualified repair;
qualified native/public headers, Make/CMake/CI, all SDK code and
decoder, fixture assertions, and licensing/container metadata are
unchanged. The shared HTTP suite retains both the qualified SHACL
checks and separate operator release verification registration.

The exact previously built qualified CLI
`38dbbf13de1955bcc5cbdc2079a8da1f6a3ae2a79fcc1c188f376bca6a6b34e2`
was hash-verified before and after combined verification; no native
compilation or object mutation was needed. Actual combined sequential
gates completed without failure or retry:

| Combined gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Focused qualified native/Jena (9 exact findings/27 malformed) | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| Full actual Python HTTP/API/SDK | 0 | `7f4bed077935586f46bbf312636c7efafa4459a563081fbd101835173665c4b3` |
| Full actual Node.js SDK | 0 | `d3376bb7d2a8592ce933485274146f6ff688ab3cc79d8b9ec6c345b3e38e42b7` |
| Direct JDK selected decoder unit and actual packaged SHACL/preview | 0 | `7f7c5148f59c558da17b72f9a8a6a30da568ef32fc1d9b2e11cc809622cbdba4` |

In particular the complete actual Python suite verifies the
deterministic operator-read fixture's active queue-zero refusal,
post-native paused success/error sends, exact receipts and unchanged
catalog, followed by the existing recorded deadline shutdown control
and exact qualified min/max guarded rejections and accepted model.
The focused native/Jena raw transcript is byte-identical to the
earlier one. Java selected decoder 4/4 and actual packaged fixture
passed; fresh direct JDK JAR SHA-256
`c7ae22d09d5473f02eab44a2fb914c4f380b48013e5768e74e6a49b752f1e3c6`
contained exact LICENSE and NOTICE. No Maven or Java API release
check is claimed. The earlier separate native/CLI/RDF/path gates
still apply because their product and test source bytes are unchanged.
Local Linux combined verification only; no hosted platform, benchmark
or broad SHACL conformance claim.
