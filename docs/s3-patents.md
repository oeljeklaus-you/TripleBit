# Single-node citation benchmark

The [Stanford SNAP citation network](https://snap.stanford.edu/data/cit-Patents.html)
contains real US patent references. Each unique directed citation becomes one
N-Triples statement. Take the first 1,000,000 and 10,000,000 distinct edges in
archive order. These nested prefixes exercise a single-predicate graph and
preserve the source ordering bias. They describe this workload only.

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
