# TripleBit read-only memory adjacency experiment

An optional research mode for one explicit predicate in one selected graph of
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
feature is off unless both worker and at least one predicate are configured. Build the
worker from the same source tree as the Python service and start it on a small
sample dataset. The release archive and SDK do not install the worker. The
v0.5.0 source also has an [explicit CMake install and disable workflow](../../docs/operations.md#optional-resident-helper-from-source).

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
predicate set in one selected graph.

### Select a named graph

On v0.5.0 or newer tagged source, add `--memory-explorer-graph urn:inventory`
when starting the service to build the index for that graph **instead of**
the default graph. In the workbench, choose the configured named graph and
predicate. Direct API requests pass `graph=urn:inventory`. The same IRI may
have different edges in another graph; the worker never searches it. Requests
for the default graph, a different named graph, `scope=all` or another predicate
use disk. Dropping the configured graph preserves the disk route's normal
not-found behavior; recreating it allows a fresh index. Blank node identifiers
still require the dataset version that issued them.

当前源码可用 `--memory-explorer-graph urn:inventory` 选择一个命名图，替换默认图的
内存索引。工作台仍须选中相同的图和谓词；跨图、其它图或其它谓词继续查磁盘。
这项配置从 v0.5.0 源码提供。多谓词查询有单独的精确集合配置，见下文。

~~~sh
make -j4 -f Makefile -f experiments/memory/Makefile build/memory_probe
PYTHONPATH=python python3 experiments/memory/http_worker_test.py \
  build/triplebit build/memory_probe build/memory_worker
PYTHONPATH=python python3 experiments/memory/version_switch_test.py \
  build/triplebit build/memory_probe build/memory_worker
PYTHONPATH=python python3 experiments/memory/named_graph_test.py \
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

The HTTP, version-switch, named-graph and predicate-subset fallback tests also
run through CTest when Python is available. The RSS probe uses Linux `/proc` and reports the sampled sum of the
helper processes' RSS; shared pages may count twice and other service processes
are excluded. A Linux x86-64, GCC `-O2` run on the 1,000,000-edge synthetic
fixture observed 20.6 MiB warm helper RSS and 41.4 MiB peak combined RSS at
10 ms sampling, with exactly two simultaneous helpers. This is not a general
resource bound or a latency benchmark.


### Select an exact predicate set

Repeat `--memory-explorer-predicate` (up to eight distinct absolute IRIs) to
index a set, for example `--memory-explorer-predicate urn:knows
--memory-explorer-predicate urn:works-with`. The HTTP request must repeat
`predicate` for that same set; ordering does not matter. Traversal can use
different selected predicates on successive hops and returns the RDF predicate
for each edge. The configured graph and the entire set share one
`--memory-explorer-mib` index-array cap per helper. If it cannot all fit, the
worker does not go ready; all queries continue on disk. Wildcard predicates,
different subsets and other graph scopes also use disk. This is a source-only
behavior; v0.4.0 remains single-predicate/default-graph.

简体中文：源码版可重复传入 `--memory-explorer-predicate`，为一个图预热最多 8 个
指定谓词。请求的谓词集合必须与配置完全一致，顺序无关。每条返回边保留原谓词。
全部谓词的索引共享单个进程的预算；不足时整个查询回退磁盘，不返回部分结果。

### Compare graph shapes on Linux

Run `python3 experiments/memory/shape_bench.py build/triplebit build/memory_worker`
after building the binaries above. It makes both fixtures in a temporary
directory, checks full response equality, and separates actual memory hits
from disk fallback. [M3 measurements and method](../../docs/benchmarks/m3-resident-shapes.md).


### Immutable dictionaries for volatile DATA generations

A changed volatile DATA generation with at least 16,384 lexical slots
(including the reserved unbound ID) can share its immutable dictionary
vector and lexical lookup map with preceding generations. Existing-term
edits avoid copying both containers. Small dictionaries retain the inline
path. The first novel term in a stage still copies both containers privately
before updating them, so novel-heavy writes are not promised the same gain.
Old reader pins retain their own immutable lexicon and generation; no change
to write serialization, request/version admission, memory caps, snapshot
formats or the durable WAL. Compressed predicate buckets and derived postings
still require their existing staging work. This is not a general graph,
multiwriter, HTTP, or durable database throughput claim.

Disabled in normal builds; for experimental evaluation only, use a clean
uniform build with compiler option
`-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1` throughout.
Compiler flags must be consistent across every library and test translation
unit; do not mix object files from different settings.

### Immutable endpoint postings for eligible volatile DATA swaps

An additional source-only experiment shares immutable endpoint postings and
applies a bounded incoming-posting overlay to a narrow existing-term DATA
swap: one DELETE DATA followed by one INSERT DATA, both with the same subject
and predicate and different known IRI objects in an eligible canonical
single-predicate volatile graph. Other edits rebuild the authoritative
postings. The overlay is bounded; old reader generations retain their own
postings. No change is made to durable WAL, snapshot format, writer admission,
or runtime memory limits.

Disabled in normal builds. For experimental evaluation of the tested
combination, use a fresh uniform build with both compiler definitions:

~~~sh
cmake -S . -B build-endpoint -DCMAKE_BUILD_TYPE=Release \
  '-DCMAKE_CXX_FLAGS=-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1 -DTRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA=1'
cmake --build build-endpoint --parallel
ctest --test-dir build-endpoint --output-on-failure
~~~

Do not mix objects built with different settings. This is not evidence of
general graph query speed, same-graph multiwriter throughput, durability, or
performance on novel terms, arbitrary graph shapes, and arbitrary updates.

### Same-partition compressed block pair fusion for existing-term DATA swaps

The optional B1 path retains the ordinary parser and receipt semantics and
fuses a narrow DELETE DATA + INSERT DATA pair with the same existing
predicate when both the subject/object and object/subject compressed
directions independently prove the exact unchanged rank partition. Both
replacement blocks are encoded before publishing the private generation.
Unsupported shapes, new terms, spans or rank changes use the original
authoritative path. Snapshot format, durable WAL and writer admission are
unchanged. This option requires the frozen dictionary option.

Disabled by default. To evaluate in a fresh uniform feature build:

~~~sh
cmake -S . -B build-block-pair -DCMAKE_BUILD_TYPE=Release \
  '-DCMAKE_CXX_FLAGS=-DTRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY=1 -DTRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION=1'
cmake --build build-block-pair --parallel
ctest --test-dir build-block-pair --output-on-failure
~~~

The endpoint posting option may be enabled independently or together with
B1; feature-combination correctness is tested separately. Do not mix
objects compiled with different feature definitions.

A guarded Linux experiment with the frozen dictionary enabled and endpoint
posting option disabled compared four independent volatile graphs, four
workers, existing-term swaps and 512 validated commits per arm. In two
matched OFF/ON comparisons, throughput was 128.28 to 135.81 and 114.40 to
135.69 commits/s (+5.88% and +18.61%); P95 write latency fell 10.44%
and 16.67%, and aggregate process RSS was effectively unchanged. CI
[bounded B1 prework ABBA run](https://github.com/oeljeklaus-you/TripleBit/actions/runs/52670084076).
This narrow synthetic write result is not a measurement of endpoint+B1
combined speed, general query throughput, same-graph multiple writers,
durability, or arbitrary update shapes.

### Explicit uniform volatile build availability

The three experimental paths remain **disabled by default**. Configure
TRIPLEBIT_VOLATILE_S2, TRIPLEBIT_VOLATILE_P1, and TRIPLEBIT_VOLATILE_B1
as AUTO, ON, or OFF; AUTO currently resolves to OFF. B1=ON requires
effective S2=ON. These options control compilation only: existing
per-stage runtime eligibility and ordinary fallback remain authoritative.

For a clean S2+P1 experimental build with B1 explicitly off:

~~~sh
cmake -S . -B build-volatile -DCMAKE_BUILD_TYPE=Release \
  -DTRIPLEBIT_VOLATILE_S2=ON -DTRIPLEBIT_VOLATILE_P1=ON -DTRIPLEBIT_VOLATILE_B1=OFF
cmake --build build-volatile --parallel
make BUILD=build-volatile-make TRIPLEBIT_VOLATILE_S2=ON TRIPLEBIT_VOLATILE_P1=ON TRIPLEBIT_VOLATILE_B1=OFF
~~~

The older global private compiler definitions above still select a complete
explicit legacy stack when all three public options are AUTO. Omitted
legacy definitions mean off. Do not mix explicit public options with raw
private definitions, use =0, or set feature macros per configuration.
CMake reports the effective policy in triplebit-volatile-policy.txt.
Make records it in its build directory and refuses to reuse unmarked objects
or a different feature layout: use a new BUILD directory or explicitly
clean the old one. Do not combine objects from different policies. These
build options do not change production defaults, persistence semantics,
or establish any new measured throughput improvement.
