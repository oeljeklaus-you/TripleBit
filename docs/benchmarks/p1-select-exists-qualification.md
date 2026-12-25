# Correlated EXISTS / NOT EXISTS in non-aggregate SELECT projections

Exact source base `8cadae2695a6e3f6a9ee5dd219ff6643393be779`;
previous verified BIND native SHA-256
`7433052ac5cd32750c8f8b9583d0ec29d243caa14a5256298e238cb5d04e5001`.
Candidate native SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`.
Product patch SHA-256 `3b548dc1415fc00b79021942efb0eb428c7d9dc3e797429d5ae1f66c8aee810c`.
Native source/object comparisons showed only syntax.cpp/algebra.cpp and their objects differ;
all 20 other native objects byte-identical to verified BIND native. Recompiled modified units
with existing Make flags at two jobs, linked full CLI; rebuilt engine test TU.

Scope: SELECT expression supports EXISTS and NOT EXISTS for non-grouped, non-aggregate
SELECT, including nested subquery WHERE groups. Inner variables stay hidden; root projection
uses root active graph, and a subquery uses its containing active graph. An earlier SELECT
alias remains available per existing extension order. The original query evaluation order
is unchanged: trailing VALUES, expression extension, ordering/projected distinct/slice.
Correlated existence reuses prior BIND/FILTER evaluator, preserves stop checks and touched
dictionary CRC; workspace estimation includes inner projection cursors for root and nested
subqueries and EXPLAIN includes them. Existing conservative CLI/HTTP dataset classifier
unchanged; graph-bound role still sees only its declared graph. Grouped/aggregate projection
or aggregate arguments with EXISTS, HAVING and direct ORDER/GROUP expression syntax remain
unsupported/fail closed. No storage, HTTP protocol or performance changes.

## Verification

- Full native engine regression exit 0, new native fixture exact typed duplicate/unbound
  bag, hidden projected local, trailing VALUES, empty/missing, nested FILTER, short circuit
  and expression error, alias order/distinct/offset/limit, independent subquery and active
  root/explicit/variable graph, nested EXPLAIN, grouped/aggregate/HAVING/ORDER rejection,
  cancellation, constrained root and nested cursor budget, touched corrupted term.
  An extracted focused execution of the identical fixture also passed before full test.
- Existing RDF semantics suite run on both native readers and local pinned Jena 5.4.0:
  **27 native exact cases each mode**, 26 Jena exact, one documented discrepancy;
  eight new projection cases: seven exact Jena comparisons, one divergence below.
  The previous seven BIND cases and unrelated RDF/Update fixtures remain strict.
- Targeted existing scoped EXISTS HTTP fixture cache reuse on and off, plus graph-bound
  credential function all pass. Exact projection bool in root and explicit named scope,
  unpinned classifier fallback rejects when unavailable noise graph is withheld,
  explicit selected graphs cannot read omitted named scope, bound credentials cannot
  inspect another graph's marker; original BIND updates/rollback/reopen still pass.
- No timed run, no broader SPARQL conformance or production readiness claim.

## Documented reference discrepancy

For the local fixture ex:a ex:p ex:b, ex:b ex:p ex:c:

```sparql
PREFIX ex: <urn:>
SELECT ?s (NOT EXISTS { ?s ex:p ex:b } AS ?has) {}
VALUES ?s { ex:a ex:b }
```

The independent expected/native eager and disk typed boolean rows are a=false, b=true;
pinned Jena 5.4.0 returned a=false, b=false. Initial strict comparison failed, retained
in raw gate evidence. W3C Recommendation [§18.2.4.3–.4](https://www.w3.org/TR/sparql11-query/#sparqlAlgebra)
joins the trailing VALUES mappings before SELECT expression extension; the
[Exists definition](https://www.w3.org/TR/sparql11-query/#defn_algExists)
evaluates against the current mapping and active graph. The native oracle is
therefore unchanged; the reference fixture recognizes only the exact observed
false/false discrepancy (or correct result if a future reference fixes it).
No product change to match the reference difference and no Jena parity claim
for this case. All other fixture comparisons remain exact.

Reproduction under exact source/binary:

```sh
make -j2 all
make -j1 build/triplebit_tests
build/triplebit_tests
python3 tests/rdf_semantics.py build/triplebit --jena-bin /path/to/pinned/apache-jena-5.4.0/bin
PYTHONPATH=python:tests python3 - <<'PYTEST'
from pathlib import Path
from tempfile import TemporaryDirectory
from http_service import scoped_exists_reads, api_bound_graph_query
with TemporaryDirectory() as t:
    binary=Path("build/triplebit").resolve()
    directory=Path(t)
    scoped_exists_reads(binary,directory)
    scoped_exists_reads(binary,directory,reuse=True)
    api_bound_graph_query(binary,directory)
PYTEST
```

[Complete gate log incl initial reference divergence](p1-select-exists-qualification.log.gz), deterministic gzip. Only five machine-local checkout path prefixes were replaced with `<checkout>/` for publication; all result and error text is retained. Published log: 25003 decompressed bytes SHA-256 `c6758c994f48229dd500fa78b3f5e8562d18fd7020072a65a0da000fb6fca967`; 3893 gzip bytes SHA-256 `e59332aa624ef10051fd8fdc8fc7b247fc996e699e113151d1c93c09fd9db8a7`. Original logs retained separately. All fixtures synthetic; no credentials in logs.
