# Single-node v0.14.0 release readiness / 单机发行版验收状态

This is a readiness checklist for trusted-local single-node deployment,
not production certification.

## Published release — 2026-12-26

[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
is public at source
[`4b7f88d`](https://github.com/oeljeklaus-you/TripleBit/commit/4b7f88dbe75af122e3491b1eb15a2daa6ca31e60).
All eight release assets were independently downloaded and checksum-verified.

| Distribution | Exact scope |
| --- | --- |
| Linux x86-64 | Original six assets: native CLI, separate resident preview, Python wheel, Java JAR and POM, and `SHA256SUMS` (file SHA-256 `cde74a0c719e10042f004b33164a54f2a07c8ef63191595960a986bd4793420b`), unchanged by Mac attachment. Ubuntu 24.04-compatible build; verify runtime dependencies. |
| macOS arm64 | Two separate assets built from the same release source by packager `7c61c5d`: `TripleBit-0.14.0-macos-arm64.tar.gz` SHA-256 `5e2e49c614ad82f46ac294bd94bfb9a8cd0e6a3da5d992d961b231d278cfd15c`; `SHA256SUMS.macos-arm64` file SHA-256 `2bf7a63e3f0944f698c4a9d05cc46b806bfdaa41db69ea36bacd2b8f1f210e8c`. Hosted qualification on actual arm64 macOS 26.7.3, declared linker minimum 26.7. No older macOS, Intel, Developer ID signature, notarization or Windows support claim. |

Use the [installation guide](operations.md#install-and-start) and
[macOS instructions](macos-package.md#install-the-published-v0140-macos-arm64-package).
The separate earlier native Mac 26.3.1 candidate below is not the official
download. Post-release main features (Node HTTPS graph creation, grouped
HAVING EXISTS, [restricted grouped SELECT projection](benchmarks/p1-grouped-select-exists-qualification.md) and [ordering](benchmarks/p1-grouped-order-exists-qualification.md), [conditional aggregate witnesses](benchmarks/p1-conditional-aggregate-exists-qualification.md), [one direct aliased GROUP BY witness](benchmarks/p1-group-key-exists-qualification.md), recorded-write execution timeout, and [checked disk cursor interior probes](benchmarks/p3-checked-cursor-interior.md)) are not in this tag.

## Later Linux CI package qualification

The [exact d01f18f CI package qualification](benchmarks/p3-linux-package-d01f18f-qualification.md)
records the independently verified Linux artifact and actual bundled doctor,
bare installed Python wheel, exact synthetic receipts and backup verification.
It preserves the public v0.14.0 release identity; it does not establish a
new Mac package, representative workload, long-run tail latency or production
certification.

The next deployment gates are exact target-host installation and upgrade,
representative application pilot and license/provenance review. Publication
does not certify the application's latency, security or recovery objectives.

## Post-release main functional evidence (not in v0.14.0 assets)

Across the post-release main revisions, the following scoped changes are
present in unreleased main. Each linked report
identifies its actual tested revision and scope; these are separate local
qualification results, not a claim that the latest hosted matrix or a new
release package has passed.

| Area | Scoped evidence |
| --- | --- |
| Query and validation | [One to four independent aliased GROUP BY witnesses](benchmarks/p1-multiple-group-key-qualification.md) support nonempty plain triples/fixed IRI GRAPH and optional variable keys; 14 exact typed native/Jena cases and 28 HTTP requests, with actual 256 KiB grouping/DISTINCT/replay spill qualification. [Conditional DISTINCT COUNT/SUM](benchmarks/p1-conditional-distinct-aggregate-qualification.md) retains the restricted IF witness and term branches: 18 exact typed eager/disk/Jena cases and actual 256 KiB workspace group/DISTINCT/replay spills, lexical RDF keys and SUM errors. [Reusable bounded SHACL node validation](benchmarks/p4-shacl-node-conformance-qualification.md) is a limited nonrecursive profile, not full SHACL/SPARQL conformance. |
| Local interfaces | [Opt-in managed disk bulk TSV](benchmarks/bulk-tsv-functional-qualification.md) uses one reviewed catalog/graph-scope SELECT, with 48,000 exact rows / 37,824,039 bytes and matching CLI digest; existing interactive cap/refusal is unchanged. [Lossless Graph Store selectors](benchmarks/lossless-graph-selector-qualification.md) reject 14 malformed targets across five methods (70 requests) before native dispatch, preserving HEAD and valid encoded Unicode/percent/fragment identity; no new authorization scope. [Local header and membership terminal lease qualification](benchmarks/p3-local-header-membership-lease-qualification.md) verifies typed 403 before dispatch for duplicate/empty local headers, completed-inspection cleanup before terminal response and retained active-work admission; actual native-backed HTTP and verified TLS suites passed on the scoped source, with the optional multipart RDF parser absent. Not public/tenant security or a latency guarantee. |
| Operator safety and recovery | [Receipt quota fence](benchmarks/p3-receipt-quota-fence-qualification.md) includes same-limit stale no-op rejection; [ordinary transaction script fence](benchmarks/p3-transaction-script-version-fence-qualification.md) checks reviewed BEGIN/COMMIT, including no-op, with stale exit 4 and staged output not a commit receipt. [Interrupted private copy qualification](benchmarks/p3-interrupted-copy-residue-qualification.md) verifies deterministic process SIGKILL before/after backup/restore publication, exact source/archive/RDF/receipts and retry. It adds test evidence, not power-loss certification or automatic residue cleanup. |
| Additional local durability and synthetic workflow | [active-WAL checked-base descriptor qualification](benchmarks/p3-active-wal-descriptor-qualification.md) records scoped descriptor binding and regression passes, retaining the local full-engine compile HOLD. [restricted synthetic v1 runner qualification](benchmarks/p3-synthetic-v1-pilot-runner-qualification.md) and [held-out fictional commercial workflow qualification](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md) record independent exact fictional workflows, including 96 orders/four graphs with cross-graph decoys, exact typed reads, fenced writes and selected-cut recovery. Fictional workflows are source-equivalent correctness only. Separately, [4df89fb Linux](benchmarks/p3-linux-package-4df89fb-qualification.md) passed ten actual installed stages; [4950d16 Linux](benchmarks/p3-linux-package-4950d16-qualification.md) passed four focused installed stages with byte-identical runtime contents. Neither is a new formal release, throughput, security-perimeter or customer acceptance claim. |

## Historical assessment before publication

At source [`0976c1b`](https://github.com/oeljeklaus-you/TripleBit/commit/0976c1b05ce0f1ea60aed2c31e12944be1f3642f),
product code was unchanged from `0b95865`; intervening commits recorded
measurements and synchronized a test fixture. At that time v0.13.0
(`81879f0`) was the latest published distribution and v0.14.0 was a
source candidate. This is retained as dated evidence, not current status.

## Historical pre-publication evidence update — 2026-12-26

At exact source [`652dab1`](https://github.com/oeljeklaus-you/TripleBit/commit/652dab171995acfd53bbebaea4b01ce77efbc12d):

- **Hosted source tests:** [CI run 51862089888](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089888) finished all five jobs successfully, including Linux/macOS same-shipment witness tests. This supersedes the *pending hosted test* status below; it does not erase the earlier macOS HTTP 503 failure or establish an installed-platform support matrix.
- **Ubuntu candidate artifact:** the earlier [`6fd85ce` workflow artifact](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51814465195/artifacts/17859664284) (Ubuntu 24.04 x86-64, GCC 13.3, glibc 2.39) was downloaded and independently verified, including the embedded wheel. Outer ZIP SHA-256 `b5c5c29357f7dd47816031e43bbb8b9c85a22693366cb4a898307e478025b834`; inner archive `1175c1a1d25ceda27a7039bff69d0bac9fb1cf81dc71c0425d0494ad13632dc3`; wheel `0e5079178feba8640a0c5c23f7b644120162354a259398525a6755086c6ddeae`. Native, HTTP service and SDK product source are unchanged since that revision; later commits add pilot tooling, tests and documentation. The newer release-artifacts CI job passed, but its exact newer artifact was not independently downloaded/verified. These are dated CI candidates, not published release assets or a wider OS support claim.
- **Synthetic recovery pilot:** [`fd818fd` fixed-fixture smoke](benchmarks/p3-private-pilot-smoke.md) executed one fenced recorded write and independently verified the 2→3→2 RDF states and before-state restore. The reviewed tiny run measured restore-to-verified-ready at 1.33542 s; this is not a representative application or production RPO/RTO/SLA. A real owner-approved pilot and target-host acceptance remain missing.
- **Distribution gates at that revision:** [macOS package workflow 51862089875](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089875) only selected a ref; there is no actual arm64 qualification artifact from that run, no Intel/older-OS support qualification, and no signed/notarized macOS package claim. Windows remains deferred. At that revision v0.13.0 was still the latest public release; v0.14.0 publication and exact asset verification were pending. The publication above supersedes this status.

The historical assessment and failures below remain evidence. Hosted source
tests were green in the stated matrix; installed-platform qualification
and publication were still separate gates at that revision. A representative
pilot and license/provenance review remain separate from publication. This update does not certify production readiness.

### Independent local macOS arm64 package — 2026-12-26

A separate [native macOS package qualification](macos-package.md) completed
on actual arm64 macOS 26.3.1, with requested linker minimum OS 26.3, Clang 21,
SDK 26.5, Python 3.13.9 and static PCRE2 10.50. Exact package source:
[`5a093f1`](https://github.com/oeljeklaus-you/TripleBit/commit/5a093f1fc09e0f0b78e31930608329e0aedb9522),
tree `70183a3ac3cc77ad84be8215c8c4263cfbd8015e`. The 1,504,921-byte
`TripleBit-0.14.0-macos-arm64.tar.gz` SHA-256 is
`ea5b63e9df59648ac054602ed242608c5137123857621c5cc016ca6c5c43af9d`;
the separate `SHA256SUMS.macos-arm64` file SHA-256 is
`bbd46f52e63af69d848e8bf72b04196d730dfaf28834988a53a9e2df19cf6159`.

- Extracted archive, independent checksum/manifest verification, offline
  wheel install, native suite and [installed operator workflow](../tests/installed_operator_workflow.py)
  passed. Receipt restore verified 1,070/4,096, first write 1,071/4,096
  and an unchanged exact replay. [Installed crash recovery](../tests/installed_http_crash_receipts.py)
  passed three actual crash rounds each in bounded and unbounded modes
  (36 acknowledged batches per mode and exact final RDF).
- Supplemental installed smoke also passed current BIND, projection,
  trailing VALUES and direct ORDER EXISTS semantics, native/HTTP rank
  parity, staged exact replay, SIGTERM service exit 0, and exact four-triple
  backup/restore. The packager's final qualification marker was observed;
  its outer shell exited 1 *after* completion due to a reserved zsh variable.
  Independent archive verification and supplemental smoke exited 0. This is
  not a claim that every shell command exited 0.

The exact package was provided as a **private candidate preview**, not
a release or Actions asset from the select-only workflow above. The later
[`aad6abc`](https://github.com/oeljeklaus-you/TripleBit/commit/aad6abcb8c8b9e4e4a8f5088587a0c6ea3034931)
changes only the changelog; no artifact is claimed for that later exact
revision. The requested 26.3 linker floor is not a test on every 26.3 patch
version; actual qualification is limited to the stated native host. No Intel
or earlier macOS support is claimed. This package is not Developer ID signed
or notarized. This candidate predates the official publication above and
its hashes remain distinct. It does not widen the official archive's OS scope.

## Verified within the stated scope

| Area | Evidence and boundary |
| --- | --- |
| Native database and CLI | Default/named RDF graphs, supported SPARQL Query/Update, managed atomic multi-graph transactions, WAL recovery, checkpoint and version-pinned backup/restore. See [capabilities](capability-evidence.md) and [operations](operations.md#qualify-a-single-node-deployment). |
| Query semantics | Correlated EXISTS/NOT EXISTS in BIND and non-grouped, non-aggregate SELECT projections and direct ORDER BY. The [projection qualification](benchmarks/p1-select-exists-qualification.md) matched 27 explicit RDF cases in each native reader; Jena matched 26, with one documented trailing-VALUES divergence. [Ordering qualification](benchmarks/p1-order-exists-qualification.md) matched 18 ordered cases in each native reader; Jena matched 16 with two documented named-active subquery ORDER/LIMIT differences. [Post-release source HAVING qualification](benchmarks/p1-having-exists-qualification.md) adds correlated group conditions for grouped/aggregate SELECT. [Post-release restricted grouped projection qualification](benchmarks/p1-grouped-select-exists-qualification.md) adds plain triple/GRAPH witnesses with constants, group keys and preceding SELECT aliases. [Post-release restricted grouped ORDER qualification](benchmarks/p1-grouped-order-exists-qualification.md) extends the same profile to direct sort keys with all SELECT aliases visible. [Post-release conditional aggregate qualification](benchmarks/p1-conditional-aggregate-exists-qualification.md) adds COUNT/SUM IF witnesses with term-only branches; the [successor DISTINCT qualification](benchmarks/p1-conditional-distinct-aggregate-qualification.md) supports optional DISTINCT with the same restricted witness and exact RDF-term keys. [Post-release aliased GROUP BY witness qualification](benchmarks/p1-group-key-exists-qualification.md) adds one direct EXISTS/NOT EXISTS key, nonempty plain triple/fixed IRI GRAPH and optional variable keys. General grouped projection/ordering witnesses, other aggregate-argument witnesses and general graph-bearing GROUP BY expressions remain unsupported. SHACL includes a bounded calendar profile; no full SPARQL/SHACL/RDFS/OWL conformance claim. |
| Interfaces, authorization and recovery | C++/CLI, Python and Java SDKs, Node.js source preview, opt-in authenticated numeric-loopback HTTP/verified HTTPS, scoped graph credentials, bounded personalized rank, explicit staged recorded writes and recovery. Staging is volatile, with no read-your-writes or automatic replay; retain the original ID/version/body for explicit reconciliation. POSIX graceful stop, fixed-label metrics and bounded audit rollover are scoped operational features, not remote tenancy, arbitrary graph ACLs, automatic audit retention or a hard stop deadline. See [HTTP](http.md) and [operations](operations.md#qualify-a-single-node-deployment). |
| Performance | The [fictional business comparison](benchmarks/p2-current-reference-business-0b95865.md) validated 3,200 timed +64 warm results at 158,625 triples. Oxigraph had lower p50/p95 for all eight queries in both orders; the million-triple comparison stopped before timing at a chosen RSS guard, not an OOM. The [phase diagnostic](benchmarks/p3-managed-read-phases.md) validated 6,480 timed +432 warm results and rejected speculative graph-view caching. The earlier [mixed test](benchmarks/p3-business-mixed-constant-range.md) matched 4,800 reads and 480 fenced transactions but established no reproducible concurrent speedup. These are synthetic results, not an SLA. |

## Exact local package and upgrade evidence

A clean standard Linux candidate was built from `0b95865c0cde05df898c6035ef038b4acf13bc33` with the existing `tools/release.py --jobs 2`. Its native binary matched the source-qualified SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. The archive SHA-256 was `2e1aaf846142a27679dfe89651db0cde0780b9fe08f780ab35124c1fff97f4ea`; wheel SHA-256 `061b8f5b0ca31c3cbcbf58e36b78fa1027ac797cd3a98d37a5f1f9b2a1e6ec29`. These are local qualification identifiers, not download links or public-release checksums.

On Debian x86-64 (GCC 14.2, glibc 2.41, PCRE2 10.46, OpenSSL 3.5.10, Python 3.12.16), manifest and archive inventory verified, fresh offline wheel install passed, and native/HTTP typed boolean bags, rank, recorded staged replay, SIGTERM, backup/restore, standard [installed operator workflow](../tests/installed_operator_workflow.py) and bare RDF profile passed. A [synthetic upgrade/rollback rehearsal](../tests/candidate_upgrade_rollback.py) using the exact previously published v0.13.0 artifacts verified independent recovery, previous Python/Java clients, receipt-bearing archive refusal by the old binary, exact candidate replay and receipt-free rollback. The upgrade helper uses the candidate source HTTP service and the installed candidate native binary; the separate installed workflow tests the packaged wheel. This does not qualify Ubuntu, native macOS, Windows, optional RDF adapters, a newer manifest revision, or a real application.

## Earlier gates and current next steps

The first two items describe the pre-publication assessment. The exact public
distribution above has since been verified; target-host acceptance,
representative pilot and provenance review remain applicable.

1. **Hosted and installed-platform qualification.** [The earlier macOS CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51804909094/job/160156393772) passed 50 CTest cases but failed a queue-admission fixture with HTTP 503. The [test-only synchronization](benchmarks/p1-sparql-observability-fixture-sync.md) at `0976c1b` passed six fixed-order native-backed targeted runs and the full local HTTP regression. It preserves explicit busy rejection rather than retrying it. [Hosted CI for this revision](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400166) was not green at this assessment; the [macOS package workflow](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400070) only selected a ref, skipping actual arm64 qualification. Recheck the exact candidate on supported Linux and native macOS, verify installed artifacts and the SDKs actually deployed. Windows qualification is deferred.
2. **Release publication (completed).** The earlier gate required an authorized owner-controlled release workflow and verification of the published tag, manifests and asset checksums. The v0.14.0 public distribution above now meets this publication gate. No local archive or green source test is a substitute for future releases' independent verification.
3. **Representative pilot.** Use the [private pilot input manifest and offline preflight](private-pilot-input.md) to prepare the inputs; it does not execute the workload or qualify the application. Obtain a sanitized dataset or schema/cardinality distribution, predicate/degree skew, representative parameterized query/write mix, result-size distribution, peak concurrency, target host RAM/disk/OS and agreed p95/error-rate/resource targets. Test an isolated disposable catalog with exact result oracles, real maintenance overlap, budget exhaustion, disk-pressure refusal, unknown-reply reconciliation and verified backup/restore. Agree and measure recovery point/time objectives (RPO/RTO: acceptable data loss and restoration time). Retain exact inputs, configurations and failures; do not exercise fault injection against a live dataset.
4. **License and provenance.** This source revision adopts [Apache License 2.0](../LICENSE) for the project’s own materials, with [NOTICE](../NOTICE) and separate third-party terms. Earlier release tags and artifacts are unchanged. The [third-party provenance inventory](third-party-provenance.md) records product and benchmark boundaries and remaining upstream rights/dependency checks. No third-party legal clearance or compliance certification is implied.

### Remaining acceptance gates for the current source

Qualify the exact intended artifact on supported Linux and native arm64 macOS,
including a verified v0.14.0-to-candidate upgrade, backup-based rollback and
the SDKs actually deployed. The historical package/upgrade tests above do
not substitute for this version's installed acceptance. Separate [exact Linux package upgrade/rollback qualification](benchmarks/p3-linux-package-upgrade-qualification.md) passed on Debian 13 x86-64 using the official v0.14.0 and `5639a88` CI candidate, including installed Python SDK, fenced recovery, and rollback from the original backup into a new catalog. A [new exact Linux candidate qualification](benchmarks/p3-linux-package-current-qualification.md) on the same target separately passed all six stages for the hosted `bafd411` CI native/Python artifact, including deterministic SPDX, independent original-archive upgrade/rollback, installed operator/fenced recovery, refusal and 48,000-row bulk export. The [exact `7476d01` Linux package qualification](benchmarks/p3-linux-package-7476d01-qualification.md) then passed eight stages including both installed HTTP remedies, backup-based rollback and bulk TSV; the [optional RDF source-only and hosted installed profile gate](benchmarks/p3-optional-rdf-offline-source-qualification.md) separately passed on the same source. The [exact `ea24dd4` Linux package qualification](benchmarks/p3-linux-package-ea24dd4-qualification.md) then passed ten stages including 50 native and 100 managed HTTP/SDK AVG checks and the original backup rollback. These candidates are unreleased; each later runtime, other target host and SDK package remains separate. The tracked fixed
10M initial checkpoint/full-export gate has now passed on source `5639a88`:
[one guarded 10M run](benchmarks/p3-checkpoint-10m-initial-qualified.md)
completed the native checkpoint in 74.158865 s under the original 64 MiB /
120 s bound, matched all 10,000,002 RDF statements and fully verified both
graphs at the reviewed version. The sampled private logical disk peak was
only 33,278,079 bytes below the 3 GiB cap. The historical
[same-fixture 10M timeout](benchmarks/p3-checkpoint-10m-initial-retest.md)
returned typed prepublication refusal at 120.215 s with byte-identical
catalog on a different source and host; preserve it as adverse evidence,
not a matched speed comparison. Separate [2.2M initial checkpoint comparisons](benchmarks/p3-checkpoint-spill-order-qualification.md)
showed both single-predicate pairs faster, but mixed-predicate timing was
inconclusive. The separate [2.2M paced sustained correctness gate](benchmarks/p3-sustained-grid-2m2-qualified.md) passed on predecessor `b0a9374`: 120 exact receipts, 4,640 measured reads including metadata and expected stale 409s, four full two-graph checkpoints with reader overlap, and both full pinned RDF proofs. No maximum-throughput, causal overlap P95/P99, or backup/restore claim follows from that run. Independent [200K/2.2M explicit managed retention qualification](benchmarks/p3-managed-retention-qualification.md) on `3124323` verified quiescent checkpoint generations, version/reader-guarded vacuum, exact RDF and receipts, and restoration of the earlier independent archive; logical-byte reclaim is not physical disk savings or an uninterrupted sustained recovery result. The [10M staged recovery qualification](benchmarks/p3-checkpoint-10m-staged-recovery-qualified.md) passed on predecessor `b0a9374` for a compact default snapshot and named-only recorded appends: exact backup-cut restoration returned the earlier 10,000,003 RDF statements and one receipt, while the live catalog retained 10,000,004 statements and two receipts; all four full pinned model/integrity checks matched. This is not a crash/unknown-response recovery test or full RTO. A distinct [10M paced sustained finite-membership qualification](benchmarks/p3-sustained-grid-10m-finite-qualified.md) passed on `b0a9374`: 120 exact receipts, 5,248 measured read HTTP requests including metadata and expected stale pins, four full two-graph checkpoints with observed reader overlap and exact initial/final 10,000,002 statements, with no vacuum. The original sorted-run historical hold is retained. Current runtime/artifact and broader recovery/platform/security/provenance, fixed-arrival checkpoint-overlap tail, and representative application qualification remain open. The [fixed-arrival HTTP diagnostic](benchmarks/p3-http-fixed-arrival-diagnostic.md)
completed four schedules but held for insufficient negative-query overlap
and mixed matched latency directions; it does not qualify overlap tail. A later [replicated overlap diagnostic](benchmarks/p3-replicated-overlap-refusal-hold.md) stopped in its second arm at a 503 cache-header contract violation; separate deterministic refusal correctness was fixed and verified, while the stopped study remains held. A [separate post-fix replicated diagnostic](benchmarks/p3-replicated-overlap-postfix-hold.md) on `bafd411` completed all 12 arms and all 24 overlap floors, with 26,496/27,360 exact-by-two-second query offers, finite descriptive pooled P95 and no wrong result or schema/transport error. Eight typed pin busy controls, mixed paired directions and insufficient pooled P99 still hold the tail gate. [Supplementary post-command matched-slot analysis](benchmarks/p3-post-checkpoint-read-diagnostic.md) describes lower quiet-window read latency following checkpoint completion, not a causal or prespecified performance result, and does not replace the HOLD. A [separate private native phase attribution](benchmarks/p3-private-native-read-phase-attribution.md) reconciled 520 exact synthetic responses and identified active-WAL full-data fingerprinting as 95.12% of aggregate steady worker-frame CPU; it is not a product change or HTTP tail qualification. The
[independent 1M synthetic pilot](benchmarks/p3-sustained-grid-pilot.md)
completed 120 fenced writes and 4,423 measured read HTTP requests (including
metadata and expected stale 409 refusals), with maintenance overlap (write P95/P99 163.908/319.114 ms in that paced loopback
fixture). These are not production targets or maximum throughput.

For an owner-authorized representative disposable workload, agree latency
(P95/P99), error, resource and recovery targets first. Under fixed guards
and matched host/cache/input conditions, retain exact result checks, P50/P95/P99,
throughput, RSS, disk, maintenance overlap and adverse outcomes. Exercise the
trusted-local verified TLS, role-denial and audit matrix, exact receipt replay
and unknown-reply handling, and measure backup cut and verified RPO/RTO.
Continue source/fixture/distribution provenance review under Apache-2.0 and
NOTICE; earlier public assets are unchanged. This remains single-node trusted-local
acceptance, not public-network tenancy, HA/failover, power-loss certification,
hard deadline, distributed transactions, replication or a production SLA.

---

## 中文：单机发行版验收清单

**正式发行（2026-12-26）：** [v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0)
源码标签 `4b7f88d`，八个资产已实际下载并核验。Linux x86-64 原六个资产保持不变；
正式 macOS arm64 两个独立附件由打包器 `7c61c5d` 构建同一标签源码，实际验收 macOS 26.7.3，
链接最低 26.7。精确 SHA-256 见本文顶部，不宣称旧版 macOS、Intel、Developer ID 签名、公证或 Windows 支持。
[Linux 安装](operations.md#install-and-start) · [macOS 安装](macos-package.md#install-the-published-v0140-macos-arm64-package)。
下方 26.3.1 本机候选包并非公开下载。main 中后续的 Node.js HTTPS 新建图、分组 HAVING EXISTS、[受限分组 SELECT 投影](benchmarks/p1-grouped-select-exists-qualification.md)及[排序](benchmarks/p1-grouped-order-exists-qualification.md)、[受限条件聚合](benchmarks/p1-conditional-aggregate-exists-qualification.md)、记录写入执行超时及[限定磁盘游标优化](benchmarks/p3-checked-cursor-interior.md)均不包含在该发布标签中。
目标机器安装、升级、代表性试点和许可证/来源审查仍须单独验收，发布不代表生产认证。

**发布后 main 功能证据（未包含在 v0.14.0 下载资产中）：** 以下为各发布后 main 版本包含的独立实测证据；各报告记录精确测试版本与范围，不代表该最新源码的托管 CI 矩阵或新发行包已全绿。

- 查询与校验：[1–4 个独立带别名 GROUP BY 见证](benchmarks/p1-multiple-group-key-qualification.md)限定于非空普通三元组、固定 IRI GRAPH 和可选普通变量键；14 个原生/Jena 类型化用例、28 个 HTTP 请求完全一致，并在 256 KiB 工作区实际验收分组、去重和重放溢写；[受限条件 DISTINCT COUNT/SUM](benchmarks/p1-conditional-distinct-aggregate-qualification.md) 的 18 个类型化用例与原生 eager/disk 及 Jena 结果一致，256 KiB 工作区实际触发分组、去重与 SUM 重放溢写，保留 RDF 词法键及 SUM 错误规则；[限定可复用 SHACL 节点形状](benchmarks/p4-shacl-node-conformance-qualification.md) 非递归、非完整标准实现。
- 本机接口：[可选磁盘托管图批量 TSV](benchmarks/bulk-tsv-functional-qualification.md) 固定一个审阅版本与图范围，48,000 行、37,824,039 字节与 CLI 摘要一致，交互上限及拒绝行为不变；[Graph Store 无损选择器](benchmarks/lossless-graph-selector-qualification.md) 的 14 类错误目标 × 5 种方法共 70 请求均在原生分派前拒绝，HEAD 不变，合法编码的 Unicode、百分号和片段保持原身份，不扩展权限。
- 运维恢复：[写入回执配额版本约束](benchmarks/p3-receipt-quota-fence-qualification.md) 覆盖过期同值空操作；[普通事务脚本版本约束](benchmarks/p3-transaction-script-version-fence-qualification.md) 覆盖 BEGIN、COMMIT 和空提交，过期退出码 4，暂存查询输出非提交凭证；[中断私有备份/恢复阶段](benchmarks/p3-interrupted-copy-residue-qualification.md) 在发布前后确定性进程 SIGKILL 验证原文件、归档、RDF、回执及重试，属于新增测试证据，不宣称断电恢复或自动清理残留。

- 运维及虚构试点补充：[活跃 WAL 基础描述符绑定验收](benchmarks/p3-active-wal-descriptor-qualification.md)保留本机完整引擎编译 HOLD；
  [受限合成 v1 试点工具验收](benchmarks/p3-synthetic-v1-pilot-runner-qualification.md)与[独立虚构商业工作流验收](benchmarks/p3-synthetic-commercial-workflow-heldout-qualification.md)分别核验独立虚构工作流，其中后者为96个虚构订单/四张图、跨图误导关系、
  精确类型化读取、带版本约束写入及选定备份切点恢复。仅源码等价制品合成正确性，
  不代表新安装包、吞吐、生产安全边界或真实客户验收。另有 [4df89fb Linux 制品](benchmarks/p3-linux-package-4df89fb-qualification.md) 十阶段实际安装验收和 [4950d16 Linux 制品](benchmarks/p3-linux-package-4950d16-qualification.md) 四阶段实际专项验收，运行时内容字节相同，均非新正式发行。

以下早期验收基于源码 [`0976c1b`](https://github.com/oeljeklaus-you/TripleBit/commit/0976c1b05ce0f1ea60aed2c31e12944be1f3642f)，产品代码与 `0b95865` 相同，期间仅新增实测证据和测试同步修复。当时正式发布版本为 v0.13.0（`81879f0`），v0.14.0 尚为源码候选版。以下保留历史证据，不作为当前发布状态。

**2026-12-26 发布前历史更新（精确源码 [`652dab1`](https://github.com/oeljeklaus-you/TripleBit/commit/652dab171995acfd53bbebaea4b01ce77efbc12d)）：**

- **托管源码测试：** [CI 51862089888](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089888) 的五项任务全部成功，包括 Linux/macOS 同一出运批次关联用例。下方早期 macOS HTTP 503 失败证据保留；最新源码测试全绿不等于实际安装平台矩阵已验收。
- **Ubuntu 候选包：** 早先 [`6fd85ce` CI 候选资产](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51814465195/artifacts/17859664284)（Ubuntu 24.04 x86-64、GCC 13.3、glibc 2.39）已实际下载并独立核对，含内嵌 wheel；精确外层 ZIP、内层归档及 wheel SHA-256 见上文。此后原生、HTTP 服务和 SDK 产品源码不变，仅增加试点工具、测试及文档。最新 release-artifacts 任务成功，但尚未独立下载核对该次精确资产；两者均非正式发行资产，不据此扩大 OS 支持范围。
- **合成恢复试点：** [`fd818fd` 固定小数据试点](benchmarks/p3-private-pilot-smoke.md)执行一笔带原始版本约束的记录写入，独立核对 2→3→2 RDF 状态及恢复前态。复核后的微型用例测得从恢复开始到验证就绪 1.33542 秒，不代表真实业务、生产 RPO/RTO 或 SLA。仍缺经所有者批准的代表性试点及目标机器验收。
- **当时分发仍有待完成：** [macOS 包流程 51862089875](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51862089875)仅选择源码引用，未产出该次 arm64 实际验收资产；不宣称 Intel、旧版系统支持或已签名/公证 macOS 包。Windows 暂缓。当时公开版本仍为 v0.13.0，v0.14.0 待正式发布和资产核对；该状态已由上方正式发行记录更新。

以下早期核查与失败记录仍保留。当时源码 CI 已全绿，平台安装及正式发布需另行验收；代表性试点、许可证及来源审查仍为独立条件，不代表生产认证。

**2026-12-26 独立本机 macOS arm64 实际候选包验收：**

在真实 arm64 macOS 26.3.1 上完成[原生 macOS 独立打包验收](macos-package.md)，
指定链接最低系统版本 26.3，Clang 21、SDK 26.5、Python 3.13.9、静态 PCRE2 10.50。
包内精确源码为 [`5a093f1`](https://github.com/oeljeklaus-you/TripleBit/commit/5a093f1fc09e0f0b78e31930608329e0aedb9522)，
Git tree `70183a3ac3cc77ad84be8215c8c4263cfbd8015e`。归档
`TripleBit-0.14.0-macos-arm64.tar.gz`（1,504,921 字节）的 SHA-256 为
`ea5b63e9df59648ac054602ed242608c5137123857621c5cc016ca6c5c43af9d`，
独立校验文件 `SHA256SUMS.macos-arm64` 的 SHA-256 为
`bbd46f52e63af69d848e8bf72b04196d730dfaf28834988a53a9e2df19cf6159`。

- 实际解包、独立核验归档与清单、离线安装 wheel、原生测试及[安装操作员工作流](../tests/installed_operator_workflow.py)通过；
  恢复回执 1,070/4,096，首次写入 1,071/4,096，精确重放不重复计数。
  [安装后故障恢复](../tests/installed_http_crash_receipts.py)在有界与非有界模式各三轮真实崩溃测试通过
  （每种模式累计 36 笔已确认批次，最终 RDF 精确一致）。
- 补充安装测试覆盖当前 BIND、投影、尾部 VALUES、直接 ORDER EXISTS、原生/HTTP PageRank
  一致性、暂存写入精确重放、SIGTERM 服务退出码 0、四条三元组备份与恢复，均通过。
  打包器已打印最终验收完成标记；外层 shell 在完成后因 zsh 保留变量退出码为 1。
  独立归档核验和补充测试均退出码 0，不宣称所有 shell 命令均退出码 0。

该精确包仅为已提供的**私有候选预览**，非公开发行资产，也并非前述仅选取源码引用的托管流程产物。
后续 [`aad6abc`](https://github.com/oeljeklaus-you/TripleBit/commit/aad6abcb8c8b9e4e4a8f5088587a0c6ea3034931)
只修改 CHANGELOG，不宣称该精确新版本已打包。26.3 是指定链接最低版本，不代表每个 26.3 小版本均已实测；
实际验收仅限所述原生机器。不宣称 Intel、旧版 macOS 支持，未做 Developer ID 签名或公证。
该独立候选包早于上方正式发行，其哈希和验收边界不得与公开包混同。

**已有功能及限定验证：**

- 原生数据库、CLI：RDF 默认图/命名图、已支持的 SPARQL 查询和更新、有管理的跨图原子事务、WAL 恢复、检查点、固定版本备份和恢复。见[能力证据](capability-evidence.md)和[运维验收](operations.md#qualify-a-single-node-deployment)。
- 查询：BIND 及非分组、非聚合 SELECT 投影支持关联 EXISTS/NOT EXISTS；[原生两个读取器各 27 个用例](benchmarks/p1-select-exists-qualification.md)与明确预期一致，Jena 26 个一致，另 1 个尾部 VALUES 差异单独记录。非分组非聚合直接 ORDER BY 也已有限验收；正式发布后 main 新增分组 HAVING EXISTS 和受限分组投影及排序（仅常量、分组键和可见 SELECT 别名的简单三元组/GRAPH 见证）；受限条件聚合支持可选 DISTINCT 的 COUNT/SUM IF(EXISTS/NOT EXISTS, term, term)，[DISTINCT 后续验收](benchmarks/p1-conditional-distinct-aggregate-qualification.md)保持相同见证限制及精确 RDF 词法去重；[单个带别名的直接 GROUP BY EXISTS/NOT EXISTS 键](benchmarks/p1-group-key-exists-qualification.md)支持非空普通三元组、固定 IRI GRAPH 与可选普通变量键；通用分组投影及排序见证、其他聚合参数见证及通用含图模式的 GROUP BY 表达式仍不支持；SHACL 日期时间规则为限定子集，不宣称完整 SPARQL/SHACL/RDFS/OWL 一致性。
- 接口与运维：Python、Java SDK、Node.js 源码预览，认证本机 HTTP/显式验证 HTTPS、限定图权限、有界个性化 PageRank、显式暂存事务和记录写入恢复。暂存数据非持久化，不支持读己之写或自动重试；保留原始请求 ID、版本和内容供显式恢复。POSIX 有序关闭、固定标签指标、有界审计分段不代表远程租户权限、任意图 ACL、自动审计清理或硬停止期限。见 [HTTP 文档](http.md)。
- 性能：[15.86 万三元组虚构业务数据](benchmarks/p2-current-reference-business-0b95865.md)的 3,200 次计时和 64 次预热结果均准确，Oxigraph 在八个查询的两轮 P50/P95 中均更低；百万规模比较因预设 RSS 保护阈值在计时前停止，不是内存溢出。[阶段诊断](benchmarks/p3-managed-read-phases.md)的 6,480 次计时和 432 次预热均精确匹配，并否决缺乏收益证据的图视图缓存方案。此前[混合测试](benchmarks/p3-business-mixed-constant-range.md)4,800 次读取、480 笔事务准确，但无可复现的并发提速。均为合成实验，不代表生产 SLA。

**实际安装和升级证据：** 源码 `0b95865` 的标准 Linux 候选包在 Debian x86-64（glibc 2.41、GCC 14.2、Python 3.12.16）上干净构建，原生二进制、包内清单和 SHA-256 已核对（精确哈希见上文）；新建环境离线安装，通过原生/HTTP 布尔查询、PageRank、暂存事务重复提交、有序关闭、备份恢复、[安装操作员测试](../tests/installed_operator_workflow.py)和基础 RDF 测试。[与正式 v0.13.0 的合成升级/回滚](../tests/candidate_upgrade_rollback.py)验证旧版 Python/Java 接入、旧版拒绝新写入回执格式、新版精确重放、无回执备份恢复与独立写入。升级辅助脚本使用候选源码服务和已安装原生二进制，另有实际安装 wheel 的独立验证。不代表 Ubuntu、macOS、Windows、可选 RDF 适配器或真实应用通过验收；本地包未发布。

**早期验收条件及当前下一步（前两项保留历史要求，以顶部正式发行记录为准）：**

1. **托管 CI 与平台安装。** 先前 [macOS CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51804909094/job/160156393772)通过 50 个 CTest 用例，后因 HTTP 503 队列测试失败；[测试同步修复](benchmarks/p1-sparql-observability-fixture-sync.md)在本机六次定向运行及完整 HTTP 回归通过，不取消忙碌拒绝或重试。当前[托管 CI](https://github.com/oeljeklaus-you/TripleBit/actions/runs/51809400166)在核查时尚未全绿，arm64 包实际验收跳过。完成精确版本的受支持 Linux 和原生 macOS 安装、升级及实际 SDK 验收，Windows 暂缓。
2. **正式发布（已完成）。** 早期要求精确验收并通过授权发布流程，回读 tag、资产清单及 SHA-256；顶部 v0.14.0 已完成该发布验收。未来源码推送、本机候选包及测试通过仍不等于正式发布。
3. **代表性真实业务试点。** 需要脱敏图结构/规模、按图和谓词的基数及度数偏斜、常用参数化查询/写入及返回行数分布、峰值并发、目标机器内存/磁盘/OS、可接受的 P95、错误率和资源上限。在独立可丢弃数据库中核对精确结果，验证维护并行、资源耗尽、磁盘保护拒绝、未知回执恢复和备份恢复。约定并实测 RPO/RTO（可接受的数据损失和恢复时间），保留输入、配置与失败证据；不对生产数据做故障注入。
4. **许可证及代码来源。** 当前源码版本的项目自有材料采用 [Apache License 2.0](../LICENSE)，第三方条款参见 [NOTICE](../NOTICE)。此前发布的标签和制品不变；持续维护代码、测试数据来源及分发清单，不代表第三方权利已全面清理或获得合规认证。

**当前源码仍需完成的验收条件：** 在受支持 Linux 和原生 arm64 macOS 目标机器上独立安装精确候选制品，验证 v0.14.0→候选版升级、备份回滚及实际部署的 SDK。[精确 Linux 安装升级及回滚验收](benchmarks/p3-linux-package-upgrade-qualification.md)已在 Debian 13 x86-64 上通过正式 v0.14.0 与 `5639a88` CI 候选制品的安装、Python SDK、写入回执恢复及原始备份独立目标回滚；[最新 Linux 精确候选验收](benchmarks/p3-linux-package-current-qualification.md)随后在该目标平台对托管 CI 制品 `bafd411` 完成六阶段验证：确定性 SPDX、原始备份独立升级与回滚、安装后运维与回执、繁忙拒绝及 48,000 行批量导出。[精确 `7476d01` Linux 制品验收](benchmarks/p3-linux-package-7476d01-qualification.md)随后完成八阶段验证，包括安装后两项 HTTP 修复、备份回滚及批量 TSV；[可选 RDF 源码及托管安装验收](benchmarks/p3-optional-rdf-offline-source-qualification.md)在同一源码版本独立通过。[精确 `ea24dd4` Linux 制品验收](benchmarks/p3-linux-package-ea24dd4-qualification.md)随后完成十阶段，包括50次原生及100次托管 HTTP/SDK AVG 精确核验和原始备份回滚。这些候选均非正式发布版，后续运行时、其他目标机器及 SDK 制品仍须单独验收。跟踪的固定千万级初始检查点及全量精确导出条件在源码 `5639a88` 上已通过：[仅一次有界千万级测试](benchmarks/p3-checkpoint-10m-initial-qualified.md)在原定 64 MiB 工作区及 120 秒期限内，以 74.158865 秒完成原生检查点，10,000,002 条 RDF 精确匹配，同一核对版本的两张图完整验证通过。私有逻辑磁盘采样峰值距 3 GiB 上限仅 33,278,079 字节。此前[同输入 10M 超时记录](benchmarks/p3-checkpoint-10m-initial-retest.md)在不同源码及主机上于 120.215 秒返回发布前类型化超时拒绝，目录字节不变，保留为不利证据，不构成匹配提速对照。[独立 220 万初次检查点对照](benchmarks/p3-checkpoint-spill-order-qualification.md)两组单谓词配对均更快，但混合谓词计时结论不确定。[220 万级持续混合正确性验收](benchmarks/p3-sustained-grid-2m2-qualified.md)在先前源码 `b0a9374` 上通过，120 个回执全部精确核对，4,640 次读取 HTTP 请求包含元数据及预期过期 409，四次完整两图检查点均与读取重叠，前后全量 RDF 核验一致；该次持续测试不代表最大吞吐、重叠 P95/P99 影响或该规模备份恢复。[独立 20 万及 220 万显式回收验收](benchmarks/p3-managed-retention-qualification.md)在 `3124323` 上验证停止写入后的检查点旧版本、带版本与读锁保护的回收、精确 RDF 和回执及早期独立备份恢复；逻辑回收字节不代表物理磁盘释放，也不是不间断持续负载恢复。[千万级分阶段恢复验收](benchmarks/p3-checkpoint-10m-staged-recovery-qualified.md)在先前源码 `b0a9374` 上通过紧凑默认图及命名图记录追加的固定恢复流程：恢复切点 10,000,003 条及一个回执，原库后续状态 10,000,004 条及两个回执，四次固定版本全量核验一致；不宣称崩溃/未知响应恢复或完整 RTO。[独立千万级有限网格持续正确性验收](benchmarks/p3-sustained-grid-10m-finite-qualified.md)在先前源码 `b0a9374` 上通过，120个精确回执、5,248次计时读取（含元数据及预期过期409）、四次双图检查点与读取重叠，前后10,000,002条 RDF 核验一致且不进行回收；原始排序方案历史 HOLD 仍保留。当前源码/制品及其他恢复、平台、安全与来源审核、固定到达率检查点重叠长尾和代表性真实应用验收仍待完成；[固定到达率 HTTP 诊断](benchmarks/p3-http-fixed-arrival-diagnostic.md)四组请求完成，但负查询重叠样本不足且匹配延迟方向不一，不构成重叠长尾验收；[独立重复配对诊断](benchmarks/p3-replicated-overlap-refusal-hold.md)在第二组因真实503缺失缓存头契约而停止，后续仅对连接拒绝契约作确定性修复验收，原中止记录仍保留；[独立修复后重复诊断](benchmarks/p3-replicated-overlap-postfix-hold.md)在 `bafd411` 上完成全部12组及24个重叠样本门槛，27,360个查询请求中26,496个两秒内精确返回，汇总P95为描述性结果，无错误查询结果、异常格式或传输错误；8个类型化版本控制容量拒绝、配对方向不一和汇总P99样本不足，长尾仍 HOLD；[检查点后配对槽位补充分析](benchmarks/p3-post-checkpoint-read-diagnostic.md)为同一账本的事后描述，不是因果提速，不替代原验收；[独立私有原生读阶段归因](benchmarks/p3-private-native-read-phase-attribution.md)核对520次合成响应全部精确，活跃WAL稳定查询的完整数据指纹校验占工作进程帧汇总CPU的95.12%；这不是产品优化或HTTP长尾验收；[独立 1M 合成试点](benchmarks/p3-sustained-grid-pilot.md)实际完成 120 笔有版本约束的写入、4,423 次计时读取 HTTP 请求（含元数据及预期过期 409 拒绝）并与维护重叠（该限速本机用例写入 P95/P99 为 163.908/319.114 ms），均不代表生产目标或最大吞吐。

对经所有者授权的代表性脱敏可丢弃负载，先约定延迟 P95/P99、错误率、资源及恢复目标；固定保护条件、主机/缓存/输入，记录精确结果、P50/P95/P99、吞吐、RSS、磁盘、维护重叠及不利结果。实测受信任本机 TLS、角色拒绝及审计矩阵、精确回执重放和未知响应恢复，测量备份切点及验证就绪的 RPO/RTO；持续审核 Apache-2.0、NOTICE 下源码/数据/分发来源，旧发行资产不变。不宣称生产级公网租户安全、分布式事务、复制、自动故障切换、断电认证、硬期限或 SLA。
