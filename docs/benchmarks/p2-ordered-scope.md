# Scope basic variable-ordered queries on managed disk graphs

The default-graph and constant-named-graph opt-in read scopes now admit
nonaggregate basic SELECT with up to 16 plain variable ORDER BY keys,
including ASC/DESC, and existing LIMIT/OFFSET semantics. The original
evaluator sorts and slices results; no data or algebra rewrite is made.
The existing basic triple, VALUES and elementary comparison guards
apply. Expression sort keys, graph variables, projection expressions,
and sorting over the separate OPTIONAL, UNION or path slices remain
outside the scoped path.

Paired tests ran on Linux x86-64, one shared host, CPU 4. This is one
candidate executable in standard and scoped modes, in two independent
synthetic catalogs with identical content (130 named graphs, including
128 unrelated graphs holding 131,072 triples). Each profile has 120
measured samples per shape and mode, and 20 warmup samples. Both runs
verified exact ordered TSV including duplicate rows and page offsets:
1,920 measured responses and 320 warmup responses, all exact. The
query evaluator is unchanged. The graph catalog HEAD did not change
during either measurement. Native executable SHA-256:
`f463dcc6a62085b4f76e0f9af9eabd41a18248473aa809e399afbb804344799d`.

| Shape | Standard first p50 → scoped (ms) | Scoped first p50 → scoped (ms) | Standard first p95 → scoped (ms) | Scoped first p95 → scoped (ms) |
| --- | ---: | ---: | ---: | ---: |
| Cross-named ordered result | 8.128 → 4.803 | 6.500 → 2.986 | 55.630 → 25.721 | 36.385 → 16.710 |
| Default + named page | 7.940 → 4.306 | 6.112 → 3.388 | 77.751 → 28.595 | 40.395 → 17.587 |
| Default quantity page | 8.052 → 4.405 | 5.586 → 2.740 | 50.211 → 45.247 | 23.513 → 12.526 |
| Named quantity order | 8.412 → 4.106 | 5.981 → 2.658 | 65.748 → 19.966 | 25.523 → 16.305 |

Measured p50 reductions are 40.9–55.6%, with lower p95 in every pair
(9.9–69.6%). These are synthetic point/small-result workloads with
many irrelevant graphs; shared-host tails vary greatly. Not evidence
of better general sorting, write or concurrent throughput, other query
shapes, or production latency.

Focused HTTP checks in both ordinary and replay-cache modes cover
exact ordered result bags and DISTINCT, unbound sort keys, inline
VALUES, comparison filtering, required/irrelevant payload failures,
and fixed-catalog version rejection. The first test fixture used ORDER
BY EXISTS as a valid fallback, but the current parser only accepts
EXISTS inside FILTER; the fixture now asserts the existing invalid
SPARQL response rather than changing parser semantics. Variable graph
names and expression sort keys still exercise the original path.

```sh
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --ordered --unrelated 128 --noise-size 1024 --iterations 120
taskset -c 4 python3 tests/benchmark_named_disk_scope.py build/triplebit --ordered --unrelated 128 --noise-size 1024 --iterations 120 --reverse
```

[Raw summaries and hashes](p2-ordered-scope.json).

## Regression environment

The first full HTTP run completed the initial cases, then timed out in an
invalid-auth configuration subprocess startup (five-second fixture
deadline). The immediately preceding native executable
(`9461de93eadec2ac4a73299629ca09db241646f2449cf052d888306a5e351e30`)
reproduced that same startup timeout. The candidate then passed 83 of
the 84 remaining cases in the original order, including authentication
and all scoped-query tests. The last multipart Graph Store fixture
timed out reading its response and passed in a separate run on the
same candidate executable. This is complete HTTP case coverage in
segments, not a single uninterrupted successful run.

The CLI initial run completed the cases preceding address-space-limited
backup verification. Its ordinary 10-second archive verification
deadline expired; on an isolated retry the whole-archive verification
also timed out. The previous executable passed that fixture twice, and
the candidate subsequently passed the same complete fixture with the
original deadline and memory cap. No production or fixture deadline was
changed. The ordered-query guard does not execute on the archive
verification path; these observations establish intermittent candidate
verification timeouts, not a comparative backup-performance result.

All 49 subsequent CLI cases passed in their original order on the same
candidate; together with the initial successful cases and the isolated
complete verification fixture this covers the full CLI suite in
segments. It is not a single uninterrupted successful suite run.
