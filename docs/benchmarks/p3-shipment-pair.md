# Synthetic application join correctness: same-shipment witness

This small deterministic regression is **not a benchmark**, real application
pilot, integration with WPAC, or production qualification. It contains only
fictional numeric identifiers in the existing workload namespace. The earlier
[business named OPTIONAL diagnostic](p3-business-named-optional-diagnostic.md)
covers zero/one/two shipment witnesses, but its shipment model only contains
line, quantity and ship day; this test covers two distinct document/link
predicates on the **same shipment**, named graph isolation, and projected
multiplicity.

Six lines and seven shipment records are serialized from independent SQLite
tables, with an additional container predicate for an existing shipment in a
different graph. The SQL oracle is also checked against explicit expected bags.
A valid pair requires both CI and container predicates on one shipment
subject. Two distinct shipment subjects on one line do not satisfy the pair
(even though each individual field matches). A different named graph cannot
supply a missing container link. The intentionally incorrect-for-business
separate-witness query is valid SPARQL and demonstrates exactly why its
semantics differ. OPTIONAL preserves every left line with absent bindings,
including an entirely unshipped line, and two qualifying shipments produce
two rows. EXISTS projects only one row per qualifying line.

| Query | Exact rows |
| --- | ---: |
| CI alone | 5 |
| Container alone | 4 |
| Same-shipment mandatory pair | 3 |
| Separate-witness control (includes split-link false match) | 6 |
| OPTIONAL pair | 7 |
| All shipments OPTIONAL (nested missing container) | 8 |
| Correlated EXISTS pair | 2 |
| Pair projected line (duplicate bag) | 3 |

Reproduction from repository root with an already built local native binary:

```sh
PYTHONPATH=python python3 tests/shipment_pair_semantics.py /path/to/triplebit
```

Observed on source fd818fd2daa2fdfef20d3495447b8ae475a7ecbb, native SHA-256
`49c6097dad4ddc7b21e24f677a6724e3cba932a0d544c8c2268d826042d565e5`
(native src/include byte-identical to the previously verified native source).
All eight cases independently matched the expected typed bags in four modes:
managed native eager, managed native disk (8 MiB), actual numeric-loopback
read-only managed HTTP disk, and managed HTTP disk with default scope and reuse
enabled. No request retries; all 16 HTTP responses were 200. The catalog
listing including version was unchanged after the reads. The temporary fixture
and local service were closed. 32 exact result checks; exit 0. An independent rerun with Python site packages disabled produced the same raw SHA-256; the regression is also wired into the Linux/macOS CI matrix. No performance
measurements and no claim of broader correctness beyond these cases.

[Raw exact-result signatures](p3-shipment-pair.jsonl), SHA-256
`43ba8ebdf87afd41520c608f28883f0fd989d3ecc00c6919a6cb15613a3ef0d1`.
Fixture INSERT DATA bytes SHA-256
`c196077a3deebe370d7e65191a0de92040481f33a5083e5e10fe1d86aaab94cc`.
