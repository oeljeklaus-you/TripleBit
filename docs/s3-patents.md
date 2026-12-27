# Single-node citation benchmark

The [Stanford SNAP citation network](https://snap.stanford.edu/data/cit-Patents.html)
contains real US patent references. Each unique directed citation becomes one
N-Triples statement. Take the first 1,000,000 and 10,000,000 distinct edges in
archive order. These nested prefixes exercise a single-predicate graph and
preserve the source ordering bias. They describe this workload only.
See the [third-party provenance review](third-party-provenance.md#qualification-data-and-tools--验收数据与工具)
for the source archive pin, retained derived evidence and outstanding rights review.

## Reproduce the correctness comparison

Use Python 3.12, Java 21 and Apache Jena 5.4.0. From the repository root:

```sh
make -j2 build/triplebit
python3 -m venv bench-env
bench-env/bin/pip install pyoxigraph==0.5.4
work=$(mktemp -d)
curl -fLsS --retry 3 https://snap.stanford.edu/data/cit-Patents.txt.gz -o "$work/cit-Patents.txt.gz"
for n in 1000000 10000000; do
  bench-env/bin/python tests/s3_patents.py "$work/cit-Patents.txt.gz" "$work/scale-$n" "$n" build/triplebit /path/to/apache-jena-5.4.0/bin || exit 1
done
```

The script records SHA-256 hashes of the archive and each RDF input. SQLite
evaluates the three joins directly on the original integer edge pairs.
TripleBit, disk-backed Oxigraph and Jena TDB2 must match the imported count
and every projected IRI with its multiplicity. Each scale's manifest records
the anchor patent, exact queries and expected bags. The correctness report
records each engine's observed bags. The GitHub Actions workflow runs the
two scales sequentially and uploads these JSON files with host metadata.

S3 also requires separate performance observations for loading, storage,
resident memory, engine and HTTP reads, cache state, writes, checkpoint and
recovery. The correctness run supplies the input and reference answers for
those measurements.

After both correctness reports exist, repeat each import into an empty
database on the same machine that produced those reports:

```sh
for n in 1000000 10000000; do
  bench-env/bin/python tests/s3_imports.py "$work/scale-$n" build/triplebit /path/to/apache-jena-5.4.0/bin || exit 1
done
```

Each loader receives the same RDF bytes after a sequential read of the input.
`imports.json` records one wall-clock observation per loader from process
launch through exit, OS-reported maximum RSS (MiB), logical file bytes and
allocated file bytes after close. The log files contain the loader output.
Maximum RSS is the process high-water mark reported by wait4, not a sum of
concurrent processes. The Python startup cost is included for Oxigraph.

At [revision d8a50409](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46782697494)
all three stores matched the independent counts and result bags at both scales.
The [raw import observations](benchmarks/s3/d8a50409-imports.json) include
the reproduction commands, file sizes, maximum RSS and exact elapsed seconds.
On the 10M prefix TripleBit took 27.07 s, Jena TDB2 84.54 s and Oxigraph
26.02 s. These are individual wall-clock observations on the same runner.

## Native query latency

After preparing and verifying both scales on Linux, build the query drivers:

```sh
make -j2 build/s3_read
jena_lib="/path/to/apache-jena-5.4.0/lib/*"
javac -cp "$jena_lib" -d "$work" tests/S3Read.java
for n in 1000000 10000000; do
  bench-env/bin/python tests/s3_reads.py "$work/scale-$n" build/s3_read "$work:$jena_lib" || exit 1
done
```

For each point, star and three-hop query, each engine runs 20 sessions.
Every session starts a new process and opens the verified store. Before open,
the driver flushes individual database files and asks Linux to evict their
pages with POSIX_FADV_DONTNEED. “Cold” is the first query after open. Kernel
eviction is advisory and opening the store can populate pages. Five immediate
repeats on the same reader provide warm observations. The first Jena read
also includes first-use JVM costs. TripleBit uses its v5 disk reader with a
64 MiB workspace, Jena uses TDB2 and Oxigraph uses a read-only RocksDB store.

Native timings include query parsing, execution and materializing projected
IRIs. Process startup, database open, transport and result validation are
outside the timer. Every sample must reproduce the full reference bag.
`engine-reads.json` stores nanoseconds in session order (cold then five warm)
and nearest-rank p50/p95 for all 20 cold and 100 warm observations per case.

The [original native-read archive](benchmarks/s3/190b8894-native.zip) from
[190b8894](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46785406342)
includes both manifests, reference and observed bags, loader logs, runner
metadata and all 2,160 native latency samples. Its SHA-256 is
`851a371d8d1b6b45bc8bca7d458f16d7a39ad47f07a10f643f2b8c18b997f660`.
The table shows warm native p95 in milliseconds. The two prefixes have
different anchors and cardinalities. The 1M point, star and three-hop cases
return 18, 306 and 4 rows respectively. The 10M cases return 4, 12 and 60.

| Input | Engine | Point | Star | Three-hop |
|---|---|---:|---:|---:|
| 1M | TripleBit | 0.219 | 2.798 | 1.329 |
| 1M | Jena TDB2 | 5.855 | 23.772 | 9.048 |
| 1M | Oxigraph | 0.190 | 3.270 | 0.328 |
| 10M | TripleBit | 0.236 | 0.803 | 1.843 |
| 10M | Jena TDB2 | 4.756 | 6.120 | 9.308 |
| 10M | Oxigraph | 0.082 | 0.228 | 0.474 |

## Loopback HTTP query latency

On the same host, use the verified stores and the matching Fuseki 5.4.0 and
Oxigraph CLI 0.5.4 distributions. The workflow fetches the binaries.

```sh
for n in 1000000 10000000; do
  bench-env/bin/python tests/s3_http_reads.py "$work/scale-$n" build/triplebit /path/to/fuseki-server.jar /path/to/oxigraph || exit 1
done
```

Each session cold-advises the database files, starts a local service and
waits for an HTTP readiness response without issuing a SPARQL query. The
first POST and five warm POSTs use identical queries, fresh loopback
connections and SPARQL Results JSON. Each duration includes the connection,
request, full response and JSON decoding. Startup and the subsequent bag
comparison are excluded. Lazy initialization during a first request is
included. TripleBit uses one service worker with its 64 MiB disk reader.
`http-reads.json` uses the native report's sample layout and percentile rule.

## L3 checkpoint with a concurrent writer

Keep the S3 reader-only checkpoint comparison unchanged. For a separate
standalone v5 mixed-workload run, reuse its verified directory and base
snapshot with each binary. A separate CLI process commits distinct batches
during the same interval as the HTTP point-read probe. The runner requires
actual overlap, retains raw read and write start offsets/durations, counts
commits acknowledged during the checkpoint, and records optimistic and
exclusive retries when provided by checkpoint timing. It checks the full reopened RDF contents
against an independent sorted digest of the input, seed deletions and every
acknowledged new batch.

```sh
python3 tests/l3_checkpoint_concurrency.py /path/to/triplebit-before \
    --dataset-dir "$work/scale-1000000" --output l3-before-1m.json
python3 tests/l3_checkpoint_concurrency.py build/triplebit \
    --dataset-dir "$work/scale-1000000" --output l3-after-1m.json
```

Run on Linux; this harness uses GNU sort. Repeat for 10M on the same
host and report both scale results. The writer
throughput is measured over this writer's acknowledged run; an overlapping
attempt may acknowledge after publication. Wall time, per-phase timing and
raw samples are separate. Use `--fixture-rows 50000` only as a smoke test.
A sample with only a few overlapping reads is not a stable tail estimate.
This runner does not characterize managed catalog checkpointing or claim
parallel writer publication.
See the [1M and 10M same-host L3 result and raw archive](benchmarks/l3-checkpoint-ab.md).
See also the [shared-lock retry follow-up](benchmarks/l3-checkpoint-guarded.md).

## Sustained updates, restart and checkpoint

The mutation benchmark copies each verified store. One HTTP writer uses the
first 4,096 distinct citations in 64 batches, deletes an initial batch and
then rotates the absent batch for at least 60 seconds. Each acknowledged
transaction deletes 64 real edges and reinserts the previous 64. Record each
transaction duration, wall time and effective insert/delete throughput.
After stopping the writer service, time a fresh service through its first
correct ASK for an inserted and an absent edge. This restart uses the OS cache
left by the writer. All three stores then run a full native SELECT; GNU sort
and SHA-256 compare every recovered row, including multiplicity, with the
original RDF input minus the final absent batch. The files in the original
correctness run stay available for the next measurement.

The TripleBit checkpoint workload uses a separate fresh copy, deletes 4,096
real edges outside the point query's subject, and checks for a committed WAL
segment. One warmed loopback client issues sequential verified reads while a
second process checkpoints the database. Record the start offset and latency
for every request overlapping that command, plus nearest-rank p99, overlap
count, checkpoint time, reopened count and WAL reclamation. This number
describes TripleBit's WAL checkpoint. The current runner also records
p95 and the raw `checkpoint --timing` phases: directory lock acquisition,
journal discovery, graph/overlay preparation, encoding, snapshot file
flush/sync, rename plus parent directory sync, and WAL cleanup. These
times are monotonic nanoseconds and exclude HTTP read timing; the raw
overlapping HTTP observations remain separate. Other engines' maintenance operations
need their own measurement and description.

```sh
for n in 1000000 10000000; do
  d="$work/scale-$n"
  bench-env/bin/python tests/s3_mutations.py "$d" build/triplebit /path/to/apache-jena-5.4.0/bin /path/to/fuseki-server.jar /path/to/oxigraph || exit 1
  bench-env/bin/python tests/s3_checkpoint.py "$d" build/triplebit || exit 1
done
```

Run `bench-env/bin/python tests/s3_reference_maintenance.py "$d" /path/to/fuseki-server.jar`
for each scale with the standalone Maven `jena-fuseki-server:5.4.0` jar. On
another copy with the same deletions, Fuseki serves verified HTTP reads
while TDB2 compacts. The maintenance interval runs through the successful
task-status poll (10 ms polling interval). Oxigraph serves embedded SPARQL
reads during a live RocksDB checkpoint through `Store.backup` and reopens
the checkpoint for verification. Each duration includes the result bag check.
These operations do different work; the reported transport identifies the
two HTTP measurements and the native Oxigraph measurement. The workflow
archives `mutations.json`, `checkpoint.json` and `reference-maintenance.json`.

## Same-host reads, sustained updates and recovery at 1d9ccc33

The [unmodified Actions archive](benchmarks/s3/1d9ccc33-read-write.zip) for
[1d9ccc33](https://github.com/oeljeklaus-you/TripleBit/actions/runs/46786400004)
has SHA-256 `4392f799c344e43dfe87d8f51018716b99cc10679dbbb2ba11a09cd33b13796c`.
It includes native and HTTP cold/warm samples, import and storage results,
every sustained transaction duration, restart timings and recovery digests
from the same host. Warm HTTP p95 values below include JSON decoding.
The edit rate in each row applies to inserts and deletes separately.

| Triples | Engine | Point p95 (ms) | Star p95 (ms) | Three-hop p95 (ms) | Inserts/s and deletes/s | Restart to correct read (ms) |
|---|---|---:|---:|---:|---:|---:|
| 1M | TripleBit | 1.135 | 4.389 | 2.032 | 103.45 | 1235.3 |
| 1M | Jena | 10.219 | 23.881 | 12.678 | 9297.67 | 976.2 |
| 1M | Oxigraph | 0.447 | 2.266 | 0.475 | 3565.04 | 1917.5 |
| 10M | TripleBit | 1.201 | 1.578 | 2.835 | 97.13 | 1327.9 |
| 10M | Jena | 9.848 | 11.137 | 14.676 | 8601.42 | 1050.0 |
| 10M | Oxigraph | 0.340 | 0.456 | 0.624 | 4292.04 | 2625.2 |

All six reopened graphs matched the independent full-content digest. This
left 999,936 and 9,999,936 rows at the two scales after the final batch.
The separate TripleBit WAL checkpoint took 2.270 s and 11.895 s. Among
20 and 57 overlapping HTTP point reads, p99 reached 2.251 s and 11.845 s.
At these sample counts nearest-rank p99 is the longest observed request.
Reopening each checkpoint verified 995,904 and 9,995,904 rows respectively.
