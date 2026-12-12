# TripleBit Node.js reader (source preview)

This is a dependency-free ESM client for Node.js 24. Import it from this
`v0.9.0` source checkout; it is not published to npm or included in the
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
does not send credentials and is unchanged.

Run the actual managed dataset smoke from the repository root:

```sh
make -j4 all
PYTHONPATH=python python3 tests/javascript_sdk.py build/triplebit
```
