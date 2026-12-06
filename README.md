# TripleBit

[简体中文](README.zh-CN.md) · [v0.3.0 release](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.3.0) · [User guide](docs/wiki.md) · [Wiki](https://github.com/oeljeklaus-you/TripleBit/wiki)

**High-performance, memory-efficient RDF database**

TripleBit is a modern C++20 RDF database project built around compressed
triple storage, bounded query workspaces, efficient SPARQL and reliable
transactional storage. It follows the Triple Matrix ideas from the
[2013 TripleBit paper](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf).
Its file formats, execution strategies and performance are this
implementation's own, not an exact reproduction of the paper.

- **Available:** Embedded C++ and CLI, RDF named graphs, documented SPARQL
  Query/Update coverage, WAL and crash recovery, checks and verified backup/restore.
- **Available with limits:** Optional trusted-loopback HTTP, Python and Java SDKs,
  selected RDF formats, bounded snapshot operations, opt-in SHACL validation,
  and persistent text/vector/hybrid retrieval for managed graphs. Queries default
  to one thread. Eligible scans and joins can use more.
- **Planned:** Broader standards conformance, production multi-user deployment,
  and advanced graph operations.
  See the [capability evidence](docs/capability-evidence.md) for tests and gaps.

![TripleBit architecture showing RDF builds and edits, indexed SPARQL queries, and durable snapshots](docs/architecture.svg)

## Quickstart

Use a C++20 compiler and GNU Make on macOS or Linux. Linux builds need the OpenSSL
libcrypto headers and library. macOS uses CommonCrypto from its SDK. Both
platforms use the PCRE2 8-bit development library for Unicode regular expressions. For CMake, see the
[contribution guide](CONTRIBUTING.md#build-and-test).

```sh
make -j4 all test
demo_dir=$(mktemp -d)
graph="$demo_dir/graph.tb"

printf '%s\n' '<urn:alice> <urn:knows> <urn:bob> .' \
  '<urn:bob> <urn:knows> <urn:carol> .' | build/triplebit build - "$graph"

printf '%s\n' 'PREFIX ex: <urn:> SELECT ?person WHERE {' \
  '  ex:alice ex:knows ?friend . ?friend ex:knows ?person' \
  '}' | build/triplebit query "$graph" -
```

The query returns `<urn:carol>`. Replace Bob's outgoing edge and open the
snapshot again to check the new two-hop path.

```sh
printf '%s\n' '<urn:bob> <urn:knows> <urn:carol> .' > "$demo_dir/old.nt"
printf '%s\n' '<urn:bob> <urn:knows> <urn:dana> .' | \
  build/triplebit update "$graph" "$demo_dir/old.nt" -

printf '%s\n' 'ASK { <urn:alice> <urn:knows> ?friend . ?friend <urn:knows> <urn:dana> }' | \
  build/triplebit query "$graph" -
build/triplebit info "$graph"
```

The ASK query prints `true`, and `info` reports two triples. Use
`build/triplebit insert "$graph" additions.nt` or
`build/triplebit delete "$graph" removals.nt` for a single-kind edit.

[HTTP service and Python SDK](docs/http.md) · [Java SDK](sdk/java/README.md) · [Vector, text and hybrid retrieval](docs/retrieval.md)

## Parallel scans and joins

```sh
printf '%s\n' 'SELECT * WHERE { ?s ?p ?o }' | \
  build/triplebit query "$graph" - --threads 4
```

Use this option on a larger snapshot to run eligible scans and joins in
parallel. The example graph is small enough to use the serial path.
[Eligibility and API contract](docs/query-language.md#parallel-scans-and-joins)

Use `triplebit explain` to see the initial query plan and `triplebit profile`
to run it with per-phase counts. Use the [command inventory](docs/command-surface.md) for flags and
managed dataset equivalents. [Query plans and profiles](docs/query-language.md#query-plans-and-profiles)

## Scope

By default, TripleBit opens the graph in RAM. Pass `--memory-mib` to run a
query directly against a v5 snapshot under a per-query memory budget.

```sh
build/triplebit build graph.nt graph.tb --memory-mib 8
build/triplebit profile graph.tb query.rq --memory-mib 8
build/triplebit pack old-graph.tb graph.tb
```

The bounded build streams N-Triples into temporary sort files and publishes
a v5 snapshot after its dictionary and indexes are complete. [Bounded builds](docs/snapshot-format.md#bounded-bulk-build)

The writer produces v5 snapshots and the eager reader accepts v1–v5.
An edit commits only its changes to the write-ahead log (WAL). Use
`build/triplebit checkpoint graph.tb` to fold committed changes into the
base snapshot. Use `backup`, `verify` and `restore` to move verified
committed state between databases. [Backup and recovery](docs/snapshot-format.md#backup-restore-and-verification)
For a managed dataset, run `dataset-update <dataset-dir> <request.ru>` for an atomic SPARQL Update
across default and named graphs. Use `dataset-transaction` for staged queries
and explicit commit/rollback. Run `dataset-checkpoint <dataset-dir>` to compact
changes across graphs and `dataset-vacuum <dataset-dir>` to reclaim obsolete
files once active transactions and backups finish. [Managed datasets](docs/architecture.md#cross-graph-transactions)

Queries without ORDER BY have unspecified output order.

## SPARQL operators and updates

TripleBit supports FILTER, OPTIONAL, ORDER BY, grouping and aggregates,
typed value comparisons, named snapshots, property paths and transactional
SPARQL Update. [Supported SPARQL syntax](docs/query-language.md)

## Measured performance

At commit [`83cadd91`](https://github.com/oeljeklaus-you/TripleBit/tree/83cadd91a0cd619f9e16b5c6cf7e20d4727c568e),
we measured 10 million distinct Stanford SNAP patent citation edges on the
same Linux host (AMD EPYC 9V45, four logical CPUs, 16.76 GB RAM). TripleBit
imported them in 22.3 s using 468 MiB of logical storage. The compared
Jena TDB2 and Oxigraph runs used 1,480 and 1,058 MiB respectively. Oxigraph
was faster on the selected warm HTTP queries; TripleBit's sustained updates
and checkpoint read tails were weaker. This is one workload with one main
relationship type, not a universal performance ranking. See [method, versions
and raw results](docs/v0.2-acceptance.md#s3--single-node-comparisons).

## Documentation

| Guide | What's inside |
| --- | --- |
| [Architecture](docs/architecture.md) | Component boundaries, a two-hop query walkthrough and the mapping to the TripleBit paper |
| [Query language and input](docs/query-language.md) | Supported grammar, result behavior and C++ lifetimes |
| [Snapshot format](docs/snapshot-format.md) | Disk layout, compatibility, integrity checks and publication rules |
| [Benchmarks](docs/benchmark.md) | Reproduction rules, expected result counts and measured results |
| [Storage](docs/storage.md) and [query engine](docs/query-engine.md) | Implementation guides |
| [Capability evidence](docs/capability-evidence.md) and [competitors](docs/competitors.md) | What is verified, partial or planned, and how to compare |
| [Security](SECURITY.md) and [operations](docs/operations.md) | Reporting, deployment, backup and recovery |
| [Contributing](CONTRIBUTING.md) | Build instructions, testing and where changes belong |
| [Changelog](CHANGELOG.md) and [roadmap](docs/roadmap.md) | Changes to behavior and planned milestones |

## Reference

Pingpeng Yuan, Pu Liu, Buwen Wu, Hai Jin, Wenya Zhang, and Ling Liu.
“TripleBit: a Fast and Compact System for Large Scale RDF Data.”
PVLDB 6(7), pages 517–528, 2013.
[Paper](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf)
