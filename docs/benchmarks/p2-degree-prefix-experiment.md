# Rejected experiment: cache the upper posting search tree

A candidate extends the existing join-local `Graph::DegreeCache` within its
4 KiB static bound: each direction retains the exact three checked fields of
31 records from the first five binary-search levels. A hit requires the
same pinned graph and exact record index; a miss uses the original CRC-checked
read. Descendants beyond that prefix are read normally. The final base degree
cache and WAL-adjusted estimate are unchanged. No file-format or durability
change was attempted. The candidate was rebuilt in full. A 4,200-item,
8,400-triple numeric JOIN fixture verified exact eager/disk bags and actual
prefix reuse; the tiny posting fixture alone did not exercise that path.

The setup follows [shared query degrees](p2-shared-query-degree.md): one
immutable snapshot per comparison, strictly serial interleaved loopback HTTP
requests with alternating engine order, reversed server startup order,
CPU affinity 4–7, one worker, 64 MiB query workspace and tmpfs. Jena TDB2
5.4.0 independently checks exact RDF result bags, not timings. Baseline native
SHA-256 `a1dc036888ca8b0710dc3640350d0ab881384e63ec9a2bc1a9898a9f6b25fc97`
(source `5d3a309`); candidate
`03b3ed9852d9e37d2e9a89dbd7f480bfe341855a021e113d43968c9bb810ac4d`.
All 800 timed result bags, warmups and immutable snapshot digests passed.
25 samples per shape and arm, p50/p95 milliseconds:

| Triples | Shape | Startup | Base p50/p95 | Candidate p50/p95 | p50 reduction |
|---:|---|---|---:|---:|---:|
| 999,999 | numeric_join_42 | A/B | 113.649/197.789 | 104.465/136.120 | 8.1% |
| 999,999 | numeric_join_500 | A/B | 114.808/159.278 | 110.796/174.331 | 3.5% |
| 999,999 | numeric_join_996 | A/B | 98.594/130.670 | 99.161/178.843 | -0.6% |
| 999,999 | point | A/B | 4.334/10.460 | 3.432/17.911 | 20.8% |
| 999,999 | numeric_join_42 | B/A | 107.924/185.150 | 97.366/134.425 | 9.8% |
| 999,999 | numeric_join_500 | B/A | 123.545/147.017 | 110.307/159.188 | 10.7% |
| 999,999 | numeric_join_996 | B/A | 100.201/122.718 | 103.796/147.574 | -3.6% |
| 999,999 | point | B/A | 3.693/19.033 | 3.995/8.733 | -8.2% |
| 294,912 | numeric_join | A/B | 37.046/51.660 | 35.155/98.016 | 5.1% |
| 294,912 | point | A/B | 3.907/62.432 | 4.678/18.258 | -19.7% |
| 294,912 | numeric_join | B/A | 31.822/39.884 | 31.625/41.635 | 0.6% |
| 294,912 | point | B/A | 3.188/6.794 | 3.660/6.655 | -14.8% |
| 999,999 | group_count | A/B | 28.006/44.945 | 25.591/42.327 | 8.6% |
| 999,999 | point | A/B | 3.852/7.185 | 3.548/13.128 | 7.9% |
| 999,999 | group_count | B/A | 30.117/53.670 | 26.393/46.183 | 12.4% |
| 999,999 | point | B/A | 5.267/13.839 | 5.915/11.671 | -12.3% |

On the million-triple numeric join, four medians improve, two regress; four
of six p95s regress. The smaller numeric join has only 0.6–5.1% median
improvement and both p95s worsen. The single-pattern group-count controls
(which do not use this join cache) improve by 8.6–12.4% median, while the
point controls drift in both directions. Host effects remain material even
with interleaving. No dependable end-to-end benefit is established, so the
candidate product changes are **not retained**. The original product keeps
the independent 8,400-triple exact numeric-join regression, without the
candidate-only hook. This is not a throughput claim or a new engine speedup.

Reproduce with `tests/benchmark_group_id_count.py BASE CANDIDATE JENA_BIN`
plus `--items 222222 --samples 25 --case numeric_join --anchors 42 500 996 --interleaved`;
smaller run `--items 65536 --samples 25 --case numeric_join --interleaved`;
group control `--items 222222 --samples 25 --case group_count --interleaved`.
Raw results: [million anchors](p2-degree-prefix-experiment-interleaved.json),
[small](p2-degree-prefix-experiment-small.json), [group control](p2-degree-prefix-experiment-group.json).
