# Protocol point-query phase diagnostic

2026-12-24, baseline `a3eba71`. All measurements are private
instrumented native protocol builds (not production throughput).
Two 65,536/1,000,000 point datasets were queried using the same
alternating hot set and rotating key sequence as
`tests/benchmark_resident_worker_deadline.py`. 20 warmups and 1,000
measured results per scale and pass; 4,000 exact results, all HEADs
unchanged. The first pass measures the five enclosing phases, the
second additionally records nested storage calls. The latter per-call
logging perturbs timing and both passes were subject to host drift.

Median milliseconds (phase-only):

| Scale | Keys | Client | Preopen | Open | Query |
|---:|---|---:|---:|---:|---:|
| 65,536 | hot | .3747 | .0259 | .0531 | .1210 |
| 65,536 | rotating | .3921 | .0253 | .0521 | .1307 |
| 1,000,000 | hot | .5677 | .0341 | .0755 | .1778 |
| 1,000,000 | rotating | 6.7269 | .0276 | .0529 | 6.3192 |

During the second pass the million-point rotating query median was
only .4834 ms, hot .4504 ms. Do not conclude the large first-pass
latency is a repeatable disk latency. Nested call counts and costs
offer a more stable target:

| Scale | Keys | Median read calls | Record calls | Lexical lookups | Lower bounds | Lookup elapsed (ms) |
|---:|---|---:|---:|---:|---:|---:|
| 65,536 | hot | 211 | 170 | 2 | 8 | .1601 |
| 65,536 | rotating | 207 | 166 | 2 | 8 | .1811 |
| 1,000,000 | hot | 267 | 218 | 2 | 8 | .2000 |
| 1,000,000 | rotating | 262 | 214 | 2 | 8 | .2106 |

Open and parse were not the dominant measured phase. Eight lower-bound
calls for one indexed pattern prompted inspecting the query runtime:
protocol responses use output count and workspace/spill metrics, but
the full profile also constructs a plan and reads index/estimate
records for an additional explanatory cursor. Testing the removal of
those redundant probes requires preserving runtime counters, exact
results, deadlines, and the existing explicit explain/profile paths.

Reproduce on a separate checkout of the baseline: apply
[diagnostic patch](p3-protocol-point-phase-diagnostic.patch), or apply
just its CLI hunk for the phase-only pass. Build, run
`python tests/benchmark_protocol_point_phase.py PROBE_BINARY SEED_ROOT LOG_DIR`.
Generate the frozen seed directories using the recorded-write-pipeline
benchmark. Each point is `<urn:p:N> <urn:pred> <urn:v:N>`.
[Raw client/phase rows and per-request aggregate nested counts/times](p3-protocol-point-phase-diagnostic.json.gz).
Nested measurements overlap; do not add lookup, record and read durations.
