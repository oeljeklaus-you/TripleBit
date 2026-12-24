# Supply-chain traceability / 供应链溯源

A five-minute local example using **synthetic** orders, shipment batches,
container states and invoice references. It needs Python 3 and a **current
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

这是一个五分钟可运行的**完全合成**供应链图数据库示例，需要 Python 3
与当前 main 源码构建的 CLI（包含 v0.13.0 发布后的 SHACL 双语提示能力）。
不需要启动服务，也不会读取、上传或修改真实业务数据。

- 从订单图、出运图跨图查询受延误影响的批次、订单、工厂和发货凭证。
  合计 140 件、2 张客户订单；同一订单在其他柜中的 40 件不重复计入。
- 删除发货凭证时，SHACL 返回中英文提示，连同本次事务其他图修改整体回滚。
- 正常修正柜状态后重新查询；独立备份、校验和恢复全部通过。

命令如上，程序会创建并清理自己的临时目录。这里展示的是业务关联查询和
数据完整性，不是性能测试、真实客户部署或对现有 ERP 的改动。
