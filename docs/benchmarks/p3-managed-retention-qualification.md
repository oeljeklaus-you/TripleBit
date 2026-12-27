# Explicit managed retention qualification / 显式托管数据回收验收

**Result (2026-12-27): two guarded synthetic runs passed, on 200,000 and
2,200,000 base triples.** Success means an explicitly selected, quiescent
managed catalog can reclaim its verified obsolete components while
preserving current data, receipts, and an independently verified earlier
backup. It is not an automatic retention policy or a performance benchmark.

**结论（2026-12-27）：20 万和 220 万基础三元组两组有资源保护的合成测试通过。**
在明确选定、停止写入的托管目录内，可以回收经验证的过期组件，同时保留当前
数据、写入回执及之前独立校验的备份。这不是自动回收策略或性能基准。

## Exact installation and fixture / 精确安装包与测试数据

Both runs independently extracted the same ordinary unreleased
Linux x86-64 CI candidate from
[CI run 52035166211](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52035166211).
The candidate archive and checksum inventory, embedded and separately
included Python wheels, and manifest were verified before extraction.
Each run used a separate installed CLI and its matching offline-installed
Python wheel with isolated imports. The actual host was Linux x86-64
(Debian 13, glibc 2.41); the package's build manifest identifies Ubuntu
GCC 13.3 and glibc 2.39. The shared 0.14.0 version string is not a release
identity.

| Identity / 标识 | Exact value / 精确值 |
|---|---|
| Product source / 产品源码 | `31243234aa9ca11dcb840e741710fb38664810bc` |
| Source tree / 源码树 | `bdee0ec4e09fbd903e6200c352b4e1d640eb6f35` |
| Actions ZIP SHA-256 | `e4d61af37f370452fe232561cadc492844a0cfe59ec12cab46b50dd2a60d028a` |
| ZIP length / 压缩包大小 | 1,804,174 bytes |
| Native archive SHA-256 / 原生包 | `182090360093e5e28bf100bf792de9f0502c262b46cbf80503c396f2af431103` |
| Native executable SHA-256 / 原生程序 | `976f3b9710cf6681fc3fa7789f84e29c4b7cafc9868cec691fb15f727b68d608` |
| Python wheel SHA-256 / Python 安装包 | `ae9359c1de9fd5da7d26526cad562a00cd02a9b08b871d0fde4397ab2dcedb8f` |

两组测试从同一精确 CI 候选包独立解包，校验压缩包、内层清单、源码标识，
确认内置与独立 wheel 字节一致，分别安装 CLI 和匹配 Python wheel，
采用隔离模式导入。实际运行宿主为 Debian 13、Linux x86-64、glibc 2.41；
制品构建清单为 Ubuntu GCC 13.3、glibc 2.39。这是未发布候选包，
不是同版本号正式发布制品。

Each new catalog contained a regular single-predicate grid in the default
graph, a registered named graph and a registered empty graph, plus one
mutable witness in each nonempty graph. Five version-fenced recorded writes
replaced both witnesses, each with exactly two inserts and two deletes.
One initial full checkpoint and four subsequent explicit quiescent full
checkpoints produced retained generations; the last recorded write left two
active WAL segments. An original backup was taken after the first receipt,
before the subsequent four. These fixtures did not contain customer data.

每组独立新目录包含默认图中的单谓词规则网格、一个命名图及一个已注册空图，
两个非空图各有一条可变见证数据。五次带版本约束的记录写入分别替换两图的见证，
每次精确新增两条并删除两条。一次初始完整检查点和四次停止写入后的显式完整
检查点产生待回收的旧版本；最后一次记录写入保留两段活跃 WAL。
在第一条回执后、后续四次写入前建立独立原始备份。未使用真实客户数据。

## Exact outcomes / 精确验收结果

| Gate / 验收项 | 200K run / 20 万 | 2.2M run / 220 万 |
|---|---:|---:|
| Base triples / 基础三元组 | 200,000 | 2,200,000 |
| Exact complete RDF checks / 全量精确 RDF 检查 | 8 × 200,002 rows | 8 × 2,200,002 rows |
| Fenced recorded writes / 有版本约束的记录写入 | 5 | 5 |
| Initial + subsequent full checkpoints / 初始及后续完整检查点 | 1 + 4 | 1 + 4 |
| Reader pin refusal / 读锁保护拒绝 | exit 75, no unlink | exit 75, no unlink |
| Stale vacuum and new stale query / 过期目录回收与新查询 | both exit 4 | both exit 4 |
| Preview and actual obsolete files / 预览与实际回收文件数 | 22 = 22 | 22 = 22 |
| Preview and actual obsolete logical bytes / 预览与实际回收逻辑字节数 | 14,852,163 = 14,852,163 | 159,519,104 = 159,519,104 |
| Old graph-owner metadata / 旧图所有权元数据 | Removed separately / 独立计数 | Removed separately / 独立计数 |
| Current data / 当前数据 | unchanged exact RDF, HEAD, 5 receipts, 2 active WAL segments | unchanged exact RDF, HEAD, 5 receipts, 2 active WAL segments |
| Original backup restore / 原始备份恢复 | exact cut, 1 receipt; later 4 absent | exact cut, 1 receipt; later 4 absent |
| Repeat vacuum / 重复回收 | 0 files | 0 files |
| Exit status / 退出状态 | 0 | 0 |

The complete RDF exports at six epochs and before/after reclamation and
original-cut restore were checked for membership in an independent expected
grid, no duplicate or missing rows, exact witnesses, pinned whole-dataset
verification and an empty named graph with zero triples. Specifically, the
six live epoch checks include the immediately pre-vacuum export; the seventh
checks the current catalog after vacuum, and the eighth checks the restored
old catalog. The observed ordered N-Quads stream SHA-256 pairs also matched:

| Synthetic export / 合成导出 | 200K SHA-256 | 2.2M SHA-256 |
|---|---|---|
| Current epoch, before and after vacuum / 当前时点回收前后 | `5e4f06e4d1e564538357f089c8a45bb30b72839f41ea1f7e55ba8b21c3a24faf` | `83a3671dcee9ffa83b08945352e6aecc8e34ac300675b2d6f5499da02dd745ca` |
| Original cut and its post-vacuum restore / 原始备份时点及回收后恢复 | `539e20962cd50c4660e2a4fd80f55956bcc45f2801a4820cc20d43697e7ab630` | `2b869cc0a80c206a255b7f8b9711693b40264e062ecfe925b3ac965d71b9a82a` |

A deliberately held shared READERS lock forced the prepared vacuum to defer
before reclamation, with the file inventory unchanged. A stale expected
catalog version refused both the destructive command and a newly opened
query without altering files. On the verified current version, dry-run
changed nothing. The explicit removal count and sum of logical file lengths
matched that preview exactly; removed names corresponded to owned obsolete
graph families. The active files, all exact receipt fields, unrelated
synthetic regular files, a reserved-looking but foreign graph-family name,
and a reserved-looking owned-family symbolic link were retained. No
`--reclaim-cold` option was used. The identical original recorded write
replayed; changed payload and unknown-ID stale fence returned their
respective HTTP 409 errors without changes. The independent original archive
and current live branch stayed byte-identical during restoration into
another new target. No old executable opened a new live directory.

全量导出独立逐条核对网格成员、缺失/重复、两个见证值、固定目录版本下的图
完整性以及空图三元组数为零。六个运行时点中的最后一个是回收前校验，
第七次为回收后当前目录，第八次为原始备份恢复目录。两组回收前后导出流
以及原始时点与恢复导出流的 SHA-256 均如上精确一致。

保持真实共享 READERS 锁时，预验证回收在删除前返回 75（延期），文件清单
不变。过期版本的回收及新打开的查询均返回 4，不修改文件。使用当前核对的版本
预览不修改目录；显式执行回收的文件数及逻辑字节总量与预览完全一致，回收的
文件名符合已有图的过期组件规则。当前文件、回执详细字段、无关合成普通文件、
格式类似保留名称但属于外部图族的文件及已知图族名称的符号链接均保留。
没有使用 `--reclaim-cold`。同一原请求重放成功；修改正文及未知 ID 的过期
版本请求分别返回对应 HTTP 409，数据不变。独立的原始备份恢复至另一个新目录，
期间原备份和当前分支的文件清单字节不变。未使用旧程序直接打开新版运行目录。

## Operator path and resources / 运维路径及资源

The explicit documented [managed vacuum workflow](../operations.md#managed-vacuum-progress)
is unchanged. On a cooperating local deployment, plan a maintenance
window, quiesce writes, verify the current catalog and an independent
retained backup, then inspect the version-pinned preview before explicitly
reclaiming. The prepared mode rechecks live component identities and the
catalog under the final locks. On exit 75 or a stale version, stop and
inspect; do not blindly retry or remove files manually. The preview token
is not a frozen file-removal plan. Every separate archive and unrecognized
file requires its own retention decision.

已有的[托管回收运维流程](../operations.md#managed-vacuum-progress)不变。
受信任本地部署应安排维护窗口、停止写入，核验当前目录及独立保留的备份，
检查带版本约束的预览后再显式回收。预验证模式在最终加锁后重新核对目录
及组件标识；遇到 75 或版本过期应停止并重新检查，不盲目重试或手工删除。
预览版本不等于冻结了回收文件清单。独立备份和未知文件应各自执行保留策略。

| Sampled resource / 资源采样 | 200K | 2.2M |
|---|---:|---:|
| Peak owned-child RSS / 峰值进程树 RSS (bytes) | 75,563,008 | 246,288,384 |
| Peak private logical bytes / 私有逻辑文件大小峰值 | 43,411,973 | 300,413,442 |
| Peak private allocated bytes / 私有文件分配块采样峰值 | 46,002,176 | 303,017,984 |
| Minimum free workspace / 最小工作区剩余字节 | 17,802,067,968 | 17,481,306,112 |
| Minimum free temporary filesystem / 最小临时文件系统剩余字节 | 5,213,016,064 | 4,988,174,336 |
| Resource guard stop / 资源保护终止 | none / 无 | none / 无 |

The serial Linux fixture used three logical CPUs, 5 GiB opening workspace
free-space floor and 2 GiB continuing workspace and temporary-filesystem
floors, 3 GiB private logical-file cap, 4 GiB setup address-space/RSS caps,
1 GiB ordinary CLI address-space and live RSS caps, 512 MiB service
address space, 64 MiB per-graph checkpoint workspace, a 120-second
cooperative initial checkpoint deadline and 45-second subsequent deadlines,
and an overall 900-second watchdog. These are safeguards and samples,
not hard peak memory/disk or latency measurements. The 14.85 MB and
159.52 MB reclaimed figures are decimal **logical** file lengths
(plus separately removed owner metadata), not measured physical free-space
savings; open file descriptors and filesystem allocation can delay or change
physical reclaim. The samples include fixture input, installed packages,
archives, restoration, and scratch, not just the current database.

两组在三个逻辑 CPU 上串行运行，启动工作区剩余空间下限 5 GiB，持续工作区
及临时文件系统下限 2 GiB，私有逻辑文件上限 3 GiB，初始化地址空间和 RSS 上限
4 GiB，常规 CLI 地址空间及在线 RSS 上限 1 GiB，服务地址空间 512 MiB，
每图检查点工作区 64 MiB，首次检查点协作式时限 120 秒、后续 45 秒，总看门
狗 900 秒。上述采样并非硬峰值或延迟测量。14.85 MB 和 159.52 MB 为十进制
**逻辑文件长度**（不含单独回收的所有权元数据），不是物理磁盘释放量：
打开的文件描述符及文件系统分配会影响实际释放时机和字节数。私有目录采样
包含输入、安装包、备份、恢复目录及临时工作空间，并非仅活跃数据库。

## Scope / 范围

This is quiescent, explicit maintenance on two disposable catalogs and does
not change any default behavior or introduce automatic deletion. Separate
existing native prepared-vacuum tests cover a fully opened old disk view
across unlink and stale/concurrent component changes; corruption refusal
has its separate verification gate. This experiment exercised a held reader
lock and a **newly opened** stale query, not those additional native controls.
It neither supersedes the distinct
[2.2M paced sustained correctness experiment](p3-sustained-grid-2m2-qualified.md)
nor establishes a causal tail-latency effect during active reclamation.
The 10M sustained workload and 10M backup/restore remain separate gates.
This is not a physical capacity or throughput guarantee, crash/power-loss
certification, cross-version/platform upgrade, or production acceptance.

本次仅覆盖两个独立可丢弃目录的停止写入后显式维护，不修改默认行为，也未增加
自动删除。既有原生 prepared-vacuum 测试单独覆盖过期但已打开的磁盘视图跨
删除读取，以及组件变更、并发等控制；损坏拒绝另有校验门。本次针对持有读锁
及**新打开**的过期查询，不声称运行上述额外原生控制。与独立的
[220 万级持续混合正确性测试](p3-sustained-grid-2m2-qualified.md)不同，
不建立在线回收对并发长尾的因果结论。千万级持续混合及备份恢复仍须独立验收；
不是物理容量、吞吐保障、崩溃/断电认证、跨版本/平台升级或生产验收。
