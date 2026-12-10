# Resident local pilot on fictional assembly data

This is a reusable smoke test, not a customer deployment. It creates a new
temporary catalog, uses loopback HTTP and does not accept a catalog path.
The two-dimensional test vector is synthetic; the test calls no model.

| Question | Verified behavior |
| --- | --- |
| How does the fictional drive depend on its bearing? | The workbench opens the named assembly graph and displays the two-edge drive → module → bearing path. A direct edge in the default graph does not leak into that answer. The response header marks the accelerated query `memory`; its ordered edges match disk. |
| What does the packing manual say, and where? | The Python client retrieves a passage from the registered manual graph, checks document IRI, revision, representation and Unicode span, and follows a named evidence edge to the same bearing. The passage is “Pack dry.” in r1. An unregistered graph is rejected. This is a lexical evidence query on the ordinary read path, not memory-accelerated ranking or an LLM answer. |
| What happens when the graph and manual change? | One committed WAL update makes the dependency direct and changes the manual to r2. The old workbench version is rejected and its results cleared; rerunning shows one hop. The old evidence sidecars return `stale_evidence`, rather than silently answering from r1. |
| Is the new state still available after stopping the helper? | With both indexes rebuilt from the current version and resident traversal disabled, the new one-hop result matches exactly and the client returns “Seal dry.” from r2. The catalog verifies after the test. |

The supported workbench form uses one selected predicate. For named
multi-predicate API coverage and performance boundaries, see the
[M3 measurements](benchmarks/m3-resident-shapes.md). Passing this smoke
test does not establish a production capacity or a quality threshold
for model-generated answers.

## Reproduce

Build the CLI and optional helper from the same source checkout. Use a
test environment with Playwright for Python and an installed Chromium
(or install Playwright's Chromium and omit the flag):

```sh
make -j4 -f Makefile -f experiments/memory/Makefile build/triplebit build/memory_worker
PYTHONPATH=python python3 experiments/memory/local_pilot.py \
  build/triplebit build/memory_worker --chromium "$(command -v google-chrome)"
```

The final `PASS` line confirms the real browser and typed evidence client
completed the same fixture including both deliberate stale errors.
Linux CI runs it against the candidate's installed CLI, helper and Python
package. For source installation, disable and recovery steps, see
[operations](operations.md#optional-resident-helper-from-current-source-unreleased).

简体中文：仅用合成装配数据。工作台验证两跳变一跳、旧结果清空；证据查询从原文引用
r1，旧索引拒答，重建后引用 r2。停用内存助手后仍能读到最新内容。不调用模型，不连接
真实业务库，也不代表面向客户上线。
