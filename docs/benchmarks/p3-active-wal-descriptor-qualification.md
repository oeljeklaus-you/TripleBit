# Active-WAL verification: checked-base descriptor binding

## Scope and result

This is a synthetic, trusted-local correctness qualification for unreleased main source, not a release, production qualification, throughput result, or security-exploit demonstration. Managed locking and reader pins continue to define supported concurrency. The deterministic test deliberately bypasses those locks to replace an immutable component in its own synthetic catalog. It does not establish general guarantees for unsupported concurrent external modifications.

| Identity | Exact value |
|---|---|
| Public source baseline | `7ec991aee6a06346e4a95202f366d93fe3ec5856` (prior native tree `dda104c1ed9dae057e8cc3acaafb0249016a8b75`) |
| Independently pinned baseline CLI SHA-256 | `e8ed9989a9676f8d74a9a9aee5d3c70f8cc2c1400bea7b5d35d235325ecfc398` |
| Candidate source | `435d1ec485ceae77e9216d2b77d02bb83f174a1c` |
| Candidate tree | `ac036d9b7c30297df4cc0e2573c4664ae0f63d00` |
| Locally built candidate CLI SHA-256 | `c54d9f0881de96634455c56c9ddfbc1c578a06dccd4a00d1b66b2158e3b12c16` |
| Locally relinked candidate test helper SHA-256 | `d2aeddd6015bf9d00dbc2c703201bd4f4317e7026f0cc62819b0e16106eefa56` |
| Hosted validation branch | Commit `4df89fb`, [CI run 52063238269](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52063238269), four required jobs succeeded |
| Current public main | Non-force fast-forward to exact `4df89fb`, remote verified; [main CI run 52065399294](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52065399294) in progress |

Only the snapshot implementation and native engine regression source change. Stage1 compiled the changed snapshot translation unit with the original flags, checked the prior 52 manifest files, dependency inputs, toolchain and linked object hashes before and after, and linked the CLI and test helper against the exact unchanged objects. Both links succeeded; the dependency file differed only in its output target. Native build host: Debian 13 x86-64, GCC 14.2, glibc 2.41.

### Deterministic discriminator

Two separately constructed, valid one-triple bases A and B shared a count but had different identities and RDF. A had a real canonical DELETE WAL with the original triple. Its independently verified pinned live count was zero. The existing in-process test hook temporarily replaced A's immutable base pathname with an independent copy of B after A's static verification opened the component. The original inode was restored afterward.

- **Baseline reproduced:** accepted the same pinned A version with count **1**, while the independent live RDF and restored count were **0**.
- **Candidate passed:** refused the replacement with `invalid TripleBit snapshot: verified live WAL base component changed`. Original and restored A count were **0**, B remained **1**. Independently pinned stock and candidate CLI exports and typed verify receipts agreed before and after; canonical DELETE payload CRC was exact; complete A/B byte and inode inventories were unchanged after restoring the original file.

Candidate active-WAL verification retains the descriptor checked by static verification, binds that descriptor and its regular-file pathname to the observed component stamp and v5 catalog base identity/count, and checks the binding before and after replay or existing budget fallback. The unchanged static-only path retains its previous semantics. No CRC, replay set semantics, format, cancellation, memory budget or managed lock is weakened. This is a narrow correctness check, not a new filesystem security boundary.

### Actual local regressions

| Gate | Result | Sampled group peak RSS | Sampled private logical peak |
|---|---|---:|---:|
| Stage1 compile/link | Pass | 765,411,328 B | 8,005,250 B |
| Candidate discriminator | Pass | 17,707,008 B | 8,002 B |
| Full native engine test TU compile/link | **HOLD**, stopped during compile; no engine test binary or execution | 1,073,786,880 B | 4,300,800 B |
| Existing live-WAL verification suite | Pass | 171,008,000 B | 75,252,227 B |
| Existing blank-namespace suite | Pass | 55,967,744 B | 4,211,812 B |
| Existing complete dataset CLI suite | Pass | 250,441,728 B | 69,161,533 B |

All commands used one CPU, unchanged 4 GiB address-space, 1 GiB sampled process-group RSS, 512 MiB private logical data caps, 5 GiB workspace and 2 GiB temporary-filesystem free-space floors. The compile/native stages used at most 300 s supervisor time; the discriminator had 180 s. The live and blank suites also retained their existing 240 s and 60 s inner limits. The native engine test compilation crossed its 1 GiB RSS threshold by **45,056 B**; the original guard stopped it, with no retry, flag change or limit increase. Other guards did not trigger. All owned processes were reaped.

Actual existing suite evidence:

- Live WAL: 32 semantic/corruption refusals, 8 active-WAL backup/restore and no-clobber checks, explicit oversized valid-CRC resource-compatibility and checksum refusal, two exact 70,006-triple fixtures (dense/wide, two active WAL segments each); all 12 original baseline/candidate and 128 MiB verification receipts succeeded.
- Blank namespace: 60 CRC-resigned verify/copy/vacuum refusals, exact valid restore; local and shared global blank encodings and literals preserved with both candidate and stock creators.
- Complete dataset CLI: 93 success-output lines, no skip marker or stderr. Original 40 MiB active-WAL and archive verification, 256 MiB valid-CRC eager compatibility fallback, inherited tighter 40 MiB refusal, impossible-cap rejection, corrupt WAL/truncated base refusal, stale-version and reader-admission deadlines, versioned backup/restore, checkpoint/compaction and atomic output preservation checks all passed.

All four required hosted validation-branch jobs succeeded: Ubuntu and macOS CTest, sanitizer/memory-safety, and container. The existing main-only release-artifacts job and its publication step were skipped on that branch. The full native engine suite remains unqualified locally because the local compile stopped at its guard; hosted success is separate evidence, not a reversal of that local HOLD. The exact validated branch commit was subsequently fast-forwarded without force to main and independently verified remotely. Main CI is in progress, so no main-CI, package or new formal release claim is made. The existing formal release is unchanged. No P95, throughput or speedup claim is made: these are bounded synthetic correctness tests.

## 中文说明

本报告是尚未发布正式版本的主分支源码受控合成数据正确性验证，不代表正式发布、生产验证、性能提升或安全漏洞证明。正常并发仍受托管锁与固定版本读取保护。本次测试在独立合成目录中，通过已有原生测试钩子故意绕过正常锁，替换不可变基础文件；并不承诺对任意外部并发改写的安全性。

原始版本和候选版本的精确源码、二进制身份见上表。两个有效基础快照 A、B 各有一条不同 RDF，快照标识不同。A 的真实 DELETE WAL 将其固定版本逻辑计数变为 0。静态验证已打开 A 后，测试将其路径临时换成 B 的独立副本：

- 原版本错误接受该 A 固定版本并返回 **1**，而独立 RDF 及恢复后计数均为 **0**。
- 候选版本明确拒绝：`invalid TripleBit snapshot: verified live WAL base component changed`。恢复原始 inode 后，A 仍为 **0**、B 仍为 **1**；独立原版和候选 CLI 的前后导出、验证回执、WAL CRC、目录全部文件字节和 inode 清单一致。

候选保留静态验证实际检查的文件描述符，校验其与原始普通文件路径状态、v5 基础身份和计数的绑定，回放及既有预算回退前后复核。不削弱 CRC、集合语义、格式、取消机制、资源上限或托管锁；纯静态验证行为保持不变。

实际通过：变更快照编译与链接、独立替换拒绝测试、Live WAL（32 项拒绝、8 项备份恢复/防覆盖、两组各 70,006 三元组及 128 MiB 验证）、Blank namespace（60 项重算 CRC 的异常拒绝、两种创建来源下精确恢复）、完整 Dataset CLI（93 行成功输出，包括 40/256 MiB 兼容路径及更严格继承上限、腐坏拒绝、过期版本、取消/截止时间、备份恢复及原子输出保护）。

原生完整引擎测试编译在 1 GiB RSS 上限上超出 **45,056 B** 时被保护机制停止；没有提高限制、修改编译参数或重试，未运行该测试程序，其余阶段均通过保护检查。托管验证分支的四项必需任务实际成功：Ubuntu 与 macOS CTest、Sanitizer 内存安全、容器；既有规则在该分支跳过仅主分支执行的发布制品及发布步骤。本机完整引擎编译仍是 HOLD，托管回归成功是独立证据，不改变本机保护触发记录。经验证的精确分支提交 4df89fb 已非强制快进至 main，远端确认；main CI 52065399294 正在运行，不声称其已通过、已生成发布包或已发布新正式版本。不作任何 P95、吞吐量或性能提升承诺。
