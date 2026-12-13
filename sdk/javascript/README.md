# TripleBit Node.js reader (source preview)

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

Keyword evidence is localhost-only and uncredentialed. It is not available
through `TripleBitGraphReader`, and does not add vector/hybrid queries, graph
expansion, or writes to this Node.js preview.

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

This source preview has no updates, general roles, browser/WASM client,
npm package, or remote deployment support. The regular `TripleBitReader`
does not send credentials.

Run the actual managed dataset smoke from the repository root:

```sh
make -j4 all
PYTHONPATH=python python3 tests/javascript_sdk.py build/triplebit
```
