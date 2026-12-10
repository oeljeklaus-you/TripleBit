# Versioned single-graph exploration on a multi-graph catalog

A one-graph neighbor or shortest-path request still pins the committed
catalog, but opens and replays only that graph. In the baseline disk
path, it opened all graphs even when traversal was scoped to one.
The HTTP regression withholds unrelated snapshot and WAL files in a
disposable fixture to verify the new boundary. Withholding the requested
graph still fails, and an unrelated commit still invalidates the version.

## Paired loopback sample

- Baseline: source commit `c0d78d5a029a6798cbd01b92fc1c5f201d84af88`;
  candidate: the single-graph change. Both CLI binaries were built with
  the same Makefile defaults and compiler on one x86-64 Linux worker,
  with the database on tmpfs. The same current Python HTTP service
  wrapper called both binaries.
- The dataset had 66 registered graphs, including the default. A
  64-graph unrelated workload and the one-edge target graph had 65
  committed WAL segments in total. The target query asked for one
  named graph through the ordinary read-only HTTP endpoint.
- Each round used 40 measurements per arm after four warm-up requests
  per arm. The script alternates order and measures loopback latency
  including CLI startup and graph/WAL acquisition. Every measured
  response was compared in full (including the catalog token), and
  the all-graph result was also checked for parity.

| Round | Baseline p50 (ms) | Selected graph p50 (ms) | Baseline p95 (ms) | Selected graph p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| 1 | 55.85 | 4.91 | 75.86 | 5.70 |
| 2 | 57.65 | 5.07 | 68.26 | 6.52 |
| 3 | 58.09 | 5.69 | 96.87 | 9.35 |

These are small, warm, serial samples for a query against one little
graph in a catalog with many unrelated WAL segments. They do not
estimate concurrent throughput, cold disk reads, or the performance of
SPARQL, all-graph traversal, or the optional resident worker. Catalog
metadata is still read in both arms.

## Reproduce

Build the baseline and the candidate separately, then run:

```sh
python3 tests/benchmark_exploration_scope.py \
  /path/to/baseline/build/triplebit build/triplebit
```

The harness creates its own disposable dataset.

## Explicit SPARQL dataset selectors

A separate sample tests the protocol query path using the same fixture
shape, but an ordinary direct POST to a persistent HTTP worker:
`SELECT ?o { <urn:start> <urn:p> ?o }` with `default-graph-uri=urn:target`.
The SPARQL baseline is `9ce6f5b31c6e3b521bc2e786c598e7a4e1b0c68c` (the
exploration optimization above is already present); the candidate adds
selective acquisition to the eager and disk SPARQL readers. Both arms
share the current Python HTTP service and the same temporary dataset in
each mode. Three rounds of 40 alternating requests per arm each returned
the same JSON; the ordinary unscoped result was also compared once.

| Worker mode | Round | Before p95 (ms) | After p95 (ms) |
| --- | ---: | ---: | ---: |
| Eager | 1 | 13.18 | 2.62 |
| Eager | 2 | 11.31 | 1.85 |
| Eager | 3 | 11.48 | 2.64 |
| Disk | 1 | 66.87 | 1.93 |
| Disk | 2 | 54.48 | 3.77 |
| Disk | 3 | 65.79 | 2.92 |

Run the same script with `--mode sparql-eager` or `--mode sparql-disk`.
These are Linux tmpfs, warm, loopback, serial samples. They show the
cost of opening unrelated graphs in this fixture. They do not estimate
an unscoped SPARQL speedup, long-running concurrency or cold-storage costs.
