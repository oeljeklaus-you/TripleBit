# Current single-node comparison scorecard (not yet measured)

**Status: NOT RUN.** No current-source performance result or competitive winner is established here. This is a reproducibility checklist for a future comparison, not an announcement or a new release. The historical [benchmark archive](../benchmarks.md), [v0.2 SNAP comparison](../v0.2-acceptance.md#s3--single-node-comparisons), and their adverse results remain intact.

## What to pin before a run

- TripleBit stable/release tag or exact candidate commit, executable SHA-256, compiler/build flags, enabled options. Source-only experiments are not features of published v0.14.0 or v0.15.0.
- Same machine, OS/filesystem, CPU affinity and worker/client counts, memory/disk limits, all competitor versions/binaries and checksums.
- Same canonical asserted RDF input, query byte manifest, complete lexical result bags (including multiplicity, unbound and zero rows), query order and warmup count. No inference unless every engine supports and uses the same entailment.
- Compare like with like: embedded resident vs embedded resident where both support it; separately compare durable disk HTTP with the same transport, persistence/ACK rules and client concurrency. Never equate volatile writes with durable commits.
- Verify exact results and graph content before timing, check every completed response, account for rejected/failed/timed-out work, and verify final/reopened data for durable writes. Retain raw observations and stopped or adverse arms. Do not report a ratio for inadequate samples.

## Current result table — unmeasured fields stay blank

| Dataset / mode | Exact revision / engine | Input / graph digest | Import wall / peak RSS | Read QPS, p50/p95/p99 | Accepted write transactions/s, p50/p95/p99 | Storage / runtime RSS | Status / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Official UBA LUBM, asserted, 1/2 universities | Not selected | Pinned inputs below | — | — | — | — | NOT RUN (current source; historical evidence below) |
| BSBM Explore read-only HTTP, 100/1,000 products | Not selected | Pinned inputs below | — | — | N/A (read-only) | — | NOT RUN (current source) |
| UniProt 2026-04 diseases, scoped real RDF | Not selected | Pinned corpus below | — | — | — | — | NOT RUN (current public comparison) |

For each measured row, publish a machine/readme manifest and complete per-query-class observations (counts, exact bag checks, p50/p95/p99 with sample count and wall time, offered and accepted QPS). Count writes in successful transactions and inserted/deleted edges separately. Do not pool unlike query shapes or describe small empirical tails as stable P99. Report load and query RSS separately, logical and allocated bytes separately, and failures even when unflattering.

## Bounded academic reproduction routes

Run preparation only after checking external terms, exact bytes and actual resource fit in an isolated scratch area. Keep third-party archives/data out of the repository; their availability does not automatically grant redistribution. Verify official licensing/provenance for the exact artifact and generator outputs before sharing them. Consult [third-party provenance](../third-party-provenance.md). Use the original project's published attribution; no re-use of paper performance rankings.

### LUBM: official Lehigh UBA 1.7, two generated sizes

[Official UBA and queries](https://swat.cse.lehigh.edu/projects/lubm/). The existing [driver](../../tests/lubm_uba.py) uses the unmodified archive with seed/index 0 and verifies input SHA-256, official answer files at one university, and Jena TDB2 5.4.0 result bags at both scales. It evaluates asserted Q1/Q2/Q3/Q14 only; Q2 has zero rows in these two scales. This is not a complete LUBM score or an OWL reasoning benchmark.

| Input | Exact SHA-256 or count |
| --- | --- |
| UBA 1.7 ZIP | `3d44f468e36b7f3cd532f0f5693a019d020877846397b1fa657367cbd53f380a` |
| Original official query file | `c34fd26ecb6fb9f0a2f185d73b72505ef0abf25705d831e6eed3c896557cd104` |
| 1 university | 100,573 unique triples; NT `5d74593d9685d05240a14dd59e54ca3fa62c48159cd9992e5c93b29abaf64269` |
| 2 universities | 230,129 unique triples; NT `d6a474e4c7ebbd88c5b704b73c240fad0e118b90655f1820b8c7f4eca85268b4` |

Use Jena 5.4.0 with the SHA-512 pinned in [CI](../../.github/workflows/ci.yml), a compatible Java runtime, Python 3, POSIX sort, CMake, a C++20 compiler and sufficient bounded scratch when authorized. Follow the [existing exact command block](../benchmarks.md#official-uba-data-asserted-lubm-queries).

Historical native eager/disk samples are reproducible evidence, but Jena was an **untimed correctness oracle**, not a competitor. A current comparison needs the same frozen canonical triples and queries for each engine, exact independent answers, selected matching read modes, and a fresh same-host protocol. Verify prepared bytes and cap fit first. Do not redistribute UBA archive/query/answer files without checking the applicable terms.

### BSBM: existing read-only Explore slice

Use [BSBM Tools v0.2](https://sourceforge.net/projects/bsbmtools/bsbmtools-0.2/), [Oxigraph 0.5.4](https://github.com/oxigraph/oxigraph/releases/tag/v0.5.4), Jena 5.4.0, Java 21, Python 3, Linux x86-64 and disk-backed scratch. The [existing runner](../../tests/bsbm_reads.py) pins the archive and Oxigraph binary:

| Input | SHA-256 or count |
| --- | --- |
| BSBM Tools v0.2 | `40f5e59baadec3af0014b7647989d3e0fc0476af25e84a4bc9d7f8cd81520aaa` |
| Oxigraph x86-64 Linux GNU binary | `439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2` |
| 100 products | 40,377 triples; NT `47f3d504d7600d665da07cc475514a5e46240f5f1c1ac97fb22bd1a6c0fdf748` |
| 1,000 products | 374,911 triples; NT `6f19f6aeba949d0869434b582c8c9ee503b5c7de90b5ec80fae0a1bb0612912f` |

Use the existing [command block](../benchmarks.md#bsbm-explore-read-only-slice-on-loopback): fixed Q1/Q2/Q8/Q11 cases; Q5 separately. Both servers receive identical bytes; Jena is an untimed oracle. The prior loopback HTTP measurement found Oxigraph faster on the scoped shapes, before subsequent narrow TripleBit optimizations. It is not a current comparison or full BSBM score. Pin original generator and output terms; raw sizes and resource fit must be checked before acquisition or a new run.

### UniProt: a modern real RDF candidate, not the original 2013 corpus

[UniProt 2026-04 disease RDF source](https://aws-open-data-uniprot-rdf.s3.eu-west-3.amazonaws.com/2026-04/supporting/diseases.nt.gz), a scoped real graph. Original project validation observed exactly 1,256,175 compressed bytes, SHA-256 `8b31ac1aa6fcde16aedddaf1ef8668a30972dc6af94bc93318f3da1f58b8cf2f`; 14,470,954 decompressed bytes, SHA-256 `8d3572ccb85c21ba5916ec224b9717c1cff08f43876ebd441c74d106be93e01b`; 98,643 lines and 91,174 distinct lexical RDF triples. This is not the original paper's full UniProt dataset. Check the official [UniProt copyright and license information](https://www.uniprot.org/help/license) for the exact release, record attribution and do not redistribute corpus until terms are reviewed.

Freeze the actual query list and an independent standards parser/reference oracle before any timer. Use all predeclared query families, including zero results and exact aggregates. Produce a predicate/vertex degree distribution and query-topology summary rather than assuming "dense" or "sparse" from dataset names. Compare natural query execution only. This page contains **no public current comparison measurements** or claimed optional-statistics speedup. Do not substitute internal analyzed/donor validation binaries for released source.

## Resource gate and other candidates

Start with a verified exact corpus under a 32 MiB raw input envelope, 1 GiB aggregate RSS and 1.25 GiB scratch, only if the selected actual guarded preparation/benchmark scope supports these limits. The existing public LUBM and BSBM scripts do not by themselves enforce these whole-run caps; prove fit independently before execution, especially the Jena oracle, generator and concurrent server processes. If an engine or corpus does not fit, record HOLD or propose a separate predeclared budget; never silently reduce data or drop controls. Do not download a larger graph or use a different input to get a better result.

[WatDiv](https://dsg-uwaterloo.github.io/watdiv/) scale 1 is a later candidate: all 20 published Basic families, exact generation/wordlist/seed, actual corpus checksum, source/output usage and cap must be reviewed first. The historical [Stanford SNAP patent comparison](../v0.2-acceptance.md#s3--single-node-comparisons) is valuable, but a current 1M prefix needs a separate durable-mode resource and data-terms review; its N-Triples lower bound exceeds 32 MiB. Preserve historical results instead of treating them as a fresh run.

Once actual input fit, code and exact results are independently validated, preregister warm/cold definitions, repetitions, worker/client limits, fixed ordering and error policy. Use matched reversed orders (ABBA) for comparisons, full wall and per-request timings, and distinct read-only and accepted-write trials. Hold unsupported or underpowered classes; any new benchmark or release remains a separate reviewed task.
