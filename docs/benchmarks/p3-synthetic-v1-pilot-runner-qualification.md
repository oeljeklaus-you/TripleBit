# Restricted synthetic v1 pilot runner / 受限合成 v1 试点执行验收

This is the exact first bounded fictional fixture executed by the new source-checkout
runner at `4dba9699fa6571ec53387a08ef68bb1d2710bd33` (tree
`268faf3d6d16a3cb9555b1d6aae1dc318cea0dcd`). The native CLI SHA-256
`e8ed9989a9676f8d74a9a9aee5d3c70f8cc2c1400bea7b5d35d235325ecfc398`
was the earlier build from `4e3ced34d6b47dab40cab46ae7dc4c3d2a8bb54e`;
source/include/Makefile/Python trees match the tested runner candidate. This
is source-equivalent artifact execution, **not an independent rebuild of the
runner commit**. The subsequent CI integration/lazy dependency boundary change has separately
qualified offline and actual fictional execution evidence below. A third independent qualification on the combined active-WAL descriptor
fix is recorded below; the first two results still describe their own exact sources. No customer data, existing catalog, external endpoint or
application acceptance was involved. The [v1 manifest profile](../private-pilot-input.md)
remains synthetic-only; the classification is a caller assertion, not privacy detection.

## Actual independent synthetic checks

The reviewed 13-file bundle manifest SHA-256
`55c9da9a6e8fedc58edcf75514dc4969788895e69039b4dc4909b0157eeede9f` contains
three fictional graphs (default, named and empty). Two effective CPUs, Linux
x86-64/glibc on ext4, exact source/artifact/input pins, new owner-only scratch
and local authenticated service were verified. Actual execution exited 0.

| Exact checked state | RDF rows | Graphs | Durable receipts | Canonical RDF SHA-256 |
| --- | ---: | ---: | ---: | --- |
| Initial and pre-write epoch | 2 | 3 | 0 | `ce28701c576e29ca17e74aea42d0573ec9ec84121330482068c70b68400f0cfb` |
| After recorded insert and selected backup | 3 | 3 | 1 | `8b8d13043026ee585596bcf629b41c8546e674e53f7c7410360335e3fb6c02b4` |
| After recorded delete and original final | 2 | 3 | 2 | `ce28701c576e29ca17e74aea42d0573ec9ec84121330482068c70b68400f0cfb` |
| Independent restore of selected backup | 3 | 3 | 1 | `8b8d13043026ee585596bcf629b41c8546e674e53f7c7410360335e3fb6c02b4` |

All six state verification markers passed with exact per-graph roster, full
RDF multiset and receipt inventory. The two fenced original writes had exact
receipt deltas `(inserted, deleted) = (1,0)` and `(0,1)`; the original expected
version, unique request ID and body hashes were recorded before submission.
The restored catalog retained the original insert receipt and did not observe
the later delete receipt. Original final state remained exact; source and copied
bundle/artifact pins stayed intact. Eleven measured serial reads plus two warmups
matched independent typed results (ordered SELECT, bag SELECT including duplicate
and unbound cells, positive/negative ASK). No automatic retry or unknown outcome.
The completion marker was `synthetic_correctness_only`, `application_acceptance: false`.

## Offline tests and retained adverse setup evidence

Five new runner safety cases passed in ordinary Python and again under `-O`
(10 checks across modes), including wrong artifact/source/manifest pins,
reference tampering, traversal/symlink and unsafe DATA grammar, non-synthetic
classification before reference reads, budget rejection, mock wrong result and
unknown outcome without retry. The original offline preflight validator code
was unchanged. In an earlier local attempt, its existing sparse-file boundary
fixture failed during test setup because creating a 65 MiB sparse file exceeded
the stricter 4 MiB test harness per-file cap. Eight other tests completed, but
the legacy suite exited 1 at setup; its optimized run was not started. This
adverse setup record is retained, not a validator regression diagnosis or a
new legacy suite pass. No cap was widened and no legacy rerun occurred.

New runner offline manifest SHA-256
`1ba14f354b40cf1ae66c13c2b5c6fd8cdcf82009d6dfef6bd89c44bc7203e7cd`;
legacy setup failure manifest
`dc0376773ed3559ee61b416cf0f278446ca9957dedaa8608f86cc0d89a971e95`.
Real synthetic report SHA-256
`fb4022be0db0df1da43aaf083065fa695b999c79e378f060b71fde52ea950e9f`;
all 185 evidence files verified by manifest SHA-256
`49867e3aa9106c8a097dd792d6bf0265c7f96c7dc47259bc93347ed983e1468f`.

## Bounds and interpretation

The original runner/outer guard used a 120-second wall limit, 512 MiB sampled
RSS, 64 MiB private logical space, 16 MiB per-file limit, native/service AS
128/512 MiB and at least 5 GiB continuing workspace/2 GiB temporary free space.
Internal sampled RSS peak 56,365,056 bytes, private logical peak 4,186,399 bytes;
external sampled RSS peak 87,224,320 bytes, private logical peak 4,186,601 bytes;
minimum sampled external workspace 6,791,835,648 bytes and separate temporary
free 5,224,300,544 bytes. Both guard records were clear with all owned children
cleaned up. These sampled values are not hard instantaneous memory/disk bounds.
The tiny observed backup-cut age and restore-to-verified-ready time were about
1.07 and 3.25 seconds, respectively; they are not production RPO/RTO or a
performance comparison. No P95/P99 claim; representative data, real workload,
customer acceptance and SLA remain separate gates.

## 中文摘要

受限合成 v1 试点工具在 `4dba969` 上实际退出 0；原生制品来自先前 `4e3ced3` 构建，
原生源码、头文件、Makefile 及 Python 源码与该候选一致，**不是候选提交重新独立编译证明**。
固定13文件纯虚构输入，Linux x86-64/glibc/ext4、实际两核、三张图含空图，严格使用哈希与新建私有目录，
不接触真实业务资料、已有库或外部服务。

11次计数读取及2次预热的精确类型化结果全部匹配（有序 SELECT、含重复/未绑定项的 bag SELECT、
正/负 ASK）。按序执行两笔原版本约束写入：插入1条、选定备份、删除1条；六次全量 RDF、图清单和回执
核对准确。原库最终2条 RDF/2个持久回执；独立恢复3条 RDF/1个原插入回执，后续删除回执不存在。原库
及输入/制品哈希保持一致，未重试，无遗留进程。完成标记仅为合成正确性，不是实际应用验收。

新工具离线普通和优化 Python 模式各5项通过。既有预检套件的本机补充运行因65MiB稀疏文件反例
超过严格4MiB测试文件上限在构造阶段退出1，8项完成、优化模式未启动；原证据保留且未放宽资源限制，
不将其改称新预检通过。实际合成运行原有120秒/512MiB采样 RSS/64MiB私有空间等资源保护未触发，
采样及精确哈希见上文。该工具仍只允许审核过的虚构数据；分类由调用方声明，不是脱敏检测。
不声明真实业务、生产 SLA、P95/P99 或生产 RPO/RTO 达标。

后续 CI 接入及依赖延迟加载已在下述 `96a9dca` 独立核验；与新原生 WAL 修复合并后的精确资格也另行运行并通过，见下文。

## Separate CI/dependency successor evidence / 独立后续版本验收

Exact source `96a9dca2f88be5de117121a7cd584f36437b0a32`, tree
`85ed0c756b9e4044b0de8a1f2abf1becd5bdf4f0`, was qualified separately against
the same source-equivalent native SHA above. Both new-runner offline modes
actually exited 0, six tests each, including absent-psutil import and fail-closed
execution dependency. The unchanged legacy sparse-file test was not rerun.
Offline evidence manifest SHA-256
`dfe8b8f89f1a7e7cc3cc9414b5b2205ffe256966e4b792b0471f6356069a2de3`.

The real fictional successor changed only the artifact source pin in the
reviewed 13-file bundle; the other twelve files remained byte-identical.
Bundle SHA-256 `c04fb8e22d531436aef60394589445a3d886a8abeb1e637dad821dca6322b120`.
Actual exit 0; all 11+2 typed reads, two original receipts, six full RDF/roster/
receipt states and selected-cut restore checks matched the same independent
oracle above, including the absent later receipt. Completion remained
synthetic correctness only, application acceptance false. Report SHA-256
`a6f86be950839abf4b004b45a5e2e622f8c56a2c273ddf646f9440a0a0068f5e`;
185-file evidence manifest SHA-256
`0ae7ebff599be5db6f211ddea85738bdae59dcca7fc45fbbd90d12fececb9777`.
Unchanged limits: outer sampled RSS 86,802,432 bytes, private logical peak
4,186,907 bytes, minimum workspace 6,786,826,240 bytes and separate temporary
free 5,224,275,968 bytes; no guard event/leftover children. Internal sampled
service/CLI RSS 53,575,680 bytes, private logical peak 4,186,779 bytes and
minimum workspace 6,786,818,048 bytes; monitor failure was null.

The combined candidate based on public `4df89fb` changed the native artifact
to the active-WAL descriptor verification fix. The two prior runs do not
transfer to that artifact; it has its own qualification below. Neither
source-equivalent prior build is a new formal release, business acceptance,
production SLA or performance certification.

中文：`96a9dca` 普通/优化离线模式各6项实际通过，含无 psutil 导入和执行前拒绝；
独立新建13文件合成输入仅改源码哈希，其余12文件保持精确一致。新运行退出0，
11+2读取、2回执、6次全量状态和恢复均准确，恢复保留1回执，后续回执不存在。
原资源保护无触发及遗留进程；原始4MiB文件限制导致的旧预检构造失败未重复运行。
与 `4df89fb` 原生改动合并后的新原生制品另行执行资格验收，不继承此前结果。


## Exact combined-source qualification / 精确合并候选验收

Combined source `4bcfad10e4754618b37840c9278ed713a4471216`, tree
`91984298692dc1ebf87f065965983b45decb63a2`, based on public
`4df89fbef7ac689de9de2afce3d9224aa4b9f6a8`. Its exact new native CLI
SHA-256 was
`c54d9f0881de96634455c56c9ddfbc1c578a06dccd4a00d1b66b2158e3b12c16`,
from the separately attested snapshot translation-unit rebuild/link at
`435d1ec485ceae77e9216d2b77d02bb83f174a1c` (build result SHA-256
`edf2833ea5dad4baf534c7a52a91eb5cc7c3ee395dadaf997630ea4ddda8562d`).
The source/include/Makefile/Python trees match the combined candidate.
Prior immutable objects, build and output hashes, bundle and source pins
were verified before and after execution. This was source-equivalent native
execution, not an independent full rebuild of the combined commit.

Both combined-source offline modes actually exited 0, six tests each
(including missing psutil import/fail-closed). No legacy sparse-file rerun or
cap change. The offline evidence manifest SHA-256 is
`7b752b8fbee23077b6d38f745e3b66d150693f208a3d34aa39e2efc099f13e11`.
Outer sampled peak RSS 30,384,128 bytes and private logical peak 5,827
bytes; no guard event or leftover child.

The combined real run used the same independent 13-file fictional bundle
with only source/native artifact pins changed. Bundle SHA-256
`ab2de369d2151ea37b3bae27e4df0ba00ed29168584250b6166ff53d5e08d794`,
fixture inventory SHA-256
`897e9ab9833d4af3597cd815c9c7744e5a2331e120baf219186c0edcfc8d5bb2`.
Actual exit 0. All eleven typed reads plus two warmups matched; the
same six exact states had RDF row counts 2/2/3/2/3/2, three graphs each
and receipt counts 0/0/1/2/1/2. Insert and delete deltas, original write
fences, selected backup and restoration retained the exact earlier
independent oracle: original final two rows/two receipts,
restored three rows/one receipt, later delete receipt absent.
Completion: `synthetic_correctness_only`, `application_acceptance: false`.
Report SHA-256
`c5aa2aadece5259587e07b2c530665b9e0f2ecb5fdb7dedbbf87fef70c7831ef`;
independent verification output SHA-256
`ea281069cf237bff71d19a6d4710e1c745ca54394ce6e34bee9110887192277d`;
185-file evidence manifest SHA-256
`85b0b47977d41037c2905c96414a46a274af395d7c213c59416ed7d4648c3e50`.

The unchanged real execution guard passed (120 seconds wall, 512 MiB
sampled RSS, 64 MiB private logical, 16 MiB per-file, 5 GiB workspace and
2 GiB temporary free floors). Outer 38 samples: peak RSS 112,074,752 bytes,
private logical peak 4,186,988 bytes, minimum workspace 6,747,140,096 bytes,
temporary free 5,224,308,736 bytes, zero missed samples or leftover children.
Internal 106 samples: peak service/CLI RSS 56,418,304 bytes, private logical
peak 4,187,194 bytes, minimum workspace 6,747,131,904 bytes; monitor failure
null. No automatic retry. These sampled bounds are not hard instantaneous
memory/disk ceilings, and this exact small fixture is not a capacity or
performance benchmark.

中文：合并候选 `4bcfad` 使用 WAL 描述符修复后原生制品 `c54d9f` 另行实际核验，
不是继承此前结果。普通/-O 离线各6项通过，含无 psutil 安全边界；13个虚构文件仅改
源码/制品哈希，实际退出0。11次精确读取和2次预热、两笔带版本约束的原始写入、6次全量
状态核对、恢复均通过；原库最终2条/2回执，恢复3条/1回执，后续删除回执不存在。
原资源保护无触发、无遗留进程，原稀疏构造失败保留且没有重跑。此成果仅合成正确性；
不证明真实业务验收、正式版本发布、生产性能或 SLA。后续真正业务资料需另行明确授权及验收。
