# TripleBit Node.js reader (source preview)

This is a dependency-free ESM client for Node.js 24. Import it from this
checkout; it is not published to npm or included in the v0.7.0 archives.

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

This first slice has no updates, credentials, browser/WASM client, or remote
deployment support. A server that requires credentials will reject the
request. Use the existing clients when that capability is needed.

Run the actual managed dataset smoke from the repository root:

```sh
make -j4 all
PYTHONPATH=python python3 tests/javascript_sdk.py build/triplebit
```
