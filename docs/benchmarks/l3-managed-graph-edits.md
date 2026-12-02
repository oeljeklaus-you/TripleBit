# L3: disk-indexed managed graph edit

This is a single eager/bounded comparison for each fixture, not a sustained
throughput, tail-latency, or cold-cache benchmark. The bounded mode avoids
materializing the base to edit individual triples; it does not change WAL
durability, the conflict policy, or the catalog publication sequence.

## Reproduction

Use the pinned original patent graph fixtures from [S3](../s3-patents.md).
For each original `snapshot.tb`, create a managed seed with
`Dataset(Store::open(snapshot))`, an empty named graph `<urn:other>`, and
`DatasetStore::create`. Make two independent copies of that seed on the
same filesystem. Save the first line of `graph.nt` to `old.nt`, and put
`<urn:l3:bounded-write> <urn:commit> <urn:yes> .` into `new.nt`.

```text
BEGIN GRAPH EDITS
DELETE DEFAULT old.nt
INSERT DEFAULT new.nt
INSERT <urn:other> new.nt
COMMIT
```

Run `dataset-transaction DATASET edit.txn` once on one copy; run the same
binary and script with `--graph-memory-mib 1` on the second. Time each whole
CLI invocation and collect child high-water RSS using `getrusage` from a
fresh Python runner per invocation. One MiB is per touched graph, not
a process-wide cap. Both invocations must acknowledge one deletion and
two insertions.

Independently construct the expected N-Quads by removing the first triple
from the original RDF file and adding the two triples with their respective
graph labels. After each CLI exits, reopen and export the full dataset,
sort the result bytewise, and compare SHA-256 with the independent expected
sort. Verify existing base file hashes are unchanged.

## Observed samples on the same Linux/x86-64 ext4 host

| Fixture input edges | Eager elapsed ns | Eager peak RSS KiB | Disk indexed elapsed ns | Disk indexed peak RSS KiB |
| ---: | ---: | ---: | ---: | ---: |
| 1,000,000 | 1,043,077,719 | 212,764 | 10,001,641 | 9,344 |
| 10,000,000 | 6,103,470,242 | 1,064,544 | 11,512,182 | 9,344 |

Full reopened sorted N-Quads digests matched the independently generated
expected digests in both modes, and base snapshot bytes were unchanged:

- 1M: `a07763916334cd2f6fb63f1f045ebb2e8e733be206604a8500267f9658b8f491`
- 10M: `b1ba2e86aaea49ba44c98bd96cc1120012f05dc4ff17c27093bd34513f29ae76`

The single-commit trials start at zero WAL segments and time the eager
invocation first. They do not establish performance under WAL
accumulation, checkpoints, or overlapping HTTP clients.
