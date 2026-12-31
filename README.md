<div align="center">

<img src="docs/assets/triplebit-mark.svg" width="92" height="92" alt="TripleBit graph mark">

# TripleBit

**A compact RDF graph database for real-time relationship queries**

TripleBit is built for applications that need to store and query connected
facts efficiently on one machine. Its C++20 engine combines compressed triple
indexes with SPARQL, durable on-disk storage and a separate experimental
in-memory preview. Start with the stable prebuilt CLI, then connect a local
Python or Java application.

[Download stable v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) · [Get started](#quickstart) · [Documentation](docs/wiki.md) · [Benchmarks](docs/benchmarks.md) · [中文](README.zh-CN.md)

</div>

## Start with the build you can run

| Build | What is available today |
| --- | --- |
| [Stable v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) | Durable single-node RDF/SPARQL CLI and matching integrations; use this for reproducible deployments. |
| [Experimental v0.15.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.15.0) | Linux serial, volatile memory-session CLI for bounded experiments; not a durable or concurrent service. |
| Current source (main) | Later source changes and internal immutable-generation work; one writer per graph. These are not automatically included in either download. See [capability evidence](docs/capability-evidence.md). |

[Run a two-hop query below](#quickstart) · [Trace a delayed shipment with fictional data](examples/supply-chain/README.md) · [Benchmark reproduction and current comparison status](docs/benchmarks/current-scorecard.md)

## Quickstart

### Try the published Linux CLI — no compiler or Python

On an Ubuntu 24.04-compatible x86-64 system with the documented
[native dependencies](docs/operations.md#linux-release-operations),
download the exact published [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
archive, verify its SHA-256 and query a new disposable graph:

```sh
work=$(mktemp -d) &&
archive=TripleBit-0.14.0-linux-x86_64.tar.gz &&
curl -fL --silent --show-error --proto '=https' --proto-redir '=https' --connect-timeout 30 --max-time 90 --max-filesize 4194304 \
  "https://github.com/oeljeklaus-you/TripleBit/releases/download/v0.14.0/$archive" \
  -o "$work/$archive" &&
(cd "$work" && printf '%s  %s\n' \
  'e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721' \
  "$archive" | sha256sum --strict -c -) &&
mkdir "$work/install" &&
tar -xzf "$work/$archive" -C "$work/install" &&
cd "$work/install" &&
db="$work/db" &&
bin/triplebit dataset-create "$db" &&
printf '%s\n' 'INSERT DATA {
  <urn:alice> <urn:knows> <urn:bob> .
  <urn:bob> <urn:knows> <urn:carol> .
}' | bin/triplebit dataset-update "$db" - &&
printf '%s\n' 'SELECT ?person WHERE {
  <urn:alice> <urn:knows> ?friend .
  ?friend <urn:knows> ?person .
}' | bin/triplebit dataset-query "$db" -
```

Expected result: `<urn:carol>`. This example was actually verified against the
[published asset](docs/benchmarks/p3-linux-package-d01f18f-qualification.md#published-v0140-quickstart),
not a source build. Connection/download time depends on the network.

### Choose a package or integration

| Platform | Installation |
| --- | --- |
| Linux x86-64 | [Native CLI and optional Python wheel](docs/operations.md#install-and-start); separate opt-in resident preview and Java JAR/POM |
| macOS arm64 | [Published native archive and embedded wheel](docs/macos-package.md#install-the-published-v0140-macos-arm64-package); qualified on macOS 26.7.3, linker minimum 26.7; not Developer ID signed or notarized |
| Other environments | [Build the exact tagged source](CONTRIBUTING.md#build-and-test) using C++20 and the documented dependencies; no Intel Mac, older macOS or Windows binary support claim |

For optional [Python, HTTP and Java integration](docs/wiki.md#quickstart),
use the matching installed version. Source builds use `make -j4 all test`
and `build/triplebit` instead of `bin/triplebit`.
The [read-only doctor](docs/doctor.md) is a later CI packaging capability,
**not included in the public v0.14.0 release**.

## Why TripleBit?

Relationships are often the most valuable part of a dataset. TripleBit
focuses on resource-efficient RDF storage and responsive, exact relationship
queries for knowledge graphs, local AI and operational applications.

The read-only resident traversal helper is a separate opt-in experiment; it is not a general in-memory SPARQL engine.

| Compact by design | Trustworthy data | Evidence-driven exploration |
| --- | --- | --- |
| Compressed dictionaries and indexed triples; bounded disk execution for eligible queries. | Atomic managed transactions, WAL recovery, snapshot verification and backup/restore. | Named graphs, bounded multi-hop paths, scoped SHACL and source-backed text/vector/hybrid evidence. |

## What you can build

- **Supply-chain traceability:** connect orders, shipment batches, containers,
  suppliers and invoice evidence. [Run the synthetic five-minute demo](examples/supply-chain/README.md).
- **Knowledge graphs:** integrate RDF from multiple sources, query across
  named graphs and validate a scoped data-quality rule set.
- **Local AI and research applications:** retrieve ranked evidence and original
  RDF edges from an inspected document revision, or explore connected facts
  for downstream applications. No built-in LLM service is required.

The published v0.14.0 Linux prebuilt CLI and its same-source query-only
script trace **140 loaded pieces across two customer orders** without a
compiler. The expanded source example also tests guarded updates and
recovery. Both use fictional data, not customer records.

## Capabilities

| Area | Available scope |
| --- | --- |
| Data model & query | RDF terms, default and named graphs, supported SPARQL Query/Update operators, indexed access, bounded disk reads and eligible parallel scans/joins |
| Data interchange | RDF formats and SPARQL HTTP/Graph Store within the documented profile; optional RDF adapters |
| Transactions & recovery | Atomic managed cross-graph transactions, WAL, checkpoints, integrity checks, backup/restore and version-pinned workflows |
| Graph exploration | Bounded neighbors and unweighted shortest paths with original edge identity; opt-in resident traversal preview |
| Knowledge quality & retrieval | Scoped SHACL checks with guarded rollback; persisted lexical/vector/hybrid retrieval and source/version evidence |
| Interfaces | C++20 library, CLI, trusted-loopback SPARQL HTTP workbench, Python and Java SDKs; Node.js/TypeScript source SDK preview |

Published v0.14.0 highlights (within the documented profiles):
[explicit staged writes](docs/http.md#staged-sparql-update-sessions-opt-in-loopback)
with no read-your-writes, [bounded personalized rank](docs/http.md#optional-authenticated-personalized-rank)
on authenticated numeric-loopback HTTP or explicitly verified HTTPS with
Python, Node.js and Java, [calendar SHACL constraints](docs/shacl.md#numeric-and-calendar-ranges),
and [correlated EXISTS/NOT EXISTS](docs/query-language.md#minus-and-assignments)
in BIND group assignments and non-grouped, non-aggregate SELECT projections
and direct ORDER BY expressions. In v0.14.0, grouped/aggregate projections and
ordering, aggregate arguments and GROUP BY expressions with EXISTS remain excluded.
Verified local TLS paths, graceful stop and bounded audit rollover are
opt-in or scoped operational features; they do not add remote tenancy.

**Unreleased main examples:** grouped/aggregate SELECT [HAVING EXISTS](docs/query-language.md#minus-and-assignments),
a [restricted grouped projection](docs/benchmarks/p1-grouped-select-exists-qualification.md)
and [restricted grouped ORDER BY profile](docs/benchmarks/p1-grouped-order-exists-qualification.md)
(plain triple/GRAPH witnesses using constants, grouping keys or visible SELECT aliases),
[conditional COUNT/SUM aggregate arguments](docs/query-language.md#minus-and-assignments)
(optional DISTINCT IF(EXISTS/NOT EXISTS, term, term) with plain triple/GRAPH witnesses),
[one to four independent aliased direct GROUP BY EXISTS/NOT EXISTS keys](docs/benchmarks/p1-multiple-group-key-qualification.md)
(nonempty plain triples and fixed IRI GRAPH, optional simple variable keys),
[SHACL float/double datatype validation](docs/shacl.md#floating-point-datatype-checks),
[bounded timezone-required timestamps](docs/shacl.md#timezone-required-timestamp-datatype),
[SHACL bounded leaf disjunction](docs/shacl.md#bounded-disjunction-of-leaf-node-shapes),
[conjunction and exclusive choice](docs/shacl.md#bounded-conjunction-and-exclusive-choice-of-leaf-node-shapes),
[negation](docs/shacl.md#bounded-negation-of-a-leaf-node-shape),
[qualified cardinality](docs/shacl.md#bounded-qualified-cardinality-of-leaf-node-shapes) and
[bounded sibling exclusion](docs/shacl.md#bounded-qualified-sibling-exclusion),
[bounded one-level node conformance](docs/shacl.md#bounded-one-level-node-conformance),
verified Node.js HTTPS graph creation, an opt-in recorded-write execution
deadline, and [checked disk cursor interior probes](docs/benchmarks/p3-checked-cursor-interior.md)
are later source changes, not features of the v0.14.0 downloads. General
grouped projection and ordering witnesses, other aggregate-argument witnesses and
general graph-bearing GROUP BY expressions remain excluded.

See [capability evidence](docs/capability-evidence.md) for the verified
surface, limits and tested revisions, the [single-node readiness checklist](docs/single-node-readiness.md)
for exact package evidence and remaining gates, and [the changelog](CHANGELOG.md)
for release-by-release changes.

**Deployment scope:** single node, local or trusted-loopback applications.
The Linux resident helper is a separate opt-in traversal preview, not a general
in-memory SPARQL engine. The volatile memory-session preview is separate from
the durable stable engine. Shared production authorization, distributed
queries, automatic failover, and complete SPARQL/SHACL/RDFS/OWL conformance
are not claimed.

## Performance, measured with exact results

Selected historical same-host experiments on specific datasets, not universal rankings. The [current comparison scorecard](docs/benchmarks/current-scorecard.md) separates planned current-source runs from measured historical evidence.

| Workload | Measured result | Evidence |
| --- | --- | --- |
| 10M distinct patent citation edges | TripleBit 468 MiB logical storage; Jena TDB2 1,480 MiB; Oxigraph 1,058 MiB | [Comparison and method](docs/v0.2-acceptance.md#s3--single-node-comparisons) |
| 10M edges, warm 2–4-hop traversal | Native prototype p95 0.288 → 0.105 ms (2.7× lower) | [Experimental traversal](docs/benchmarks/memory-traversal.md) |
| 1M main-predicate rows, three-pattern disk join | Native p95 1.922 → 1.445 ms and 1.926 → 1.642 ms in two paired rounds; 40.3% fewer read calls | [Source optimization](docs/benchmarks/p2-runtime-multibgp.md) |

The latter two compare TripleBit paths or revisions, not competing engines.
The earlier same-host comparison found faster selected warm HTTP queries
in Oxigraph and weaker TripleBit sustained writes/checkpoint tails.
The latest native join gain was not uniform end-to-end HTTP acceleration.
The later [synthetic mixed workload](docs/benchmarks/p3-business-mixed-constant-range.md)
verified 4,800 reads and 480 fenced transactions exactly, but found no
reproducible concurrent speedup; adverse arms are retained.
[Full benchmarks, datasets and reproduction instructions](docs/benchmarks.md).

## Documentation

| Start here | Go deeper |
| --- | --- |
| [User guide and installation](docs/wiki.md) | [CLI reference](docs/command-surface.md) · [SPARQL](docs/query-language.md) |
| [Python and HTTP](docs/http.md) · [Java SDK](sdk/java/README.md) · [Node.js SDK](sdk/javascript/README.md) | [Graph exploration](docs/graph-exploration.md) · [SHACL](docs/shacl.md) · [Retrieval](docs/retrieval.md) |
| [Operations and recovery](docs/operations.md) | [Container source preview](docs/container.md) · [Security](SECURITY.md) |
| [Architecture](docs/architecture.md) | [Storage](docs/storage.md) · [Query engine](docs/query-engine.md) · [Snapshot format](docs/snapshot-format.md) |
| [Release notes](CHANGELOG.md) | [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md) |

## Project status

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0) is published at source
`4b7f88d`. All eight release assets were independently downloaded and
checksum-verified, including two separately attached macOS arm64 files.
The pinned v0.13.0 demo remains a verified historical example. Exact
platform qualification and limits are in the [readiness report](docs/single-node-readiness.md).
For a stable, reproducible deployment, pin the release tag and
validate its artifacts, not just the wheel filename. Current experimental
or source-only features are explicitly marked in the linked guides.

For the later source `d01f18f`, an [exact Linux CI package qualification](docs/benchmarks/p3-linux-package-d01f18f-qualification.md)
verified the fresh native archive and wheel, source-specific notices and
installed doctor. This is an Actions artifact, **not a new GitHub Release**.
The latest doctor-enabled Mac package has not been independently qualified.

This source revision is licensed under [Apache License 2.0](LICENSE) for
the project’s own materials; see [NOTICE](NOTICE), the separate third-party
terms and [provenance review](docs/third-party-provenance.md). This change does not alter previously published v0.14.0 assets or tag.
Please use the
[contribution guide](CONTRIBUTING.md) for reproducible reports and
[security policy](SECURITY.md) for private vulnerability reports.

The implementation follows the Triple Matrix idea from Pingpeng Yuan, Pu Liu, Buwen Wu, Hai Jin, Wenya Zhang, and Ling Liu,
[TripleBit: a Fast and Compact System for Large Scale RDF Data](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf),
PVLDB 6(7):517–528, 2013. This implementation's storage, execution and benchmark
results are its own.
