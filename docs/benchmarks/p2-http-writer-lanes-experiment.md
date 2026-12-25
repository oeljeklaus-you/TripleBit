# Two coordinated HTTP writer lanes: measured, not retained

December 25, 2026. Base `852e54866fdcb342e985e583971747405abfd9ab`.
The managed HTTP service currently reserves one writer worker and three readers
when configured with four workers. Multiple clients can issue concurrently, but
recorded updates are serialized by the native coordinated writer gate. An
isolated experiment assigns two writer workers and two reader workers, and allows
only the unfenced recorded-write protocol frame `R` to reach the native gate
concurrently. This experiment does **not** implement an independent per-graph
transaction publication algorithm, and its unsafe-to-generalize mixed-operation
interactions (guarded writes, appends, other update frames) were not qualified.
The production server is unchanged.

Each profile used 65,536 point triples per named graph, two readers at 10
requests/s each, two writers at 8 requests/s each, a 12 s fixed offered schedule,
queue 16, coordinated bounded writes and durable recorded receipts. Same native
binary and cloud host, same synthetic input, real loopback HTTP. Baseline one
vs two endpoint examples have different total worker capacity and are not a
controlled comparison. Then a single endpoint ABBA experiment ran baseline,
candidate, candidate reversed order, and baseline reversed order, all with four
total workers. No absolute throughput/latency claims are made for production.
The reported p95 is wall time from scheduled due time among successful responses;
missed requests are counted, not disguised as successful measurements. P99 is
unreported because the fixture's minimum sample size is 1,000.

| Run | Graph layout | Successful reads | Successful writes | Read p95 ms | Write p95 ms | Overlapping writer worker calls (after startup) |
|---|---|---:|---:|---:|---:|---:|
| baseline-one-endpoint | shared | 240/240 | 192/192 | 63.400 | 76.184 | 0 |
| baseline-one-endpoint | disjoint | 240/240 | 192/192 | 86.119 | 91.087 | 0 |
| baseline-two-endpoint | disjoint | 240/240 | 192/192 | 48.022 | 65.392 | 93 |
| baseline-two-endpoint | shared | 240/240 | 192/192 | 57.103 | 65.898 | 94 |
| abba-a1 | shared | 235/240 | 189/192 | 66.928 | 92.598 | 0 |
| abba-a1 | disjoint | 240/240 | 192/192 | 37.544 | 44.114 | 0 |
| abba-b1 | shared | 240/240 | 192/192 | 103.597 | 133.585 | 99 |
| abba-b1 | disjoint | 221/240 | 179/192 | 171.476 | 159.267 | 84 |
| abba-b2 | disjoint | 236/240 | 190/192 | 148.357 | 167.659 | 90 |
| abba-b2 | shared | 227/240 | 184/192 | 205.585 | 217.845 | 91 |
| abba-a2 | disjoint | 223/240 | 184/192 | 169.395 | 164.085 | 0 |
| abba-a2 | shared | 238/240 | 190/192 | 107.423 | 93.910 | 0 |

Every accepted write was checked against its durable receipt, all nonaccepted
request IDs were checked as not observed, and the complete receipt version chain,
reopened exact RDF, graph roster and verification were validated. No transport loss,
busy or conflict occurred in these profiles; fewer successes reflect missed
scheduled slots. Two lanes did overlap, but shared-layout p95 was worse in both
paired rounds and disjoint results were mixed with large baseline run-to-run
variation. More workers did not remove the single native coordinated gate, which
serializes fresh recorded transactions. There is not enough evidence of a net
improvement to retain this candidate. Future work should shorten the native
critical path while preserving publication, replay, crash safety and read isolation;
never remove coordination merely to claim higher concurrency.

## Reproduction

The adjacent compressed patch is an **experiment only** and includes the benchmark
instrumentation change allowing single-endpoint overlap. Use two clean checkouts
of the exact base, applying the patch only to the candidate. Use the same native
binary for each invocation. From each checkout:

```sh
PYTHONPATH=python python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit \
  --seconds 12 --items 65536 --reads 10 --writes 8 --workers 4 --queue 16 \
  --endpoints 1 --coordinate-writes --recorded
```

Run baseline, candidate, candidate with `--reverse`, then baseline with `--reverse`.
The gzip JSON retains all measured events, receipt and reopened digest metadata and
both prior endpoint profiles. Synthetic data only, no production data or service
configuration changed.
