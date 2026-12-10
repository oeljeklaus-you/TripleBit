# TripleBit read-only memory adjacency experiment

An optional research mode for one explicit predicate in the default graph of
a committed managed dataset. It builds outgoing and incoming CSR arrays of
32-bit IDs from the pinned disk view, including committed WAL edits. Within each
endpoint the index follows disk traversal order, including tie-breaking and
edge budgets. It does not change writes, WAL, recovery, or the native CLI.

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

## Resident HTTP traversal and version changes

The experimental worker is a separate, read-only process. The loopback service
keeps an index warm without changing the CLI's default storage path. The
feature is off unless both worker and predicate are configured. From the
v0.4.0 source tree, build the worker and start a read-only server on a small
sample dataset. The release archive and SDK do not install the worker.

~~~sh
make -j4 -f Makefile -f experiments/memory/Makefile \
  build/triplebit build/memory_worker
demo="$(mktemp -d)"
build/triplebit dataset-create "$demo/graph"
printf '%s\n' 'INSERT DATA { <urn:alice> <urn:knows> <urn:bob> .
  <urn:bob> <urn:knows> <urn:carol> . }' |
  build/triplebit dataset-update "$demo/graph" -
PYTHONPATH=python python3 -m triplebit_http.server "$demo/graph" \
  --dataset --binary build/triplebit --port 0 \
  --memory-explorer build/memory_worker \
  --memory-explorer-predicate urn:knows --memory-explorer-mib 256
~~~

Open the printed loopback URL at /workbench. Choose Shortest path, Default
graph, and predicate `urn:knows`; use `urn:alice` and `urn:carol` as endpoints. The response identifies the
route via X-TripleBit-Exploration-Backend. The index budget caps the index
allocation, not all process memory. The existing HTTP admission, versioning,
result size and query time budgets still apply.

Each query is admitted against the helper's pinned committed version. When
the managed catalog changes, a background supervisor retires the old helper
and builds from the new committed view, including ordinary WAL-backed commits
(without a checkpoint or service restart). It polls the catalog every 100 ms;
that poll triggers warming, not query version validation. Reads during warm-up,
other predicates and scopes, and busy or failed helpers use the existing disk
engine. Explicit stale tokens still receive HTTP 409. Reads already admitted to
the previous generation keep that coherent result and their original deadline.
The old helper releases its snapshot files when its admitted read finishes,
even without subsequent traffic.

The supervisor keeps at most two helpers across warming, active and draining
versions. Allocate up to twice `--memory-explorer-mib` for the index arrays,
plus WAL replay, per-worker operating overhead and HTTP/disk-query budgets.
This option is not a total RSS cap. A hung warm-up is abandoned after 120 seconds;
failed helpers retry with backoff. Cancelled or timed-out queries cannot feed
their reply to the next request. Neighbors, SPARQL and writes do not use this
helper. This remains opt-in and limited to shortest paths for the configured
predicate in the default graph.

~~~sh
make -j4 -f Makefile -f experiments/memory/Makefile build/memory_probe
PYTHONPATH=python python3 experiments/memory/http_worker_test.py \
  build/triplebit build/memory_probe build/memory_worker
PYTHONPATH=python python3 experiments/memory/version_switch_test.py \
  build/triplebit build/memory_probe build/memory_worker
PYTHONPATH=python python3 experiments/memory/rebuild_rss.py \
  build/triplebit build/memory_probe build/memory_worker --edges 1000000
node experiments/memory/http_worker_browser.mjs \
  build/triplebit build/memory_probe build/memory_worker
PYTHONPATH=python python3 experiments/memory/http_probe.py \
  build/triplebit "$work/patents" "$work/disk-1000.tsv" build/memory_worker
~~~

The browser check expects Node 22 and Chrome; set TRIPLEBIT_CHROME to use a
different Chrome executable. The benchmark runs with the original versioned
HTTP path unless a fourth argument names the worker, and checks every full path
against the same pinned native signatures.

The small HTTP and version-switch tests also run through CTest when Python is
available. The RSS probe uses Linux `/proc` and reports the sampled sum of the
helper processes' RSS; shared pages may count twice and other service processes
are excluded. A Linux x86-64, GCC `-O2` run on the 1,000,000-edge synthetic
fixture observed 20.6 MiB warm helper RSS and 41.4 MiB peak combined RSS at
10 ms sampling, with exactly two simultaneous helpers. This is not a general
resource bound or a latency benchmark.
