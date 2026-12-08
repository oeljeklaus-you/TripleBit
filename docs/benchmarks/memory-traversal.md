# Experimental memory traversal on 10 million edges

Measured 2026-12-08. This is a prototype result, not a released feature.

TripleBit v0.3.0 (6a424db), Apple M2 arm64, 8 GiB, macOS 26.3.1.
Stanford SNAP patent citation archive SHA-256: 9d05955aa997fbc84953c9eb7786675af80336a356404e75dc18aaa90d3553b0.
First 10,000,000 unique directed RDF edges in archive order; N-Triples SHA-256: b76201d588c97cfb66c648171845aedd3d7feaf335571d0f505aac4cdb7aefef.
Managed default graph reported 10,000,000 triples and zero WAL segments.

| Edge budget | Mode | Median of two native p95s (ms) | Median open / CSR build (ms) | Max peak RSS (MiB) |
|---:|---|---:|---:|---:|
| 1,000 | loaded | 0.2879 | 3056.87 / 0.00 | 1194.0 |
| 1,000 | disk | 21.5666 | 0.44 / 0.00 | 2.8 |
| 1,000 | csr | 0.1051 | 0.16 / 3323.47 | 104.7 |
| 2,000 | loaded | 0.2904 | 3048.87 / 0.00 | 1182.2 |
| 2,000 | disk | 21.6018 | 0.25 / 0.00 | 2.9 |
| 2,000 | csr | 0.0998 | 0.23 / 3121.26 | 104.7 |

CSR index capacity: 107,083,483 bytes (102.1 MiB); not a claim about memory cost for arbitrary graphs.
144 queries across 2-, 3- and 4-hop bounds, 1,008 samples per native run after warm-up. Ordered result signatures matched in all modes. At a 1,000-edge cap, 107 selected 2–4-hop paths were found and 37 cases did not return a path within the configured bounds. At 2,000 edges these counts were 108 and 36.
The standard engine suite passed. The extra 1,892 cases cover exact path and edge ordering, ties, limits, direction, literals, and rejected index allocation. A real commit against a disposable tiny fixture caused the old version token to be rejected.

No production HTTP acceleration is included. A resident process is required to keep the index across requests; the existing service starts a new CLI process per query. An integration must preserve version checks and fall back to committed-disk traversal during a rebuild.
Current loopback HTTP p95 was 32.9066 ms over 288 measured requests at the
1,000-edge budget. Returned path order, status and examined-edge count matched
the native versioned result; this is a baseline, not a measurement of CSR over HTTP.

## Method and limits

The input is the [Stanford SNAP patent citation network](https://snap.stanford.edu/data/cit-Patents.html), using the same deduplication and ordering as the [S3 fixture](../s3-patents.md). The prototype builds forward and reverse compact adjacency arrays for one explicit predicate in the default graph, with no unapplied graph edits. It resolves RDF terms on the returned path. The native timings exclude dataset open and index build; each median compares two independently recorded p95s at the same edge cap. The disk process RSS excludes the OS filesystem cache.

The full fixture generator, comparison harness, exact query corpus and measurements are in the separate local prototype commit 067ac3b. Neither that code nor the memory worker is included in this documentation change. No claim is made about other data distributions, named-graph traversal, generic SPARQL, write throughput or HTTP acceleration.
