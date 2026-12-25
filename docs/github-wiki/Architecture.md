# Architecture

[Home](Home) · [Performance](Performance) · [Operations](Operations)

TripleBit's authoritative model is compact RDF storage backed by
durable snapshots and WAL. Managed datasets provide named graphs and
atomic catalog publication; query execution uses indexes, with disk
or resident paths selected within documented bounds.

![Storage and query architecture](https://raw.githubusercontent.com/oeljeklaus-you/TripleBit/main/docs/architecture.svg)

| Component | Documentation |
| --- | --- |
| Engine and managed graph transactions | [Architecture](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/architecture.md) |
| Dictionary, indexes and disk layout | [Storage](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/storage.md) |
| Snapshots, WAL and compatibility | [Snapshot format](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/snapshot-format.md) |
| Query planning, scans and joins | [Query engine](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/query-engine.md) |
| Residency and bounded exploration | [Resident preview](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/operations.md#optional-resident-helper-from-source) |

Memory-first exploration does not make TripleBit a volatile cache or a
general all-in-memory SPARQL engine. The preview accelerates bounded eligible
traversals; ordinary durable execution remains available.

[Implementation reference](https://www.vldb.org/pvldb/vol6/p517-yuan.pdf):
Yuan et al., TripleBit, PVLDB 6(7), 2013. This implementation's storage,
execution and measurements are its own.
