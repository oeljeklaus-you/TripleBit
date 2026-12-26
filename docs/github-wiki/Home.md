# TripleBit documentation

**Compact, durable RDF graph database for local knowledge graphs**

TripleBit connects structured facts through RDF and SPARQL, with versioned
evidence, graph exploration, and verified recovery. Built in C++20 to run
on one machine.

[Download latest release](https://github.com/oeljeklaus-you/TripleBit/releases/latest) · [Getting started](Getting-Started) · [中文文档](Chinese-Guide)

## Choose your path

| Build | Integrate | Operate |
| --- | --- | --- |
| [Install & run your first query](Getting-Started) | [HTTP and SDKs](Integrations) | [Maintenance and recovery](Operations) |
| [Learn the architecture](Architecture) | [Explore paths and evidence](Integrations#graph-exploration-and-evidence) | [Deployment boundaries](Operations#deployment-boundaries) |
| [Explore the five-minute demo](https://github.com/oeljeklaus-you/TripleBit/tree/main/examples/supply-chain) | [CLI and SPARQL reference](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/command-surface.md) | [Performance methodology](Performance) |

## Product capabilities

| Capability | Scope |
| --- | --- |
| RDF database | Default/named graphs, SPARQL Query/Update coverage, compressed storage, indexed and eligible bounded disk queries |
| Reliable updates | Managed atomic transactions, WAL, snapshots, integrity verification, backup and restore |
| Exploration | Bounded neighbors, unweighted shortest paths, optional resident traversal preview |
| Knowledge quality and evidence | Scoped SHACL; persistent text/vector/hybrid retrieval with original RDF, source and version |
| Integration | C++20, CLI, trusted-loopback HTTP, Python and Java SDKs, Node.js/TypeScript source preview |

**Start with a real workflow:** the supplied synthetic traceability example
follows a delayed container to two customer orders and 140 loaded pieces.
The published CLI supports a query-only walkthrough; the current source
example adds guarded changes and recovery.

## Release and scope

The installation pages pin [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
(`4b7f88d`), with eight independently verified assets including separate
macOS arm64 files. Match package versions and checksums. Later main-only
features (Node.js HTTPS graph creation, grouped HAVING EXISTS, restricted
grouped SELECT EXISTS projection and ordering, conditional aggregate witnesses, one direct aliased GROUP BY witness, recorded-write execution timeout and
checked disk cursor interior probes) require a matching source build.
TripleBit currently targets single-node and trusted-local workloads;
general remote production access, distribution/automatic failover and
full standards coverage are not claimed.

[Release notes](https://github.com/oeljeklaus-you/TripleBit/releases/latest) ·
[Verified capabilities](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/capability-evidence.md) ·
[Roadmap](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/roadmap.md) ·
[Security](https://github.com/oeljeklaus-you/TripleBit/blob/main/SECURITY.md)
