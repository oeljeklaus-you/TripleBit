# Current single-node comparison scorecard (current comparison not yet measured)

**Status: NOT RUN (current public comparison).** No current cross-engine result or competitive winner is established here. This is a reproducibility checklist for a future comparison, with a separate historical source observation below; not an announcement or a new release. The historical [benchmark archive](../benchmarks.md), [v0.2 SNAP comparison](../v0.2-acceptance.md#s3--single-node-comparisons), and their adverse results remain intact.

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

## Historical source observation — UniProt two-pattern COUNT (not a cross-engine comparison)

**31 Dec 2026: target improvement observed; overall outcome HOLD.** This is a historical, same-host source-version contrast on the scoped UniProt disease graph above, not a new result for the current public comparison table. It compares the stable v0.14.0 source revision with a later development revision, not the shipped release binaries, and does not isolate a single change between revisions.

| Role | Exact source commit | Fixed helper-linked executable SHA-256 |
| --- | --- | --- |
| Stable source (old) | `4b7f88dbe75af122e3491b1eb15a2daa6ca31e60` | `e9252aceded56bbb9f75f7e070e8275447a598324eb061e4dded158a983fbfc6` |
| Development source (then-current) | `c488ccf8c06819e51d739878225f368909c0ad56` | `71b5fb9f598b750d18b4a3178aeedf0caa18fbc807d6c7aad0c61ad0dff12bd1` |

Both pre-parsed SPARQL queries returned exactly one `xsd:integer` scalar of 23,811. The first query is the target; the second, with the same mandatory graph pattern and a bound variable counted explicitly, is the fallback control.

```sparql
SELECT (COUNT(*) AS ?count) WHERE {
  ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref .
  ?xref <http://purl.uniprot.org/core/database> ?db .
}
SELECT (COUNT(?d) AS ?count) WHERE {
  ?d <http://www.w3.org/2000/01/rdf-schema#seeAlso> ?xref .
  ?xref <http://purl.uniprot.org/core/database> ?db .
}
```

The resident C++ Store API was measured with one worker, four serial arms in old/development/development/old order, and two adjacent paired comparisons within one CI host. Each shape and arm had 16 warmups and 768 measured calls (6,144 timed calls total); every measured response was checked. Before timing, all four arms verified the same 91,174-triple graph and complete lexical result multiplicities across ten correctness classes (156,897 emitted ordinal occurrences per arm). All eight class/arm API sums and direct wall intervals met the predeclared 100 ms adequacy floor.

API QPS is 768 divided by the sum of the 768 individually measured Store calls; direct-wall QPS includes the complete call loop. P50/P95/P99 below are empirical nearest-rank samples in milliseconds, not confidence bounds. Ratios are development/old QPS, separately per pair, rounded from the exact nanosecond observations.

| Query | Pair | API QPS old → development | API QPS ratio | Direct-wall QPS ratio | P50 ms old → development | P95 ms old → development | P99 ms old → development |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| COUNT(*) | 1 | 163.08 → 1,693.93 | 10.38703× | 10.38669× | 6.128291 → 0.588796 | 6.179685 → 0.604693 | 6.250931 → 0.629749 |
| COUNT(*) | 2 | 153.07 → 1,696.66 | 11.08433× | 11.08389× | 6.167578 → 0.588206 | 7.166488 → 0.604328 | 7.252998 → 0.619647 |
| COUNT(?d) | 1 | 157.15 → 155.40 | 0.98887× | 0.98887× | 6.359024 → 6.413425 | 6.404611 → 6.514155 | 6.500387 → 6.985107 |
| COUNT(?d) | 2 | 147.41 → 144.48 | 0.98016× | 0.98016× | 6.377938 → 6.700515 | 7.414557 → 7.527477 | 7.725270 → 7.834546 |

Charged peak RSS was arm-wide, not per query: pair 1 was 104,361,984 → 104,325,120 bytes (−0.04%); pair 2 was 104,443,904 → 105,041,920 bytes (+0.57%). It passed the +5% resource gate. The target passed the predeclared minimum +10% API QPS and −10% P95 thresholds in both pairs, with P95 reduced 90.21% and 91.57%. However, the fallback control **failed** the +5% latency gate: pair 1 P99 rose **7.46%** and pair 2 P50 rose **5.06%**. The overall decision is HOLD, not a passed general performance qualification. A successful CI job means the protocol completed and the result was checked; it does not reverse the HOLD.

Separate, untimed PROFILE calls showed the `factorized-star-count` operator only for the development-source COUNT(*) target, with both versions' other shapes using the ordinary aggregate route. Observed physical scan counters were identical for all four arms and both shapes: 2 opens, 46 chunks, 45,468 rows, 210,446 decoded bytes and no disk reads/hits. This is consistent with avoiding intermediate join-binding materialization for the specialized count, not with scanning fewer triples. The comparison includes other source-version changes, so it does not establish isolated optimizer causality.

### Reproduction provenance and boundaries

- Input is the exact official compressed UniProt file and decompressed checksum listed above; preserve all 98,643 input records in original order, including duplicates until the normal Store build deduplicates them. Verify the complete output bags before collecting timings.
- The matched compiler ran on Ubuntu 24.04 x86-64 with GNU C++ 13.3.0 and binutils 2.42: CMake Release, static core, C++20, `-O3 -DNDEBUG`; the common helper additionally used `-fPIE -fstack-protector-strong -D_FORTIFY_SOURCE=2`. The two linked binaries above used byte-identical common helper objects. See the immutable [query helper](https://github.com/oeljeklaus-you/TripleBit/blob/7ce5406c7a1d53ed7330e9a7d0f78c8ee3d76016/.github/benchmarks/uniprot-historical-count/uniprot_count_path.cpp) and [compiler workflow](https://github.com/oeljeklaus-you/TripleBit/blob/7ce5406c7a1d53ed7330e9a7d0f78c8ee3d76016/.github/workflows/uniprot-historical-count-compile-only.yml) for exact build and query definitions.
- The guarded single-host runtime used an isolated Debian/glibc 2.41 container with the image pinned in the [historical workflow](https://github.com/oeljeklaus-you/TripleBit/blob/d8f8e5e2f359b0c4386f53128b84991cdf6a404a/.github/workflows/corpus-uniprot-historical-count-protected-abba.yml), one allocator arena, 256 MiB soft/1 GiB hard address-space limits, 1 GiB aggregate RSS limit, 1.25 GiB scratch cap, 175-second body plus 5-second cleanup reserve within the 180-second arm cap. See the [decision comparator](https://github.com/oeljeklaus-you/TripleBit/blob/d8f8e5e2f359b0c4386f53128b84991cdf6a404a/.github/benchmarks/corpus-j2-protected/batch_compare.py). The [historical CI run](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52968652348) is provenance for the observed result, not a requirement to download short-lived artifacts or permission to re-run the first-ref workflow.
- A portable repetition should use independently checked, identical corpus bytes and the two exact source revisions, matched ordinary builds, fixed query and arm order, exact result validation and the same thresholds. This is not a claim of cross-machine repeatability: a full public machine manifest, independently reproduced run and matched competitor results are still pending.

No HTTP, durable writes, general query latency, released-version performance, cross-engine or competitive result is inferred here. The public single-node UniProt comparison remains **NOT RUN**.

## Resource gate and other candidates

Start with a verified exact corpus under a 32 MiB raw input envelope, 1 GiB aggregate RSS and 1.25 GiB scratch, only if the selected actual guarded preparation/benchmark scope supports these limits. The existing public LUBM and BSBM scripts do not by themselves enforce these whole-run caps; prove fit independently before execution, especially the Jena oracle, generator and concurrent server processes. If an engine or corpus does not fit, record HOLD or propose a separate predeclared budget; never silently reduce data or drop controls. Do not download a larger graph or use a different input to get a better result.

[WatDiv](https://dsg-uwaterloo.github.io/watdiv/) scale 1 is a later candidate: all 20 published Basic families, exact generation/wordlist/seed, actual corpus checksum, source/output usage and cap must be reviewed first. The historical [Stanford SNAP patent comparison](../v0.2-acceptance.md#s3--single-node-comparisons) is valuable, but a current 1M prefix needs a separate durable-mode resource and data-terms review; its N-Triples lower bound exceeds 32 MiB. Preserve historical results instead of treating them as a fresh run.

Once actual input fit, code and exact results are independently validated, preregister warm/cold definitions, repetitions, worker/client limits, fixed ordering and error policy. Use matched reversed orders (ABBA) for comparisons, full wall and per-request timings, and distinct read-only and accepted-write trials. Hold unsupported or underpowered classes; any new benchmark or release remains a separate reviewed task.
