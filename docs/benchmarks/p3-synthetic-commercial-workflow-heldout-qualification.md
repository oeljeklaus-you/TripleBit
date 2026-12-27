# Held-out fictional commercial workflow qualification / 独立虚构商业工作流验收

A separate fictional workload was checked with public source
`4950d16234cd1f4757b739dd6c79bf9034bfdc2d` (tree
`7d4406790d654e27c6b2f9fad8f0663d82068561`) using the unchanged [restricted
synthetic pilot runner](../private-pilot-input.md). The native CLI SHA-256
`c54d9f0881de96634455c56c9ddfbc1c578a06dccd4a00d1b66b2158e3b12c16` was from
the separately attested snapshot translation-unit rebuild/link at
`435d1ec485ceae77e9216d2b77d02bb83f174a1c`; its build result SHA-256 is
`edf2833ea5dad4baf534c7a52a91eb5cc7c3ee395dadaf997630ea4ddda8562d`.
The source/include/Makefile/Python trees were exact matches. This is
source-equivalent native execution, not a new independent full rebuild or
installed-package qualification. No existing database, external service or
customer data was used.

## Independent fixture and actual exact checks

The independent deterministic relational model (not the original tiny pilot
fixture, and not native-query-derived) generated 96 fictional orders,
96 lines, quantities 1–96, 96 initial shipment links with 0/1/2 shipments
per line, and 32 same-predicate shipment decoys in the default graph.
Four graphs include default, orders, shipments and an intentionally empty
graph. The initial graph counts were 32/192/96/0, and the named shipment
graph alone changed to 97 at the backup cut then back to 96 after deletion.
All 31 fixture files and all 31 reference occurrences were within the
restricted profile (166,054 cumulative referenced bytes). The bundle manifest
SHA-256 is `b1cbf17279fc5df1dc87381723fc999762ed65ec49a9c57a46d6a1ba493eac7e`;
the fixture inventory SHA-256 is
`c4dd1307e4eb5e2eb7d982a60669a43966cc06a89a276ebe44f4b9e0af241937`.

Actual execution exited 0, with exact source, artifact and bundle pins
before and after. Eleven read groups (17 measured serial reads plus six
warmups) matched independently computed typed oracles:

| Read shape | Exact expected and observed result |
|---|---|
| Point hit / miss | 1 typed row / 0 rows |
| Cross-graph shipment bag | 96 projected rows, 64 distinct orders, 32 duplicate rows |
| Ordered quantity range, OPTIONAL shipment | 16 / 16 / 15 rows across initial, backup cut and final states; zero and multiple shipments, typed integer quantities, no false match from default-graph decoys |
| ASK under five epoch controls | false before insert, true after insert and for old link at cut, false for deleted link and true for inserted link at final |

Two original recorded, version-fenced ground writes committed exact deltas
(inserted, deleted) = (1, 0) then (0, 1). A backup was selected after the
first acknowledged write. All six full sorted RDF, graph roster and durable
receipt inventory checks matched the independent model:

| Exact state | RDF rows | Graphs | Receipts | Canonical sorted RDF SHA-256 |
|---|---:|---:|---:|---|
| Initial and before write | 320 | 4 | 0 | `5751dad7f39f082b670c411eeb8716309449136aad059b276728b395bf181f26` |
| After insert, selected backup and restored | 321 | 4 | 1 | `0148c551f2e988beeb6e695f7afc23b1066ad30b20b813fcdf8d1b66f9ad1adb` |
| After delete and original final | 320 | 4 | 2 | `88aeddd157527aecc21f6784885affc1ae62fa6952d892ff2afb53d103313760` |

The original final dataset has a **different digest** from the initial
dataset despite equal row counts. The independent restore retained the
original first receipt; later delete receipt was absent in inventory and
the public receipt lookup. Original final remained intact.

## Evidence and boundaries

The completion marker is `synthetic_correctness_only`,
`application_acceptance: false`. Report SHA-256
`2e01845a3a55a12a674a1220b51aba2af66d8238a11c7de9dff131f7c5c0c3cb`;
independent verification output SHA-256
`5636f97287758d715cc22592a66739235a21acf3962832cd714870c02b6f9ab2`;
208-file evidence manifest SHA-256
`ff5408476d28a49680e8e6c71cdfcb562226cc7e47210ec7df82fdc06c45f320`.
The same original guard passed: 120-second wall, 512 MiB sampled RSS,
64 MiB private logical space, 16 MiB per-file, 5 GiB continuing workspace
and 2 GiB separate temporary free floors. Linux x86-64/glibc/ext4,
two effective CPUs and owner-only disposable catalog; native/service AS
128/512 MiB. Outer 38 samples yielded RSS peak 86,757,376 bytes,
private logical peak 4,688,917 bytes, workspace minimum 6,537,924,608
bytes and temporary free 5,224,296,448 bytes. No guard event, missed
samples or leftover children. Internal 84 samples: service/CLI RSS
peak 56,381,440 bytes, private logical peak 4,687,361 bytes, workspace
minimum 6,537,928,704 bytes, no monitor failure. These are sampled resource
observations, not instantaneous memory/disk guarantees.

No auto retry, production performance, throughput, P95/P99, SLA, production
RPO/RTO or real business/customer acceptance claim. The independent
fictional model adds a second distinct correctness example only.

## 中文摘要

在公开源码 `4950d16`、源码等价原生制品 `c54d9f` 上，使用未改动的合成试点工具，
另行执行独立虚构商业模型并退出0；并非重新完整编译或安装包验收。96个订单/行项目、
初始96条出货关系及32条默认图误导关系、四张图含空图，均由独立关系模型生成。
11组、17次计数读取+6次预热精确通过：点查1/0、跨图投影 bag 96行/64个不同订单、
OPTIONAL 范围结果16/16/15行（零/多出货、类型化整数，排除错图匹配）、5个 ASK。
两笔原版本约束写入、6次全量 RDF/图清单/回执核验、选定备份及独立恢复均准确；
320→321→320条，原库最终2回执，恢复321条/1回执，后续删除回执不存在。
初始与原库最终数量相同但精确 RDF 哈希不同。原资源保护未触发，无遗留进程和重试；
208文件证据清单及精确哈希见上。仅证明此独立虚构工作流的合成正确性，不代表
实际客户业务、生产 SLA、吞吐、尾延迟或 RPO/RTO 达标。
