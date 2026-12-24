# Supply-chain traceability / 供应链溯源

A five-minute local example using **synthetic** orders, shipment batches,
container states and invoice references. It needs Python 3.9+ and a **current
main-branch CLI** (the explicit SHACL messages are newer than v0.13.0).
No server, credentials, network, external packages or business data is used.

## Run

From the repository root, after building from current source:

```sh
make -j4 all
python3 examples/supply-chain/demo.py build/triplebit
```

For a CMake build, pass its `triplebit` binary instead. The script constructs
a fresh disposable dataset and automatically removes only its own temporary
directory.

## No compiler: published v0.13.0 query-only walkthrough

If you have Linux x86-64 with a runtime compatible with the Ubuntu 24.04
build and Python 3.9+, try the pinned published CLI without building. See
[release runtime requirements](../../docs/operations.md#linux-release-operations):
glibc 2.39 or later alone is not enough; the matching C++ runtime,
OpenSSL libcrypto and PCRE2-8 are also required. The commands use curl,
sha256sum and tar. From the repository root:

```sh
work=$(mktemp -d) &&
archive=TripleBit-0.13.0-linux-x86_64.tar.gz &&
curl -fL "https://github.com/oeljeklaus-you/TripleBit/releases/download/v0.13.0/$archive" -o "$work/$archive" &&
(cd "$work" && printf '%s  %s\n' 'cbc7023e883431e90c926d22ff35f2a31b850005882d5991cf5b975547aa20b1' "$archive" | sha256sum -c -) &&
tar -xzf "$work/$archive" -C "$work" &&
python3 examples/supply-chain/demo.py "$work/bin/triplebit" --query-only
```

Run the block together: a failed download or checksum stops extraction
and execution even in a shell without `set -e`. A successful trace prints:

```text
Delayed-container impact: 140 loaded pieces, 2 customer orders
  PO-1001 | Factory-A | batch1 | 60 | CI-001
  PO-1002 | Factory-B | batch2 | 80 | CI-002
Read-only trace verified: catalog version unchanged after seed
```

The checksum matches the published v0.13.0
[SHA256SUMS](https://github.com/oeljeklaus-you/TripleBit/releases/download/v0.13.0/SHA256SUMS).
The verified archive manifest identifies source revision
`81879f045b1be8be6e19e3afdcdc39c49adda829`. It was actually run with the
same synthetic data: the trace gives 140 loaded pieces across two orders,
the catalog is unchanged by the queries after seeding, and the dataset
verifies. Only the disposable seed is written; this mode creates no
SHACL rules, makes no business-state corrections and does not exercise
the newer dual-language guard or backup demo. Source-built current main
is required for the full demonstration. You can remove the downloaded
temporary directory when finished.

## What it proves

1. The two named graphs model customer order lines and actual shipment
   batches independently. Cross-graph SPARQL joins connect a delayed
   container to the affected batches, order numbers, factories and source
   invoice identifiers. The answer is **140 loaded pieces across two POs**.
   The other 40 pieces of PO-1001 are on a different container and are not
   counted. These are loaded quantities, not the original order quantities
   or claims about delivery to the customer.
2. A separately stored SHACL rule requires an evidence IRI per batch.
   Deleting the source and staging an unrelated order annotation in one
   guarded CLI transaction produces explicit English and Chinese errors.
   The rejected transaction must leave the catalogue version and every RDF
   statement unchanged.
3. After recording a valid change of container status, no delayed batch
   matches the query. A separate-target verified backup and restore must
   reproduce all RDF terms and query results.

Expected output:

```text
Delayed-container impact: 140 loaded pieces, 2 customer orders
  PO-1001 | Factory-A | batch1 | 60 | CI-001
  PO-1002 | Factory-B | batch2 | 80 | CI-002
Rejected evidence deletion (both graphs unchanged): "Shipment evidence is required"@en / "必须提供发货凭证"@zh
Status corrected: no delayed-container rows remain
Backup and separate restore verified: exact RDF and query results
```

The [demo source](demo.py) holds every synthetic triple, query and mutation,
with exact result, rollback and restore checks. It is a reproducible
functional example, not a performance benchmark, a real-company pilot or a
replacement for an ERP system. The guard is explicitly enabled on those CLI
transactions only. Neither CI references nor container status are fetched
from external systems or inferred.

## 中文

这是一个五分钟可运行的**完全合成**供应链图数据库示例，需要 Python 3.9+
与当前 main 源码构建的 CLI（包含 v0.13.0 发布后的 SHACL 双语提示能力）。
不需要启动服务，也不会读取、上传或修改真实业务数据。

- 从订单图、出运图跨图查询受延误影响的批次、订单、工厂和发货凭证。
  合计 140 件、2 张客户订单；同一订单在其他柜中的 40 件不重复计入。
- 删除发货凭证时，SHACL 返回中英文提示，连同本次事务其他图修改整体回滚。
- 正常修正柜状态后重新查询；独立备份、校验和恢复全部通过。

符合 Ubuntu 24.04 构建版[运行时依赖](../../docs/operations.md#linux-release-operations)的
Linux x86-64 环境也可按上面的 v0.13.0 固定版本步骤下载并核验，无需编译。
请整段执行，下载或校验失败时不会解压或运行。
`--query-only` 模式仅写入合成初始图后执行只读关联查询，已用真实发布二进制验证 140 件、2 单及版本不变。
命令如上，程序会创建并清理自己的临时目录。这里展示的是业务关联查询和
数据完整性，不是性能测试、真实客户部署或对现有 ERP 的改动。
