# Two coordinated recorded HTTP endpoints at 65,536 points per graph

Two independent local Endpoint instances use the same durable dataset and the
existing optional native writer coordinator. This repeats the [earlier
recorded workload](p3-recorded-dual-writers.md) at a larger scale and a higher
offered rate, not an equal-load comparison with that older result. Linux
x86-64, CPUs 4–7, native code at `df21a6d`, executable SHA-256
`92088b2dd81c2fb59a00c4ad7764d01644f7d4b6784d931aab78346425aa7566`,
installed HTTP wheel. Each fresh arm starts with two 65,536-point graphs,
four witness triples per graph and a registered empty graph. Maintenance is
intentionally off. Two readers and two recorded writers each offer eight
requests/s for 25 seconds (400 offered reads and writes per arm). The order
is shared/disjoint and then disjoint/shared from fresh datasets. All times
are request due-to-completion, milliseconds, not isolated lock time.

| Order | Graph layout | Reads | Recorded writes | Read p50/p95 | Write p50/p95 | Overlapping writer worker calls after startup |
|---|---|---:|---:|---:|---:|---:|
| Forward | shared | 400/400 | 400/400 | 23.563/47.777 | 29.029/77.630 | 198 |
| Forward | disjoint | 400/400 | 400/400 | 23.293/62.777 | 21.728/64.475 | 200 |
| Reverse | disjoint | 400/400 | 400/400 | 18.404/49.981 | 18.771/55.117 | 197 |
| Reverse | shared | 399/400 | 400/400 | 23.969/67.376 | 34.837/101.327 | 201 |

All 1,600 confirmed recorded writes (16/s offered and completed in each
window) and 1,599 completed reads are verified. One read slot was missed;
there were no missing committed receipts, busy responses, write conflicts
or transport losses. Every arm has a continuous committed catalog version
chain, exactly 400 WAL segments on reopen, and exactly 131,480 quads. Final
RDF digests agree across the two runs of each layout; shared and disjoint
are different logical workloads. The reopened read-only service returns
both final writer witnesses. The overlapping calls include coordinator
wait, so they do not prove simultaneous publication or multiple nodes.

The same-host result improves coverage of concurrent correctness and
bounded-load behavior, not power-loss, sustained indefinite writes,
production topology, or a stock-versus-stock competitor comparison.
No service defaults changed. Shared layout has higher observed write
latency than disjoint in both orders; one pair had unequal read completions.

```sh
taskset -c 4-7 python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit --coordinate-writes --recorded --items 65536 --seconds 25 --reads 8 --writes 8 --endpoints 2
taskset -c 4-7 python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit --coordinate-writes --recorded --items 65536 --seconds 25 --reads 8 --writes 8 --endpoints 2 --reverse
```

[Forward raw observations](p3-dual-endpoint-65k-forward.json.gz),
[reverse raw observations](p3-dual-endpoint-65k-reverse.json.gz).
