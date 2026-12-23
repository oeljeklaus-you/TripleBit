# TripleBit user guide

[中文快速开始](#中文快速开始) · [Latest release](https://github.com/oeljeklaus-you/TripleBit/releases/latest)

TripleBit is a single-node RDF database with a C++20 engine, CLI and optional
loopback SPARQL service. A standalone snapshot holds one graph. A managed
dataset provides a default graph, named graphs and atomic commits across them.
Version 0.7.0 introduced an [optional Linux resident preview](operations.md#install-the-separate-linux-resident-preview)
and [bounded batch RDF upload](http.md#bounded-multipart-graph-store-post).
Version 0.8.0 adds [verifiable restore receipts](operations.md#verify-the-restored-catalog-from-its-receipt)
and a [local-only Node.js source preview](../sdk/javascript/README.md).
Version 0.9.0 adds [version-guarded raw graph edits and commit receipts](operations.md#concurrent-managed-graph-edits).
Version 0.10.0 adds optional [fixed-version loopback SELECT/ASK](http.md#fixed-version-managed-reads) for a verified local restored catalog.
Version 0.11.0 exposes [ranked Java evidence](../sdk/java/README.md#read-ranked-evidence) through the existing opt-in local endpoint.
Version 0.12.0 adds [bounded SHACL paths](shacl.md) and expands the
[local-only Node.js source SDK](../sdk/javascript/README.md) with types,
source-backed evidence, graph listing and version-pinned traversal.
Version 0.13.0 adds version-pinned shortest paths to Python and Java,
expands bounded SHACL paths and optimizes particular managed disk reads.
The Node.js SDK remains a source preview, not a package on npm.
The installation below is pinned to the published 0.13.0 assets; later
main-branch features may require a source build.
The [offline batch tools](../experiments/offline_batch/README.md) are a separate,
unpackaged source preview, not continuous replication.
The [local credentials](http.md#graph-export-only-credentials) introduced
in v0.6.0 remain opt-in and do not grant shared access.

## Install

On Ubuntu 24.04 x86-64, download the Linux archive, Python wheel and
`SHA256SUMS` from [v0.13.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.13.0) into one directory. Install PCRE2 and OpenSSL runtime libraries as
described in the [operator guide](operations.md#install-and-start).

```sh
test -f TripleBit-0.13.0-linux-x86_64.tar.gz
test -f triplebit_http-0.13.0-py3-none-any.whl
sha256sum --strict --ignore-missing -c SHA256SUMS
mkdir triplebit-0.13.0
tar -xzf TripleBit-0.13.0-linux-x86_64.tar.gz -C triplebit-0.13.0
cd triplebit-0.13.0
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps triplebit_http-0.13.0-py3-none-any.whl
```

For macOS, use a C++20 compiler, GNU Make and PCRE2. Clone or download the
`v0.13.0` source, run `make -j4 all test` and use `build/triplebit` in the
examples. Run the service from that checkout with
`PYTHONPATH=python python3 -m triplebit_http.server`. [Build dependencies and tests](../CONTRIBUTING.md#build-and-test)

To try the in-memory shortest-path worker, choose the separate Linux x86-64
[preview archive](operations.md#install-the-separate-linux-resident-preview).
Enable it explicitly; the ordinary archive and standalone SDK do not
install the worker. On macOS, use the same tagged source.

## Query a managed dataset

Run from the extracted Linux directory. Use a new `demo-db` directory.

```sh
bin/triplebit dataset-create demo-db
printf '%s\n' 'INSERT DATA { GRAPH <urn:places> { <urn:beijing> <urn:name> "北京"@zh } }' |
  bin/triplebit dataset-update demo-db -

printf '%s\n' 'SELECT ?name WHERE { GRAPH <urn:places> { <urn:beijing> <urn:name> ?name } }' |
  bin/triplebit dataset-query demo-db -
```

The result is `"北京"@zh`. To connect an SDK, start the listener in another
terminal. Add `--allow-update` only when the trusted local application needs
writes.

```sh
.venv/bin/triplebit-serve demo-db --dataset --binary bin/triplebit
```

```python
from triplebit_http import Client

db = Client("http://127.0.0.1:7878")
table = db.query("SELECT ?name WHERE { GRAPH <urn:places> { <urn:beijing> <urn:name> ?name } }")
print(table.rows)
```

Java 17+ projects use `org.triplebit:triplebit-client:0.13.0`. Install the
release JAR and POM into your Maven repository and instantiate
`new TripleBitClient(URI.create("http://127.0.0.1:7878"))`. Use `select` for
typed results, `ask` for boolean queries and `update` to submit SPARQL Update
to a writable listener. [Java installation and example](../sdk/java/README.md)

## Verify, back up and restore

```sh
bin/triplebit dataset-verify demo-db
bin/triplebit dataset-backup demo-db demo-backup
bin/triplebit dataset-backup-verify demo-backup
bin/triplebit dataset-restore demo-backup demo-restored
bin/triplebit dataset-verify demo-restored
```

Use new backup and restore directories. For an upgrade from v0.4.0, follow
the rehearsal and retain the original store until the new deployment has
passed verification and application checks. [Upgrade and recovery guide](operations.md)

## Reference

| Topic | Guide |
| --- | --- |
| SPARQL syntax and result semantics | [Query language](query-language.md) |
| Single-node container preview | [Build and restore from source](container.md) |
| CLI flags and examples | [Command inventory](command-surface.md) |
| HTTP, Python SDK and service errors | [HTTP protocol](http.md) |
| Graph exploration and workbench | [Graph exploration](graph-exploration.md) |
| Validation and evidence retrieval | [SHACL](shacl.md) · [Retrieval](retrieval.md) |
| Architecture and storage | [Architecture](architecture.md) · [Snapshot format](snapshot-format.md) |
| Verified scope and planned work | [v0.3 acceptance](v0.3-acceptance.md) · [Roadmap](roadmap.md) |

## 中文快速开始

TripleBit v0.13.0 面向单机 RDF 数据库场景。Ubuntu 24.04 x86-64 用户下载并校验
CLI 压缩包和 Python wheel。macOS 用户从 `v0.13.0` 源码构建。托管数据集支持默认图、
命名图和跨图原子更新。[最新发布下载](https://github.com/oeljeklaus-you/TripleBit/releases/latest)

1. 用 `dataset-create` 新建托管库。
2. 用 `dataset-update` 写入 SPARQL Update，再用 `dataset-query` 查询。
3. 需要 SDK 时启动 `triplebit-serve --dataset`，默认监听 `127.0.0.1:7878`。Python
   使用 `triplebit_http.Client`，Java 17+ 使用 `TripleBitClient`。
4. 使用 `dataset-verify` 检查数据。升级前做已校验的备份，恢复到新目录并核对查询后再切换。

Linux x86-64 提供[独立内存预览包](operations.md#install-the-separate-linux-resident-preview)，默认关闭。macOS 可用同版本源码构建。

本版的按图批量增删支持[本地版本校验和提交回执](operations.md#concurrent-managed-graph-edits)。
[离线批次实验](../experiments/offline_batch/README.md)仅随源码提供，不支持自动同步。

v0.12.0 加入受限的 SHACL 顺序、备选及重复路径，并扩展 Node.js 只读源码 SDK。
新增路径可用于指定图校验及失败回滚，不是对完整 SHACL 的支持。
v0.13.0 增加 Python 和 Java 的指定版本最短路径，并扩展有边界的 SHACL；HTTP 服务仍面向可信本地环境。
[中文命令清单](command-surface.zh-CN.md) · [中文路线图](roadmap.zh-CN.md) · [单机验收范围](v0.3-acceptance.md#验收结论)
