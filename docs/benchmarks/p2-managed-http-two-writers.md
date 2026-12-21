# P2: two HTTP writers on one graph or separate graphs

The [existing one-writer HTTP probe](p2-managed-http-mix.md) and
[embedded graph-edit contention baseline](p2-managed-contention.md) use
different entry points. This probe fills one narrow gap: two clients offer
ground SPARQL DATA updates to both the same and separate graphs through
the real loopback HTTP adapter. The optional bounded DATA write path and
managed disk reads are used in both graph layouts. Nothing changes in the
engine or the service defaults.

Use one or two independent loopback Endpoint instances with the same
throwaway local catalog. One instance has a single reserved writer lane;
overlapping client requests need not overlap as native worker calls. Two
instances have their own writer lane and native children. The harness
measures worker-call intervals after acquiring each instance's writer
lock and excludes each lane's first call from the overlap count. It does
not measure how long a C++ process holds the catalog lock. Testing two
loopback instances against the same files is not a supported deployment
or evidence of multi-node replication.

## Reproduce

Run against an installed package with its corresponding Python service, on a
local filesystem with an empty dedicated scratch directory. Choose two
available CPUs and pin both orders to them. For example:

    TMPDIR=/path/to/empty-local-scratch taskset -c 0,1 \
      python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit \
        --endpoints 2 --seconds 25 > dual-ab.json
    TMPDIR=/path/to/empty-local-scratch taskset -c 0,1 \
      python3 tests/benchmark_managed_http_two_writers.py /path/to/triplebit \
        --endpoints 2 --seconds 25 --reverse > dual-ba.json

Repeat with `--endpoints 1` for the single-listener control. Endpoint counts
change the total number of reader and writer workers, so absolute performance
between endpoint counts is not an isolated A/B comparison.

The fixture starts both profiles from the same checkpointed RDF, two populated
graphs, one registered empty graph and the default graph. Writers update
distinct synthetic terms even in the shared graph. Each dispatched write is
one DELETE DATA / INSERT DATA transaction with two matching version witnesses
and a unique receipt triple. Both writers have the same scheduled due times
in both profiles. The harness counts missed slots, explicit busy rejections
and explicit HTTP 409 conflicts separately. It never retries a write, and
aborts if an unknown write outcome makes reconciliation impossible.

During the run each reader verifies a stable point and both matching RDF
witness terms in one response. After normal stop, a fresh native process
verifies the pinned catalog, exact graph roster and every RDF statement
against the acknowledged commits. A fresh read-only endpoint must serve
the final confirmed versions. Read or write percentiles use completed
responses and include client-side wait from the due time; p99 is omitted
below 1,000 samples. Missed, refused, conflicted or unconfirmed requests
preclude treating the successful-response distributions alone as equal
completed workloads, even if the offers match.

The current bounded SPARQL DATA helper begins a normal catalog transaction:
`DatasetStore::update_preferring_disk_data` calls `begin(directory)`.
A changed HEAD produces a conflict even if another normal transaction
touched a different graph. That is not the behavior of the separate
embedded raw graph-edit API, whose graph-scoped path can merge unrelated
commits. Moving writes between graph names can also change which WAL
segments readers traverse. Neither comparison isolates a single engine
subsystem or justifies relaxing the current isolation rules.

## Checkpointed fixed-load sample

The published v0.13.0 Linux package ran on two pinned virtual AMD EPYC
7763 CPUs with ext4 scratch storage. Each graph had 1,024 static triples;
each 25-second case offered 300 reads and 200 write attempts. Both local
services in the two-instance layout use the same binary and package.
These are small synthetic windows, not a service rating.

| Endpoint layout | Graph placement | Checked reads | Confirmed writes | HTTP 409 conflicts | Checked quads after reopen |
| --- | --- | ---: | ---: | ---: | ---: |
| One listener | Same graph | 300 | 200 | 0 | 2,256 |
| One listener | Separate graphs | 300 | 200 | 0 | 2,256 |
| Two listeners | Same graph | 300 | 100 | 100 | 2,156 |
| Two listeners | Separate graphs | 300 | 100 | 100 | 2,156 |

These cases had no missed slots, explicit server-busy responses or
unconfirmed queries. In two-listener trials run in opposite orders, 99
pairs of writer-worker intervals overlapped after ignoring each lane's
first call, in both graph layouts. Both profiles had the same number
of conflicts in these trials; moving one writer to a separate graph
did not bypass the catalog-wide write check. With one listener the
overlapping client requests were served by the serial writer lane.
Every case matched the expected RDF after re-opening. The counts
are observations under a deliberately aligned synthetic arrival pattern;
do not use them as a claim about p99, production conflict rate or
the scaling of the embedded raw graph-edit API.

## Effect of the existing opt-in writer coordinator

With the candidate at `acf0736`, the same harness can compare the existing
`--dataset-coordinate-writes` HTTP policy without changing any defaults.
The benchmark flag applies that policy to both write-enabled listeners.
The listeners still have separate worker lanes; the native writer coordinator
admits their writes one at a time before they capture the catalog.

Run on the same two CPUs and filesystem, using a fixed binary for all four
commands. The first two runs leave coordination off; the last two enable it.
Within each setting, reverse the same-graph/separate-graphs layout order.

    PYTHONPATH=python taskset -c 0,1 python3 tests/benchmark_managed_http_two_writers.py build/triplebit --seconds 12
    PYTHONPATH=python taskset -c 0,1 python3 tests/benchmark_managed_http_two_writers.py build/triplebit --seconds 12 --reverse
    PYTHONPATH=python taskset -c 0,1 python3 tests/benchmark_managed_http_two_writers.py build/triplebit --seconds 12 --coordinate-writes
    PYTHONPATH=python taskset -c 0,1 python3 tests/benchmark_managed_http_two_writers.py build/triplebit --seconds 12 --coordinate-writes --reverse

A Linux x86-64 run used two pinned CPUs, 1,024 static points per graph,
and 96 offered writes and 144 offered reads per layout. Both layout orders
used the same candidate binary (SHA-256
`5efbd3bae1c740e213ad2371442b83fa6d98dd4ec6bcabce76f7f47e924f4f36`).

| Layout order | Write graph | Coordination off: committed / conflicts | Coordination on: committed / conflicts |
|---|---|---:|---:|
| Same then separate | Same | 75 / 21 | 96 / 0 |
| Same then separate | Separate | 62 / 34 | 96 / 0 |
| Separate then same | Separate | 59 / 37 | 96 / 0 |
| Separate then same | Same | 56 / 40 | 96 / 0 |

Every case verified all 144 reads, observed overlapping native worker calls
after startup, and reconciled the exact RDF after re-opening. With
coordination on, every case reopened with 2,152 quads. No cases had missed
slots, busy responses, transport failures, or retried writes. These fixed
offered rates are not a capacity measurement. Because the number of completed
writes differed, compare the conflict counts, not latency percentiles as a
speedup. Both writers participated in the coordinator; this does not imply
coordination with clients that do not participate, shared-production
deployment support, or a change to the transaction isolation guarantees.
