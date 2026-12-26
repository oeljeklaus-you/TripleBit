# Opt-in version-fenced receipt quota changes

This unreleased source adds an explicit compare-and-swap for a local
operator receipt quota decision. The old unversioned C++ API and CLI
remain available and unchanged.

The existing quota command applies to the latest catalog. An operator who
reviews the current usage and later launches an unconditional reduction
may inadvertently apply that decision to a different catalog, e.g. after
another recorded commit or operator decision. Reducing the quota does not
delete receipts, but may leave no admission headroom. The new option
lets the operator reject stale decisions:

```sh
triplebit dataset-write-receipts data/managed
# Read the version, counts and quota, then choose the intended new limit.
triplebit dataset-write-receipt-limit data/managed 1024 --expect-version REVIEWED_TOKEN
```

Only 1024 and 4096 remain supported. The reviewed nonempty catalog token
is compared against the actual HEAD while the existing publication lock
is held, **before** the same-limit fast path or any receipt-page staging.
A stale conditional call returns exit 4 (no stdout result or catalog
mutation); a matching same-limit call retains the same version.
A successful change publishes the existing quota policy and a new
catalog version. No on-disk format, lock order, receipt retention,
recorded replay/admission semantics, restore policy, HTTP mutation,
or SDK wire behavior was changed. See the
[operator receipt limit guide](../receipt-index-experiment.md).

## Verified real operations

The new native engine fixture and
[public CLI command-surface regression](../../tests/command_surface.py)
create private synthetic datasets, enable fenced receipts, set the
expanded policy, commit one recorded write, capture the reviewed quota,
and commit a second real recorded write. Both stale attempts (changing
4096 to 1024, and requesting the already-current 4096) reject. All
dataset files are compared byte-for-byte across those refusals. An
empty token, malformed/repeated/unknown option and invalid quota are
also rejected. Matching same-limit requests leave the exact file model
and catalog version unchanged. A current conditional reduction publishes
only HEAD; graph and receipt components remain byte-identical. A
repeated current no-op and stale same-limit request after that reduction
have their respective no-op/refusal results.

Both original recorded requests replay their exact prior receipts
without a new publication; lookup, reopened RDF and full structural
verification remain exact. The native fixture verifies two actual triples
and the CLI compares the complete two-line N-Quads export. Legacy
unversioned mutation and no-op still work. Backup from an explicitly
expanded source and restore into a new catalog retains both historical
receipts and exact RDF while returning to the default 1024 admission
limit. These are deterministic state-and-catalog tests, not concurrent
throughput or production qualification.

The exact previous public native binary rejects the new optional flag with
exit 1, no stdout, the old usage error, and an unchanged private source
file set. This expected negative documents the previously unavailable
operation.

## Exact local functional gates

The source candidate is
`267e26f4cf3d9f35946f1e79bb19ae7ba099cc1b`,
tree `89f2ddcdb19810a83ddf3876115f7a445372ba90`,
based on public `471d7c2fbf36695ef4ca340a54d7ab2277a5ad74`
(bounded reusable SHACL node validation). Exact candidate CLI SHA-256:

`5bcbceb15db40e27d76486eceb917315fc3cd38b8297bf2cb01044a6d350bf28`

The Linux Make build used the existing normal compiler/target flags.
Three existing objects (digest, RDF value, regex) were reused only after
matching compiled SHA-256, all dependency bytes and the Makefile against
the [qualified predecessor](p4-shacl-node-conformance-qualification.md).
All other 27 translation units were freshly compiled and affected targets
relinked. Object reuse manifest
`0cf7e56e14023eb9e00212cb1de2e085fc35a778f82a6357e6420f0b173c9cc1`,
dry-run command manifest
`d03b79df01dc76d4410a110f8be901d40d18d722422909ef25659ddbb445d68d`.
The dry run emitted one jobserver FIFO setup warning; all 27 expected
compile commands were present, and the actual build/test ran successfully
without any cleanup or modification of the predecessor. Sequential
functional gates retained the 4 GiB available-workspace preflight.
No benchmark or timing comparison was performed.

| Actual gate | Exit | Raw local log SHA-256 |
|---|---:|---|
| `native` | 0 | `94bf3a630a1235dbb189be9d4aac8f441ee54801b4dce1349acacc4d924a02df` |
| `baseline-negative` | 0 | `81ed3f38c3a22aa8388f3088b7527b11b86a49786aca17367c8952adb0bee306` |
| `command-surface` | 0 | `352a7c21b7aab361f11c62e56a1744d34b31a99c2966f2c7640a97509ede9b98` |
| `dataset-cli` | 0 | `96877cf697279c03c623772a7fc8aacd86ad059df93fa1c0a9767c84829ead38` |
| `node-jena` | 0 | `34c1216467324ac3ae8fd51918bf3a6bd623a6735e8d04cfd968143a49cee483` |
| `disjoint-jena` | 0 | `7cb316a4c6a11469edfcfdaaf6f504595a27b4ccd95a87c4485c3971868f1553` |
| `qualified-jena` | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| `not-jena` | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| `and-xone-jena` | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| `or-jena` | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| `rdf` | 0 | `aa9244ddbbaec256f70e53f147a1e704f347befb136edca61271f75659f0d4f8` |
| `group-key` | 0 | `8f93ae9ad740a4bc3352277877196b2476ed221ca8266bb3c1e5001843914072` |
| `path` | 0 | `53cf68029f9a3dddc3f9e0a2df6ac2616594a4c9b4bfb965c01bcbaa790a0d18` |
| `python-http` | 0 | `2693e7aaeed113ee895a97659b08004f43f9f0c4fb04c931c67bd764d89f1698` |
| `node` | 0 | `8a05c96b396e83f4dc7022e597ee7267a0956f1bb7159fc1887a5c7981ca52ad` |
| `java` | 0 | `a5c6bcef207be0b0d246d3c817cea5b1a26500ceb4b23e4d5618889e34437d17` |

All 15 candidate functional gates exited 0. The extra predecessor-negative
harness exited 0 because the predecessor's expected refusal (exit 1)
and unchanged files were verified. The full command-surface test passed
72 public commands and the bilingual inventory. Existing node, qualified,
logical and sibling SHACL reference gates passed with no new comparator
divergence; the sibling gate retains its documented equivalent typed
Jena reference fixture, not a blanket compatibility claim. GROUP BY
EXISTS/NOT EXISTS retained 18 exact direct/BIND cases on native eager/disk
and Apache Jena 5.4.0, and 28 zero-length path cases across native/HTTP
and eager/disk.

The local JDK21 compiler targeting Java 17 built a direct JAR with
hash-verified dependencies and exactly one byte-exact LICENSE and NOTICE.
All four selected SHACL decoder unit tests, actual installed GROUP-key
and SHACL reads, authorization and update preview passed. JAR SHA-256
`8f28e172f2742ee70c51784b59e9a7f20fcf54012f4d908b2d892b3d8277e0c0`.
Maven was unavailable; no Maven lifecycle, hosted CI, published package
or release is qualified by this local gate.
