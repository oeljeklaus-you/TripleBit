# SHACL float and double datatype lexical qualification

## Supported boundary

This is a post-v0.14.0 source extension to the existing managed SHACL
`sh:datatype` constraint; no new report field, wire contract, range
comparison, arithmetic or general datatype processing. It applies to
node targets and values of the supported property paths in one selected
data graph. The legacy cardinality-only API remains unchanged.

The independent specification is [SHACL 1.0 datatype constraint](https://www.w3.org/TR/shacl/#DatatypeConstraintComponent),
[RDF 1.1 Concepts §5.1](https://www.w3.org/TR/rdf11-concepts/#xsd-datatypes)
and XSD 1.1 [float](https://www.w3.org/TR/xmlschema11-2/#float) /
[double](https://www.w3.org/TR/xmlschema11-2/#double). No numeric
conversion is required for lexical validation. In particular decimal
overflow/underflow spellings can remain well typed; the main engine's
ordinary numeric evaluation still has its existing representability
and arithmetic limits. Exact RDF datatype IRIs and decoded lexical
characters are checked without changing stored terms. XML whitespace
at the edges, scientific notation, signed zeros, and the four lexical
special spellings (including `+INF`) are accepted. Invalid spellings,
IRI/plain/other typed/linguistic values remain violations. The shared
16 MiB lexical byte budget is charged before processing each term,
including successful checks, and existing cancellation, step,
shape, graph and report budgets remain in force.

The fixture consists solely of small invented RDF terms. There are no
application/customer data or performance/SLA claims.

## Independent oracle and preliminary mismatch

The first local oracle used XML Schema **1.0**, for which the special
positive infinity spelling is `INF`, not `+INF`. With that initial
oracle the native readers produced 49 expected findings, but pinned
Apache Jena 5.4.0 omitted precisely two (both `+INF`, subjects
`urn:item:float:25` and `urn:item:double:25`). The original strict
comparison failed with exit 1; its [preserved report](fixtures/shacl-floating-xsd10-reference-initial.log)
has SHA-256 `ce3b77d007a040fa1344aad5d7f5d766193fecc1838f7ed248e8d3a11b33bc6f`
(only private working-directory prefix normalized; original
`b63e681fec5c12b41d3d35c111761ce233e3397128585204af48e853fc62958a`).

RDF 1.1 §5.1 normatively identifies the XSD **1.1** built-ins. Its
numericalSpecialRep grammar explicitly includes `+INF`, so the
final independent oracle and implementation use XSD 1.1 and accept
those two terms. No other fixture, expected row, subject index or check
was changed to match Jena. The corrected strict comparison has no
remaining disagreement: 79 value checks, 47 identical findings (and 32
conforming values) across Apache Jena 5.4.0, both native readers and
the independent hand-constructed expected result bag.

## Reproduction and executable gates

From a built source tree:

```sh
python3 tests/shacl_floating_reference.py build/triplebit --jena-home /path/to/apache-jena-5.4.0
make -j2 test
python3 tests/dataset_cli.py build/triplebit
PYTHONPATH=python:tests python3 - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from http_service import managed_shacl_http
with TemporaryDirectory() as temp:
    managed_shacl_http(Path("build/triplebit").resolve(), Path(temp))
PY
```

The native fixture checks valid/invalid float/double lexicals, malformed
specials, decoded escape forms, exact datatype identity, direct literal
target, unrelated graph isolation, version pin and stale exit,
whole-transaction unchanged HEAD on invalid update (including a second
graph), valid guarded publication, and exact 16 MiB successful lexical
work followed by one refused value and unchanged HEAD. The managed
HTTP fixture exercises exact typed report content, isolated good named
graph, stale version, operator-only access and no partial report under a
forced blocked-reader deadline, with the existing read-only checks.

The exact initial product base was public `9329d88baee112fb5e12a393585ecfbc63a8c41b`
(tree `436d1f012a50be8eab313d089ce1b1462a165307`). Build inputs reused
28 unchanged objects only after checking their dependency source bytes,
Makefile and object bytes against the previously qualified identical
tree. Only the SHACL and native engine test translation units were
recompiled, with existing Make flags. The first setup's copied object
mtime caused an unintended unrelated compile to start; that attempt
was stopped, existing object bytes reverified, and mtimes corrected
before the bounded compile. The final CLI binary SHA-256 is
`2842f08076907744469cf1d08010b4a8418ed37d3ef25fb390a0851df1befd6f`.

The exact focused native/Jena fixture and real HTTP gate exited 0
(log SHA-256 `74b6588d3fe8140c79db14c81ff637a52a62ed4057166d94e00384e9ef7f064b`
and `db390212138ef0575b916039500006fb0dd2b7881f02e98e5cada6bdb221bee0`,
respectively).

Full native `make -j2 all test` (including the amended native
SHACL cancellation fixture, managed recovery, vacuum, receipt,
contention, rank and checked cursor) and the full dataset CLI suite
(including the floating regression and existing SHACL rules) both
exited 0, SHA-256
`2cd7a1b9b29a9c24fb3124f023c9d27acd191ed0a48cf5d36b96a366464fe1d0`
and `78279d10ed3c7baecc0946108e22bcd7cddcae82223998c22acdaa8cea3c992b`.
The CLI remained identical after linking all native test targets; a
final byte comparison of all 30 objects found only the two expected
changed translation units. No timing results from these concurrent
functional tests are used as performance evidence.
