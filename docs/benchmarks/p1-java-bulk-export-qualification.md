# Java verified bulk TSV qualification / Java 批量 TSV 安全导出验收

The Java 17 SDK now exposes the existing opt-in managed bulk SELECT TSV
endpoint via explicit default- or named-graph methods requiring an exact
catalog version. The endpoint, interactive limit, authorization rules and
native storage engine are unchanged. See the [Java SDK guide](../../sdk/java/README.md#verified-bulk-select-tsv)
for the API, ownership and cleanup requirements.

## Exact local qualification

The implementation and regression profile were tested on candidate
`a115443a994644612c73f23bd8f5ed76aef52fe9`, with separate large-result
fixture and documentation successor `aac5f60eb8a45bf545e89349dc018ced014f2343`.
Production Java sources were identical between those two candidates.
The independently attested native binary was built from the same native,
HTTP service and dependency sources as `cd0964e` (binary SHA-256
`dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`).
The toolchain was actual Eclipse Temurin JDK 17.0.21.1+2, with both
production and test source compilation using `javac --release 17`.
Locally available dependencies were pinned by exact JAR digests. Maven
was not available; the local package was built from the compiled classes,
then exercised with the package integration fixtures. This does not
qualify Maven's lifecycle or a publicly released artifact.

- **79/79 JUnit tests passed**, zero skips/failures, and the full existing
  offline package fixture suite including HTTP and explicitly trusted TLS,
  read/write boundaries, staged transactions, receipts, cancellation,
  ranking, bounded graph queries and operator controls passed.
- A separate initial capped JDK17 focused run was refused by the VM when
  creating a native selector thread (EAGAIN). The adverse result was
  retained. The subsequent run used harness-only bounded glibc arenas,
  SerialGC and 512 KiB Java thread stacks under the same address-space
  limit; all five focused tests passed. No product cap or failure rule
  changed. The focused cases include malformed or oversized responses,
  digest/version mismatch, premature EOF, invalid UTF-8, interruption,
  exact typed TSV bytes, private spool permissions and cleanup.
- Actual managed HTTP and trusted TLS were exercised against independent
  typed RDF TSV expected bytes; authorized read/operator succeeded, wrong
  role returned 403 and stale version 409, the graph selector was encoded
  once and the source catalog remained unchanged.

## Actual large-result acceptance

One distinct managed synthetic fixture contained 24,000 source rows and
projected 48,000 result rows (including exact duplicate projections).
The independent expected RDF TSV byte stream matched both the native
export and Java verified export, including row count and SHA-256:

| Gate | Observed result |
| --- | --- |
| Exact result rows | 48,000 |
| Exact result bytes | 37,008,007 |
| SHA-256 | `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed` |
| Ordinary interactive request | 413, existing cap unchanged |
| Explicit version-pinned bulk request | 200 |
| Spool and current catalog | private directory 0700/file 0600; removed on close; HEAD/version unchanged |

The large-result acceptance and full package fixture suite completed
without resource guard stops; the earlier VM thread refusal remains
recorded. This is correctness/integration evidence on a Linux POSIX
filesystem, not a maximum-throughput or latency benchmark, complete
SPARQL 1.1 result conformance, remote tenancy, or non-POSIX support.

## 中文摘要

Java 17 SDK 新增显式默认图/单命名图固定版本批量 SELECT TSV 导出，保持原有
交互式查询上限与服务权限。实际 Temurin 17 使用 `--release 17` 编译，79 项
JUnit 全通过，完整本地打包回归及 HTTP/可信 TLS 原生对照通过；本机没有 Maven，
因此不宣称 Maven 生命周期已验收。一次初始受限 JVM 创建线程失败已保留，随后
仅调整测试进程运行参数且不放宽资源上限，五项针对性验证通过。独立大结果测试
精确核对 48,000 行、37,008,007 字节及 SHA-256；普通请求仍拒绝超限（413），
显式批量请求成功（200），私有临时文件按预期清理，数据版本与 HEAD 不变。
这不是性能基准，也不扩大到其他平台或远程访问承诺。
