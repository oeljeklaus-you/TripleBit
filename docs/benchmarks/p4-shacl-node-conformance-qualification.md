# Bounded reusable SHACL node conformance qualification

This unreleased source profile implements the SHACL 1.0
[NodeConstraintComponent](https://www.w3.org/TR/shacl/#NodeConstraintComponent)
for a deliberately bounded reusable node shape. It is not complete SHACL
Core conformance, recursive validation, or a performance qualification.

## Exact semantic boundary

A node shape or direct/single-inverse property shape may reference one
defined, targetless node shape through `sh:node`. The referenced shape
has simple datatype, node-kind and/or class predicates and/or up to four
defined targetless leaf property shapes. Each leaf property has a direct
predicate or single inverse path, nonnegative u64 min/max cardinalities
and/or simple predicates. At least one admitted constraint is required.
Targets, implicit classes, nested references, recursive children, logical
or qualified constraints, arbitrary paths, form metadata, messages and
severity on the inner shapes are outside this profile. The compiler
rejects unsupported/malformed references even when deactivated.

For each outer value, the report-free evaluator determines conformance
under the chosen data graph. Cardinality is the number of distinct RDF
value terms. Missing forward values fail a positive minimum count;
per-value checks alone are vacuous for empty sets. Inverse paths also
accept literal objects. Disabled referenced shapes conform; disabled
child properties do no validation work. Every active child and every
active predicate runs despite earlier ordinary nonconformance. Nested
checks consume shared type-step, lexical-byte, inverse-edge/byte and
cancellation limits; no inner conformance results, arbitrary memoization
or value sets are retained. Processing failures abort rather than
becoming ordinary nonconformance.

One outer finding per failing value is serialized as `constraint: "node"`
with `value` and `expected` (the referenced shape resource), the original
outer focus/path/inverse predicate and optional outer severity/messages.
No child findings or additional detail graph are returned. New matching
decoders in Python, Node.js and Java accept only the expected finding
fields and a resource-valued reference. Older decoder compatibility is
not claimed. The prior logical and qualified leaf profiles retain their
restricted grammar and shared checking behavior.

## Independent fixture observations

[The fixed reference fixture](../../tests/shacl_node_reference.py) checks
the same nine expected outer tuples in native eager and 8 MiB disk modes
and Apache Jena 5.4.0. The address shape is reused across owners; wrong
cardinality, missing fields, invalid RDF kind/datatype or class and
multiple simultaneous inner failures remain a single outer result.
Coverage includes subclass membership, targetless/disabled shapes, missing
outer value sets, node-level checks, inverse outer and inner paths
(including literal inverse focus), four leaf children, and source graph
isolation. Native-only controls additionally compare actual scoped blank
node identifiers and distinct integer lexical terms. All 25 malformed or
out-of-profile variants are refused. The preceding exact public binary
rejects the new `sh:node` shape with exit 1 and an unsupported-predicate
diagnostic, before evaluating the fixture.

A cardinality-only late inner child reads a 64 KiB RDF term after both
the referenced node-kind predicate and an earlier active child already
failed. 255 invocations produce exactly 255 ordinary outer findings
within the shared 16 MiB lexical budget; the attempted 256th invocation
refuses with a byte-budget error and unchanged HEAD. Deterministic native
cancellation during the second nested child-value evaluation also rejects
without partial reports; eager and disk retry the same pinned graph and
reproduce the exact prior findings.

The existing guarded-write fixture exercises actual authenticated managed
HTTP preview and recorded writes, not only mock reports. The failing
address reference is present only in another graph; preview and recorded
rejection return the same one outer finding, with no HEAD/data changes
or rejected request receipt. A complete address in the selected graph
is accepted with three inserted triples and the exact committed durable
receipt and full N-Quads model. Native CLI guarded rollback, stale version
refusal, live graph scope, and actual installed SDK read/authorization/
deadline scenarios also passed.

Reproduce the focused independent oracle on the candidate:

```bash
make -j2 all test
PYTHONPATH=python:tests python3 tests/shacl_node_reference.py build/triplebit \
  --jena-home /path/to/apache-jena-5.4.0
PYTHONPATH=python:tests python3 tests/dataset_cli.py build/triplebit
PYTHONPATH=python:tests python3 tests/http_service.py build/triplebit
PYTHONPATH=python:tests python3 tests/javascript_sdk.py build/triplebit
```

## Exact functional evidence

Local Linux source candidate `3ffbcf9acdf5173f3ed87042d16275bf36f9d737`,
tree `f0ee4caf878c6d799bdf1328790bb7a2e8b76c04`, extends public source
`0e015604ccae3538b08f9e55cb577cd7afe65153` (GROUP BY EXISTS/NOT EXISTS).
Native SHA-256:
`f4391539ed18747133bd7582c42a41bb724dd673328bec41ebfc1a37d098905c`.

The exact combined build used normal Make flags (`g++ -O2 -std=c++20
-Wall -Wextra -Wpedantic` and normal target include/thread/dependency
flags). Only three existing objects were reused, digest, RDF value and
regex, with exact dependency bytes, existing compiled hashes, identical
Makefile and independently recorded predecessor object plan. The other
27 translation units compiled afresh; every target relinked. Local
reuse-manifest SHA-256
`0cf7e56e14023eb9e00212cb1de2e085fc35a778f82a6357e6420f0b173c9cc1`;
dry-run command manifest SHA-256
`d03b79df01dc76d4410a110f8be901d40d18d722422909ef25659ddbb445d68d`.
The sequential functional gate maintained at least 4 GiB workspace
headroom before each shell gate; no performance benchmark or retiming
was authorized.

| Actual gate | Exit | Raw local log SHA-256 |
|---|---:|---|
| `native` | 0 | `edb615ddbd03cb3f51073a55c6c80f3d5e25786bec28682383bad3f4c000a833` |
| `baseline-negative` | 1 | `c55dad83783e9589ee10a59a383579df21caa0e072c20de6cccf0b9315d7d6d2` |
| `new-jena` | 0 | `34c1216467324ac3ae8fd51918bf3a6bd623a6735e8d04cfd968143a49cee483` |
| `disjoint-jena` | 0 | `7cb316a4c6a11469edfcfdaaf6f504595a27b4ccd95a87c4485c3971868f1553` |
| `qualified-jena` | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| `not-jena` | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| `and-xone-jena` | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| `or-jena` | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| `dataset-cli` | 0 | `96877cf697279c03c623772a7fc8aacd86ad059df93fa1c0a9767c84829ead38` |
| `rdf` | 0 | `aa9244ddbbaec256f70e53f147a1e704f347befb136edca61271f75659f0d4f8` |
| `group-key` | 0 | `8f93ae9ad740a4bc3352277877196b2476ed221ca8266bb3c1e5001843914072` |
| `path` | 0 | `741f1cb8071b72a3bea902ec56b96a0a1e4786457f360325a3a5ff89a5f9deb1` |
| `python-http` | 0 | `989d9ab0f23c1bdb2561039baff0b96d4e3e8481c6acd89c5f3a8abd90201e8a` |
| `node` | 0 | `cb00aa1f1e50dc885dc064f382615153c4911b4820b75942f197a79428678867` |
| `java` | 0 | `5fb49a8ca28d3472a33b7e1f17be3fd8ba7f3c35491daac3cba7efa0d1804297` |

The baseline negative is the expected refusal of the previous public
binary, not a failed candidate test. All 14 candidate gates exited 0.
The prior qualified sibling reference gate continues to use the explicit
typed-reference equivalent recorded in the
[sibling qualification](p4-shacl-qualified-disjoint-qualification.md),
with original native fixture retained and original Jena shape-discovery
exception already documented; no new Jena divergence occurred in the
node fixture. Prior logical/qualified Jena findings: OR 13, AND/XONE 29,
NOT 15, qualified 9 and sibling 7 (controlled typed equivalent).
GROUP BY EXISTS/NOT EXISTS retained 18 exact direct/BIND ordered typed
cases in both native readers and Jena 5.4.0. Zero-length property-path
regression ran 28 cases across native memory/disk and HTTP memory/disk.
The broader earlier reference results retain their own scope and caveats.

Java used the local JDK21 compiler module targeting Java 17 and the
pinned, hash-verified dependencies; the selected four SHACL decoder
unit tests all passed. A new local JAR contained exactly one byte-exact
LICENSE and NOTICE and actual installed GROUP key, SHACL and update
preview fixtures passed, including authorization and blocked-reader
deadline. Artifact SHA-256
`303e3c1a3f0efdbed876948e2cc973fb6ba706d8129b4057d5e46e92e8fef52b`.
Maven was unavailable; this is not a Maven lifecycle, hosted platform CI,
published release/package or production acceptance result.
