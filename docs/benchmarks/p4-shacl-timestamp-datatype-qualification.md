# Bounded SHACL dateTimeStamp datatype qualification

## Scope and independent expected results

This is a post-v0.14.0 managed SHACL `sh:datatype` extension, not a
general calendar arithmetic or full XML Schema/SHACL claim.
[XSD 1.1 dateTimeStamp §3.4.28](https://www.w3.org/TR/xmlschema11-2/#dateTimeStamp)
requires the explicit timezone fragment, as well as the ordinary
dateTime lexical and Gregorian day constraints.
[RDF 1.1 Concepts §5.1](https://www.w3.org/TR/rdf11-concepts/#xsd-datatypes)
defines the datatype IRI by XSD 1.1; the SHACL
[DatatypeConstraintComponent](https://www.w3.org/TR/shacl/#DatatypeConstraintComponent)
requires datatype identity. The new rule therefore checks the exact
`xsd:dateTimeStamp` IRI and a decoded lexical representation with
mandatory `Z` or a legal signed hour/minute zone. It trims XML
whitespace at the edges and reuses the existing bounded calendar
validator (years 0001–9999, Gregorian leap/day-of-month, fractional
seconds including 24:00:00 with zero fraction, and ±14:00). The
temporary normalized spelling is validation-only: stored terms,
reported values and other semantics are unchanged.

The wider valid XSD 1.1 year domain is not supported by this specific
profile. Year 0000, BCE, year 10000 and a large positive year are
tested as explicit out-of-profile native results; they are **not**
described as ill-typed XSD or cross-engine mismatches. SPARQL temporal
arithmetic, existing date/dateTime lexical constraints, dateTimeStamp
as a value in existing range checks, and the rejection of dateTimeStamp
as a range bound remain unchanged. The 16 MiB shared calendar,
floating datatype and numeric range lexical budget is charged before
decoding; existing shape/step/report and cooperative cancellation
guards remain in force. No additional report field or SDK change.

The fixtures are entirely invented RDF. No customer or application
data, throughput/SLA or production claim is involved.

## Pinned reference limitation and comparable oracle

The original strict Apache Jena 5.4.0 comparison aborted while parsing
the valid XSD literal
`2000-02-29T23:59:59.123456789012345678901Z` with
`java.lang.NumberFormatException` in XSDDateTimeStampType's parsing
path, before emitting a SHACL report. Preserve [that failed reference
log](fixtures/shacl-timestamp-jena-long-fraction-initial.log), SHA-256
`7d72aa8ae7e9c220f59b09e1b17cd03186249b3961be6c090f34a500696693ea`
(private checkout prefix normalized only; original
`fc098ef3caee19e7f1e356e9d18585ce0b1f4a7001330e7ccf83fa0f9792eb39`).
This is a reference parser limitation, not evidence that the original
precision is invalid or that a TripleBit validation failed.

The exact native eager and disk readers still check the original
21-digit fractional case with its independent expected outcome.
A distinctly named comparable graph/fixture substitutes only that
single lexical form with `2000-02-29T23:59:59.123Z` at the same
subject. Both native readers and Jena agree strictly on 38 property
values and 28 findings (10 conforming values), including missing
timezone, invalid days/leap years, malformed offsets and times,
wrong datatypes and whitespace/escape handling. A separate direct
literal target with missing timezone yields one identical node-level
finding in both native readers and Jena. No broad Jena parity claim
is made for the original high-precision case or the four
out-of-profile years.

## Reproduction and verified gates

```sh
make -j2 all test
python3 tests/shacl_timestamp_reference.py build/triplebit --jena-home /path/to/apache-jena-5.4.0
python3 tests/shacl_floating_reference.py build/triplebit --jena-home /path/to/apache-jena-5.4.0
python3 tests/shacl_calendar_reference.py build/triplebit --jena-home /path/to/apache-jena-5.4.0
python3 tests/dataset_cli.py build/triplebit
PYTHONPATH=python:tests python3 - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from http_service import managed_shacl_http
with TemporaryDirectory() as temp:
    managed_shacl_http(Path("build/triplebit").resolve(), Path(temp))
PY
```

The native tests explicitly cover selected named graph isolation,
version pin/stale version, whole-transaction exact HEAD rollback for
an invalid insert combined with an otherwise valid second graph
mutation, successful guarded publication for a valid zoned value,
and 256 successful 64 KiB lexical checks (16 MiB) followed by the
refused next value with unchanged HEAD. The native stop fixture adds
three timestamp findings and orders its timestamp shape first so
the second focus-check cancellation follows the first actual timestamp
evaluation. The real operator HTTP test verifies exact typed
reports, selected graph, stale version, nonoperator refusal and
forced blocked-reader deadline with no partial report.

Initial exact public base `deb801c3c43213f2cb804381a7e588de306c3674`
(tree `52bc7af55e3a3cfdd6eaf35e894a33aa8c5b981c`):
28 prior unchanged compiled objects were reused only after comparing
dependency source bytes, Makefile and object bytes against the
previously qualified identical tree. Only SHACL and native engine
test translation units are recompiled with existing Make flags.
Initial corrected CLI SHA-256
`6ea6e1a5926923dd79b54a0b5ec1902aa18a96a4dde1d525c6be9ea1791f4dd3`.
Exact timestamp native/Jena and managed HTTP gates exit 0 (log
SHA-256 `76e8bb941edd746173be0145d949c6669f5d0e134c6282985cb6e9ac8eb15e21`
and `c7950e53dff0331a26320b2152eb62815c03c42a5bf39a8b6ddeceec665108c3`).
Existing floating (47 exact) and calendar (5 exact comparable plus
native local boundary fixtures) controls both exit 0, logs
`74b6588d3fe8140c79db14c81ff637a52a62ed4057166d94e00384e9ef7f064b`
and `82e7ef0a2e95cc3b077f41e4a9fd0b1f484fb505de7d93659e5c096208187194`.

Full native Make test and full dataset CLI test exit 0, with log
SHA-256 `aa7b92a3e8206c55ca0405f7deebe911f5f2d808dc9c5dfee431d9c41b966662`
and `c30d0e1605f9518e232acd92560f86a3c11428cfed6c48a245e6912feee51d22`.
The final 30-object byte comparison against the exact initial base
found only the two expected changed translation unit objects.
Testing is functional qualification only; no performance timing
claim accompanies these tests.

## Integrated with the subsequent SUM error correction

The final tested product source tree `b0dfac61e625b589a32f153584770f6dcb04a870`
is the same before and after alignment to public
`ae490495ffcc04b58ee2a1860b15046055c47bb0` (base tree
`b0e1022b767ae2aa1d611f6ba4c309ac1e0a34e7`), with the timestamp
product commit `f9d346bf028727350b8d071f20cf0f140a561f2d`.
The only native source differences from the initial timestamp
qualification were the already qualified SUM algebra implementation
and the combined engine test source. The existing SUM algebra object
`a8383b1635a4639a41e7e66bf974b4673ec2250895e19926de47141a528471a5`
from prior exact combined CLI
`944aa94367e671f254831d092d806972fa4b3a8e7147cc8a3bb7a0f5b4ceab29`
was reused only after verifying actual compile flag tokens, all 21
dependency source bytes and the matching original/integrated object
bytes. The remaining 28 unchanged timestamp objects had their 176
dependency paths checked against the original timestamp source tree;
the combined engine test translation unit was recompiled, and all
targets relinked. An initial Git dependency check used a path
containing `../`, which Git did not resolve; the path was normalized
and the full byte comparison passed (provenance log SHA-256
`529c962fc2c33737d7607140ff859aa29cea150baa1580c7f55208c4266a82e4`).
No actual dependency byte mismatch was encountered.

Exact integrated CLI SHA-256
`a7983127e482a134532e639dbeddd4dc8dce6e17ec301230c2a16f7d72485946`.
All subsequent gates exit 0:

| Gate | Log SHA-256 |
| --- | --- |
| Full native Make regression | `71b7ac8af461ac1a8dae4291a12721d7d048de6533fdddbfec3330d3986b5f34` |
| Full dataset CLI | `c30d0e1605f9518e232acd92560f86a3c11428cfed6c48a245e6912feee51d22` |
| Full native RDF semantics, including SUM error profile | `ba438ce0a57d6bb914fa068d2c912a13a368f9f828087ee31eb3f46496b05347` |
| Timestamp native/Jena strict comparable fixtures | `76e8bb941edd746173be0145d949c6669f5d0e134c6282985cb6e9ac8eb15e21` |
| Floating native/Jena control | `74b6588d3fe8140c79db14c81ff637a52a62ed4057166d94e00384e9ef7f064b` |
| Calendar native/Jena control | `82e7ef0a2e95cc3b077f41e4a9fd0b1f484fb505de7d93659e5c096208187194` |
| Actual managed SHACL HTTP scope/deadline | `857f06b7bcb25a2ad12d3560f9478f17e87bd6d7b8564dc18c80bc0f4e006960` |

The same four out-of-profile timestamp years and explicit long-fraction
reference limitation remain, and the valid native high-precision
case remains exact.
