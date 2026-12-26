# Bounded qualified SHACL sibling exclusion qualification

This is post-v0.14.0 source correctness evidence, not a package,
performance comparison or full SHACL conformance claim. The
[qualified cardinality profile](p4-shacl-qualified-cardinality-qualification.md)
now accepts true for qualifiedValueShapesDisjoint, retaining the exact
supported direct/inverse property paths, bounded targetless
datatype/node-kind/class leaf shapes, unsigned bounds and typed reports.
The [SHACL 1.0 sibling definition](https://www.w3.org/TR/shacl/#QualifiedValueShapeConstraintComponent)
determines the sibling set from every shapes-graph parent referencing
the property rule, then its children's qualified leaf resources,
excluding the rule's own leaf resource. This is a static set; parent
and sibling property target/activation do not suppress membership.
A directly targeted rule with no parent has an empty set. A valid
deactivated referenced leaf conforms, and thus excludes a value.
An absent/false disjoint parameter retains the earlier counting behavior.

The compiler validates all declarations before gathering each union,
deduplicates by exact resource and enforces at most eight distinct
other leaf resources per rule (including across different parents).
Duplicate property declarations referencing the same leaf do not
consume more slots. The compiled set borrows immutable strings in
ordered-map nodes; the move-only schema preserves those node addresses,
so it avoids copying long resource strings for each rule. No general
recursive or nested leaf shape, complex path or other unsupported
constraint is added. Each value is counted only when its own leaf
matches and no sibling leaf matches. All active conditions of own and
siblings execute through the same shared budget/cancellation matcher,
even after the outcome or a count threshold is known. A processing
failure aborts, never converts into an ordinary count result. The
existing public enum/header, wire envelope, SDK product decoders,
expected resource/count/bound fields, graph/version scope and guarded
rollback contract are unchanged.

## Independent exact native oracle and reference limitation

The [fixture](../../tests/shacl_qualified_disjoint_reference.py) gives
explicit expected counts: a multi-parent Q with a duplicate own
resource and a duplicate sibling resource, including one disabled
parent/property; a second true sibling qualified rule; a false
control; a directly targeted true/no-parent control; an unrelated
parent with an overlap that must not leak; a deactivated outer rule;
deactivated own and sibling leaf cases; and single inverse property
path with sibling defined on a different direct path.
The original untyped full fixture is validated against those
seven exact findings (three qualified minimum, four qualified
maximum) using native eager and disk readers, including independent
count/bound/expected resource, source/focus/path, explicit parent
message and original inverse blank path identity. No native case
or assertion was removed.

The first actual independent Jena 5.4.0 reference run of that original
untyped fixture **failed with exit 1**, because sibling conformance in
QualifiedValueShape.conformsSiblings called VLib.validateShape with a
null Shape. [Original failure log](fixtures/shacl-disjoint-new-jena-initial-failure.log)
(raw SHA-256 `ab4e33897a05a5041580d5012760583c16d165a5631a0cde7093fffe453e8278`;
checkout prefix removed only, public SHA-256
`0d075ab49e453cc7a5b61a37f77a1c483b91b3de2dca583f5f917e5acdd8069d`).
This is not a parity pass or ordinary SHACL violation.

It was isolated with a minimal valid synthetic shape graph (SHACL
prefix omitted here for readability):

```turtle
<urn:A> sh:class <urn:ClassA> .
<urn:B> sh:class <urn:ClassB> .
<urn:q> sh:targetNode <urn:f> ; sh:path <urn:p> ;
    sh:qualifiedValueShape <urn:A> ; sh:qualifiedMinCount 2 ;
    sh:qualifiedValueShapesDisjoint true .
<urn:s> sh:path <urn:p> ; sh:qualifiedValueShape <urn:B> ;
    sh:qualifiedMinCount 0 .
<urn:parent> sh:property <urn:q>, <urn:s> .
```

Data: f/p links a, ab and b; a has class A, ab both A and B,
and b class B. Native exact minimum failure has count 1, bound
2, expected A. Jena throws the same null-Shape exception when
the sibling property and its parent are targetless; adding explicit
NodeShape types for A and B yields exactly that standard finding.
Explicit all-shape types and directly targeting the sibling also
make the minimal reference execute. The targeted-parent diagnostic
variants produce duplicate Jena finding nodes (direct and parent routes
to Q); these were not counted as equivalence. The raw
[isolation log](fixtures/shacl-disjoint-jena-isolation.log) retains all
eight variant outputs/exception, SHA-256
`d705c354020692cd40970a43bff18823f4b3e2adf9dd6e89296b29b247c90818`.
No blanket assessment of Jena follows from these controls.

For the full fixture, adding **only** the explicit type declaration
C a sh:NodeShape to the leaf referenced exclusively by the disabled
parent/sibling property is enough to make Jena parse its reference.
Explicit all-leaf types also execute. The actual
[full typed diagnostic log](fixtures/shacl-disjoint-jena-full-leaf.log)
retains the two variants, SHA-256
`cc50189015035a11fe5919b1813d722cdcb2a26b687e81de064cb3148a5a32da`.
Under W3C SHACL 1.0 [§2.1](https://www.w3.org/TR/shacl/#shapes)
a resource can be a shape by being a constraint subject or referenced
shape, independent of an explicit type declaration. Under §4.7.3 the
sibling set includes all referencing parents, independently of
deactivation. The explicit C type adds no target, path or constraint
and changes no sibling resource. This supports classifying the
observed exception as a reference shape-discovery limitation rather
than a reason to reject the valid untyped native fixture.

The reference fixture now leaves the untyped native checks unchanged
and creates a separate full, semantically equivalent shapes graph
adding only the C type. Native eager/disk independently verify all
seven exact findings/counts/bounds on that variant too, before Jena
5.4.0 matches all seven standard outer tuples, normalizing only the
known inverse-path blank ID. No original fixture retry or product
semantic adjustment was made. Thus the honest result is
**7 exact on both native variants; Jena original untyped exception,
7 exact on the independently validated explicit-type variant**.
The previous qualified non-disjoint reference still matches nine
findings, plus 27 malformed profiles; two earlier exclusions
(no longer errors for supported true) were replaced by genuine
orphan/complex-path true profiles. All previously malformed forms
remain rejected.

## Cap, cancellation, budget and actual guard verification

A separate cap fixture with eight distinct others and nine duplicate
property references to one sibling conforms. Nine distinct siblings
in one parent and a nine-resource union spanning two parents each
refuse compilation; an unsupported nested leaf in a disabled sibling
also refuses. Both cap failure and guarded write refusal preserve
the prior HEAD. Named graph isolation proves assertions in an
archived graph do not supply or exclude live values. Native
deterministic cancellation includes a true qualified property with
a sibling leaf, exact prior qualified count/bound and all earlier
logical rules.

The budget fixture has 64 x 65,536-byte values and four leaf
conditions each (own false, first sibling true, last sibling two
class checks false) at precisely the shared 16 MiB lexical work cap.
The zero qualified count conforms to both zero bounds. Increasing
only the last value by one byte causes a late processing refusal
despite exclusion already determined; HEAD unchanged and unrelated
graph insertion not published. Both readers return exact at-cap
reports. This confirms no sibling short-circuit or early threshold
exit.

Real managed HTTP and both other SDK fixtures return an existing
qualifiedMinCount result for an excluded value, exact expected
resource/count/bound, operator authorization and stale-version
errors. Existing unsigned decoder cases and wire shapes remain
unchanged. On actual recorded guarded HTTP, adding the sibling
class to the sole A value now excludes it, so preview and guarded
write return the exact count=0/bound=1 finding, no rejected receipt
and exact unchanged full N-Quads/HEAD. A distinct accepted write
adds one overlap value (not counted) and another graph's triple:
four exact inserts, exact receipt and final N-Quads. All previous
qualified and logical guard controls persist.

## Exact local Linux candidate and gates

Public base `03e0d3c00bdb773a3fe68cd45b0c1ebf0637431e` tree
`744274c7903572a397af511f943aa75c8b3df42d`, standalone static
candidate `04c2dd01c9211b0b9deeb8fd095400aa1fcbe6f1`; rebased
`fb05fd7d2e3c9c7b0cf31a85b5b34db806a6049b` tree
`24aa0de28cedc16fe0ecc96c9f747d2b2af04fb3`. Independent qualified
CLI SHA-256 `38dbbf13de1955bcc5cbdc2079a8da1f6a3ae2a79fcc1c188f376bca6a6b34e2`
actually loaded the new fixture, then failed validation with exit 1,
no stdout and unsupported disjoint true; log SHA-256
`7c2845c13cc72ba6b923add4d34623641640ad228468f6624c48bf0c4a5624ba`.
Preflight available 4,911,600 KiB exceeded the functional-only
4 GiB guard, not the separate 5 GiB performance benchmark guard.
There was no performance test or benchmark guard change.

The prior native and test object dependency bytes and Makefile/flags
were verified. Precisely 28 object/dep pairs copied from the
qualified clean build, two affected TUs recompiled (src/rdf/shacl.cpp
and tests/engine.cpp) and affected binaries linked. Dependency/object
manifest SHA-256
`fca2cabd0ed205ca058cd7fbb57c27455c73cc2cf7f2bc74360e529785672170`,
dry-run SHA-256
`7192f1791df1511c38b0fda291985511fb9b5158abdaa102a03a7adcb62bcf4d`.
Actual full native build log confirms exactly two rebuilds. Fresh
CLI SHA-256
`50e9a04c66cb0735f487b2d2d68c2fa6d36167c5cab20998872029b4d997df68`.

The above controlled reference-only fixture correction was committed
as `c44679858d12a911c81cc02f52de6b30aa64c8f4`, tree
`58b4febf460ce6f68c429449d5b00fc74fd86dfa`. Native source/includes,
Make/CMake and SDK product source are byte-identical to the compiled
candidate; the diff is only the separate Python reference fixture.
No native rebuild or original Jena fixture retry was performed.

| Actual gate | Exit | Raw log SHA-256 |
|---|---:|---|
| Full native Make all/test, two TUs | 0 | `6c8dcb59100bc1dac6cb249fd27c7f3f8202f11d5a460c951d8ac626576520b4` |
| Original untyped Jena exception | 1 | `ab4e33897a05a5041580d5012760583c16d165a5631a0cde7093fffe453e8278` |
| New original native + equivalent typed native/Jena, cap/guard | 0 | `7cb316a4c6a11469edfcfdaaf6f504595a27b4ccd95a87c4485c3971868f1553` |
| Prior qualified native/Jena | 0 | `49358ec2bcf17858af905f21bc6602324b5ef652efa93665a7072aed9edb725e` |
| Prior NOT native/Jena | 0 | `b688c0f53337c7df30b367c4d12556d5d4699f14f84058d8532e70b99aa02616` |
| Prior AND/XONE native/Jena | 0 | `24523991aabf03375cbcf57a96f19120b2911a6aa0bc92a72dab5d19437cd72c` |
| Prior OR native/Jena | 0 | `d7fa01efad12d049e07f55bbc2da8495ad86f90c4bb6cc8a4dba1f8b63ae2ed2` |
| Full dataset CLI | 0 | `047e5e457c00225c4adc6b65043d5327a0dc05e6625f4227851fb26ad5096eab` |
| Full RDF semantics | 0 | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Path 49 variants × four native/HTTP modes | 0 | `29022720aa3fb2f0a07d6e870d1dcd91f27f6edbdba6e136be974b4660cb3a51` |
| Full actual Python HTTP/API/SDK | 0 | `fb8323413057b3775f12d649c6931fe6371422ebfa903df38535071df4c74e9b` |
| Full actual Node.js SDK | 0 | `d34772e19f389730ddf3fd17beb1173fbed97f2f224e26680f47554db9dc153b` |
| Direct JDK selected decoder unit and actual packaged SHACL/preview | 0 | `3d7fbc44f7bd3997682cf2cd9d3577f2c24180639a3d3b153c7536fb99fc7e7e` |

Full actual Python confirms the separate operator lease lifecycle
regression, recorded deadline shutdown/reaping and new guard/model.
The selected Java decoder suite passed four of four; direct JDK
package fixture includes exact LICENSE and NOTICE, with fresh JAR
SHA-256 `56444984c7ae069def970b221f390800fd371256ec6177ed328c2dc64e6e15dd`.
Uses the previous [focused JDK adapter](fixtures/shacl-logical-java-direct.py);
no full Maven or Java API release qualification claimed. All native
and SDK functional gates are exact; the one original reference
exception remains visible. No product result or threshold was relaxed.
All inputs synthetic; no Mac-hosted or production certification.
