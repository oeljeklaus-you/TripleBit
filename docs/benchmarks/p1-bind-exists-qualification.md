# Correlated EXISTS in BIND: scoped functional qualification

Source baseline `c7c7573de3e527b91fe2a1d9327c63d57c972778`, exact previously verified native d51c6 pair. Native candidate SHA-256 `7433052ac5cd32750c8f8b9583d0ec29d243caa14a5256298e238cb5d04e5001`.
Product patch SHA-256 (git diff of syntax/algebra files only):
`3576cd7ad580cb9f13438abf9432655af076aff06036872de7a5b8ea4e5b4b6a`.
Full native rebuild with existing Make flags; exact byte comparison of the source tree and all 22 native objects against the verified d51c6 native confirms only syntax and algebra differ. No HTTP/protocol, storage or scoped graph shortcut changes.

Accepted scope: SPARQL 1.1 BIND expressions inside graph groups now permit correlated EXISTS/NOT EXISTS, with the same active graph and short-circuit semantics as existing FILTER. Inner variables stay absent from SELECT *, current outer bindings remain correlation inputs, and true/false are typed xsd:boolean. Named and variable GRAPH follow the existing visible dataset. Nested existence expressions are included in cursor workspace estimation/EXPLAIN; cancellation and touched-record CRC are retained. Group pattern BIND uses existing parsing budgets; the projection, ORDER BY, HAVING, grouping/aggregate expression contexts remain unsupported and reject rather than silently mis-evaluate. Managed disk optimized graph scopes remain conservative: unpinned BIND queries use full existing reader fallback; explicit selectors remain scoped. Standalone update rejects named GRAPH inside BIND when not otherwise allowed by its existing graph rules. Managed updates use the existing transaction and graph permissions.

## Actual gates (all final exit 0)

- Native full engine regression, including exact true/false with duplicate and unbound outer rows, inner names excluded from SELECT *, empty/grouped/nested EXISTS, short-circuit and unbound expression error, named fixed and variable graph, EXPLAIN/PROFILE exact checks, bounded workspace rejection, cancellation after one result, touched corrupted term rejection (short-circuit bypasses untouched record), managed multi-operation rollback/old view/reopen and exact stand-alone local update with named-graph restriction.
- Existing RDF semantics fixture against local pinned Jena 5.4.0 and eager/disk CLI: 19 cases, seven new BIND existence cases (typed duplicate and unbound bag, NOT EXISTS, nested FILTER, short-circuit, fixed named active, explicit inner graph, variable named active). Independent expected typed values, no treating Jena agreement alone as correctness.
- Existing scoped HTTP EXISTS fixture in both reuse modes: typed bags, exact explicit selected sources, unavailable unrelated source forces unpinned BIND fallback error, missing selected graph cannot leak another graph, invalid later update rolls back HEAD and flags, publication/reopen exact result. Existing graph-bound v4 credential fixture: explicit other graph and hidden default/named marker cannot escape configured graph, true local marker, permissions remain unchanged.
- No timed benchmark, production certification or claim of complete SPARQL grammar; standalone supported scope remains documented.

Initial failures retained: C++ fixture passed string_view to a const-char* assertion (fixture compile failure); first engine run expected unbound duplicate row last while the shared helper sorts rows (fixture order only); initial Jena fixture helper supported only IRIs/unbound, not typed booleans (Jena query returned, parser rejected). All three fixed in fixture only, with unchanged native binary, and final full suites passed.

Reproduce in the exact source checkout:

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

[Complete gate and initial fixture failure logs](p1-bind-exists-qualification.log.gz), deterministic gzip.
Only five machine-local checkout path prefixes were replaced with `<checkout>/` for publication; all result and error text is retained. Published log: 34774 decompressed bytes SHA-256 `68fa221a81d798f89617284c7d58f6bb2d947d75df0f32cfdc3f32c323c5dba9`; 5112 gzip bytes SHA-256 `097d777356ff55205a3a62873b25cbce29a6ce67d96dd827aff64262f16f3126`. Original logs are retained separately. Logs are synthetic local operations; no credentials.
