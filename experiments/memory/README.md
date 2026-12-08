# TripleBit read-only memory adjacency experiment

An optional research binary against v0.3.0. It does not change the production CLI,
HTTP service, disk format, writes, WAL, or recovery. It builds two CSR arrays
(outgoing and incoming) of 32-bit IDs for one explicit predicate in the default
graph on a clean, version-pinned managed snapshot. RDF spellings are resolved
only when assembling the selected path; the edge budget and ordering follow the
existing implementation. Other predicates/graph scopes use the existing
traversal; a WAL overlay is not supported by the constructor. The configured
budget covers CSR allocations, not total RSS. No cache is shared with HTTP.

## Reproduce

Install a C++20 toolchain, PCRE2 and Python 3.

~~~sh
make -j4 -f Makefile -f experiments/memory/Makefile \
  build/triplebit build/triplebit_tests build/memory_probe
build/triplebit_tests
work="$(mktemp -d)"
curl -fLsS https://snap.stanford.edu/data/cit-Patents.txt.gz -o "$work/cit-Patents.txt.gz"
python3 experiments/memory/prepare.py "$work"
cmp experiments/memory/cases.tsv "$work/cases.tsv"
build/memory_probe seed "$work/patents" "$work/graph.nt"
build/triplebit dataset-info "$work/patents"
python3 experiments/memory/stale_probe.py build/triplebit build/memory_probe "$work/tiny"
for cap in 1000 2000; do
  for mode in loaded csr disk csr loaded disk; do
    build/memory_probe "$mode" "$work/patents" "$work/cases.tsv" "$work/$mode-$cap.tsv" "$cap"
  done
  cmp "$work/disk-$cap.tsv" "$work/csr-$cap.tsv"
  cmp "$work/disk-$cap.tsv" "$work/loaded-$cap.tsv"
done
PYTHONPATH=python python3 experiments/memory/http_probe.py \
  build/triplebit "$work/patents" "$work/disk-1000.tsv"
~~~

The generator deduplicates in source order exactly as the S3 fixture. The
bundled, deterministic workload consists of 36 attempted shortest paths at
each hop bound (2, 3, 4), plus 36 cross-seed pairs. It is a directed,
single-predicate workload, not a generic SPARQL performance claim. Each native
run warms the same captured snapshot once, then takes seven passes; first-pass
signatures compare statuses, ordered edges, hops and examined-edge counts.
HTTP measures only the released wrapper, with a 1,000-edge limit.
