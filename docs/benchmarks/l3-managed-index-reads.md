# L3: disk-indexed managed reads with writes and a checkpoint

The comparison uses the same Linux/x86-64 ext4 host and binary. The only
mode change is whether the managed HTTP worker opens entire committed graphs
in memory or uses their disk indexes. Both configurations run two clients
and use the same CLI writer, checking and committing twelve successive
versions. Each transaction updates both version markers atomically, one in
the default graph and the other in a named graph. The managed checkpoint
compacts both graphs with 64 MiB workspace per graph. The bounded writer
uses 4 MiB per graph in both cases, and the disk reader uses 1 MiB per graph.

Each HTTP read checks the pinned S3 patent point-query result bag and both
markers in one query. Neither marker may lag the other, and each reader's
observations must be monotonic. The writer checks exact edit counts and
records conflicts explicitly. Each trial captures reads that overlap the
active checkpoint and checks a final read after the writer finishes. It
also verifies the sorted full reopened N-Quads against independently
constructed expected bytes. These are paired observations, not stable
percentiles across runs or arbitrary query mixes.

## Reproduction

Prepare the exact [S3 fixtures](../s3-patents.md) under
`INPUT/scale-1000000` and `INPUT/scale-10000000`, each with `graph.nt`,
`manifest.json`, and a `managed-seed` built from the original
`snapshot.tb`. To create the seed, initialize a C++ `Dataset` from
`Store::open(snapshot)`, add empty named graph `<urn:other>`, and pass
it to `DatasetStore::create`. See the
[managed edit comparison](l3-managed-graph-edits.md).

After `make all`, run, exclusively and in this order:

```sh
python3 tests/l3_managed_overlap.py INPUT "$PWD" output-eager --read-backend eager
python3 tests/l3_managed_overlap.py INPUT "$PWD" output-disk --read-backend disk
```

No dataset files are touched except the fresh work copies under the two
output directories. The four raw `samples.json` documents contain individual
request durations, committed versions, checkpoint phases and exact reopened
digests. The entire response time is measured by the loopback client.

## Results

| Input edges | Read backend | Reads (during checkpoint) | Read p95 / p99, all | Slowest read | Acknowledged edits/s |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000,000 | eager | 18 (3) | 1,318 / 1,318 ms | 1,318 ms | 32.99 |
| 1,000,000 | disk | 40 (34) | 39 / 57 ms | 57 ms | 23.48 |
| 10,000,000 | eager | 18 (2) | 9,581 / 9,581 ms | 9,581 ms | 6.93 |
| 10,000,000 | disk | 142 (138) | 19 / 32 ms | 39 ms | 6.56 |

Small eager sample counts mean these percentiles should not be treated as
stable. Disk-indexed reads reduced observed read delays; this did not make
the writer or checkpoint faster. The 10M checkpoint took 6.81 s with eager
reads and 7.22 s with disk reads. In every trial, one stale writer attempt
conflicted and retried successfully without publishing an invalid candidate.

As a separate diagnostic, run the cross-graph SELECT once per mode via
`dataset-profile` against the same reopened ten-million-edge dataset after the
test, with no other clients. Both returned the same four rows. The default
CLI took 6.566 s end to end, of which 0.272 ms was the reported query engine
time. Disk-indexed CLI took 5.921 ms total with 0.434 ms of query engine
time. The gap is outside query execution, consistent with the eager store
materialization on each request. The end-to-end measurement also includes
process startup, parsing, and output.

Both backends matched the independently generated full reopened digests at
both scales. The [raw samples](l3/managed-index-reads.json) retain each
request and commit attempt, plus the separate CLI profile observations.
