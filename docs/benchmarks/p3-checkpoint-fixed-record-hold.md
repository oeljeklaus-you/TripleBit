# Fixed-record checkpoint spill candidate HOLD / 固定记录检查点溢写候选暂缓

**Status: HOLD.** Scoped local correctness and 200K mixed-predicate admission
passed, but the independent single-predicate nonregression control failed
its prespecified native-total bound in one of two matched pairs. The candidate
was not merged and complete hosted candidate source CI was not run. No
installed release, rerun, 10M/2.2M experiment, production workload, P95/P99 or
general capacity claim.

**状态：暂缓（HOLD）。** 局部正确性及 20 万条混合谓词性能准入通过，但独立单谓词
对照中的一组总耗时超过预定非回归阈值。候选未合并，也未运行候选完整托管源码 CI。
本次不代表新正式发行、千万级容量、生产吞吐或 P95/P99 达标。

## Exact scope / 精确范围

Runtime base `0094e8d9a49069f466f6aabe2405f19d5549f845`, tree
`f9aa02c203882394d7db1a9993aae378f96ab47d`; subsequent public documentation-only
parent `711ff8120db683d35f9b7cd0c7902defbef9a7af` has identical runtime source.
The private candidate source patch SHA-256 is
`538dd89993de91de343301e62234bba9d557a7f3f150a1ca5867459eb617fa5d`.
It replaces the variable-row spill-sort fallback with private fixed-width
16-byte change records and bounded two-way merging when the existing strict
permutation proof fails and the run budget allows at least 1,024 rows. The
smaller-workspace generic fallback and already proved order reuse remain.
The private scratch format does not change published snapshot/WAL formats.

The stage-one actual build recompiled the snapshot and independent small-test
translation units, then linked the previously attested unchanged runtime
objects. The emitted dependency lists and exact output hashes were checked.
It was not a fresh complete engine build. Baseline native CLI SHA-256
`c54d9f0881de96634455c56c9ddfbc1c578a06dccd4a00d1b66b2158e3b12c16`;
candidate CLI SHA-256
`818e37fb1e04d3a56e584a547690dc7846b1e4e0a7893a5a8cca0fa2505545de`.
No candidate package or full hosted-CI evidence is supplied by this local link.

## Correctness gates actually executed / 实际正确性验收

- Independent two-predicate fixture, 1 MiB per-graph workspace: 40,001 exact
  rows, recorded insert/delete counts 40,001/2. Actual fixed path: four sorts,
  eight initial runs, four merge passes, zero generic sorts. A separate
  cancellation during the first fixed merge-buffer emission refused before
  publication, preserving exact old HEAD/catalog bytes and the existing
  pinned graph. The subsequent ordinary checkpoint published a verified graph;
  old pins remained exact. Eager/disk results, durable receipts, independent
  backup/restore and source/archive byte invariance all passed.
- 112 KiB workspace fallback: 4,097 exact rows, recorded insert/delete
  4,097/2, four actual generic sorts and zero fixed sorts. The same exact
  eager/disk, pin, receipt and backup/restore invariants passed.
- Existing public CLI spill exercise, both exact binaries: 40,000 rows per
  single/mixed predicate fixture, **eight exact arms** (ordinary and valid-CRC
  physically reversed WAL) and **eight refusal arms** (damaged CRC and
  duplicate-effective valid-CRC WAL). Refusal arms preserved exact owned
  input bytes. This establishes the tested correctness controls, not a
  single-predicate timing comparison.
- Independently generated four-predicate nonempty-base fixture: 13,431
  initial rows, 4,477 removals, 896 reinstatements, 48,695 effective changes,
  final 56,738 rows. Both cloned arms published new versions, matched the
  independent set/count model and complete graph verifier, and preserved
  the original catalog. Canonical sorted RDF SHA-256:
  `88ef162ef65868b764e200791018fdcfc915bec7a09585726e7c1d162785ca54`.
  The single ordered observation in this fixture is correctness only.

## Matched 200K synthetic pilot / 20 万条匹配合成试验

The independent deterministic grid contained 400 subjects ×500 objects with
2 parity predicates and reverse input order, compact LOAD into one default
graph. Input: 10,000,000 bytes, SHA-256
`05a7d2c88e3212e6fedb43d19c3ded3dd4f6bb2879197eb8aff31ac6f87c0dec`.
The baseline native CLI prepared a single independently verified immutable
catalog and all four arms started from exact byte-matched fresh copies.
Each arm's complete pinned export matched the independent sorted oracle:
200,000 rows/10,000,000 bytes, SHA-256
`1aa1f299c1f0e228a0f6530534d66504c0a627aa55261c2333bdb0d97ea08e5b`.
The four raw post-checkpoint exports also had the same SHA-256
`d9a26a81d5b5a4c69359cd0a465bd9d129361b79da0244e90ffa49492014e74c`.
The original source stayed unchanged, and the graph integrity check passed
at the newly published version after every arm.

One identical private measurement observer object was linked into both exact
runtime cores in place of the CLI entry point; the cores differ only by the
verified candidate snapshot object. The ordinary CLI was used for preparation,
export and verification, not the timed measurement. This is a private
native-engine phase observation, not HTTP or end-to-end CLI latency. Each
arm used the same 4 MiB graph workspace, serial CPU 4 affinity, a two-second
pre-arm pause and a required sampled CPU-idle fraction of at least 80%; the
actual order was A1 → B1 → B2 → A2. All arms completed one spill, four
performed sorts, zero skipped/reused sorts, 200,000 examined/replayed/effective
rows, one attempt and one published graph. Each candidate arm reported four
fixed sorts, zero generic sorts, 12 initial runs and eight merge passes; the
baseline had the same four performed sorts, with no use of the new private
probe. No privileged cold-cache operation, retry or sample selection.

All values below are measured native milliseconds, rounded to three decimals
from the unrounded nanosecond ledger. `SO`, `OS`, outgoing and incoming are
four measured sort phases; their sum is part of encode, not additional elapsed
time. Replay and encode are the native attempt timings, and total is the
engine's native total.

| Arm / 实验臂 | SO | OS | Outgoing / 出边 | Incoming / 入边 | Four-sort sum / 排序合计 | Replay / 回放 | Encode / 编码 | Native total / 总耗时 | CPU idle / 空闲 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 baseline | 162.933 | 211.119 | 132.940 | 206.564 | 713.556 | 1831.186 | 879.231 | 2775.017 | 93.14% |
| B1 candidate | 66.660 | 48.742 | 33.635 | 55.844 | 204.881 | 2011.951 | 404.077 | 2440.947 | 93.56% |
| B2 candidate | 41.747 | 52.805 | 36.874 | 58.446 | 189.872 | 1924.570 | 322.380 | 2275.569 | 92.16% |
| A2 baseline | 217.726 | 269.489 | 167.955 | 225.343 | 880.513 | 1833.946 | 1107.065 | 2967.712 | 88.46% |

The predeclared narrow admission was at least 10% four-sort sum reduction and
no native-total regression in **each** adjacent matched pair. Result: PASS.

| Matched pair / 配对 | Four-sort sum reduction / 排序降幅 | Native total reduction / 总耗时降幅 | Replay increase / 回放增幅 |
| --- | ---: | ---: | ---: |
| A1 → B1 | 71.29% | 12.04% | +9.87% |
| A2 → B2 | 78.44% | 23.32% | +4.94% |

Replay worsened in both pairs, despite lower encode and total; retain these
adverse component results. Two adjacent pairs from one host and one grid
are not a latency distribution, a general performance estimate or proof of
large-scale speedup. This experiment supports the defined mixed-performed-sort
path only. The separate single-predicate control below prevents admission.

## Distinct single-predicate nonregression control / 独立单谓词非回归对照

Using the same lexical widths but one fixed predicate and ascending input,
this held-out grid again contained 400×500 = 200,000 distinct default-graph
rows. Input and independently generated sorted oracle were 10,000,000 bytes,
SHA-256 `f944f36c99e370c406a01533dafd0ad54165f30e1341a868ae3dd579b7a2cad9`.
The immutable source and all four fresh cloned arms matched that complete
raw and sorted export digest exactly, verified each new pinned publication
and left the original source unchanged. All four guard/quiet/exact controls
passed. This control reused the exact same baseline/candidate native cores
and private observer as the mixed pilot, with the same 4 MiB workspace,
CPU 4, two-second pre-arm pause and ≥80% sampled idle admission.

All arms confirmed the prespecified matching path: one spill, one performed
POS sort, three strict-order skips and one reverse reuse; exactly 200,000
replayed/examined/effective rows, one attempt and one published graph.
Candidate arms each reported one fixed sort, zero generic sorts, three
initial runs and two merge passes; baseline probe counts remained zero.
As before the observed timings are native milliseconds rounded from the
unrounded ledger; the four-phase sum includes the small skipped-phase
overheads and is part of encode, not additional elapsed time.

| Arm / 实验臂 | Actual POS / 实际 POS 排序 | Four-sort phase sum / 四阶段合计 | Replay / 回放 | Encode / 编码 | Native total / 总耗时 | CPU idle / 空闲 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 baseline | 270.568 | 270.571 | 2560.837 | 481.682 | 3096.998 | 95.10% |
| B1 candidate | 121.711 | 121.714 | 2197.126 | 528.492 | 2752.390 | 90.00% |
| B2 candidate | 73.367 | 73.369 | 2236.736 | 360.378 | 2826.158 | 86.54% |
| A2 baseline | 279.954 | 279.957 | 1792.312 | 546.333 | 2375.761 | 89.32% |

Prespecified gate: both adjacent matched pairs must be no more than 5%
slower in native total, with the exact path/quiet/guard checks satisfied.
There is no sort-improvement requirement for this nonregression control.

| Matched pair / 配对 | Actual POS reduction / POS 降幅 | Four-phase sum reduction / 四阶段降幅 | Native total reduction / 总耗时降幅 | Replay change / 回放变化 | Directional gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A1 → B1 | 55.016% | 55.016% | 11.127% | −14.203% | PASS |
| A2 → B2 | 73.793% | 73.793% | −18.958% | +24.796% | HOLD |

Although the performed POS sort improved in both pairs, the native total was
18.958% slower in the second pair, outside the 5% bound. The overall control
result is **HOLD**, not a correctness failure. Replay and other phase timings
vary; these four observations do not identify a causal source of the total
regression. Do not cherry-pick the first pair, combine this control with the
mixed pilot to erase the adverse result, or retry. No product source or new
version is admitted by these observations.

精确单谓词对照同机 ABBA 四臂，原生 4 MiB 图预算和 CPU4 条件不变；现有严格顺序证明
使三次排序跳过并一次反向复用，仅执行一次 POS 排序。四臂完整 20 万条 RDF 导出
原始与排序 SHA-256 均完全一致，图核验、原目录不变、资源及静默窗口均通过。
两配对实际 POS 排序下降 55.016% / 73.793%，但总耗时第一对下降 11.127%，第二对
反而上升 **18.958%**，超出预先约定的最多 5% 回退阈值，所以整体 HOLD。
回放与其它阶段的波动只能作为观测保留，不作因果推断；不重复试验，不合并或发布候选。

## Actual guards and evidence / 实际保护与证据

Every locally authorized stage exited 0, no guard event or owned remaining
process group was reported. The unchanged original outer guard used CPU 4,
300 s wall limit, 4 GiB per-process address-space limit, 1 GiB sampled
process-tree RSS limit, 512 MiB private logical-size limit, 1 GiB single-file
limit, workspace free ≥5 GiB and separate temporary free ≥2 GiB. Both 200K
pilots also required workspace ≥6,039,797,760 bytes and temporary free
≥2,415,919,104 bytes before starting, and used a 120-second native checkpoint
deadline. These were sampled resource observations, not instantaneous peak
certification.

| Stage / 阶段 | Peak sampled RSS / 采样 RSS 峰值 (B) | Peak private logical / 私有逻辑峰值 (B) | Minimum workspace / 工作区剩余最小值 (B) | Minimum temp / 临时区剩余最小值 (B) |
| --- | ---: | ---: | ---: | ---: |
| Stage-one build | 773472256 | 8214479 | 6409498624 | 5224251392 |
| Independent small gate | 29831168 | 2481668 | 6406897664 | 5218885632 |
| CLI spill | 47198208 | 29144850 | 6377218048 | 5220343808 |
| CLI four-predicate heldout | 84475904 | 11826261 | 6365282304 | 5220110336 |
| Observer build | 248872960 | 5744953 | 6359367680 | 5224251392 |
| 200K mixed pilot | 69996544 | 117694482 | 6241353728 | 5203976192 |
| 200K single-predicate control | 75489280 | 116646901 | 6125367296 | 5206962176 |

Independent verification retained the seven actual evidence manifests (entry
counts and SHA-256):

| Outcome | Entries | SHA-256 |
| --- | ---: | --- |
| Stage-one build | 14 | `c1e3fd2c27c68da0a293abbb29c948901fb86afb2622c3b037f4df34f733bc47` |
| Independent small gate | 29 | `24ff259cc90449b0d829eb40135b07a973b87339dd794d996b4d476b1954225f` |
| CLI spill | 104 | `3a80d7713633946b2d3a4b2a64c2aea52774da1417e3ce56136677b40dd84a0c` |
| CLI heldout | 32 | `3ed66a56bf96abf0227ca77d400e591f78227f9b256c6b41f56ccee9bd52bcee` |
| Observer build | 11 | `fd7291c1f3535b4e12810cf1a6d0df8b26588d51ce4aceee0333af1b2e7b4920` |
| 200K mixed pilot | 87 | `c3e6411b3b65e15301d7cc562b2341472ec440ed7d68142c4600edc710f0b6a2` |
| 200K single-predicate control | 88 | `d20f51fc63ce7db64c6ffae58f309f02f5038e5188d5b2e149bd1e6ea2942540` |

Complete result report SHA-256: mixed pilot
`c7642409677d8f549157d7eb11a0aa530f89c7ccd1cff08984396eba6923baa2`;
single-predicate control
`74dcca976c4174fab45e16395ba5adb56bfc95a47945e21854d6f98833ec5567`.

## 中文摘要与下一步

候选只改变已有严格顺序证明失败且具备足够预算时的文件溢写排序，把原先通用的
变长记录改成内部 16 字节固定宽记录与受限双路归并。过小工作区仍走原通用路径，
不改变持久化快照/WAL 格式。局部重编与链接成功，并非全量引擎编译或真实安装验收。

实际正确性：40,001 条固定路径与 4,097 条受限回退路径均通过；固定归并首批输出时
取消，HEAD、原目录、旧版本读取未改变；回执、eager/disk 精确结果、备份及恢复均正确。
现有 CLI 单/混合谓词共有 8 次精确结果与 8 次拒绝对照通过；独立四谓词非空基线从
13,431 条到 56,738 条，48,695 条有效变化，两臂均精确核验且原数据不变。

20 万条混合谓词实际同机 ABBA 四臂，4 MiB 图预算、四次排序、结果全部精确匹配。
两对排序耗时下降 **71.29% / 78.44%**，原生检查点总耗时下降
**12.04% / 23.32%**，但回放耗时反而增加 **9.87% / 4.94%**，明确保留这部分不利结果。
表中资源峰值为采样值，未放宽原保护阈值，不宣称瞬时硬上限。

**最终结论为 HOLD：** 独立单谓词性能非回归准入未通过；完整托管源码 CI 未运行，候选
不合并、不发布、不重试，也未重复 220 万或 1000 万条试验。历史结果不因本轮改写。
混合路径的局部排序改善仍有证据，但不可宣称通用提速或生产负载、跨数据库比较、
整体查询延迟 P95/P99、吞吐、规模容量或 SLA 达标。
