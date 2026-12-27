# Linux x86_64 installed-package qualification / Linux x86_64 安装包验收

**Scope / 范围:** synthetic, local, exact CI artifact; not a new formal release, production acceptance, or performance/SLA claim. Current source `4950d16234cd1f4757b739dd6c79bf9034bfdc2d`, tree `7d4406790d654e27c6b2f9fad8f0663d82068561`. Formal rollback baseline is v0.14.0, `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60`. 仅合成数据、本地、指定 CI 制品，不代表正式新版本、生产验收或性能承诺。

## Exact artifact / 精确制品

Hosted [workflow 52066495081](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52066495081), release-artifacts job 160991198242 succeeded; artifact 17958577142, `triplebit-linux-x86_64-4950d16234cd1f4757b739dd6c79bf9034bfdc2d`, ZIP 1,817,473 bytes.

| Object / 对象 | SHA-256 |
|---|---|
| CI ZIP | `2b3dbac627e3b51c8e34acdd5bb5caac28d6486d5ba89b52fd9b8cab1918dfd8` |
| Native archive / 原生压缩包 | `5b2135621696c154f29046d114182ec09d940f12793996b8020bf4ea379f3462` |
| Python wheel | `b20f9aa61b7749445cec25b11eb2454be2e8644b5f5c7531f5cda4500da90f3d` |
| Installed native / 已安装二进制 | `c760ff1fa7463d8b2e9c6c8f037e9ab1a7b97ed2b4af917ddbc178eb417c0214` |
| Distribution inventory / 制品清单 | `adae7b1576ef8824c94458376d486a4603bcb3159136af46c6af84847ee46bf0` |
| SPDX distribution SBOM | `703c0f0c30cf7f10aeb05a87a79ec29430ea1167a0824d029f066844b7768819` |

Baseline A archive, wheel, CLI SHA-256: `e7b902677b38a0cb06711cdc09e6327645deb92da2499f536e2dde9e019e6721`, `80ef6e073418741de9b217165c38e7658cd4fa104190a90efe46d1524f7d6b74`, `3385d91868304db7db69b663298bdef9849870f282ad86cc849e56988db77b1e`. Hosted manifest: GCC 13.3.0 / GNU ld 2.42 / glibc 2.39 / OpenSSL 3.0.13 / PCRE2 10.42 on Ubuntu 24.04. Local qualification host: Linux 6.18.64 x86_64, Python 3.12.16, glibc 2.41; not a broader OS compatibility claim.

The 4950d16 native executable is byte-identical to the previously installed 4df89fb executable. All 47 regular wheel members, including METADATA, RECORD and notices, are byte-identical to 4df89fb. The raw wheel ZIP differs (observed all 47 entry timestamps changed, other inspected ZIP metadata equal); the tar differs only in the wheel archive and source/epoch manifest. Strict outer 3 members, tar 9 members, wheel 47 members, SHA256SUMS, RECORD, tracked Python/source documentation/notice bytes and manifest identity verified. Baseline A tar 7/wheel 42 independently verified. Distribution inventory/SBOM generated twice with identical bytes and validated against pinned SPDX 2.3 schema. This is a distribution inventory, not full third-party provenance or host dependency attestation.

本次原生二进制与上一轮 4df89fb 已安装版本逐字节一致；wheel 内 47 个文件（含 METADATA、RECORD、许可证声明）全部一致。原始 wheel 压缩包不相同：检查发现 47 个文件条目的 ZIP 时间戳发生变化，而其他已检查元数据一致。tar 内仅 wheel 与 source/epoch 清单不同。严格验证了归档成员、校验和、源码文档及许可证，并重复生成制品清单和通过 SPDX 2.3 模式校验；不代表完整第三方溯源审计。

## Four fresh local stages / 本轮四项实际验收

All four stages executed once, exit 0, no guard activation or remaining owned process group observed. No install or runtime replay of other prior stages.

| Stage / 阶段 | Exact checks / 实际检验 |
|---|---|
| Prepare / 安装 | Absolute ZIP path from alternate working directory and all prior/current archive pins; offline isolated install A/B, native and installed source bytes, strict SBOM twice |
| Active WAL / 活跃 WAL | 20 counted semantic/corruption refusals, exact set/count/backup/restore, 8 no-clobber checks, oversized valid-CRC compatibility and damaged CRC refusal |
| Cross-version CRC / 跨版本 CRC | Exact old/current WAL and checkpoint RDF roundtrips, active base and WAL corruption refusals; not an algorithm-speed or specific CRC implementation claim |
| Upgrade/rollback / 升级回滚 | 9 exact typed RDF export/verification checks including empty graph and cross-graph query; 3 archive verification checks; receipt replay, stale/mismatch refusal, unchanged HEAD and original inventories, formal A restored and writable |

四阶段均仅执行一次、退出码 0、未触发保护阈值、未观察到残余受控进程组。使用正式 v0.14.0 原始备份回滚，而非把候选版本的实时库直接降级。校验真实安装后的 CLI、HTTP/SDK 回执与读写语义；本轮没有再次执行上一轮的完整阶段。

## Prior equivalent runtime and hosted evidence / 上一轮同等运行时代码与托管证据

The exact 4df89fb artifact (artifact 17958211827 from run 52065399294, ZIP SHA-256 `2833c57ee0669fb029e7fa57ffcc9166dbce3b45f7be267d2bd75f5e36fa07b4`) completed all ten local installed stages. Header/membership, operator workflow and receipt headroom, fenced recovery, authenticated busy drain/immediate refusal, and bulk TSV 48,000 rows / 37,008,007 bytes with ordinary 413 control are inherited *evidence for byte-identical runtime*, not freshly repeated local tests of 4950d16. Prior 6f2ab9a IRI/AVG qualification is likewise separate. No private active-WAL hook rebuilt or executed in this installed check.

For exact 4950d16 hosted release-artifacts job, independently verified successful steps: twice rebuilt (6), distribution inventory (7), migration rehearsals (8–10), installed bare/RDF-extra wheel profiles (15), artifact upload (20). The optional RDF profile is hosted evidence only, not a fresh local repeat. Java/publish steps skipped. No assertion that all platform jobs completed.

上一轮 4df89fb 已安装制品实际通过十项。本轮确认运行时字节一致，继承相关证据，不将 HTTP 请求头、成员租约、操作流程、围栏恢复、忙碌拒绝、37MB 批量导出等冒充本轮重复测试。精确 4950d16 托管制品工作流中的重建、清单、迁移演练、裸 wheel/RDF 扩展以及上传已单独验证成功；Java 和发布步骤跳过，其他平台状态不在此结论内。

## Guard and evidence / 保护阈值与证据

Single CPU 5, serial stages, 300 seconds per stage, 4 GiB address-space/process, sampled process-tree RSS at most 1 GiB, private logical/per-file limit 512 MiB, workspace free at least 5 GiB continuously, temp free at least 2 GiB. Observed aggregate maxima/minima across four stages:

- Peak sampled RSS: 136,224,768 bytes.
- Peak sampled private logical data: 77,520,150 bytes.
- Minimum workspace free: 6,391,775,232 bytes.
- Minimum temp free: 5,224,198,144 bytes.

21-file evidence manifest SHA-256 `f1e4e989836671f19bc380b6e05a327155cf8e2947e2a1fbf160dd6f11a03b44`; installed identities SHA-256 `d66e7d9697a35065f93d8581171a75ce7b073a9aa06be8308f5dc0680a8c3f6a`. The manifest records private verifier scripts and raw logs without publishing private paths or credentials.

本轮保持原保护阈值，无放宽、重试或生产数据操作。实际采样峰值 RSS 136,224,768 B、私有逻辑数据 77,520,150 B；最小剩余空间分别 6,391,775,232 B 和 5,224,198,144 B。所有结论限定于上述 Linux 制品及合成验收，不能替代真实业务负载、跨平台验收或正式发布。
