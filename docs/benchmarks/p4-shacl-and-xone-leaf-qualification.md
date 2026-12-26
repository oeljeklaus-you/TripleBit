# Bounded SHACL leaf conjunction and exclusive choice qualification

This is post-v0.14.0 source functionality, not a package or full SHACL
conformance claim. It extends the previously qualified
[bounded OR profile](p4-shacl-or-leaf-qualification.md) with
[SHACL 1.0 AND](https://www.w3.org/TR/shacl/#AndConstraintComponent) and
[XONE](https://www.w3.org/TR/shacl/#XoneConstraintComponent)
over the same two-to-four-member list grammar. Each member is a distinct,
defined, targetless leaf node shape with only nonempty conjunctions of
supported datatype, node-kind and class checks. A property or node shape
may use these logical components simultaneously, including shared list
heads. Nested logical branches, recursive shapes, target-bearing,
property/path, unsupported member rules and member report annotations
are rejected, even if deactivated. Otherwise-valid deactivated members
conform. No new storage, inference, query planner or policy semantics.

All the members must conform to AND; exactly one must conform to XONE.
A branch counts once, regardless of the number of its matching
individual conditions. Each active member and condition is checked,
even when an earlier result already determines the logical outcome:
actual processing failure must stop validation. Class closure, stop,
step and lexical work use the shared pre-existing budgets. Outer values
which fail each component produce only one finding for that component
with original source, focus, path, value and RDF list head; no leaf
findings. The OR rule behavior, ordering and ordinal remain unchanged.
The enum appends And and Xone and each SDK recognises both new kinds
through the existing strict resource-list-head fields; old decoders
reject unknown kinds. Guarded write rejection remains atomic.

## Exact independent semantic and resource fixtures

The local [fixture](../../tests/shacl_and_xone_reference.py) includes
a four-leaf truth table with zero, one, two, three and four members
conforming; explicit same-list simultaneous OR/AND/XONE, reversed
member order, class subclass closure, multi-check leaf conjunction,
deactivated leaf and parent, node/literal and property focus, absent
path value, named graph isolation and two anonymous logical list heads
with original typed blank value. The independent expected findings are
explicit per shape and value, not derived from engine output.

Apache Jena 5.4.0 and native eager/disk produce the same 29 outer
finding tuples (12 AND, 16 XONE, one OR); list heads and parent messages
are asserted by native separately. No independent reference disagreement
was observed in this fixture. The old OR native CLI
`7b9dc8404b6adf075fd072cd3a95b403f1c3e470e48bf7cb15f1bb460a30823b`
actually rejected the same newly installed shapes with exit 1, no
report and unsupported sh:and (baseline negative log SHA-256
`1b9ef21521a4d56f9590bf1824506f36ea126e072048854769b5c7c1012cc042`).
The prior OR reference remains 13 exact findings and 15 rejected
malformed profiles.

32 new invalid profiles are refused, including duplicates/short/oversized
lists, cycles, undefined/literal members, malformed deactivated parents,
nested logical members and unsupported member constraints. Two independent
64 KiB-value budget fixtures prove late processing refusal: 32 × 8
leaf checks × 65,536 bytes equals the existing 16 MiB bound, with 32
outer findings. Increasing only the last value by one byte fails instead
of returning an ordinary nonconformance report. For AND the first leaf
already fails; for XONE two middle leaves conform before the final leaf.
The 32 findings are below the separate report budget. Both readers
return exact same reports at the bound; failed guarded update preserves
HEAD and does not insert another graph. Cancellation is exercised with
all three logical components on an early-sorted outer shape, with a
deterministic second-focus stop, pre-cancel stop, and exact subsequent
read at both reader budgets. Existing protected shape graph rules and
version fences are unchanged.

Actual managed HTTP reports verify both new kinds independently, exact
graph/version and operator authorization; malformed/absent list heads
are rejected by all three SDK decoders. Two separate actual recorded
guarded update rejections produce only AND and only XONE respectively.
The archived class assertion cannot make the live data conform. The
original head, exact N-Quads and absence of rejected write receipts
are verified. A distinct accepted two-graph update commits exactly
three triples with the exact receipt and final model, while earlier
OR guard tests remain exact.

## Standalone source gate and preserved adverse outcome

Original public base `716a14e5187d402318bd9e609d2762cecd8d35fd`;
candidate `8d6057ee6e3ae748f22db0d1ef55420005a81593`, tree
`820fa455f304c6f3dc31fd7dc4a94d9453c9b159`. The public enum change
necessitated a clean native Make -j2 build of all 30 translation units.
Fresh CLI SHA-256
`6362694c35b6f0336392cc63998ed04def246942c76e70140a5fe2d24452885e`.
No old object reused for this standalone build.

| Gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Full native Make all/test | 0 | `846538d5149bf8c3811235763d823b4b3ffe84ccd859240937b65487c46af0d3` |
| New native/Jena fixture | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Previous OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full dataset CLI | 0 | `5be05bd29fe728f92a94a845e87769b018da289b2bb66da517d8d66b0da79465` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `65041e885aad94b1bb66d570f476ea256432aca6fa09286826305ae1252bb0f7` |
| First full Python HTTP (shutdown marker wait failure) | 1 | `29005e20fbd87a98c2be2ad7cc9c58a3a91bc235ab3d303d79e109353747bd30` |
| Exact targeted recorded-deadline fixture, baseline | 0 | `944711ef106a650e9c08d0ef56519f62c12ce047770677adb2d9c0c4c5111f19` |
| Exact targeted recorded-deadline fixture, candidate | 0 | `944711ef106a650e9c08d0ef56519f62c12ce047770677adb2d9c0c4c5111f19` |
| Focused actual managed HTTP OR/AND/XONE and guard | 0 | `5f3150f8431e34906d1a43ad450ecb0df79e2216b7ebb21a50e56a34a080dcbf` |
| Full Node.js SDK | 0 | `43e8d30cda415e6ce21833272b6cfcdd1819f115389dd58e2ec9087c86d2ec63` |
| Direct JDK selected decoder unit and packaged real SHACL/preview | 0 | `589302234bf1d322f158393f6a304d9db2a5698c37deefea5b146ebaa139301f` |

The first full HTTP run stopped in unchanged
`tests/recorded_write_execution_timeout.py:233` at the final shutdown
fixture: the asserted 3-second wait for the test-only admitted-native
child marker expired before the file appeared. It had not reached the
new logical checks. Preserve the [first failed full log](fixtures/shacl-logical-first-http-marker-failure.log.gz)
(checkout prefix removed only; normalized raw SHA-256
`1a7e7097ff972e3fce9deae67e8dd5aa01ae529a9402746d5bbf13b49f031ad4`,
gzip SHA-256 `4a036375322f6c8d22556dc5eff3ca614a457170b9cb2c0fd92b64366ca162c3`).
The exact targeted same unchanged fixture ran subsequently once against
the old and the candidate binaries, with identical passing logs
(native pre/post publication, exact R/T/staged replay, process reaping
and shutdown). The first full-context failure was not reproduced;
its root cause is not established, so no deadline, test assertion or
product behavior was modified to conceal it.

The [direct focused Java adapter](fixtures/shacl-logical-java-direct.py)
checks the already-present pinned Jackson/JUnit SHA files, uses the
available JDK21 compiler module with source/target17, runs the
three ShaclReportTest decoder tests (3/3 passed), builds a new JAR
with exact project LICENSE/NOTICE and exercises canonical real
`shacl_report` normal, blocked, repeat and preview fixtures. Its SHA-256
`f8d72d69600a2e2b6b51622fd12499ee0adc4d2ae70d2587fec3ec4bc7fbf944`;
place it in `build/` with sibling pinned dependency directory to run.
Standalone JAR SHA-256
`eac048b2737bcc1578e0a2cb34cc7515b301a337c9dd029b5e6f49eb9fff532f`.
This is selected Java source/runtime validation, not a Maven,
Java17 API-level or full-suite claim.

## Latest integrated source gate

The independent candidate was then cherry-picked onto exact public
checkpoint diagnostic base `3df1a4a43427be919e728f2ac0a9a00983f18855`,
resulting in `7f7aeb5178275453103bfb12223fed84ca73ac5a` tree
`175920f445aa59994fee97d1182d38548242bc08`. Auto-merge of the CLI and
dataset CLI fixture retained both code changes. The common header and
Makefile are byte-identical to the qualified standalone logical build.
Every recorded source dependency was SHA-256 compared, allowing 27
object/depfile pairs to be copied; precisely three affected TUs were
rebuilt with the same Make compiler flags
(`src/storage/snapshot.cpp`, `src/cli/main.cpp`,
`tests/managed_recovery_rounds.cpp`). All affected native binaries
were freshly relinked. Dependency/object manifest SHA-256
`d16df538bfd759394f84f6181154b812a6e06905650bbf711ef9ab68c4b83e50`,
dry-run SHA-256
`79fcb0d54644c6e73995f77edeadee0ba9e329a8e16a020be26cdf074f155bac`.
The actual full compile log confirms precisely these three rebuilds.
Fresh combined CLI SHA-256
`b99dc384312690df5726d75deaf49f92450c0756d89be91e91fca5b746189863`.

| Gate on exact integrated binary | Exit | Raw log SHA-256 |
|---|---:|---|
| Full native Make all/test | 0 | `ddcb91d5ae2457ce488fdfb57433771425f97d9a98f8d62ddd6f018b7fc804c7` |
| Full dataset CLI (including checkpoint diagnostic controls) | 0 | `5be05bd29fe728f92a94a845e87769b018da289b2bb66da517d8d66b0da79465` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `f8cedac6cf718aca6ac586d60d83238254a57de5c3b678c4a042e0457a3a206a` |
| AND/XONE 29 exact native/Jena findings and 32 invalid profiles | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Previous OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full Python actual HTTP/API/SDK | 0 | `c7cb4969eb4997b1d47ff6c0057bdd67347fb771a4481f6071048f766929c3ab` |
| Actual focused Node.js SHACL/preview SDK | 0 | `cf620912ba7d866707f46bc0dfdfc180e0b6fa11e075b82b35d63fe9d56bee46` |
| Direct JDK selected decoder unit and packaged real SHACL/preview | 0 | `88846ccf52a0942c187cc6f347f148dfe3fb70baf5499b18764a741b55e1a1ab` |

The final full actual HTTP suite completed once, including the
previously failing recorded execution deadline shutdown fixture
(full native R/T/staged replay and reaping PASS), the old OR guard,
new independent AND/XONE guarded rejections/accepted receipt, and
all other API/SDK fixtures. The standalone failure is still retained
above; no causal conclusion is drawn about it. The combined JDK unit
selection passed all three tests and the freshly packaged actual
runtime fixture, JAR SHA-256
`053ba504ec7fa6026d2e906ff89689b57c8c75dcc3445e292e1b83ee7b0aaaee`.
No Maven or API-level claim.

This is bounded correctness evidence only; no timings from functional
tests are used as performance claims. Synthetic fixtures and the
specified reference profile do not establish broad SHACL conformance
or production certification.
