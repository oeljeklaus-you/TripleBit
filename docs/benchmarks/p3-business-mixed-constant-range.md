# Incremental constant-range mixed workload: fixed B-C-C-B qualification

## Outcome

All four independent runs passed every exact semantic, receipt, stale/replay and full-export gate: 4,800 measured reads and 480 accepted fenced transactions, 40 additional control reads. No retries, rejected samples, data mismatch or resource violation. **No reproducible mixed-workload speedup.** The first candidate run was substantially slower across all query categories and writes; the second candidate run had essentially identical total mixed elapsed time to the second baseline with improved range P95 but a worse median. Do not generalize the earlier [serial constant-range ABBA](p3-business-constant-range-candidate.md) gains to this concurrent business workload, and do not discard the adverse first candidate arm. No product change is proposed here.

## Design and exact evidence

- Current synthetic workload harness and identical HTTP service on both arms: `ae2c951a2411f97e9e790bbb8f7baf0d2c0256d9`. Baseline native `6848ed3` calendar + named OPTIONAL, binary SHA-256 `750bc04803380e93d9bc016c6f0f292a1f5c4fe50c6d5d77392626fe82f475da`. Candidate native SHA-256 `d51c6cb9e5853ad9172b8e0bbdfee95891f58eaf059dcae0c17b86ed1ff5c750`. Native source diff is solely `src/query/algebra.cpp` constant-window precheck (+79/-1). Both use the newer graceful-SIGTERM HTTP service, unlike the earlier standalone serial pair. No concurrent unrelated benchmark/build workload.
- Four fresh logical-identical private fixtures in order B1,C1,C2,B2; same generator and query/update schedule. 4,096 fictional orders / 16,381 lines / 128 suppliers, 158,625 initial triples. Each arm: four clients ×300 reads (480 TRACE, 240 shipping OPTIONAL, 180 range, 180 group, 120 audit), one writer ×120 exact four-triple fenced commits. Recorded request IDs deliberately identical across disjoint private fixtures; no state reused across arms. Same synthetic update-body hashes, same exact query bytes/anchors across all four runs. Every non-audit result signature matched across arms; audit each request separately matched its observed contiguous prefix of accepted writes. Query results/receipts validated by independent SQLite/RDF model, not candidate agreement alone.
- Canonical generator source SHA-256 `b95b95e8b5687328b52a29921d57f2e121bd9fb2292917df2fc8188688c72f3d`; schedule `a2834a0518ac3f5a24e6b2bf8e8a3a79aa5c40017e90cc3130023c64155426fb`; sorted initial `f1d29bec0564d0bbbbfb511511f6304f3730bed2864da04bdc5bc187edca9855`; sorted final `f185e7319b1385974707d21fc7ac0fd6b96a9fe9d1c3f7e21df1f459be5d9bfe` (159,105 triples, 120 receipts, default 106,598, catalog 12,826, shipping 39,321, audit 360). All four receipt chains exactly linked and all deliberate stale writes returned 409 with no receipt; exact first-ID replay reused original receipt and changed body returned 409. Synthetic source immutable; catalog HEAD expected to change only for accepted writes. All independent fixtures removed after exact final validation.
- Linux/glibc, operator `MALLOC_ARENA_MAX=2`, client CPUs 0–3, server CPUs 4–7, five HTTP workers/queue two, graph 8 MiB, CLI capped 128 MiB, server/native per-process address space 512 MiB, aggregate sampled RSS 512 MiB guard, private disk 1.25 GiB, minimum 2 GiB free, 240 s per arm. Whole schedule completed in about 99 s. Sampled RSS double-counts shared resident pages and misses instantaneous peaks; address limit per process not hard whole-service limit.
- Timing is loopback HTTP wire duration (including protocol/server serialization) after prewrite smoke; no user data, production network, TLS, production throughput or external competitor claim. Workload concurrency fixed but read/write overlap and audit prefix distribution vary by scheduling; comparisons are descriptive, not phase-controlled causal estimates. See original [fictional workload](p3-fictional-business-workload.md) and [OPTIONAL qualification](p3-business-named-optional-diagnostic.md) for historical scope.

## Full-arm timing

All latency cells p50/p95/p99 nearest-rank in milliseconds; measured reads only. Compare B1→C1 and B2→C2; retain actual B-C-C-B run order.

| Shape | B1 | C1 | C2 | B2 |
|---|---:|---:|---:|---:|
| ALL | 17.504/112.918/142.475 | 36.103/194.494/357.837 | 18.750/96.495/126.095 | 17.529/114.204/140.484 |
| trace | 15.181/26.149/33.819 | 28.088/101.886/192.601 | 15.854/34.374/64.890 | 15.153/37.017/56.076 |
| shipping | 14.585/28.035/46.988 | 27.369/84.452/149.171 | 16.276/35.982/56.381 | 15.255/31.907/49.949 |
| range | 27.920/133.202/192.554 | 74.861/261.161/470.664 | 32.205/112.393/135.000 | 30.077/131.851/155.031 |
| group | 39.552/131.283/163.626 | 87.982/339.139/506.809 | 36.723/125.680/196.243 | 36.111/136.811/177.200 |
| audit | 19.339/36.313/54.139 | 37.154/113.449/168.771 | 19.665/37.751/46.634 | 17.748/39.934/52.498 |
| Write POST | 40.187/68.476/72.221 | 104.291/330.779/466.732 | 40.408/77.239/127.846 | 32.894/51.925/70.856 |
| Receipt GET | 6.279/18.817/39.768 | 15.860/55.418/100.692 | 6.965/19.086/27.847 | 5.077/15.997/29.324 |

| Resource / elapsed | B1 | C1 | C2 | B2 |
|---|---:|---:|---:|---:|
| Mixed elapsed seconds | 9.677 | 19.455 | 9.640 | 9.635 |
| Full arm elapsed seconds | 23.790 | 31.376 | 22.975 | 19.127 |
| Writer span seconds | 6.075 | 18.306 | 6.488 | 5.150 |
| Read overlap count | 839 | 1089 | 895 | 732 |
| Postwriter reads | 361 | 111 | 305 | 468 |
| Peak sampled RSS bytes | 72245248 | 62607360 | 62562304 | 62156800 |
| Peak sampled processes | 6 | 6 | 6 | 6 |
| Private disk peak bytes | 170135363 | 170135149 | 170136293 | 170135900 |
| Resource guard violation | none | none | none | none |

## Disjoint read/write scheduling strata

Each cell is n; p50/p95/p99 ms; an audit point observes an exact prefix, not a predetermined version. Overlap defined by request interval intersecting first write start through last accepted receipt. Postwriter starts after writer end. No prewriter measured reads in any arm. Small per-shape postwriter cells are not strong p99 estimates.

| Shape | Stratum | B1 | C1 | C2 | B2 |
|---|---|---:|---:|---:|---:|
| ALL | overlap | 839; 15.741/111.035/142.475 | 1089; 38.797/203.234/377.913 | 895; 17.468/91.963/129.730 | 732; 15.113/104.211/136.148 |
| ALL | postwriter | 361; 19.495/117.973/151.276 | 111; 20.077/95.032/116.493 | 305; 21.317/101.378/125.432 | 468; 20.951/120.910/149.938 |
| trace | overlap | 336; 13.322/25.827/32.684 | 434; 29.227/103.609/192.601 | 358; 14.415/32.149/64.890 | 291; 12.534/24.572/43.695 |
| trace | postwriter | 144; 18.137/28.539/34.504 | 46; 18.255/30.366/35.208 | 122; 18.803/42.459/54.635 | 189; 19.561/48.685/70.497 |
| shipping | overlap | 167; 12.770/24.644/28.824 | 218; 29.372/85.729/149.171 | 180; 15.049/30.740/56.381 | 147; 12.352/26.318/35.358 |
| shipping | postwriter | 73; 18.658/42.532/105.835 | 22; 18.748/46.355/48.306 | 60; 20.711/38.967/58.091 | 93; 18.902/40.805/62.392 |
| range | overlap | 126; 28.666/133.096/149.128 | 165; 74.861/261.498/470.664 | 135; 33.071/109.657/135.000 | 111; 32.102/127.146/155.031 |
| range | postwriter | 54; 23.108/151.276/227.070 | 15; 76.778/116.493/116.493 | 45; 26.225/114.487/127.281 | 69; 27.376/133.477/149.938 |
| group | overlap | 126; 40.215/135.821/160.706 | 163; 94.110/346.734/506.809 | 133; 44.271/129.730/196.243 | 110; 41.015/126.457/141.372 |
| group | postwriter | 54; 28.338/130.409/175.365 | 17; 24.016/125.683/125.683 | 47; 23.307/119.959/134.663 | 70; 25.572/150.034/192.142 |
| audit | overlap | 84; 16.585/33.783/41.592 | 109; 41.248/121.303/168.771 | 89; 17.230/30.813/59.952 | 73; 14.654/39.934/52.498 |
| audit | postwriter | 36; 23.549/54.139/77.624 | 11; 20.367/29.856/29.856 | 31; 26.280/44.614/46.634 | 47; 25.563/40.131/96.592 |

## Interpretation

B1→C1 mixed elapsed 9.677→19.455 s, read P95 112.918→194.494 ms (+72.2%); C1 range P95 133.202→261.161 ms, group 131.283→339.139 ms, while unchanged TRACE, shipping, audit and writes also slowed. Writer POST P95 68.476→330.779 ms. Writer span and overlap changed materially (839→1089 overlapping reads). These adverse observations are real; they do not isolate the constant-range guard as the cause. B2→C2 mixed elapsed 9.635→9.640 s; range P95 131.851→112.393 ms (−14.8%), but median 30.077→32.205 ms, group P95 136.811→125.680 ms (−8.1%) and group P99 increased 177.200→196.243 ms. Write P95 51.925→77.239 ms; TRACE/shipping controls also mixed. Overlap 732→895 measured reads, postwriter 468→305. No uniform performance improvement or proof of regression causality.

All four runs preserved exact workload behavior, so this extends synthetic functional qualification of the accepted narrow precheck, but cannot justify a broad mixed-workload speedup. Keep the accepted prior structural and targeted evidence, qualify real representative workloads before any production recommendation. Do not infer a customer SLA or overwrite the historical first workload baseline (different native/server versions). No follow-up timed run or parameter change undertaken.

## Raw evidence

All raw synthetic JSONL and loopback server logs were scanned for credential/auth header patterns; no secrets found. Complete deterministic gzip preserves original raw bytes, including adverse C1. The raw files include data-model/schedule hashes, individual read/write/receipt timestamps and resource evidence; server logs show only loopback request status.

| File | raw bytes | raw SHA-256 | gzip bytes | gzip SHA-256 |
|---|---:|---|---:|---|
| [p3-business-mixed-constant-range-B1.jsonl.gz](p3-business-mixed-constant-range-B1.jsonl.gz) | 552886 | `e9b79e5e996fba9e89510414d78f8b23a4011b3719f6d073eb6c5a4584489349` | 128293 | `0b2fbfa0f064d9e3a3077048b095c81254a89a2fb56bf8f5bf53b3ab22727817` |
| [p3-business-mixed-constant-range-B1.server.log.gz](p3-business-mixed-constant-range-B1.server.log.gz) | 99371 | `f0acad49ca262d7146608efc576740f483ec1f3e41cf952c127c70aa2131a768` | 624 | `011e75b39ffe378512df0e173c0dbe952ac60fc2c2bf54baec11b14f65328f84` |
| [p3-business-mixed-constant-range-C1.jsonl.gz](p3-business-mixed-constant-range-C1.jsonl.gz) | 553148 | `fe420a1dfacf05c3fc83ecd2a0cf296b3242fd959b45b7b6a14f5c39c9c424e7` | 129430 | `0241bb5a15c7d0ca933ab14a09e91cd3fde746169c508c7540667a1acb96ad40` |
| [p3-business-mixed-constant-range-C1.server.log.gz](p3-business-mixed-constant-range-C1.server.log.gz) | 99371 | `084e4c53cc885b903300924c4abe6eb66d6f452eed0e4beb4e53fe93f66772e2` | 693 | `1b90f8d3146a49cea4c6e273c1250c344638e2b6b259f6f201ef67ab4376dad0` |
| [p3-business-mixed-constant-range-C2.jsonl.gz](p3-business-mixed-constant-range-C2.jsonl.gz) | 552873 | `42f0769c520af3dd8221f8bce9b9e34b3d786e78053ec32f6a0779f4b0889fae` | 128916 | `086f01f816b91af5b7a12130aacec6af474d124e9ca9188a89a3761cceb4a7e2` |
| [p3-business-mixed-constant-range-C2.server.log.gz](p3-business-mixed-constant-range-C2.server.log.gz) | 99371 | `b54c814ddb8e51c87a883fb4029f035797535bae387e6a92e36a2ffa43459e78` | 628 | `138e1b2b05e5702f3c8cfce13bb2ed85f9c4d96f68f65b21737f24fe47bf4cea` |
| [p3-business-mixed-constant-range-B2.jsonl.gz](p3-business-mixed-constant-range-B2.jsonl.gz) | 552929 | `e518d31402fa1cca41dab236a588d65c1a528de69a3a2fe8063525729eb3e820` | 128140 | `03025400342fba782270a96a661b9ee06235b9bedafa64071799d8d927c915fe` |
| [p3-business-mixed-constant-range-B2.server.log.gz](p3-business-mixed-constant-range-B2.server.log.gz) | 99371 | `919df33ef7e71c98e29e1bd8768c1fec4994bf8349438d36f6681d314b595a85` | 617 | `77a68e4d0cae01669449c938664c4e1728479487b24f4367cb5c909d71db4acb` |

[Arm exit log](p3-business-mixed-constant-range-arms.log)

Reproduction: use existing `tests/business_workload_pilot.py`, exact source and binaries above; do not run alongside other heavy work. Four fresh scratch/output/log paths (B1/C1/C2/B2), same options, stop on first unexpected failure, no retries:

```sh
taskset -c 0-3 env PYTHONPATH=python python3 tests/business_workload_pilot.py BINARY --expect-binary-sha256 SHA --expect-source ae2c951a2411f97e9e790bbb8f7baf0d2c0256d9 --orders 4096 --scratch SCRATCH --output ARM.jsonl --logs ARM_LOGS --server-cpus 4-7
```
