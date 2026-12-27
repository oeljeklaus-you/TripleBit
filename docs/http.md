# Optional HTTP service and Python SDK

From a checkout, build the CLI and start the endpoint against a standalone
snapshot. The server and client require Python 3.10 or newer. They have no
runtime dependencies outside the standard library.

```sh
make -j4 all
printf '<urn:a> <urn:label> "hello" .\n' | build/triplebit build - graph.tb
PYTHONPATH=python python3 -m triplebit_http.server graph.tb --binary build/triplebit --allow-update
```

Pass `--dataset` when the path is a managed dataset directory. SPARQL queries
then see the default graph and every named graph in one captured catalog, and
updates publish all affected graphs through one dataset commit.

Managed datasets also expose the W3C Graph Store Protocol at `/v1/data`.
Select the default graph with `?default` or an IRI-named graph with
`?graph=<percent-encoded-IRI>`. Percent-encode the UTF-8 graph parameter
exactly once as a URL component: an IRI containing `%2F` travels as
`%252F`, and an IRI fragment marker travels as `%23`. Malformed percent
escapes, invalid UTF-8, raw fragments and unescaped non-ASCII request
targets return a non-cacheable 400 before native graph dispatch; the
server never substitutes replacement characters or drops a fragment to
select a different graph. See the
[local lossless-selector qualification](benchmarks/lossless-graph-selector-qualification.md).
GET returns Turtle or N-Triples, or RDF/XML
and JSON-LD with the RDF extra. PUT replaces
one graph atomically, POST appends to it, and DELETE clears the default graph
or removes a named graph. N-Triples uploads use the native RDF parser and
are validated before a graph change is submitted. Invalid documents return
400 and do not change the target graph. Install the
`rdf` extra to accept Turtle, RDF/XML and JSON-LD as well.
HEAD returns GET's negotiated headers without a body. Each read resolves
the graph name and exports only that graph from one catalog snapshot.
A registered empty graph returns 200; a missing named graph returns 404.
For explicit named-graph PUT or POST, HTTP 201 means the committing
transaction created the graph; 204 means it already existed when the
transaction began. DELETE returns 204 when it removed an existing graph
and 404 for a missing graph (no mutation). These statuses no longer depend
on a separate existence query. Concurrent external writers may cause
409 (`conflict`, `write_outcome: not_committed`); the service never retries
the mutation automatically. A lost acknowledgement still does not prove
the outcome. The permanent default graph continues to return 204.
A POST to exactly `/v1/data` (no query string) instead creates a new
named graph and returns HTTP 201 with an absolute `urn:uuid:...`
identifier in the `Location` header and an empty response body. Use
that identifier as the raw graph name in `GET /v1/data?graph=<encoded-IRI>`
or `client.get_graph(iri)`; it is not a URL for the server to fetch.
For example:

```sh
curl -i -X POST http://127.0.0.1:7878/v1/data \
  -H 'Content-Type: application/n-triples' \
  --data-binary '<urn:a> <urn:p> "hello" .'
# Copy the returned Location IRI into the graph parameter.
curl -G http://127.0.0.1:7878/v1/data \
  --data-urlencode 'graph=urn:uuid:REPLACE-WITH-RETURNED-IDENTIFIER'
```

The generated name and document are created in one strict native
transaction. A collision returns 409 (`graph_exists`) without modifying
the existing graph; invalid input is rejected before submission. An
empty RDF document may create a registered empty graph. Creation uses
the same write admission, authentication, content and size restrictions
as other managed graph mutations, and does not grant scoped or read-only
credentials any new permission. The literal target is required: malformed,
empty or repeated explicit selectors are not requests to create a graph.
No direct graph URLs are exposed. A missing response after a write may
mean the graph was committed; retrying the POST can create another graph.
There is no write receipt or idempotency key for this operation.

The Python SDK provides `Client.create_graph(rdf, *, content_type="application/n-triples")`:

```python
from triplebit_http import Client, GraphCreationOutcomeUnknown, ServiceError

client = Client("http://127.0.0.1:7878")  # supply a write credential if enabled
try:
    iri = client.create_graph('<urn:a> <urn:p> "hello" .')
except GraphCreationOutcomeUnknown:
    # The graph may already exist. Inspect the graph catalog; do not
    # automatically repeat the non-idempotent POST.
    raise
except ServiceError as error:
    assert error.write_outcome == "not_committed"
    raise
print(iri, client.get_graph(iri))
```

Accepts a UTF-8 string or bytes (including an empty N-Triples document),
up to 1 MiB. For the four exact media types
`application/n-triples`, `text/turtle`, `application/rdf+xml` and
`application/ld+json`, the SDK uses the same server validations and RDF
extra requirements as the HTTP endpoint. Multipart remains available via
raw HTTP, not this method. The SDK sends one direct POST to the exact
numeric loopback origin with an explicit port, with no proxy,
redirect, automatic retry, or fetching of the returned Location. It
returns a name only after checking the API version, 201 status, zero
response length and exactly one canonical UUIDv4 URN.

Recognized, well-formed pre-publication rejections (including a confirmed
name collision) raise `ServiceError` with `write_outcome="not_committed"`.
Malformed or otherwise unconfirmed responses, network loss, and ambiguous
server failures raise `GraphCreationOutcomeUnknown` with
`write_outcome="unknown"`. The SDK does not expose the server-supplied
error message or headers in these exceptions. A catalog inspection is
not an idempotent receipt lookup and absence of a known IRI cannot
establish that the POST never committed. The separate source-preview
[Node.js graph writer](../sdk/javascript/README.md#create-a-new-managed-named-graph)
exposes the equivalent single-attempt `createGraph` method with
TypeScript declarations; the Node reader classes remain read-only.
The current [Java source SDK](../sdk/java/README.md#create-a-new-named-graph-source-sdk)
provides the same operation via `createGraph`, using a dedicated
single-exchange numeric-loopback socket to avoid JVM-wide retry policies.

For a managed graph read reviewed against a specific catalog, send the
version from `GET /v1/graphs` in `X-TripleBit-Expect-Version` on `GET` or
`HEAD /v1/data`. The selected graph is resolved and read from that one pin;
unrelated graph payloads are not opened. A stale version returns 409
(`stale_dataset`), even if the selected graph was since removed. A missing
graph at the reviewed version returns 404. These responses use
`Cache-Control: no-store`. This is not an HTTP cache validator or a write
precondition; mutations with the header are rejected. Unpinned requests
read the catalog current at capture without returning a version header.
A successful pinned response includes a single
`X-TripleBit-Dataset-Version` header with the matched version.

RDF/XML DTDs, external JSON-LD contexts and named JSON-LD graphs are rejected
without changing the target graph. Use inline contexts and TriG or N-Quads
via the CLI importer for datasets.

Optional single-document Turtle, RDF/XML and JSON-LD normalization runs
in a separate bounded worker with the remaining request deadline. It caps
parser triple-add work at 131,072, accumulated term bytes at 8 MiB and
normalized update bytes at 1 MiB. Expansion or timeout returns an error
before native mutation, without parser diagnostics or partial replacement.
N-Triples retains the existing native normalizer. The corresponding
RDF/XML and JSON-LD GET/HEAD encoding also runs in a separate process,
using only the already version-pinned native serialization and the
remaining request deadline. It stops output above 16 MiB; encoding
timeouts and oversized representations return errors rather than partial RDF.

Python clients can call `client.get_graph()` for the default graph or
`client.get_graph("urn:catalog")` for one registered name, as N-Triples.
The SDK limits buffered success responses to 16 MiB; the server can enforce
a lower limit. A registered empty graph returns an empty string and a
missing named graph returns `ServiceError(404, "graph_not_found", ...)`.
Use `client.get_graph("urn:catalog", version=page.version)` for a pinned
read. The client rejects a legacy server or response that does not confirm
the requested version. It does not retry at a different version.
These reads use ordinary Graph Store permissions; see the separate
graph-export-only profile for its fixed download route.

### Opt-in direct graph identification

The managed service can additionally address a named graph by its actual
request IRI, a restricted local subset of the [SPARQL 1.1 Graph Store
HTTP Protocol](https://www.w3.org/TR/sparql11-http-rdf-update/). Start with
`--dataset --dataset-direct-graph-store` (and `--allow-update` for writes).
Use a fixed numeric-loopback port if graph identifiers must remain stable
across restarts.

```sh
curl -X PUT -H 'Content-Type: application/n-triples' \
  --data-binary '<urn:s> <urn:p> <urn:o> .' \
  http://127.0.0.1:7878/v1/data/named/example
curl -H 'Accept: application/n-triples' \
  http://127.0.0.1:7878/v1/data/named/example
```

The graph name is exactly `http://127.0.0.1:7878/v1/data/named/example`,
also available through the indirect graph selector or SPARQL. GET, HEAD,
PUT, POST and DELETE reuse the normal managed Graph Store transaction and
version semantics. Relative IRIs in an optional RDF parser payload use
this request IRI as base. The direct route recognizes up to eight ASCII
path components (each 1–128 characters, starting with an alphanumeric,
followed by alphanumerics or `._~-`, total suffix up to 512 characters).
Encoded aliases, empty and dot components, queries and noncanonical
authorities are rejected. Four pinned W3C direct request sequences use
their original path suffixes under this local prefix; status, headers
and RDF result graphs are checked without rewriting the request RDF. No graph IRI is fetched, and the
graph's authority is the numeric local listener, not inferred from an
arbitrary Host header. The route is disabled by default, and unavailable
in fixed-catalog and restricted graph-credential modes. Existing read,
write, authentication, admission and ordinary indirect routing are
unchanged. This is not general arbitrary direct HTTP graph naming.

### Bounded multipart Graph Store POST

Starting in v0.7.0, the service accepts a flat `multipart/form-data` POST to one
explicit graph target (or a new graph via selector-free POST) when the RDF
extra is installed. Parts must declare
UTF-8 Turtle or N-Triples. Filenames are ignored, and nested parts, content
or transfer encodings, multipart PUT, and dataset documents are not
supported. The request is limited to 64 KiB, eight parts and 2 KiB of headers
per part. The parser limits expansion to 8,192 triples, 2,048 bytes per IRI,
and a 1 MiB term and normalized-update budget. It parses all parts before
submitting one graph update. Blank-node identities are distinct across
documents and preserved within each document.

The existing loopback, `--allow-update` and credential rules still apply;
the restricted graph credential profiles do not gain this route. A malformed
part, unsupported type, size limit or parsing deadline prevents submission of
any part. After submission, a lost response does not establish the outcome.
A retry with blank nodes can add fresh identities; check the target before
retrying.

The service listens on 127.0.0.1:7878. Omit `--allow-update` for read-only
operation. The local service uses four engine workers and queues up to sixteen additional requests by default. Set `--workers` and `--queue-size` to adjust these limits. Each active engine worker reuses a resident engine process. Its v5 disk view is refreshed when the base file, statistics or committed WAL generation changes. Legacy snapshots are reopened for each read. Reads may overlap, and updates made by this service execute one at a time. At capacity, additional query requests receive HTTP 503 (`busy`) before their bodies are read. Two connection slots are reserved for control traffic when the query slots are full.

For writable standalone snapshots and managed datasets (`--allow-update`)
with at least two engine workers, one worker runs updates and the remaining
workers handle reads. At most one running update plus `--queue-size` queued
updates can be admitted. The total admission limit remains
`--workers + --queue-size`. Additional raw or form-encoded updates receive
HTTP 503 (`busy`) with `Retry-After: 1` before execution. Updates waiting for the writer
worker cannot occupy read workers. This does not bypass global connection
limits, request parsing, or storage-level waits. Single-worker and read-only
configurations keep their original worker allocation.

For larger managed datasets, start the service with `--dataset --dataset-disk-reads`
to query each committed graph via its disk index rather than opening entire
graph payloads in memory. `--memory-mib` applies per graph in this mode;
catalog size, output buffers, scratch files and OS caches are separate.
Each query captures one catalog; concurrent writes and checkpoints do not
mix versions inside that query.
Slow scans still have to read their matching data. This switch does not
change the update path or the default managed reader.

For a writable managed service, `--dataset-bounded-data-writes` is an opt-in
way to avoid loading the complete graph for small `INSERT DATA` and
`DELETE DATA` requests. Every operation in a batch must contain only
ground terms (no blank nodes or variables) and target at most eight
already registered graphs. The configured graph workspace is divided into
equal shares across all distinct targets (default and named); each share
must be at least 64 KiB. Graph creation, more targets, insufficient budget
for the minimum shares, `WHERE` and protocol dataset selectors use the
original path. Graph workspace is not a whole-service RSS limit. An
eligible write that exhausts a selected workspace fails rather than
retrying with more memory. The whole request
still commits atomically under the existing conflict checks, and HTTP 204
is sent only after commit. The option requires both `--dataset` and
`--allow-update`; it neither enables updates nor grants a credential a
write role. It does not compact the WAL or change the reader: higher write
throughput can make the journal grow faster. Measure read latency and
checkpoint cadence for the intended workload separately. See the
[paired multi-graph DATA measurements](benchmarks/p2-bounded-multigraph-data.md).

For two local service processes intentionally sharing a managed dataset,
`--dataset-coordinate-writes` makes participating SPARQL writers take turns
**before** opening a transaction. Enable it on every participating service:
`--dataset --allow-update --dataset-coordinate-writes`. It can be combined
with bounded DATA writes. It does not grant write permission, coordinate
other CLI or embedded writers, or support graph-scoped credentials. Those
other writers still use the existing version and conflict checks. Keep one
write-enabled service for ordinary deployments; this option is not clustering.

The native worker keeps the coordinator lock until the transaction ends,
including if the HTTP process disappears while the native worker is still
running. The coordinator and WAL write-admission locks share one
`--timeout-ms` budget. It doesn't cover the HTTP queue, the reader/vacuum
pin, or execution after admission. The service does not replay writes.
Use the same local filesystem directory with working file locks; never
remove or replace `HTTP-WRITER` or `WRITERS` while the dataset is in use.
No format or default behavior changes.

Memory and query time budgets default to 64 MiB and 30 seconds. Request
bodies are limited to 1 MiB, and response bodies to 16 MiB. SPARQL POST,
Explain and Graph Store request bodies use an absolute `--timeout-ms`
budget from admission in addition to the existing idle timeout. Incomplete
bodies return 504 `timeout` without dispatching an engine write; admission
is released and the connection closes. A separate absolute request-line
and header deadline defaults to ten seconds (override with
`--request-header-timeout-ms 100..60000`). Incomplete headers are closed
before application dispatch, even if bytes arrive continually. Neither
bound guarantees post-dispatch write confirmation or total round-trip time. The database
workspace budget covers engine-managed allocations; result spooling,
process memory and OS caches are separate. A recognized native workspace
refusal during an ordinary read or Graph Store export returns 422
`memory_budget` without exposing native diagnostics; missing or corrupt
components remain errors, not budget refusals. Use this endpoint within a
trusted local deployment.

### Results larger than the HTTP cap

Use an indexed standalone snapshot and stream the CLI response to a file:

```sh
triplebit query graph.tb query.rq --memory-mib 1 --format tsv > result.tsv
```

Check the command's exit status before consuming the file; a failed local
query can leave partial output. Increase the workspace if the query shape
needs it. The managed dataset CLI can instead open one explicit version-pinned disk graph:
`dataset-query data query.rq --graph DEFAULT --expect-version TOKEN --graph-memory-mib 4 --format tsv`.
Use `--output result.tsv` for atomic local publication.
CI's [bounded export fixture](../tests/bounded_result_export.py) verifies
all 48,000 SELECT rows in a ~36 MiB result, with a 1 MiB engine workspace
and measured CLI peak RSS below 32 MiB. The same query receives HTTP 413
on the interactive endpoint; the service still handles the next request.
The fixture budget is not a blanket memory ceiling for other queries.

#### Opt-in managed disk bulk TSV export

Current source adds a separate authenticated local-only export route:

```sh
triplebit-serve data --binary ./build/triplebit --dataset --dataset-disk-reads \
  --auth-config /path/to/owner-only-credentials.json --dataset-bulk-export-mib 64
```

The configured result cap is **1–64 MiB** and disabled by default. The
interactive 16 MiB cap is unchanged. This profile requires a broad `read`
or `operator` credential in auth policy version 1 or 2; graph-scoped,
receipt-monitor and write-only credentials cannot use it. It requires
managed disk reads, no fixed-catalog mode and no server service base.
Existing loopback HTTP or explicitly configured verified local HTTPS
transport is unchanged. Do not expose it directly to remote networks.

`POST /v1/export-query?default` or
`POST /v1/export-query?graph=urn%3Ainventory`:

- Exactly one explicit physical graph selector (named graph must be
  registered); the selected graph is presented as the query default graph.
- `Content-Type: application/sparql-query`, `Accept: text/tab-separated-values`,
  one `X-TripleBit-Expect-Version` (from the managed graph catalog), and
  ordinary bearer authorization. UTF-8 SELECT request ≤64 KiB.
- Native parsed SELECT only. Dataset clauses and every GRAPH clause,
  including those inside subqueries or expression witnesses, are refused.
  ASK, graph results, updates, remote SERVICE, and output paths are not
  accepted. This is not a widened graph-scoped authorization profile.
- Optional `X-TripleBit-Query-ID` registers the operation with the existing
  operator query listing/cancellation, including during download.
- Shared admission, read workspace and absolute request deadline also
  apply here. One export per process holds a separate slot from body
  admission through native completion **and download**. Concurrent
  export refusal is 503 `busy`; no ticket, background retry or cached
  result is created.

The server drains native stdout in bounded chunks into an anonymous
temporary file under its local OS temporary-file facility. Output is
bounded before writing each chunk. The complete child must exit
successfully, with exact selected catalog version, before HTTP 200.
Only then the response includes `Content-Length`,
`X-TripleBit-Dataset-Version`, `X-TripleBit-Result-SHA256` (lower-case
hex SHA-256 of the exact TSV bytes), `Cache-Control: no-store`, and
`Content-Type: text/tab-separated-values; charset=utf-8`.

Stale versions return 409 `stale_dataset`; unknown selected graph 404;
unsupported syntax/scope 400; cap 413 `result_too_large`; recognized
workspace refusal 422; timeout 504; spool storage exhaustion 507. Native
integrity or other engine failure does not produce a successful response.
The temporary file and child are cleaned up after normal completion,
observed disconnect, cancellation, or deadline, subject to the OS
returning from filesystem operations. Error delivery at an expired
deadline is best effort; a client can see a transport failure instead.
Cancellation after successful headers or a slow/failed transfer can only
abort the connection, not send a second HTTP status. A client must verify
both length and SHA-256 before treating any downloaded bytes as complete.
The digest detects truncation/corruption, not authenticity on untrusted
transport. The result is not a persisted server file and the endpoint
never accepts a destination path.

The Python SDK also offers a verified, one-shot, read-only binary stream:

```python
import os
from triplebit_http import Client

client = Client("http://127.0.0.1:7878", token=os.environ["TRIPLEBIT_API_TOKEN"])
with client.export_default_query_tsv(
    "SELECT ?s ?p ?o { ?s ?p ?o }",
    version=os.environ["TRIPLEBIT_CATALOG_VERSION"],
    query_id="local-report",
) as result:
    print(result.dataset_version, result.byte_count, result.sha256)
    with result.open_stream() as stream:
        for row in stream:
            pass  # consume exact UTF-8 TSV bytes, not parsed RDF cells
```

Use `export_named_query_tsv(raw_iri, sparql, version=version)` to select one
registered named graph. These methods require the original numeric-loopback
authenticated origin, optionally with the client's verified TLS configuration.
No redirects, proxies or automatic retry; one absolute monotonic deadline covers
the exchange and local verification (a finite positive client timeout of at most
one day). Success requires an exact version, length, hash, UTF-8 and TSV record
framing; ordinary query behavior and the server's existing caps are unchanged.
The owner-only POSIX temporary directory/file is unlinked immediately after
opening private write and read-only descriptors. Only the verified read-only
stream is exposed, once; close the result or use its context manager. A process
crash during the brief initial named allocation can leave a private orphan.
Unsupported permission semantics fail closed. This does not authenticate an
untrusted plaintext peer or interpret RDF cells. See the [Python SDK local qualification](benchmarks/p1-python-bulk-export-qualification.md)
for exact independently checked large-result and installed-wheel evidence.

For example, a raw local client can stream the verified result into a
temporary destination of its own choosing. No redirects or automatic
retries:

```python
import hashlib
import http.client
import os
import tempfile

connection = http.client.HTTPConnection("127.0.0.1", 7878, timeout=30)
try:
    connection.request("POST", "/v1/export-query?default",
                       body=b"SELECT ?s ?p ?o { ?s ?p ?o }", headers={
        "Authorization": "Bearer " + os.environ["TRIPLEBIT_API_TOKEN"],
        "X-TripleBit-Expect-Version": os.environ["TRIPLEBIT_CATALOG_VERSION"],
        "Content-Type": "application/sparql-query",
        "Accept": "text/tab-separated-values",
    })
    response = connection.getresponse()
    if response.status != 200:
        raise RuntimeError(f"export refused ({response.status})")
    length = int(response.getheader("Content-Length"))
    if not 0 < length <= 64 * 1024 * 1024:
        raise RuntimeError("invalid export length")
    if response.getheader("X-TripleBit-Dataset-Version") != os.environ["TRIPLEBIT_CATALOG_VERSION"]:
        raise RuntimeError("unexpected catalog version")
    digest = hashlib.sha256()
    size = 0
    with tempfile.TemporaryFile("w+b") as staged:
        while piece := response.read(65536):
            size += len(piece)
            if size > length:
                raise RuntimeError("oversized response")
            digest.update(piece)
            staged.write(piece)
        if size != length or digest.hexdigest() != response.getheader("X-TripleBit-Result-SHA256"):
            raise RuntimeError("incomplete or corrupt response")
        staged.seek(0)
        # Consume/copy only the now verified TSV bytes.
finally:
    connection.close()
```

For HTTPS use an `HTTPSConnection` with standard certificate trust
(or an explicitly trusted CA) and numeric loopback identity verification.
The raw example alone implies no SDK or release-platform qualification.
See the [local functional qualification and retained adverse observations](benchmarks/bulk-tsv-functional-qualification.md).

Run this example with `PYTHONPATH=python python3 example.py`. The same
client package can also be installed from the `python/` directory.

```python
from triplebit_http import Client, ServiceError

client = Client("http://127.0.0.1:7878")
client.update('INSERT DATA { <urn:b> <urn:label> "北京"@zh }')
table = client.query("SELECT ?s ?label { ?s <urn:label> ?label } ORDER BY ?s")
print(table.columns, table.rows)
assert client.query('ASK { <urn:b> <urn:label> "北京"@zh }')
try:
    client.query("SELECT {")
except ServiceError as error:
    print(error.status, error.code, str(error))
```

### Liveness and managed readiness

`GET /v1/live` returns HTTP 200 with `{"status":"alive"}` in either mode.
It checks the listener, not the data. In managed mode (`--dataset`),
`GET /v1/ready` invokes the read-only `dataset-health` metadata check. A
200 response includes `status: "ready"`, `check: "metadata"`, `graphs`,
`named_graphs`, and `wal_segments`. A 503 response has `status: "not_ready"`
with a `reason`: `metadata_unavailable`, `probe_timeout`, `probe_busy`, or
`probe_failed`. Database paths and diagnostics are not sent over HTTP.

The metadata subprocess is limited to two seconds and one probe at a time.
The endpoints use existing reserved control connections, not SPARQL engine
workers; global connection saturation can still return 503 `busy`.
Responses are not cached. After a missing component is restored, the next
successful probe returns 200 without restarting the process. Use
`dataset-verify` for integrity checking; readiness does not replay the WAL
or validate all RDF payloads. Standalone snapshot mode has no
`/v1/ready` endpoint yet.

### Scope eligible disk reads to the default graph

For a managed dataset with many named graphs, add
`--dataset-scope-default-reads` to `--dataset --dataset-disk-reads` to
open only the default graph for simple SELECT and ASK over a plain triple
conjunction, without dataset clauses. Filter-free conjunctions can combine
ordinary triples with inline or trailing `VALUES`; the normal evaluator
still preserves duplicates and `UNDEF`. Alternatively a conjunction
may have up to eight elementary scalar predicates per
group, expressed as separate FILTERs or a bounded boolean tree of binary
`&&` and `||` or unary `!`, with every leaf's variables bound by mandatory triples. For example,
`FILTER(sameTerm(?boundVariable, <iri>))` (either argument order).
Elementary `=`, `!=`, `<`, `<=`, `>` or `>=` comparisons between
two mandatory variables, or a variable and a recognized constant RDF term, also qualify, including
numeric, string, language-tagged, boolean, IRI, date and date-time values.
The normal evaluator handles promotion, types and comparison errors.
These basic nonaggregate SELECT forms also admit ORDER BY with up to 16
plain variable sort keys (including ASC/DESC), LIMIT and OFFSET. Sorting
and slicing are performed by the original evaluator; expression sort keys
and ordering over the separate OPTIONAL, UNION and path slices are excluded.
A conjunction of ordinary triples, with the same bounded scalar filters or no filters, also admits SELECT with
COUNT(*) or COUNT, SUM, AVG, MIN and MAX of a variable (including DISTINCT),
variable-only grouping, projections and sort keys. Inline and trailing VALUES can be combined with the same bounded filters
when every filter leaf has a mandatory triple binding.
The original aggregation and slicing semantics remain in the evaluator.
A separate filter-free SELECT/ASK slice allows one flat OPTIONAL branch
of ordinary default-graph triples alongside mandatory ordinary triples.
It does not combine OPTIONAL with VALUES, aggregates, nested groups or
expressions; the original left join preserves multiplicity and unbound cells.
A separate filter-free SELECT/ASK conjunction may use ordinary triple and
property-path steps (including closures, inverse and zero-length paths).
It requires at least one path and excludes OPTIONAL, VALUES, aggregates and
other expressions; the original path evaluator and work limits remain.
A single flat UNION of 2–16 nonempty ordinary triple branches can also
qualify; no filters, nested groups, OPTIONAL, paths, VALUES, aggregates,
DISTINCT, LIMIT, OFFSET or other modifiers are admitted in this slice.
The normal UNION evaluator preserves duplicate and unbound solutions.
A separate correlated existence slice admits up to eight outer
`FILTER EXISTS` / `FILTER NOT EXISTS` filters over nonempty flat groups of
ordinary triples. The outer mandatory group must also contain ordinary
triples. Nested filters, compound expressions, optional or path steps,
subqueries and variable graph names retain the original path. The original
evaluator preserves correlation and RDF result semantics.
Each read acquires a new pin on one committed catalog, so later commits
remain visible. Graph clauses, other expressions (including more complex EXISTS),
other property-path shapes, other ORDER BY and aggregate shapes, explicit protocol selectors
and graph-producing queries outside the following CONSTRUCT slice keep their existing paths
for default-graph scoping. Textual dataset clauses use the independent named scope described below.
A basic CONSTRUCT over ordinary mandatory triples uses the same graph-local
scalar FILTER and inline/trailing VALUES eligibility. The three separate,
filter-free flat OPTIONAL, UNION and property-path slices above also admit
CONSTRUCT with the same restrictions. They are not combined with one another,
VALUES, ordering, grouping, aggregates, variable graphs or dataset selectors.
The existing template evaluator deduplicates output, omits triples with
unbound optional variables and preserves per-solution blank nodes.
Fixed-catalog mode still admits SELECT and ASK only.
A missing default payload still fails the query; a missing unrelated
payload does not block an eligible default-only read. Readiness still
checks the complete catalog. No graph permissions, write behavior, or
default mode changes. In fixed-catalog mode the scoped read still checks
the exact whole-catalog token before opening the default graph. The option
is not compatible with graph-scoped credentials. See the [paired loopback measurements](benchmarks/p2-default-disk-scope.md).

### Scope eligible disk reads to a constant named graph

With a managed, disk-indexed dataset, the independent opt-in
`--dataset-scope-named-reads` opens only the graphs needed by an eligible
`SELECT` or `ASK` whose top-level group is a conjunction of one or more
constant `GRAPH <absolute-iri> { ... }` clauses containing nonempty
ordinary basic triples, optionally with ordinary default-graph triples.
For the simple SELECT/ASK slice and supported variable aggregates, inline
VALUES in the outer group or graph groups and trailing VALUES can bind those
triples. Each GRAPH clause must still contain a basic triple; VALUES-only graph
groups and graph-variable bindings remain on the existing path.
The same simple slice also permits up to eight scalar predicate leaves per
group, as separate FILTERs or bounded boolean trees of binary `&&` and
`||` or unary `!`, including
`FILTER(sameTerm(?boundVariable, <urn:example>))` (either operand order).
Each inner GRAPH filter variable must occur in a mandatory local triple;
outer filter variables may be bound by mandatory triples in any of the
selected graphs. The same variable-to-variable and variable-to-constant
scalar comparison forms as the default-graph slice also qualify. The original
evaluator applies RDF identity or value comparison to the original
bindings, including boolean error and value comparison semantics.
Unbound variables, other filters and non-boolean expression trees
retain the existing path. The basic nonaggregate SELECT
forms accept the same variable-only ORDER BY and paging slice as default
reads, including ORDER BY of a variable not projected in the result.
A separate filter-free SELECT/ASK slice admits at most one outer flat
OPTIONAL branch of ordinary default triples and/or constant GRAPH clauses
containing only ordinary triples. A mandatory constant GRAPH clause may
itself contain one flat OPTIONAL of ordinary local triples. At least one
mandatory triple or constant GRAPH clause is required, and each GRAPH
group must have a mandatory triple. All graphs referenced on the optional
side are selected too; a missing registered payload remains an error, not
an unbound solution. No VALUES, filters, aggregates, nested OPTIONALs
or graph variables enter this slice. The original left-join evaluator
produces the same bags and unbound cells.
A filter-free conjunction of ordinary triple and property-path steps over
constant GRAPH clauses and/or the default graph also qualifies; no OPTIONAL,
VALUES, filters, aggregates, or arbitrary expressions enter this path slice.
Each path stays within its active graph, and every selected graph is opened
under the same catalog pin; the original evaluator performs path traversal.
A single flat UNION of 2–16 nonempty branches may occur inside a constant
GRAPH or at the outer level across ordinary default triples and/or
constant GRAPH basic groups. Every referenced graph is selected, even
when a different branch could satisfy ASK. It has the same exclusions as
the default-graph UNION slice and preserves full RDF result bags.
The separate outer EXISTS / NOT EXISTS slice also accepts constant GRAPH
basic groups in the mandatory conjunction and in each flat existence
pattern. All referenced graphs, including those under negative conditions,
are opened under the same pin; a missing registered payload is an error
rather than a false existence match. No nested graph filters, variable
graphs, paths, modifiers involving expressions or aggregate queries are
admitted in this slice. CONSTRUCT retains its original template evaluator.
Up to 16 distinct constant named graphs are admitted. Repeated graph
names share one view. The original SPARQL query is still evaluated with
its original named graph identity, cross-graph joins, shared blank nodes
and bag semantics. Missing names yield no matches, an existing empty graph
remains empty, and a missing or damaged required payload fails the read.
The default graph is opened only if explicitly required; unrelated
named payloads are not opened for eligible reads. A SELECT with
`COUNT(*)`, or `COUNT(?variable)`, `SUM(?variable)`, `AVG(?variable)`,
`MIN(?variable)` and `MAX(?variable)` (including DISTINCT) over these same
basic bindings also qualifies with bounded scalar boolean filters and
inline/trailing VALUES (separately or in combination), with optional variable-only GROUP BY and variable-only ORDER BY
(including aggregate aliases), LIMIT and OFFSET. The original aggregation and ordering
still run, including numeric promotion, errors, and empty or missing graph results.

Each request pins a fresh catalog; fixed-catalog reads check its exact
whole-catalog version before looking up the graph. Readiness still checks
all registered payloads. The flag is separate from
`--dataset-scope-default-reads` and its optional replay cache; it
does not turn default-graph scoping or caching on. Variable graph names,
empty graph groups, other property-path shapes, other groups or filters, complex
expressions, HAVING, SAMPLE, GROUP_CONCAT, other aggregate expressions, other ordering, other VALUES forms, dataset
clauses outside the explicit-source slice below, explicit protocol selectors,
and other graph-producing forms keep their existing behavior. The basic CONSTRUCT slice additionally supports the same
mandatory ordinary triples across constant named graphs (and the default
graph, when referenced), bounded FILTERs and inline/trailing VALUES. It keeps
the original template evaluator and shared source blank-node identity.
CONSTRUCT also admits the same separate filter-free flat OPTIONAL, UNION,
and property-path slices described above; the same no-ordering/no-grouping
eligibility and fixed-catalog restrictions apply. The option changes
neither write behavior nor permissions, and cannot be combined with
graph-scoped credential profiles. It remains off by default.

The named scope additionally recognizes a textual SPARQL `FROM` /
`FROM NAMED` dataset clause with up to 16 distinct absolute source IRIs.
Only those physical named sources are opened under the same committed pin;
the physical default and other named graphs are not opened. The evaluator
still forms the declared default RDF union, preserves named graph identities
and shared blank nodes, handles graph-variable bindings and expressions
over the selected dataset, and rejects unregistered source names. This
works for SELECT, ASK, CONSTRUCT and outgoing DESCRIBE. A larger or
non-absolute source list retains the previous full-catalog path; protocol
dataset selectors retain their separate handling and fixed-catalog mode
still permits only SELECT/ASK. The existing required-payload integrity and
readiness checks remain unchanged.

See the
[paired constant-graph measurements](benchmarks/p2-named-disk-scope.md)
[paired multi-graph JOIN measurements](benchmarks/p2-multi-named-disk-scope.md),
and [paired count measurements](benchmarks/p2-named-disk-counts.md) and
[paired variable aggregate measurements](benchmarks/p2-variable-aggregate-scope.md),
and [paired boolean filter measurements](benchmarks/p2-boolean-filter-scope.md),
and [paired VALUES aggregate measurements](benchmarks/p2-values-aggregate-scope.md).

### Fixed-version managed reads

After checking the restored catalog against its expected version, start a
separate loopback service with the **target** version from the restore
receipt or later verification. Do not pass the source catalog's version.

```sh
triplebit-serve ./restored-catalog --binary ./bin/triplebit --port 7878 \
  --dataset --dataset-disk-reads --fixed-catalog-version "$verified_target_version"
```

A stale version prevents startup. Each native SELECT/ASK read checks the
same expected version when it opens the catalog. If the catalog advances,
queries return HTTP 409 with `stale_dataset` and no results; the service
does not follow the new version or retain an old snapshot indefinitely.

By default only loopback `/v1/sparql` SELECT/ASK and liveness are available.
Liveness does not report whether the catalog is still at that version.
Opt in with `--fixed-catalog-readiness` to also enable `GET /v1/ready`.
That probe checks the exact catalog token and its component metadata before
reporting a version. If the catalog advances, it returns HTTP 503 with
reason `stale_dataset` and does not report readiness for the new catalog.
A missing or damaged component also returns 503. The response is not
cached and is not a full integrity check. When API authentication is enabled,
the same operator credential requirement applies as on ordinary readiness.

Python operators can call `client.dataset_readiness()` on either kind of
managed service. It returns `DatasetReadiness(ready=True, ...)` with the
component counts and the exact version when the fixed probe supplies it.
A structured HTTP 503 returns `ready=False` with its reason;
HTTP 401/403, version mismatches and invalid responses raise `ServiceError`.
Use this for polling, not as a guarantee that a later query still uses
the same catalog.
Writes, dataset selectors, readiness, graph export and exploration are
unavailable. Generic local credentials still apply if configured. This
option cannot be combined with graph-scoped credentials or resident and
evidence modes. It does not prevent other local processes from writing,
authorize a writer, or coordinate failover. Without the option the
existing service behavior is unchanged.

## Local API credentials

With no flags the service is still local and read-only. Use
`--auth-config /path/to/api-roles.json` to require credentials for the
loopback API. It does not change the listener, enable updates, or add a
browser login. The workbench is unavailable in the authenticated profile;
ordinary loopback mode keeps it. Only bare `GET /v1/live` remains
anonymous, and it contains no database information.

Use a different high-entropy secret for each credential. Generate 32
random bytes encoded as unpadded base64url (for example, Python
`secrets.token_urlsafe(32)`). Give the secret to the client via its
secret store. In the server file, store only the lowercase hex SHA-256
digest of the **encoded token**, e.g. `hashlib.sha256(token.encode("ascii")).hexdigest()`.
The JSON schema is `{"version":1,"tokens":[{"role":"read","sha256":"<64 lowercase hex digits>"}]}`.
On Linux or macOS the file must be a regular file owned by the service
account, with no group or other permissions (`chmod 600`). Invalid files
refuse startup. Replace the file and restart the loopback service to
rotate a credential. There may be up to 64 credentials.

Send the raw token in one `Authorization: Bearer <token>` header over
loopback; do not put it in query strings or logs. Unauthenticated requests
return `401` with a challenge; an authenticated caller lacking the required
role gets `403`. Protected responses use `Cache-Control: no-store`.

| Credential role | May use |
| --- | --- |
| `read` | Read queries, graph downloads, graph catalog, exploration, explain and evidence. |
| `write` | Everything in `read`; SPARQL Update and Graph Store mutations **only** if the service was also started with `--allow-update`. |
| `operator` | Everything in `read`; readiness, metrics, active-query inspection and cancellation. Does not grant database writes. |

Version 1 and 2 credentials cover the configured database as a whole. This is not
graph-level authorization, tenant isolation or identity federation. Use a header-capable HTTP client or the Python and
[Java SDKs](../sdk/java/README.md#authenticate-to-a-local-service), or
the [Node authenticated reader](../sdk/javascript/README.md#query-an-authenticated-local-database) built
from the same source as the service. For example, in Python:

~~~python
from triplebit_http import Client

# Load the raw token from your private credential store.
client = Client("http://127.0.0.1:7878", token=token)
answer = client.query("ASK { ?s ?p ?o }")
~~~

Authenticated SDK connections require the numeric loopback address and
an explicit port. The SDKs do not use system proxies or follow redirects
when a credential is set. Without a credential their existing connection
behavior is unchanged. The browser workbench remains unavailable in the
protected profile.

The service is intentionally loopback-only. TLS is disabled by default;
the optional local HTTPS profile below protects this transport without
adding network binding, tenancy or remote SDK support. Do not expose the
service remotely as if this were a complete production access-control setup.

### Optional TLS for the authenticated local listener

For applications that can use a verifying HTTPS client, explicitly supply
both PEM files along with an API credential configuration:

```sh
triplebit-serve managed-catalog --dataset --binary bin/triplebit \
  --auth-config roles.json --tls-certificate server-chain.pem \
  --tls-private-key server-key.pem --port 7878
```

The service prints `https://127.0.0.1:7878` and binds only numeric
loopback, exactly as in its ordinary HTTP mode. There is no simultaneous
plaintext listener, fallback, public bind flag or anonymous API mode.
Bare liveness remains available without a token but only after TLS.
When the local authority check applies, send exactly one Host containing
the accepted local address and port. Origin may be absent; if supplied
it must be one exact matching scheme/Host value. Duplicate Host or
Origin fields and present empty Origin are rejected with typed 403.
This is a local request-boundary requirement, not a replacement for
credentials. See the [local correctness qualification](benchmarks/p3-local-header-membership-lease-qualification.md).
Existing broad and scoped authorization profiles retain their permissions;
writes still require `--allow-update`. TLS authenticates the server to a
verifying client, not the client to the server; retain bearer credentials.

Use a certificate whose IP subject alternative name is `127.0.0.1`
and a chain trusted by the application. Install the certificate chain and
matching **unencrypted** PEM private key as regular files owned by the
service account. The key must have no group/other permissions (e.g. mode
600); the certificate must not be group/other writable. The startup loader
checks bounded file sizes and loads the exact verified descriptors, refusing
symlinks, FIFOs, unsafe permissions, unavailable descriptor aliases,
missing or mismatched PEM files and encrypted keys without prompting.
Replace the certificate/key and restart to rotate; the client must still
check hostname, chain and validity dates. TLS 1.2 and newer are accepted.

For a synthetic local read, use an HTTPS client with explicit trust and
a protected Authorization header file prepared from its secret store:

```sh
curl --cacert trusted-ca.pem --header @private-api-header.txt \
  -H 'Content-Type: application/sparql-query' --data-binary 'ASK {}' \
  https://127.0.0.1:7878/v1/sparql
```

Do not disable certificate verification. Keep the header file owner-only
and never log or place the bearer token in a URL. Direct Graph Store
HTTP identities (`--dataset-direct-graph-store`) are incompatible and
startup rejects this combination instead of changing stored RDF IRIs.
Ordinary indirect Graph Store names and credential scopes are unchanged.

#### SDK opt-in to verified HTTPS

The Python credentialed client accepts an explicit HTTPS numeric-loopback
origin, `tls=True` and optional `ca_file` (a PEM CA file). Omitting
`ca_file` uses the Python runtime's default trust store. Other origins,
a missing credential, or supplying an HTTPS URL with ordinary authenticated
HTTP options are rejected rather than silently selecting a transport.

```python
from triplebit_http import Client

client = Client("https://127.0.0.1:7878", token=token,
                tls=True, ca_file="trusted-ca.pem")
assert client.query("ASK {}")
```

The SDK validates the original numeric IP identity using TLS 1.2+, verifies
the certificate chain, bypasses proxies, and rejects redirects and an
endpoint mutation to another scheme or authority. The same verified
connection supports existing credentialed operations, including fixed
graph creation/append, EXPLAIN, receipt-aware writes and reads; their
limits, role checks and unknown-write-outcome semantics are unchanged.
It does not accept a caller-provided SSL context or disable validation.
Ordinary client behavior without explicit HTTPS opt-in is unchanged.

The Node source SDK supports this mode on the
[authenticated broad reader](../sdk/javascript/README.md#query-an-authenticated-local-database)
and the [recorded, guarded and bound-append writers and fixed receipt readers](../sdk/javascript/README.md#verified-https-for-recorded-writes)
with `tls: true`, a credential and optional `ca` PEM text. The existing
[operator client](../sdk/javascript/README.md#verified-https-for-operator-inspection-and-cancellation)
also accepts this opt-in profile for its fixed inspection, preview and
query-control routes. Other Node classes (including generated graph creation
and graph-scoped readers) reject these options rather than falling back to
plaintext. The Java
source SDK offers explicit [`withTlsToken`](../sdk/java/README.md#opt-in-verified-local-https)
with runtime-default or explicit PEM CA trust, reads plus its one-shot
graph/recorded write methods; unrecorded `update()` rejects TLS dispatch
rather than use JVM-configurable mutation retries. Operator `cancelQuery()`
uses the same verified one-shot nonblocking transport and reports
`QueryCancellationOutcomeUnknownException` if the cancellation
acknowledgement is unverified. No public-host support is added.

The native-backed [SDK transport fixture](../tests/sdk_https.py) verifies
Python and Node exact reads, explicit/default trust, rejection of wrong
IP SAN and untrusted certificates, redirect and proxy refusal, and Python
one-shot recorded-write/graph-creation outcomes after a native commit
whose acknowledgement is deliberately lost. It also checks the Python
bound graph append/recorded append and export paths over HTTPS.
The [Node writer fixture](../tests/javascript_writer_https.py) exercises
the same fixed recorded/guarded/bound-append routes and receipt reads over
verified TLS, including exact same-ID replay after a committed lost
acknowledgement and the distinction between admitted HTTP busy and an
unconfirmed transport loss.

The [Node operator TLS fixture](../tests/javascript_operator_https.py)
qualifies native read-only inspection, exact stale-version refusal,
bound-role isolation, strict cancellation acknowledgement parsing and
a single DELETE whose real cancellation succeeds but acknowledgement
is deliberately lost. A lost cancellation response cannot prove whether
a query stopped; inspect active query state and only explicitly cancel a
still-active query. The SDK never repeats a cancellation automatically.
No maintenance execution or unrestricted mutation route is added.

The [Java cancellation fixture](../tests/java_cancellation_https.py)
qualifies the packaged Java SDK's same fixed operator cancellation route
under verified TLS, including actual queued/running native cancellation,
lost acknowledgement with one authorized DELETE, malformed framing,
timeout and unchanged native files. The typed unknown outcome preserves
only the caller's original query ID and sanitized transport reason; it
does not prove a later refusal resolves the earlier request.
The [packaged Java SDK fixture](../tests/java_sdk_https.py) additionally
exercises authenticated reads, actual native committed/uncertain writes,
bounded handshake and response framing, interruption and encrypted busy
refusal without mutation retries even under JVM retry settings.

TLS handshakes consume the existing bounded connection slots and run in
their workers, not on the accept thread. A handshake has a total timeout
of at most ten seconds or the configured header budget, whichever is
shorter. Incomplete or invalid handshakes are closed without parsing an HTTP
request. At pre-handshake overload the service closes the connection
rather than returning a plaintext HTTP 503; a transport loss is not an
explicit rejection or permission to retry a non-idempotent write. The
normal admitted HTTP request permissions and limits still apply inside TLS.

This source profile is qualified on Linux by the native-backed
[`tests/http_tls.py`](../tests/http_tls.py) fixture (requires the OpenSSL
CLI to generate disposable certificates). Other POSIX runtime combinations
must pass the same descriptor, transport and authorization checks before
use. No mutual TLS, public network deployment, shared production
authorization or availability guarantee is claimed.

### Named local credentials

Optionally set the credentials file's `version` to `2` and add a
`principal_id` to every token entry. For example, an entry has
`{"role":"read","sha256":"<64 lowercase hex digits>","principal_id":"reader-01"}`.
IDs must be unique within the file and match `[a-z0-9][a-z0-9_-]{0,47}`.
Choose opaque, non-sensitive labels, not real names, email addresses, or
secrets. To rotate a token, replace its digest under the same ID and
restart; the same ID cannot be used with overlapping tokens in one file.
The version 1 format still accepts only `role` and `sha256`, as before.

The server trusts only the ID configured for a verified bearer credential.
It never accepts an identity from a request field. The ID does not change
the credential's permissions or the HTTP API and is not sent to the client,
ordinary service logs or metrics. This distinguishes credentials, not the
humans who may share a token. It does not add user accounts, graph-level
permissions, or shared/network authentication.

### Graph-export-only credentials

Available from v0.6.0. For a read-only managed dataset,
select the dedicated version 3 profile. Each token must have role `read`, a
unique opaque `principal_id`, and exactly one absolute named graph IRI:

~~~json
{"version":3,"tokens":[{"role":"read","sha256":"<64 lowercase hex digits>","principal_id":"export-reader","graph_iri":"urn:catalog"}]}
~~~

Start the service with `--dataset --auth-config /private/api-roles.json`.
Do not combine this profile with updates, a service base, evidence settings
or the memory helper. These credentials can only call the literal
`GET /v1/export-graph` with a bearer header and no query parameters or body.
The server, not the request, selects the graph. Anonymous liveness keeps
its existing behavior. SPARQL, Graph Store, catalog, exploration, workbench,
updates and operator routes are not available in this profile. Existing
profiles do not gain the export route.

The result is Turtle from that one graph, limited to 1 MiB and subject to
the service deadline and per-graph workspace. An empty registered graph
returns an empty successful response. An unavailable graph returns a
generic `503 graph_unavailable`; the server does not return partial RDF or
native diagnostics, and a response carries no catalog version.

```python
reader = Client("http://127.0.0.1:7878", token=token)
turtle = reader.export_bound_graph()  # No graph argument; the credential selects it.
```

The Python SDK issues the fixed GET on the original numeric loopback
origin, without redirects or proxies. It checks media type and refuses
oversized or incomplete documents.
The [Node.js source-preview graph exporter](../sdk/javascript/README.md#export-the-credential-selected-graph-as-turtle)
supports the same fixed credential-bound route over HTTP or explicitly
verified numeric-loopback HTTPS, with exact Turtle output, a bounded
response and no redirect, proxy, retry or plaintext fallback.

If configured, the private audit uses the same fields as version 2. An
authenticated call outside this profile's route records a read denial with
`graph_scope_required`. It never records the graph IRI or the RDF. This
profile provides single-graph download on loopback, not shared tenancy,
graph-scoped SPARQL or graph writes.

### Graph-query-only credentials

Available from v0.6.0. Choose credential file version 4
when clients should run only ASK or SELECT on one named graph in a read-only
managed database. Each token uses the same `read`, `sha256`, `principal_id`
and `graph_iri` fields as the download profile. Versions 3 and 4 are
separate: a download credential cannot query, and a query credential cannot
download the whole graph through the export endpoint.

Send a bare `POST /v1/query-graph` with a bearer header and a UTF-8
`application/sparql-query` body of at most 64 KiB. There are no URL selectors
or caller-supplied graph parameters. The server opens the configured graph
as the only default graph, with no named view. `FROM` and `FROM NAMED`
are rejected, as are graph-producing query forms and updates. Responses are
TSV for SELECT and SPARQL Results JSON for ASK. Result size is limited to
1 MiB and uses the ordinary service deadline and a disk-backed per-graph
workspace. The server sends no partial results, native diagnostics or
catalog version; unavailable graph data reports a generic `503 graph_unavailable`.

This profile allows only the dedicated query route and existing anonymous
liveness. It has no operator routes, general SPARQL or Graph Store access,
shared tenancy or writes. If an audit log is enabled, it uses the same
fields as version 2. Authorization does not mean the query returned results.
The Python SDK can use the credential-bound profile over the original
numeric loopback HTTP origin or explicitly verified HTTPS, with no graph
argument, proxy, redirect, fallback, or automatic retry:

```python
from triplebit_http import Client

reader = Client("http://127.0.0.1:7878", token=query_token)
exists = reader.ask_bound_graph("ASK { ?s <urn:part> ?p }")
tsv = reader.select_bound_graph_tsv("SELECT ?s ?p WHERE { ?s <urn:part> ?p }")
# For a TLS listener use https://127.0.0.1:PORT, tls=True, ca_file=trusted_ca.
```

ASK returns a strict boolean; SELECT returns the exact UTF-8 SPARQL TSV
with lexical RDF terms, row multiplicity and unbound cells preserved.
Both enforce the documented 64 KiB request / 1 MiB result limits, refuse
malformed responses and sanitize typed errors. General SDK query and
graph/export routes remain forbidden for v4 tokens. See the
[native-backed Python HTTP/HTTPS qualification](../tests/python_bound_graph_query.py).
For Node.js 24, the [source-preview graph reader](../sdk/javascript/README.md#query-one-credential-bound-graph)
can also use this dedicated profile over HTTP or explicitly verified HTTPS. The
[Java source SDK](../sdk/java/README.md#query-one-credential-bound-graph)
also supports the fixed credential-bound ASK and exact SELECT TSV route
on the original authenticated local HTTP or explicitly verified HTTPS
origin, with a single bounded request and unchanged server permissions.

### Graph-append-only credentials

Available from v0.6.0. Credential file **version 5** binds
each token to one already registered named graph. Token entries use
`role: "write"`, `sha256`, `principal_id`, and `graph_iri`. This profile is
separate from versions 1–4. Start the loopback service with `--dataset`,
`--allow-update`, `--auth-config FILE`, and `--auth-audit-log NEW_FILE`.
It cannot be combined with the generic bounded DATA writer, a service base,
evidence retrieval, or the resident explorer.

Use exactly `POST /v1/append-graph` with the bearer token, one
`Content-Type: application/n-triples` header, and a fixed Content-Length.
Send at most 64 KiB of unencoded UTF-8 ground N-Triples without blank nodes.
The configured graph is the only target; URL selectors, graph creation,
deletes, generic SPARQL, Graph Store operations and reads are unavailable.
Anonymous liveness is unchanged. A failed authorization-audit write blocks
the request before it reaches the database. The audit records decisions
using the version 2 fields, not the graph, input, or write outcomes.

`200 {"inserted": N}` confirms the native commit. A duplicate ground batch
on the same unchanged graph returns `{"inserted": 0}` without a new catalog
version. The count reflects the submitted statements, so this is not a
blind write interface. A rejected batch (`400 invalid_ground_batch`) or a body timeout
before dispatch does not write. A lost response or
`503 append_outcome_unknown` **does not confirm rollback**: a commit may have
already published. Have the local operator read back the graph before
retrying. Repeating the same ground batch is a set insertion, provided the
administrator has not replaced, redirected, or modified the target since the
request. This is not shared-service authorization or a retry guarantee
across graph changes. The general Python and Java SDK update calls do not
use this route. The Python, Java and Node.js SDK sources offer dedicated methods with
the credential-selected graph (no graph parameter):

```python
from triplebit_http import Client, GraphAppendOutcomeUnknown

writer = Client("http://127.0.0.1:7878", token=append_token)
try:
    inserted = writer.append_bound_graph('<urn:part> <urn:state> "ready" .')
except GraphAppendOutcomeUnknown:
    # The operator must verify the bound graph before any retry.
    raise
```

It submits one fixed local request, validates UTF-8 and the 64 KiB maximum,
and accepts only a well-formed unsigned insertion count as a success.
A verified pre-dispatch rejection has `write_outcome="not_committed"`;
unverified, malformed, lost or explicitly unknown acknowledgments raise
`GraphAppendOutcomeUnknown`. The SDK does not follow redirects, retry the
request, expose arbitrary response text, or provide read access to the
write-only credential. For Java, use `TripleBitClient.appendBoundGraph(rdf)`
with the dedicated credential; the insertion count is a `BigInteger`, and
unknown acknowledgments raise `GraphAppendOutcomeUnknownException`. For Node.js,
use `new TripleBitBoundGraphWriter({token: appendToken}).appendBoundGraph(rdf)`;
the insertion count is a `bigint` and unknown acknowledgments raise
`GraphAppendOutcomeUnknown`. The local server still validates ground RDF and chooses the graph.


#### Optional recorded-only graph append (Linux)

Use the same owner-only version-5 graph-append credential file and
authorization audit, and explicitly enable a bounded native child:

~~~sh
triplebit-serve data --dataset --allow-update --auth-config append.json \
  --auth-audit-log append-decisions.jsonl --dataset-recorded-append-address-space-mib 128
~~~

This opt-in mode **replaces** the legacy unrecorded append route with
`POST /v1/recorded-append-graph`; no fallback to ordinary writes or
dataset-wide receipt lookup is available. In the existing configuration
without this flag, the older route remains unchanged. Use one
`Content-Type: application/n-triples` and fixed `Content-Length`, no
content/transfer encoding, with the following two headers:

- `X-TripleBit-Write-ID`: 32 lowercase hexadecimal characters, chosen by
  the client, unique per request in its credential's scope.
- `X-TripleBit-Write-Expect-Version`: the original catalog version
  provided by a trusted local operator. Persist it and the exact raw
  body alongside the ID before the first attempt. The credential
  cannot query the catalog to refresh the token.

The graph and principal are chosen exclusively by the authenticated
configuration. The internal receipt ID uses an operation-separated,
length-prefixed hash of principal, configured graph and caller ID.
Only the caller ID is returned. A token rotation with the same
principal and graph preserves the retry scope. A principal or graph
reassignment is not a retry of the original operation. The bounded
native append accepts 1–65,536 bytes of ground N-Triples and publishes
the RDF and receipt together. A successful JSON receipt has
`status: "committed"`, the caller's `request_id`, `previous_version`,
`committed_version`, `inserted` and `deleted: 0`. A duplicate ground
batch under a new ID can record zero insertions; replay of the same ID,
body, version and scope recovers the original receipt without writing.
The receipt does not guarantee that an operator has not later changed
the graph.

Typed fresh-attempt refusals include invalid RDF (400), stale catalog
or ID conflict (409), missing configured graph (404), unavailable
storage probe (503), and reserve or receipt capacity (507). These
outcomes describe **this attempt**, not whether an earlier response
was lost. A deadline, lost or unrecognizable acknowledgement is
`recorded_append_outcome_unknown` (503 or 504); retry only the exact
original request and do not fall back to an unfenced write.
`--recorded-append-min-free-bytes N` optionally rejects fresh appends
when capacity is below the reserve, without blocking a saved receipt
replay. Authorization audit is required before dispatch. The mode is
restricted to local Linux, version-5 graph scopes, with bounded
process address space (32–4096 MiB). It is not a remote service or
additional credential roles.

The focused source test and fresh isolated wheel test cover distinct
credentials using the same caller ID, repeated headers, exact graph
contents, rejected input, lost socket response, real locked-reader
deadline, service restart with storage reserve, audit unavailability
and original-request replay. Full installed HTTP/SDK and clean
operator workflow also passed locally (optional multipart RDF parser
unavailable); the installed workflow runs this test again on Linux.

Python SDK callers can use the exact typed receipt without a graph selector:

~~~python
from triplebit_http import Client, RecordedGraphAppendRejected, RecordedGraphAppendOutcomeUnknown

client = Client("http://127.0.0.1:7878", token=append_token)
try:
    receipt = client.append_bound_graph_recorded_at(
        batch, request_id=original_id, expected_version=original_version)
except RecordedGraphAppendOutcomeUnknown:
    # Retain the exact original ID/body/version; resubmit only that request.
    raise
except RecordedGraphAppendRejected:
    # The refusal applies to this attempt, not a potentially lost earlier one.
    raise
~~~

A successful call returns a `WriteReceipt`. The SDK validates the UTF-8
body and mandatory ID/version, connects directly to the pinned numeric
loopback endpoint, makes exactly one POST, and rejects redirects,
malformed or unverified acknowledgements. It never switches to the old
unrecorded route or reads the global receipt catalog. The two typed
exceptions preserve the external request ID and original version;
the rejection code is allowlisted and raw peer text is not exposed.
The source and freshly installed SDK tests verify malformed receipt
and header handling, actual loss of a committed reply, exact recovery
and credential isolation. The full installed HTTP/SDK and clean
operator workflow passed locally.

### Optional authorization decision audit

Run the local service with both `--auth-config` and
`--auth-audit-log /absolute/private/directory/run-001.jsonl`. Without the new
flag no audit file is created. The parent directory must already exist,
be owned by the service account, and not be group- or world-writable. Use
a trusted path. The service requires a new file for each start and refuses
to reuse or replace an existing file. New files have owner-only permissions.

The version 1 JSON Lines records contain a per-file sequence, UTC epoch
milliseconds, action, authenticated role (or null), allow/deny decision
and a fixed reason. They record requests that reach a known preflight,
read, write or operator authorization gate. Bare anonymous liveness,
malformed requests that never reach a decision, and connection queue
rejections before the handler are not recorded. Tokens (including hashes),
graph names, addresses, URLs, bodies, query IDs and query results are not
recorded. With a version 2 credentials file, the journal instead has
`"version":2` and a `principal_id` field in every record. It is null if
no credential has been verified, including invalid tokens and denied
Host/Origin checks. Existing version 1 journals keep exactly their previous
fields; choose a compatible reader before opting into version 2. Never
treat a role or credential label as a verified user identity, or an allow
record as evidence that a query succeeded or a transaction committed.

The service syncs each event before continuing. A removed, replaced,
insecure, unexpectedly truncated or enlarged, or failed sink makes
protected work at those gates return 503
(`audit_unavailable`) until the service is restarted with a new path.
The anonymous liveness endpoint does not report the health of the audit
sink. A failed write can leave a partial final line: keep it for
investigation and do not append another service run to it. Plan disk
capacity and operator-managed retention. Optionally set
`--auth-audit-max-bytes N` (positive bytes, requires the audit log). The
service refuses the operation before a complete record would exceed N,
without truncating or overwriting earlier records. A record that fits
exactly is allowed. Restore service by restarting with a new owner-only
file and enough capacity; preserve prior logs. Size checks detect
unexpected byte-count changes but are not cryptographic tamper detection
or a defense against a malicious storage administrator. Sync adds latency;
there is no transaction audit guarantee. By default there is no automatic
rotation. An explicit bounded rollover profile is described below.

Authenticated operator scrapes of `/v1/metrics` expose
`triplebit_authorization_audit_enabled` and, when auditing is enabled,
`triplebit_authorization_audit_records_total`,
`triplebit_authorization_audit_recorded_bytes` and
`triplebit_authorization_audit_limit_configured`. When a byte cap is
configured they also expose `triplebit_authorization_audit_limit_bytes`
and `triplebit_authorization_audit_remaining_bytes`. Counts reflect
successfully synced records, including the authorization of the scrape
itself (and any concurrent records completed before the snapshot).
They disclose no journal path, event contents or principal IDs.
Without auditing, only the disabled gauge is present; without a cap
there is no finite-limit or remaining-bytes gauge. Alert well before
remaining capacity is exhausted. Metrics themselves are audited and
remain fail-closed at the same authorization gate when a record cannot
be persisted. Anonymous liveness is unchanged and is not an audit
health check.


#### Optional bounded rollover

For a longer trusted local service run, add both
`--auth-audit-max-bytes N` and `--auth-audit-max-segments S`. The latter
requires 2–64 segments and a cumulative cap `N * S <= 9223372036854775807`
bytes. Without it the original single-file behavior and metrics are unchanged.

For example:

```sh
triplebit-serve data --dataset --auth-config /private/roles.json \
  --auth-audit-log /private/run-002.jsonl \
  --auth-audit-max-bytes 1048576 --auth-audit-max-segments 8
```

The base name is the first segment. New exclusive owner-only files are
`run-002.jsonl.000002`, `.000003`, and so on. Each segment has its own
sequence beginning at 1, and an exactly fitting complete record is accepted.
Only when the next valid record cannot fit the current segment but can fit
a fresh one does the service seal the previous segment to owner-read-only
(0400), sync it, create a fresh 0600 file without following symlinks or
replacing any existing name, sync its file and directory, and switch.
All transitions happen under the same audit lock. Files are never
overwritten, reused, deleted, or reopened for append by this rollover mode.
Verify each closed segment separately with the existing verifier.

If a record cannot fit an empty segment, the count is exhausted, a target
name already exists, or a write/short write, stat, permission, directory
identity or sync check fails, protected operations fail closed until restart
with an entirely fresh base name. Retain every existing segment, including
an empty or partially written file from a failed transition, for operator
investigation. There is no automatic replay or deletion. The service checks
the active and at most 63 sealed file names against observed inode, size,
ownership, mode and timestamp metadata. This is neither cryptographic
tamper detection nor protection against a malicious owner or storage/root
administrator; the service requires a trusted local directory and normal
POSIX filesystem semantics. Sync adds latency.

In rollover mode existing record/byte counters are cumulative synced
records/bytes across the run. The existing limit is the cumulative upper
bound `N * S`; remaining bytes is the *usable upper bound* across current
and not-yet-created segments, excluding unused space in sealed segments.
Individual complete records must still fit one segment; unused bytes in
a closed segment are never reclaimed. Four additional operator-only gauges
report `triplebit_authorization_audit_segments` (active inclusive),
`triplebit_authorization_audit_segment_limit`,
`triplebit_authorization_audit_segment_bytes` (active bytes),
and `triplebit_authorization_audit_segment_byte_limit`. No path, record body
or principal identifier is included. A scrape itself consumes an audit
record and cannot bypass an unavailable journal.

On the service host, verify a **closed** journal from the same OS account:

```sh
triplebit-audit-verify /absolute/private/directory/run-001.jsonl
```

A structurally valid result includes the journal version (null for an empty
file), record/allow/deny counts, byte count, and the SHA-256 of the bytes
read. A failure exits 1 with a fixed reason and, for record failures, a
one-based line number; it does not print the journal contents or principal
identifiers. The tool checks consecutive sequence numbers, exact event
fields and vocabulary, complete lines, owner-only regular files, and
unchanged observed file metadata during the scan. It refuses unsafe paths
and files beyond the default 256 MiB scan limit (override with
`--max-bytes N`). Keep the resulting checksum separately if needed;
without a trusted prior checksum this is structural verification, not
proof that records were never rewritten or removed. It does not verify
query execution or transaction commits and never repairs a journal.

## Protocol v1

Send a UTF-8 direct POST to `/v1/sparql` with `Content-Length`.
Use `application/sparql-query` or `application/sparql-update`.
Standard GET requests with one `query` parameter and
`application/x-www-form-urlencoded` POSTs with one `query` or `update`
parameter are also accepted for SPARQL client interoperability.
Duplicate or mixed operation parameters and malformed percent escapes
return 400 `protocol_parameters`; invalid UTF-8 returns 400 `encoding`.
On a managed endpoint, a read may use repeatable `default-graph-uri` and
`named-graph-uri` parameters. Put them in the URL for GET or direct POST,
or in the form body for URL-encoded POST. For compatibility with the pinned
W3C `query_post_form` wire example, a form query may also supply all graph
selectors in the URL. The form must still carry the only query operation,
and splitting graph selectors between URL and body returns 400
`protocol_parameters`. Names must be absolute IRIs already
registered in the same managed dataset; they are never fetched or read as
files. The request accepts up to 16 selectors of up to 2048 bytes each.
When selectors are supplied, both the eager and disk readers validate the
complete selection in one committed catalog and open only those graph
sources. If a graph is selected in both roles, it is opened once. A read
without protocol selectors keeps its existing path.
When supplied, these parameters replace the query's `FROM`/`FROM NAMED`
selection, in accordance with [SPARQL 1.1 Protocol §2.1.4](https://www.w3.org/TR/sparql11-protocol/#query-dataset).
The selected default graphs are merged without duplicate triples. If only
named graphs are supplied, the default graph is empty; if only default
sources are supplied, no named graphs are visible. Without selectors the
query behaves as before. Malformed selectors return 400 `dataset_parameters`;
an unregistered name returns 400 `unregistered_dataset_graph`.
A standalone snapshot cannot use protocol dataset selectors, and updates
cannot use the query-side names. An already enabled managed update may
instead supply `using-graph-uri` and `using-named-graph-uri` in a direct
POST URL or an update form body. These parameters select
only the read dataset for `WHERE`. They do not replace write targets,
grant write access, or change graph-management operations. Each source
must be registered when `WHERE` runs; this includes a graph staged by
earlier operations in the same transaction. Sources are not fetched.
Mixing protocol selectors with any update's textual `WITH`, `USING`
or `USING NAMED` returns 400 `dataset_conflict` before staging edits.
If a selected graph is unavailable when matching, the whole request
rolls back. Unknown extensions such as RDF4J's inference hint do not
enable extra behavior.

For requests with relative IRIs in their SPARQL, the operator may set
`--service-base https://graph.example.test/catalog/` when starting
`triplebit-serve`. The [SPARQL protocol base](https://www.w3.org/TR/sparql11-protocol/#base-iri)
applies to GET, direct and form POST queries, enabled SPARQL updates, and
local EXPLAIN. A request's own `BASE` takes precedence. The configured
IRI must be absolute HTTP(S) with an authority, no credentials or fragment,
and at most 2,048 UTF-8 bytes. It is only an RDF name: it is not an address
the server listens on or fetches, never uses the request Host or forwarding
headers, and does not change selector rules, Graph Store, or write permissions.
The fixed BASE declaration counts toward the 1 MiB request budget. Without
the option, the service supplies no BASE and behavior is unchanged.

The Python SDK takes these selectors as keyword arguments
when talking to a managed endpoint with dataset selection support. Use a
list or tuple of full IRI strings, without angle brackets:

```python
table = client.query(
    "SELECT ?s ?o { ?s <urn:label> ?o } ORDER BY ?s",
    default_graph_uris=["urn:catalog", "urn:archive"],
)
exists = client.query(
    "ASK { GRAPH <urn:catalog> { ?s <urn:label> ?o } }",
    named_graph_uris=["urn:catalog"],
    query_id="catalog_lookup",
)
```

The SDK sends the selectors as URL parameters and the original query text
as the POST body. Omitting both arguments keeps the previous request and
result behavior. The arguments are read-only and do not apply to
`client.update()`. If a user-selected scope resolves to no IRIs and should
return no matches, stop before calling `query()`; two empty lists mean no
protocol override, not an empty dataset.

The [Java SDK source](../sdk/java/README.md#query-with-an-explicit-graph-scope)
has `select(sparql, dataset)`, `ask(sparql, dataset)` and `graph(sparql, dataset)`
overloads with an immutable `ReadDataset`. Java rejects an explicitly empty
scope before sending a request. For a read without a protocol override, use the
existing one-argument method.

CI runs the unmodified RDF4J 5.3.2 `SPARQLRepository` client against this
endpoint, including two named-graph writes, a cross-graph join and replacement
of one graph while checking that the other remains intact.
SELECT returns TSV with a variable header and an empty field for an unbound
term. A SELECT request with `Accept: application/sparql-results+json`
receives SPARQL Results JSON with URI, blank node and literal bindings.
Language tags and datatypes are retained; unbound variables are omitted
from each solution. Requests with weighted Accept ranges select a supported
representation, or receive HTTP 406 when none matches.
SELECT also supports [SPARQL Results CSV](https://www.w3.org/TR/sparql11-results-csv-tsv/)
via `Accept: text/csv`: UTF-8, CRLF records and a variable header. RDF
datatype and language information are not retained, and unbound variables
cannot be distinguished from empty literals. Use TSV/JSON to preserve RDF
terms. CSV preserves RDF data as supplied; do not open untrusted values
as executable spreadsheet formulas. The v1 SDK still defaults to TSV.
The interactive response cap also applies to the negotiated encoding.
SELECT and ASK also support [SPARQL Results XML](https://www.w3.org/TR/rdf-sparql-XMLres/)
when requested with `Accept: application/sparql-results+xml`.
XML preserves literal metadata and omits unbound bindings. An XML 1.0
unrepresentable value returns 406 without sending partial XML. The default
ASK encoding remains JSON; graph query results still use RDF media types.
The SDK preserves RDF term spellings and represents unbound values as
`None`. ASK returns SPARQL Results JSON and becomes a Python boolean.
CONSTRUCT and DESCRIBE return N-Triples text. Successful updates return
HTTP 204. The v1 endpoint operates on the snapshot's default graph.

Responses include `X-TripleBit-API-Version: 1`. The Python and Java SDKs in
v0.5.0 through v0.14.0 target API v1 and check it on successful responses. Future compatible
versions may add endpoints and optional fields. Changes to existing
media types, field meanings or required fields require a new API major.
Service errors have a stable machine-readable `code` and displayable
`message`. Examples include 400 `invalid_sparql`, 403 `read_only`, 409
`conflict`, 413 `result_too_large` and 504 `timeout`. For managed SPARQL
updates, a TripleBit 504 with code `write_admission_timeout` means the write
did not start its transaction before the native admission deadline. For
ordinary managed updates this one deadline includes the dataset reader pin
(which may wait for vacuum), optional shared writer coordination, and the
write gate. A recorded update includes the initial receipt lookup and recheck
in that same deadline. Receipt status and capacity reads use the service
read time budget, including waiting for the reader pin and catalog lock.
A 504 `timeout` from one of these reads does not establish the write outcome
and is not a `receipt_not_observed` response. The admission
deadline does not include HTTP queue time, interrupt filesystem calls, or
bound an admitted update once its SPARQL starts by default. A
transport failure or a 504 without that code does not prove an update was
rejected before commit; check its effect before retrying.

For managed recorded SPARQL writes, optionally set
`--recorded-write-execution-timeout-ms N` (100..600000, requires
`--dataset-write-receipts`). The dedicated one-shot native child runs the
same R/T protocol and receipt contract under the existing writer admission.
The budget starts when the worker obtains the service writer gate (not
while queued), covers the child exchange including native admission, and
requires the child to exit before accepting its acknowledgement. On expiry
the service kills and reaps that child before releasing writer capacity.
It reports 504 `recorded_write_execution_timeout` with
`write_outcome: "unknown"` (staged commits use their existing 503
`transaction_outcome_unknown`). Publication may already have happened.
Inspect receipts and use only the original request ID, exact bytes and
original version for explicit replay; do not automatically resubmit.
Unrecorded, guarded and fixed-graph append operations retain their own
existing semantics. This is opt-in; each recorded request incurs a process
launch. Process creation and uninterruptible kernel/filesystem waits are
not forcibly preemptible, so process cleanup is not a hard wall-clock SLA.

**中文说明：** 可为普通及分阶段的已记录 SPARQL 写入单独启用执行超时。
超时会等待独立原生进程退出后释放写入容量，结果仍为未知，必须核查回执，
只用原始请求 ID、内容以及版本显式重放；不会自动重试。不包含排队时间，
也不是不可中断系统调用的硬实时保证。

## Operator checkpoint preview

Authenticated managed services expose a bodyless
`GET /v1/maintenance/checkpoint` to the `operator` role only. For example,
`?mode=wal&min_wal_segments=64` previews WAL-only compaction; `mode=full`
(the default) previews full checkpointing. Omit `graph` for the whole
catalog, pass `graph=DEFAULT` for the default graph, or pass a URL-encoded
absolute named graph IRI. An optional `version` requires that exact
catalog, returning 409 if it changed.

The response is the same JSON as the corresponding CLI `--dry-run`,
including the catalog version and, in WAL mode, the eligible-graph limit.
It uses the ordinary read time budget and does not open graph or WAL
files, validate payloads, or schedule or execute maintenance.
The route is not available in anonymous, graph-scoped, or
fixed-catalog read-takeover profiles. The Python SDK accepts the same
options via `Client(..., token=operator_token).checkpoint_plan(mode="wal",
min_wal_segments=64)` and returns a typed, immutable plan. The Java
SDK exposes the same preview through
`client.checkpointPlan(CheckpointPlan.Mode.WAL, 64, null, null)`.

## Opt-in operator update preview (Linux)

Start an authenticated, unrestricted managed dataset service with
`--dataset-update-preview-address-space-mib N` (32–4096 MiB). This is off
by default and is refused for fixed-catalog, graph-scoped or non-Linux
services. No update permission or write admission is needed; an operator
credential is required, and at most one bounded preview/verification can
run at a time. The route is independent of ordinary SPARQL updates.

Send a UTF-8 `application/sparql-update` body to
`POST /v1/maintenance/update-preview?version=TOKEN`. Optionally include both
`data=DEFAULT` (or an encoded named graph IRI) and `shapes=urn%3Arules`
to validate the final staged data against an unchanged shapes graph.
The exact original catalog version is mandatory; a stale version returns
409. The 1 MiB request limit, service deadline and explicit Linux
address-space ceiling apply. No remote LOAD or local-file mapping is
available through this route; write IDs and write-precondition headers are
not accepted. The child command always uses `--dry-run`, rolls back and
never writes a commit receipt, including when a preview succeeds.

A conforming checked preview returns the normal CLI JSON counts and graph
changes with `status: "preview"`, `version` and `shacl_conforms: true`.
A preview without SHACL lacks the latter field. A nonconforming checked
preview returns HTTP 200 with `status: "rejected"`, the version, selected
data/shapes graphs, `shacl_conforms: false`, and the same structured
findings as native validation; no staging counts are presented as success.
Malformed requests receive errors, resource refusal is 422, and the
deadline is 504. All responses are non-cacheable. This is a preview,
not a guarded HTTP commit or promise that a later write can succeed:
recheck the version and use the same request and rules when publishing.

The Python SDK exposes the same operator-only endpoint:

```python
from triplebit_http import Client, UpdatePreviewRejection

client = Client("http://127.0.0.1:8080", token=operator_token)
preview = client.preview_update(update_text, version=reviewed_version,
                               data_graph="DEFAULT", shapes_graph="urn:rules")
if isinstance(preview, UpdatePreviewRejection):
    print(preview.report.results)  # no successful staging counts
else:
    print(preview.staged_inserted, preview.staged_deleted)
```

Both results are immutable. Unchecked previews have
`shacl_conforms is None`; checked successful previews have `True`.
The rejection contains a typed `ShaclReport` with the original scope and
version. The client refuses invalid parameters before making a request,
validates response shape, version and scope, and performs neither a
recorded write nor a retry. It does not report a commit receipt. Java clients can use the corresponding
[typed preview result](../sdk/java/README.md#version-pinned-update-preview). Node.js clients can use
[the immutable discriminated result](../sdk/javascript/README.md#version-pinned-update-preview).

## Opt-in guarded recorded updates (Linux)

A separate publishing route is explicitly enabled with
`--dataset-guarded-write-address-space-mib N` (32–4096 MiB). It requires
a writable managed dataset, `--dataset-coordinate-writes`,
`--dataset-write-receipts`, and an unrestricted local authentication
configuration with a **write** credential. The operator preview route
does not give its operator permission to publish. The guarded route is
disabled by default, unavailable for graph-scoped or fixed-version read
takeover, and refuses startup with a service base. A configured
`--recorded-min-free-bytes` is enforced by the guarded native child too;
startup refuses an older native CLI without that option.
Use a current native CLI that advertises the guarded process limit.

After reviewing the same update against the original catalog and the
same two graph selectors, retain its exact UTF-8 bytes, version,
selectors and a unique lowercase 32-hex request ID. Submit:

```text
POST /v1/guarded-recorded-sparql?data=DEFAULT&shapes=urn%3Arules
Authorization: Bearer <write-token>
Content-Type: application/sparql-update
X-TripleBit-Write-ID: <original-request-id>
X-TripleBit-Write-Expect-Version: <original-catalog-version>
Content-Length: <exact body byte count>
```

Only these two graph parameters, one ID and one version header are
accepted; the request body is a direct nonempty SPARQL update up to 1 MiB,
with no LOAD mapping, protocol USING selectors, form encoding or `Expect`.
The original catalog and rule scope are checked before atomic publication
with a durable receipt. The Linux process cap applies to the isolated
eager guarded child, not overall service RSS; a single guarded attempt
shares the inspection slot with bounded previews and verification.
It also uses the ordinary writer admission, service writer lock and
native coordinated writer. The request deadline covers body admission,
lock wait and the child process. The server never automatically retries.

* HTTP 200 `status: "committed"` contains the normal receipt
  (`request_id`, `previous_version`, `committed_version`, `inserted`,
  `deleted`). Repeating the identical original request retrieves this
  same durable result, not a second update.
* HTTP 200 `status: "rejected"` contains the original request ID,
  `version`, raw `data_graph` (null means DEFAULT), `shapes_graph`,
  `shacl_conforms: false` and structured SHACL findings; it is not a
  successful commit or receipt.
* HTTP 409 `stale_write_catalog` rejects the fresh attempt at its
  original version. `write_outcome: "not_committed"` applies only to
  that attempt, never a missing receipt on a restored history.
* HTTP 507 `storage_reserve` or 503 `storage_probe_unavailable`,
  with `write_outcome: "not_committed"`, is a typed native denial of a
  fresh request before application. The original retained receipt
  can still be replayed even below the reserve. The same storage
  refusal counters cover these guarded attempts.
* HTTP 504 `guarded_write_timeout` or 500 `guarded_write_unknown`
  after possible dispatch reports `write_outcome: "unknown"`. A killed
  process, allocation failure, changed request digest or invalid/oversized
  output is not interpreted as a safe retry. Native diagnostics are not
  echoed. Inspect the original ID through
  `GET /v1/write-receipts/<request-id>`; no observed receipt by itself
  is not proof that no write occurred. Do not refresh the original
  version or invent a new ID merely to retry an uncertain operation.

The Python SDK provides a typed result for this write route:

```python
from triplebit_http import Client, GuardedWriteRejection, WriteOutcomeUnknown

writer = Client("http://127.0.0.1:8080", token=write_token)
# Persist these exact parameters and the request ID before submitting.
try:
    result = writer.update_recorded_validated_at(
        update_text, request_id=request_id, expected_version=reviewed_version,
        data_graph="DEFAULT", shapes_graph="urn:rules")
    if isinstance(result, GuardedWriteRejection):
        print(result.report.results)  # no commit receipt
    else:
        print(result.committed_version, result.inserted, result.deleted)
except WriteOutcomeUnknown:
    # Inspect the durable receipt; None does not rule out an in-flight write.
    recovered = writer.write_receipt(request_id)
    print(recovered)
```

The SDK validates the original local numeric-loopback authority, scope,
ID, version and request size before dispatch. It verifies the exact receipt
or staged rejection, rejects duplicate JSON fields and never automatically
resubmits. A typed known refusal raises `ServiceError`; an unverified
result raises `WriteOutcomeUnknown` with the original ID.

Node.js and TypeScript clients can use the equivalent
[`updateRecordedValidatedAt`](../sdk/javascript/README.md#guarded-recorded-writes-linux)
method with a discriminated immutable result and exact bigint counters.
Java clients can use the sealed
[`updateRecordedValidatedAt`](../sdk/java/README.md#guarded-recorded-updates-linux)
result with a direct, non-retrying socket transport.

All guarded POST responses are non-cacheable. The published native receipt
uses the existing format, including recovery after lost output and
backup/restore. The guarded writer is an explicit opt-in local HTTP
operation, not default SHACL enforcement on other writes. It provides
no broader authorization, distributed transaction or production SLA.

## Opt-in operator full verification

On Linux, the authenticated unrestricted managed catalog can opt into full
integrity checks with `--dataset-verify-address-space-mib N` (32–4096 MiB).
It is disabled by default, and unavailable in graph-scoped or fixed-catalog
profiles. The operator must supply the exact reviewed catalog version:

```text
GET /v1/maintenance/verify?version=123-456
GET /v1/maintenance/verify?version=123-456&graph=DEFAULT
GET /v1/maintenance/verify?version=123-456&graph=urn%3Aorders
GET /v1/maintenance/verify?version=123-456&graph=urn%3Aorders&with_triple_count=true
```

Omitting `graph` checks the whole dataset, including recorded receipts.
A selected graph checks snapshot/index/WAL integrity only for that graph.
Success (HTTP 200) reports the exact checked version and scope, with either
a graph count or the selected raw graph IRI (null for DEFAULT). The
optional exact `with_triple_count=true` flag requires a selected graph
(including DEFAULT). It adds an unsigned 64-bit `triples` count, including
zero, computed during the same full pinned integrity check. Omit the flag
for the original response shape; whole-dataset verification and the receipt
maintenance routes do not accept it. This proof is distinct from graph-info
metadata counts. It does
not certify a later catalog, a backup, or storage power-loss durability.
This is stronger than metadata readiness and does not repair or write data.

One verification may be active per service. It shares the ordinary engine
admission and deadline; an explicitly supplied `X-TripleBit-Query-ID` can
be cancelled using the operator query route. The native child has a
process-wide virtual address-space maximum; it is not a total service
RSS limit. Budget exhaustion, corruption or other verification failure,
stale version, cancellation, busy service and timeout are errors, not
partial success. The service does not reveal native file paths or stderr.
Responses are bounded to 8 KiB and marked no-store.

The Python client accepts the same exact version and scope:

```python
proof = operator.verify_dataset(version=reviewed_version, graph="urn:orders",
                                query_id="verify-orders-1", with_triple_count=True)
print(proof.triples)  # exact integer; None when not requested
```

## Operator selected-graph health

Authenticated managed services expose a bodyless
`GET /v1/maintenance/health?graph=DEFAULT` to the operator role. Select a
named graph with a URL-encoded raw IRI. An optional `version` pins the
reviewed catalog; a stale version returns HTTP 409 with `stale_dataset`.

Success is HTTP 200 with `status: "ready"`, `check: "metadata"`,
`scope: "single_graph"`, the selected raw `graph` (null for default),
`version`, and `wal_segments`. It checks that graph's referenced file
identity, index layout, and WAL headers, without opening other graphs or
replaying WAL. A missing/unavailable selected graph returns HTTP 503
`status: "not_ready"` with the same scope and graph, and reason
`metadata_unavailable`; it carries no successful version or count.
Probe timeout, busy, and failure are separate 503 reasons. The probe
shares the existing single readiness slot and two-second native deadline.
Whole-dataset readiness remains independent; a healthy selected graph
does not imply a healthy catalog or prove full RDF integrity.

The route is disabled for anonymous, graph-scoped, or fixed-catalog
query services. It does not mutate data or run maintenance. The Python
SDK uses `operator.graph_health("urn:catalog", version=reviewed_version)`
and returns an immutable `GraphReadiness` result; authorization and stale
version errors are not interpreted as not-ready graph data.

## Operator selected-graph counts

An authenticated managed service exposes a bodyless
`GET /v1/maintenance/info?graph=urn%3Aorders&version=123-456` to the
operator role. Use `graph=DEFAULT` for the default graph. Both the raw
graph IRI and exact reviewed catalog version are required; the service
never substitutes a newer token or counts the whole catalog on omission.

The HTTP 200 JSON response has `scope: "single_graph"`, the exact
`version`, `graph` (null for DEFAULT), and unsigned 64-bit
`triples` and `wal_segments` counts. It replays only the selected graph's
committed WAL under the configured per-graph workspace and request
deadline. This is not a whole-dataset integrity verification or a
process-wide RSS limit. Missing graphs return 404; stale catalog
versions return 409 before graph loading. A workspace refusal, deadline
expiration or corrupt component is an error, never a partial count.

This read shares the service's single full-inspection slot with
verification and ordinary read admission. Supply an optional
`X-TripleBit-Query-ID` to observe and cancel the request with the existing
operator query controls. Responses are bounded to 8 KiB and marked
no-store. Native file paths and diagnostics are not returned. Anonymous,
graph-scoped and fixed-catalog services cannot use this route. No data,
statistics or configuration are changed.

```python
info = operator.graph_info("urn:orders", version=reviewed_version,
                           query_id="count-orders-1")
print(info.triples, info.wal_segments)
```


### Explicit subclass membership at a pinned catalog

`GET /v1/maintenance/subclass-membership?data=urn%3Aorders&schema=urn%3Aclasses&version=123-456`
requires an authenticated operator credential, two distinct named absolute
IRIs and an exact catalog version. The endpoint is unavailable on a standalone
snapshot, unauthenticated service or fixed-catalog query-only service. Scoped
read/append/export credentials and receipt monitors do not gain this access.

The native `dataset-subclass-membership` command reads only the two selected
graphs. It verifies named-IRI subclass edges and returns direct and transitive
IRI type membership, deduplicated across cycles and multiple proofs. It does
not infer domain/range, OWL, or materialize any triples. Results contain the
exact version, RDF graph terms and sorted pairs; a missing graph is 404, a
non-IRI subclass edge is 400 `invalid_subclass_schema`, stale version is 409,
oversize results are 413 and timeout is 504. Results cap at 10,000 pairs and
1 MiB, using the smaller of the configured per-graph memory/deadline and
64 MiB/30 seconds. The workspace is not an RSS limit. No partial data is
returned, and successful and failed reads use no-store. A supplied
`X-TripleBit-Query-ID` supports the existing cancellation API; this inspection
shares the verification and graph-info slot.

Python installed SDK records immutable typed pairs:

```python
membership = client.subclass_membership("urn:orders", "urn:classes", version=version)
for pair in membership.pairs:
    print(pair.entity, pair.class_iri)
```
The SDK validates both selected graphs, the exact version, sizes, distinct
IRI pairs, and the JSON field set. The endpoint is not an RDFS entailment
regime for SPARQL.

A separate explicit `GET /v1/maintenance/domain-range-membership` accepts the
same data, schema and version parameters and resource/authentication limits.
It also derives IRI types from the selected data's explicit property
statements and the selected schema's named `rdfs:domain`/`rdfs:range`
rules, then computes the same subclass closure. It does not infer
subproperties, axioms or OWL. Its result contains the additional discriminator
`profile: "domain_range_subclass"`. The existing subclass route remains
unchanged and rejects broader-profile receipts; the new route rejects a
subclass-only receipt. Python:
```python
membership = client.domain_range_membership("urn:orders", "urn:classes", version=version)
assert membership.profile == "domain_range_subclass"
```

A third explicit `GET /v1/maintenance/subproperty-membership` uses the same
operator-only, version-pinned read boundary and limits. In addition to direct
domain/range rules, it derives types from transitive named
`rdfs:subPropertyOf` paths in the selected schema graph, then applies subclass
closure. Cyclic property hierarchies deduplicate. Non-IRI edges in any of the
four selected schema predicates are rejected; the older routes do not interpret
subproperty edges. It does not materialize data, generate property statements,
or enable general RDFS/OWL entailment. The separate profile discriminator is
`subproperty_domain_range_subclass`, never interchangeable with the other two.
Python:
```python
membership = client.subproperty_membership("urn:orders", "urn:classes", version=version)
assert membership.profile == "subproperty_domain_range_subclass"
```

The independent `GET /v1/maintenance/equivalent-class-membership`
uses the same operator-only access, two named graph/version parameters,
cancellation, no-store and result/resource limits. It derives explicit
IRI type membership through directed subclass and bidirectional
named-class OWL equivalence edges. It rejects non-IRI endpoints on
either relation across the entire selected schema, even if the unsupported edge
is unrelated to the queried data. See the [version-pinned schema preflight](query-language.md#explicit-named-equivalent-class-membership) before using external OWL vocabularies.
It does not apply domain/range or subproperty rules,
`owl:sameAs`, anonymous class expressions, materialization or general
OWL entailment.

```python
membership = client.equivalent_class_membership("urn:orders", "urn:classes", version=version)
assert membership.profile == "equivalent_class_subclass"
```



## Operator SHACL validation

For an authenticated managed dataset, an operator may perform read-only
validation of one graph against a separate named shapes graph:

```http
GET /v1/maintenance/validate?data=DEFAULT&shapes=urn%3Arules
```

Use URL-encoded raw graph IRIs (no angle brackets) for named graphs and
the optional `version` returned by the catalog to pin the reviewed
snapshot. Both conforming and nonconforming reports return HTTP 200;
`conforms`, `results`, `version`, `data_graph` (null for default), and
`shapes_graph` are the same JSON fields as native `dataset-validate
--with-version`. This is a TripleBit-specific JSON endpoint for the
supported [SHACL subset](shacl.md), not a general SHACL RDF report.

A stale version returns 409, a nonexistent graph 404, invalid selectors
or unsupported shapes 400, native validation budget refusal 422,
oversized report (8 MiB) 413, and deadline expiry 504. A partial or
invalid engine report is never returned as a successful report.
The configured graph workspace applies per selected graph; the operation
shares the normal read admission and request deadline. GET responses
are marked no-store. Anonymous, graph-scoped and fixed-catalog services
cannot use the route; no writes, automatic repairs, or other graph
validation are performed.

Python SDK: `operator.validate_shacl("DEFAULT", "urn:rules", version=reviewed_version)`
returns an immutable `ShaclReport` with a tuple of typed `ShaclViolation`
findings. Nonconformance is a normal result; invalid, truncated or stale
responses raise errors rather than being interpreted as conformance.

## Operator WAL inventory

Authenticated managed endpoints expose a bodyless
`GET /v1/maintenance/wal?limit=50` for the `operator` role only. It returns
the same ordered page and pinned version as `dataset-list --json --with-wal-bytes`:

```json
{"version":"1700000000-1234","graphs":[null,"urn:catalog"],"wal_segments":[0,2],"wal_logical_bytes":[0,4096],"next_offset":null}
```

Each count and size belongs to the graph at the same array index; `null`
is the default graph. The example sizes are illustrative. Logical bytes
are the sizes of referenced WAL files, not allocated disk space or a
payload integrity check. The endpoint inspects file metadata without
opening graph data or replaying WAL; missing referenced files fail rather
than appearing as zero. It does not compact, checkpoint or change data.
Supply `offset` and the first page's `version` to continue; a changed
catalog returns 409 and the caller must discard earlier pages. The limit
is 1–100 and the response is bounded to 1 MiB. Anonymous, graph-scoped and
fixed-catalog query services do not expose an inventory.

Python uses the authenticated local client and typed entries:

```python
page = Client(url, token=operator_token).wal_inventory(limit=50)
for entry in page.graphs:
    print(entry.graph, entry.wal_segments, entry.wal_logical_bytes)
# Pass page.next_cursor to wal_inventory() for the next page, if non-None.
```

## Managed graph catalog

`GET /v1/graphs?limit=2` lists registered graphs from the committed catalog
of a managed dataset. It works on read-only endpoints and never opens the
graph's data or replays its WAL. The response is JSON with the dataset
`version`, an ordered `graphs` array, and `next_offset` (`null` at the end):

```json
{"version":"1700000000-1234","graphs":[null,"urn:catalog"],"next_offset":2}
```

The default graph is `null` and appears first. Named graphs, including empty
ones, follow in catalog order. A named entry is a raw IRI string suitable
for an SDK graph selector. To continue pass the returned offset together with
the same version, for example `/v1/graphs?limit=2&offset=2&version=1700000000-1234`.
If the committed version changes, the server returns 409 `stale_dataset`:
restart at the first page instead of combining pages from different versions.
The default page size is 50 and the limit is 100 entries; normal request
admission, deadline and 1 MiB response cap apply. Invalid parameters return
400 `graph_catalog_parameters`; a standalone snapshot returns 404.
This is a catalog listing, not a graph integrity check or an RDF export.

The source-tree Python SDK exposes the same listing as `Client.list_graphs()`.
It returns an immutable `GraphCatalogPage`, and the next page takes the returned
`GraphCatalogCursor`, so both the version and offset travel together:

```python
from triplebit_http import Client

client = Client("http://127.0.0.1:8080")
page = client.list_graphs(limit=20)
if page.next_cursor is not None:
    next_page = client.list_graphs(limit=20, cursor=page.next_cursor)
# Use any non-None entry in page.graphs directly as a scoped query's graph IRI.
```

If `ServiceError` reports `409 stale_dataset`, discard any accumulated pages
and start again without a cursor. The SDK never silently retries on a new
version. The cursor pins the listing, not a later SPARQL request; later queries
read the then-current version of the selected graph.

The source-tree [Java SDK](../sdk/java/README.md#discover-registered-graphs)
also exposes version-pinned pages through `TripleBitClient.listGraphs()`. The
[source-preview Node.js reader](../sdk/javascript/README.md#list-the-managed-graph-catalog)
uses the same protocol through `TripleBitReader.listGraphs()`.

The equivalent local command is
`triplebit dataset-list data --json --limit 2`; use `--offset` and
`--expect-version` for the next page. The original text command still lists all
graph names as before.

## Managed graph exploration

The loopback service with `--dataset` exposes these read-only JSON endpoints:

```sh
curl -G http://127.0.0.1:8080/v1/neighbors \
  --data-urlencode 'node=urn:example:start' --data-urlencode 'direction=both'
curl -G http://127.0.0.1:8080/v1/neighborhood \
  --data-urlencode 'node=urn:example:start' --data-urlencode 'max_hops=3' \
  --data-urlencode 'max_edges=200'
curl -G http://127.0.0.1:8080/v1/shortest-path \
  --data-urlencode 'source=urn:example:start' --data-urlencode 'target=urn:example:goal' \
  --data-urlencode 'scope=all' --data-urlencode 'predicate=urn:example:links' \
  --data-urlencode 'max_hops=4'
```

Pass an absolute IRI (bare or in angle brackets), or a blank-node RDF
term from a prior response. A blank-node request must include that
response's `version` parameter. Pass the `version` for any continuation
that must stay on the same committed view. A write, published checkpoint,
or restored dataset can invalidate it. On HTTP 409 `stale_dataset`,
discard the old view and start again from an IRI, not a stale blank label.

By default the scope is the default graph; pass `scope=all` or
`graph=<absolute IRI>` (not both). An existing empty graph is valid;
an unknown graph returns HTTP 404 `graph_not_found`. The disk read for
one graph opens only that graph's indexes and WAL, but the version still
identifies the entire committed catalog. Changes elsewhere can invalidate it.
`scope=all` reads across graphs as before. Optional
`direction` is `out` (default), `in` or `both`. Optional `predicate`
uses an absolute IRI and can be repeated for up to eight distinct IRIs
on current source. The result uses only that subset, even when some of
the IRIs are absent. A path may mix edges from the subset. Within each
graph and direction, selected predicates use canonical IRI order and
edges within a predicate use index order. Duplicate predicates return
HTTP 400. Multiple predicates currently use disk even when an optional
in-memory index is active. `max_edges` is 1–1,000 (default 200);
for neighborhoods and paths, `max_hops` is 1–64 (default 8).
The original one-hop endpoint does not accept `max_hops`.

Responses contain `version` and original RDF `edges` (including graph,
subject, predicate, object, neighbor and direction); they use
`Cache-Control: no-store`. Neighbors report `truncated`. Neighborhoods
also report `root`, `examined_edges` and `hop` on each discovery edge.
This is a disk read using [the bounded breadth-first discovery](graph-exploration.md#multi-hop-neighborhood-discovery)
of the CLI, not an induced graph export or a resident index operation.
Shortest paths
report `status` and `examined_edges`; `edge_limit` and `hop_limit` are
inconclusive, not `unreachable`. Oversize responses return HTTP 413,
timeouts HTTP 504 and admission refusal HTTP 503. The exploration command
shares the read pool, has a 1 MiB HTTP response limit, and opens disk
indexes with a separate 1 MiB workspace per graph. These are not hard
whole-process memory limits. The endpoints are not available in snapshot
mode and do not enable writes.

### Multi-hop exploration from Python

```python
from triplebit_http import Client

client = Client("http://127.0.0.1:8080")
result = client.neighborhood(
    "urn:example:start", graph="urn:example:scene",
    predicates=("urn:example:links",), max_hops=3, max_edges=200,
)
for edge in result.edges:
    print(edge.hop, edge.graph, edge.subject, edge.predicate, edge.object)
```

`NeighborhoodResult` contains the immutable witness edges, root, version,
examined count and truncation flag. Each `NeighborhoodEdge` keeps the
original RDF terms and traversal direction; the graph is `None` for the
default graph. To re-center on a resource, pass `edge.neighbor` and
`version=result.version` with the intended graph and predicate filters.
Blank nodes require that version. Handle HTTP 409 `stale_dataset` by
discarding the old view and restarting from an IRI. The client does not
retry without the requested version. Select `all_graphs=True` explicitly
for a cross-graph traversal. The method requires a server with the
neighborhood endpoint; it does not fall back to a one-hop read.

For Java 17+, the [source SDK](../sdk/java/README.md#multi-hop-neighborhood-discovery)
also exposes a typed, bounded neighborhood read.

### Optional authenticated personalized rank

The opt-in `--dataset-personalized-rank` route provides a bounded one-graph
personalized PageRank primitive over explicit predicates. It requires a
broad read or operator credential and managed disk reads. It is disabled
by default, shares the existing local read admission/deadline/cancellation,
and rejects graph-scoped and write-only credentials. See
[the local ranking model, HTTP limits and Python SDK example](personalized-rank.md#optional-authenticated-httppython-preview).
Python, Node.js and Java support the same authenticated numeric-loopback HTTP
or explicitly verified HTTPS origin for rank. See the
[Python and Node.js examples](personalized-rank.md#optional-authenticated-httppython-preview)
and [Java personalized rank](../sdk/java/README.md#read-bounded-personalized-pagerank).

### Local graph workbench

Open `http://127.0.0.1:8080/workbench` while the loopback service is
running in managed dataset mode. No browser build step or remote assets
are required. Choose neighbors, multi-hop neighborhood or shortest path,
with an explicit scope and limits. A neighborhood shows the hop on each
witness edge, and distinguishes an exhausted scan budget from a completed
result. Click a returned resource to re-center on the same snapshot. **Reset snapshot** drops
the existing view. After a stale response the workbench clears old edges
and blank-node inputs; start a fresh exploration from an IRI.

The **SPARQL & query plan** panel runs read-only SPARQL through
`POST /v1/sparql` or shows the estimated plan through
`POST /v1/explain` with a UTF-8 `application/sparql-query` body.
EXPLAIN returns plain text and does not execute the query. Both request
types use their own committed views and do not change the exploration
snapshot above. The panel does not send SPARQL Update.

Select **Named graph** and open **Browse named graphs** to choose a graph
without typing its IRI. The picker loads one catalog page at a time and
fills the Graph IRI field without starting an exploration. A stale list
offers **Refresh list**; it leaves the typed IRI and any pinned exploration
snapshot unchanged. Manual input remains available.

An optional end-to-end smoke uses a real Chromium browser:
`python3 tests/workbench_browser.py build/triplebit --chromium /path/to/chrome`.
It needs Playwright for Python, which is not a runtime dependency.

## SDK query plans

Python, Node.js and Java can request the managed service's estimated SPARQL
query plan without running the SELECT, ASK, CONSTRUCT or DESCRIBE operation:

```python
from triplebit_http import Client

client = Client("http://127.0.0.1:7878")  # token=read_token on an authenticated service
print(client.explain("SELECT ?o WHERE { <urn:a> <urn:label> ?o }"))
```

```js
const plan = await db.explain('SELECT ?o WHERE { <urn:a> <urn:label> ?o }');
// db is a TripleBitReader, or a TripleBitOperator with a local operator token.
console.log(plan);
```

Java exposes the existing `TripleBitClient.explain(sparql)` method. The
Python and Node clients accept 1–1048576 UTF-8 query bytes and return a
nonempty plain-text plan within a 1 MiB response limit over one direct local
POST to `/v1/explain`. They do not redirect, automatically retry, or fall
back to executing the query. The estimates describe a separately opened
committed view; they are not actual row counters, elapsed query times, or a
pin for a later request. Graph-scoped and receipt-only credentials do not
gain query-plan permissions.

## List and cancel reads

Pass a unique identifier to the optional SDK argument `client.query(sparql, query_id="search_42")`.
From another thread, call `client.cancel("search_42")`. On the wire the query supplies
`X-TripleBit-Query-ID`; cancellation uses `DELETE /v1/queries/search_42`.
Identifiers contain 1–64 ASCII letters, digits, underscores or hyphens. A queued
or running read returns 409 `query_cancelled` after cancellation. The control
request returns 204 for an active identifier and 404 after completion.
Cancelling a running read terminates its assigned child; the service starts a new
engine on demand. Updates do not accept query identifiers. A query deadline returns
504 `timeout` and its engine can handle subsequent requests.

`GET /v1/queries` (Python: `client.list_queries()`) lists admitted SPARQL
reads as `{"queries":[{"id":"search_42","state":"running","elapsed_ms":12}]}`,
sorted by ID. Reads without an explicit identifier receive an automatic
one. States are `queued`, `running` and `cancelling`; elapsed time is
since admission to the engine queue. Updates and internal Graph Store
queries are not listed. Only status and identifiers are returned, not
query text or user data. This is a point-in-time list: a read can finish
before the subsequent DELETE. Use a distinct ID for every request to
avoid targeting a newer request that recycled the same ID. Like
cancellation, this endpoint is for trusted loopback users only.

## Staged SPARQL Update sessions (opt-in, loopback)

For clients that prepare one atomic update across several HTTP requests,
`--dataset-staged-transactions` enables volatile, owner-scoped staging. It
requires `--dataset --allow-update --dataset-coordinate-writes
--dataset-write-receipts --auth-config FILE` with version-2 named write
credentials. It is incompatible with a service base, a fixed-catalog view,
unauthenticated service, and graph-scoped credentials. The listener and
existing write authorization are unchanged; this is **not** a tenant-isolated
database or a public transaction service. Audit configuration, if present,
continues to gate every staged action.

1. Begin with `POST /v1/transactions`, JSON:
   `{"request_id":"0123456789abcdef0123456789abcdef","expected_version":"1-2"}`.
   Supply the actual original catalog version (e.g. the version from the
   authenticated write receipt usage endpoint). The ID is 32 lowercase
   hexadecimal digits and the version is a canonical nonzero pair of uint64
   decimal fields. The server returns 201 and a manifest with a random
   transaction token. Repeating the same owner/ID/version returns 200 and
   the same token without extending its expiry; a different version is 409.
2. For all subsequent requests, provide the same write bearer credential
   and `X-TripleBit-Transaction-Token: TOKEN`. Transaction headers on other
   routes are rejected rather than interpreted as a direct update. Use
   `POST /v1/transactions/ID/operations`, `Content-Type:
   application/sparql-update`, and `X-TripleBit-Transaction-Sequence: 0`
   (then 1, 2, ...). Every body is an exact nonempty UTF-8 byte fragment
   of the final SPARQL Update script. The server does not add semicolons,
   newlines, prefixes, or a service base, and does not parse fragments
   independently. Include any required separators in your own bytes.
   Retrying an existing sequence with identical bytes returns 200 without
   appending or charging capacity again; changed bytes or a gap is 409.
3. Inspect with bodyless `GET /v1/transactions/ID`. The manifest contains
   request ID, original expected version, operation **fragment count**,
   cumulative raw byte count, lowercase SHA-256 of the concatenated bytes,
   state (`staging`, `frozen`, `committing`), whether a native submission
   was attempted, and remaining milliseconds. It includes no script,
   internal receipt ID, or token. An absent, expired, foreign-owner, or
   incorrect-token session returns the same 404. Staging never opens an
   engine transaction or acquires a native writer lock. Ordinary queries
   do not see staged edits, and there are no session-scoped queries.
4. Commit with `POST /v1/transactions/ID/commit`, JSON
   `{"operations":2,"script_sha256":"<64 lowercase hex digits>"}`.
   A mismatched fragment count/hash returns 409 without submitting and
   does not freeze an open session. The matching manifest freezes the
   script and allows only one in-flight commit lease per session. The
   server sends one native fenced recorded Update; all operations execute
   atomically at the original catalog version. A verified commit or exact
   durable receipt replay returns 204 with no response body. No separate
   writes are performed for individual fragments, no digestless receipt
   lookup is used, and no HTTP success is cached.
5. The bodyless `DELETE /v1/transactions/ID` discards an unsubmitted
   session (204); it can also discard a frozen session refused before
   native submission. Once submission has been attempted, or while a
   commit is in flight, DELETE returns 409 and cannot claim rollback.
   Discarding a newly re-staged session after restart does not undo an
   earlier native submission.

The absolute lifetime is 300 seconds from begin; retries do not extend it.
Limits: 64 sessions per service, 8 per named principal, 8 MiB of retained
fragment bytes in total, 1 MiB per complete script, at most 32 fragments of
1..64 KiB, and 1 KiB per JSON manifest. These are staging quotas, not an
overall native query or process RSS bound. Each in-flight lease has bounded
script/frame copies. Incomplete staging bodies occupy bounded HTTP
connection slots under an absolute body deadline, not native/query admission;
bodyless status and rollback are registry-only control operations. Session
bytes and tokens are held only in service memory; expired entries are
reclaimed on staging operations and an
in-flight entry is not evicted. No unbounded tombstone map is retained.
Global/session exhaustion refuses new work rather than evicting another
owner's session. Every transaction response is non-cacheable.

**Uncertain outcomes and retries:** a connection failure is not proof of a
rollback. If native dispatch may have started, keep the same named owner,
original ID/version, and exact byte script/manifest; explicitly repeat the
matching commit or, after expiration/restart, begin and re-stage the same
bytes and commit again. The service never retries on your behalf. Native
receipt ID and digest are domain-separated and bind the owner identity and
client ID; the digest also binds the original version and exact script, so
an unrelated receipt cannot be treated as a successful replay. A fresh
original-version mismatch is rejected rather than rebasing. Definitive
first-attempt pre-publication refusals can report `write_outcome:
not_committed` for that attempt; if a preceding submission in the same
resident session could have published, a later refusal reports `unknown`
instead. After staging expiration or restart, no volatile history remains,
so even a definitive refusal of the newly submitted attempt does not resolve
an earlier ambiguous attempt. Missing/retired receipts, restore,
changed owner identity or changed catalog may prevent recovery; do not
silently create a new ID/version and repeat an ambiguous update. Session GET
is only volatile staging status, not a durable receipt query. Use the
existing recorded-write retention and recovery procedures with an operator
when an outcome cannot be resolved.

This provides multi-request **write staging** followed by one recorded
atomic native update, not interactive read-your-writes, a long-lived ACID
snapshot or arbitrary read/write database transactions. The existing native
write admission, memory/storage limits, background maintenance and catalog
fencing still apply; the staging TTL does not cancel or time-limit a
native commit already admitted.

### Python SDK: explicit staged plans

Use the same authenticated numeric-loopback `Client`, on HTTP or with
`tls=True` and the appropriate verifying CA file for HTTPS. Pin the exact
original plan before sending any request. The SDK converts supplied strings
to UTF-8 bytes once, copies the fragments into an immutable tuple, and
computes the byte count and whole-script SHA-256 without inserting separators.

```python
from triplebit_http import Client, StagedUpdatePlan
from secrets import token_hex

client = Client("http://127.0.0.1:7878", token=write_token)
plan = StagedUpdatePlan(token_hex(16), client.write_receipt_usage().version, [
    "INSERT DATA { <urn:a> <urn:p> <urn:b> };\n",
    "INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:c> } }",
])
# Persist the original ID, version and exact fragments before submission.
tx = client.begin_staged_transaction(plan)
tx.append(0)
tx.append(1)
assert tx.status().script_sha256 == plan.script_sha256
tx.commit()  # one explicit request, native commit/replay proof or an error
```

`append(sequence)` always uses the corresponding original fragment; an
explicit repeat of that sequence uses the same bytes. The SDK validates each
returned manifest against an exact prefix of the original plan, including
fragment count, byte count, hash and original version. `status()` is volatile
metadata, not an outcome proof, and `rollback()` discards only unsubmitted
staging. The session token and fragment contents are excluded from object
representations and peer-controlled error messages are never echoed. There is
no implicit commit, loop that retries requests, automatic version refresh,
redirect, proxy, HTTPS downgrade, or independent receipt lookup.

A `StagedTransactionRejected` identifies a recognized refusal of this
specific request; `StagedTransactionStateUnknown` means a staging response
could not be verified (e.g. lost append acknowledgement). Preserve the plan
and explicitly inspect or repeat the appropriate staging action. A
`StagedTransactionOutcomeUnknown` means a submitted commit may have published;
it includes the original request ID, expected version and script hash.
Do not discard the plan, refresh the version, or use a new ID. Explicitly
repeat `tx.commit()` on the same unchanged session, or if the session expired
or the service restarted, use the same named owner and dataset to restage:

```python
tx = client.begin_staged_transaction(plan, reconcile=True)
for sequence in range(len(plan.fragments)):
    tx.append(sequence)
tx.commit()
```

This recovery procedure is caller-driven; BEGIN does not stage or commit
anything automatically. If the service address/port changed, deliberately
create a new authenticated client for the correct local service, retaining
verified TLS when using HTTPS. With `reconcile=True` or a preceding unknown
commit on the resident handle, even a subsequent definitive refusal cannot
resolve the earlier ambiguous outcome and is surfaced as unknown. The same
conservative rule applies if a reused session's manifest reveals prior or
in-flight submission that this handle has not acknowledged. Rollback
is not offered on that uncertain handle. Only a confirmed native commit or
digest-verified exact replay resolves it. Handle actions are intended for
sequential use.

### Node SDK: explicit staged plans

The source Node SDK offers the same caller-owned immutable plan and explicit
stage/commit sequence through
[`TripleBitStagedWriter`](../sdk/javascript/README.md#stage-one-atomic-recorded-update-across-requests).
It uses the existing verified numeric-loopback HTTP/HTTPS transport with a
named write credential and exactly one network attempt per action. Input
fragments are copied to private UTF-8 bytes; each returned manifest must
match the original version and exact prefix count, byte count and SHA-256.
The fragment getter returns defensive copies for persistence. Neither the
plan's normal object representation nor the opaque handle exposes its
private fragment storage or session token.

The Node session rejects overlapping handle actions locally rather than
dispatching them concurrently. Its typed rejection/state-unknown/outcome-
unknown errors have the same distinction as the Python client: a recognized
refusal proves at most this attempt, and an earlier unresolved commit
remains unknown until exact native replay succeeds. No automatic restage,
version refresh, commit, retry or separate receipt lookup is performed.
The native-backed [Node staged fixture](../tests/javascript_staged_sdk.py)
qualifies strict wire parsing, owner/token isolation, actual lost append and
commit acknowledgements and exact replay after restart on HTTP and verified
HTTPS, with no duplicate data.

### Java SDK: explicit staged plans

With the matching source client, authenticated `TripleBitClient.withToken`
or `withTlsToken`, create an immutable `StagedUpdatePlan.fromStrings` or
`fromBytes` with the original request ID, exact catalog fence and UTF-8
fragments. Call `beginStagedTransaction(plan)`, then each `append(index)`,
`status()`, `commit()` or `rollback()` explicitly. The Java client uses
the existing bounded one-shot direct nonblocking socket (verified TLS
when selected), not JDK HttpClient mutation retry. A concurrent action
on the same handle is rejected before dispatch. No automatic commit,
retry, refresh, public host selection or insecure TLS fallback.

An unverified staging acknowledgement raises
`StagedTransactionStateUnknown`; a potentially published commit raises
`StagedTransactionOutcomeUnknown`. A known refusal
(`StagedTransactionRejected`) is attempt-only; prior uncertainty is not
cleared by a refusal. After an unknown commit, explicitly invoke
`beginStagedTransaction(plan, true)` and restage the exact original
fragments before committing. No session-scoped query, durable staging
session, or read-your-writes is claimed. See the
[Java SDK guide](../sdk/java/README.md#explicit-staged-transaction-plans)
and [packaged native tests](../tests/java_staged_sdk.py).


## Graceful service stop (POSIX)

After `triplebit-serve` prints its ready URL, SIGTERM to its service PID requests
an orderly stop. The listener stops accepting new connections and closes before
waiting for existing maintenance and admitted requests. Existing request and
native-child ownership/timeout behavior remains in force; a connection already
admitted may finish. Repeated SIGTERM during this drain is idempotent. No new
maintenance passes are started after the maintenance controller is stopped.

Configure the supervisor/container grace to cover the configured work and
header timeouts, admitted queue and any maintenance in flight. These are not
a hard wall-clock shutdown guarantee. Startup before readiness and forced kill
still require crash recovery; lost write acknowledgements are not proof of
rollback. For recorded writes, reconcile the original durable receipt and use
only the existing exact-ID replay contract. Embedded `Endpoint.serve_forever`
keeps its explicit `shutdown()` API.

## Service metrics

Scrape `GET /v1/metrics` in Prometheus text format. Counters and latency
buckets reset when the endpoint process restarts. Request and error counters
cover SPARQL POSTs, including rejected requests; scrapes are excluded. Use
`rate(triplebit_requests_total[5m])` for requests/second and
`histogram_quantile(0.95, rate(triplebit_request_duration_seconds_bucket[5m]))`
for end-to-end p95 in seconds.

| Metric | Meaning |
| --- | --- |
| `triplebit_rejected_connections_total` | Connections or parsed requests rejected because service admission was full |
| `triplebit_request_header_timeouts_total` | Connections whose absolute request-line/header deadline expired before application dispatch |
| `triplebit_errors_total` | SPARQL requests returning HTTP 4xx or 5xx |
| `triplebit_process_peak_rss_bytes` | Service process high-water RSS; Linux uses the current executable image's `/proc/self/status` VmHWM when available (no inherited pre-exec parent peak), otherwise platform getrusage. |
| `triplebit_process_peak_rss_procfs_observed` | 1 when service RSS came from Linux VmHWM; 0 when platform getrusage fallback is used. |
| `triplebit_child_peak_rss_bytes` | Largest reported native worker/completed-child RSS, including live workers after responses; platform getrusage can include inherited pre-exec peak on Linux. Not total host or simultaneous child RSS. |
| `triplebit_query_workspace_peak_bytes` | Largest tracked algebra workspace of completed queries |
| `triplebit_query_spill_bytes_total` | Bytes written by instrumented external query operators on successful execution |
| `triplebit_wal_bytes`, `triplebit_wal_segments` | Standalone snapshot physical WAL directory bytes and transaction segment count; legacy zero values on a managed catalog are not its WAL usage |
| `triplebit_storage_capacity_observed` | Whether filesystem capacity at the database path was successfully observed |
| `triplebit_storage_total_bytes`, `triplebit_storage_available_bytes` | Total capacity and blocks available to the service account, in bytes; present only on successful observation |
| `triplebit_storage_total_inodes`, `triplebit_storage_available_inodes` | Inode counts if supported by the filesystem; otherwise omitted |
| `triplebit_recorded_storage_reserve_configured`, `triplebit_recorded_storage_reserve_bytes` | Whether recorded-write reserve protection is configured and its threshold (bytes only if configured) |
| `triplebit_recorded_storage_reserve_observed`, `triplebit_recorded_storage_below_reserve` | Whether a configured reserve comparison was observed; below-reserve omitted when unknown |
| `triplebit_recorded_storage_headroom_bytes`, `triplebit_recorded_storage_shortfall_bytes` | Nonnegative surplus or deficit against the configured reserve; omitted when comparison is unknown |
| `triplebit_recorded_storage_refusals_total{reason="reserve"|"probe_unavailable"}` | Native typed pre-application recorded-write refusals; replay, fence and mismatch do not count |
| `triplebit_recorded_receipt_capacity_enabled`, `triplebit_recorded_receipt_capacity_observed` | Authenticated recorded-write mode and successful receipt-capacity observation (observed omitted when disabled) |
| `triplebit_recorded_receipt_used`, `triplebit_recorded_receipt_limit`, `triplebit_recorded_receipt_remaining`, `triplebit_recorded_receipt_capacity_exhausted` | Active receipt count, catalog admission limit, remaining slots (clamped to zero), and exhaustion; omitted on failed or throttled probes |
| `triplebit_recorded_receipt_warning_slots`, `triplebit_recorded_receipt_warning` | Opt-in advisory free-slot threshold and flag (1 when observed remaining is at or below threshold); threshold is configuration, flag omitted on failed/throttled probes |
| `triplebit_recorded_cold_segment_warning_threshold`, `triplebit_recorded_cold_segment_metadata_observed` | Opt-in `--recorded-cold-warning-segments N`, configured threshold and successful same-version catalog metadata observation |
| `triplebit_recorded_cold_segments_used`, `triplebit_recorded_cold_segments_limit`, `triplebit_recorded_cold_segments_remaining`, `triplebit_recorded_cold_segment_warning` | Cold references (not verified archived rows), limit and free references; warning 1 at or below threshold; omitted on failed/throttled/malformed observations |
| `triplebit_managed_catalog_enabled`, `triplebit_managed_metadata_observed` | Managed-catalog mode and whether this scrape obtained a successful bounded metadata observation |
| `triplebit_managed_metadata_throttled` | Managed scrape skipped because another scrape requested a probe less than one second earlier |
| `triplebit_managed_graphs`, `triplebit_managed_named_graphs`, `triplebit_managed_wal_segments` | Counts from one pinned managed-catalog metadata probe, present only if observed |

Reserve gauges are advisory scrape-time values, not a reservation or a
promise that the next write fits. The actual native pre-application guard
remains authoritative. Configured reserve scrapes use no-store.

Managed-catalog scrapes share the same single bounded probe slot as
`/v1/ready` and selected-graph metadata diagnostics. Only scrape-triggered probes are
limited to one attempt per second; quicker scrapes omit managed counts and
set the throttled gauge to one. Explicit readiness and graph diagnostics
are unaffected. If the slot is
busy, metadata is missing, or the probe fails or times out, the scrape
still returns service metrics, sets `triplebit_managed_metadata_observed`
to zero and omits the three managed counts; it does not report missing
measurements as zero. This is metadata observation, not full integrity
verification, and scrapes never open graph payloads for replay. Use the
operator WAL inventory endpoint for graph-level bytes and pagination.

In authenticated recorded-write mode, the operator-only metrics scrape also
reads receipt usage from the same pinned metadata observation via native
`dataset-health --with-receipt-usage`. It neither scans receipt pages nor
verifies their contents; use receipt preflight for integrity. Explicit
readiness response and receipt-monitor authorization remain unchanged.
Receipt counts are never exposed in unauthenticated mode, never cached across
scrapes, and omitted when the observation is unavailable (including an older
native binary lacking the probe option). The authenticated capacity response is
marked no-store. No graph name, request ID, catalog version or path is a
metric label.

Capacity gauges are a point-in-time observation of the filesystem at the
database path, not a quota or a guarantee that a particular mutation will
fit. A failed capacity syscall omits values and sets the observed gauge to
zero; it does not imply an empty filesystem. The available count excludes
blocks reserved from the service account. Filesystems mounted separately
for backups, audit journals or other locations need their own monitoring.
With credentials enabled, these gauges inherit the existing operator-only
metrics authorization and audit gate; no path or filesystem name is exposed.

### SPARQL execution outcomes

`triplebit_sparql_completions_total` counts completions of admitted, decoded
SPARQL GET and POST query/update execution, including form POST and the fenced
recorded update route. Fixed labels are `operation="read"|"update"` and
`outcome`: `success`, `timeout` (including write admission timeout),
`cancelled` (explicit query cancellation), `memory_budget`, `result_too_large`,
`invalid_request` (other 4xx), `conflict` (other 409), `unavailable` (503/507),
`internal_error` (other errors), or `disconnect` (connection lost while replying).
A disconnect or error does not establish a write outcome; use the write receipt
contract before retrying.

`triplebit_sparql_slow_completions_total` counts the subset whose elapsed
time is at least `triplebit_sparql_slow_threshold_seconds` (currently 1).
Time begins at SPARQL execution after authorization, request decoding and
admission, and includes queue wait, native processing, result encoding and
successful response send. Failures end at error classification before the
error reply is sent. It is not an end-to-end client latency or native-only
measure. Early transport/auth/admission failures, other endpoints and
unfinished calls are excluded. Both counters are process-local, reset with
the service, and use only fixed server labels; no query text, graph names,
request IDs, tokens or error messages are retained.

For example, use `sum by (operation, outcome)
(rate(triplebit_sparql_slow_completions_total[5m]))` to see slow completion
rates by cause. Compare against the corresponding total completion rate and
the stage histograms below.

### Native protocol-worker stages

Two additional Prometheus histograms use only the fixed `operation` values
`read` and `update`:

- `triplebit_protocol_worker_queue_seconds`: from engine submission until
  dispatch starts the worker call, including any wait for the service writer
  lock. This does not cover connection admission or time reading the body.
- `triplebit_protocol_worker_duration_seconds`: from dispatch until the worker
  call finishes, including process setup, native processing, and copying its
  result to the server buffer. HTTP formatting and sending the response are
  outside this stage.

Both count finished calls to the persistent native protocol worker, including
worker errors. Rejections and cancellations before worker dispatch, metrics
scrapes, and one-shot or graph-scoped subprocesses do not contribute. Graph
Store mutations use one call to the persistent protocol worker after RDF
normalization and are included. No request IDs, graph names, query text or credential
names are labels. Metrics access and the loopback listener are unchanged.
Use, for example, `histogram_quantile(0.95, sum by (le, operation)
(rate(triplebit_protocol_worker_queue_seconds_bucket[5m])))` for p95 queue
time by operation. Compare it with the worker duration rather than subtracting
aggregate percentiles from the end-to-end latency.

`triplebit_protocol_worker_wal_overlap_duration_seconds` is a third histogram
of the same completed native calls, partitioned by `operation` and
`maintenance_overlap="true"|"false"`. The latter records whether the
automatic WAL maintenance attempt was active at native dispatch or began
before that worker call finished, even if it finished before the worker.
It excludes pre-dispatch queue time and observes only this service's own
automatic maintenance, not another process's manual checkpoint. The two
partition counts/sums per operation equal the original worker-duration
histogram's count/sum in a single scrape. This permits an operator to
compare observed worker durations with and without overlapping maintenance;
it does not establish that maintenance caused a latency difference.


### Experimental resident explorer metrics

The request series counts **admitted managed shortest-path** routing only.
SPARQL, neighbors, errors before admission and scrapes do not increment it.
A fallback label counts the decision to use disk, not the eventual disk HTTP
status. Lifecycle series reflect the supervisor, independently of traffic.

| Metric | Meaning |
| --- | --- |
| `triplebit_memory_explorer_state{state=…}` | One-hot observed supervisor state: `disabled`, `waiting`, `building`, `ready` or `backoff`. Readiness is observational; each request still verifies the version. |
| `triplebit_memory_explorer_index_budget_bytes` | Index-array cap per configured helper, not helper or process RSS. Zero when disabled. |
| `triplebit_memory_explorer_helpers{phase=…}` | Assigned active, building or retired helpers. Retired helpers can still serve already admitted reads until drained. |
| `triplebit_memory_explorer_builds_total{result=…}` | `ready`, typed `budget_rejected`, other `failed`, `timeout` or `superseded` builds since start. |
| `triplebit_memory_explorer_retirements_total{reason=…}` | An active helper removed from admission after `version_changed` or `helper_exited`. A version change wins if both observations coincide. Counts the admission change once, not the later process close or a failed builder. The retired gauge shows leases still draining. |
| `triplebit_memory_explorer_requests_total{result=…}` | `memory` hits or `disabled`, `request_ineligible`, `not_ready`, `helper_busy`, `helper_declined`, `helper_error` routes to disk. `helper_timeout` still returns the existing deadline error, without disk retry. |

Only fixed state, result, phase and reason labels are used. No graph names, predicates, file
paths or version tokens are attached. For example, a rising `budget_rejected`
counter plus zero active helpers indicates that the configured index did not
fit; do not confuse a `not_ready` fallback by itself with a budget rejection.

The baseline service test sorts 20,000 results under a 1 MiB budget, checks positive
spill and workspace measurements, induces a syntax error, then compares the
physical WAL gauges before and after checkpoint.

### Read-only evidence retrieval

Evidence retrieval is disabled unless a managed endpoint opts in:

```sh
PYTHONPATH=python python3 -m triplebit_http.server data --binary build/triplebit --dataset \
  --evidence-index urn:docs labels.tbtext vectors.tbvec \
  --evidence-filter urn:docs published eligible.rq
```

Repeat registration for each allowed graph. Use `-` as the
configuration's graph for the default graph. Sidecar paths and optional
filter files are chosen by the operator at startup. Each registered
filter must be a trusted, read-only SELECT that projects `?resource`;
it runs in its own graph before either ranking window. No path, raw
SPARQL or template text may be submitted on the evidence endpoint.

Send UTF-8 JSON to `POST /v1/retrieve`. The required `graph` is the
absolute IRI without angle brackets, or JSON `null` for the default
graph. Use `text`, `vector` (an array of finite numbers), or both. No
matching evidence returns an empty `hits` array. Optional fields are
`filter` (registered alias), `expand` (one predicate IRI), `limit`
(0–32), `candidates` (0–128), `vector_budget` (0–100,000), `edges`
(0–16) and `depth` (0–2). Zero vector budget is exact. The default
limit is 10 and candidate window 32. Unknown or duplicate fields fail.

```sh
curl -sS -H 'Content-Type: application/json' \
  -d '{"graph":"urn:docs","text":"pump bearing","filter":"published","limit":5}' \
  http://127.0.0.1:7878/v1/retrieve
```

Success returns the captured `version`, RDF `graph` term or null,
and ranked `hits` (including original RDF, bounded path witnesses and
[structured provenance](retrieval.md#versioned-evidence-retrieval-local-c-and-cli)).
For example, `source.state` is `missing` rather than substituting a
citation when none is stored. A stale pair returns 409 `stale_evidence`;
rebuild or refresh both indexes from the same committed dataset before
retrying. Unregistered graphs return 404 `evidence_graph` and
unregistered filter aliases return 400 `evidence_filter`.

The route has a 128 KiB request cap and a 1 MiB response cap
(enforced while draining child output), uses the existing reader
admission, and applies `--timeout-ms` to body reading, queueing, and
the engine child. A valid `X-TripleBit-Query-ID` header enables listing
and cancellation through `/v1/queries`. Unregistered, duplicate, busy,
timeout and oversized cases never execute a write. The endpoint is
loopback-only and answers with `Cache-Control: no-store`. Evidence
uses a fresh process per request; the general query workspace budget
does not bound decoded memory for its managed sidecars.

On the same 100K × 768 S4 fixture, the one strict judged topic selected
38 eligible resources. Six serial non-warm-up loopback requests per
mode returned 10 eligible hits with the expected lexical/vector/hybrid
judgment counts (7/13, 5/13, and 7/13). Exact vector and hybrid returned
the same raw resources as the managed ranking benchmark. Median waits
were 1.52, 1.48, and 1.48 seconds; the respective observed maxima were
1.69, 1.74, and 1.80 seconds. This includes reopening both sidecars per
request, not just ranking. Six samples from one topic are not a
service-wide tail guarantee. The corpus contains no citation metadata,
so sources are correctly reported as missing; the HTTP fixture checks
known revisions and spans separately.
[Raw HTTP observations](benchmarks/s4/evidence-http-100k.json) ·
[Runner](../tests/evidence_http_bench.py) (use from the prepared
S4 `local-bench` directory with the source checkout as its argument).

#### Retrieve with Python

```python
from triplebit_http import Client

client = Client("http://127.0.0.1:7878")
result = client.retrieve(graph="urn:docs", text="pump bearing",
                         filter_name="published", expand="urn:related",
                         depth=2, limit=5)
for hit in result.hits:
    source = hit.source
    if source.state == "complete":
        print(result.version, source.document, source.revision, source.quote)
    else:
        print(hit.resource, source.state, source.reason)
    for path in hit.paths:
        print(path.target, [(s.subject, s.predicate, s.object) for s in path.edges])
```

Pass `graph=None` explicitly for the configured default graph. Pass
`vector=[...]` for dense or hybrid retrieval. `EvidenceResult`,
`EvidenceHit`, `EvidenceSource`, `EvidencePath` and `EvidenceEdge`
are immutable, with tuples for ranked hits and ordered path edges.
The client checks the returned graph, path links and citation structure;
malformed responses raise `ServiceError` rather than returning no hits.
Known HTTP errors (including `stale_evidence` and `query_cancelled`)
surface unchanged. This uses the same optional `query_id` and
`Client.cancel()` facilities as regular read requests.

### Experimental write-result lookup

On a disposable loopback managed dataset, run the service with
`--dataset --allow-update --dataset-coordinate-writes --dataset-write-receipts`.
For a writable managed service with coordinated writes, an optional
yielding WAL-only controller keeps checking *per-graph* segment depth:

```sh
triplebit-serve data/managed --dataset --allow-update --dataset-disk-reads   --dataset-coordinate-writes --dataset-bounded-data-writes   --dataset-auto-wal-compact-segments 64 --dataset-auto-wal-compact-interval-ms 5000
```

It is disabled by default and requires a compatible native CLI supporting
`--wal-only --yield-to-writes --timeout-ms`. The threshold is 2 or more
segments; maintenance delay is 1,000–3,600,000 ms (5,000 default), and
`--dataset-auto-wal-compact-timeout-ms` sets a 1,000–60,000 ms budget
(30,000 default). One controller thread per enabled service waits an interval
between completed passes, invokes the existing version-safe native WAL-only
compaction with the configured memory budget, and yields to admitted writers.
By default a busy publication lock or writer-admission gate defers immediately.
Optional `--dataset-auto-wal-publication-retry-ms 1..1000` keeps the staged WAL
and tries both gates again within that budget (native `--publication-retry-ms`,
requires `--yield-to-writes --timeout-ms`). It releases both locks before
backoff, remains subject to the overall deadline and rechecks the captured
chain before publication; a prolonged writer can still defer a pass.
For catalogs with many eligible graphs, optional `--dataset-auto-wal-max-graphs-per-pass 1..32`
(native `--max-graphs-per-pass`) selects the deepest WAL chains first, with
canonical graph-name tie-breaking. Each pass preserves the usual aggregate
WAL byte cap and all unselected graphs. Without the option, exceeding the
32-graph limit still refuses the whole pass; a capped pass is not an
assertion that every eligible graph has been compacted.
Optional `--dataset-auto-wal-allow-budget-skip` requires the graph cap
(native `--allow-budget-skip`). A selected chain that exhausts the remaining
1 MiB net WAL output budget is left unchanged; only its tentative quota use
is discarded. Later selected chains may fit. Other errors still refuse the
pass. A receipt adds `budget_skipped_graphs`; when no chain fits, status is
`budget_blocked` and HEAD is unchanged. Otherwise a successful partial
pass reports both compacted and skipped counts. The controller reports
`triplebit_managed_wal_maintenance_graphs_budget_skipped_total` and the
`budget_blocked` outcome separately from contention. Counts describe
attempts, not unique graphs. A persistently oversized graph still requires
operator review; this does not silently run a full checkpoint or guarantee
fair progress outside the selected graph window.
Optional `--dataset-auto-wal-rotate-graphs` requires the graph cap and
changes selection to a rotating canonical graph window (native
`--graph-window-offset N`). Each completed pass advances its ordinal
past the last examined eligible chain, even when a byte-budget skip
blocks all selected chains. A receipt includes `next_graph_offset`.
The in-memory controller cursor starts at zero, survives successful
passes, and does not advance on errors or publication deferral. For a
stable catalog this lets eligible colder graphs be visited even while
hotter chains refill. Catalog additions/removals can shift ordinals, and
a restart resets the cursor; it is not a data cursor or a persisted
fairness guarantee. Deepest-first remains the default.
Failure or timeout is recorded and the next
pass uses the normal interval, never a catch-up burst. A timeout can have an
unknown publication outcome; the idempotent next pass checks the current
catalog, not an obsolete plan. Shutdown stops scheduling and joins the
bounded native command. Graph-scoped credentials, uncoordinated writes and
read-only mode cannot enable this operator feature; the experimental resident explorer
is excluded to avoid unqualified resident index rebuild churn. No new HTTP mutation route
is exposed. Compaction preserves existing RDF and receipt bindings, does not
perform vacuum or delete old files, and does not guarantee a latency or WAL
ceiling under continuous writer pressure. Multiple enabled processes are
independent controllers coordinated only by native locks; prefer one owner.

`/v1/metrics` reports `triplebit_managed_wal_maintenance_enabled`,
`triplebit_managed_wal_maintenance_runs_total{result="compacted"|"skipped"|"deferred"|"failed"|"timeout"}`,
and `triplebit_managed_wal_maintenance_graphs_compacted_total`. Counts are
observed outcomes, not inferred writes; `timeout` is the subprocess watchdog,
while a nonzero native failure is classified as `failed`.
`triplebit_managed_wal_maintenance_active` is one only during the controller's
current native attempt. `triplebit_managed_wal_maintenance_duration_seconds`
is a histogram of elapsed time for all completed attempts, including
deferred, skipped, failed and timed out runs, measured from invocation
start to classification. Its count equals the sum of the five outcome
counters in a single scrape; times do not include the waiting interval
between attempts. Disabled controllers have zero count, sum and active
gauge. Use these metrics with the native-worker overlap partition above
and queue/request timing to diagnose concurrency and maintenance costs.
No raw query, graph paths or catalog tokens are exposed by these metrics.

Add `--dataset-bounded-data-writes` to prefer the per-graph disk path for
eligible ground DATA batches. A request that needs ordinary SPARQL evaluation
still uses the ordinary path; write changes and the receipt are committed
together on either path.

On the database host, `triplebit dataset-write-receipts <dataset-dir>` reports
`version`, `used`, `limit`, and `remaining` from one committed catalog. It is a
read-only check and works without a running service. The counts describe stored
receipts, not whether any service is configured to accept new ones. A first-time
recorded no-op consumes one slot; replaying the same request does not.

### Read-only receipt integrity preflight

With the existing Linux-only operator verification option
`--dataset-verify-address-space-mib N` enabled on an authenticated managed
service, an operator can issue:

```text
GET /v1/maintenance/receipt-preflight?version=<exact-catalog-version>
```

This checks receipt rows and referenced active/cold receipt files at the
specified reader-pinned catalog. It returns `receipt_usage` (version,
used, limit, remaining), `verified_pages` (active page references),
`verified_inline`, `permanent_reader_lock`, and
`rotation_authorized: false`. It neither verifies graph payloads nor
creates an archive, changes receipt limits, or authorizes retirement.
The response is bounded to 8 KiB and has `Cache-Control: no-store`.
It shares the existing verification/graph-info inspection slot, process
address-space ceiling and request time limit. An operator may provide
`X-TripleBit-Query-ID` for cancellable inspection; stale versions, busy,
timeouts, memory refusal, cancellation and corruption are errors, never
a successful partial receipt. The route is disabled unless the verification
option is configured and does not grant ordinary write/read or
receipt-monitor credentials additional access.

The Python SDK supplies `Client.receipt_preflight(version=..., query_id=...)`
with a typed `ReceiptPreflight`. Java `TripleBitClient.receiptPreflight(version, queryId)`
and Node.js `TripleBitOperator.receiptPreflight({version, queryId})` expose the
same exact counters and always-false rotation authorization. The native equivalent accepts
`--timeout-ms N` and `--address-space-mib N`:

```sh
triplebit dataset-write-receipt-preflight data/managed --expect-version "$version" --timeout-ms 5000 --address-space-mib 256
```

### Verified active and cold receipt segment status

The same bounded operator verification profile exposes a separate bodyless
`GET /v1/maintenance/receipt-segment-status?version=<exact-catalog-version>`.
It verifies the referenced active and archived receipts, rejects duplicate
IDs across segments, and returns the existing CLI status shape: `receipt_usage`,
`segment_ids` (at most 64 immutable SHA-256 IDs), and `cold_usage`
(`segments_used`, `segments_limit`, `segments_remaining`,
`archived_receipts`, `entries_per_segment_limit`).
No receipt IDs, request bodies, digests of requests, graph data, file paths,
or rotation authorization are returned. Full receipt verification costs more
than the cheap aggregate usage probe; do not use it as a frequent scrape.

```python
status = client.receipt_segment_status(version=reviewed_version, query_id="receipt-status")
print(status.archived_receipts, status.segments_remaining)
```

The frozen Python result uses exact counts. Java
`TripleBitClient.receiptSegmentStatus(version, queryId)` and Node.js
`TripleBitOperator.receiptSegmentStatus({version, queryId})` expose the
same typed, immutable counters and segment IDs. Stale versions, corruption,
time/memory limits, cancellation and contention fail explicitly. The route
shares the verification inspection slot and is disabled without the bounded
Linux verification profile. It is no-store and operator-only; it never
performs maintenance. Native status retains its unpinned legacy invocation,
and additionally supports an exact pin and optional limits:

```sh
triplebit dataset-write-receipt-segment-status data/managed --expect-version "$version" --timeout-ms 5000 --address-space-mib 256
```

For a single caller-owned ID, run
`triplebit dataset-write-receipt <dataset-dir> <request-id>` on the database host,
including when the service is stopped. It prints JSON with status `committed`
and the same receipt fields as HTTP, or status `not_observed` and the requested
ID. Both completed lookups exit successfully; scripts must inspect `status`.
A miss is not proof of failure and is not permission to submit with a new ID.

An authenticated service using this profile also accepts a bodyless
`GET /v1/write-receipts` (no trailing slash or selectors). It requires a
full-dataset write credential or a named version-2 `receipt_monitor` credential.
It returns the same four aggregate fields as the
local capacity command, with `Cache-Control: no-store`. It does not expose IDs
or digests, and is not enabled in the unauthenticated profile or included in the
public liveness response. A monitor credential cannot read graph data, look up
individual IDs, access operator endpoints, or submit writes. Use a distinct
credential; the policy rejects reuse of the same verifier under another role.

For reconciliation, a recorded-write-enabled authenticated managed service
also exposes `GET /v1/maintenance/active-receipts?limit=50`, with an
**operator** credential only. The bodyless response contains the same
`scope`, `receipt_usage`, `receipts` and `next_after` fields as
`dataset-write-receipt-list`; it returns no request body or digest.
The limit is 1–100, and an exclusive 32-hex `after` cursor requires the
original catalog `version`. A stale catalog responds 409 `stale_dataset`;
the client must restart explicitly. Responses and errors use no-store.
Only the live active ledger is enumerated, not cold archived receipts;
a read/write/receipt-monitor or graph-restricted credential cannot use it.
The route is unavailable on anonymous, fixed-catalog or disabled receipt
services. Admission, timeout and bounded result handling are unchanged.

Python's `Client.active_receipts(limit=50)` returns an `ActiveReceiptPage`
with typed `WriteReceiptUsage` and `WriteReceipt` records. Continue via
`client.active_receipts(limit=50, after=page.next_after,
version=page.usage.version)` only while the cursor is not None.

The profile is opt-in, incompatible with bounded DATA writes, graph-scoped
credentials and fixed catalog serving. When using auth configuration, recorded writes and individual receipt lookups
require full-dataset write capability.

- Send a direct `POST /v1/sparql` with `Content-Type: application/sparql-update`
  and an `X-TripleBit-Write-ID` header holding 32 lowercase hex characters.
  Generate a fresh random ID per logical write. Form updates and protocol
  dataset selectors are not accepted with an ID. The server hashes the update
  bytes (including its configured base, when present) and never takes a digest
  from the caller. Success and a matching replay both return 204. Keep the
  exact request bytes: even different whitespace binds a different digest.
- `GET /v1/write-receipts/<id>` returns 200 with the original
  `previous_version`, `committed_version`, `inserted` and `deleted` if
  observed. A 404 `receipt_not_observed` only means none was observed in
  that catalog. A request might still be queued or in flight; do not automatically
  retry based on a miss, timeout, or dropped response. Outcomes are not cached.
- A changed request under an existing ID returns 409
  `write_request_mismatch`. At or above the dataset's configured limit,
  a fresh ID returns 507 `write_receipt_capacity` without changing the
  catalog. After the authoritative replay and fence checks, a full pinned
  catalog refuses a fresh recorded request before SPARQL parsing or graph
  replay. The publication lock still rechecks capacity. The default is
  1,024; 4,096 is an explicit operator choice. Existing receipts still work.
  There is no automatic expiry or eviction.
  This prototype is not sized for sustained recorded writes.
- An optional `--recorded-min-free-bytes N` (positive bytes, requires
  `--dataset-write-receipts`) refuses **fresh recorded** updates below
  the service-account available bytes on the managed database filesystem.
  It runs natively after the authoritative replay lookup and original
  version/fence checks, before SPARQL application. An exact replay of
  an already committed ID still returns 204 even below the reserve.
  HTTP 507 `storage_reserve` or HTTP 503 `storage_probe_unavailable`
  include `"write_outcome":"not_committed"` for that attempt only.
  They are distinct from errors during publication. The service can
  start below the reserve to allow recovery and read-only work; an
  older native worker which cannot enforce the option is rejected at startup.
  The option does not protect unrecorded updates, Graph Store writes,
  maintenance, or other filesystem locations. A capacity check is
  not a reservation; actual ENOSPC can still occur during execution.
- HTTP 507 `storage_full` means the native worker encountered the
  operating-system ENOSPC error. Unlike `write_receipt_capacity`, it does
  not prove that a write failed before publication. A write response
  includes `"write_outcome": "unknown"`; inspect the original write ID and
  receipt before choosing how to recover. Do not automatically replay a
  generated-graph POST, for which no write receipt exists. Free storage
  space before resuming normal writes. This is distinct from an arbitrary
  error message mentioning disk space.
- A managed update rejected by a native pre-publication conflict returns 409
  `conflict` with optional `"write_outcome": "not_committed"`. This applies
  to that attempt only, not to other attempts under the same ID. It does
  not imply that re-evaluating an update against a newer catalog is appropriate.
  If the caller explicitly retries a recorded write, reuse the original ID and
  exact request bytes. A 409 without the field is not this confirmation.

Recorded commits opt into a catalog format older tools cannot read. Use the
matching tool version for maintenance/backup/restore; ordinary unrecorded
datasets keep the existing format. Restored receipts report their original
version strings, not the current restored catalog version.

Python callers can retain an ID before dispatch and recover a result without
constructing the wire request:

```python
from uuid import uuid4
from triplebit_http import Client, WriteOutcomeUnknown

client = Client("http://127.0.0.1:7878")
request_id = uuid4().hex  # Store with the operation before calling.
try:
    client.update_recorded("INSERT DATA { <urn:s> <urn:p> <urn:o> }",
                           request_id=request_id)
except WriteOutcomeUnknown as exc:
    request_id = exc.request_id  # Keep for outcome lookup, not automatic replay.

receipt = client.write_receipt(request_id)
if receipt is not None:
    print(receipt.committed_version, receipt.inserted)
# None means no receipt was observed, not that the operation failed.
```

Both methods use an explicit numeric loopback origin and refuse redirects.
`update_recorded` makes only one POST attempt. A typed pre-admission refusal,
changed body under the same ID, or a full receipt store remains a `ServiceError`;
an ambiguous outcome preserves the original ID in `WriteOutcomeUnknown`.
For a confirmed pre-publication 409, Python raises `RecordedWriteConflict`
(a `ServiceError` with the same status and code) carrying the original ID.
The Java SDK exposes the same distinction as
`RecordedWriteConflictException` (a `ServiceException` with the same status
and code, carrying the original ID). Neither SDK retries. Missing
confirmation leaves the original error classification unchanged.

### Optional recorded writes fenced to the original catalog

With receipts enabled, POST a direct `application/sparql-update` body to
`/v1/recorded-sparql` with `X-TripleBit-Write-ID` and exactly one
`X-TripleBit-Write-Expect-Version` header. Use the version from
`GET /v1/write-receipts` and persist it alongside the request ID and exact
update **before** sending the first attempt. The Python equivalent is
`client.update_recorded_at(sparql, request_id=request_id, expected_version=version)`.
This endpoint never falls back to the legacy SPARQL route, including when the
server predates this route. It uses the same authorization as recorded writes. When bounded DATA writes are enabled, eligible
updates can use the bounded worker after the same catalog and replay checks;
other updates continue through ordinary SPARQL.

A matching saved receipt is returned as HTTP 204 without writing again, even
after the version changes. An ID already used for different content is rejected.
If no receipt is found and the exact version is no longer current, the service
returns HTTP 409 `stale_write_catalog` with `write_outcome: not_committed`.
That describes **this attempt**, not what happened before a backup was restored.
Do not refresh the version after an uncertain outcome or fall back to an
unfenced write. Even unrelated commits can make the original version stale.
This check does not reclaim receipt slots, change backup format, or alter
the legacy route's behavior for its existing callers.

To monitor capacity from Python, use the same local endpoint with a named
`receipt_monitor` credential rather than sharing a write credential:

```python
from os import environ
from triplebit_http import Client

monitor = Client("http://127.0.0.1:7878", token=environ["TRIPLEBIT_RECEIPT_MONITOR_TOKEN"])
usage = monitor.write_receipt_usage()
print(usage.version, usage.used, usage.limit, usage.remaining)
```

This is a read-only snapshot; remaining slots are not reserved. Usage can
exceed the admission limit after a quota reset or large restore. In that case
`remaining` is zero, and existing receipts are retained. Treat authorization
or endpoint errors as monitoring failures, not as an empty receipt store.

#### Experimental verified constant named graph replay reuse

Add `--dataset-reuse-named-reads` to
`--dataset --dataset-disk-reads --dataset-scope-named-reads` to retain a
verified view for eligible queries selecting **one** constant named graph
and no default triples. Multi-graph joins, protocol selectors, graph
variables, writes and ineligible queries keep their existing path. The
flag is off by default and uses the same bounded replay-cache machinery
as the default graph profile below. If both switches are enabled, a worker
retains at most one graph; switching graph names cannot reuse another
graph's data. Missing names yield empty query scope. A pinned read still
checks the whole catalog version. All base and WAL byte checks, immutable
prior view protection, cancellation and missing/corrupt component
refusals remain in force. No change to graph credentials or durability
is made. After a commit to another graph, an unchanged named graph can
reuse its already validated view only if its exact entry, base, layout,
and all WAL content fingerprints still match. A fresh catalog pin returns
the new version; a caller requesting the old version still fails. The
default cache keeps its original whole-version hit rule.

#### Experimental verified default graph replay reuse

Add `--dataset-reuse-default-reads` to the existing
`--dataset --dataset-disk-reads --dataset-scope-default-reads` profile
to let each native worker retain at most one already-verified default
disk view. It is **off by default**, not a general managed graph cache.
The separate named-graph opt-in can use the same worker cache slot.
Only queries already eligible for scoped default SELECT/ASK can reuse
the view. Other queries, explicit graph selectors and writes clear the
worker cache and use their existing path. Graph-scoped credentials
remain incompatible with the default-scope profile. Fixed-catalog
mode still checks the expected whole-catalog token before reading.

Every eligible request acquires a **fresh** native catalog reader pin,
checks the committed version and the exact graph entry, validates
current base identity and disk layout CRC, and checks bounded raw-byte
cryptographic fingerprints and file identity/size/mtime/ctime for the
base and each WAL component. On a cache miss the checked native replay
uses pinned WAL descriptors, then rechecks the raw bytes and file
identities before retaining the view. A new catalog may extend an existing
view only when the default graph's base, identity, blank namespace and
verified WAL prefix are unchanged, the catalog adds a strict suffix, and
no prior Store handle shares that view. Only the suffix is replayed using
fresh pinned descriptors; all component bytes are still rechecked. A
failed or cancelled extension discards the partly replayed overlay.
Checkpoint, compaction, restoration or altered prefix uses full validation.
Missing, corrupt, or replaced
components cannot be silently hidden by the cache. A mismatch clears
the old view and uses checked native replay, or reports the normal
error if the component is invalid. The reader lock is released at the
end of acquisition; an old owned descriptor can remain open until
the next request or worker shutdown, but does not prevent catalog
publication or vacuum unlink.

This initial slice declines graph workspaces below 1 MiB, zero WAL,
more than 64 segments, more than 16 MiB raw WAL, base files over 64 MiB,
excessive component metadata, and graphs with statistics sidecars.
The normal read path handles those cases. Fingerprinting uses fixed
8 KiB chunks and bounded metadata; it can add work to a small-WAL
read; pure-append reuse does not eliminate hashing of previous components. The maintained
graph retains the existing per-graph workspace, with small fixed
per-worker fingerprinting scratch and one cache entry in addition.
