# Read-only SHACL cardinality checks

The first S5 slice implements an explicit subset of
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
expressions, datatype/class constraints and transaction enforcement are
not silently accepted. Class and datatype support and an opt-in
commit-time validation guard are separate S5 work. This command is read-only
and does not enforce any rule on existing write commands.

The CLI regression exercises conforming and non-conforming graphs,
blank property shapes, duplicate target references, invalid cardinality
literals, unsupported targets, and exact retention of the catalog and
data after validation. The broader W3C test suite and Jena cross-check
remain S5 acceptance work.

简体中文：本命令目前只检查指定图中的属性数量，不会使用其他图的数据抵消违规，
也不会拦截或提交事务。结果为 JSON，退出码 0 通过、3 有违规、1 表示输入无效
或形状规则超出支持范围。类型、类及整笔回滚是 S5 的后续交付。
