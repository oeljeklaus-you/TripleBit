# API and SDKs

[Home](Home) · [Getting started](Getting-Started) · [Operations](Operations)

## Connect via HTTP

For an installed v0.14.0 service, open the trusted-local listener:

```sh
env/bin/triplebit-serve "$db" --dataset --binary bin/triplebit
```

Use the database path from [Getting started](Getting-Started) and the
virtual environment from the versioned install guide.
Default address: `http://127.0.0.1:7878`; read-only by default.

```sh
curl -H 'Content-Type: application/sparql-query' \
  --data-binary 'ASK { GRAPH <urn:places> { ?s ?p ?o } }' \
  http://127.0.0.1:7878/v1/sparql
```

Only enable writes for trusted local applications as documented. Do not
expose this listener as an unprotected public service.

## Clients

| Client | Setup and API |
| --- | --- |
| Python 3.10+ | [Published HTTP/client guide](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/http.md) |
| Java 17+ | [Release JAR/POM installation](https://github.com/oeljeklaus-you/TripleBit/blob/main/sdk/java/README.md#install) and [tagged API guide](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/sdk/java/README.md) |
| C++20 | [Public header](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/include/triplebit.hpp) and [build guide](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/CONTRIBUTING.md) |
| Node.js 24 / TypeScript | [Source SDK and declarations](https://github.com/oeljeklaus-you/TripleBit/blob/main/sdk/javascript/README.md); no npm release |

## Graph exploration and evidence

- [Bounded neighborhood and shortest-path queries](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/graph-exploration.md)
- [Source-backed text, vector and hybrid retrieval](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/retrieval.md)
- [Scoped SHACL validation](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/shacl.md)

The links to main describe the current source contract; always use a
matching service/SDK version. The v0.14.0 published features are
described in the [release notes](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.14.0).
For Node.js use the matching tagged source SDK if targeting the published
service; later main features are not part of this release.
