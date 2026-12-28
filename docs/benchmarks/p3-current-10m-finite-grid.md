# Current-runtime 10M finite-grid qualification / 最新运行时千万级有限网格验收

## Scope / 范围

On 2026-12-28, one bounded local Linux x86-64 synthetic trial passed in
333 seconds wall time (10:17:02–10:22:35 UTC+08:00). The native binary
was extracted from the independently verified CI artifact for
`eedd69ccec58272a181658563aa405e7375c19b7`, artifact 17970302884,
ZIP SHA-256
`6fb77e05cb53fecb6ad12a3b0a243da997b85c9c0f5f3049f95f78939d6ac8c5`,
binary SHA-256
`c760ff1fa7463d8b2e9c6c8f037e9ab1a7b97ed2b4af917ddbc178eb417c0214`.
The HTTP server imported Python source from checkout
`4590580368d0ab4e4a802faa58f2a0f4d47ed4e7` (tree
`842e2a92b0e684812cc04d77972435608b2c6db3`).
The difference between the two commits is documentation only; the
native, include, Python, Makefile and CMake inputs were identical.
This is a packaged native CLI plus exact source HTTP qualification,
not a newly installed wheel qualification or a formal release.

2026-12-28 实际执行一次独立合成数据验收，使用上述 CI 原生二进制
与相同运行时代码的 Python HTTP 服务。不是新发行版、真实客户数据、
多节点或生产承诺；本次没有重新安装并测试 wheel。

The [original pilot](p3-sustained-grid-pilot.md) was adapted using
the [exact trial patch](p3-current-10m-finite-grid.patch); applying it
to the original harness at the pinned checkout reproduces script
SHA-256 `ce492dad5be177a01c47b0da5c270ac5199739e26371f9809ff8ef39df69ee1a`.
Distinct from the original sorted-export profile, this variant verifies
all pairs with a finite-grid membership bitset and two exact witnesses;
it releases only its own verified generated input and raw export
files. No existing catalog, external input or application data was used.
A separate 10K smoke passed first, with four writes and one checkpoint.

## Exact results / 正确性结果

| Metric | Observed |
|---|---:|
| Generated default-graph triples | 10,000,000 / 630,000,000 B |
| Initial and terminal complete RDF | 10,000,002 rows / 630,000,153 B each |
| Recorded committed writes / distinct receipts | 120 / 120 |
| Measured mixed read HTTP requests (including metadata) | 5,388 |
| Expected stale-version 409 included above | 9 |
| Successful version-pinned small named-graph GETs | 1,067 |
| Reader cycles | 1076 / 1079 / 1078 / 1079 |
| Distinct witnessed epochs | 118 |
| Mixed phase elapsed | 120.848 s |
| LOAD / initial checkpoint command spans | 39.379 s / 49.697 s |
| Mixed checkpoints (two graphs, after writes 30/60/90/120) | 2.370 / 2.450 / 2.189 / 1.803 s |
| Intersecting measured read intervals per checkpoint | 108 / 107 / 97 / 81 |
| Native CLI invocations / failed | 19 / 0 |
| Explicit original-ID replay / stale different-ID attempt | exact / refused, HEAD unchanged |
| Unexpected mismatch, transport error, guard stop | none observed |

Both initial and terminal full native dataset verification exited zero.
An independent exact membership oracle rejected unexpected, duplicate or
missing grid pairs and checked the two graph-local witnesses. The raw
export digests matched the independent expected canonical digests in
this run (the membership check did not require a particular row order):

- Input SHA-256: `ca33cebfc4ee5e7b01cdb6e7d0a5ec9af964365f77e2b7e95f8d40cbb534098e`
- Initial raw RDF: `e3c452657bb9f6b6b61479971380d47b0563f5fc9a5867f595e2f889c946b2c4`
- Terminal raw RDF: `fffdd031198181cbf530fdc3b6b716554a00b19dcb4778a6121b52f091dc0f50`

前后全量精确数据校验、两图检查点、120 个独立写入凭证、原 ID
重放以及旧版本拒绝均通过，未观察到意外错误。服务正常退出，
本次独有临时合成目录已清理。9 次预期 409 不是成功查询。

## Measured latency / 实测延迟

Loopback closed-loop readers, one paced writer at a one-second target.
Milliseconds; P99 omitted where fewer than 100 samples. The point shape
combines positive and negative fixed endpoints; these are not separate
percentiles. Checkpoint intersections are not a causal latency analysis.

| Shape | n | P50 | P95 | P99 | Max |
|---|---:|---:|---:|---:|---:|
| Point ASK | 1079 | 4.16 | 13.64 | 40.45 | 273.90 |
| Adjacency 1000 | 1079 | 5.48 | 15.11 | 24.75 | 75.02 |
| Atomic two-graph witness | 1078 | 4.29 | 13.28 | 25.56 | 66.90 |
| Catalog metadata | 1076 | 10.34 | 25.03 | 51.13 | 226.85 |
| Successful pinned named GET | 1067 | 10.46 | 24.78 | 44.13 | 282.35 |
| Recorded write | 120 | 36.84 | 74.24 | 106.73 | 139.22 |
| Receipt readback | 120 | 2.36 | 6.51 | 17.47 | 26.04 |
| Expected stale pinned GET | 9 | 11.50 | 29.51 | — | 29.51 |
| Checkpoint commands | 4 | 2189.03 | 2450.13 | — | 2450.13 |

Observed paced offered workload: 44.58 measured read HTTP requests/s
(includes metadata and expected 409) and 0.993 committed writes/s.
These are not saturation throughput or a same-host before/after
improvement. The 2-minute mixed run does not establish long-duration
P95/P99, performance SLA, or full production capacity.

限速写入、闭环并发读实测上述分位数，不是最大吞吐、同机前后优化比例
或生产 SLA；持续时间约两分钟，长时间混合负载仍需单独验收。

## Guarded resources / 资源与限制

Client CPU affinity 0–3; native/service affinity 4–8, Linux glibc 2.41.
Setup/ordinary CLI address-space limits 4/1 GiB, live per-service 512
MiB, sampled setup/live child-tree RSS limits 4/1 GiB; private fixture
logical-file cap 3 GiB, workspace free floor 5 GiB throughout,
temporary backing floor 2 GiB, per-child file size limit 768 MiB,
128 MiB reservation for each full export. Initial checkpoint timeout
120 seconds, mixed checkpoint timeout 45 seconds, overall guard 900
seconds. No limits were increased to obtain a pass.

| Sampled observation | Bytes |
|---|---:|
| Peak setup child-tree RSS | 1,815,674,880 |
| Peak mixed child-tree RSS | 106,516,480 |
| Peak private logical disk | 1,975,631,209 |
| Minimum workspace free | 17,183,936,512 |
| Minimum temporary backing free | 3,806,691,328 |

1,476 resource samples, 142 estimated missed sampling slots,
maximum observed gap 5.897 seconds; these observations cannot bound
instantaneous or unobserved peaks. No guard fired. The test retained
no fixture after cleanup, so this is not persistent capacity or
disk reclamation proof. The summary is a selected unmodified JSON
projection of observations, not the full sample trace.

- [Selected raw summary](p3-current-10m-finite-grid-summary.json)
  SHA-256 `fa538e852d44081dff72f2b18e16a43195f0cd3d94d90cd000804bb32a69fb83`
- Full local JSONL trace SHA-256:
  `651169338d555da8db423208174a4ecff1e15098075049c815d2710c096f8b63`

资源采样存在空隙，不能保证瞬时峰值。真实授权业务数据、
更长持续运行、最新 macOS 独立安装验收、来源与许可证审查仍为
单机商用验收的独立门槛。
