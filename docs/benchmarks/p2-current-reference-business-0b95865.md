# Current TripleBit vs pinned Oxigraph: fictional business-shaped warm serial reads

## Result and limitation

**Oxigraph 0.5.4 had lower p50 and p95 for all eight queries in both orders on this exact 158,625-triple fixture.** TripleBit was about 2.0–2.4× slower in median for selective point, multi-hop TRACE, named OPTIONAL, missing-key and BIND/SELECT EXISTS, while hot range and grouped aggregation were closer (1.09–1.17×). Several second-order p99 values favor TripleBit, but with only 100 observations per cell, tails are descriptive and not a repeatable advantage across both orders. The prior million-triple synthetic results are historical, not updated by this experiment. No universal graph database ranking, production throughput, concurrent read/write, cold storage or equivalent memory budget claim.

The predeclared million-triple fixture stopped **before any timed queries** when stock Oxigraph loading crossed the chosen sampled process-tree RSS operator guard (see below). The independent business fixture continued unchanged and completed with 3,200 timed +64 warm exact results; Jena 5.4.0 and independent SQLite/original model matched all eight results. The fixture does not include real customer or application data.

## Version and immutable inputs

- Exact native source `0b95865c0cde05df898c6035ef038b4acf13bc33`; native SHA-256 `bd8935ef2ef6497bb25b76026a5511f37d0a906a37300c839dfa7b723a10ab75`. Current Python HTTP implementation manifest (all files) in raw setup; no modified competitor. Stock Oxigraph 0.5.4 SHA-256 `439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2`. Local pinned Apache Jena 5.4.0 archive `290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84`, extracted scripts/JARs byte-verified; no Fuseki/current equivalent installed, so Jena is an untimed exact reference, not included in timing comparison. No dependency downloads.
- Fixed [manifest](../../tests/benchmark_current_reference_manifest.json) records all 15 query bytes/SHA-256, both data hashes, sample counts and guard values before execution; [driver](../../tests/benchmark_current_reference_business.py). Million source SHA-256 `567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`, 999,999 triples, exact historical generator. Business source SHA-256 `b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`, 158,625 triples, exact sorted independent export SHA-256 `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`, from [prior fictional qualification](p3-fictional-business-workload.md). Default graph 106,478, catalog 12,826, shipping 39,321; unused empty audit graph not timed/enumerated across NQ engines. Fixed order13, line49 point, seven-line 0/1/2-shipment mix, missing order4097, hot supplier1 lower day271. All result column order, lexical/datatype/language, row multiplicity and explicit ORDER results matched. Pre/post graph counts passed and source bytes, 12 TripleBit persistent files (including HEAD/graph ownership, excluding coordination locks) and 20 Oxigraph data/manifest files (excluding volatile logs/lock metadata) hash manifests unchanged.
- Same Linux host CPU affinity4–7, one serial caller, both live stock HTTP services, startup orders TB→Ox then Ox→TB; alternating execution order across repeats. Same POST query bytes and SPARQL JSON, new connection each call; measured to JSON decode, oracle verification after measured interval. Native managed disk TB graph workspace8 MiB, explicit process address cap512 MiB and allocator arenas2 from prior operational pilot; Oxigraph stock `serve-read-only` cache/thread settings, no comparable per-process virtual-address cap. One TB service worker. Therefore actual read-only service-path comparison, not equal cache budget or pure engine latency. /tmp tmpfs private fixtures; no page-cache eviction and no cold claim.
- Fixed 360 s per fixture, sampled per-engine tree RSS guard768 MiB, paired tree guard1 GiB, private disk1.25 GiB, minimum free2 GiB. Guard is a safety envelope and shared-memory pages can be counted more than once. Monitor samples at 0.2 s during timing; it can miss instantaneous peaks. Read-only synthetic services, no external traffic, no overlapping project builds/benchmarks. Source and query assets verified before timing; no retries/sample replacement.
- Planned 15 shapes ×2 engines ×2 orders ×100 = 6,000 measured and ×2 = 120 warm; actual business 8×2×2×100 = 3,200 timed, 8×2×2×2 = 64 warm. Earlier arithmetical verbal warmup estimate 240 double-counted; frozen manifest and actual driver always 2 warm/cell. 32 measured cells each exactly 100, 32 warm cells each exactly 2. Million 0 measured and 0 warm. All observations retained.

## Stopped preflight: million fixture

Both source generation/hash and native standalone build finished successfully (native build sampled tree peak 320,778,240 bytes). Stock Oxigraph loading reached sampled tree RSS **805,675,008 bytes**, exceeding the chosen 768 MiB (805,306,368-byte) setup guard by exactly 368,640 bytes (360 KiB). The harness terminated the process group and stopped that fixture (exit 1; no Jena load, preflight result checks or timed/warm query). No cap adjustment, retry, post-hoc exclusion or smaller alternative run. This is an operator guard crossing during setup, **not an Oxigraph OOM, failure to support one million triples, peak-memory measurement, or speed inference**. Existing [million-triple prior warm reference](p2-reference-three-arm-905bb4e.md) remains valid within its separate earlier configuration.

## Business fixture exact results: latency milliseconds

Nearest-rank p50/p95/p99, n=100 per shape per engine per order; warm excluded. Last column shows TB/Ox latency ratio; lower is better. Data are observed raw distributions, no significance claim.

| Startup order | Shape | Rows | TB p50/p95/p99 | Ox p50/p95/p99 | TB/Ox p50/p95/p99 |
|---|---|---:|---:|---:|---:|
| TB first | bind_exists | 7 | 3.817/10.055/11.218 | 1.781/3.609/5.319 | 2.14×/2.79×/2.11× |
| TB first | group_hot | 12 | 44.130/81.433/155.653 | 40.659/60.605/75.880 | 1.09×/1.34×/2.05× |
| TB first | optional | 9 | 4.684/8.519/9.902 | 2.171/5.007/6.172 | 2.16×/1.70×/1.60× |
| TB first | optional_missing | 0 | 2.484/4.889/13.447 | 1.250/3.953/4.843 | 1.99×/1.24×/2.78× |
| TB first | point | 1 | 2.534/5.956/6.938 | 1.193/3.894/5.136 | 2.12×/1.53×/1.35× |
| TB first | range_hot | 40 | 39.644/94.679/167.722 | 34.078/64.096/76.006 | 1.16×/1.48×/2.21× |
| TB first | select_exists | 7 | 3.585/7.838/11.652 | 1.570/4.146/5.056 | 2.28×/1.89×/2.30× |
| TB first | trace | 7 | 4.031/11.579/14.396 | 1.869/4.993/7.941 | 2.16×/2.32×/1.81× |
| Ox first | bind_exists | 7 | 3.739/9.883/20.133 | 1.699/4.495/7.596 | 2.20×/2.20×/2.65× |
| Ox first | group_hot | 12 | 45.874/77.937/96.109 | 39.276/67.597/100.678 | 1.17×/1.15×/0.95× |
| Ox first | optional | 9 | 4.726/11.718/17.145 | 2.186/6.439/8.183 | 2.16×/1.82×/2.10× |
| Ox first | optional_missing | 0 | 2.724/8.342/11.126 | 1.149/6.004/11.377 | 2.37×/1.39×/0.98× |
| Ox first | point | 1 | 2.609/7.287/8.979 | 1.225/3.999/5.833 | 2.13×/1.82×/1.54× |
| Ox first | range_hot | 40 | 40.518/68.472/83.284 | 36.647/67.958/125.669 | 1.11×/1.01×/0.66× |
| Ox first | select_exists | 7 | 3.761/14.237/26.205 | 1.663/5.218/8.642 | 2.26×/2.73×/3.03× |
| Ox first | trace | 7 | 4.804/12.720/17.413 | 2.125/5.252/9.875 | 2.26×/2.42×/1.76× |

## Sampled resources and interpretation

| Startup order | TB process-tree peak RSS bytes | Ox process-tree peak RSS bytes | Paired sampled peak RSS bytes | Private disk peak bytes | Free minimum bytes |
|---|---:|---:|---:|---:|---:|
| TB first | 40,964,096 | 29,204,480 | 70,164,480 | 318,730,191 | 5,054,443,520 |
| Ox first | 32,018,432 | 29,044,736 | 61,063,168 | 318,730,191 | 5,054,443,520 |

Business Oxigraph loader sampled peak tree RSS 132,624,384 bytes; Jena oracle loader 321,376,256 bytes; no resource guard crossed in this fixture. Per-service sampled tree RSS is not native-only storage memory and cannot establish equal memory/cache costs. TB managed HTTP runs Python service plus native worker; Ox runs a stock Rust service. The second order had range p99 83.284 vs125.669 ms, group96.109 vs100.678 and missing11.126 vs11.377, favoring TB; these did not repeat in first order and do not overcome the consistent p50/p95 disadvantage. Hot range P95 94.679 vs64.096 and68.472 vs67.958, group81.433 vs60.605 and77.937 vs67.597; close median, not consistent outperformance. This is valuable actionable evidence that selective service latency remains weaker in this business-shaped deployment profile; do not generalize earlier synthetic broad numeric/group strength to these new multi-pattern query shapes.

No production edits or optimization selected from this benchmark. Next meaningful validation remains representative real deployment and workload (with exact correctness and service limits), not speculative microbenchmark tuning.

## Raw evidence

All original synthetic raw logs retained in original work environment. Published JSONL equals original bytes; aggregate text logs replace **only** absolute checkout and temporary fixture path prefixes with generic placeholders, preserving actual errors and measurements. No credentials were found. Deterministic gzip contains all samples and both data/physical manifests; raw/published checksums below.

| Artifact | Original bytes | Original SHA-256 | Published uncompressed bytes | Published uncompressed SHA-256 | gzip bytes | gzip SHA-256 |
|---|---:|---|---:|---|---:|---|
| [p2-current-reference-business-0b95865-million.jsonl.gz](p2-current-reference-business-0b95865-million.jsonl.gz) | 13215 | `df7ac6bd8e15ee0e1a28501b4d09745609da9d24cf826c10b22c7947354a3cdf` | 13215 | `df7ac6bd8e15ee0e1a28501b4d09745609da9d24cf826c10b22c7947354a3cdf` | 6776 | `b0295595eabbf95d86a2756f4b9373894104dc1d8f65f448395dfad408396aad` |
| [p2-current-reference-business-0b95865-business.jsonl.gz](p2-current-reference-business-0b95865-business.jsonl.gz) | 817262 | `b60b3ca1dfa656370a4b54fa1f914a5c2ace2bff0c6ca666246b6244865639df` | 817262 | `b60b3ca1dfa656370a4b54fa1f914a5c2ace2bff0c6ca666246b6244865639df` | 40489 | `15e62d29d96e014f7b14ef6f52e58448a1d575fee19b070f9a95a44de7c79ee1` |
| [p2-current-reference-business-0b95865-logs.txt.gz](p2-current-reference-business-0b95865-logs.txt.gz) | 118870 | `5572efd6c2f5ccaf9040b352d968de39794b9de6a4646fa2f0bd9d0d506c6bc7` | 118623 | `45b175f42587e7676cc876f5938086dba32681c85d8265b46e3b723f2f3560ec` | 1818 | `e704588fb78876ae3fdc68a09c57024c41830c9a13c9cb30abc74e314240c61c` |

To reproduce, use the exact native/source and locally verified reference artifacts; independent fresh paths for each fixture. Fixed order million then business; stop a fixture on any unexpected failure without retiming or adjusting caps.

```sh
taskset -c 4-7 env PYTHONPATH=python:tests python3 tests/benchmark_current_reference_business.py TB OX JENA_BIN --fixture million --scratch /tmp --output MILLION.jsonl --logs MILLION_LOGS
taskset -c 4-7 env PYTHONPATH=python:tests python3 tests/benchmark_current_reference_business.py TB OX JENA_BIN --fixture business --scratch /tmp --output BUSINESS.jsonl --logs BUSINESS_LOGS
```
