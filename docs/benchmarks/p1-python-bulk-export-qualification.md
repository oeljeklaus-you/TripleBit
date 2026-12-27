# Python verified bulk TSV qualification / Python 批量 TSV 安全导出验收

The Python SDK provides explicit default- and single-named-graph bulk
SELECT TSV methods with an exact catalog-version pin. The opt-in server
endpoint, authorization profile, native engine, and ordinary interactive
result limit are unchanged. The [HTTP guide](../http.md) describes the API,
deadline, read-only stream ownership, and cleanup.

## Exact local qualification

The implementation and tests were run from source commit
`844c66e7bdcd55cd51d7371e1b4083e379cc2ff1`
(tree `095430ae291d3d4821792be9ba67c37ff5adfcd8`).
The separately built native binary matched the attested native source
and dependency tree from `cd0964e04497e972aefc0c351a1822a42de96788`:
SHA-256 `dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`.
All 76 tracked build dependencies and 30 fresh object/dependency pairs
were checked against that attestation. No native rebuild was required
for the SDK-only change.

Two separate runs, source Python 3.12.16 and an independently installed
wheel in an isolated virtual environment, passed seven focused test
groups each plus the real managed synthetic fixture. The focused tests
covered exact request encoding, one-shot read-only descriptor semantics,
wrong origin and malformed local inputs, duplicates/invalid headers,
over-limit/truncated/trailing bytes, digest/version mismatches, strict
UTF-8 and record width, absolute header/body trickle timeout, sanitized
typed errors, unexpected TLS identity, permission and storage failures,
interruption, and private cleanup. There is no automatic retry.

Both runs independently verified the same 24,000-source-row workload
with 48,000 projected result rows (including duplicate projections).
An independently generated expected byte stream matched both the
native TSV export and SDK result:

| Gate | Observed result in each run |
| --- | --- |
| Exact result rows | 48,000 |
| Exact bytes | 37,008,007 |
| SHA-256 | `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed` |
| Existing ordinary interactive limit | HTTP 413, unchanged |
| Explicit version-pinned bulk export | HTTP 200, exact bytes |
| Stale catalog / write-only credential | HTTP 409 / HTTP 403 |
| Default and named graph | HTTP and trusted local TLS exact; untrusted CA refused |
| Explicit cancel / client timeout disconnect | 409 / local timeout, child and admission released |
| Private spool and source catalogs | Owner-only spool, read-only descriptor, closed on exit; HEAD and versions unchanged |

The cancellation and disconnect gate used a deliberate child-failure
wrapper to hold partial output, separate from the real successful large
query; it checked that the child was reaped and the export slot returned.
The exact success response requires no-store. A narrowly recognized
legacy busy refusal (HTTP 503, code `busy`, Retry-After 1) may lack
no-store; that compatibility does not apply to success or other
errors.

## Local wheel, not release reproducibility

The qualification-only wheel was built offline from the archived exact
SDK candidate using already available setuptools 84.2.1, wheel 0.48.0
and pip 26.3; it was installed offline without dependencies in a fresh
isolated virtual environment. The actual 168,310-byte wheel SHA-256 was
`9944a43e023f17d457f2bdd693c58b401909d9fceb331453a5800865f24dfc08`.
All 47 members were accounted for, every package source and license/notice
matched the pinned source, and RECORD checksums and sizes were validated.
The installed test confirmed imports came from the isolated package,
not the source checkout.

The locally available newer build tools produced deprecation warnings
for existing license metadata and the static-file package configuration;
all expected members were present. This is not the pinned official
release toolchain (setuptools 75.8.0 / wheel 0.45.1), not a release
reproducibility or publication claim, and not a hosted CI result.
The Linux-only CI source fixture is wired separately for future runs.

Both local qualification runs completed under the configured resource
guards with no resource stop. This is synthetic correctness evidence
on Linux/POSIX, not a throughput benchmark, maximum-capacity test,
production acceptance, non-POSIX support, or remote service authorization.

## 中文摘要

Python SDK 已补齐显式默认图/单命名图固定版本批量 TSV 导出接口，未修改服务端
原有授权与普通查询上限。源码版和独立离线安装包各 7 组针对性测试通过，并分别
完成真实合成数据对照：48,000 行、37,008,007 字节，SHA-256 与独立预期及原生
导出完全一致。普通查询仍拒绝超限（413），批量查询成功（200）；旧版本和仅写入
权限分别拒绝（409/403）；HTTP/可信 TLS、错误证书、取消及超时断开均按预期处理，
子进程与私有临时文件清理完成，原数据版本与 HEAD 不变。离线验收包使用本机已有
的较新构建工具，47 个成员完整性校验通过；不等同于官方固定版本构建工具或正式
发行包验收，也不代表生产性能、跨平台或线上 CI 已验证。
