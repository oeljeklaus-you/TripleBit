# Optional HTTP service and Python SDK

From a checkout, build the CLI and start the endpoint against a standalone
snapshot. The server and client require Python 3.10 or newer. They have no
runtime dependencies outside the standard library.

```sh
make -j4 all
printf '<urn:a> <urn:label> "hello" .\n' | build/triplebit build - graph.tb
PYTHONPATH=python python3 -m triplebit_http.server graph.tb --binary build/triplebit --allow-update
```

The service listens on 127.0.0.1:7878. Omit `--allow-update` for read-only
operation. A single local service worker executes one request at a time.
Memory and query time budgets default to 64 MiB and 30 seconds. Request
bodies are limited to 1 MiB, and response bodies to 16 MiB. The database
workspace budget covers engine-managed allocations; result spooling,
process memory and OS caches are separate. Use this endpoint within a
trusted local deployment.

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

## Protocol v1

Send a UTF-8 direct POST to `/v1/sparql` with `Content-Length`.
Use `application/sparql-query` or `application/sparql-update`.
SELECT returns TSV with a variable header and an empty field for an unbound
term. The SDK preserves RDF term spellings and represents unbound values as
`None`. ASK returns SPARQL Results JSON and becomes a Python boolean.
CONSTRUCT and DESCRIBE return N-Triples text. Successful updates return
HTTP 204. The v1 endpoint operates on the snapshot's default graph.

Responses include `X-TripleBit-API-Version: 1`. SDK 0.1.x targets API v1
and checks the major version on successful responses. Future compatible
versions may add endpoints and optional fields. Changes to existing
media types, field meanings or required fields require a new API major.
Service errors have a stable machine-readable `code` and displayable
`message`. Examples include 400 `invalid_sparql`, 403 `read_only`, 409
`conflict`, 413 `result_too_large` and 504 `timeout`. A transport failure
may occur after an update commits; check its effect before retrying.
