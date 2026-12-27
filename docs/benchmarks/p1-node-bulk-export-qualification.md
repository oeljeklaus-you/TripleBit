# Node.js verified bulk TSV qualification / Node.js 批量 TSV 安全导出验收

The Node.js 24 source-preview SDK exposes the existing opt-in managed bulk
SELECT TSV endpoint through explicit default- or named-graph methods
requiring an exact catalog version. See the
[Node.js SDK guide](../../sdk/javascript/README.md#verified-bulk-select-tsv).
The native engine, HTTP endpoint, authorization policy, ordinary SDK
response limits and interactive server limit are unchanged.

## Exact local qualification

The implementation and tests were qualified on source candidate
`1bf5f4d133358e075c1a68cfa3891ba60cbcb38c`, based on
`6fc0e2c605304f96728a3aa271c702638608d358`. Independently checked 30 native
build objects and 76 tracked native source dependencies against the
qualified native binary, SHA-256
`dbdf1bed3f8c2ab46fb4be3c3d87584a9673d707dedbd3fb35552c712cd52907`.
The managed HTTP fixtures used the selected current Python service sources.

- Actual Node.js **24.24.0** and TypeScript **5.9.3** were used. The
  existing CI-pinned TypeScript archive and all 127 extracted compiler
  files were verified. The strict NodeNext declarations test
  (`--noEmit --strict --exactOptionalPropertyTypes
  --noUncheckedIndexedAccess --target ES2022 --module NodeNext`) passed.
- The focused fixture passed **52 HTTP and 50 TLS single-dispatch
  fake-wire cases**. These include fragmented UTF-8 and header bytes,
  missing/duplicate/malformed headers, invalid TSV/UTF-8, digest and
  version mismatch, declared cap refusal, early EOF, extra bytes and
  an unsolicited second response, a complete frame without service
  EOF, timeout/caller abort after a staged byte, owner-only permissions,
  close during a read, explicit cleanup failure and retry, and no
  result/path or credential leakage. A separate fake stream above
  16 MiB was checked byte for byte.
- On an actual managed dataset, independent expected RDF TSV bytes
  matched native, direct HTTP and Node results over local HTTP and
  explicitly trusted TLS. Duplicate rows, typed lexical values,
  language tags, Unicode, unbound cells, one-pass raw graph selection,
  exact version pin, read/operator success, write 403 and stale 409
  were verified with the catalog unchanged. The dedicated one-shot
  connection observed complete framing and clean service EOF, including
  genuine TLS. Wrong-IP certificate and untrusted-certificate controls
  reached no application request, even under a deliberately adverse
  process TLS setting; the proxy/redirect trap received zero requests.
- The entire existing Node SDK integration suite (including the new
  focused fixture) passed. Existing graph queries, fixed-graph
  credentials, evidence/traversal, TLS, ranking, writes, staged
  transactions, receipts, cancellation and operator inspections all
  remain covered by that suite. The already configured Node24 and
  strict TypeScript Linux/macOS CI steps invoke the same runner; no
  CI workflow or dependency additions were required.

## Actual large-result acceptance

The same 24,000-subject managed synthetic fixture used for the Java
qualification generated 48,000 duplicate-preserving projected RDF TSV
rows. An independent fixed-byte oracle, the native pinned export and
the Node iterator agreed exactly:

| Gate | Observed result |
| --- | --- |
| Exact result rows | 48,000 |
| Exact result bytes | 37,008,007 |
| SHA-256 | `c3a3db05031fafbe736d55ed0b9286c9e2294d85d5b82b31859ac208f37024ed` |
| Ordinary interactive request | 413, existing cap unchanged |
| Explicit version-pinned bulk request | 200 |
| Private spool and catalog | directory 0700/file 0600; removed on close; HEAD/version unchanged |

The SDK caps the separate response at 64 MiB, small errors at 8 KiB
and headers at 16 KiB; it retains the existing 64 KiB request and
100–60,000 ms client deadline bounds. Success always requires no-store,
exact length/type/version/digest, complete frame and EOF. For a legacy
admission response without no-store, only a recognized 503/busy with
`Retry-After: 1` and the exact fixed queue-full message is accepted as a
typed refusal; the general success or error validation is not weakened.
The independently verified spool is returned only after full staged-byte
digest/UTF-8/TSV-framing checks. Node's one-shot iterator exposes no file
path or writable file handle. Non-POSIX private storage fails closed
rather than using a less restrictive mode.

Both focused and full process groups completed under the original
3 GiB per-process address-space and group RSS caps, with the workspace
and temporary-storage reserve guards intact and no owned descendants
remaining. This is local Linux POSIX correctness and interoperability
evidence, not a throughput/latency benchmark, non-POSIX runtime
qualification, a full SPARQL result conformance statement, or a
public-network serving profile. The Node SDK remains a source preview,
not a published npm package or native/Python release asset.

## Combined-source compatibility check

A distinct combined candidate (`72de9a921612dbd9509f6edf1e2bba8fa12a76f4`)
retained these exact Node runtime/test bytes while adding the independently
qualified Python client and shared pre-handler busy-refusal header fix.
The same focused Node fake/real fixture passed again with the combined
service; the 48,000-row, 37,008,007-byte native and SDK exports retained
the exact SHA-256 above. One controlled actual connection-admission
refusal additionally returned typed 503 with `Cache-Control: no-store`
and `Retry-After: 1`, with no handler/native dispatch, spool creation or
HEAD change. The narrowly typed legacy busy refusal remained accepted
in its fake fixture. This is correctness evidence, not a retry of the
held [replicated latency study](p3-replicated-overlap-refusal-hold.md).

## 中文摘要

Node.js 24 SDK 新增精确版本固定的批量 TSV 导出，显式选择默认图或单命名图。
实际 Node 24.24.0 与固定 TypeScript 5.9.3 严格类型检查通过；HTTP 52 次、TLS
50 次单次请求协议测试和原有完整 SDK 集成回归均通过。真实托管数据库逐字节
核对 48,000 行、37,008,007 字节及 SHA-256，普通交互请求仍返回 413，独立批量
接口返回 200。严格核对连接完整结束、版本、摘要、UTF-8 和 TSV 行结构，私有
临时文件仅当前用户可访问，并在关闭或失败后清理；数据版本与 HEAD 不变。
非 POSIX 文件权限不降级使用。这里只是本地正确性证据，并非性能承诺、npm
发布或远程访问认证。
