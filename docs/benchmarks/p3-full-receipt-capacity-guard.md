# Full receipt capacity refusal

After authoritative replay, fence and reserve checks, a pinned catalog that is
already full refuses fresh recorded writes before parsing the request or
replaying graph data. Publication still checks capacity under the catalog lock.
This does not change the receipt limit, normal commit path or replay semantics.

The optional driver `triplebit_receipt_capacity_bench` builds against the
baseline or candidate core (copy the same driver and CMake target into the
baseline tree for reproduction).

```sh
cmake --build build --target triplebit_receipt_capacity_bench
baseline --setup fixture
baseline --bench fixture
candidate --bench-early fixture
candidate --bench-early fixture
baseline --bench fixture
```

A single shared Linux host used one immutable synthetic catalog: 1,024
actually committed zero-change receipts and one named graph with 16,384 triples.
Every offered fresh request contained 4,096 insertions (142,285 bytes).
Five warmups per arm were excluded; each arm had 40 measured refusals.

| Arm order | Baseline p50 / p95 ms | Candidate p50 / p95 ms |
|---|---:|---:|
| Baseline first | 318.101 / 679.853 | 0.228 / 28.627 |
| Candidate first | 242.186 / 567.656 | 0.310 / 11.279 |

All 160 timed attempts returned the same capacity error. In both candidate
arms every request stream remained unread; in both baseline arms none did.
Each arm checked unchanged catalog HEAD and receipt usage, absence of the fresh
ID and exact existing receipt replay without consuming its body.

The HTTP regression fills the real 1,024-entry receipt store and checks that
both valid and malformed fresh requests return 507, without recording them or
moving HEAD; previous-receipt replay and changed-body conflict remain intact.
This is saturation-refusal latency, not successful-write throughput, production
performance, or power-loss durability.

[Raw paired measurements and binary hashes](p3-full-receipt-capacity-guard.json).
