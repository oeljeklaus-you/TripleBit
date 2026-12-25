# Same-host interleaved HTTP reference reads: current vs prior vs Oxigraph

This synthetic comparison measures the newly integrated TripleBit native
source `905bb4e` (including the broad
[ordered final-pair optimization](p2-ordered-final-pair.md)) against the
earlier integrated native source `bc2e362` and the existing pinned local
Oxigraph 0.5.4. Both TripleBit arms use a single immutable snapshot and
the **same Python HTTP server implementation** from `905bb4e`, one
native query worker and 64 MiB graph workspace. Oxigraph runs its stock
`serve-read-only` service, not a substituted Python binding or modified
competitor. This is a warm serial single-node read comparison, not an
official benchmark, general database ranking, equal memory/CPU-limit
claim, or evidence of physical-disk or write-durability performance.

Binaries (SHA-256):

- Current TripleBit:
  `6bbb4736898a4e44094f225f06d7c7ae8174cfff7934a0560a41ff558e4e94e3`
- Prior TripleBit:
  `6ed76384eb198f6f026aa8757955a10345ad8305f56ccee50616ed1e9a66bd60`
- Oxigraph 0.5.4:
  `439261bc61c033e3c7621ce7d6071ac4679541eb8024fff0ae310cd72fb46fa2`
- Jena 5.4.0 local archive (untimed oracle):
  `290a0128f01eb4a237c925afb119f9cabb5fe53e657568aa286ad10caf0eff84`

Both native source baselines have been independently built and tested.
The current/prior result difference is not attributed entirely to
one source patch from this cross-engine transport experiment; the
separate same-source-objects native final-pair A/B experiment isolates
that specific optimization. The full hash manifest of the 29 Python
HTTP implementation files used by both TripleBit arms is included in
the raw setup record. Locally available pinned reference software only;
no new reference dependency downloaded.

## Reproduction and exactness

Generate exactly the same two reference RDF sources as the earlier
[interleaved read comparison](p2-reference-interleaved-current.md):
294,912 and 999,999 triples. Load each input into one native immutable
TripleBit snapshot, one Oxigraph database and one separate Jena TDB2
database. Jena is not timed. Verify full triple counts on all engines
and Jena against the generator. Before timing, every SELECT in the
workload must match *both* Jena's exact bag and a second arithmetic
oracle generated independently from the known item, category, numeric,
peer and tag relations. Each request uses exactly the same SPARQL
query bytes on all three engines. Exact column order, RDF lexical
value, datatype, language, and row multiplicity must agree;
unordered result row order is normalized as a multiset (no ORDER BY).
The seven shapes include fixed point, multiple properties with
OPTIONAL, three-hop chain, two fixed-window numeric joins, projected
category pair and 64-group COUNT. Setup includes an independent result
signature and query hash per shape.

Both orders remain on the same shared Linux x86-64 host, CPU affinity
4–7, /tmp tmpfs for all three data stores, with no overlapping project
builds or regression/timing workloads. Every request is strictly
serialized; all three read-only services are already running.
Start current, prior, Oxigraph for the first arm order; reverse that
startup order for the second. Cycle through all six request execution
permutations per repetition to balance temporal drift. The prior arm
is in the middle of startup order both times; current/Ox start first
and last in turn. Full triple count and two verified warmups per
query per engine per startup order precede timing; whole triple count
is rechecked afterward. Input and shared native snapshot hashes plus
the Oxigraph SST/manifest/current data file hashes are checked after
both runs (volatile RocksDB logs/lock metadata are not interpreted as
database content changes).

The same Python client sends POST application/sparql-query, expects
SPARQL results JSON, requests a fresh connection, and measures
wall-clock through response body parsing; independent bag verification
happens after the measured interval. Server startup/load, Jena and
arithmetic oracle, and explicit result verification are outside the
timing. Thus the measured numbers include server and loopback
transport overhead, not just engine execution. Oxigraph's internal
thread/cache configuration is its stock default; there is one serial
request client, not a claim of matched storage cache budgets or
internal threading. 50 measured observations per shape/arm/order/
scale; nearest-rank p50 and p95 consistent with the previous HTTP
reference driver, no p99, no cold-start claim. 4,200 timed calls plus
168 warmups, excluding setup/count checks.

Run the evidence driver using:

```sh
PYTHONPATH=python taskset -c 4-7 python tests/benchmark_reference_three_arm.py \
  CURRENT_TB PRIOR_TB OXIGRAPH JENA_BIN --items 65536 222222 \
  --samples 50 --warmup 2 --output RAW.jsonl
```

The same pinned local archive and its unpacked Jena bin directory must
be adjacent as in the earlier reference fixture dependencies.

The actual unpacked Jena executable scripts and all 44 JARs were also
verified against the local pinned archive; their exact manifest is in
the raw setup record. The preliminary 4,608-triple smoke passed both
startup orders of all seven shapes and three services (84 timed smoke
calls, 42 warmups) before the primary scale experiment.

## Observations (milliseconds)

| RDF triples | Input N-Triples SHA-256 | Shared TripleBit snapshot SHA-256 |
|---:|---|---|
|294,912|`de416501ed92596efed2b2668d46e467bb377f447af0e189ad32a7710d2b33df`|`065966f8d19852258d72efa529c77bd87eac2a2bc19b9ea4400719cc33400130`|
|999,999|`567656dd02ec2379b465b3595049e004a86e46269a9a06ae0031284d6641eef0`|`ccc95b5259184ecf4fd126c6e80e33baeeb645ce825d510ce06c3227929eb6d9`|

All 4,200 timed HTTP results and 168 warmup results matched both
independent oracles. Pre/post count and frozen file checks also
passed both scales/orders. The benchmark exited 0; no response
timeout, result mismatch or input/DB manifest change. All raw paired
durations are preserved. Ratios below are current/Oxigraph latency
(<1 is faster for current TripleBit), not a speedup multiplier;
negative current-vs-prior improvement means a regression.

### 294,912 triples

| Startup | Query | Rows | Current p50/p95 | Prior p50/p95 | Oxigraph p50/p95 | Current vs prior p50 reduction | Current/Ox p50 ratio | Current/Ox p95 ratio |
|---|---|---:|---:|---:|---:|---:|---:|---:|
|TB current first|point|1|5.501/24.479|6.156/38.417|2.381/24.300|10.65%|2.31x|1.01x|
|TB current first|properties|1|6.497/29.767|6.583/22.317|3.287/13.650|1.31%|1.98x|2.18x|
|TB current first|three_hop|1|5.307/25.097|7.296/31.996|3.041/24.314|27.27%|1.74x|1.03x|
|TB current first|numeric_42|146|23.474/87.262|44.506/150.743|42.678/99.992|47.26%|0.55x|0.87x|
|TB current first|numeric_996|101|21.769/70.908|45.680/121.152|39.111/121.884|52.34%|0.56x|0.58x|
|TB current first|category_pair|1024|60.393/151.428|73.887/254.079|54.311/233.137|18.26%|1.11x|0.65x|
|TB current first|group_count|64|16.440/42.377|17.114/41.869|79.562/159.847|3.94%|0.21x|0.27x|
|Ox first|point|1|4.229/12.147|3.956/12.212|2.037/6.629|-6.89%|2.08x|1.83x|
|Ox first|properties|1|4.984/12.492|4.829/8.987|2.259/6.064|-3.21%|2.21x|2.06x|
|Ox first|three_hop|1|3.999/9.163|3.589/10.754|1.844/5.193|-11.42%|2.17x|1.76x|
|Ox first|numeric_42|146|16.198/29.963|32.663/53.723|22.053/55.239|50.41%|0.73x|0.54x|
|Ox first|numeric_996|101|16.909/34.552|28.604/58.263|24.291/46.878|40.89%|0.70x|0.74x|
|Ox first|category_pair|1024|33.857/49.110|47.549/99.044|33.514/66.541|28.80%|1.01x|0.74x|
|Ox first|group_count|64|11.030/35.541|12.111/31.683|53.875/190.272|8.93%|0.20x|0.19x|


### 999,999 triples

| Startup | Query | Rows | Current p50/p95 | Prior p50/p95 | Oxigraph p50/p95 | Current vs prior p50 reduction | Current/Ox p50 ratio | Current/Ox p95 ratio |
|---|---|---:|---:|---:|---:|---:|---:|---:|
|TB current first|point|1|3.921/8.673|5.019/15.214|2.121/5.198|21.88%|1.85x|1.67x|
|TB current first|properties|1|4.704/22.291|5.008/11.059|2.310/15.019|6.07%|2.04x|1.48x|
|TB current first|three_hop|1|5.172/15.503|4.754/17.016|2.331/8.506|-8.79%|2.22x|1.82x|
|TB current first|numeric_42|494|45.355/107.382|106.590/202.234|110.000/226.002|57.45%|0.41x|0.48x|
|TB current first|numeric_996|345|40.104/78.103|103.436/181.423|124.298/295.118|61.23%|0.32x|0.26x|
|TB current first|category_pair|3472|103.517/233.268|183.171/332.910|144.278/326.814|43.49%|0.72x|0.71x|
|TB current first|group_count|64|24.322/69.947|27.053/41.738|204.288/334.622|10.09%|0.12x|0.21x|
|Ox first|point|1|4.489/16.317|5.016/11.848|2.657/10.310|10.51%|1.69x|1.58x|
|Ox first|properties|1|5.308/16.170|4.688/14.205|3.185/8.763|-13.24%|1.67x|1.85x|
|Ox first|three_hop|1|6.030/15.819|5.210/15.828|3.314/8.141|-15.74%|1.82x|1.94x|
|Ox first|numeric_42|494|50.408/96.360|115.176/190.217|112.603/246.840|56.23%|0.45x|0.39x|
|Ox first|numeric_996|345|46.653/104.941|117.412/208.183|127.898/257.231|60.27%|0.36x|0.41x|
|Ox first|category_pair|3472|124.184/253.810|176.479/312.090|173.949/276.475|29.63%|0.71x|0.92x|
|Ox first|group_count|64|26.700/71.072|27.306/69.340|212.734/328.005|2.22%|0.13x|0.22x|


## Interpretation and caveats

- **Broad correlated numeric joins:** Current TripleBit now has lower p50
  and p95 than Oxigraph in both orders and both scales on these two
  exact queries. At 999,999 triples, numeric_42 p50 is 2.23–2.43×
  faster (45.355/50.408 vs 110.000/112.603 ms), and numeric_996 p50
  is 2.74–3.10× faster (40.104/46.653 vs 124.298/127.898 ms).
  Current vs prior in the same measured HTTP experiment reduces
  numeric median by 40.89–61.23% and p95 by 40.70–56.95%
  across sizes/orders. The separate native A/B isolates the ordered
  probe algorithm's performance benefit; this transport comparison
  is not a general SPARQL numeric comparison.
- **Projected category join:** Current is roughly 1.39–1.40× faster
  in p50 on the million-triple query, with lower measured p95 in both
  orders. At 294,912 triples, Oxigraph median is slightly faster
  (1.01–1.11× current/Ox latency ratio), though current p95 is lower.
  Same-run current vs prior median is 18.26–43.49% lower, p95
  is 18.67–50.42% lower; larger result serialization may also matter.
- **Single-pattern 64-group COUNT:** This is a consistent existing
  strength on these fixtures. At 999,999 triples, current p50
  24.322/26.700 ms vs Oxigraph 204.288/212.734 ms is 7.97–8.40×
  faster; p95 also lower. Current vs prior group-count p50 improves
  modestly (2.22–10.09%), but all four group-count p95s become
  slower than prior. The ordered join optimization is not intended
  to apply to this single-pattern aggregate, so do not attribute
  those between-version differences to it.
- **Remaining weakness:** Oxigraph retains lower point, multiattribute
  +OPTIONAL, and three-hop medians and p95s in both startup orders
  and both scales. On the million-triple fixture current median is
  1.69–1.85× slower for point, 1.67–2.04× slower for properties and
  1.82–2.22× slower for three hops. Current vs prior medians/tails
  of these short requests move in both directions; e.g. million
  multiattribute p95 11.059→22.291 ms in one order. We measure the
  real common transport; without a matched native-only competitor
  measure, this cannot isolate Python/native boundary overhead from
  engine point/short-join work. Treat those as next investigation,
  not evidence for changing query semantics.

The million-triple fixture therefore favors current TripleBit on four
of seven measured query shapes and Oxigraph on three. At the smaller
fixture the current engine wins three of seven median shapes and
Oxigraph four. These are synthetic, warm, exact, serial HTTP reads
on one shared host with different server implementation/cache
defaults. No general graph database speed ranking, concurrent query
capacity, storage footprint, update durability, or cold storage
speed is established. Larger results and scheduler variation matter
to HTTP tails. No product source or storage behavior changed in this
evidence commit.

Raw observations and exact fixture/server/query/oracle hashes:
`p2-reference-three-arm-905bb4e.jsonl.gz`.

Raw gzip SHA-256: `5a20cffdb946cc73e5a436775e2a7ac17b93b47f705507e45fd7638dc263a7ae`.
