# SHACL value and cardinality checks

The current S5 implementation supports an explicit subset of
[SHACL Core](https://www.w3.org/TR/shacl/) without external runtime
dependencies:

```sh
triplebit dataset-validate data DEFAULT '<urn:shapes>'
triplebit dataset-validate data '<urn:current>' '<urn:shapes>' --graph-memory-mib 8
```

The data and the named shapes graph are selected from one committed catalog.
Neither archived graphs nor triples in the shapes graph can satisfy a data
constraint. The supported subset includes IRI and literal [`sh:targetNode` targets](#explicit-node-targets),
`sh:targetClass` targets, node-to-property `sh:property` links, directly targeted property shapes,
one predicate IRI, a [single inverse path](#single-inverse-paths), a
[bounded flat sequence](#bounded-flat-sequences), a
[bounded flat alternative](#bounded-flat-alternatives), or a
[single-predicate repetition](#single-predicate-repetition), and single
`sh:minCount` / `sh:maxCount` bounds.
Bounds are non-negative base-10 `xsd:integer` values representable as
64-bit unsigned integers. Optional shape types and label/comment annotations
are also supported. At most 4,096 shape triples, 4,096 distinct
(focus, property shape) checks and 1,024 bytes per shape term are allowed.

### Deactivating a shape

The managed value/cardinality validator accepts one `sh:deactivated`
[xsd:boolean](https://www.w3.org/TR/shacl/#deactivated) per shape.
`true` skips that shape's target discovery and constraint checks, including
when it is reached through an active parent's `sh:property`. Absent or
`false` leaves it active. A child of a disabled parent can still be checked
via its own targets or another active parent. A closed parent still permits
the direct predicates declared by its property shapes, even if those shapes
are deactivated. This is the SHACL 1.0 explicit shape flag, not conditional
or per-constraint deactivation.

All shapes must still compile within the supported subset; malformed,
duplicate or unsupported constraints are not accepted just because a shape
is disabled. The graph and version remain pinned. The final-state commit
guard honors the pre-existing flag but does not allow an update to change
its protected shapes graph. The compatibility C++ cardinality-only API
retains its original strict scope.

The three synthetic conformance, independent-target and closed-parent cases
in `tests/shacl_deactivation_reference.py` agree on conformance and all
reported shape/focus/path/constraint tuples with Apache Jena 5.4.0, in both
eager and disk readers (0, 1 and 2 violations respectively). Run with
`python3 tests/shacl_deactivation_reference.py /path/to/triplebit /path/to/apache-jena-5.4.0`.
The CLI regression also checks malformed and conflicting flags, guard
rollback across graphs, and refusal to change protected shape flags.

### Explicit validation severity

The managed SHACL 1.0 profile accepts one `sh:severity` IRI per node or
property shape. Its explicit result severity is returned in the optional
`severity` JSON field, as an RDF IRI term, on its own findings. Standard
`sh:Info`, `sh:Warning` and `sh:Violation` and custom IRIs are supported.
Invalid values or conflicting severities are rejected during shape compilation,
including on deactivated shapes. An absent field means the SHACL 1.0 default
`sh:Violation` and retains backward-compatible report bytes/fields. A parent's
severity is not inherited by a child property shape.

These are **classification labels, not a policy to permit invalid writes**:
all findings still make this SHACL 1.0 report nonconforming, and the explicit
commit guard blocks the entire staged transaction regardless of severity.
The newer draft configurable conformance threshold is not implemented.
Severity bytes count against the report budget before copies. Python/Java/Node
accept only the optional IRI field and retain the existing report forms and Java
constructors. Native consumers rebuild header and library together; the
legacy cardinality-only validator retains its original subset.
See [SHACL 1.0 severity](https://www.w3.org/TR/shacl/#severity).

Verified locally with the full native engine, 71-command CLI, Apache Jena
5.4.0 (both readers, exact messages and explicit severities), synthetic
supply-chain example, installed minimal Python HTTP/SDK suite, Node SDK and
strict TypeScript, 65 JUnit tests against three real endpoints, and packaged
Java SHACL fixture. Node's ordinary 350 ms stale-response check timed out
once; ordinary scope/error checks now use a separate 3-second fixture while
the blocked reader still uses the original 350 ms test. Node and Java SHACL
fixtures passed the rerun. No product timeout or write policy was changed.

### Explicit validation messages

The managed SHACL 1.0 profile accepts `sh:message` on node and property
shapes. A message is an RDF string or language-tagged literal. If the
shape produces findings, its explicit distinct messages are copied to
**each** finding in the optional `messages` JSON array, ordered by canonical
RDF lexical form. Node messages are not inherited by child property shapes;
no messages are generated automatically. Language tags and literal escaping
remain RDF terms, not translated or interpolated templates. A shape without
explicit messages preserves the existing wire fields. The Python SDK returns
an immutable tuple (empty for an old report); Java returns an immutable list,
and the Node SDK exposes an optional frozen array. All three reject malformed
message fields. The pre-existing Java constructor remains available.

Messages do not alter conformance, severity, shape selection, or atomic
checked-commit behavior. Malformed messages fail shape compilation, even
on deactivated shapes. Each copied message and its string allocation counts
against the existing 4 MiB validation report budget before copying. The legacy
cardinality-only API retains its original constraint scope. This follows
[SHACL 1.0 declaring messages](https://www.w3.org/TR/shacl/#message) within
TripleBit's documented subset; it is not SHACL 1.2 or a general form API.

The native `ShaclResult` gains a `messages` vector, so C++ consumers must
rebuild against the new header/library together. The independent Apache
Jena 5.4.0 comparison in `tests/shacl_deactivation_reference.py` verifies
conformance, exact result identities and explicit message sets for both
readers, including a disabled parent, an independently targeted property,
and a closed node. CLI tests also exercise guarded rollback and the
replicated-message report budget. The local regression passed the complete native engine,
71-command CLI, installed minimal Python wheel HTTP/SDK suite (optional RDF
parser excluded), Node SDK and strict TypeScript fixture, 65 JUnit tests
including three real service endpoints, and packaged Java SHACL fixture.
The full HTTP suite passed on a serial rerun after an unrelated 350 ms graph
export timeout; no timeout or product policy was relaxed.

### Non-validating property form metadata

Four [SHACL 1.0 non-validating characteristics](https://www.w3.org/TR/shacl/#nonValidatingPropertyShapeCharacteristics)
are accepted on property shapes in the managed profile: `sh:name` and
`sh:description` (string or language-tagged literals, including multiple
language values), one finite integer or decimal `sh:order`, and one IRI or
literal `sh:defaultValue`. They are ordinary stored RDF in the shapes graph,
not additional constraints, field ordering, UI generation, or write rules.
In particular a default value never satisfies `sh:minCount` and is never
inserted by validation or a guarded commit. Unsupported form grouping and
other unrecognized predicates remain errors; the metadata must be on a
property shape with a supported path. This narrow profile still rejects
malformed or conflicting single-valued order/default fields. The separate
legacy cardinality-only API is unchanged. The reference regression adds these
annotations to the three deactivation cases; Apache Jena 5.4.0 and both
TripleBit readers still report exactly 0, 1 and 2 violations.

### Bounded nested property shapes

The managed validator accepts acyclic `sh:property` links from property
shapes to other property shapes, up to four links along any shape path
(including any leading node-to-property link). For example an order may
have a shipment, whose container must have a bill of lading. A nested
property shape checks each value node of its parent as its focus, rather
than the original order. The parent's own cardinality and other
constraints are still checked. An empty parent value set contributes no
nested foci; use the parent's `sh:minCount` if the parent path is required.

The shape graph is compiled and validated before evaluating any data, even
for disabled or unreachable rules. Missing/non-property children, cycles
and paths deeper than the supported bound fail explicitly. An inactive
parent contributes no nested foci, while independently targeted children
may still be active. Each distinct (shape, focus) check is queued once;
duplicate witnesses consume the shared work budget, and the existing
4,096-check and report limits remain enforced. Results contain the actual
nested property shape and value-node focus and preserve explicit severity
and messages. Existing protected-graph and staged-transaction behavior
is unchanged. No recursive SHACL, arbitrary logical shape composition or
extension of the compatibility cardinality-only C++ API is implied.

The independent `tests/shacl_nested_property_reference.py` compares
conformance and exact result identities against Apache Jena 5.4.0 in
both readers for node-rooted property chains, including missing and
conforming children, empty parent paths and deactivation. It separately
documents a reference discrepancy: for a directly targeted property
shape with a child property, Jena 5.4.0 reports the original focus rather
than the actual value nodes. TripleBit follows the
[SHACL 1.0 property constraint definition](https://www.w3.org/TR/shacl/#PropertyConstraintComponent):
the child is checked on each value node, not on the original focus.
The direct-target regression asserts the expected value-node result
and also records the distinct Jena result; it is not counted as agreement.

### Bounded disjunction of leaf node shapes

**Unreleased source profile:** [SHACL 1.0 `sh:or`](https://www.w3.org/TR/shacl/#OrConstraintComponent)
supports a property or node shape with one RDF list of two to four
distinct defined, targetless leaf node shapes. An example is a customer
address field that is either a literal string or a resource belonging
to the selected data graph's Address class:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

<urn:AddressRule> sh:targetSubjectsOf <urn:address> ;
    sh:path <urn:address> ;
    sh:or ([ sh:datatype xsd:string ] [ sh:class <urn:Address> ]) .
```

Each branch is a nonempty conjunction of the supported
`sh:datatype`, `sh:nodeKind` and/or `sh:class` constraints. Multiple
class constraints within one branch must all hold. An explicitly
deactivated, otherwise valid branch conforms to every value; malformed
branch declarations fail compilation, including on deactivated parents.
Targets, paths, child property shapes, nested logical/recursive shapes,
other branch constraints and branch-level result annotations are rejected.
Lists must have well-formed, plain, acyclic cells and distinct members.
Node/property shapes that *use* the disjunction retain their existing
scope and other supported constraints. No path values is not a
disjunction violation by itself (use `sh:minCount` where required).

A value conforms if at least one branch conforms, but every branch is
evaluated for processing errors. A cancellation, budget refusal or graph
read error cannot become a successful report merely because an earlier
branch matched. Shared class/closure/step and 16 MiB lexical work limits
charge every evaluated leaf constraint, including successful checks.
Only one `or` violation is emitted for each parent-shape value that
conforms to no branch. Its original parent shape, focus, path, value,
and exact list head in `expected` are returned; no leaf findings are
added to the report. Validation pins the selected data/shapes graphs
and guarded commit failures preserve the entire earlier catalog.

The existing report envelope/version is unchanged. This is a new
constraint kind using the existing `value` and `expected` fields;
current Python, Node.js and Java decoders recognise it and require a
resource-valued list-head term. Older SDKs reject an unknown kind rather
than return an incomplete or mistyped report; upgrade client and server
together when adding these shapes. Native C++ consumers rebuild against
the new header/library. This is a restricted disjunction profile, not
general `sh:or`, arbitrary logical composition or recursive SHACL.
It is not a feature of the v0.14.0 download. See the
[bounded disjunction qualification](benchmarks/p4-shacl-or-leaf-qualification.md)
for independent and managed-interface evidence.


### Bounded conjunction and exclusive choice of leaf node shapes

**Unreleased source profile:** [SHACL 1.0 `sh:and`](https://www.w3.org/TR/shacl/#AndConstraintComponent)
and [`sh:xone`](https://www.w3.org/TR/shacl/#XoneConstraintComponent)
use the same bounded leaf/list grammar as the preceding disjunction.
Each component accepts one list of two to four distinct, defined,
targetless leaf node shapes with nonempty combinations of supported
datatype, node-kind and class checks. An outer node or property shape
may use several of these components together, including the same list
head, with each component checked independently. No nested logical
rules, recursive shapes, branch-level path/property/shapes, or other
unsupported leaf constraints are accepted.

For example, an inventory location can be required to be an IRI belonging
to the Warehouse class, or exclusively to one of two defined category
classes. This example gives each component its own list:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:LocationRule> sh:targetSubjectsOf <urn:location> ;
    sh:path <urn:location> ;
    sh:and ([ sh:nodeKind sh:IRI ] [ sh:class <urn:Warehouse> ]) ;
    sh:xone ([ sh:class <urn:Domestic> ] [ sh:class <urn:International> ]) .
```

Every value must conform to all AND members and exactly one XONE member.
Conforming members are **shapes**, not individual checks: each leaf
itself is a conjunction, and an otherwise-valid deactivated leaf
conforms. Zero or multiple conforming members violate XONE; any
nonconforming member violates AND. An absent property value contributes
no failing value (use minCount separately). No order-dependent
short-circuit is allowed: all active leaf checks consume the existing
shared validation budgets even when the logical outcome is already
known. Cancellation, graph read or processing-budget errors refuse
validation, rather than emitting a partial ordinary report.

Each failing component returns one outer `and` or `xone` finding per
value, retaining the original source shape, focus, path, offending
value and exact RDF list head in `expected`. No separate leaf-level
findings appear. Existing graph/version pin, guarded rollback, result
severity/message and conformance behavior are unchanged. The existing
report envelope/version stays unchanged and the current Python,
Node.js and Java SDKs recognise the two new constraint kinds with the
same strict resource-valued list-head field. Older decoders reject
unknown kinds; upgrade both sides before using new logical shapes.
C++ consumers rebuild with the current header/library.
This is a bounded leaf profile, not arbitrary SHACL conjunction,
exclusive-choice composition, general logical recursion or full SHACL.
It is not contained in the v0.14.0 downloads. See the
[bounded AND/XONE qualification](benchmarks/p4-shacl-and-xone-leaf-qualification.md).


### Bounded negation of a leaf node shape

**Unreleased source profile:** [SHACL 1.0 `sh:not`](https://www.w3.org/TR/shacl/#NotConstraintComponent)
accepts one defined, targetless leaf node shape (a named IRI or blank
shape resource, not an RDF list). The referenced shape uses the same
nonempty datatype, node-kind and/or class conjunction as the other
bounded logical rules. An outer node or property shape may also use
the supported OR, AND and XONE components. Nested negations, recursive
or other logical member rules, targets, property/path constraints,
other unsupported leaf checks and result annotations are rejected
during shape compilation, even for deactivated shapes.

For example, a relationship must not point to a retired asset:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:ActiveAssetRule> sh:targetSubjectsOf <urn:asset> ;
    sh:path <urn:asset> ;
    sh:not [ sh:class <urn:RetiredAsset> ] .
```

The value violates NOT exactly if it conforms to the entire leaf
shape. Any ordinary nonconforming condition in the leaf therefore
makes NOT conform. A valid deactivated leaf conforms to every value,
so NOT fails for each value; a deactivated outer shape is not checked.
An absent property value contributes no NOT finding; use minCount
separately if required. Actual processing failures, cancellation,
class/read errors and lexical/work-budget refusals are propagated,
not negated into success. Every active leaf condition is evaluated
against the pinned graph using the same shared budgets.

One outer `not` finding is emitted per failing value, retaining the
source shape, focus, path, value and exact referenced leaf shape
resource in `expected`. No leaf findings are emitted. The report
envelope/version, graph/version scope and guarded rollback behavior
are unchanged. Updated Python, Node.js and Java SDKs decode the
new constraint kind and require a resource-valued expected field.
Old decoders reject unknown kinds; upgrade both client and server
before using these rules. C++ consumers rebuild with the current
header/library. This is only a bounded leaf NOT profile, not general
negation, arbitrary recursive SHACL, or full SHACL Core conformance.
It is not contained in the v0.14.0 downloads. See the
[bounded NOT qualification](benchmarks/p4-shacl-not-leaf-qualification.md).


### Bounded one-level node conformance

**Unreleased source profile.** [SHACL 1.0 node conformance](https://www.w3.org/TR/shacl/#NodeConstraintComponent)
checks each value against one defined targetless node shape. Unlike direct
`sh:property` traversal, a nonconforming referenced shape produces one
outer `node` finding per failing value, not the individual inner findings.
For example, reuse the address constraint for multiple customer records:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<urn:Customer> sh:targetClass <urn:CustomerType>;
    sh:property <urn:addressRule> .
<urn:addressRule> sh:path <urn:address>; sh:minCount 1;
    sh:node <urn:Address> .
<urn:Address> a sh:NodeShape; sh:property <urn:postalRule> .
<urn:postalRule> sh:path <urn:postalCode>; sh:minCount 1;
    sh:maxCount 1; sh:datatype xsd:string .
```

The outer node shape or direct/single-inverse property shape has exactly
one resource-valued `sh:node`. The referenced node shape must be targetless
and have a nonempty conjunction of supported datatype, node-kind and/or
class checks and/or at most four defined targetless leaf property shapes.
Each child has a direct predicate or single inverse path, no children or
references, and at least one supported term check or nonnegative u64
minimum/maximum cardinality. Inner messages, severity, targets, implicit
class targets, form metadata, list/logical/qualified constraints and other
nested predicates are not supported in this profile. Malformed definitions
also fail when disabled or unreachable. There is no recursive node
conformance, multiple `sh:node` parameters or arbitrary nested SHACL.

Deactivated referenced shapes conform; deactivated children contribute no
constraint. A missing child value set conforms to per-value checks but not
a positive minimum count. Forward paths from literals have no values;
inverse paths can match literal objects. Each active inner predicate and
each child value is checked even after ordinary nonconformance. The
validator streams distinct RDF terms and counts without retaining child
value sets, uses only the selected data graph, and shares cancellation,
class/step, lexical-byte and inverse-edge limits across all checks.
Processing errors and exhausted budgets abort, never become an ordinary
outer finding or allow a guarded commit. Outer reports use `constraint:
"node"`, `value` and `expected` (the referenced shape's RDF resource);
outer focus, path, optional inverse predicate, message and severity retain
their existing meaning. No inner detail graph is returned. This new result
kind requires a matching decoder, not a compatibility claim for older SDKs.
See the [exact local qualification](benchmarks/p4-shacl-node-conformance-qualification.md).

### Bounded qualified cardinality of leaf node shapes

**Unreleased source profile:** [SHACL 1.0 qualified value shape cardinality](https://www.w3.org/TR/shacl/#QualifiedValueShapeConstraintComponent)
supports one defined, targetless leaf node shape referencing a nonempty
conjunction of supported datatype, node-kind and/or class checks, and at
least one of `sh:qualifiedMinCount` or `sh:qualifiedMaxCount`.
These bounds count only distinct value nodes conforming to the referenced
leaf, not the total number of property values. Each bound uses the
existing nonnegative `xsd:integer`, unsigned 64-bit cardinality profile.
The outer shape must be a property shape with a direct predicate or single
inverse path. `sh:qualifiedValueShapesDisjoint` may be absent, explicitly
false or true within the bounded sibling profile below. Nested/recursive
members, target-bearing or non-leaf members, other unsupported leaf rules
or report annotations, complex paths and malformed/orphan parameters
are rejected. Deactivation does not bypass shape compilation.

For example, require at least two approved suppliers among at most five
linked suppliers:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:SupplyRule> sh:targetSubjectsOf <urn:supplier> ;
    sh:path <urn:supplier> ;
    sh:maxCount 5 ;
    sh:qualifiedValueShape [ sh:class <urn:ApprovedSupplier> ] ;
    sh:qualifiedMinCount 2 .
```

A distinct RDF value node is counted once when its entire leaf conforms,
including a valid deactivated leaf. Missing property values give a
qualified count of zero. The ordinary cardinality rule remains independent;
several sibling qualified rules do not exclude each other's values when disjoint is absent or false. Both
qualified bounds share one complete evaluation per value, with no
threshold shortcut: cancellation, class/read errors and shared step/lexical
budget refusals are not ordinary mismatches and must abort validation.

Each failed qualified bound has one outer finding of
`qualifiedMinCount` or `qualifiedMaxCount` with source shape, focus,
path, actual matching `count`, required `bound` and the exact leaf shape
resource in `expected`, with no per-value field or leaf findings. This
count/shape payload is TripleBit's typed report enrichment; SHACL
standard reference findings identify the outer constraint and path,
not these extra fields. Inverse paths retain the existing path and
inverse predicate representation. All three SDKs enforce the new kind's
unsigned bounds, resource field and actual violation inequality.
Graph/version pins and atomic checked-commit behavior are unchanged;
older SDKs reject new unknown kinds, and native users rebuild header and
library together. This is a bounded qualified-leaf profile, not general
nested SHACL or full SHACL Core conformance. It is not part of v0.14.0 downloads. See the
[qualified cardinality qualification](benchmarks/p4-shacl-qualified-cardinality-qualification.md).


### Bounded qualified sibling exclusion

**Unreleased source profile:** when `sh:qualifiedValueShapesDisjoint true`,
the supported qualified property rule counts values conforming to its
own leaf and not conforming to any sibling leaf. Following SHACL 1.0
[§4.7.3](https://www.w3.org/TR/shacl/#QualifiedValueShapeConstraintComponent),
the sibling set is the union of qualified leaf resources from the
`sh:property` children of **all** shapes-graph parents referencing this
property rule, minus its own leaf resource. A leaf resource is
deduplicated by RDF identity, not the referencing property's ID.
A directly targeted rule with no parent has no siblings. Unrelated
parents contribute nothing. Deactivated/unreachable parent or sibling
property declarations still participate in the static shapes-graph
definition; an otherwise-valid deactivated referenced leaf conforms,
and therefore excludes a matching value.

At most eight distinct other leaf resources may occur in the union for
one disjoint rule. A larger union fails shape compilation, even for a
disabled or unreachable rule. All referenced leaves must satisfy the
existing bounded profile; no general shape composition, recursive
siblings or complex property path is added. The sets are compiled in
deterministic term order; one value is counted for a rule only if it
conforms to the rule's own leaf and no sibling. Every own and sibling
leaf condition is evaluated with the shared cancellation, class, step
and lexical work limits. A refusal cannot be skipped after an earlier
failure or match, or after reaching a count threshold. All qualified
result fields and strict SDK wire forms are unchanged, as are version
pinning and guarded rollback. Absent or explicit false retains the
prior non-disjoint counting semantics.

For example, a catalogue property can constrain an exclusively
approved category and exclude overlapping quarantined values:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:Inventory> sh:targetNode <urn:Batch> ;
   sh:property <urn:ApprovedRule>, <urn:QuarantineRule> .
<urn:ApprovedRule> sh:path <urn:item> ;
   sh:qualifiedValueShape <urn:ApprovedLeaf> ;
   sh:qualifiedMinCount 1 ;
   sh:qualifiedValueShapesDisjoint true .
<urn:QuarantineRule> sh:path <urn:item> ;
   sh:qualifiedValueShape <urn:QuarantineLeaf> ;
   sh:qualifiedMaxCount 10 .
<urn:ApprovedLeaf> sh:class <urn:Approved> .
<urn:QuarantineLeaf> sh:class <urn:Quarantined> .
```

The restricted profile is not general SHACL Core conformance and is
not in the v0.14.0 downloads. See the
[sibling exclusion qualification and reference limitation](benchmarks/p4-shacl-qualified-disjoint-qualification.md).

### Single inverse paths

A property shape may use an incoming predicate with the
[SHACL inverse path](https://www.w3.org/TR/shacl/#property-path-inverse)
form:

    <urn:ManagerShape> sh:targetNode <urn:manager> ;
        sh:property <urn:ReportsShape> .
    <urn:ReportsShape> sh:path [ sh:inversePath <urn:reportsTo> ] ;
        sh:minCount 2 .

This shape counts subjects of triples that point to the focus through
the chosen predicate in the selected data graph. A triple from the focus
in the opposite direction does not count, and other graphs cannot
supply values. A focus reached by an objects-of target can be a literal;
blank nodes and IRIs can be the incoming subjects.

The path node must be blank and its single triple must give one IRI
operand. Nested or repeated inverse paths are not supported. In a
property-pair rule, an inverse path still compares against
the separately declared outgoing comparison property. An inverse child
does not grant an outgoing property permission in a closed parent shape.
Existing value constraints and cardinality apply to the resulting value
nodes. The selected graph and committed version stay pinned in read-only
validation; opt-in write validation sees only the same transaction's
staged graph and rejects the entire transaction on a violation or limit.

Inverse results report the original blank RDF term in path and additionally
name its stored IRI in inverse_predicate. Ordinary predicate-path report
fields are unchanged. Across a validation, inverse paths consume at most
200,000 matched edges and 16 MiB of returned subject tokens, including
successful checks. Budget exhaustion is an error, not conformance.
The compatibility C++ cardinality validator remains limited to its
original predicate-path profile.

The [pinned W3C inverse-path case](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/path/path-inverse-001.ttl)
also agrees on the focus, inverse predicate, source shape and cardinality
results when its explicit shapes are passed in the separate shapes graph.

<a id="two-predicate-sequences"></a>

### Bounded flat sequences

The managed validator implements a bounded subset of [SHACL sequence paths](https://www.w3.org/TR/shacl/#property-path-sequence):
a property shape may follow two to four steps in order within the same selected data graph.
Each step is an outgoing predicate IRI or a blank node with one inverse predicate:

    <urn:OrderEmail> sh:targetSubjectsOf <urn:contact> ;
        sh:path ( <urn:contact> [ sh:inversePath <urn:address> ] <urn:email> ) ;
        sh:minCount 1 ; sh:maxCount 1 .

The constraint checks the terminal values, not the intermediate contacts.
Two routes ending at the same RDF term count as one value. A literal may be
a terminal or an intermediate before an inverse step, but it cannot supply
an outgoing edge. Distinct terms are expanded once per step, and the same
term may reappear at a later step.
The shapes graph and other data graphs cannot supply any step. A sequence does not authorise its first
predicate on a closed node shape; declare that predicate separately if needed.

This profile requires a plain blank RDF list; an inverse member must contain
exactly one `sh:inversePath` with a predicate IRI. Other nested operators, longer
lists, malformed cells and cycles in the shape list are rejected. This is not
general SHACL path support.
The report retains the list head's RDF blank term as its path. The CLI
read-only validator and the opt-in final-state commit guard share this
behavior. Sequence, alternative and repeating paths share a per-validation budget of
200,000 matched edges and 16 MiB of RDF term tokens. Every step is charged,
including duplicate targets and literal intermediates. An incoming step also
counts toward the inverse path budget. Exceeding a bound is an error, not
conformance.
Synthetic outgoing and mixed-direction fixtures check predicate order and focus
against Apache Jena, normalizing its nested report representation. Both
managed readers retain the original flat list head. The legacy cardinality-only C++ entry
point remains unchanged.

<a id="two-predicate-alternatives"></a>

### Bounded flat alternatives

A property shape may take the union of two to four forward or simple inverse
predicate branches in the same selected data graph, using a
[SHACL alternative path](https://www.w3.org/TR/shacl/#property-path-alternative):

    <urn:ContactEmail> sh:targetNode <urn:contact> ;
        sh:path [ sh:alternativePath ( <urn:email> <urn:backupEmail> [ sh:inversePath <urn:addressOf> ] ) ] ;
        sh:minCount 1 .

All branches are checked, not just the first branch with a value. Equal RDF
terms count once even when reached through several branches, but every
matched edge is charged to the shared path budget. Incoming matches also
consume the inverse path budget. A literal can be the focus of an incoming
branch only. RDF term identity is not numeric value equality. The report retains the original blank path
node. None of the branches is implicitly permitted by a closed parent shape.
A guarded write sees its staged data and rejects the whole transaction on a
violation or when validation cannot complete within the budget.

This subset requires one blank alternative path node and a plain blank RDF
list of two to four branches. An inverse branch is a blank node containing
exactly one `sh:inversePath` with a predicate IRI. Longer lists, malformed
cells, cyclic lists and other nested path operators are rejected. Synthetic
fixtures check both the outgoing and mixed-direction union and original
report path against Apache Jena and both managed readers. The legacy cardinality-only C++ entry is unchanged.

### Single-predicate repetition

Use the [SHACL one-or-more path](https://www.w3.org/TR/shacl/#property-path-one-or-more)
to check all terms reached by one or more outgoing edges with the same
predicate in the selected data graph:

    <urn:ReachableParts> sh:targetNode <urn:assembly> ;
        sh:path [ sh:oneOrMorePath <urn:contains> ] ;
        sh:minCount 1 .

Multiple routes to the same RDF term count once. An IRI or blank node can
be an intermediate. A literal is a terminal only. The focus itself counts
only if a nonempty cycle reaches it. The report keeps the original blank
path node. The constructor must have one IRI operand and no additional
triples on the path node. Nested operands are not supported, and the
repeated predicate is not implicitly allowed by a closed parent shape.

The read-only validator and the opt-in guarded write share the forward-path
limit of 200,000 matched edges and 16 MiB of matched RDF term bytes per
validation. Duplicate witnesses and edges whose value was already visited
still consume the limit. Exceeding it fails the operation and does not
commit staged changes. The compatibility C++ cardinality-only profile
still accepts predicate paths only.

Use [SHACL zero-or-one](https://www.w3.org/TR/shacl/#property-path-zero-or-one)
for the focus and its direct values under one outgoing predicate:

    <urn:OptionalLink> sh:targetNode <urn:assembly> ;
        sh:path [ sh:zeroOrOnePath <urn:contains> ] ;
        sh:maxCount 2 .

The focus itself counts even if it is absent from the selected data
graph or is a literal. A self-loop contributes work but not a second
value; a two-hop value is never traversed. The one-IRI, plain blank
constructor and report-path rules are the same as for one-or-more.
The zero-length match consumes no edge; actual matching edges share
the existing budget, including self-loops. The property does not
automatically allow its predicate under a closed parent shape.

Use [SHACL zero-or-more](https://www.w3.org/TR/shacl/#property-path-zero-or-more)
for the focus and all terms reachable under the same single outgoing
predicate. Replace `sh:oneOrMorePath` with `sh:zeroOrMorePath` in the
example above to count an isolated assembly itself. As with zero-or-one,
the zero-length match uses the original RDF focus even if absent or a
literal, and adds no matched-edge work. As with one-or-more, each
reachable resource is expanded at most once, and every actual matched
edge is charged, including edges leading back to the focus. This
constructor has the same operand, graph, report and closed-shape limits.

#### Pinned W3C path reports

The Linux interoperability check runs five [pinned W3C cases](https://github.com/w3c/data-shapes/tree/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/path):
`path-sequence-001`, `path-alternative-001`, `path-oneOrMore-001`,
`path-zeroOrOne-001` and `path-zeroOrMore-001`.
It compares conformance, focus, shape, cardinality constraint and ordered
path structure against both the original manifest and Apache Jena. Eager
and bounded TripleBit reads use explicit data and shapes graphs, keep the
original path term, and leave the stored graphs and catalog unchanged.
This is evidence for these specific forms, not full SHACL path
conformance.

### Verify a specific catalog version

The read-only command opens only the selected data and shapes graphs,
including their committed WAL, under a single catalog pin. Use
`--with-version` to record the catalog and the exact graph names in a
validation report. Use `--expect-version` to validate the same catalog
only if it is still current:

```sh
triplebit dataset-validate data '<urn:orders>' '<urn:rules>' --with-version
triplebit dataset-validate data '<urn:orders>' '<urn:rules>' --expect-version "$version" --graph-memory-mib 8
triplebit dataset-validate data '<urn:orders>' '<urn:rules>' --expect-version "$version" --graph-memory-mib 8 --timeout-ms 5000
```

The optional positive --timeout-ms bounds cooperative read-only SHACL
validation including reader admission, selected graph replay, rule
compilation and focus checks. Timeout exits 1 without a partial validation
report. A stale expected version still exits 4; a completed report with
violations still exits 3. This does not change checked-write validation
or commit semantics. Authenticated HTTP operators can invoke the same
read-only validation via [the validation endpoint](http.md#operator-shacl-validation).

Either option adds `version`, `data_graph` and `shapes_graph` to both
conforming and violating reports. Graph names are raw IRIs; `data_graph`
is null for the default. Without these options the JSON is unchanged.
The workspace option applies per selected graph, while eager validation
remains the default. An unavailable selected graph is an error; an
unrelated damaged graph payload is not read.

An outdated token exits with status 4 and no report, before looking up
the selected graphs. This is an optimistic comparison with the current
catalog, not historical time travel: a commit or checkpoint on any graph
can invalidate the token. This does not change the transaction guard or
require all writers to validate their edits. C++ clients can use
`DatasetStore::validate_graph()` for the same pinned read.

### Explicit node targets

A [`sh:targetNode` rule](https://www.w3.org/TR/shacl/#targetNode)
selects an IRI or literal even if the term does not occur in the data graph.
Use a literal directly, rather than adding a relationship just to select it:

    <urn:ReviewRule> sh:targetNode "Review"@en ;
        sh:path [ sh:inversePath <urn:label> ] ;
        sh:minCount 1 .

This requires at least one selected-graph subject with the exact label
`"Review"@en`. A literal has no outgoing values, but it can have incoming
edges. The original RDF term is the report focus: numeric lexical forms
such as `"01"^^xsd:integer` and `"1"^^xsd:integer` remain distinct.
Explicit and relationship targets that select the same term share a check.
Blank-node identifiers are not accepted as explicit targets; relationship
targets can still select blank data nodes. The general read-only validator
and opt-in write guard share this behavior. The legacy C++ cardinality
wrapper still accepts only IRI targets.

### Explicit class/shape dual declarations

An IRI with both a direct `rdf:type rdfs:Class` declaration and an
explicit `rdf:type sh:NodeShape` or `sh:PropertyShape` declaration in the
selected shapes graph acts as an implicit class target. Its target instances
and their subclasses are discovered in the selected data graph using the
existing bounded class-target closure. Explicit targets are unioned without
duplicate checks; deactivation still skips the corresponding shape.
For example, an explicitly declared Order class/shape can require each
order (including a subtype) to have a reference without a separate
`sh:targetClass` declaration.

This is a bounded direct-declaration subset of SHACL 1.0 implicit class
targets, not general RDFS inference over the shapes graph. Untyped
class/rule combinations, blank implicit class identifiers and unsupported RDF
types or shapes-graph subclass statements are rejected rather than silently
ignored. The legacy cardinality-only API still rejects this extension. No
report format or SDK signature changes are required; the existing managed
guard validates the staged graph and cannot change the protected shapes graph.
The independent `tests/shacl_implicit_class_reference.py` compares exact
findings against Jena 5.4.0 for direct and subclass targets, overlapping
explicit targets, a directly targeted property shape and deactivation.

### Relationship targets

Use `sh:targetSubjectsOf` to validate the sources of a predicate and
`sh:targetObjectsOf` to validate its destinations. Each predicate selector
must be an IRI. The validator reads matching triples only from the selected
data graph and unions matching targets with the explicit node and class
targets, without checking the same property shape/focus twice.

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:OrderShape> sh:targetSubjectsOf <urn:hasSupplier> ;
    sh:property <urn:OrderDate> .
<urn:OrderDate> sh:path <urn:date> ; sh:minCount 1 .
<urn:SupplierTaxId> sh:targetObjectsOf <urn:hasSupplier> ;
    sh:path <urn:taxId> ; sh:minCount 1 .
```

Targets can include blank nodes. Objects can also be literals: node-level
value constraints apply to the literal itself, and its outgoing IRI paths
have zero values. These targets are available in read-only validation and
in the optional final-state commit guard, not as a default write policy.
At most 200,000 matched relationship edges are visited across selectors,
including repeat hits before deduplication; an exceeded limit is an error.
The original cardinality-only C++ entry point is unchanged.

### Value types

`sh:datatype` and `sh:class` work on a property value or directly on a
node shape's focus. The datatype check requires the exact RDF datatype and
a well-formed literal in the engine's supported lexical range:
`xsd:string`, `rdf:langString`, `xsd:boolean`, `xsd:decimal`, and
`xsd:integer` plus its bounded and signed/unsigned integer derivatives;
`xsd:dateTime` and the engine-supported `xsd:date` extension. Calendar
lexical forms use years 0001–9999, valid Gregorian dates, and offsets up to
±14:00. `xsd:dateTimeStamp` is not accepted as the exact `xsd:dateTime` datatype.
Plain strings are `xsd:string`, and language-tagged strings are
`rdf:langString`. A literal carrying the right IRI but an invalid spelling
or range is a violation. Other datatypes are rejected as unsupported,
not silently passed.

#### Timezone-required timestamp datatype

**Unreleased source profile:** `sh:datatype xsd:dateTimeStamp` accepts
a literal with that exact datatype IRI and a timezone-qualified
calendar spelling in the existing bounded years 0001–9999. Per
[XSD 1.1 dateTimeStamp](https://www.w3.org/TR/xmlschema11-2/#dateTimeStamp)
the timezone must be present: `Z` or a signed hour/minute offset through
±14:00. The same Gregorian date/day/leap, fractional second and
24:00:00 boundary checks used by the existing calendar parser apply.
The new check decodes literal escapes and handles XML whitespace at
the ends; stored RDF terms and report identities are not rewritten.
Wider years permitted by XSD 1.1 (including year 0000, BCE and beyond
9999) are **outside the bounded TripleBit profile**, not generally
ill-typed XSD. A violation here is a failure of this stated profile.

This extension is datatype-only: `xsd:dateTime` and `xsd:date` checks,
SPARQL temporal arithmetic and ordering, and the existing accepted
SHACL range parameter datatypes do not change. The new constraint
shares the same 16 MiB calendar/numerical lexical budget and existing
per-check, graph, report and cancellation boundaries. It is available
in read-only validation and guarded commits; the v0.14.0 download does
not include it. See the [timestamp datatype qualification](benchmarks/p4-shacl-timestamp-datatype-qualification.md)
for scoped evidence, including the high-precision case the pinned Jena
reference could not parse.

#### Floating-point datatype checks

**Unreleased source profile:** `sh:datatype` additionally accepts
`xsd:float` and `xsd:double` on node or property shapes. Exact datatype
IRI identity is required. The lexical check follows
[SHACL 1.0 DatatypeConstraintComponent](https://www.w3.org/TR/shacl/#DatatypeConstraintComponent)
and [RDF 1.1 XSD datatype definitions](https://www.w3.org/TR/rdf11-concepts/#xsd-datatypes),
using [XSD 1.1 float](https://www.w3.org/TR/xmlschema11-2/#float) and
[double](https://www.w3.org/TR/xmlschema11-2/#double) lexical grammar.
It accepts decimal mantissas, optional signed exponents, signed zero,
`INF`, `+INF`, `-INF` and `NaN`. It checks the decoded lexical
form with XML whitespace handling; interior whitespace, incomplete
exponents, hexadecimal notation, lowercase specials and wrong datatype
IRIs fail. Valid scientific spellings that would round to zero or
infinity are well typed; this check intentionally does not parse them
as machine floats or alter their stored RDF terms.

This is a **datatype lexical validation** extension only. It does not
change arithmetic, ordering, casts, or SHACL numerical comparisons,
which keep their existing limitations. The shared 16 MiB numerical and
calendar lexical check budget also applies to these terms, including
successful checks. The same compiled rules apply to the selected data
graph, read-only/version-pinned reports and opt-in checked commits;
invalid findings or resource exhaustion cannot publish a guarded update.

The synthetic regression uses both eager and bounded disk readers,
independent Apache Jena 5.4.0, exact graph scope and guarded rollback.
See the [floating datatype qualification](benchmarks/p4-shacl-floating-datatype-qualification.md)
for scope and exact evidence. It does not imply broad XSD/SHACL support,
and is not a feature of the published v0.14.0 package.

A value satisfies `sh:class` if it is a resource with a matching
`rdf:type/rdfs:subClassOf*` path in the **selected data graph**. Multiple
required classes are checked independently. The traversal is cycle-safe;
neither another graph nor the shapes graph contributes class edges. This
does not add general inference. Explicit `sh:targetClass` selects
instances of the specified class or a subclass **in the data graph**,
including blank-node instances; it does not read class hierarchies or
instance memberships from other graphs. Class targets union with IRI
`sh:targetNode` targets and overlapping shape/focus checks are deduplicated.
Implicit class targets and custom targets are not supported.

### Node kinds

Use [`sh:nodeKind`](https://www.w3.org/TR/shacl/#NodeKindConstraintComponent)
to require a node-level focus or each value on a supported property path to be
an IRI, a blank node, a literal, or one of the three pairwise combinations.
A shape may specify at most one of `sh:IRI`, `sh:BlankNode`, `sh:Literal`,
`sh:BlankNodeOrIRI`, `sh:BlankNodeOrLiteral` and `sh:IRIOrLiteral`.
For example, a text-only supplier reference fails the rule below:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:SupplierReference> sh:targetSubjectsOf <urn:hasSupplier> ;
    sh:path <urn:hasSupplier> ; sh:nodeKind sh:IRI .
```

The check does not require a valid datatype value: language-tagged and
custom-typed literals, and even ill-typed literals, are still RDF literals.
Use `sh:datatype` separately to check an exact datatype and its spelling
within the supported datatype range. A property with no values passes its
node-kind check; add `sh:minCount` when a value is required. It is available
through the read-only CLI and the optional commit guard.

### Allowed values

Use [`sh:in`](https://www.w3.org/TR/shacl/#InConstraintComponent) to
require the focus node or each property value to be in a rule's RDF list:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:OrderState> sh:targetClass <urn:Order> ;
    sh:path <urn:status> ; sh:in ( "open" "closed" ) ; sh:minCount 1 .
```

Members must be named RDF resources (IRIs) or literals. Blank nodes may
link the list cells but are not supported as allowed values across the
separately scoped data and shapes graphs. Equality uses RDF term identity
including literal spelling, datatype and language tag, not numeric or
text coercion. The empty list matches no values; properties with no value
need a separate `sh:minCount` to report absence. Lists are read only from
the shapes graph. Bad cells, multiple list heads, cycles and excessive
traversals are rejected before validating data. In addition to the shape
graph limit, distinct list heads can visit at most 16,384 cells in total;
a compiled list used by more than one shape is shared.

### Required values

Use [`sh:hasValue`](https://www.w3.org/TR/shacl/#HasValueConstraintComponent)
when a property needs to include a particular RDF term. For example, the
rule below requires every targeted order to carry `<urn:approved>`.
Additional status values do not fail this constraint; use `sh:in` to
restrict the other values or `sh:maxCount` to limit their number.

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:Approval> sh:targetClass <urn:Order> ;
    sh:path <urn:status> ; sh:hasValue <urn:approved> .
```

Every distinct `sh:hasValue` parameter is a separate required value. A
missing property does not satisfy any of them. Without a path, the
focus node itself is the only value checked. Required terms are IRIs
or literals, not blank nodes. Equality uses RDF term identity including
literal spelling, datatype and language tag instead of value coercion.
Read-only checks and the optional commit guard use the same evaluation.
Each missing term produces one `hasValue` result with `expected` and
no `value` field, because no offending value needs to exist. The rule
uses the existing shape, value-check and report budgets.

### String lengths

Use [`sh:minLength` and `sh:maxLength`](https://www.w3.org/TR/shacl/#core-components-string)
to bound the string representation of a property value or a node-level
focus. For example, a supplier-code shape can require 2–16 characters:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:SupplierCode> sh:targetClass <urn:Supplier> ;
    sh:path <urn:code> ; sh:minLength 2 ; sh:maxLength 16 .
```

Each bound is a single non-negative 64-bit `xsd:integer`. Counts use decoded
Unicode code points, not UTF-8 bytes or visual grapheme clusters. Literals
use their lexical forms without the language or datatype suffix; IRIs use
their string form without angle brackets. Blank nodes fail either bound,
even a zero minimum. A missing property does not fail; add `sh:minCount`
to require it. Results return the original RDF `value`, numeric `bound`
and actual `length` (null for a blank node). The existing check/report
budgets still apply, plus a 16 MiB cumulative input-token budget for length
work. A property with both bounds decodes each value once. The opt-in
commit guard rejects the entire transaction on a violation.

### Language tags

Use [`sh:languageIn`](https://www.w3.org/TR/shacl/#LanguageInConstraintComponent)
to restrict values to selected languages and
[`sh:uniqueLang`](https://www.w3.org/TR/shacl/#UniqueLangConstraintComponent)
to keep at most one value per full language tag on a property. For example:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:ProductLabel> sh:targetClass <urn:Product> ; sh:path <urn:label> ;
    sh:languageIn ("en" "zh-Hant") ; sh:uniqueLang true .
```

The allowlist is a single RDF list of basic language ranges (plain or
`xsd:string` literals). Matches ignore ASCII case and require a whole
subtag boundary: `en` matches `en-GB` but not `eng`. A lone `*` accepts
any nonempty tag; untagged values and non-literals still fail. An empty
list rejects any value. On a node shape, `sh:languageIn` tests the focus
itself; the JSON result contains the offending `value` and its list
node as `expected`.

`sh:uniqueLang` takes a single `xsd:boolean` and is property-only, even
when set to false. `en` and `en-GB` are distinct; `EN-gb` and `en-GB`
are the same tag. Untagged values do not count. Each duplicate tag yields
one result with `language` (lower-case) and `count` (number of distinct RDF
values carrying the tag), not an arbitrary offending value. A property
with no values passes both checks; use `sh:minCount` to require a label.
Both rules work in read-only validation and the opt-in commit guard.
They share the existing list, check, and report budgets and a 16 MiB
cumulative token input budget dedicated to language checks.


### String patterns

Use [`sh:pattern`](https://www.w3.org/TR/shacl/#PatternConstraintComponent)
to check a code, identifier, label or IRI. For example:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:SupplierCode> sh:targetClass <urn:Supplier> ; sh:path <urn:code> ;
    sh:pattern "^[A-Z]{2}-[0-9]{4}$" ; sh:flags "i" .
```

The pattern and optional flags are each a single plain or `xsd:string`
literal. The supported flags are `s` (dot matches newline), `m` (line
anchors), `i` (case-insensitive) and `x` (ignore layout whitespace).
Flags are only accepted with a pattern. This uses the existing
SPARQL PCRE2 dialect; it is not a claim of full XPath regex parity.
Matches search the decoded string unless anchored. They use a
literal's lexical form without its tag or datatype, or an IRI without
angle brackets. A blank node always fails, even for an empty pattern.
With no property values, use `sh:minCount` to require one.

The constraint reports the original RDF `value` and pattern literal
as `expected`. Invalid patterns, unsupported flags, or a resource limit
exit 1 rather than producing a conforming report; mismatch exits 3.
Read-only and opt-in guarded checks both compile once per pattern rule
(at most 256). They process at most 16 MiB of input tokens and 2 million
charged match steps per validation, with separate per-match backtracking,
depth and heap limits. The guard publishes no edits on either errors
or ordinary violations.

### Property pairs

Use [`sh:equals` or `sh:disjoint`](https://www.w3.org/TR/shacl/#core-components-property-pairs)
to require agreement or forbid overlap between two RDF value sets on the
same focus node. For example:

```turtle
ex:ProductCodeCheck sh:targetSubjectsOf ex:sku ;
    sh:path ex:sku ;
    sh:equals ex:confirmedSku ;
    sh:disjoint ex:retiredSku .
```

Each comparison parameter is a property IRI. A rule can compare with more
than one property. For a property shape the left set is reached by its
single forward `sh:path`; on a node shape it is just the focus node.
`equals` reports each value found only on one side; `disjoint` reports
each shared value. Equality uses RDF term identity, not numeric coercion:
integer literals with lexical forms `01` and `1` differ. Both sides use
only the selected data graph. The JSON report records the mismatched or
shared term as `value` and the comparison property's IRI as `expected`.

Read-only validation and opt-in guarded commits both count the work on
conforming inputs, with a cumulative 16 MiB RDF term budget and the
shared bound on value checks.

### Property ordering

On a property shape, use [`sh:lessThan` or `sh:lessThanOrEquals`](https://www.w3.org/TR/shacl/#LessThanConstraintComponent)
to compare two fields on the same focus. For example, every start date
must precede every end date:

```turtle
ex:ScheduleCheck sh:targetSubjectsOf ex:start ;
    sh:path ex:start ; sh:lessThan ex:end .
```

The right operand is a property IRI, not a constant. Both sides come
from the selected data graph. When either side is missing, no pair is
compared; add `sh:minCount` to require either field. Comparisons use
the engine's SPARQL ordering for comparable numeric values, strings,
booleans, and same-type dates or date-times with compatible timezone
presence. Integer and decimal comparisons are exact. Values of
incompatible types, unsupported orderings and unordered NaN do not
satisfy the constraint. This is not a general SHACL or custom datatype
validator.

Each failing pair reports the left value in `value`, the right value
in `comparison_value`, and the right property in `expected`, without
turning RDF values into strings or changing their lexical form. The
shared 16 MiB property-pair budget charges retained terms and both
operands of every attempted comparison, including successful comparisons.
Exceeding the byte, work or report budget fails validation rather than
returning a partial result. Read-only checks and opt-in guarded commits
use the same rules; a rejected guard publishes no changes.

### Numeric and calendar ranges

Use [the SHACL value range constraints](https://www.w3.org/TR/shacl/#core-components-range)
to verify quantities and amounts. For example, this allows a purchase price
of zero or more, but rejects one million or more:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .

<urn:PriceRange> sh:targetClass <urn:Quote> ; sh:path <urn:price> ;
    sh:minInclusive 0.00 ; sh:maxExclusive 1000000.00 .
```

One literal per `sh:minInclusive`, `sh:maxInclusive`, `sh:minExclusive`
and `sh:maxExclusive` is supported on node shapes and simple property
shapes. Bound literals in this subset must be supported numeric RDF values
(integer subtypes, decimal, float or double), and cannot be NaN. Values use
the engine's SPARQL numeric ordering: integer/decimal comparisons preserve
all lexical digits without binary floating-point rounding; float/double use
SPARQL type promotion. A string such as `"42"`, malformed numeric literal,
IRI, blank node, or unordered NaN value fails the numeric constraint.
The same constraints accept valid `xsd:dateTime` bounds (for example a
delivery deadline); the existing engine's same-type `xsd:date` comparison
is also available as an explicit extension. Zoned values normalize offsets,
including exact fractional-second ordering. Unzoned values compare only
with other unzoned values; a mixed zoned/unzoned pair is a comparison error
and therefore a violation, without guessing a local timezone. Ill-typed
literals and incomparable types violate the constraint. A valid
`xsd:dateTimeStamp` value can compare as a zoned date-time but is not a supported
bound datatype or an exact `sh:datatype xsd:dateTime` match. String and other
nonnumeric range parameters remain unsupported.

Violation JSON contains the original bad RDF term in `value` and the exact
limit literal in `expected`. A missing property value does not violate the
range itself; use `sh:minCount` if it is required. The checks share the
existing value-work and report budgets and charge both input terms against
a 16 MiB shared numeric/calendar-token budget, even on passing comparisons.
Calendar datatype checks also charge the value token before parsing within
this budget, including passing lexical values. Budget
exhaustion aborts validation (exit 1), and an explicitly guarded commit
publishes no edits on either error or violation.

### Closed node shapes

Use [`sh:closed true`](https://www.w3.org/TR/shacl/#ClosedConstraintComponent)
to catch misspelled or unexpected fields in the selected graph:

```turtle
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .

<urn:OrderShape> sh:targetClass <urn:Order> ; sh:closed true ;
    sh:property <urn:SkuField> ; sh:ignoredProperties (rdf:type) .
<urn:SkuField> sh:path <urn:sku> ; sh:minCount 1 .
```

Node shapes may use one `xsd:boolean` and an optional RDF list of IRIs.
`false` leaves the shape open. A declared simple `sh:path` is allowed
even with no value constraints. An inverse path never authorizes an outgoing
predicate. `rdf:type` is not exempt automatically.
Incoming triples, unrelated subjects and other graphs are not checked by
this rule. Literals have no outbound triples. This subset does not support
closed property shapes or compound paths.

Each undeclared outgoing triple produces a `closed` result with the
offending predicate in `path` and its exact RDF object in `value`.
The read-only validator and opt-in commit guard share a 200,000 matched
edge and 16 MiB predicate-token budget across closed checks, including
permitted triples. A limit breach gives an error, not a conforming
report, and a guarded write publishes nothing.

Output is JSON, not a general SHACL RDF report. Exit 0 means conforming,
3 means violations, 4 means a stale expected version, and 1 means invalid
input, unsupported shapes, or an exceeded validation budget. All results contain the source shape, focus,
path (null for a node-level check) and constraint kind. Cardinality
violations add the count and bound. Datatype, class, node-kind and allowlist
violations add the value and the expected rule IRI or list head. Limits include 4,096 subclass closure nodes
counted across class rules, 200,000 class-target and value-type steps, and a 4 MiB logical
report budget. Errors never yield a conforming report.

The CLI regression checks ill-typed integers, exact datatype identity,
plain and language strings, cyclic subclass traversal, selected-graph
isolation, unchanged state on rejection, and equality across eager and
disk-backed execution. The [reference-case runner](../tests/shacl_w3c_fixtures.py)
also checks the approved [W3C property/class-001](https://github.com/w3c/data-shapes/blob/gh-pages/data-shapes-test-suite/tests/core/property/class-001.ttl)
and [datatype-ill-formed](https://github.com/w3c/data-shapes/blob/gh-pages/data-shapes-test-suite/tests/core/property/datatype-ill-formed.ttl),
[minCount-001](https://github.com/w3c/data-shapes/blob/gh-pages/data-shapes-test-suite/tests/core/property/minCount-001.ttl)
and [maxCount-001](https://github.com/w3c/data-shapes/blob/gh-pages/data-shapes-test-suite/tests/core/property/maxCount-001.ttl)
manifests against the checked source blobs and expected report fields.
Pass the local suite's `tests/core/property` directory as its second
argument. Pass `--string-lengths` for the two pinned W3C property
[`minLength-001`](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/minLength-001.ttl)
and [`maxLength-001`](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/maxLength-001.ttl)
cases; Linux CI also compares their reports with Apache Jena.
Pass `--languages` for the pinned W3C property cases
[languageIn-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/languageIn-001.ttl)
and [uniqueLang-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/uniqueLang-001.ttl).
Pass `--numeric-ranges` to compare the pinned property cases
[minExclusive-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/minExclusive-001.ttl),
[maxInclusive-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/maxInclusive-001.ttl)
and [maxExclusive-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/maxExclusive-001.ttl).
TripleBit uses an equivalent explicit class target for the first case.
Pass `--closed-shapes` with the pinned node fixture directory. Cases
[closed-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/node/closed-001.ttl)
and [closed-002](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/node/closed-002.ttl)
cover declared paths, an explicit `rdf:type` exception and original offending triples.
Pass `--patterns` for the W3C property
[pattern-001](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/pattern-001.ttl)
and [pattern-002](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/pattern-002.ttl)
reports, with plain and case-insensitive matching checked against Jena.
For the language cases, the comparison checks the required report fields and multiplicities, not
Jena's choice of representative value for a duplicated language.
To additionally check the three approved `targetSubjectsOf` and
`targetObjectsOf` cases, pass `--targets` with `tests/core/targets` from the
same pinned revision (`bbd8296379a019802b014ccf8d8597089bf8354d`).
Pass `--node-kinds` to compare the pinned [property node-kind fixture](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/nodeKind-001.ttl);
all 27 violations agree with Apache Jena 5.4.0. The comparison names the
anonymous rule shapes consistently across engines but leaves blank data
values as blank nodes. `--allowlists` also checks the pinned
[property allowlist fixture](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/in-001.ttl).
TripleBit uses the equivalent explicit class target for that fixture;
Jena uses its original implicit class target. The CI run also compares the
[pinned property required-value case](https://github.com/w3c/data-shapes/blob/bbd8296379a019802b014ccf8d8597089bf8354d/data-shapes-test-suite/tests/core/property/hasValue-001.ttl)
with Apache Jena via `--required-values`. Custom targets, complex paths
and the broader W3C suite remain outside this
slice. See the original cross-engine acceptance below.

## Optional commit guard

```sh
triplebit dataset-update data changes.ru --validate DEFAULT '<urn:shapes>'
triplebit dataset-transaction data batch.txt --validate '<urn:current>' '<urn:shapes>'
```

The guard validates the final staged view of the selected data graph, using
an unchanged named shapes graph from the transaction's original catalog.
Intermediate states in the batch may be invalid. A batch attempting to
change its shapes graph or using `BEGIN GRAPH EDITS` is rejected.
If validation passes, the original catalog must still be current under the
writer lock; even an unrelated concurrent publication causes a conflict.
Validation failures produce the same JSON report on stderr with exit 3,
and publish **none** of the staged edits, including edits to other graphs.
Invalid shape rules or input and catalog conflicts use exit 1.

This is an explicit per-transaction opt-in, not a stored database policy.
Ordinary CLI updates, HTTP and existing unguarded transactions do not opt in.
For a non-publishing, version-pinned Linux preview, add
`--expect-version TOKEN --dry-run --address-space-mib N` to
`dataset-update ... --validate ...`. The entire eager preview process is
address-space limited; a resource refusal cannot publish a staged change.

The C++ equivalent is `DatasetStore::Transaction::commit_validated()`;
`ShaclViolation` exposes the report. Read-only C++ callers use
`validate_shacl()`; the older `validate_shacl_cardinality()` still rejects
rules outside the original cardinality subset. Tests cover archived data isolation,
changes to the rule graph after validation, and final-state repairs.

### Local guarded recorded writes

An embedded application can use
`DatasetStore::update_recorded_validated_at(directory, update, request_id,
reviewed_version, data_graph, shapes_graph)` when it needs a durable result
after a lost reply rather than just a successful transaction. Supply the
exact version used to review the update, a dataset-scoped 128-bit lowercase
hex request ID, the full SPARQL update (1 MiB maximum), and the two canonical
graph selectors (empty data selector means DEFAULT). The API computes a
domain-separated SHA-256 fingerprint over length-prefixed original version,
data graph, rules graph and exact request bytes. A trusted embedded caller
must not manufacture ordinary recorded-write digests to imitate this
operation. The same complete request and ID can retrieve the already
recorded result, even after the catalog has advanced; reuse with a changed
request, version or scope is rejected.

On a fresh request, the coordinated writer checks the original catalog,
receipt capacity and optional storage reserve, applies the update without a
LOAD resolver, and validates the staged final graph against unchanged rules.
The catalog is rechecked under the existing publication lock. Receipt and
graph data publish together using the current durable recorded-write
format. A validation failure, stale attempt or refusal before publication
does not record a successful receipt. An absent receipt alone cannot
establish the outcome of an in-flight operation. This is an eager local
API, not a bounded HTTP write endpoint or default SHACL enforcement.
The admission timeout covers lock admission, not the whole update or a
publication deadline. The [local guarded CLI](query-language.md#sparql-update)
accepts an optional Linux process address-space limit. A resource failure
around publication may lose the successful reply; always inspect the
recorded result rather than infer non-commit. The CLI also accepts
`--recorded-min-free-bytes N` when a guarded request ID is supplied,
using the same pre-application storage reserve as the embedded API.

简体中文：只读命令仅检查指定图。普通托管事务可用 `--validate`，按最终暂存数据
校验；发现违规时，整笔事务（包括其他图的修改）均不落盘。校验期间若有并发提交，
本次提交会报冲突。此选项不会改变普通写入或 HTTP 的行为。已支持选定图内的子类关系和限定范围的数据
类型检查及 RDF 节点种类校验，并支持按类、子类和指定关系的起点或终点选择校验对象。直接双类型隐式类目标及有限路径已支持；不支持通用隐式推理或任意递归路径。

## S5 acceptance evidence

S5 is accepted for the explicit standalone profile above. The
[Linux reference job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/47569775111/job/145829682157#step:29:1)
compared Apache Jena 5.4.0 and TripleBit against four pinned W3C cases.
`class-001`, `minCount-001`, `maxCount-001` and `datatype-ill-formed`
matched conformance and 2, 1, 1 and 3 violations respectively (focus node,
source shape, path, constraint and applicable value). The same run passed
macOS, sanitizer, Linux command tests and release artifact validation.

The [command regressions](../tests/command_surface.py) verify that a rejected
checked batch leaves HEAD and component files unchanged, including when a
different graph was also staged, and that a valid final state commits.
The [engine regressions](../tests/engine.cpp) exercise the race with a
concurrent shapes change. A named archive is not silently merged into the
data under validation. This is not full SHACL Core or an enforced default
for HTTP/ordinary writes.

简体中文：S5 按上文的单机范围验收。四个固定的 W3C 用例与 Jena 5.4.0 一致；
回归覆盖整笔回滚、命名图隔离和规则并发变化。不宣称完整 SHACL，也不默认强制校验。
