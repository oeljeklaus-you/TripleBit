# TripleBit Node.js reader and graph writer (source preview)

This is a dependency-free ESM client for Node.js 24. Import it from this
source checkout; it is not published to npm or included in the
separate native/Python release assets.

Start the trusted-local TripleBit service in its default, read-only mode:

```sh
triplebit-serve managed-catalog --dataset --binary /path/to/bin/triplebit
```

From a module in the repository root:

```js
import {TripleBitReader} from './sdk/javascript/client.mjs';

const db = new TripleBitReader({port: 7878});
console.log(await db.ask('ASK { ?s ?p ?o }'));
const {variables, bindings} = await db.select('SELECT ?s ?label WHERE { ?s <urn:label> ?label }');
console.log(variables, bindings);
```

Each bound term carries its RDF `type`, lexical `value`, and optional
`xml:lang` or `datatype`. Unbound variables are absent from the binding.
The reader only connects to `127.0.0.1` and does not follow redirects or
use process-wide proxies. Requests and responses have 64 KiB and 1 MiB
caps, respectively; use `timeoutMs` to set the total deadline. A server
response rejected by the reader raises `TripleBitReadError` with a code and,
when available, the HTTP status.

## Verified bulk SELECT TSV

An authenticated managed-disk service may explicitly enable the separate
`--dataset-bulk-export-mib` profile (1–64 MiB). A broad read or operator
credential, an exact catalog version and one physical graph are required.
This does not widen ordinary query or Graph Store responses, the anonymous
reader or fixed-graph credential permissions.

```js
import {TripleBitAuthenticatedReader} from './sdk/javascript/client.mjs';
const reader = new TripleBitAuthenticatedReader({port: 7878, token: readToken});
const version = (await reader.listGraphs({limit: 1})).version;
const result = await reader.exportNamedQueryTsv(
  'urn:report', 'SELECT ?s ?p ?o WHERE { ?s ?p ?o }',
  {version, queryId: 'report-1'}
);
try {
  for await (const bytes of result.openStream()) {
    await consume(bytes); // application-provided consumer, exact UTF-8 RDF TSV
  }
} finally {
  await result.close();
}
```

Use `exportDefaultQueryTsv(query, {version, queryId})` to query the
physical default graph. Named selectors are exact raw absolute IRIs,
encoded once. The optional `signal` is an AbortSignal for local
cancellation before a result is exposed; query ID supports the server's
existing operator cancellation. SELECT only, with one graph as default;
server rejects dataset/GRAPH clauses, ASK, writes and remote SERVICE.
No retries, redirects or version refreshes.

Both plain local HTTP and explicitly verified local TLS (numeric
127.0.0.1 certificate identity, normal trust or explicit CA PEM) use a
dedicated one-shot framing path. The service closes each request; require
complete 1.0/1.1 HTTP framing and EOF within the original absolute client
deadline. Reject more bytes than the declared frame, transfer/content
encoding, ambiguous headers, unexpected API/dataset version, media,
invalid UTF-8/TSV record framing, missing or mismatched SHA-256, and
oversize responses. The SDK does not interpret RDF cells or normalize
lexical values. Digest verifies consistency of the received bytes, not
independent server authenticity.

The result is only exposed after complete verification. The SDK writes
bounded chunks to a generated POSIX owner-only directory (0700) and file
(0600), verifies ownership and permissions before writing, and does not
accept or expose a temporary path. Unsupported private permissions fail
closed. Read through one async iterable; use `close()` to release its
file handle and remove the spool (also after partial consumption).
Close is idempotent; retry it explicitly if cleanup fails. Cancellation,
timeout and failed verification remove private incomplete bytes before
rejecting, subject to filesystem operations returning; abrupt process
termination may leave a private orphan, and no global cleanup scan runs.
The deadline includes transfer and local verification, checked across
bounded chunks. After result exposure, consumption is the caller's own
operation, not an active server query.
See the [exact local qualification](../../docs/benchmarks/p1-node-bulk-export-qualification.md)
for the managed 37,008,007-byte export and the full Node/TypeScript gates.

**中文说明：** Node.js SDK 的批量 TSV 导出需明确选择默认图或单个命名图，
提供精确目录版本和授权 token。数据逐块保存到当前用户独占的临时文件，
完整校验版本、长度、SHA-256 和编码后才返回，不改变普通查询限制、不自动重试。
应用通过一次性异步迭代读取原始 RDF TSV 字节，并在 finally 中调用 close 清理。

## Materialize or describe a graph with a read query

```js
const rdf = await db.graph(
  'CONSTRUCT { ?part <urn:supplier> ?factory } WHERE { ?part <urn:madeBy> ?factory }',
  {defaultGraphUris: ['urn:orders']},
  {queryId: 'supplier-view'}
);
console.log(rdf);
const description = await db.graph('DESCRIBE <urn:part>');
```

`graph(sparql, dataset?, options?)` reads the query-produced N-Triples
document, rather than copying an entire stored graph. The optional protocol
dataset and query ID are the same as in SELECT and ASK; the selected graph
IRIs are local names, not URLs to fetch. An operator may cancel an active
identified graph read. Empty graph results are empty strings. A mismatch
such as ASK passed to `graph()` is a typed `not_acceptable` response, not
a fabricated RDF result. The normal 64 KiB query and 1 MiB response caps
apply; malformed framing, UTF-8 and redirects are rejected, and environment
proxies are bypassed. Uses
one read-only SPARQL POST; no write or graph-copy side effect occurs.

## Create a new managed named graph

The separate `TripleBitGraphWriter` supports the non-idempotent
Graph Store operation. The two reader classes are still read-only.
Start a writable managed service with `--allow-update`; if an API
authorization config is enabled, supply its broad write credential to the
writer. A graph-scoped credential may not create arbitrary graphs.

```js
import {TripleBitGraphWriter, TripleBitReader, GraphCreationOutcomeUnknown}
  from './sdk/javascript/client.mjs';

const writer = new TripleBitGraphWriter({port: 7878});
const reader = new TripleBitReader({port: 7878});
try {
  const iri = await writer.createGraph('<urn:s> <urn:p> "hello" .');
  console.log(iri, await reader.getGraph(iri)); // uncredentialed local service
} catch (error) {
  if (error instanceof GraphCreationOutcomeUnknown) {
    // The first write may already be committed. Inspect the catalog;
    // do not automatically repeat the POST.
  }
  throw error;
}
```

Accepts a well-formed Unicode string or UTF-8 `Uint8Array` of at most
1 MiB (an empty N-Triples document registers an empty graph). The optional
`contentType` is exactly one of `application/n-triples` (default),
`text/turtle`, `application/rdf+xml`, or `application/ld+json`.
The latter three require the server's RDF extra. Multipart uploads remain
available via raw HTTP. The writer connects only to a numeric loopback port,
submits exactly one POST to `/v1/data`, and never follows a redirect, uses
an environment proxy, reuses a socket, or retries the POST. It returns an
IRI only after validating the API version, 201 status, complete zero-byte
response and exactly one canonical UUIDv4 URN Location. The IRI is a
database graph name, not a URL for network access.

Verified pre-publication rejections (such as an acknowledged name
collision, read-only service or invalid RDF) raise `TripleBitWriteError`
with `writeOutcome: "not_committed"`. A missing, malformed or otherwise
unconfirmed acknowledgment raises `GraphCreationOutcomeUnknown` with
`writeOutcome: "unknown"`; the service may already have committed a graph.
A 201 without a usable Location retains status 201 on the error: there
was a success indication but no usable identifier, not a confirmed
rejection. The cause code is diagnostic, not a receipt. Neither the peer's
error message nor its response headers are exposed. There is no idempotency key.
For verified numeric-loopback HTTPS, construct the same writer with
`{port: 7878, token: writeToken, tls: true, ca: caPem}`. The credential
is required; omit `ca` to use runtime default trust. The same one-shot
transport verifies certificate trust and the exact IP SAN, with no proxy,
redirect, retry or HTTP fallback. HTTPS does not expand the write role
or provide an idempotency key. Reconcile the catalog after an unknown
acknowledgement before any independent future creation.

**中文说明：** Node.js 新建图支持显式本地 HTTPS，必须提供写入凭证，验证证书及
IP SAN；不重试、不降级、不扩大权限。如果确认响应丢失，请先核对图目录，
不要自动重复新建。

The SDK remains a source preview, not an npm release.

## Append to a credential-selected graph

Use a dedicated version-5 fixed-graph write token; the server chooses its graph.
This separate writer exposes neither generic updates nor reads.

```js
import {TripleBitBoundGraphWriter, GraphAppendOutcomeUnknown} from './sdk/javascript/client.mjs';
const appender = new TripleBitBoundGraphWriter({port: 7878, token: appendToken});
try {
  const inserted = await appender.appendBoundGraph('<urn:s> <urn:p> "ready" .');
  console.log(inserted); // bigint; duplicate statements insert zero
} catch (error) {
  if (error instanceof GraphAppendOutcomeUnknown) {
    // Verify the bound graph with an operator before any manual retry.
  }
  throw error;
}
```

Accepts a UTF-8 string or byte array of at most 64 KiB, containing ground
N-Triples. It sends one POST to `/v1/append-graph` without redirects, proxies
or retry. The insertion count is an exact unsigned 64-bit `bigint`, and
verified pre-commit rejections raise `GraphAppendRejected`; a lost or
malformed acknowledgment raises `GraphAppendOutcomeUnknown`. Neither error
exposes the peer's response message or the credential.

### Durable append with an original catalog version

For a server explicitly configured for **recorded-only bound graph append**
(`--dataset-recorded-append-address-space-mib`), persist the exact UTF-8
N-Triples bytes, a unique lowercase 32-hex request ID, and the operator-reviewed
catalog version before sending:

```js
import {TripleBitBoundGraphWriter, RecordedGraphAppendOutcomeUnknown} from './sdk/javascript/client.mjs';
const appender = new TripleBitBoundGraphWriter({port: 7878, token: appendToken});
const options = {requestId: persistedRequestId, expectedVersion: originalCatalogVersion};
try {
  const receipt = await appender.appendBoundGraphRecordedAt(persistedRdf, options);
  console.log(receipt.committedVersion, receipt.inserted); // inserted is bigint
} catch (error) {
  if (error instanceof RecordedGraphAppendOutcomeUnknown) {
    // Don't generate a new ID or version. Reconcile by explicitly submitting
    // only the exact original bytes, ID and version to this same bound scope.
  }
  throw error;
}
```

The recorded route is a separate single POST to `/v1/recorded-append-graph`.
It accepts 1–65536 UTF-8 bytes, returns the original durable write receipt on
an exact replay, and never falls back to the unrecorded endpoint. Counts and
receipt version/ID are verified strictly. A `RecordedGraphAppendRejected`
describes **this attempt**, not earlier attempts with a lost response; both
typed error classes retain the original request ID and expected version.
The fixed-graph credential cannot inspect global dataset receipts.

## Inspect estimated SPARQL query plans

```js
const plan = await db.explain('SELECT ?o WHERE { <urn:a> <urn:label> ?o }');
console.log(plan); // db is a TripleBitReader
```

The same `explain(sparql)` call works on `TripleBitOperator` for an
authenticated managed localhost service. A single POST to `/v1/explain`
returns a nonempty UTF-8 text plan; it accepts up to 1 MiB of query text and
returns at most 1 MiB. It never executes the query, redirects, retries or
falls back to another route. Plans are estimates from the committed view,
not runtime PROFILE metrics. Graph-bound or receipt-only clients do not
expose this method.

## Use from a TypeScript ESM project

Keep both `client.mjs` and `client.d.mts` together, and import `client.mjs`
from an ESM TypeScript file (for example, `.mts` with `module: "NodeNext"`).
The declarations come from this source checkout and add no runtime
dependencies. The compiler distinguishes an unbound variable from a bound
RDF term, keyword from ranked evidence, and a complete source from a source
without quote text:

```ts
import {TripleBitReader} from './sdk/javascript/client.mjs';

const db = new TripleBitReader();
const result = await db.retrieveKeyword({graph: 'urn:docs', text: 'bearing'});
for (const {source} of result.hits) {
  console.log(source.state === 'complete' ? source.quote : source.reason);
}
```

String formats, numeric ranges and vector dimensions are still checked at
runtime. From the repository root, use TypeScript 5.9.3 to compile the strict
fixture. It checks both valid inferences and calls that must be rejected:

```sh
tsc --noEmit --strict --exactOptionalPropertyTypes --noUncheckedIndexedAccess \
  --target ES2022 --module NodeNext tests/javascript_types.mts
```

## Select a managed read dataset

Pass a dataset as the second argument to `ask` or `select` on the
ordinary `TripleBitReader`:

```js
const dataset = {defaultGraphUris: ['urn:inventory'], namedGraphUris: ['urn:suppliers']};
const inventory = await db.select('SELECT ?s WHERE { ?s a <urn:Item> }', dataset);
const hasSuppliers = await db.ask('ASK { GRAPH <urn:suppliers> { ?s ?p ?o } }', dataset);
```

The server merges the `defaultGraphUris` sources into the default graph
and exposes only `namedGraphUris` as named graphs. It uses locally
registered RDF graph names, not resources to fetch, and the explicit
dataset replaces any `FROM` or `FROM NAMED` in the query. Supply up to
16 absolute IRI strings of at most 2,048 UTF-8 bytes each, without angle
brackets. Omit either array when it is unused. An explicit empty dataset
is rejected before a request; omit the second argument to retain the
ordinary dataset behavior. A named-only dataset has an empty default
graph. The client uses the existing form POST protocol and the same
query, response and timeout limits. This selects data, not permissions.
The credential-bound reader below rejects a supplied dataset.

## Read a managed graph directly

```js
const defaults = await db.getGraph();
const catalog = await db.getGraph('urn:catalog');
const page = await db.listGraphs();
const reviewed = await db.getGraph('urn:catalog', {version: page.version});
```

A pinned read fails on an outdated catalog or a response without exactly
one matching version header. It never retries against a different version.


This reads one locally registered graph over Graph Store and returns
N-Triples, with the same 1 MiB response cap and deadline as other Node
reads. Supply the raw graph IRI. Empty graphs return an empty string;
missing named graphs raise `TripleBitReadError` with status 404 and code
`graph_not_found`. The credential-bound SPARQL-only reader does not expose
Graph Store.

## List the managed graph catalog

`TripleBitReader.listGraphs()` lists registered graphs, including empty named
graphs, from one committed catalog version. The first entry is `null` for the
default graph. Other entries are raw graph IRIs: use them directly in
`defaultGraphUris` or `namedGraphUris`.

```js
const first = await db.listGraphs({limit: 20});
const second = first.nextCursor === null
  ? null : await db.listGraphs({limit: 20, cursor: first.nextCursor});
```

The default limit is 50 and the maximum is 100. Pass `nextCursor` unchanged;
it contains the version and offset together. A `TripleBitReadError` with
status 409 and code `stale_dataset` means the catalog changed. Discard any
accumulated pages and start again without a cursor. The reader never retries
against a different version. This is a read-only catalog listing, not an
integrity check, and its cursor does not pin a later SPARQL query.
Credential-bound `TripleBitGraphReader` does not expose this method.

## Explore a committed neighborhood

Use `TripleBitReader.neighborhood(node, options)` on a managed service.
The result retains original RDF terms, graph, direction and hop of each
first-discovery edge. This is a bounded traversal, not every edge between
the returned nodes.

```js
const view = await db.neighborhood('urn:start', {
  graph: 'urn:scene', predicates: ['urn:links'], direction: 'out',
  maxHops: 3, maxEdges: 200,
});
for (const {hop, graph, subject, predicate, object} of view.edges) {
  console.log(hop, graph, subject, predicate, object);
}
const unchangedView = await db.neighborhood(view.root, {
  graph: 'urn:scene', version: view.version, maxHops: 2,
});
```

Use an absolute IRI (bare or bracketed), or a returned blank node paired
with its original `version`. Default scope is the default graph; specify
one named `graph` or set `allGraphs: true`, never both. Supply up to eight
distinct predicate IRIs. The direction is `out`, `in` or `both`. The defaults
are 8 hops and 200 examined edges (maximum 64 and 1,000). Check
`examinedEdges` and `truncated` before treating a view as complete. Response
and timeout limits are unchanged. The reader checks scope, version and
witness continuity. On `409 stale_dataset`, discard the stale view and
start again from an IRI, not a blank label. The client does not retry or
follow redirects. The credential-bound `TripleBitGraphReader` cannot use
this endpoint.

## Find an unweighted shortest path

Use `TripleBitReader.shortestPath(source, target, options)` (or the broad
`TripleBitAuthenticatedReader` equivalent) with the
managed service's [shortest-path endpoint](../../docs/http.md#managed-graph-exploration).
It shares the neighborhood graph, direction, predicate, hop and work limits.

```js
const path = await db.shortestPath('urn:start', 'urn:target', {
  allGraphs: true, predicates: ['urn:links'], maxHops: 4,
});
if (path.status === 'found') {
  for (const {graph, subject, predicate, object, direction} of path.edges) {
    console.log(graph, subject, predicate, object, direction);
  }
}
```

Edges are ordered from source to target but retain their original
subject, object, graph and direction. An existing node can have a
zero-edge path to itself. `unreachable` is distinct from `hop_limit` and
`edge_limit`, which report incomplete searches with no path. The reader
checks the returned chain and scope; it does not independently search
the graph to prove optimality. Use the returned catalog version for a
later read with a blank endpoint, never reuse a blank label on another
version. The reader surfaces `409 stale_dataset` without retry, retains
the same loopback and response limits, and does not expose shortest paths
on credential-bound `TripleBitGraphReader`.

## Retrieve keyword evidence

Use `retrieveKeyword` on `TripleBitReader` with a managed service that has
[opted in to evidence retrieval](../../docs/http.md#read-only-evidence-retrieval)
for the requested graph. This method works with the v0.11.0 HTTP service;
the Node.js reader itself is source-only.

```js
const {graph, version, hits} = await db.retrieveKeyword({
  graph: 'urn:docs', text: 'pump bearing', filter: 'published', limit: 5,
});
for (const {resource, text, source} of hits) {
  console.log(resource, text.object, source.state === 'complete' ? source.quote : source.reason);
}
```

Supply an absolute graph IRI without brackets or explicitly pass `null` for
the default graph. The optional filter is a server-registered alias, not raw
SPARQL. Keyword text is limited to 8 KiB in UTF-8, and `limit` is 0–32 (default
10). The 1 MiB response cap and total timeout still apply. The result keeps the
catalog `version`, graph term, original RDF text witness and source state.
Complete sources include document, revision, representation and a half-open
Unicode code-point span. Incomplete sources do not invent a quote. A
`TripleBitReadError` with status `409` and code `stale_evidence` means the
operator must refresh the indexes before querying the new catalog. The
reader does not retry and does not forward remote error messages.

Evidence retrieval is localhost-only and uncredentialed. It is not available
through `TripleBitGraphReader` and does not add graph expansion or writes to
this Node.js preview.

### Vector and hybrid evidence

Use `retrieve` for vectors alone or combine them with keywords. It uses the
same opt-in endpoint and source checks as `retrieveKeyword`:

```js
const vector = [0.8, 0.6]; // Use the dimension and model of your indexed vectors.
const similar = await db.retrieve({graph: 'urn:docs', vector, limit: 5});
const hybrid = await db.retrieve({graph: 'urn:docs', text: 'pump bearing',
  vector, filter: 'published', candidates: 24, limit: 5});
```

Use a regular array of 1–4,096 finite float-range numbers, matching the
index's dimension; zero vectors and numbers that round to zero at float
precision are rejected. `candidates` is at least `limit` and at most 128
(default 32). Exact vector search is the default (`vectorBudget: 0`). A
positive budget up to 100,000 requests bounded search; it is not an exact
recall guarantee. The server applies any registered filter before ranking.
Results also contain `vectorRank`, `cosine` and the original `embedding` RDF
witness. A modality without a witness has rank 0 and a null witness (with
null cosine when no vector matched). `retrieveKeyword` retains its original
result shape. Neither method refreshes indexes or retries on stale evidence.

## Query an authenticated local database

For a version 1 or 2 credential file, use the separate read-only source
client. The server grants a broad `read` role access to its configured
database, not a graph-level security boundary. Prefer the dedicated graph
credentials below if a client must see only one named graph.

```js
import {TripleBitAuthenticatedReader} from './sdk/javascript/client.mjs';

const reader = new TripleBitAuthenticatedReader({
  port: 7878, token: process.env.TRIPLEBIT_READ_TOKEN
});
const rows = await reader.select('SELECT * WHERE { ?s ?p ?o }',
  {defaultGraphUris: ['urn:orders']}, {queryId: 'app-query-42'});
const exists = await reader.ask('ASK { ?s ?p ?o }');
const graph = await reader.graph('CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }');
const plan = await reader.explain('SELECT * WHERE { ?s ?p ?o }');
```

Only the fixed numeric-loopback SPARQL, EXPLAIN, graph catalog,
Graph Store read and traversal endpoints receive the bearer. Each call uses a bounded direct HTTP request with no proxy,
redirect or automatic retry. SELECT/ASK use strict JSON framing and
reject duplicate JSON fields; graph and plan results are UTF-8 text.
Queries are bounded to 64 KiB and responses to 1 MiB; EXPLAIN input
is bounded to 1 MiB. Read errors expose recognized status/code pairs,
not server error messages or credential values.

For the server's [opt-in local TLS profile](../../docs/http.md#optional-tls-for-the-authenticated-local-listener),
explicitly select HTTPS on this reader:

```js
import {readFileSync} from 'node:fs';

const secureReader = new TripleBitAuthenticatedReader({
  port: 7878, token: process.env.TRIPLEBIT_READ_TOKEN,
  tls: true, ca: readFileSync('trusted-ca.pem', 'utf8')
});
const exists = await secureReader.ask('ASK {}');
```

If `ca` is omitted, the Node runtime's default CA trust is used. TLS 1.2+
and IP identity verification for `127.0.0.1` are mandatory, even if
environment variables would otherwise disable certificate verification.
The private agent does not use environment proxies, follow redirects,
retry, or downgrade to plaintext. The optional `ca` is PEM text, not a
filename or URL, and is rejected unless `tls: true`. No insecure bypass
options or public host selection are offered. The recorded/guarded and
bound-append writers and fixed receipt readers also support this verified
mode, described below. Operator inspection/query control, dedicated graph
query/export and generated graph creation also support the verified profile.
The anonymous reader remains HTTP-only.

Read and pin a graph to a reviewed catalog version:

```js
const page = await reader.listGraphs({limit: 20});
const graphName = page.graphs.find(name => name !== null);
const snapshot = await reader.getGraph(graphName ?? null, {version: page.version});
const next = page.nextCursor ? await reader.listGraphs({cursor: page.nextCursor}) : null;
```

The catalog follows the same cursor contract as the anonymous reader.
A named IRI is an exact graph selector, not a remote URL to fetch.
The GET-only graph download returns exact N-Triples (including an empty
document) and verifies the response's dataset-version header when pinned.
A changed catalog returns `stale_dataset` (409); a missing graph returns
`graph_not_found` (404). It never retries without the supplied version.
Each successful document or catalog response is bounded to 1 MiB.

The authenticated reader also supports `neighborhood(node, options)` and
`shortestPath(source, target, options)` with the same bounded, versioned
witness contract as the anonymous reader. Both use fixed GET routes and
strict JSON validation. For example:

```js
const route = await reader.shortestPath('urn:start', 'urn:target', {
  graph: 'urn:orders', predicates: ['urn:links'], maxHops: 4, maxEdges: 200
});
const nearby = await reader.neighborhood('urn:start', {
  graph: 'urn:orders', version: route.version
});
```

No stale-version retry or wider graph selection occurs. Graph-bound
credentials still cannot access these broad read endpoints.

The explicit dataset and query ID options have the same semantics as on
`TripleBitReader`. They do not grant graph-level authorization, but a
protocol-selected dataset limits that particular query. The operator can
cancel an active identified read. No update, graph-store mutation,
arbitrary URL or operator controls are available through this class.
This source SDK does not replace the anonymous `TripleBitReader` or the
credential-bound graph query/export clients.

## Query one credential-bound graph

For a server configured with [version 4 query-only credentials](../../docs/http.md#graph-query-only-credentials),
use the separate reader below. Load the raw token from your application's
secret store; give the service only its digest in the credential file.

```js
import {TripleBitGraphReader} from './sdk/javascript/client.mjs';

const graph = new TripleBitGraphReader({port: 7878, token: process.env.TRIPLEBIT_GRAPH_TOKEN});
console.log(await graph.ask('ASK { ?s ?p ?o }'));
const tsv = await graph.selectTsv('SELECT ?s ?label WHERE { ?s <urn:label> ?label }');
```

The graph reader sends the bearer only on the fixed local query endpoint.
The server chooses the token's sole graph as the default graph; there is no
client-side graph selector. ASK returns a boolean. SELECT returns the exact
UTF-8 SPARQL TSV text (including its header, RDF lexical forms and empty
cells); it does not convert it to JSON. Both methods have the same caps and
deadline as the uncredentialed reader. The reader does not include raw
response bodies or credential values in errors.

For the verified local HTTPS profile, supply `tls: true` and optional CA PEM
text (certificate identity must be numeric 127.0.0.1). The v4 reader sends
the same single fixed `POST /v1/query-graph` with strict response framing,
no proxy, redirect, insecure verification override, or plaintext fallback.
The graph credential still authorizes only the bound ASK/SELECT scope.

```js
import {readFileSync} from 'node:fs';
const secureGraph = new TripleBitGraphReader({
  port: 7878, token: process.env.TRIPLEBIT_GRAPH_TOKEN,
  tls: true, ca: readFileSync('trusted-ca.pem', 'utf8')
});
console.log(await secureGraph.ask('ASK { ?s ?p ?o }'));
```

### Export the credential-selected graph as Turtle

A dedicated version-3 **graph export** credential is distinct from a
version-4 graph query credential. The server chooses its sole named graph:

```js
import {TripleBitGraphExporter} from './sdk/javascript/client.mjs';
const exporter = new TripleBitGraphExporter({port: 7878, token: exportToken});
const turtle = await exporter.exportBoundGraph();
```

The SDK sends one authenticated GET to the fixed loopback route
`/v1/export-graph`. It returns the exact UTF-8 Turtle document, including an
empty string for an empty graph, within the service's 1 MiB limit. It rejects
redirects, ambiguous or truncated response framing and malformed UTF-8;
authorization, unavailable graph, size and timeout failures have typed
`TripleBitReadError` codes. The peer's raw error message is not exposed.
No graph selectors, general reads or writes are available through this class.

For verified local HTTPS, use the same dedicated exporter with explicit
`tls: true` and optional CA PEM text:

```js
import {readFileSync} from 'node:fs';
const secureExporter = new TripleBitGraphExporter({
  port: 7878, token: exportToken, tls: true,
  ca: readFileSync('trusted-ca.pem', 'utf8')
});
const secureTurtle = await secureExporter.exportBoundGraph();
```

The certificate must identify 127.0.0.1. The fixed GET retains the exact
Turtle document, including empty output, with a 1 MiB response bound.
The reader verifies TLS and response framing, does not follow redirects,
use proxies, retry or fall back to plaintext, and exposes no graph selector
or query/write method.

This graph-bound reader has no updates or general roles; the source preview has no browser/WASM client,
npm package, or remote deployment support. The regular `TripleBitReader`
does not send credentials.

Run the actual managed dataset smoke from the repository root:

```sh
make -j4 all
PYTHONPATH=python python3 tests/javascript_sdk.py build/triplebit
```


### Read committed WAL inventory with an operator credential

```js
import {TripleBitOperator} from './sdk/javascript/client.mjs';
const operator = new TripleBitOperator({port: 7878, token: operatorToken});
const page = await operator.walInventory({limit: 50});
for (const entry of page.graphs) {
  console.log(entry.graph, entry.walSegments.toString(), entry.walLogicalBytes.toString());
}
```

This separate numeric-loopback client accepts only the operator routes; it
does not add credentials or arbitrary writes to the anonymous reader. It
reports committed segment counts and logical file bytes as exact `bigint`
values (not disk allocation or integrity checks). Null graph denotes the
default graph. Continue with `page.nextCursor`; on `stale_dataset` (409)
discard prior pages. Redirects are not followed and the operation does
not execute maintenance.

Use the same operator to preview a checkpoint (no execution):

```js
const preview = await operator.checkpointPlan({mode: 'wal', minWalSegments: 64,
  version: page.version});
console.log(preview.eligibleGraphs, preview.graphLimitExceeded);
```

The default mode is `full`. Omit the graph for the whole catalog or
specify `graph: 'DEFAULT'` or a raw named IRI. A stale version is refused.

### Probe one graph's committed metadata

```js
const health = await operator.graphHealth({graph: 'urn:hot', version: page.version});
if (health.ready) console.log(health.version, health.walSegments.toString());
else console.log(health.reason);
```

The default is `DEFAULT`; named graphs use raw IRIs. This checks only
the selected graph's metadata and referenced WAL files, not full RDF
integrity. A graph-specific 503 returns a typed not-ready reason without
a successful version or segment count. A stale pin (409) and permission
errors remain exceptions. Neither this probe nor the other operator reads
modify the dataset or retry automatically.

### Read-only SHACL validation

```js
const report = await operator.validateShacl({
  dataGraph: 'DEFAULT', shapesGraph: 'urn:rules', version: reviewedVersion,
});
if (!report.conforms) console.log(report.results);
```

The operator validates a data graph against a distinct named shapes graph;
a nonconforming report is a normal result, not an error. Reports and findings
are immutable, counts are exact bigint values, and stale versions, invalid
reports, or failed checks reject the request. No writes are performed.

### Version-pinned update preview

With the opt-in Linux operator preview endpoint:

```js
const result = await operator.previewUpdate(updateText, {
  version: reviewedVersion, dataGraph: 'DEFAULT', shapesGraph: 'urn:rules',
});
if (result.status === 'rejected') {
  console.log(result.report.results);
} else {
  console.log(result.stagedInserted, result.stagedDeleted);
}
```

Both results are immutable and version-pinned; counts use exact bigint
values. Omit both graph selectors for an unchecked preview
(`shaclConforms: null`). A rejected result has no successful staging
counts. Authorization, stale version, memory and timeout failures reject
the promise. The preview does not publish, create a receipt, or retry.

## Monitor recorded-write receipt capacity

Use a dedicated receipt-monitor credential with the opt-in managed
recorded-write service. This read-only class does not submit writes or
inspect individual receipts.

```js
import {TripleBitReceiptMonitor} from './sdk/javascript/client.mjs';
const monitor = new TripleBitReceiptMonitor({port: 7878, token: process.env.TB_RECEIPT_MONITOR_TOKEN});
const {version, used, limit, remaining} = await monitor.writeReceiptUsage();
console.log(version, used, limit, remaining);
```

The result is immutable and counters are exact unsigned `bigint` values.
Remaining capacity is zero if restored usage exceeds the current limit.
A refused or disabled endpoint raises an error, never an empty-quota
result. Reads are loopback-only, bodyless, bounded to 4 KiB and use
the service's existing authorization.

## Inspect a single recorded write receipt

The separate `TripleBitReceiptReader` reads a particular committed receipt
using an existing broad write credential; it has no mutation methods.
The quota-only monitor credential cannot inspect an individual receipt.

```js
import {TripleBitReceiptReader} from './sdk/javascript/client.mjs';
const receipts = new TripleBitReceiptReader({port: 7878, token: process.env.TB_WRITE_TOKEN});
const receipt = await receipts.writeReceipt(requestId);
if (receipt !== null) console.log(receipt.committedVersion, receipt.inserted);
```

The ID is exactly 32 lowercase hex characters. A successful response
returns immutable versions and exact unsigned `bigint` change counters.
Only a verified API v1 **receipt_not_observed** 404 returns `null`: this
does not prove that an earlier outcome was uncommitted. Auth errors,
unavailable endpoints, invalid responses and transport failures raise an
error. The client never submits or retries a mutation.

## Submit a durable recorded SPARQL update once

The separate `TripleBitRecordedWriter` uses the existing opt-in managed
recorded-write endpoint. Enable coordinated writes and recorded receipts
on the trusted loopback service. Prefer the fenced form when the original
catalog version is known. Persist the ID, exact update body and original
version **before** submitting, for example:

```js
import {TripleBitRecordedWriter, TripleBitReceiptReader, RecordedWriteOutcomeUnknown}
  from './sdk/javascript/client.mjs';
const token = process.env.TB_WRITE_TOKEN;
const writer = new TripleBitRecordedWriter({port: 7878, token});
const receipts = new TripleBitReceiptReader({port: 7878, token});
// Load these three values from your application's durable request record.
try {
  await writer.updateRecordedAt(updateBody, {requestId, expectedVersion});
} catch (error) {
  if (error instanceof RecordedWriteOutcomeUnknown) {
    const receipt = await receipts.writeReceipt(error.requestId);
    // A missing receipt does not prove the original request was uncommitted.
    console.log(receipt);
  }
  throw error;
}
```

`updateRecorded` is the unfenced variant. The SDK makes exactly one POST
and never automatically retries, redirects or changes the original
request. A verified 204 confirms the attempt; a
`RecordedWriteRejected` means that **this attempt** was refused, not
that an earlier attempt with this ID was uncommitted. An unconfirmed
response raises `RecordedWriteOutcomeUnknown` with the original ID;
inspect its receipt before deciding what to do. Never refresh an
original fence or fall back to an unfenced request merely because the
first outcome is unknown. The source SDK does not add permissions or
change the server's receipt policy.

### Verified HTTPS for recorded writes

The source SDK's recorded and guarded write methods and dedicated bound
append methods can use the same authenticated local HTTPS profile.
The fixed receipt readers also support explicit TLS, so a caller can
read the original catalog pin and reconcile an uncertain result without
changing transport or credential scope:

```js
import {readFileSync} from 'node:fs';
import {TripleBitRecordedWriter, TripleBitReceiptMonitor,
  TripleBitReceiptReader} from './sdk/javascript/client.mjs';

const connection = {
  port: 7878, token: process.env.TRIPLEBIT_WRITE_TOKEN,
  tls: true, ca: readFileSync('trusted-ca.pem', 'utf8')
};
const writer = new TripleBitRecordedWriter(connection);
const monitor = new TripleBitReceiptMonitor(connection);
const receipts = new TripleBitReceiptReader(connection);
const original = await monitor.writeReceiptUsage();
// Persist a caller-generated request ID, original.version and exact update
// before sending. Keep those values for explicit reconciliation.
await writer.updateRecordedAt(update, {requestId, expectedVersion: original.version});
const receipt = await receipts.writeReceipt(requestId);
```

Omitting `ca` retains runtime-standard CA trust; a valid credential is
mandatory when `tls: true`. No public host selection or certificate
verification override is accepted. Every write uses one private
numeric-loopback TLS connection with a bounded deadline and no proxy,
redirect, downgrade or automatic retry. A complete, recognized encrypted
503/busy is a rejection; a connection loss or incomplete acknowledgement
is an unknown write outcome. Keep the original request ID and version for
an explicit receipt check and same-input replay. Guarded rejection and
bound append preserve their existing distinct result types and fixed
server-authorized graph scope.

The same TLS options apply to `TripleBitBoundGraphWriter` with the
dedicated append credential; that credential cannot read dataset-wide
receipts. General operator inspection and query control also support verified
HTTPS as described below. Generated graph creation supports the same
explicit TLS profile, but remains non-idempotent; never repeat a create
after an unknown acknowledgement.
The `javascript_writer_https.py` integration fixture validates these
scopes, transport failures and real native recorded replay.

## Guarded recorded writes (Linux)

With the service's explicit
[`--dataset-guarded-write-address-space-mib`](../../docs/http.md#opt-in-guarded-recorded-updates-linux)
option and a write credential, a recorded writer can publish a
version-pinned staged update validated against the selected SHACL rules:

```js
const guarded = await writer.updateRecordedValidatedAt(updateBody, {
  requestId, expectedVersion, dataGraph: 'DEFAULT', shapesGraph: 'urn:rules'
});
if (guarded.status === 'rejected') {
  console.log(guarded.report.results); // no successful receipt
} else {
  console.log(guarded.committedVersion, guarded.inserted, guarded.deleted);
}
```

Both results are immutable and counters remain exact `bigint` values.
Retain the original request, ID, version and both graph selectors before
dispatch. A `RecordedWriteRejected` concerns this attempt only, and a
`RecordedWriteOutcomeUnknown` requires inspecting the original receipt.
The SDK neither retries the operation nor refreshes its fence.
An unavailable or malformed response is never treated as a successful
commit. This method does not grant write permission to an operator
preview token.

## Stage one atomic recorded update across requests

With the service's [opt-in staged transaction profile](../../docs/http.md#staged-sparql-update-sessions-opt-in-loopback)
and a named version-2 write credential, build an exact original update plan
before transmitting any fragment:

```js
import {randomBytes} from 'node:crypto';
import {StagedUpdatePlan, TripleBitStagedWriter, TripleBitReceiptMonitor}
  from './sdk/javascript/client.mjs';

const connection = {port: 7878, token: writeToken};
// For the verified HTTPS service use the same options plus tls: true and,
// when required, ca: trustedCaPem.
const monitor = new TripleBitReceiptMonitor(connection);
const staged = new TripleBitStagedWriter(connection);
const original = await monitor.writeReceiptUsage();
const plan = new StagedUpdatePlan(randomBytes(16).toString('hex'), original.version, [
  'INSERT DATA { <urn:a> <urn:p> <urn:b> };\n',
  'INSERT DATA { GRAPH <urn:g> { <urn:b> <urn:p> <urn:c> } }'
]);
// Persist plan.requestId, plan.expectedVersion and exact plan.fragments
// before dispatch. Fragments are defensive copies, not live plan state.
const tx = await staged.beginStagedTransaction(plan);
await tx.append(0);
await tx.append(1);
const status = await tx.status();
if (status.scriptSha256 !== plan.scriptSha256) throw Error('Unexpected staged prefix');
await tx.commit();
```

The SDK copies the input into immutable private bytes and hashes their
exact concatenation, inserting no separators or whitespace. A fragment
repeat is explicit and uses precisely the same bytes. Every returned
manifest must match the original plan and the exact prefix hash and byte
count. The session token is private; normal plan/handle representations
and peer-controlled error messages do not expose credentials or fragment
content. Use one handle action at a time; a concurrent action is rejected
before network dispatch. `status()` reports only volatile staging metadata
and `rollback()` can discard unsubmitted staging, not a native commit.
No read-your-writes or interactive snapshot capability is implied.

A `StagedTransactionRejected` identifies a specific recognized request
refusal; `StagedTransactionStateUnknown` means a staging response could
not be verified. A `StagedTransactionOutcomeUnknown` identifies an
ambiguous commit with original request ID, version and script hash.
Preserve the exact plan, inspect or repeat an uncertain staging action
explicitly, and never substitute a refreshed catalog version or new ID.
If a commit acknowledgement was lost and the service restarted, restage
under the same named owner and original plan:

```js
const resumed = await staged.beginStagedTransaction(plan, {reconcile: true});
for (let index = 0; index < plan.fragmentCount; index++) await resumed.append(index);
await resumed.commit();
```

When a prior submission is uncertain, even a later definite refusal
cannot resolve it; rollback is not offered locally until exact commit or
digest-verified replay succeeds. The SDK never retries, refreshes the
fence, stages or commits automatically, redirects, downgrades HTTPS, or
performs a separate digestless receipt query. The optional verified local
TLS profile uses the same credential and CA options as the recorded
writer; no public host or insecure override is accepted.

## Verified HTTPS for operator inspection and cancellation

The operator client accepts the same explicit local TLS connection options
as the authenticated reader. Use an operator credential; the server still
authorizes each fixed route and rejects read, write, monitor and graph-bound
roles for operator-only actions.

```js
import {readFileSync} from 'node:fs';
import {TripleBitOperator} from './sdk/javascript/client.mjs';

const operator = new TripleBitOperator({
  port: 7878, token: process.env.TRIPLEBIT_OPERATOR_TOKEN,
  tls: true, ca: readFileSync('trusted-ca.pem', 'utf8')
});
const readiness = await operator.datasetReadiness();
const running = await operator.listQueries();
// Cancel the specific caller-owned ID if still active.
await operator.cancelQuery('read-1');
```

Omit `ca` to use runtime-standard trust. The client accepts only the fixed
numeric-loopback destination, verifies TLS 1.2+ and the exact IP SAN,
and never follows redirects or uses inherited proxies. Existing metadata,
verification, receipt inspection, SHACL, simulated update-preview and
query-control methods keep their existing limits, version fences and
server roles. No new mutation, checkpoint execution or maintenance
operation is exposed.

A TLS cancellation requires the API-v1 bodyless acknowledgement. A
connection loss or unverified response is not proof that cancellation
failed: inspect the active query list and, if needed, explicitly cancel
the same still-active caller-owned ID. Never assume a later unknown-query
response proves who cancelled the earlier one. The client sends only one
DELETE per explicit call and does not automatically retry.

**中文说明：** Node.js 运维客户端支持显式开启本地 HTTPS（`tls: true`，
可指定 CA），继续使用原有 operator 权限。健康检查、WAL/写入回执校验、
SHACL、更新预览、查询列表和取消查询仍遵循原有范围、版本与资源限制，
不会新增执行维护或写数据库接口。取消查询只有收到合法确认才算成功；
连接中断不能证明取消失败，应先查看活动查询，再显式取消仍运行中的原
查询 ID。SDK 不自动重试，也不会降级到 HTTP。

## Inspect and cancel active reads

An operator credential can list admitted SPARQL reads and request
cancellation of one active identifier. This does not authorize updates.

```js
const active = await operator.listQueries();
// Show active IDs to the operator; cancel only the selected current read.
console.log(active);
await operator.cancelQuery(selectedQueryId);
```

The list is an immutable snapshot of IDs, states and exact unsigned
elapsed milliseconds (`bigint`), never query text. Cancellation is a
single bodyless DELETE request. If a read finishes before cancellation,
the service returns `unknown_query` (404); never assume the listed read
is still active. Use unique request IDs and do not recycle them.


For a caller-chosen identifier, the local anonymous reader accepts an optional
third argument. Use a fresh ID for each submitted read (1–64 ASCII letters,
digits, underscores or hyphens). The optional second argument remains the
explicit dataset scope.

```js
const pending = reader.select('SELECT * WHERE { ?s ?p ?o }', undefined,
                            {queryId: 'client-request-42'});
// A separate operator may cancel client-request-42 while it is active.
const result = await pending;
```

An identified read distinguishes `duplicate_query` and `query_cancelled`
(409), `busy` (503) and `timeout` (504). It is not a durable receipt,
and an active-ID collision is not a replay of a prior result. Always generate
a new ID, even after completion.

`await operator.datasetReadiness()` returns a read-only metadata probe of the
whole managed dataset, with exact bigint counts and optional fixed catalog
version on success. Structured not-ready results include a known reason;
invalid responses and authorization failures remain errors. This does not
perform full consistency verification or make any writes.

For an opt-in bounded Linux operator service, check full integrity at an
exact reviewed catalog version (not metadata readiness):

```js
const receipt = await operator.verifyDataset({version: page.version, graph: 'urn:orders',
  queryId: 'verify-orders-1', withTripleCount: true});
console.log(receipt.triples); // exact bigint for a selected graph
```

Omit `graph` for whole-dataset verification, or use `DEFAULT` for the
default graph. A whole-dataset receipt carries an exact `bigint` graph
count. A single-graph receipt carries the raw graph IRI (or `null` for
default). Set `withTripleCount: true` only with a selected graph to return
its exact post-WAL triple count as part of the same pinned integrity proof;
zero is valid. Without the opt-in, the response shape is unchanged. Stale versions, cancellation, memory refusal, deadlines and
verification failure are typed errors, never partial success. The optional
query identifier can be cancelled via `cancelQuery`.


For the post-WAL committed counts of a selected graph, use the operator
route with the exact reviewed catalog version:

```js
const info = await operator.graphInfo({version: page.version, graph:'urn:orders',
                                      queryId:'count-orders-1'});
console.log(info.triples, info.walSegments); // bigint
```

Omit graph to count only the default graph (or use `DEFAULT`). The
immutable receipt retains the graph and version. Stale, missing,
corruption, memory, cancellation and timeout are errors; the method does
not verify unrelated graphs or perform maintenance.

### Active receipt ledger

An authenticated `TripleBitOperator` can read a bounded active receipt page:

```js
const page = await operator.activeReceipts({limit: 50});
if (page.nextAfter !== null) {
  const next = await operator.activeReceipts({
    limit: 50, after: page.nextAfter, version: page.usage.version
  });
}
```

Pages, receipts and usage are immutable; counts use exact `bigint`. The
limit is 1–100 (default 50). A stale version raises `stale_dataset` (409);
the SDK never restarts automatically. Archived receipts are excluded, and
neither request bodies nor digests are returned. This endpoint never rotates
or changes data.

### Verified receipt segment status

With the bounded Linux operator verification route enabled:

```js
const status = await operator.receiptSegmentStatus({version: reviewedVersion, queryId: 'segment-check'});
console.log(status.archivedReceipts, status.segmentsRemaining);
```

The frozen result and segment ID list use exact `bigint` counters. This
read-only inspection verifies the receipt inventory, not graph payloads;
it never authorizes or performs rotation. Corruption, stale versions,
cancellation, busy, and time/memory limits are explicit errors.

### Receipt integrity preflight

With the opt-in bounded Linux verification service enabled, an operator can
inspect the receipt inventory at an exact catalog version:

```js
const preflight = await operator.receiptPreflight({version: page.version, queryId: 'receipt-check'});
```

Counters are exact `bigint` values. This is read-only receipt integrity
inspection, not graph-data verification, archive evidence, or authorization
to rotate receipts (`rotationAuthorized` is always false).

### Scoped subclass membership

```js
const membership = await operator.subclassMembership({
  dataGraph: 'urn:orders', schemaGraph: 'urn:classes', version: page.version,
});
for (const pair of membership.pairs) console.log(pair.entity, pair.classIri);
```
The operator result and its pairs are frozen. A caller can supply a queryId
for cancellation. Both named graphs and the exact version are required;
the bounded subclass-only profile is not general SPARQL entailment.

Use `operator.domainRangeMembership({dataGraph:'urn:orders', schemaGraph:'urn:classes', version:page.version})`
for the explicit domain/range-plus-subclass profile. The frozen result contains
`profile: 'domain_range_subclass'`; the subclass-only method will not accept
that broader receipt.

Use `operator.subpropertyMembership({dataGraph:'urn:orders', schemaGraph:'urn:classes', version:page.version})`
for the explicit subproperty-inherited domain/range and subclass closure.
The immutable typed result has profile `subproperty_domain_range_subclass`;
it does not enable general RDFS/OWL inference or materialization.


Use `operator.equivalentClassMembership({dataGraph:"urn:orders", schemaGraph:"urn:classes", version:page.version})` for the separate frozen `EquivalentClassMembership` receipt (`equivalent_class_subclass`). Explicit named-IRI types, equivalentClass and subClassOf only; no general OWL inference or stored changes.


### Optional authenticated local personalized rank

When the managed disk-read service explicitly enables
`--dataset-personalized-rank`, use the broad authenticated reader with a
read or operator credential on numeric loopback HTTP or verified local HTTPS:

```javascript
const local = new TripleBitAuthenticatedReader({port: 7878, token: readToken});
const result = await local.personalizedRank('urn:part:42', {
  graph: 'urn:inventory', predicates: ['urn:compatibleWith', 'urn:belongsTo'],
  maxHops: 3, maxNodes: 512, maxEdges: 1000, iterations: 20, topK: 20,
});
for (const node of result.ranks) console.log(node.iri, node.hop, node.score);
```

The typed immutable result includes version, scope, limits, examined edges,
reached nodes and finite-iteration scores. Pin a later request with the
returned `version`; a stale version returns HTTP 409 with no automatic retry.
An optional `queryId` supports the existing operator cancellation surface.
The one-graph, one-to-eight predicate subset matches Python's HTTP bounds:
8 hops, 1024 discovered nodes, 1000 examined edges, 32 iterations and top-k,
1 MiB response, and no partial scores on limit. This method is deliberately
not offered on anonymous, graph-scoped, write or receipt reader classes;
Use constructor options `tls: true, ca: readFileSync(caPath, 'utf8')`
for the existing explicitly trusted local HTTPS profile (the certificate
must identify 127.0.0.1). The SDK does not fall back to HTTP, honor proxy
settings, disable verification, or retry redirects/lost replies.
See [the local model and service limits](../../docs/personalized-rank.md).
