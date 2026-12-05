# SHACL cardinality checks

The current S5 implementation supports an explicit subset of
[SHACL Core](https://www.w3.org/TR/shacl/) without external runtime
dependencies:

```sh
triplebit dataset-validate data DEFAULT '<urn:shapes>'
triplebit dataset-validate data '<urn:current>' '<urn:shapes>' --graph-memory-mib 8
```

The data and the named shapes graph are selected from one committed catalog.
Neither archived graphs nor triples in the shapes graph can satisfy a data
constraint. The supported subset is explicit IRI `sh:targetNode` targets,
node-to-property `sh:property` links or directly targeted property shapes,
one IRI `sh:path`, and single `sh:minCount` / `sh:maxCount` bounds.
Bounds are non-negative base-10 `xsd:integer` values representable as
64-bit unsigned integers. Optional shape types and label/comment annotations
are also supported. At most 4,096 shape triples, 4,096 distinct
(focus, property shape) checks and 1,024 bytes per shape term are allowed.

Output is JSON, not a general SHACL RDF report.
Exit 0 means conforming, 3 means violations, and 1 means invalid input or
unsupported shapes. Violations contain the source shape, focus node, path,
constraint kind, actual count and bound. Other target types, property path
expressions and datatype/class constraints are not silently accepted.
Class and datatype support are separate S5 work. This command is read-only.

The CLI regression exercises conforming and non-conforming graphs,
blank property shapes, duplicate target references, invalid cardinality
literals, unsupported targets, and exact retention of the catalog and
data after validation. The broader W3C test suite and Jena cross-check
remain S5 acceptance work.

## Optional commit guard

```sh
triplebit dataset-update data changes.ru --validate DEFAULT '<urn:shapes>'
triplebit dataset-transaction data batch.txt --validate '<urn:current>' '<urn:shapes>'
```

The guard validates the final staged view of the selected data graph, using
an unchanged named shapes graph from the transaction's original catalog.
Intermediate states in the batch may be invalid. A batch attempting to
change its shapes graph or using `BEGIN GRAPH EDITS` is rejected.
If validation passes, the original catalog must still be current under the
writer lock; even an unrelated concurrent publication causes a conflict.
Validation failures produce the same JSON report on stderr with exit 3,
and publish **none** of the staged edits, including edits to other graphs.
Invalid shape rules or input and catalog conflicts use exit 1.

This is an explicit per-transaction opt-in, not a stored database policy.
Ordinary CLI updates, HTTP and existing unguarded transactions do not opt in.
The C++ equivalent is `DatasetStore::Transaction::commit_validated()`;
`ShaclViolation` exposes the report. Tests cover archived data isolation,
changes to the rule graph after validation, and final-state repairs.

简体中文：只读命令仅检查指定图。普通托管事务可用 `--validate`，按最终暂存数据
校验；发现违规时，整笔事务（包括其他图的修改）均不落盘。校验期间若有并发提交，
本次提交会报冲突。此选项不会改变普通写入或 HTTP 的行为；类型和类约束仍未支持。
