# TripleBit

[简体中文](README.zh-CN.md) · [Latest release](https://github.com/oeljeklaus-you/TripleBit/releases/latest) · [User guide](docs/wiki.md) · [Wiki](https://github.com/oeljeklaus-you/TripleBit/wiki)

**A durable RDF graph database, moving toward memory-first graph exploration.**

TripleBit is a single-node C++20 database for local knowledge graphs: store
RDF, query it with SPARQL, explore paths, and retrieve evidence with its source
and version. Compressed storage, write-ahead logging (WAL) and snapshots
remain the authoritative record. The memory-first direction accelerates
repeated graph reads; it does not turn TripleBit into a volatile cache,
replace RDF with a key-value model, or require the whole graph to fit in RAM.

**Try a concrete use case:** [shipment traceability in five minutes](examples/supply-chain/README.md)
links delayed containers to affected order lines and their evidence, rejects
invalid writes, and verifies a backup/restore with synthetic data. It runs
against current source; the same example has a verified, no-compiler
query-only walkthrough for the published v0.13.0 Linux CLI.

- **Core database:** Embedded C++ and CLI, RDF named graphs, documented
  SPARQL Query/Update coverage, WAL recovery, and verified backup/restore.
  The optional trusted-loopback HTTP workbench, Python and Java SDKs,
  scoped SHACL, and persistent text/vector/hybrid retrieval have
  [documented limits](docs/capability-evidence.md).
- **Named graph access in v0.6.0:** Separate opt-in loopback credentials for
  one named graph's [download](docs/http.md#graph-export-only-credentials),
  [ASK/SELECT](docs/http.md#graph-query-only-credentials), or
  [ground N-Triples append](docs/http.md#graph-append-only-credentials).
  Not shared-service authorization or clustering.
- **Single-node operations since v0.5.0:** Opt-in local credentials and private
  authorization decision audit, [Docker from source](docs/container.md), and
  [separate-target backup and restore](docs/operations.md#managed-dataset-upgrade).
  Linux CLI, Python and Java downloads are on GitHub; no image is published.
- **v0.7.0 memory preview:** A separate Linux x86-64 download bundles the
  matching CLI, Python wheel and experimental worker. It is off by default
  and accelerates shortest paths for one configured graph and an exact set
  of up to eight predicates. Warm-up and out-of-scope queries use disk.
  [Install and enable it](docs/operations.md#install-the-separate-linux-resident-preview)
  · [HTTP measurements](docs/benchmarks/m1-resident-http.md)
- **v0.7.0 batch RDF upload:** The optional RDF profile accepts bounded
  multipart [Graph Store POST](docs/http.md#bounded-multipart-graph-store-post)
  to one explicitly selected graph. All parts pass validation before a
  single atomic merge; existing write permissions still apply.
- **v0.8.0 verifiable recovery:** [Match a backup to its archive ID](docs/operations.md#pair-a-receipt-with-its-backup-archive)
  before restoring. An optional [restore receipt](docs/operations.md#verify-the-restored-catalog-from-its-receipt)
  identifies the new catalog version. The backup-only read takeover drill
  does not imply replication or automatic failover.
- **v0.8.0 JavaScript source preview:** A dependency-free [Node.js 24 reader](sdk/javascript/README.md)
  runs ASK/SELECT against the local service, including the existing opt-in
  single-graph query profile. No writes, remote mode or npm package.
- **v0.9.0 guarded local writes:** [Raw graph edit transactions](docs/operations.md#concurrent-managed-graph-edits)
  can reject a stale local catalog version and return the exact successful
  commit's version receipt. This does not change HTTP write permissions.
- **v0.9.0 offline batch source preview:** [Build, verify and apply one batch](experiments/offline_batch/README.md)
  from two small verified backups into an independent restored catalog.
  This is not installed with TripleBit and is not continuous replication or failover.
- **v0.10.0 fixed-version recovery reads:** The optional [loopback read mode](docs/http.md#fixed-version-managed-reads)
  serves SELECT/ASK at the verified target version and refuses queries if
  the catalog advances. [Ordered offline recovery and cut verification](experiments/offline_batch/README.md)
  remain bounded source experiments, not installed replication or automatic failover.
- **v0.11.0 ranked Java evidence:** The [Java 17 SDK](sdk/java/README.md#read-ranked-evidence)
  reads keyword, vector and hybrid evidence, including original RDF, graph,
  catalog version and source spans. It uses an existing opt-in loopback
  endpoint; service defaults and credentials are unchanged.
- **v0.12.0 SHACL paths and Node.js reader:** [Bounded SHACL paths](docs/shacl.md)
  extend read-only validation and guarded writes. The read-only
  [Node.js source SDK](sdk/javascript/README.md) adds TypeScript types,
  ranked evidence, graph catalog and versioned traversal. There is no npm
  package, remote mode or broader SHACL conformance claim.
- **v0.13.0 release:** Python and Java expose version-pinned shortest paths;
  managed SHACL expands bounded paths and managed disk reads improve
  particular query/replay workloads. [Release notes](CHANGELOG.md#0130)
  describe this published scope; later main-branch work is not included.
- **Earlier engine benchmark:** On 10M patent citation edges, the
  read-only adjacency prototype reduced warm 2–4-hop traversal p95 from
  **0.288 ms to 0.105 ms (2.7×)** versus the existing loaded traversal.
  This is an engine result, not HTTP speed. See [workload and results](docs/benchmarks/memory-traversal.md).

TripleBit follows the Triple Matrix idea from the
[2013 paper](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf); the storage
format, execution and measurements are this implementation's own.

![TripleBit architecture showing RDF builds and edits, indexed SPARQL queries, and durable snapshots](docs/architecture.svg)

## Quickstart

On compatible Linux x86-64 systems, [use the prebuilt CLI](docs/operations.md#install-and-start)
and run the example below with `bin/triplebit` instead of `build/triplebit`;
the CLI-only example does not need Python. On macOS, build from source.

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

[Single-node container preview](docs/container.md): build from this source checkout and run with a persistent volume and no published ports.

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
