# Optional RDF parser qualification: offline source and hosted installed profiles / 可选 RDF 解析器：离线源码与托管安装验收

This is functional qualification of the optional `rdf` extra, not a new
mandatory dependency, throughput benchmark, or production workload.
The tested source is `7476d01dfd56112311c5f63441055d6fc837775a`
(tree `1bbbb98ff1c05a96a2c7b71a031fa835ffdce65a`);
the source-only local run used the previously verified native executable,
SHA-256 `dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`,
with all tracked build dependencies unchanged. The earlier bare HTTP
suite's optional-parser skip is retained as its actual scope; this
separate run closes only the missing parser-enabled source exercise.

本次为可选 `rdf` extra 的功能验收，并未新增必选依赖，不是吞吐压测、
真实业务或生产验收。源码和原生二进制如上，原生构建依赖未改变。
此前不安装解析器的 HTTP 回归实际跳过可选解析路径，该历史结果保留；
本次独立验证启用解析器后的源码功能。

## Local offline source-only exercise / 本机离线源码验收

The project declares `rdflib==7.1.4` under `rdf`; on Python 3.12 its
required parser dependency permits pyparsing 3.3.4. A fresh isolated
Python 3.12 environment installed only the following previously
verified wheel bytes, with hash-required, no-index, no-cache, no-deps
wheel installation. No network download or package dependency change
was made. Exact dependency versions and imports from the fresh
environment, and the HTTP module from the exact source, were checked.

| Wheel | SHA-256 |
| --- | --- |
| rdflib-7.1.4-py3-none-any.whl | `72f4adb1990fa5241abd22ddaf36d7cafa5d91d9ff2ba13f3086d339b213d997` |
| pyparsing-3.3.4-py3-none-any.whl | `908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac` |

All four stages exited zero (environment, offline install, actual
`graph_store_multipart` in [the existing HTTP fixture](../../tests/http_service.py),
and [RDF format round trips](../../tests/rdf_formats.py)).
There was no optional-parser skip. The actual multipart fixture
explicitly completed its atomic bounded-document merge and preserved
graph and blank-node scope. Its checks include authentication and
profile denial, malformed documents, body/part/triple/term bounds and
parser/body timeout, no publication on refusal, one atomic publication
for a valid batch, independently parsed exact two distinct blank nodes
and four statements, unaffected graphs, legacy and bounded writer gates.
The RDF formats fixture completed reviewed Turtle/N-Quads/TriG and
RDF/XML/JSON-LD handling, shared blank identity, empty graphs, scoped
exports, scratch/input spill and atomic failed-import invariants.

Original bounded run: CPU4, 300 s aggregate, 1 GiB per-process AS and
sampled child-tree RSS, 512 MiB owned logical-file cap, workspace
free >=5 GiB and independent scratch free >=2 GiB. No guard triggered;
four directly owned stages were reaped without leftovers. Sampled
peak child-tree RSS 109,871,104 B and private logical files 16,533,902 B;
minimum workspace/scratch free 11,287,732,224 / 5,224,275,968 B.
208 resource samples, zero missed slots, maximum interval 0.225 s.
These are sampled, not continuous maxima or hard aggregate quota proof.

本机用此前已验证哈希的两个 wheel，在全新隔离 Python 3.12 环境离线安装，
固定 RDFLib 7.1.4 与 pyparsing 3.3.4，并检查实际版本与导入路径。
创建环境、离线安装、现有真实 multipart Graph Store、现有 RDF 格式
往返四阶段全部退出0，无跳过；multipart 合法批次原子合并、两个独立空白节点
与四条语句精确核验、其他图不变，鉴权/作用域拒绝、恶意或超限输入、解析及请求
体超时均保持原有边界。RDF 格式往返还检查共享空白节点、空图、图范围导出、
暂存空间溢出保护与失败导入原子性。原有 CPU4、全程300秒、单进程 AS 及
子进程树 RSS 采样1 GiB、私有文件512 MiB、工作空间可用5 GiB、
独立 scratch 可用2 GiB 保护不变，未触发保护，四个直接所属阶段进程全部
回收。RSS采样峰值109,871,104 B，私有逻辑文件峰值16,533,902 B，
最低可用空间11,287,732,224 / 5,224,275,968 B；
208次采样、0漏采、最大间隔0.225秒。不视为硬总量配额或连续峰值证明。

## Separate current hosted installed profile / 独立当前托管安装验收

The exact-source [CI release-artifacts job](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52048879839/job/160934918559)
completed successfully. Its actual logs report installation of
RDFLib 7.1.4 and **pyparsing 3.2.3** for the installed-wheel RDF profile
(a different dependency pin from the local source-only run), and
successful checks of both the bare and RDF installed profiles against
the same wheel. The job logs identify the CI candidate artifacts:

| CI candidate artifact | SHA-256 from hosted job |
| --- | --- |
| TripleBit-0.14.0-linux-x86_64.tar.gz | `fd74eda2206ce08536b53bc8057e50f02fc799f4acef824e637ccaa6bf71e2ab` |
| triplebit_http-0.14.0-py3-none-any.whl | `8ca4f14223f3d461f1de8516b97c5188e1550222e4b745396cbd5a6541cb7a1e` |

The existing [installed profile fixture](../../tests/installed_rdf_profiles.py)
requires a genuinely isolated installed wheel, asserts parser presence
only for the RDF profile, and checks bare multipart 415
`rdf_dependency` with HEAD unchanged versus RDF-enabled multipart 201,
isomorphic exact graph readback, and native dataset verification.
The hosted logs explicitly show bare-profile safe import refusal and
bare-profile verification, then installed multipart merge and RDF-profile
verification, each with the same pinned wheel hash. These are hosted
actual results and reported artifact digests, not an independent local
download or installed-artifact exercise on the local host.

Earlier [predecessor CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52043440805)
on `bafd411` separately exercised the source HTTP parser-enabled
suite on Linux and macOS with RDFLib 7.1.4 / pyparsing 3.3.4
and the installed profile with pyparsing 3.2.3. Its logs explicitly
showed the multipart success marker. That is historical evidence,
not the current source run. At this report's review, the current
Linux/macOS source jobs were still in progress; their final status
is a separate gate.

当前精确源码的托管 CI release-artifacts 作业成功；日志明确显示安装
RDFLib 7.1.4、**pyparsing 3.2.3**，并完成同一 wheel 的 bare 与
RDF 两个隔离安装验收，后者打印实际 multipart 合并成功；前者无
解析器拒绝导入且不改目录。安装测试分别要求 bare multipart 415/HEAD
不变，RDF multipart 201/同构精确读取/原生目录核验。上表校验值来自
托管作业，并非本机独立下载。此处为 CI 候选制品，不是新正式发布。
先前 `bafd411` 的 Linux/macOS 启用解析器源码测试及安装测试也有实际
成功日志，作为独立历史证据保留；当前 Linux/macOS 源码作业在评审时
仍在运行，不将前任版本的结果代替当前结果。

**Scope:** optional parser functionality passes in this exact guarded
local source-only profile and the exact hosted installed profile.
No claim of new release publication, full cross-platform installed
upgrade/rollback, network/tenant security, representative customer data,
or performance SLA follows. / **范围：** 通过上述精确本机源码与托管安装
可选解析器功能验收，不代表新正式发布、所有平台安装升级回滚、
公网/租户安全、真实客户数据或性能 SLA。
