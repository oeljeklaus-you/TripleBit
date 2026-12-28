# TripleBit documentation

**Build, query and operate local RDF knowledge graphs.**

[中文快速开始](#中文快速开始) · [Latest downloads](https://github.com/oeljeklaus-you/TripleBit/releases/latest) · [Project overview](../README.md)

TripleBit offers an embedded C++20 engine, CLI and optional trusted-loopback
HTTP service. Managed datasets support named graphs and atomic updates across
graphs; authoritative storage stays durable even when an eligible workload
uses memory-resident indexes. Start with the task you want to accomplish.
The guide's installation and quickstart pin the verified public v0.14.0
release (`4b7f88d`). Use a matching package and checksum; later source-only
capabilities and previews are marked in their own guides.

## Documentation map

| I want to… | Start with |
| --- | --- |
| Evaluate TripleBit in five minutes | [Synthetic supply-chain traceability](../examples/supply-chain/README.md) |
| Install and run a first query | [Quickstart](#quickstart) · [Runtime requirements](operations.md#linux-release-operations) |
| Model and query RDF data | [CLI reference](command-surface.md) · [SPARQL syntax](query-language.md) · [Interoperability scope](sparql-conformance.md) |
| Build an application | [HTTP/Python](http.md) · [Java SDK](../sdk/java/README.md) · [Node.js/TypeScript preview](../sdk/javascript/README.md) |
| Explore paths or retrieve evidence | [Graph exploration](graph-exploration.md) · [Text/vector/hybrid retrieval](retrieval.md) · [Scoped SHACL](shacl.md) |
| Operate a local database | [Operations](operations.md) · [Backup and restore](#verify-back-up-and-restore) · [Container preview](container.md) |
| Evaluate performance and architecture | [Performance](benchmarks.md) · [Architecture](architecture.md) · [Query engine](query-engine.md) · [Storage](storage.md) |
| Understand verified and future capabilities | [Evidence matrix](capability-evidence.md) · [Release history](../CHANGELOG.md) · [Roadmap](roadmap.md) |

## Quickstart

For just the stable CLI, try the [no-compiler and no-Python Linux quickstart](../README.md#quickstart) first. The following guide adds optional application integration and recovery.

### 1. Install

Choose a deployment path:

| Environment | Distribution |
| --- | --- |
| Linux x86-64 compatible with Ubuntu 24.04 build | Verified native CLI archive; optional independent Python wheel and Java SDK on the release page |
| macOS arm64 | [Published native archive and embedded wheel](macos-package.md#install-the-published-v0140-macos-arm64-package), qualified on macOS 26.7.3 / linker minimum 26.7; not Developer ID signed or notarized |
| Other environments | Build the exact tagged source with a C++20 compiler and documented dependencies; no wider binary/OS support claim |
| Linux opt-in memory traversal | Separate matching release preview including resident helper, disabled by default |
| Container evaluation | Build from source with a persistent volume, no publicly published ports |

Linux requires a compatible C++ runtime, OpenSSL libcrypto and PCRE2-8;
see [exact runtime details](operations.md#linux-release-operations).
Download these three files from
[v0.14.0](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0):
`TripleBit-0.14.0-linux-x86_64.tar.gz`,
`triplebit_http-0.14.0-py3-none-any.whl`, and `SHA256SUMS`.
From the download directory, run this block together; failed validation
stops extraction and installation.

```sh
test -f TripleBit-0.14.0-linux-x86_64.tar.gz &&
test -f triplebit_http-0.14.0-py3-none-any.whl &&
sha256sum --strict --ignore-missing -c SHA256SUMS &&
mkdir triplebit-0.14.0 &&
tar -xzf TripleBit-0.14.0-linux-x86_64.tar.gz -C triplebit-0.14.0 &&
python3 -m venv triplebit-0.14.0/.venv &&
triplebit-0.14.0/.venv/bin/python -m pip install --no-index --no-deps \
  ./triplebit_http-0.14.0-py3-none-any.whl &&
cd triplebit-0.14.0
```

Python 3.10+ is needed only for the Python client/service. The CLI alone
does not need Python. For Mac use the separately published
archive and its own checksum as documented above. If building the same tagged
source, use `make -j4 all test` and substitute `build/triplebit` for
`bin/triplebit` below. [Build and test dependencies](../CONTRIBUTING.md#build-and-test).

The separate [resident preview](operations.md#install-the-separate-linux-resident-preview)
accelerates eligible traversal workloads and falls back to ordinary storage.
It is not installed by the ordinary wheel or enabled by default.

### 2. Create a dataset and run SPARQL

Run from your extracted release directory. Pick a fresh database location.

```sh
demo_dir=$(mktemp -d)
db="$demo_dir/db"
bin/triplebit dataset-create "$db"
printf '%s\n' 'INSERT DATA {
  GRAPH <urn:places> { <urn:beijing> <urn:name> "北京"@zh }
}' | bin/triplebit dataset-update "$db" -
printf '%s\n' 'SELECT ?name WHERE {
  GRAPH <urn:places> { <urn:beijing> <urn:name> ?name }
}' | bin/triplebit dataset-query "$db" -
```

Expected result: `"北京"@zh`. TripleBit also supports a standalone single-graph
snapshot; use a managed dataset for named graphs and cross-graph transactions.

### 3. Connect an application

Start the local service in the same shell after creating the dataset.
The Linux example uses `.venv`; the Mac install guide uses `env`, so
substitute `env/bin/triplebit-serve` if following that guide.
The default endpoint listens on `127.0.0.1:7878` and is read-only.

```sh
.venv/bin/triplebit-serve "$db" --dataset --binary bin/triplebit
```

In another terminal, activate the same virtual environment to run Python:

```python
from triplebit_http import Client

db = Client("http://127.0.0.1:7878")
result = db.query("""
    SELECT ?name WHERE {
      GRAPH <urn:places> { <urn:beijing> <urn:name> ?name }
    }
""")
print(result.rows)
```

Java 17+ applications can download and verify the release JAR and POM and
install `org.triplebit:triplebit-client:0.14.0` into their Maven repository.

```java
import java.net.URI;
import org.triplebit.sdk.TripleBitClient;

public class Main {
    public static void main(String[] args) throws Exception {
        var client = new TripleBitClient(URI.create("http://127.0.0.1:7878"));
        var result = client.select("""
            SELECT ?name WHERE {
              GRAPH <urn:places> { <urn:beijing> <urn:name> ?name }
            }
            """);
        System.out.println(result);
    }
}
```

[Java integration](../sdk/java/README.md) · [Python/HTTP protocol](http.md) ·
[Node.js 24/TypeScript source SDK](../sdk/javascript/README.md).
The Node.js source SDK is not distributed through npm. The optional
[workbench and graph exploration](graph-exploration.md) run against the same
trusted-local service. Add `--allow-update` only when the local application
needs writes and follow the documented authorization/audit profile;
never expose the loopback service as an unprotected public endpoint.
For a macOS source deployment, use
`PYTHONPATH=python python3 -m triplebit_http.server "$db" --dataset --binary build/triplebit`
from the tagged source directory.

## Verify, back up and restore

Use the CLI from the extracted release directory. In the same shell as the
quickstart, after stopping the demo service, run:

```sh
bin/triplebit dataset-verify "$db"
bin/triplebit dataset-backup "$db" "$demo_dir/backup"
bin/triplebit dataset-backup-verify "$demo_dir/backup"
bin/triplebit dataset-restore "$demo_dir/backup" "$demo_dir/restored"
bin/triplebit dataset-verify "$demo_dir/restored"
```

Verify the restored catalog and application results before switching. Do
not overwrite an existing store or delete the original during an upgrade.
Use the [operator guide](operations.md) for checked-version operations,
checkpoint/vacuum, health, metrics, capacity and recovery.
Backups and restore do not imply automatic replication or failover.

## Architecture and performance

![TripleBit architecture](architecture.svg)

The storage engine uses compressed dictionaries and indexed triples.
Managed catalog publication and WAL keep data authoritative. Eligible
bounded disk execution and optional resident traversal enable different
memory and latency trade-offs.

The [benchmark collection](benchmarks.md) publishes data, commands, exact
result checks and measured limits, including same-host RDF engine
comparisons. A native traversal measurement is not HTTP throughput, a
source optimization is not a released feature, and a single graph
shape does not establish universal performance rankings.

## Deployment and support boundaries

- Supported capabilities are explicitly scoped in the [evidence matrix](capability-evidence.md).
- v0.14.0 is the pinned distribution. Post-release Node.js HTTPS graph
  creation, grouped HAVING EXISTS, restricted grouped SELECT EXISTS projection and ordering, conditional aggregate witnesses, one direct aliased GROUP BY witness,
  SHACL float/double and bounded timezone-required timestamp datatype validation, bounded leaf disjunction/conjunction/exclusive choice/negation and qualified cardinalities with bounded sibling exclusion, recorded-write execution timeout and checked disk cursor interior probes
  require a matching later source build.
- The HTTP service targets trusted-loopback use. Production multi-user
  shared authorization, external federation, cluster failover, and full
  SHACL/RDFS/OWL reasoning are not claimed.
- This source revision adopts [Apache License 2.0](../LICENSE) for the
  project’s own materials, with separate third-party terms in [NOTICE](../NOTICE).
  Previously published v0.14.0 tags and artifacts are unchanged.
- For a bug, provide a minimal RDF/query reproducer and the exact build
  revision in accordance with the [contribution guide](../CONTRIBUTING.md).
  For sensitive vulnerability reports, follow the [security policy](../SECURITY.md).

## 中文快速开始

TripleBit 是一个采用 C++20 的单机 RDF 图数据库，面向本机持久化知识图谱、
关系查询、溯源和证据检索。

| 任务 | 文档 |
| --- | --- |
| 五分钟体验 | [供应链溯源示例（虚构数据）](../examples/supply-chain/README.md) |
| 安装、建库、SPARQL 查询 | [上方完整快速开始](#quickstart) · [中文命令清单](command-surface.zh-CN.md) |
| SDK 与应用 | [HTTP/Python](http.md) · [Java SDK](../sdk/java/README.md) · [Node.js/TypeScript 源码预览](../sdk/javascript/README.md) |
| 数据质量与图探索 | [SHACL](shacl.md) · [邻域及最短路径](graph-exploration.md) · [检索证据](retrieval.md) |
| 运维、备份、恢复 | [运维手册](operations.md) · [容器源码预览](container.md) |
| 性能与架构 | [可复现实验](benchmarks.md) · [架构](architecture.md) · [能力验收](capability-evidence.md) |
| 项目发展 | [中文路线图](roadmap.zh-CN.md) · [版本日志](../CHANGELOG.md) |

如仅体验 CLI，请先运行[免编译、免 Python 的 Linux 正式版快速上手](../README.zh-CN.md#快速上手)。
上方示例固定使用正式发行的 v0.14.0。Linux x86-64 用户需核对
Ubuntu 24.04 构建版运行条件并校验下载制品；macOS arm64 可用
[独立公开归档及校验文件](macos-package.md#install-the-published-v0140-macos-arm64-package)
（实测 26.7.3，链接最低 26.7），不宣称 Intel、旧版 macOS 支持，未经 Developer ID 签名或公证。
`dataset-create` 建库，`dataset-update` 写入命名图，`dataset-query` 查询，
`dataset-verify` 做完整性校验。通过 Python/Java SDK 接入时启动本机
`triplebit-serve --dataset`，默认只读且监听 127.0.0.1:7878。

正式部署应保留版本固定、校验后的独立备份以及恢复验收流程。
驻留内存遍历是独立可选预览；源码功能和正式发布范围需区分。
当前不宣称通用生产多用户服务、分布式高可用或完整推理标准支持。
